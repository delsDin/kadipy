"""Meteorological drought indices, rainfall dynamics, and rain-risk scoring.

Implements pure, deterministic, strictly typed drought and short-term
precipitation risk computations for KadiPy 2.0.0:

- Standardized Precipitation Index (:func:`spi`, :class:`SPIResult`) following
  McKee, Doesken & Kleist (1993) and WMO (2012, *Standardized Precipitation
  Index User Guide*, ``WMO-No. 1090``) with calendar-month stratification,
  strict exclusion of incomplete calendar months (never imputing ``0.0 mm``),
  Gamma MLE (``floc=0``), exact zero-mass adjustment ``H(0) = q``, and normal
  quantile transform (``FR-WE-60``, ``FR-WE-61``, ``CR-0005`` / ``DC-WE-03``).
- Exact 7-class McKee (1993) / ``WMO-No. 1090`` severity classification
  (:func:`drought_severity`, :data:`DroughtSeverity`; ``FR-WE-62``).
- First-order two-state wet/dry Markov transition matrix
  (:func:`markov_transitions`, :class:`MarkovResult`; Gabriel & Neumann, 1962;
  ``FR-WE-63``, ``FR-WE-64``).
- Rescaled-range (R/S) Hurst persistence exponent (:func:`hurst_exponent`,
  :class:`HurstResult`; Hurst, 1951; Mandelbrot & Wallis, 1969; ``FR-WE-65``,
  ``CR-0005``) over non-overlapping complete blocks without imputing missing
  observations.
- Bounded short-term rain-risk scoring (:func:`rain_probability`,
  :class:`RainProbResult`, :class:`DailyRainProb`,
  :data:`PROVISIONAL_FORECAST_WEIGHTS`; ``DE-6-A``, ``FR-WE-66``, ``FR-WE-67``,
  ``FR-MA-39``) structurally compatible with :class:`kadi._types.RainForecast`
  and :class:`kadi._types.RainProbabilityResult`.

All functions are pure (zero network, cache, or filesystem I/O), never mutate
caller-provided pandas objects, import ``scipy.stats`` lazily inside
:func:`spi` to keep cold package imports lightweight (``CC-07``), and require
no optional ``geo`` dependencies (``ADR-0010``).
"""

from __future__ import annotations

import calendar
import logging
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from types import MappingProxyType
from typing import Literal
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from kadi._types import DateInput, ProvenanceEntry, RainProbabilityResult
from kadi.errors import DataError, ValidationError
from kadi.weather.series import (
    BENIN_TIMEZONE,
    _coerce_float64_column,
    _extract_sorted_daily_frame,
    _normalize_datetime_index,
    _parse_calendar_date,
    _parse_date_sequence,
)

__all__ = [
    "PROVISIONAL_FORECAST_WEIGHTS",
    "DailyRainProb",
    "DroughtMethod",
    "DroughtResult",
    "DroughtSeverity",
    "HurstResult",
    "MarkovResult",
    "RainProbResult",
    "SPIResult",
    "drought_severity",
    "hurst_exponent",
    "markov_transitions",
    "rain_probability",
    "spi",
]

type DroughtMethod = Literal["spi", "markov", "hurst"]
type DroughtSeverity = Literal[
    "extremely_wet",
    "very_wet",
    "moderately_wet",
    "near_normal",
    "moderately_dry",
    "severely_dry",
    "extremely_dry",
]

PROVISIONAL_FORECAST_WEIGHTS: Mapping[int, float] = MappingProxyType(
    {
        1: 0.85,
        2: 0.775,
        3: 0.70,
        4: 0.625,
        5: 0.55,
        6: 0.475,
        7: 0.40,
    }
)

_LOGGER = logging.getLogger("kadi.weather")
_BENIN_TZ = ZoneInfo(BENIN_TIMEZONE)

_MIN_SPI_WINDOW_MONTHS: int = 1
_MAX_SPI_WINDOW_MONTHS: int = 24
_MIN_SPI_SAMPLE_YEARS: int = 30
_MIN_SPI_POSITIVE_SAMPLES: int = 10
_SPI_PROB_CLIP: float = 1e-6

_DEFAULT_MARKOV_MIN_TRANSITIONS: int = 30

_MIN_HURST_OBSERVATIONS: int = 100
_MIN_HURST_WINDOW_DAYS: int = 10
_MIN_HURST_SCALES: int = 3
_HURST_GROWTH_FACTOR: float = 1.5
_HURST_MIN_BOUND: float = 0.01
_HURST_MAX_BOUND: float = 0.99

_MIN_RAIN_PROB_DAYS: int = 1
_MAX_RAIN_PROB_DAYS: int = 7
_MAX_HOURLY_FORECAST_SOURCES: frozenset[str] = frozenset(
    {"open-meteo", "open-meteo-forecast", "open-meteo-v1-forecast"}
)
_RECOGNIZED_DAILY_SUM_FORECAST_SOURCES: frozenset[str] = frozenset(
    {
        "open-meteo-ensemble-daily",
        "ecmwf-ens-daily",
        "noaa-gefs-daily",
        "meteo-benin-daily-calibrated",
    }
)
_EXPERIMENTAL_RAIN_PROB_METHOD: str = "experimental_open_meteo_max_hourly_markov_score"
_ALIGNED_RAIN_PROB_METHOD: str = "experimental_event_aligned_daily_markov_score"
_OPEN_METEO_FORECAST_EVENT: str = "max_hourly_gt_0.1mm"


@dataclass(frozen=True, slots=True)
class SPIResult:
    """Immutable Standardized Precipitation Index result (``FR-WE-60``, ``FR-WE-62``).

    Attributes:
        spi: Computed Standardized Precipitation Index value (full ``float64``).
        severity: McKee (1993) / ``WMO-No. 1090`` 7-class severity label.
        window_months: Aggregation timescale in months (``1..24``).
        reference_month: Target calendar month (``1..12``) of the latest
            complete calendar month evaluated.
        sample_years: Number of complete historical occurrences of
            ``reference_month`` used to fit the stratified distribution.
        zero_probability: Empirical fraction ``q = n_0 / N`` of zero totals
            among the ``sample_years`` target-month windows.
        precip_total_mm: Cumulative precipitation (``mm``) of the evaluated
            latest ``window_months``-month window.
        simulated: Whether any contributing input was synthetically generated.
        input_provenance: Tuple of UTC provenance records for the inputs.
    """

    spi: float
    severity: DroughtSeverity
    window_months: int
    reference_month: int
    sample_years: int
    zero_probability: float
    precip_total_mm: float
    simulated: bool
    input_provenance: tuple[ProvenanceEntry, ...]


@dataclass(frozen=True, slots=True)
class MarkovResult:
    """Immutable first-order wet/dry Markov transition result (``FR-WE-63``).

    Attributes:
        p_dry_dry: Conditional probability ``P(dry_t | dry_{t-1})``.
        p_dry_wet: Conditional probability ``P(wet_t | dry_{t-1})``.
        p_wet_dry: Conditional probability ``P(dry_t | wet_{t-1})``.
        p_wet_wet: Conditional probability ``P(wet_t | wet_{t-1})``.
        min_mm: Daily precipitation threshold (``mm``) defining a wet day
            (``precip_mm >= min_mm``).
        transitions_count: Number of valid consecutive day pairs counted.
        simulated: Whether any contributing input was synthetically generated.
        input_provenance: Tuple of UTC provenance records for the inputs.
    """

    p_dry_dry: float
    p_dry_wet: float
    p_wet_dry: float
    p_wet_wet: float
    min_mm: float
    transitions_count: int
    simulated: bool
    input_provenance: tuple[ProvenanceEntry, ...]


