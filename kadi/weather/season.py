"""Agricultural growing-season onset and cessation detection for ``kadi.weather``.

Provides pure, deterministic, network-free functions for estimating seasonal
rainfall onset (:func:`onset`) and cessation (:func:`cessation`) across Benin's
agroclimatic regimes (``FR-WE-30`` to ``FR-WE-36``, ``CR-0002``, ``CR-0003``):

- **Unimodal regime (North Benin):** Sivakumar (1988) search from May 1
  (``>= 20.0 mm`` over 3 consecutive days without a dry spell exceeding 7
  consecutive days ``< 1.0 mm`` in the following 30 days).
- **Bimodal and transitional regimes (South and Centre Benin):** progressive
  cumulative Walter (1967) (``>= 50.8 mm``) and Anyadike (1993) (``>= 8.3 %``
  of seasonal window rainfall) hybrid midpoint across ``S1`` (Jan 1 to Jul 31)
  and ``S2`` (Aug 1 to Dec 31).
- **Cessation:** backward cumulative rainfall sum from window end with a
  ``20.0 mm`` threshold and strict chronological invariant
  ``cessation >= onset`` per season.
- **Climatological reliability:** complete calendar-year count (``365`` or
  ``366`` valid non-``NaN`` days) with ``reliable = (years_count >= 30)``.
"""

from __future__ import annotations

import calendar
import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

import numpy as np
import pandas as pd

from kadi._types import ProvenanceEntry
from kadi.errors import DataError, ValidationError
from kadi.weather.location import AgroclimaticZone, Location, RainfallRegime
from kadi.weather.series import (
    _coerce_float64_column,
    _normalize_datetime_index,
    _parse_date_sequence,
)

__all__ = [
    "CessationResult",
    "OnsetResult",
    "cessation",
    "onset",
]

_RELIABLE_YEARS_MIN = 30
_S1_WINDOW = ((1, 1), (7, 31))
_S2_WINDOW = ((8, 1), (12, 31))
_UNIMODAL_CESSATION_WINDOW = ((1, 1), (12, 31))


@dataclass(frozen=True, slots=True)
class OnsetResult:
    """Immutable seasonal rainfall onset detection result (``FR-WE-33``, ``FR-WE-74``).

    Attributes:
        onset_1: Detected onset date of the primary rainy season (or ``None``).
        onset_2: Detected onset date of the secondary rainy season in bimodal or
            transitional regimes (always ``None`` in unimodal regimes).
        year: Target calendar year evaluated.
        algorithm: Onset algorithm applied (``"sivakumar"`` or ``"walter_anyadike"``).
        zone: Agroclimatic zone of the locality.
        regime: Rainfall regime of the locality.
        years_count: Number of complete calendar years available in the input series.
        reliable: ``True`` when ``years_count >= 30`` (WMO normal standard).
        simulated: ``True`` if synthetic/simulated inputs contributed to this result.
        input_provenance: Tuple of UTC provenance records for the input series.
    """

    onset_1: date | None
    onset_2: date | None
    year: int
    algorithm: Literal["sivakumar", "walter_anyadike"]
    zone: AgroclimaticZone
    regime: RainfallRegime
    years_count: int
    reliable: bool
    simulated: bool
    input_provenance: tuple[ProvenanceEntry, ...]