@dataclass(frozen=True, slots=True)
class HurstResult:
    """Immutable rescaled-range (R/S) Hurst persistence result (``FR-WE-65``).

    Attributes:
        hurst_exponent: Estimated Hurst exponent clamped to ``[0.01, 0.99]``.
        sample_days: Number of finite observations in the input series.
        max_window_days: Maximum candidate R/S block size configured (days).
        simulated: Whether any contributing input was synthetically generated.
        input_provenance: Tuple of UTC provenance records for the inputs.
    """

    hurst_exponent: float
    sample_days: int
    max_window_days: int
    simulated: bool
    input_provenance: tuple[ProvenanceEntry, ...]


@dataclass(frozen=True, slots=True)
class DroughtResult:
    """Immutable container for facade drought diagnostics (``FR-WE-74``).

    Attributes:
        method: Drought diagnostic method executed (``"spi"``, ``"markov"``,
            or ``"hurst"``).
        spi: :class:`SPIResult` when ``method == "spi"``, else ``None``.
        markov: :class:`MarkovResult` when ``method == "markov"``, else ``None``.
        hurst: :class:`HurstResult` when ``method == "hurst"``, else ``None``.
        simulated: Whether any contributing input was synthetically generated.
        input_provenance: Tuple of UTC provenance records for the inputs.
    """

    method: DroughtMethod
    spi: SPIResult | None
    markov: MarkovResult | None
    hurst: HurstResult | None
    simulated: bool
    input_provenance: tuple[ProvenanceEntry, ...]


@dataclass(frozen=True, slots=True)
class DailyRainProb:
    """Immutable single-horizon rain-risk estimate (``DE-6-A``, ``FR-WE-66``).

    Attributes:
        horizon_days: Lead time in days (``1..7``, corresponding to ``J+1..J+7``).
        valid_date: Calendar date ``issue_date + timedelta(days=horizon_days)``.
        prob: Bounded rain-risk score in ``[0.0, 1.0]``.
        forecast_prob: Forecast probability in ``[0.0, 1.0]``, or ``None`` when
            the forecast value was missing or non-finite (``FR-WE-67``).
        markov_prob: Pure multi-step Markov probability ``(p_0 @ P**k)[wet]``
            for ``daily_sum >= min_mm`` in ``[0.0, 1.0]``.
        forecast_weight: Effective weight applied to ``forecast_prob`` (``0.0``
            when ``forecast_prob is None``).
    """

    horizon_days: int
    valid_date: date
    prob: float
    forecast_prob: float | None
    markov_prob: float
    forecast_weight: float


@dataclass(frozen=True, slots=True)
class RainProbResult(RainProbabilityResult):
    """Immutable multi-horizon rain-risk result compatible with ``RainForecast``.

    Subclasses :class:`kadi._types.RainProbabilityResult` so
    ``isinstance(result, RainProbabilityResult)`` is ``True`` without modifying
    ``kadi._types`` (``DE-6-A``, ``FR-MA-39``).

    Attributes:
        tomorrow: ``J+1`` bounded rain-risk score in ``[0.0, 1.0]``.
        days: Number of horizons evaluated (``1..7``).
        simulated: Whether any contributing input was synthetically generated.
        input_provenance: Tuple of UTC provenance records for the inputs.
        horizons: Ordered tuple of :class:`DailyRainProb` for ``J+1..J+days``.
        min_mm: Positive daily precipitation threshold (``mm``) used by the
            Markov chain.
        issued_at_utc: Optional timezone-aware UTC forecast issuance timestamp.
        method: Explicit method identifier distinguishing experimental max-hourly
            blending from event-aligned daily-sum blending.
        forecast_event: Event label of the forecast probability input.
        markov_event: Derived Markov event label ``f"daily_sum_ge_{float(min_mm)}mm"``.
        event_aligned: ``True`` only when forecast and Markov events match on a
            validated daily-sum forecast input.
        calibrated: ``False`` until empirical horizon calibration is completed.
        experimental: ``True`` while uncalibrated.

    Raises:
        ValueError: On direct construction if base invariants fail, ``min_mm``
            is non-finite/non-positive/boolean, ``issued_at_utc`` is naive, or
            ``event_aligned=True`` with ``forecast_event != markov_event``.

    Example:
        >>> res = RainProbResult(
        ...     tomorrow=0.42,
        ...     days=1,
        ...     simulated=False,
        ...     input_provenance=(),
        ...     min_mm=2.5,
        ... )
        >>> (res.markov_event, res.experimental, res.event_aligned)
        ('daily_sum_ge_2.5mm', True, False)
    """

    horizons: tuple[DailyRainProb, ...] = ()
    min_mm: float = 1.0
    issued_at_utc: datetime | None = None
    method: str = _EXPERIMENTAL_RAIN_PROB_METHOD
    forecast_event: str = _OPEN_METEO_FORECAST_EVENT
    markov_event: str = field(init=False)
    event_aligned: bool = False
    calibrated: bool = False
    experimental: bool = True

    def __post_init__(self) -> None:
        """Validate bounds, derive ``markov_event``, and enforce alignment."""
        # Explicit base call preserves slots=True portability across Python 3.12-3.14.
        RainProbabilityResult.__post_init__(self)
        if (
            isinstance(self.min_mm, bool)
            or not isinstance(self.min_mm, (int, float))
            or not math.isfinite(self.min_mm)
            or self.min_mm <= 0.0
        ):
            raise ValueError(
                f"RainProbResult.min_mm must be finite and > 0.0, got {self.min_mm}."
            )
        min_mm_float = float(self.min_mm)
        object.__setattr__(self, "min_mm", min_mm_float)
        if self.issued_at_utc is not None:
            if (
                not isinstance(self.issued_at_utc, datetime)
                or self.issued_at_utc.tzinfo is None
            ):
                raise ValueError("RainProbResult.issued_at_utc must be timezone-aware.")
            object.__setattr__(
                self, "issued_at_utc", self.issued_at_utc.astimezone(UTC)
            )
        derived_markov_event = f"daily_sum_ge_{min_mm_float}mm"
        object.__setattr__(self, "markov_event", derived_markov_event)
        if self.event_aligned and self.forecast_event != derived_markov_event:
            raise ValueError(
                "RainProbResult.event_aligned=True requires forecast_event == markov_event "
                f"(got forecast_event={self.forecast_event!r}, "
                f"markov_event={derived_markov_event!r})."
            )


def _validate_provenance_and_simulated(
    provenance: Sequence[ProvenanceEntry],
    simulated: bool,
) -> tuple[tuple[ProvenanceEntry, ...], bool]:
    """Validate provenance records and propagate ``simulated`` virally (``CC-05``)."""
    if not isinstance(simulated, bool):
        raise ValidationError("must be a boolean", argument="simulated")
    if isinstance(provenance, (str, bytes)) or not isinstance(provenance, Sequence):
        raise ValidationError(
            "must be a sequence of ProvenanceEntry instances",
            argument="provenance",
        )
    entries = tuple(provenance)
    for entry in entries:
        if not isinstance(entry, ProvenanceEntry):
            raise ValidationError(
                "all provenance items must be ProvenanceEntry instances",
                argument="provenance",
            )
    effective_simulated = simulated or any(entry.simulated for entry in entries)
    return entries, effective_simulated