@dataclass(frozen=True, slots=True)
class CessationResult:
    """Immutable seasonal rainfall cessation result (``FR-WE-34``, ``FR-WE-35``).

    Attributes:
        cessation_1: Detected cessation date of the primary season (or ``None``).
        cessation_2: Detected cessation date of the secondary season (always
            ``None`` in unimodal regimes).
        duration_days_1: Season length ``(cessation_1 - onset_1).days`` when
            both dates exist and satisfy ``cessation_1 >= onset_1``; else ``None``.
        duration_days_2: Season length ``(cessation_2 - onset_2).days`` when
            both dates exist and satisfy ``cessation_2 >= onset_2``; else ``None``.
        year: Target calendar year evaluated.
        total_rainfall_mm: Sum of observed daily rainfall (``mm``) in ``year``
            (``NaN`` if all observations in ``year`` are missing).
        zone: Agroclimatic zone of the locality.
        regime: Rainfall regime of the locality.
        years_count: Number of complete calendar years available in the input series.
        reliable: ``True`` when ``years_count >= 30`` (WMO normal standard).
        simulated: ``True`` if synthetic/simulated inputs contributed to this result.
        input_provenance: Tuple of UTC provenance records for the input series.
    """

    cessation_1: date | None
    cessation_2: date | None
    duration_days_1: int | None
    duration_days_2: int | None
    year: int
    total_rainfall_mm: float
    zone: AgroclimaticZone
    regime: RainfallRegime
    years_count: int
    reliable: bool
    simulated: bool
    input_provenance: tuple[ProvenanceEntry, ...]


def _validate_location(location: object) -> Location:
    """Validate that ``location`` is a :class:`Location` instance."""
    if not isinstance(location, Location):
        raise ValidationError(
            "must be a valid kadi.weather.Location instance",
            argument="location",
        )
    return location