def _validate_positive_float(value: object, *, argument: str) -> float:
    """Validate a non-boolean finite strictly positive float."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(
        value, (int, float, np.integer, np.floating)
    ):
        raise ValidationError("must be a finite number > 0.0", argument=argument)
    result = float(value)
    if not math.isfinite(result) or result <= 0.0:
        raise ValidationError("must be a finite number > 0.0", argument=argument)
    return result


def _validate_int_bounds(
    value: object,
    *,
    minimum: int,
    maximum: int | None,
    argument: str,
) -> int:
    """Validate a strict integer (rejecting ``bool``) within inclusive bounds."""
    if isinstance(value, bool) or not isinstance(value, int):
        bound_desc = (
            f"between {minimum} and {maximum}"
            if maximum is not None
            else f">= {minimum}"
        )
        raise ValidationError(f"must be an integer {bound_desc}", argument=argument)
    if value < minimum or (maximum is not None and value > maximum):
        bound_desc = (
            f"between {minimum} and {maximum}"
            if maximum is not None
            else f">= {minimum}"
        )
        raise ValidationError(f"must be an integer {bound_desc}", argument=argument)
    return value


def _extract_date_index_if_present(
    index: pd.Index,
    *,
    require_dates: bool,
    argument: str,
) -> pd.DatetimeIndex | None:
    """Normalize a date-like index to Benin midnight or return ``None`` if positional."""
    if isinstance(index, pd.DatetimeIndex):
        date_index = _normalize_datetime_index(index)
    elif pd.api.types.is_numeric_dtype(index) or pd.api.types.is_bool_dtype(index):
        if require_dates:
            raise ValidationError(
                f"{argument} must have a DatetimeIndex or parseable ISO date index",
                argument=argument,
            )
        return None
    else:
        date_index = _parse_date_sequence(index.tolist())

    if date_index.has_duplicates:
        raise ValidationError(
            f"duplicate calendar dates are not allowed in {argument}",
            argument=argument,
        )
    return date_index


def _prepare_numeric_series(
    series: object,
    *,
    argument: str,
    require_dates: bool,
    require_non_negative: bool,
    reindex_daily: bool,
) -> tuple[NDArray[np.float64], pd.DatetimeIndex | None]:
    """Validate a pandas Series into a clean ``float64`` array without mutating input."""
    if not isinstance(series, pd.Series):
        raise ValidationError("must be a pandas.Series", argument=argument)
    if len(series) == 0:
        return np.empty(0, dtype=np.float64), None

    date_index = _extract_date_index_if_present(
        series.index,
        require_dates=require_dates,
        argument=argument,
    )
    numeric = _coerce_float64_column(series.copy(deep=True), column=argument)
    arr = numeric.to_numpy(dtype=np.float64, copy=True)

    if require_non_negative:
        finite = arr[~np.isnan(arr)]
        if finite.size and (finite < 0.0).any():
            raise ValidationError(
                f"{argument} must be >= 0.0 mm",
                argument=argument,
            )

    if date_index is None:
        return arr, None

    normalized = pd.Series(arr, index=date_index, dtype="float64").sort_index()
    if reindex_daily:
        full_grid = pd.date_range(
            start=normalized.index[0],
            end=normalized.index[-1],
            freq="D",
            name="date",
        )
        normalized = normalized.reindex(full_grid)
    return normalized.to_numpy(dtype=np.float64, copy=True), pd.DatetimeIndex(
        normalized.index
    )


def drought_severity(spi_value: float) -> DroughtSeverity:
    """Classify a finite SPI value into the 7 McKee (1993) / WMO-No. 1090 categories.

    Implements the exact symmetric non-overlapping partition (``FR-WE-62``,
    ``CR-0005`` / ``DC-WE-03``, ``DE-2C-3``):

    - ``"extremely_wet"``: ``spi_value >= 2.0``
    - ``"very_wet"``: ``1.5 <= spi_value < 2.0``
    - ``"moderately_wet"``: ``1.0 <= spi_value < 1.5``
    - ``"near_normal"``: ``-1.0 < spi_value < 1.0``
    - ``"moderately_dry"``: ``-1.5 < spi_value <= -1.0``
    - ``"severely_dry"``: ``-2.0 < spi_value <= -1.5``
    - ``"extremely_dry"``: ``spi_value <= -2.0``

    Args:
        spi_value: Finite numeric Standardized Precipitation Index value.

    Returns:
        Canonical English :data:`DroughtSeverity` label.

    Raises:
        ValidationError: If ``spi_value`` is a boolean, non-numeric, ``NaN``,
            or ``+/-inf``.

    Example:
        >>> drought_severity(-1.5)
        'severely_dry'
        >>> drought_severity(1.5)
        'very_wet'
        >>> drought_severity(0.0)
        'near_normal'
    """
    if isinstance(spi_value, (bool, np.bool_)) or not isinstance(
        spi_value, (int, float, np.integer, np.floating)
    ):
        raise ValidationError(
            "must be a finite numeric SPI value", argument="spi_value"
        )
    val = float(spi_value)
    if not math.isfinite(val):
        raise ValidationError(
            "must be a finite numeric SPI value", argument="spi_value"
        )
    if val >= 2.0:
        return "extremely_wet"
    if val >= 1.5:
        return "very_wet"
    if val >= 1.0:
        return "moderately_wet"
    if val > -1.0:
        return "near_normal"
    if val > -1.5:
        return "moderately_dry"
    if val > -2.0:
        return "severely_dry"
    return "extremely_dry"


def _aggregate_complete_calendar_months(
    values: NDArray[np.float64],
    date_index: pd.DatetimeIndex,
) -> tuple[NDArray[np.float64], list[tuple[int, int]]]:
    """Aggregate daily rain into a contiguous monthly grid, excluding incomplete months."""
    first_ts = date_index[0]
    last_ts = date_index[-1]
    start_year, start_month = int(first_ts.year), int(first_ts.month)
    end_year, end_month = int(last_ts.year), int(last_ts.month)
    n_months = (end_year - start_year) * 12 + (end_month - start_month) + 1

    month_ids = (
        (date_index.year.to_numpy(dtype=np.int64) - start_year) * 12
        + date_index.month.to_numpy(dtype=np.int64)
        - start_month
    )
    finite_mask = ~np.isnan(values)
    finite_ids = month_ids[finite_mask]
    finite_vals = values[finite_mask]

    counts = np.bincount(finite_ids, minlength=n_months)
    sums = np.bincount(finite_ids, weights=finite_vals, minlength=n_months)

    monthly_totals = np.full(n_months, np.nan, dtype=np.float64)
    year_months: list[tuple[int, int]] = []
    for idx in range(n_months):
        total_month_index = (start_year * 12 + (start_month - 1)) + idx
        yr, mo_zero = divmod(total_month_index, 12)
        mo = mo_zero + 1
        year_months.append((yr, mo))
        if int(counts[idx]) == calendar.monthrange(yr, mo)[1]:
            monthly_totals[idx] = float(sums[idx])

    return monthly_totals, year_months


def _compute_complete_rolling_totals(
    monthly_totals: NDArray[np.float64],
    window_months: int,
) -> NDArray[np.float64]:
    """Compute rolling ``window_months`` totals only where every month is complete."""
    n_months = monthly_totals.size
    rolling = np.full(n_months, np.nan, dtype=np.float64)
    if n_months < window_months:
        return rolling

    valid = (~np.isnan(monthly_totals)).astype(np.int64)
    safe_vals = np.where(valid == 1, monthly_totals, 0.0)
    cum_valid = np.concatenate(([0], np.cumsum(valid)))
    cum_sums = np.concatenate(([0.0], np.cumsum(safe_vals)))

    win_valid = cum_valid[window_months:] - cum_valid[:-window_months]
    win_sums = cum_sums[window_months:] - cum_sums[:-window_months]
    complete_windows = win_valid == window_months
    rolling[window_months - 1 :] = np.where(complete_windows, win_sums, np.nan)
    return rolling


def _fit_gamma_and_compute_spi(
    stratified_totals: NDArray[np.float64],
    *,
    window_months: int,
    reference_month: int,
) -> tuple[float, float, float]:
    """Fit Gamma MLE (``floc=0``) and transform latest total via WMO-No. 1090 H(x)."""
    sample_years = int(stratified_totals.size)
    if sample_years < _MIN_SPI_SAMPLE_YEARS:
        raise DataError(
            f"SPI-{window_months} requires at least {_MIN_SPI_SAMPLE_YEARS} complete "
            f"occurrences for calendar month {reference_month:02d}, got {sample_years}.",
            required_count=_MIN_SPI_SAMPLE_YEARS,
            available_count=sample_years,
        )

    current_total = float(stratified_totals[-1])
    positive_totals = stratified_totals[stratified_totals > 0.0]
    positive_count = int(positive_totals.size)
    zero_probability = float((sample_years - positive_count) / sample_years)

    if positive_count < _MIN_SPI_POSITIVE_SAMPLES:
        raise DataError(
            f"SPI-{window_months} requires at least {_MIN_SPI_POSITIVE_SAMPLES} "
            f"strictly positive totals for calendar month {reference_month:02d}, "
            f"got {positive_count}.",
            required_count=_MIN_SPI_POSITIVE_SAMPLES,
            available_count=positive_count,
        )

    if float(np.ptp(positive_totals)) == 0.0:
        raise DataError(
            f"Cannot fit Gamma distribution for SPI-{window_months} on calendar "
            f"month {reference_month:02d}: all positive totals are identical."
        )

    # Lazy import keeps `import kadi.weather` free of eager SciPy startup overhead.
    from scipy import stats

    try:
        shape, loc, scale = stats.gamma.fit(positive_totals, floc=0.0)
    except Exception as exc:
        raise DataError(
            f"Gamma MLE fit failed for SPI-{window_months} on calendar month "
            f"{reference_month:02d}."
        ) from exc

    if (
        not math.isfinite(shape)
        or not math.isfinite(scale)
        or not math.isfinite(loc)
        or shape <= 0.0
        or scale <= 0.0
    ):
        raise DataError(
            f"Gamma MLE fit produced invalid parameters for SPI-{window_months} "
            f"on calendar month {reference_month:02d}."
        )

    if current_total <= 0.0:
        cum_prob = zero_probability
    else:
        gamma_cdf = float(stats.gamma.cdf(current_total, shape, loc=loc, scale=scale))
        if not math.isfinite(gamma_cdf):
            raise DataError(
                f"Gamma CDF evaluation produced a non-finite probability for "
                f"SPI-{window_months} on calendar month {reference_month:02d}."
            )
        cum_prob = zero_probability + (1.0 - zero_probability) * gamma_cdf

    clipped_prob = min(max(cum_prob, _SPI_PROB_CLIP), 1.0 - _SPI_PROB_CLIP)
    spi_val = float(stats.norm.ppf(clipped_prob))
    if not math.isfinite(spi_val):
        raise DataError(
            f"Normal quantile transform produced a non-finite SPI-{window_months} value."
        )
    return spi_val, zero_probability, current_total


def spi(
    precip_mm: pd.Series,
    *,
    window_months: int = 3,
    provenance: tuple[ProvenanceEntry, ...] = (),
    simulated: bool = False,
) -> SPIResult:
    """Compute WMO-No. 1090 calendar-month stratified SPI for daily precipitation.

    Implements McKee et al. (1993) and WMO (2012, *Standardized Precipitation
    Index User Guide*, ``WMO-No. 1090``) as approved in ``CR-0005``
    (``FR-WE-60``, ``FR-WE-61``, ``FR-WE-62``):

    1. Aggregates daily precipitation into real calendar months (preserving leap
       years). Any month missing even one calendar day or containing any ``NaN``
       is marked incomplete and strictly excluded (never imputed to ``0.0 mm``).
    2. Computes rolling ``window_months``-month totals only across consecutive
       complete calendar months, targeting the latest complete calendar month
       (``reference_month``).
    3. Stratifies strictly on complete windows ending on ``reference_month``
       (requiring ``>= 30`` complete occurrences and ``>= 10`` strictly positive
       totals), fits a two-parameter Gamma distribution by MLE (``floc=0``),
       applies ``H(0) = q`` and ``H(x) = q + (1 - q) * G(x)`` for ``x > 0``,
       clips to ``[1e-6, 1 - 1e-6]``, and applies the inverse standard normal
       CDF without premature rounding.

    Args:
        precip_mm: Daily precipitation :class:`pandas.Series` (``mm/day``)
            indexed by a ``DatetimeIndex`` or ISO-8601 date strings. Never
            mutated.
        window_months: Accumulation timescale in months (integer in ``1..24``;
            standard WMO scales ``1``, ``3``, ``6``, ``12``). Defaults to ``3``.
        provenance: Optional tuple of UTC :class:`ProvenanceEntry` records.
        simulated: Whether any input was synthetically generated (propagated
            virally with ``provenance``).

    Returns:
        Immutable :class:`SPIResult` for the latest complete calendar month.

    Raises:
        ValidationError: If ``window_months``, ``precip_mm``, ``provenance``,
            or ``simulated`` fails validation.
        DataError: If the series is empty, the latest target window is
            incomplete, fewer than 30 complete target-month occurrences or fewer
            than 10 positive totals exist, or Gamma MLE fit fails/degenerates.

    Example:
        >>> import numpy as np
        >>> import pandas as pd
        >>> idx = pd.date_range("1991-01-01", "2020-12-31", freq="D")
        >>> rng = np.random.default_rng(42)
        >>> series = pd.Series(rng.gamma(shape=1.5, scale=3.0, size=len(idx)), index=idx)
        >>> res = spi(series, window_months=3)
        >>> (res.window_months, res.reference_month, res.sample_years)
        (3, 12, 30)
    """
    win = _validate_int_bounds(
        window_months,
        minimum=_MIN_SPI_WINDOW_MONTHS,
        maximum=_MAX_SPI_WINDOW_MONTHS,
        argument="window_months",
    )
    prov_entries, effective_simulated = _validate_provenance_and_simulated(
        provenance, simulated
    )
    values, date_index = _prepare_numeric_series(
        precip_mm,
        argument="precip_mm",
        require_dates=True,
        require_non_negative=True,
        reindex_daily=False,
    )
    if date_index is None or values.size == 0:
        raise DataError(
            "Precipitation series is empty.",
            required_count=_MIN_SPI_SAMPLE_YEARS,
            available_count=0,
        )

    monthly_totals, year_months = _aggregate_complete_calendar_months(
        values, date_index
    )
    complete_month_indices = np.flatnonzero(~np.isnan(monthly_totals))
    if complete_month_indices.size == 0:
        raise DataError(
            "No complete calendar month is available for SPI calculation.",
            required_count=_MIN_SPI_SAMPLE_YEARS,
            available_count=0,
        )

    target_idx = int(complete_month_indices[-1])
    target_year, reference_month = year_months[target_idx]
    rolling_totals = _compute_complete_rolling_totals(monthly_totals, win)

    if np.isnan(rolling_totals[target_idx]):
        win_start = max(0, target_idx - win + 1)
        available_months = int(
            np.sum(~np.isnan(monthly_totals[win_start : target_idx + 1]))
        )
        raise DataError(
            f"Latest {win}-month SPI window ending {target_year}-{reference_month:02d} "
            "is incomplete due to missing or NaN daily precipitation.",
            required_count=win,
            available_count=available_months,
        )

    target_positions = [
        idx
        for idx, (_yr, mo) in enumerate(year_months[: target_idx + 1])
        if mo == reference_month and not np.isnan(rolling_totals[idx])
    ]
    stratified_totals = rolling_totals[target_positions]

    spi_val, zero_prob, current_total = _fit_gamma_and_compute_spi(
        stratified_totals,
        window_months=win,
        reference_month=reference_month,
    )
    _LOGGER.debug(
        "Computed SPI-%d for month %02d (n=%d, q=%.4f, spi=%.4f)",
        win,
        reference_month,
        int(stratified_totals.size),
        zero_prob,
        spi_val,
    )
    return SPIResult(
        spi=spi_val,
        severity=drought_severity(spi_val),
        window_months=win,
        reference_month=reference_month,
        sample_years=int(stratified_totals.size),
        zero_probability=zero_prob,
        precip_total_mm=current_total,
        simulated=effective_simulated,
        input_provenance=prov_entries,
    )


def _compute_markov_from_values(
    values: NDArray[np.float64],
    *,
    threshold: float,
    min_trans: int,
    prov_entries: tuple[ProvenanceEntry, ...],
    effective_simulated: bool,
) -> MarkovResult:
    """Compute first-order wet/dry Markov transition matrix from prepared values."""
    if values.size < 2:
        raise DataError(
            f"Insufficient precipitation observations for Markov transitions: "
            f"required at least {min_trans} transitions, got 0.",
            required_count=min_trans,
            available_count=0,
        )

    prev = values[:-1]
    curr = values[1:]
    valid_mask = (~np.isnan(prev)) & (~np.isnan(curr))
    transitions_count = int(np.sum(valid_mask))
    if transitions_count < min_trans:
        raise DataError(
            f"Insufficient valid consecutive precipitation transitions: "
            f"required at least {min_trans}, got {transitions_count}.",
            required_count=min_trans,
            available_count=transitions_count,
        )

    prev_wet = prev[valid_mask] >= threshold
    curr_wet = curr[valid_mask] >= threshold

    n_dd = int(np.sum((~prev_wet) & (~curr_wet)))
    n_dw = int(np.sum((~prev_wet) & curr_wet))
    n_wd = int(np.sum(prev_wet & (~curr_wet)))
    n_ww = int(np.sum(prev_wet & curr_wet))

    n_dry_from = n_dd + n_dw
    n_wet_from = n_wd + n_ww

    p_dd = float(n_dd / n_dry_from) if n_dry_from > 0 else 0.0
    p_dw = float(n_dw / n_dry_from) if n_dry_from > 0 else 0.0
    p_wd = float(n_wd / n_wet_from) if n_wet_from > 0 else 0.0
    p_ww = float(n_ww / n_wet_from) if n_wet_from > 0 else 0.0

    return MarkovResult(
        p_dry_dry=p_dd,
        p_dry_wet=p_dw,
        p_wet_dry=p_wd,
        p_wet_wet=p_ww,
        min_mm=threshold,
        transitions_count=transitions_count,
        simulated=effective_simulated,
        input_provenance=prov_entries,
    )


def markov_transitions(
    precip_mm: pd.Series,
    *,
    min_mm: float = 1.0,
    min_transitions: int = _DEFAULT_MARKOV_MIN_TRANSITIONS,
    provenance: tuple[ProvenanceEntry, ...] = (),
    simulated: bool = False,
) -> MarkovResult:
    """Estimate first-order two-state wet/dry Markov transition probabilities.

    Implements Gabriel & Neumann (1962) daily rainfall state transitions
    (``FR-WE-63``, ``FR-WE-64``): a day is wet when ``precip_mm >= min_mm`` and
    dry otherwise. When ``precip_mm`` carries a calendar date index, missing
    calendar dates are represented as ``NaN`` on a continuous daily grid so
    non-adjacent dates never form artificial transitions. Any adjacent pair
    containing ``NaN`` is skipped. Each observed row sums strictly to ``1.0``;
    an unobserved source state has probabilities ``(0.0, 0.0)`` without silent
    ``0.5/0.5`` substitution.

    Args:
        precip_mm: Daily precipitation :class:`pandas.Series` (``mm/day``).
            Never mutated.
        min_mm: Strictly positive threshold (``mm``) defining a wet day.
            Defaults to ``1.0``.
        min_transitions: Minimum number of valid adjacent day pairs required.
            Defaults to ``30``.
        provenance: Optional tuple of UTC :class:`ProvenanceEntry` records.
        simulated: Whether any input was synthetically generated.

    Returns:
        Immutable :class:`MarkovResult` with transition probabilities and count.

    Raises:
        ValidationError: If ``precip_mm``, ``min_mm``, ``min_transitions``,
            ``provenance``, or ``simulated`` is invalid.
        DataError: If fewer than ``min_transitions`` valid adjacent pairs exist.

    Example:
        >>> import pandas as pd
        >>> s = pd.Series([0.0, 5.0] * 20)
        >>> res = markov_transitions(s, min_mm=1.0, min_transitions=30)
        >>> (res.p_dry_wet, res.p_wet_dry, res.transitions_count)
        (1.0, 1.0, 39)
    """
    threshold = _validate_positive_float(min_mm, argument="min_mm")
    min_trans = _validate_int_bounds(
        min_transitions, minimum=1, maximum=None, argument="min_transitions"
    )
    prov_entries, effective_simulated = _validate_provenance_and_simulated(
        provenance, simulated
    )
    values, _ = _prepare_numeric_series(
        precip_mm,
        argument="precip_mm",
        require_dates=False,
        require_non_negative=True,
        reindex_daily=True,
    )
    return _compute_markov_from_values(
        values,
        threshold=threshold,
        min_trans=min_trans,
        prov_entries=prov_entries,
        effective_simulated=effective_simulated,
    )


def _compute_rs_log_points(
    values: NDArray[np.float64],
    *,
    max_window_days: int,
) -> tuple[list[float], list[float]]:
    """Compute ``(log(w), log(mean(R/S)))`` points over valid non-overlapping blocks."""
    max_w = min(max_window_days, values.size // 2)
    log_w: list[float] = []
    log_rs: list[float] = []

    w = _MIN_HURST_WINDOW_DAYS
    while w <= max_w:
        n_blocks = values.size // w
        blocks = values[: n_blocks * w].reshape(n_blocks, w)
        complete_blocks = blocks[~np.isnan(blocks).any(axis=1)]
        if complete_blocks.shape[0] > 0:
            stds = complete_blocks.std(axis=1)
            pos_mask = stds > 0.0
            if np.any(pos_mask):
                valid = complete_blocks[pos_mask]
                devs = valid - valid.mean(axis=1, keepdims=True)
                cum = np.cumsum(devs, axis=1)
                ranges = cum.max(axis=1) - cum.min(axis=1)
                mean_rs = float(np.mean(ranges / stds[pos_mask]))
                if math.isfinite(mean_rs) and mean_rs > 0.0:
                    log_w.append(math.log(float(w)))
                    log_rs.append(math.log(mean_rs))
        next_w = int(w * _HURST_GROWTH_FACTOR)
        w = next_w if next_w > w else w + 1

    return log_w, log_rs


def hurst_exponent(
    precip_mm: pd.Series,
    *,
    max_window_days: int = 1095,
    provenance: tuple[ProvenanceEntry, ...] = (),
    simulated: bool = False,
) -> HurstResult:
    """Estimate the Hurst persistence exponent via rescaled-range (R/S) analysis.

    Implements Hurst (1951) and Mandelbrot & Wallis (1969) over non-overlapping
    blocks starting at ``w = 10`` days with geometric step ``1.5`` up to
    ``min(max_window_days, len(series) // 2)`` (``FR-WE-65``, ``CR-0005``):

    - Reindexes date-indexed series onto a continuous daily calendar grid
      without silently dropping missing dates or imputing ``NaN`` to ``0.0``.
    - Excludes any R/S block containing ``NaN`` or having zero standard
      deviation.
    - Accepts general finite real-valued series (including signed Gaussian white
      noise or random walks for theoretical validation alongside non-negative
      daily precipitation).
    - Raises :class:`DataError` (never returning a silent ``0.5`` fallback) if
      fewer than ``100`` finite observations or fewer than ``3`` valid scales
      are available.
    - Clamps the estimated slope to ``[0.01, 0.99]``.

    Args:
        precip_mm: Daily observation :class:`pandas.Series` (finite floats or
            ``NaN``). Never mutated.
        max_window_days: Maximum candidate R/S block size in days (integer
            ``>= 10``). Defaults to ``1095``.
        provenance: Optional tuple of UTC :class:`ProvenanceEntry` records.
        simulated: Whether any input was synthetically generated.

    Returns:
        Immutable :class:`HurstResult` containing the clamped exponent.

    Raises:
        ValidationError: If ``precip_mm``, ``max_window_days``, ``provenance``,
            or ``simulated`` fails validation.
        DataError: If fewer than ``100`` finite observations or fewer than ``3``
            valid R/S scales exist.

    Example:
        >>> import numpy as np
        >>> import pandas as pd
        >>> rng = np.random.default_rng(123)
        >>> noise = pd.Series(rng.normal(size=500))
        >>> res = hurst_exponent(noise)
        >>> 0.01 <= res.hurst_exponent <= 0.99
        True
    """
    max_win = _validate_int_bounds(
        max_window_days,
        minimum=_MIN_HURST_WINDOW_DAYS,
        maximum=None,
        argument="max_window_days",
    )
    prov_entries, effective_simulated = _validate_provenance_and_simulated(
        provenance, simulated
    )
    values, _ = _prepare_numeric_series(
        precip_mm,
        argument="precip_mm",
        require_dates=False,
        require_non_negative=False,
        reindex_daily=True,
    )
    sample_days = int(np.sum(~np.isnan(values)))
    if sample_days < _MIN_HURST_OBSERVATIONS:
        raise DataError(
            f"hurst_exponent requires at least {_MIN_HURST_OBSERVATIONS} finite "
            f"observations, got {sample_days}.",
            required_count=_MIN_HURST_OBSERVATIONS,
            available_count=sample_days,
        )

    log_w, log_rs = _compute_rs_log_points(values, max_window_days=max_win)
    if len(log_w) < _MIN_HURST_SCALES:
        raise DataError(
            f"hurst_exponent requires at least {_MIN_HURST_SCALES} valid R/S scales, "
            f"got {len(log_w)}.",
            required_count=_MIN_HURST_SCALES,
            available_count=len(log_w),
        )

    x = np.asarray(log_w, dtype=np.float64)
    y = np.asarray(log_rs, dtype=np.float64)
    dx = x - x.mean()
    denom = float(np.dot(dx, dx))
    if denom <= 0.0:
        raise DataError("Hurst R/S regression scales are degenerate.")
    slope = float(np.dot(dx, y - y.mean()) / denom)
    if not math.isfinite(slope):
        raise DataError("Hurst R/S regression produced a non-finite exponent.")

    clamped = min(max(slope, _HURST_MIN_BOUND), _HURST_MAX_BOUND)
    return HurstResult(
        hurst_exponent=clamped,
        sample_days=sample_days,
        max_window_days=max_win,
        simulated=effective_simulated,
        input_provenance=prov_entries,
    )


def _validate_forecast_weights(
    forecast_weights: Mapping[int, float] | None,
    *,
    days: int,
) -> Mapping[int, float]:
    """Validate optional horizon forecast weights for ``1..days``."""
    if forecast_weights is None:
        return PROVISIONAL_FORECAST_WEIGHTS
    if not isinstance(forecast_weights, Mapping):
        raise ValidationError(
            "must be a Mapping[int, float] covering horizons 1..days",
            argument="forecast_weights",
        )
    if any(isinstance(k, bool) for k in forecast_weights):
        raise ValidationError(
            "forecast_weights keys must be integers, not booleans",
            argument="forecast_weights",
        )
    validated: dict[int, float] = {}
    for horizon in range(1, days + 1):
        if horizon not in forecast_weights:
            raise ValidationError(
                f"missing weight for horizon day {horizon} (required 1..{days})",
                argument="forecast_weights",
            )
        raw_w = forecast_weights[horizon]
        if isinstance(raw_w, (bool, np.bool_)) or not isinstance(
            raw_w, (int, float, np.integer, np.floating)
        ):
            raise ValidationError(
                f"weight for horizon {horizon} must be a finite float in [0.0, 1.0]",
                argument="forecast_weights",
            )
        weight = float(raw_w)
        if not math.isfinite(weight) or not (0.0 <= weight <= 1.0):
            raise ValidationError(
                f"weight for horizon {horizon} must lie in [0.0, 1.0]",
                argument="forecast_weights",
            )
        validated[horizon] = weight
    return validated


def _validate_aligned_daily_provenance(
    provenance: tuple[ProvenanceEntry, ...],
) -> None:
    """Enforce fail-closed daily-sum forecast provenance for ``event_aligned=True``."""
    if not provenance:
        raise ValidationError(
            "provenance must be non-empty and identify a recognized daily-sum "
            "forecast source when event_aligned=True",
            argument="provenance",
        )
    has_recognized_daily = False
    for entry in provenance:
        normalized = entry.source.strip().lower()
        if normalized in _MAX_HOURLY_FORECAST_SOURCES:
            raise ValidationError(
                f"provenance source {entry.source!r} is an Open-Meteo max-hourly "
                "forecast and cannot be used with event_aligned=True",
                argument="provenance",
            )
        if normalized in _RECOGNIZED_DAILY_SUM_FORECAST_SOURCES:
            has_recognized_daily = True
    if not has_recognized_daily:
        accepted = ", ".join(sorted(_RECOGNIZED_DAILY_SUM_FORECAST_SOURCES))
        raise ValidationError(
            "provenance must include a recognized daily-sum forecast source "
            f"when event_aligned=True (accepted: {accepted})",
            argument="provenance",
        )


def _validate_rain_prob_event_mode(
    forecast: pd.DataFrame,
    *,
    min_mm: float,
    daily_prob_threshold_mm: float | None,
    event_aligned: bool,
    provenance: tuple[ProvenanceEntry, ...],
) -> tuple[str, str, str]:
    """Validate ``event_aligned`` contract and return ``(column, event, method)``."""
    if not event_aligned:
        if daily_prob_threshold_mm is not None:
            _validate_positive_float(
                daily_prob_threshold_mm, argument="daily_prob_threshold_mm"
            )
        if "precip_prob_pct" not in forecast.columns:
            raise ValidationError(
                "forecast must contain column 'precip_prob_pct' in default mode",
                argument="forecast",
            )
        return (
            "precip_prob_pct",
            _OPEN_METEO_FORECAST_EVENT,
            _EXPERIMENTAL_RAIN_PROB_METHOD,
        )

    if daily_prob_threshold_mm is None:
        raise ValidationError(
            "daily_prob_threshold_mm is required when event_aligned=True",
            argument="daily_prob_threshold_mm",
        )
    threshold = _validate_positive_float(
        daily_prob_threshold_mm, argument="daily_prob_threshold_mm"
    )
    if not math.isclose(threshold, min_mm, rel_tol=0.0, abs_tol=1e-9):
        raise ValidationError(
            f"daily_prob_threshold_mm ({threshold}) must match min_mm ({min_mm}) "
            "when event_aligned=True",
            argument="daily_prob_threshold_mm",
        )
    if "daily_precip_prob_pct" not in forecast.columns:
        raise ValidationError(
            "forecast must contain column 'daily_precip_prob_pct' when event_aligned=True",
            argument="forecast",
        )
    _validate_aligned_daily_provenance(provenance)
    event_label = f"daily_sum_ge_{threshold}mm"
    return "daily_precip_prob_pct", event_label, _ALIGNED_RAIN_PROB_METHOD


def _extract_forecast_prob_map(
    forecast: pd.DataFrame,
    *,
    prob_column: str,
) -> tuple[dict[date, float], date]:
    """Normalize forecast dates and extract validated ``date -> pct`` mapping.

    Finite values must lie in ``[0.0, 100.0]`` (else :class:`ValidationError`).
    Non-finite entries (``NaN``, ``+inf``, ``-inf``) are preserved so
    :func:`rain_probability` excludes them cleanly per ``FR-WE-67``.
    """
    work = _extract_sorted_daily_frame(forecast)
    if len(work) == 0:
        raise DataError(
            "Forecast DataFrame is empty.",
            required_count=1,
            available_count=0,
        )
    raw_col = work[prob_column]
    if pd.api.types.is_bool_dtype(raw_col.dtype) or (
        raw_col.dtype == object and any(isinstance(v, bool) for v in raw_col)
    ):
        raise ValidationError(
            f"forecast column '{prob_column}' must contain numeric values, not booleans",
            argument="forecast",
        )
    try:
        numeric = pd.to_numeric(raw_col, errors="raise").astype("float64")
    except (TypeError, ValueError) as exc:
        raise ValidationError(
            f"forecast column '{prob_column}' contains non-numeric values",
            argument="forecast",
        ) from exc

    arr = numeric.to_numpy(dtype=np.float64, copy=False)
    finite = arr[np.isfinite(arr)]
    if finite.size and ((finite < 0.0).any() or (finite > 100.0).any()):
        raise ValidationError(
            f"finite values in forecast column '{prob_column}' must lie in [0.0, 100.0]",
            argument="forecast",
        )

    dates = [ts.date() for ts in work.index]
    prob_map = {day: float(val) for day, val in zip(dates, arr.tolist(), strict=True)}
    return prob_map, dates[0]


def _resolve_initial_markov_state(
    values: NDArray[np.float64],
    *,
    min_mm: float,
    markov: MarkovResult,
) -> NDArray[np.float64]:
    """Determine initial ``[p_dry, p_wet]`` state from the latest finite day."""
    finite = values[~np.isnan(values)]
    last_is_wet = bool(finite[-1] >= min_mm)
    if last_is_wet:
        if (markov.p_wet_dry + markov.p_wet_wet) <= 0.0:
            raise DataError(
                "Historical precipitation has no observed outgoing transitions from a wet day."
            )
        return np.array([0.0, 1.0], dtype=np.float64)
    if (markov.p_dry_dry + markov.p_dry_wet) <= 0.0:
        raise DataError(
            "Historical precipitation has no observed outgoing transitions from a dry day."
        )
    return np.array([1.0, 0.0], dtype=np.float64)


def _propagate_rain_horizons(
    *,
    prob_map: Mapping[date, float],
    issue_day: date,
    days: int,
    weights: Mapping[int, float],
    initial_state: NDArray[np.float64],
    markov: MarkovResult,
) -> tuple[DailyRainProb, ...]:
    """Propagate pure ``p_0 @ P**k`` Markov steps and blend forecast horizons ``J+1..J+days``."""
    target_dates = [issue_day + timedelta(days=k) for k in range(1, days + 1)]
    missing_dates = [d for d in target_dates if d not in prob_map]
    if missing_dates:
        missing_iso = ", ".join(d.isoformat() for d in missing_dates)
        raise DataError(
            f"Forecast is missing {len(missing_dates)} required horizon date(s) "
            f"for J+1..J+{days} from issue_date {issue_day.isoformat()}: {missing_iso}.",
            required_count=days,
            available_count=days - len(missing_dates),
            missing_count=len(missing_dates),
        )

    matrix = np.array(
        [
            [markov.p_dry_dry, markov.p_dry_wet],
            [markov.p_wet_dry, markov.p_wet_wet],
        ],
        dtype=np.float64,
    )
    state = initial_state.copy()
    horizons: list[DailyRainProb] = []
    for k, valid_day in enumerate(target_dates, start=1):
        # Pure k-step Markov propagation; blended score is never fed back into state.
        state = state @ matrix
        markov_prob = min(max(float(state[1]), 0.0), 1.0)
        raw_pct = prob_map[valid_day]
        if math.isfinite(raw_pct):
            fc_val = raw_pct / 100.0
            fc_prob: float | None = fc_val
            w_fc = float(weights[k])
            blended = min(
                max(w_fc * fc_val + (1.0 - w_fc) * markov_prob, 0.0),
                1.0,
            )
        else:
            fc_prob = None
            w_fc = 0.0
            blended = markov_prob
        horizons.append(
            DailyRainProb(
                horizon_days=k,
                valid_date=valid_day,
                prob=blended,
                forecast_prob=fc_prob,
                markov_prob=markov_prob,
                forecast_weight=w_fc,
            )
        )
    return tuple(horizons)


def rain_probability(
    forecast: pd.DataFrame,
    historical_precip_mm: pd.Series,
    *,
    days: int = 1,
    min_mm: float = 1.0,
    daily_prob_threshold_mm: float | None = None,
    event_aligned: bool = False,
    forecast_weights: Mapping[int, float] | None = None,
    issue_date: DateInput | None = None,
    issued_at_utc: datetime | None = None,
    provenance: tuple[ProvenanceEntry, ...] = (),
    simulated: bool = False,
) -> RainProbResult:
    """Compute bounded ``J+1..J+days`` rain-risk scores combining forecast and Markov.

    Implements ``DE-6-A``, ``FR-WE-66``, ``FR-WE-67``, and ``FR-MA-39``:

    - Evaluates strictly future horizons ``J+1..J+days`` (``days`` in ``1..7``,
      never ``J+0``).
    - Propagates pure multi-step Markov daily-sum probabilities
      ``p_markov(k) = (p_0 @ P**k)[wet]`` from the last finite observed day
      without ever feeding blended scores back into the chain or falling back
      to ``0.5/0.5`` (``DataError`` when historical transitions ``< 30``).
    - Excludes missing or non-finite (``NaN``, ``+/-inf``) forecast entries per
      horizon (``forecast_prob=None``, ``forecast_weight=0.0``,
      ``prob=markov_prob``) so missing forecasts never inflate risk to ``1.0``
      (``FR-WE-67``).
    - In default mode (``event_aligned=False``), consumes ``precip_prob_pct``
      (Open-Meteo ``v1/forecast`` max-hourly ``> 0.1 mm``) and emits an explicit
      experimental score (``experimental=True``, ``calibrated=False``,
      ``event_aligned=False``).
    - Opt-in ``event_aligned=True`` requires column ``daily_precip_prob_pct``,
      explicit ``daily_prob_threshold_mm == min_mm``, and fail-closed
      provenance containing at least one recognized daily-sum forecast source
      (``"open-meteo-ensemble-daily"``, ``"ecmwf-ens-daily"``,
      ``"noaa-gefs-daily"``, or ``"meteo-benin-daily-calibrated"``) while
      excluding Open-Meteo ``v1/forecast`` max-hourly sources.

    Args:
        forecast: Daily forecast :class:`pandas.DataFrame` indexed by dates or
            containing a ``"date"`` column. Never mutated.
        historical_precip_mm: Historical daily precipitation
            :class:`pandas.Series` (``mm/day``) with at least 30 valid
            consecutive transitions. Never mutated.
        days: Number of future days ``J+1..J+days`` to evaluate (``1..7``).
            Defaults to ``1``.
        min_mm: Positive daily precipitation threshold (``mm``) defining a wet
            day in the Markov chain. Defaults to ``1.0``.
        daily_prob_threshold_mm: Required threshold (``mm``) matching ``min_mm``
            when ``event_aligned=True``.
        event_aligned: Opt-in flag certifying that ``daily_precip_prob_pct``
            matches the Markov event ``daily_sum_ge_{min_mm}mm``. Defaults to
            ``False``.
        forecast_weights: Optional per-horizon weights in ``[0.0, 1.0]``
            covering ``1..days``. Defaults to :data:`PROVISIONAL_FORECAST_WEIGHTS`.
        issue_date: Optional reference date ``J+0``. Defaults to
            ``issued_at_utc`` in Benin local time if provided, else the first
            calendar date in ``forecast``.
        issued_at_utc: Optional timezone-aware UTC forecast issuance timestamp.
        provenance: Optional tuple of UTC :class:`ProvenanceEntry` records.
        simulated: Whether any contributing input was synthetically generated.

    Returns:
        Immutable :class:`RainProbResult` subclassing
        :class:`kadi._types.RainProbabilityResult`.

    Raises:
        ValidationError: If any argument, weight, probability domain, or
            ``event_aligned=True`` precondition is invalid.
        DataError: If forecast horizons are missing or historical Markov
            transitions are insufficient.

    Example:
        >>> import pandas as pd
        >>> hist = pd.Series([0.0, 5.0] * 25, index=pd.date_range("2026-01-01", periods=50, freq="D"))
        >>> fc = pd.DataFrame(
        ...     {"precip_prob_pct": [10.0, 80.0, 40.0]},
        ...     index=pd.date_range("2026-02-20", periods=3, freq="D"),
        ... )
        >>> res = rain_probability(fc, hist, days=2)
        >>> (res.days, res.experimental, res.event_aligned, res.markov_event)
        (2, True, False, 'daily_sum_ge_1.0mm')
    """
    n_days = _validate_int_bounds(
        days,
        minimum=_MIN_RAIN_PROB_DAYS,
        maximum=_MAX_RAIN_PROB_DAYS,
        argument="days",
    )
    threshold = _validate_positive_float(min_mm, argument="min_mm")
    if not isinstance(event_aligned, bool):
        raise ValidationError("must be a boolean", argument="event_aligned")
    prov_entries, effective_simulated = _validate_provenance_and_simulated(
        provenance, simulated
    )
    weights = _validate_forecast_weights(forecast_weights, days=n_days)

    resolved_issued_at: datetime | None = None
    if issued_at_utc is not None:
        if not isinstance(issued_at_utc, datetime) or issued_at_utc.tzinfo is None:
            raise ValidationError(
                "must be a timezone-aware datetime", argument="issued_at_utc"
            )
        resolved_issued_at = issued_at_utc.astimezone(UTC)

    if not isinstance(forecast, pd.DataFrame):
        raise ValidationError("must be a pandas.DataFrame", argument="forecast")

    prob_column, forecast_event, method = _validate_rain_prob_event_mode(
        forecast,
        min_mm=threshold,
        daily_prob_threshold_mm=daily_prob_threshold_mm,
        event_aligned=event_aligned,
        provenance=prov_entries,
    )
    prob_map, first_forecast_day = _extract_forecast_prob_map(
        forecast, prob_column=prob_column
    )

    if issue_date is not None:
        resolved_issue_day = _parse_calendar_date(issue_date, argument="issue_date")
    elif resolved_issued_at is not None:
        resolved_issue_day = resolved_issued_at.astimezone(_BENIN_TZ).date()
    else:
        resolved_issue_day = first_forecast_day

    hist_values, _ = _prepare_numeric_series(
        historical_precip_mm,
        argument="historical_precip_mm",
        require_dates=False,
        require_non_negative=True,
        reindex_daily=True,
    )
    markov = _compute_markov_from_values(
        hist_values,
        threshold=threshold,
        min_trans=_DEFAULT_MARKOV_MIN_TRANSITIONS,
        prov_entries=prov_entries,
        effective_simulated=effective_simulated,
    )
    initial_state = _resolve_initial_markov_state(
        hist_values, min_mm=threshold, markov=markov
    )
    horizons = _propagate_rain_horizons(
        prob_map=prob_map,
        issue_day=resolved_issue_day,
        days=n_days,
        weights=weights,
        initial_state=initial_state,
        markov=markov,
    )

    return RainProbResult(
        tomorrow=horizons[0].prob,
        days=n_days,
        simulated=effective_simulated,
        input_provenance=prov_entries,
        horizons=horizons,
        min_mm=threshold,
        issued_at_utc=resolved_issued_at,
        method=method,
        forecast_event=forecast_event,
        event_aligned=event_aligned,
        calibrated=False,
        experimental=True,
    )