def _validate_provenance_and_simulated(
    provenance: Sequence[ProvenanceEntry],
    simulated: bool,
) -> tuple[tuple[ProvenanceEntry, ...], bool]:
    """Validate provenance entries and compute viral simulation status (``CC-05``)."""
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
    """Validate a finite strictly positive float (rejecting booleans)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError("must be a finite positive number", argument=argument)
    result = float(value)
    if not math.isfinite(result) or result <= 0.0:
        raise ValidationError("must be a finite positive number", argument=argument)
    return result


def _validate_int_min(value: object, *, minimum: int, argument: str) -> int:
    """Validate a strict integer ``>= minimum`` (rejecting booleans)."""
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValidationError(
            f"must be an integer >= {minimum}",
            argument=argument,
        )
    return value


def _validate_month_day(
    value: object,
    *,
    year: int,
    argument: str,
) -> date:
    """Validate a ``(month, day)`` tuple and return the date in ``year``."""
    if not isinstance(value, tuple) or len(value) != 2:
        raise ValidationError(
            "must be a (month, day) tuple of integers",
            argument=argument,
        )
    month, day = value
    if (
        isinstance(month, bool)
        or isinstance(day, bool)
        or not isinstance(month, int)
        or not isinstance(day, int)
    ):
        raise ValidationError(
            "must be a (month, day) tuple of integers",
            argument=argument,
        )
    try:
        return date(year, month, day)
    except ValueError as exc:
        raise ValidationError(
            f"invalid calendar (month, day) ({month}, {day}) for year {year}",
            argument=argument,
        ) from exc


def _prepare_daily_precip_series(precip_mm: object) -> pd.Series:
    """Validate and normalize a daily precipitation series without mutating input."""
    if not isinstance(precip_mm, pd.Series):
        raise ValidationError(
            "must be a pandas.Series of daily precipitation in mm",
            argument="precip_mm",
        )
    if len(precip_mm) == 0:
        raise DataError(
            "Precipitation series is empty.",
            required_count=1,
            available_count=0,
        )

    if isinstance(precip_mm.index, pd.DatetimeIndex):
        date_index = _normalize_datetime_index(precip_mm.index)
    elif pd.api.types.is_numeric_dtype(precip_mm.index) or pd.api.types.is_bool_dtype(
        precip_mm.index
    ):
        raise ValidationError(
            "precip_mm must have a DatetimeIndex or parseable ISO date index",
            argument="precip_mm",
        )
    else:
        date_index = _parse_date_sequence(precip_mm.index.tolist())

    if date_index.has_duplicates:
        raise ValidationError(
            "duplicate calendar dates are not allowed in precip_mm",
            argument="precip_mm",
        )

    numeric = _coerce_float64_column(precip_mm.copy(deep=True), column="precip_mm")
    arr = numeric.to_numpy(dtype=np.float64, copy=False)
    finite = arr[~np.isnan(arr)]
    if finite.size and (finite < 0.0).any():
        raise ValidationError(
            "precip_mm must be >= 0.0 mm",
            argument="precip_mm",
        )

    normalized = pd.Series(
        arr.copy(), index=date_index, name="precip_mm", dtype="float64"
    )
    return normalized.sort_index()


def _resolve_target_year(series: pd.Series, year: int | None) -> int:
    """Resolve and validate the target calendar year present in ``series``."""
    if year is None:
        return int(series.index[-1].year)
    if isinstance(year, bool) or not isinstance(year, int) or not (1 <= year <= 9999):
        raise ValidationError(
            "must be a valid calendar year integer",
            argument="year",
        )
    has_year = bool((series.index.year == year).any())
    if not has_year:
        raise DataError(
            f"No precipitation observations available for year {year}.",
            required_count=1,
            available_count=0,
        )
    return year


def _count_complete_calendar_years(series: pd.Series) -> int:
    """Count calendar years with complete non-``NaN`` daily coverage (``FR-WE-36``)."""
    complete = 0
    for yr, group in series.groupby(series.index.year):
        year_int = int(yr)
        expected_days = 366 if calendar.isleap(year_int) else 365
        if len(group) == expected_days and bool(group.notna().all()):
            complete += 1
    return complete


def _window_daily_grid(
    series: pd.Series,
    win_start: date,
    win_end: date,
) -> tuple[pd.DatetimeIndex, np.ndarray]:
    """Reindex ``series`` onto a continuous daily calendar grid for ``[win_start, win_end]``."""
    grid = pd.date_range(pd.Timestamp(win_start), pd.Timestamp(win_end), freq="D")
    aligned = series.reindex(grid)
    return grid, aligned.to_numpy(dtype=np.float64, copy=False)


def _max_consecutive_dry_days(values: np.ndarray, *, dry_day_mm: float) -> int:
    """Return the maximum consecutive run length where ``value < dry_day_mm``."""
    max_run = 0
    current = 0
    for val in values:
        if val < dry_day_mm:
            current += 1
            if current > max_run:
                max_run = current
        else:
            current = 0
    return max_run


def _detect_sivakumar_onset(
    series: pd.Series,
    *,
    year: int,
    search_start: date,
    trigger_mm: float,
    trigger_days: int,
    dry_window_days: int,
    max_dry_spell_days: int,
    dry_day_mm: float,
) -> date | None:
    """Detect unimodal onset using Sivakumar (1988) strictly inside ``year``."""
    win_end = date(year, 12, 31)
    grid, values = _window_daily_grid(series, search_start, win_end)
    total_days = len(values)
    last_start = total_days - trigger_days - dry_window_days
    if last_start < 0:
        return None

    for idx in range(last_start + 1):
        trigger = values[idx : idx + trigger_days]
        if np.isnan(trigger).any() or float(trigger.sum()) < trigger_mm:
            continue
        post = values[idx + trigger_days : idx + trigger_days + dry_window_days]
        if np.isnan(post).any():
            continue
        if _max_consecutive_dry_days(post, dry_day_mm=dry_day_mm) <= max_dry_spell_days:
            ts = grid[idx]
            return date(int(ts.year), int(ts.month), int(ts.day))
    return None


def _progressive_cumulative_date(
    year: int,
    monthly_totals: Sequence[tuple[int, int, float]],
    target_mm: float,
) -> date | None:
    """Interpolate onset day in the first month where progressive cumulative sum >= target."""
    accum_prior = 0.0
    for month, days_in_month, month_precip in monthly_totals:
        if month_precip > 0.0 and accum_prior + month_precip >= target_mm:
            raw_day = days_in_month * ((target_mm - accum_prior) / month_precip)
            day = max(1, min(days_in_month, int(raw_day)))
            return date(year, month, day)
        accum_prior += month_precip
    return None


def _detect_walter_anyadike_window(
    series: pd.Series,
    *,
    year: int,
    win_start: date,
    win_end: date,
    walter_threshold_mm: float,
    anyadike_fraction: float,
) -> date | None:
    """Detect bimodal/transitional onset in one window via progressive Walter-Anyadike.

    Requires complete non-``NaN`` daily observations across ``[win_start, win_end]``
    and total window precipitation ``>= walter_threshold_mm`` so dry seasons
    without a real onset return ``None`` (``FR-WE-31``, ``FR-WE-32``, ``CR-0003``).
    """
    grid, values = _window_daily_grid(series, win_start, win_end)
    if values.size == 0 or np.isnan(values).any():
        return None

    window_total = float(values.sum())
    if window_total < walter_threshold_mm:
        return None

    monthly_totals: list[tuple[int, int, float]] = []
    for month in range(win_start.month, win_end.month + 1):
        mask = grid.month == month
        days_in_month = calendar.monthrange(year, month)[1]
        monthly_totals.append((month, days_in_month, float(values[mask].sum())))

    walter_date = _progressive_cumulative_date(
        year, monthly_totals, walter_threshold_mm
    )
    anyadike_date = _progressive_cumulative_date(
        year, monthly_totals, window_total * anyadike_fraction
    )
    if walter_date is None or anyadike_date is None:
        return None

    doy_w = walter_date.timetuple().tm_yday
    doy_a = anyadike_date.timetuple().tm_yday
    mean_doy = (doy_w + doy_a) // 2
    return date(year, 1, 1) + timedelta(days=mean_doy - 1)


def _backward_cessation_in_window(
    series: pd.Series,
    *,
    win_start: date,
    win_end: date,
    threshold_mm: float,
    season_onset: date | None,
) -> tuple[date | None, int | None]:
    """Compute backward cumulative cessation date and enforce ``cessation >= onset``."""
    grid, values = _window_daily_grid(series, win_start, win_end)
    remaining = 0.0
    candidate: date | None = None

    for idx in range(len(values) - 1, -1, -1):
        val = float(values[idx])
        if math.isnan(val):
            return None, None
        remaining += val
        if remaining >= threshold_mm:
            ts = grid[idx]
            candidate = date(int(ts.year), int(ts.month), int(ts.day))
            break

    if candidate is None:
        return None, None
    if season_onset is None:
        return candidate, None
    if candidate < season_onset:
        return None, None
    return candidate, (candidate - season_onset).days


def _validate_onset_result_arg(
    onset_result: object,
    *,
    year: int,
    location: Location,
) -> OnsetResult:
    """Validate caller-supplied ``onset_result`` matches ``year`` and ``location``."""
    if not isinstance(onset_result, OnsetResult):
        raise ValidationError(
            "must be an OnsetResult instance or None",
            argument="onset_result",
        )
    if onset_result.year != year:
        raise ValidationError(
            f"onset_result.year ({onset_result.year}) does not match target year ({year})",
            argument="onset_result",
        )
    if onset_result.zone != location.zone or onset_result.regime != location.regime:
        raise ValidationError(
            "onset_result zone/regime does not match location",
            argument="onset_result",
        )
    return onset_result


def _merge_provenance(
    primary: tuple[ProvenanceEntry, ...],
    secondary: tuple[ProvenanceEntry, ...],
) -> tuple[ProvenanceEntry, ...]:
    """Combine provenance tuples preserving order without exact duplicates."""
    if not primary:
        return secondary
    if not secondary:
        return primary
    extras = tuple(entry for entry in secondary if entry not in primary)
    return primary + extras


def onset(
    precip_mm: pd.Series,
    location: Location,
    *,
    year: int | None = None,
    provenance: tuple[ProvenanceEntry, ...] = (),
    simulated: bool = False,
    sivakumar_start: tuple[int, int] = (5, 1),
    sivakumar_trigger_mm: float = 20.0,
    sivakumar_trigger_days: int = 3,
    sivakumar_dry_window_days: int = 30,
    sivakumar_max_dry_spell_days: int = 7,
    sivakumar_dry_day_mm: float = 1.0,
    walter_threshold_mm: float = 50.8,
    anyadike_fraction: float = 0.083,
) -> OnsetResult:
    """Detect rainy-season onset dates for a validated Benin locality.

    Applies Sivakumar (1988) for ``unimodal`` regimes (North Benin) and
    progressive cumulative Walter (1967) / Anyadike (1993) across ``S1``
    (Jan 1 to Jul 31) and ``S2`` (Aug 1 to Dec 31) for ``bimodal`` (South)
    and ``transitional`` (Centre) regimes (``FR-WE-30`` to ``FR-WE-33``,
    ``FR-WE-36``).

    Args:
        precip_mm: Daily precipitation series in millimetres with a
            ``DatetimeIndex`` or parseable ISO date index. Missing values
            (``NaN``) are preserved and never converted to ``0.0 mm``.
        location: Validated immutable :class:`Location` instance.
        year: Calendar year to evaluate. Defaults to the last year in
            ``precip_mm``.
        provenance: Optional tuple of UTC :class:`ProvenanceEntry` metadata.
        simulated: Whether input data is synthetic/simulated (propagated virally
            from ``provenance`` per ``CC-05``).
        sivakumar_start: ``(month, day)`` search start date for Sivakumar.
        sivakumar_trigger_mm: Minimum rainfall sum (mm) over
            ``sivakumar_trigger_days``.
        sivakumar_trigger_days: Consecutive trigger days for Sivakumar.
        sivakumar_dry_window_days: Post-trigger dry-spell check window (days).
        sivakumar_max_dry_spell_days: Maximum consecutive dry days allowed.
        sivakumar_dry_day_mm: Daily threshold (mm) below which a day is dry.
        walter_threshold_mm: Progressive cumulative rainfall threshold (mm) for
            Walter (1967).
        anyadike_fraction: Fractional seasonal cumulative rainfall threshold in
            ``(0.0, 1.0]`` for Anyadike (1993).

    Returns:
        Immutable :class:`OnsetResult` with detected onset date(s), algorithm,
        agroclimatic metadata, climatological reliability, and provenance.

    Raises:
        ValidationError: If any argument or precipitation value is invalid.
        DataError: If ``precip_mm`` is empty or contains no rows for ``year``.

    Example:
        >>> import pandas as pd
        >>> from kadi.weather.location import Location
        >>> from kadi.weather.season import onset
        >>> loc = Location(lat=9.3372, lon=2.6303, name="Parakou")
        >>> idx = pd.date_range("2025-05-01", periods=35, freq="D")
        >>> rain = pd.Series([10.0, 8.0, 5.0] + [2.0] * 32, index=idx)
        >>> res = onset(rain, loc, year=2025)
        >>> (res.onset_1.isoformat(), res.onset_2, res.algorithm, res.reliable)
        ('2025-05-01', None, 'sivakumar', False)
    """
    loc = _validate_location(location)
    prov_tuple, effective_simulated = _validate_provenance_and_simulated(
        provenance, simulated
    )
    trigger_mm = _validate_positive_float(
        sivakumar_trigger_mm, argument="sivakumar_trigger_mm"
    )
    trigger_days = _validate_int_min(
        sivakumar_trigger_days, minimum=1, argument="sivakumar_trigger_days"
    )
    dry_window_days = _validate_int_min(
        sivakumar_dry_window_days, minimum=1, argument="sivakumar_dry_window_days"
    )
    max_dry_spell = _validate_int_min(
        sivakumar_max_dry_spell_days,
        minimum=0,
        argument="sivakumar_max_dry_spell_days",
    )
    dry_day_mm = _validate_positive_float(
        sivakumar_dry_day_mm, argument="sivakumar_dry_day_mm"
    )
    walter_mm = _validate_positive_float(
        walter_threshold_mm, argument="walter_threshold_mm"
    )
    anyadike_frac = _validate_positive_float(
        anyadike_fraction, argument="anyadike_fraction"
    )
    if anyadike_frac > 1.0:
        raise ValidationError(
            "must lie in (0.0, 1.0]",
            argument="anyadike_fraction",
        )

    series = _prepare_daily_precip_series(precip_mm)
    target_year = _resolve_target_year(series, year)
    search_start = _validate_month_day(
        sivakumar_start, year=target_year, argument="sivakumar_start"
    )
    years_count = _count_complete_calendar_years(series)
    reliable = years_count >= _RELIABLE_YEARS_MIN

    if loc.regime == "unimodal":
        onset_1 = _detect_sivakumar_onset(
            series,
            year=target_year,
            search_start=search_start,
            trigger_mm=trigger_mm,
            trigger_days=trigger_days,
            dry_window_days=dry_window_days,
            max_dry_spell_days=max_dry_spell,
            dry_day_mm=dry_day_mm,
        )
        return OnsetResult(
            onset_1=onset_1,
            onset_2=None,
            year=target_year,
            algorithm="sivakumar",
            zone=loc.zone,
            regime=loc.regime,
            years_count=years_count,
            reliable=reliable,
            simulated=effective_simulated,
            input_provenance=prov_tuple,
        )

    s1_start = date(target_year, _S1_WINDOW[0][0], _S1_WINDOW[0][1])
    s1_end = date(target_year, _S1_WINDOW[1][0], _S1_WINDOW[1][1])
    s2_start = date(target_year, _S2_WINDOW[0][0], _S2_WINDOW[0][1])
    s2_end = date(target_year, _S2_WINDOW[1][0], _S2_WINDOW[1][1])

    onset_1 = _detect_walter_anyadike_window(
        series,
        year=target_year,
        win_start=s1_start,
        win_end=s1_end,
        walter_threshold_mm=walter_mm,
        anyadike_fraction=anyadike_frac,
    )
    onset_2 = _detect_walter_anyadike_window(
        series,
        year=target_year,
        win_start=s2_start,
        win_end=s2_end,
        walter_threshold_mm=walter_mm,
        anyadike_fraction=anyadike_frac,
    )
    return OnsetResult(
        onset_1=onset_1,
        onset_2=onset_2,
        year=target_year,
        algorithm="walter_anyadike",
        zone=loc.zone,
        regime=loc.regime,
        years_count=years_count,
        reliable=reliable,
        simulated=effective_simulated,
        input_provenance=prov_tuple,
    )


def cessation(
    precip_mm: pd.Series,
    location: Location,
    *,
    year: int | None = None,
    onset_result: OnsetResult | None = None,
    threshold_mm: float = 20.0,
    provenance: tuple[ProvenanceEntry, ...] = (),
    simulated: bool = False,
) -> CessationResult:
    """Detect rainy-season cessation dates by backward cumulative rainfall sum.

    Computes the latest date in each seasonal window from which remaining
    rainfall up to window end is at least ``threshold_mm`` (default ``20.0 mm``),
    enforcing the chronological invariant ``cessation >= onset`` for every
    season (``FR-WE-34``, ``FR-WE-35``, ``FR-WE-36``).

    Args:
        precip_mm: Daily precipitation series in millimetres.
        location: Validated immutable :class:`Location` instance.
        year: Target calendar year. Defaults to the last year in ``precip_mm``.
        onset_result: Optional precomputed :class:`OnsetResult` for ``year`` and
            ``location``. When ``None``, :func:`onset` is computed automatically
            to enforce ``cessation >= onset`` and compute ``duration_days``.
        threshold_mm: Remaining cumulative rainfall threshold in mm (``> 0``).
        provenance: Optional tuple of UTC :class:`ProvenanceEntry` metadata.
        simulated: Whether input data is synthetic/simulated (propagated virally
            from ``provenance`` and ``onset_result`` per ``CC-05``).

    Returns:
        Immutable :class:`CessationResult` with detected cessation date(s),
        season duration(s), annual rainfall sum, reliability, and provenance.

    Raises:
        ValidationError: If any argument, ``onset_result``, or rainfall value is
            invalid.
        DataError: If ``precip_mm`` is empty or contains no rows for ``year``.

    Example:
        >>> import pandas as pd
        >>> from kadi.weather.location import Location
        >>> from kadi.weather.season import cessation
        >>> loc = Location(lat=9.3372, lon=2.6303, name="Parakou")
        >>> idx = pd.date_range("2025-01-01", "2025-12-31", freq="D")
        >>> rain = pd.Series(0.0, index=idx)
        >>> rain.loc["2025-05-01":"2025-06-15"] = 10.0
        >>> rain.loc["2025-10-10"] = 25.0
        >>> res = cessation(rain, loc, year=2025)
        >>> (res.cessation_1.isoformat(), res.duration_days_1)
        ('2025-10-10', 162)
    """
    loc = _validate_location(location)
    prov_tuple, effective_simulated = _validate_provenance_and_simulated(
        provenance, simulated
    )
    thresh = _validate_positive_float(threshold_mm, argument="threshold_mm")
    series = _prepare_daily_precip_series(precip_mm)
    target_year = _resolve_target_year(series, year)

    if onset_result is None:
        resolved_onset = onset(
            series,
            loc,
            year=target_year,
            provenance=prov_tuple,
            simulated=effective_simulated,
        )
    else:
        resolved_onset = _validate_onset_result_arg(
            onset_result, year=target_year, location=loc
        )

    merged_prov = _merge_provenance(prov_tuple, resolved_onset.input_provenance)
    final_simulated = (
        effective_simulated
        or resolved_onset.simulated
        or any(entry.simulated for entry in merged_prov)
    )
    years_count = _count_complete_calendar_years(series)
    reliable = years_count >= _RELIABLE_YEARS_MIN

    year_values = series[series.index.year == target_year]
    total_rain = (
        float(year_values.sum(skipna=True)) if year_values.notna().any() else math.nan
    )

    if loc.regime == "unimodal":
        win_start = date(
            target_year,
            _UNIMODAL_CESSATION_WINDOW[0][0],
            _UNIMODAL_CESSATION_WINDOW[0][1],
        )
        win_end = date(
            target_year,
            _UNIMODAL_CESSATION_WINDOW[1][0],
            _UNIMODAL_CESSATION_WINDOW[1][1],
        )
        cess_1, dur_1 = _backward_cessation_in_window(
            series,
            win_start=win_start,
            win_end=win_end,
            threshold_mm=thresh,
            season_onset=resolved_onset.onset_1,
        )
        return CessationResult(
            cessation_1=cess_1,
            cessation_2=None,
            duration_days_1=dur_1,
            duration_days_2=None,
            year=target_year,
            total_rainfall_mm=total_rain,
            zone=loc.zone,
            regime=loc.regime,
            years_count=years_count,
            reliable=reliable,
            simulated=final_simulated,
            input_provenance=merged_prov,
        )

    s1_start = date(target_year, _S1_WINDOW[0][0], _S1_WINDOW[0][1])
    s1_end = date(target_year, _S1_WINDOW[1][0], _S1_WINDOW[1][1])
    s2_start = date(target_year, _S2_WINDOW[0][0], _S2_WINDOW[0][1])
    s2_end = date(target_year, _S2_WINDOW[1][0], _S2_WINDOW[1][1])

    cess_1, dur_1 = _backward_cessation_in_window(
        series,
        win_start=s1_start,
        win_end=s1_end,
        threshold_mm=thresh,
        season_onset=resolved_onset.onset_1,
    )
    cess_2, dur_2 = _backward_cessation_in_window(
        series,
        win_start=s2_start,
        win_end=s2_end,
        threshold_mm=thresh,
        season_onset=resolved_onset.onset_2,
    )
    return CessationResult(
        cessation_1=cess_1,
        cessation_2=cess_2,
        duration_days_1=dur_1,
        duration_days_2=dur_2,
        year=target_year,
        total_rainfall_mm=total_rain,
        zone=loc.zone,
        regime=loc.regime,
        years_count=years_count,
        reliable=reliable,
        simulated=final_simulated,
        input_provenance=merged_prov,
    )
