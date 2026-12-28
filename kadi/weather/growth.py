"""Thermal time and growing degree days (GDD) computations for ``kadi.weather``.

Provides pure, deterministic, network-free thermal accumulation
(:func:`growing_degree_days`) and an immutable, source-documented table of crop
thermal parameters (:data:`CROP_PARAMS`) conforming to ``FR-WE-40`` through
``FR-WE-44`` and ``weather-contracts.md``.

Scientific formula (McMaster & Wilhelm, 1997, *Agric. Forest Meteorol.* 87,
291-300):

    ``GDD_day = max(0.0, (Tmin_eff + Tmax_eff) / 2.0 - Tbase)``

where ``Tmin_eff = min(Tmin, t_upper)`` and ``Tmax_eff = min(Tmax, t_upper)``
when an optional upper threshold ``t_upper`` is specified. Missing temperatures
are strictly distinguished from valid temperatures below ``Tbase``
(``FR-WE-44``): missing observations raise :class:`kadi.errors.DataError`
instead of silently contributing ``0.0`` degree-days.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from types import MappingProxyType
from typing import Literal

import numpy as np
import pandas as pd

from kadi._types import DateInput, ProvenanceEntry
from kadi.errors import DataError, ValidationError
from kadi.weather.series import (
    _TEMP_MAX_BOUND_C,
    _TEMP_MIN_BOUND_C,
    _coerce_float64_column,
    _normalize_datetime_index,
    _parse_calendar_date,
    _parse_date_sequence,
)

__all__ = [
    "CROP_PARAMS",
    "CropGrowthParams",
    "GDDResult",
    "growing_degree_days",
]

type GrowthStage = Literal["vegetative", "flowering", "maturity"]

_FLOWERING_PCT_THRESHOLD = 60.0
_MATURITY_PCT_THRESHOLD = 90.0


@dataclass(frozen=True, slots=True)
class CropGrowthParams:
    """Immutable thermal-time parameters for a crop (``FR-WE-41``).

    Attributes:
        crop: Canonical English crop identifier.
        t_base_c: Base temperature in degrees Celsius below which thermal
            development is zero.
        gdd_required: Cumulative growing degree days (``degC.d``) required to
            complete the crop cycle.
        t_upper_c: Optional default upper temperature cap in degrees Celsius
            (``None`` means no default upper cap per ``FR-WE-40``).
        source: Verifiable bibliographic reference and validation status.
    """

    crop: str
    t_base_c: float
    gdd_required: float
    t_upper_c: float | None
    source: str

    def __post_init__(self) -> None:
        """Enforce defensive structural invariants on crop thermal parameters."""
        if not isinstance(self.crop, str) or not self.crop.strip():
            raise ValueError("crop must be a non-empty string.")
        if (
            isinstance(self.t_base_c, bool)
            or not isinstance(self.t_base_c, (int, float))
            or not math.isfinite(float(self.t_base_c))
        ):
            raise ValueError("t_base_c must be a finite number.")
        if (
            isinstance(self.gdd_required, bool)
            or not isinstance(self.gdd_required, (int, float))
            or not math.isfinite(float(self.gdd_required))
            or float(self.gdd_required) <= 0.0
        ):
            raise ValueError("gdd_required must be a finite positive number.")
        if self.t_upper_c is not None:
            if (
                isinstance(self.t_upper_c, bool)
                or not isinstance(self.t_upper_c, (int, float))
                or not math.isfinite(float(self.t_upper_c))
                or float(self.t_upper_c) <= float(self.t_base_c)
            ):
                raise ValueError("t_upper_c must be finite and greater than t_base_c.")
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError("source must be a non-empty string.")


@dataclass(frozen=True, slots=True)
class GDDResult:
    """Immutable growing degree days accumulation result (``FR-WE-42``, ``FR-WE-74``).

    Attributes:
        crop: Canonical English crop identifier.
        start_date: Inclusive start date of the accumulation window.
        end_date: Inclusive end date of the accumulation window.
        gdd_accumulated: Cumulative thermal time in ``degC.d`` (unrounded).
        gdd_required: Target cycle thermal sum in ``degC.d`` from
            :data:`CROP_PARAMS`.
        t_base_c: Base temperature applied in degrees Celsius.
        t_upper_c: Upper temperature cap applied in degrees Celsius, or
            ``None`` when uncapped.
        pct_cycle: Cycle completion percentage in ``[0.0, 100.0]``.
        stage: Estimated phenological stage (``"vegetative"`` for ``<= 60 %``,
            ``"flowering"`` for ``60 % < pct <= 90 %``, ``"maturity"`` for
            ``> 90 %``).
        simulated: ``True`` if synthetic/simulated inputs contributed to this result.
        input_provenance: Tuple of UTC provenance records for the input series.
    """

    crop: str
    start_date: date
    end_date: date
    gdd_accumulated: float
    gdd_required: float
    t_base_c: float
    t_upper_c: float | None
    pct_cycle: float
    stage: GrowthStage
    simulated: bool
    input_provenance: tuple[ProvenanceEntry, ...]


CROP_PARAMS: Mapping[str, CropGrowthParams] = MappingProxyType(
    {
        "maize": CropGrowthParams(
            crop="maize",
            t_base_c=10.0,
            gdd_required=1300.0,
            t_upper_c=None,
            source=(
                "Tbase: McMaster & Wilhelm (1997), Agric. Forest Meteorol. 87, "
                "291-300 (10 degC); gdd_required: provisional inherited baseline "
                "(v1.2.2 medium cycle, 1300 degC.d; pending Benin agronomist/INRAB "
                "validation)."
            ),
        ),
        "rice": CropGrowthParams(
            crop="rice",
            t_base_c=10.0,
            gdd_required=1500.0,
            t_upper_c=None,
            source=(
                "Tbase: Gao et al. (1992) / FAO tropical rice baseline (10 degC); "
                "gdd_required: provisional inherited baseline (v1.2.2, 1500 degC.d; "
                "pending Benin agronomist/INRAB validation)."
            ),
        ),
        "cassava": CropGrowthParams(
            crop="cassava",
            t_base_c=14.0,
            gdd_required=3000.0,
            t_upper_c=None,
            source=(
                "Tbase: Matthews & Hunt (1994) / El-Sharkawy (2004) cassava "
                "thermal base (13-14 degC); gdd_required: provisional inherited "
                "baseline (v1.2.2, 3000 degC.d; pending Benin agronomist/INRAB "
                "validation)."
            ),
        ),
        "sorghum": CropGrowthParams(
            crop="sorghum",
            t_base_c=11.0,
            gdd_required=1400.0,
            t_upper_c=None,
            source=(
                "Tbase: Hammer, Carberry & Muchow (1993), Field Crops Res. "
                "33(3), 293-310 (11 degC); gdd_required: provisional inherited "
                "baseline (v1.2.2, 1400 degC.d; pending Benin agronomist/INRAB "
                "validation)."
            ),
        ),
        "tomato": CropGrowthParams(
            crop="tomato",
            t_base_c=10.0,
            gdd_required=1000.0,
            t_upper_c=None,
            source=(
                "Tbase: Perry et al. (1997) / FAO tomato thermal base (10 degC); "
                "gdd_required: provisional inherited baseline (v1.2.2, 1000 degC.d; "
                "pending Benin agronomist/INRAB validation)."
            ),
        ),
    }
)


def _resolve_crop_params(crop: object) -> CropGrowthParams:
    """Resolve canonical crop parameters or raise ``ValidationError`` listing accepted crops."""
    accepted = ", ".join(sorted(CROP_PARAMS))
    if not isinstance(crop, str) or not crop.strip():
        raise ValidationError(
            f"must be a non-empty crop name. Accepted crops: {accepted}.",
            argument="crop",
        )
    key = crop.strip().lower()
    params = CROP_PARAMS.get(key)
    if params is None:
        raise ValidationError(
            f"unsupported crop '{crop}'. Accepted crops: {accepted}.",
            argument="crop",
        )
    return params


def _validate_provenance_and_simulated(
    provenance: Sequence[ProvenanceEntry],
    simulated: bool,
) -> tuple[tuple[ProvenanceEntry, ...], bool]:
    """Validate provenance sequence and compute viral simulation flag (``CC-05``)."""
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
    return entries, simulated or any(entry.simulated for entry in entries)


def _validate_t_upper(
    t_upper: float | None,
    *,
    t_base_c: float,
) -> float | None:
    """Validate optional upper temperature cap ``t_upper > t_base_c``."""
    if t_upper is None:
        return None
    if isinstance(t_upper, bool) or not isinstance(t_upper, (int, float)):
        raise ValidationError(
            "must be a finite number greater than t_base_c or None",
            argument="t_upper",
        )
    value = float(t_upper)
    if not math.isfinite(value) or value <= t_base_c:
        raise ValidationError(
            f"must be a finite number strictly greater than t_base_c ({t_base_c} degC)",
            argument="t_upper",
        )
    return value


def _prepare_daily_temperature_series(series: object, *, argument: str) -> pd.Series:
    """Validate and normalize a daily temperature series without mutating input."""
    if not isinstance(series, pd.Series):
        raise ValidationError(
            f"must be a pandas.Series of daily temperatures ({argument})",
            argument=argument,
        )
    if len(series) == 0:
        return pd.Series(
            dtype="float64",
            index=pd.DatetimeIndex([], name="date"),
            name=argument,
        )

    if isinstance(series.index, pd.DatetimeIndex):
        date_index = _normalize_datetime_index(series.index)
    elif pd.api.types.is_numeric_dtype(series.index) or pd.api.types.is_bool_dtype(
        series.index
    ):
        raise ValidationError(
            f"{argument} must have a DatetimeIndex or parseable ISO date index",
            argument=argument,
        )
    else:
        date_index = _parse_date_sequence(series.index.tolist())

    if date_index.has_duplicates:
        raise ValidationError(
            f"duplicate calendar dates are not allowed in {argument}",
            argument=argument,
        )

    numeric = _coerce_float64_column(series.copy(deep=True), column=argument)
    arr = numeric.to_numpy(dtype=np.float64, copy=False)
    finite = arr[~np.isnan(arr)]
    if finite.size and (
        (finite < _TEMP_MIN_BOUND_C).any() or (finite > _TEMP_MAX_BOUND_C).any()
    ):
        raise ValidationError(
            f"{argument} values must lie in [{_TEMP_MIN_BOUND_C}, {_TEMP_MAX_BOUND_C}] degC",
            argument=argument,
        )
    return pd.Series(
        arr.copy(), index=date_index, name=argument, dtype="float64"
    ).sort_index()


def _classify_growth_stage(pct_cycle: float) -> GrowthStage:
    """Map cycle completion percentage in ``[0, 100]`` to a phenological stage."""
    if pct_cycle > _MATURITY_PCT_THRESHOLD:
        return "maturity"
    if pct_cycle > _FLOWERING_PCT_THRESHOLD:
        return "flowering"
    return "vegetative"


def growing_degree_days(
    temp_min_c: pd.Series,
    temp_max_c: pd.Series,
    crop: str,
    *,
    start: DateInput,
    end: DateInput,
    t_upper: float | None = None,
    provenance: tuple[ProvenanceEntry, ...] = (),
    simulated: bool = False,
) -> GDDResult:
    """Compute cumulative growing degree days (GDD) over an inclusive date range.

    Calculates ``max(0.0, (Tmin_eff + Tmax_eff) / 2.0 - Tbase)`` per day using
    crop parameters from :data:`CROP_PARAMS` (``FR-WE-40`` to ``FR-WE-44``).
    Every calendar day in ``[start, end]`` must provide finite ``temp_min_c``
    and ``temp_max_c`` observations; missing days raise :class:`DataError` so
    missing data is never mistaken for a cold day below ``Tbase``.

    Args:
        temp_min_c: Daily minimum temperature series in degrees Celsius.
        temp_max_c: Daily maximum temperature series in degrees Celsius.
        crop: Canonical English crop name from :data:`CROP_PARAMS`
            (case-insensitive).
        start: Inclusive start date (ISO string, ``date``, or ``datetime``).
        end: Inclusive end date (ISO string, ``date``, or ``datetime``).
        t_upper: Optional upper temperature threshold in degrees Celsius applied
            to both ``temp_min_c`` and ``temp_max_c`` before averaging
            (McMaster & Wilhelm, 1997). Defaults to ``None`` (uncapped).
        provenance: Optional tuple of UTC :class:`ProvenanceEntry` metadata.
        simulated: Whether input data is synthetic/simulated (propagated virally
            from ``provenance`` per ``CC-05``).

    Returns:
        Immutable :class:`GDDResult` with accumulated degree-days, cycle
        completion percentage capped at ``100.0``, phenological stage, and
        provenance.

    Raises:
        ValidationError: If ``crop``, dates, ``t_upper``, provenance, or
            temperature values/invariants (``temp_min_c <= temp_max_c``) are
            invalid.
        DataError: If any calendar day in ``[start, end]`` lacks a valid
            ``temp_min_c`` or ``temp_max_c`` value (``FR-WE-44``, ``CC-02``).

    Example:
        >>> import pandas as pd
        >>> from kadi.weather.growth import growing_degree_days
        >>> idx = pd.date_range("2025-05-01", periods=10, freq="D")
        >>> tmin = pd.Series([22.0] * 10, index=idx)
        >>> tmax = pd.Series([32.0] * 10, index=idx)
        >>> res = growing_degree_days(tmin, tmax, "maize", start="2025-05-01", end="2025-05-10")
        >>> (res.gdd_accumulated, res.stage)
        (170.0, 'vegetative')
    """
    params = _resolve_crop_params(crop)
    start_date = _parse_calendar_date(start, argument="start")
    end_date = _parse_calendar_date(end, argument="end")
    if start_date > end_date:
        raise ValidationError("start must be <= end", argument="start")

    resolved_t_upper = _validate_t_upper(
        t_upper if t_upper is not None else params.t_upper_c,
        t_base_c=params.t_base_c,
    )
    prov_tuple, effective_simulated = _validate_provenance_and_simulated(
        provenance, simulated
    )

    tmin_series = _prepare_daily_temperature_series(temp_min_c, argument="temp_min_c")
    tmax_series = _prepare_daily_temperature_series(temp_max_c, argument="temp_max_c")

    grid = pd.date_range(pd.Timestamp(start_date), pd.Timestamp(end_date), freq="D")
    required_days = len(grid)
    tmin_aligned = tmin_series.reindex(grid)
    tmax_aligned = tmax_series.reindex(grid)

    valid_mask = tmin_aligned.notna() & tmax_aligned.notna()
    available_days = int(valid_mask.sum())
    if available_days < required_days:
        raise DataError(
            f"Incomplete temperature data for GDD period {start_date.isoformat()} "
            f"to {end_date.isoformat()}: {available_days}/{required_days} valid days.",
            required_count=required_days,
            available_count=available_days,
        )

    tmin_arr = tmin_aligned.to_numpy(dtype=np.float64, copy=False)
    tmax_arr = tmax_aligned.to_numpy(dtype=np.float64, copy=False)
    if (tmin_arr > tmax_arr).any():
        raise ValidationError(
            "temp_min_c must be <= temp_max_c on every calendar day",
            argument="temp_min_c",
        )

    if resolved_t_upper is not None:
        tmin_eff = np.minimum(tmin_arr, resolved_t_upper)
        tmax_eff = np.minimum(tmax_arr, resolved_t_upper)
    else:
        tmin_eff = tmin_arr
        tmax_eff = tmax_arr

    daily_gdd = np.maximum(0.0, (tmin_eff + tmax_eff) / 2.0 - params.t_base_c)
    accumulated = float(np.sum(daily_gdd))
    if accumulated == 0.0:
        accumulated = 0.0

    pct_cycle = min(100.0, (accumulated / params.gdd_required) * 100.0)
    stage = _classify_growth_stage(pct_cycle)

    return GDDResult(
        crop=params.crop,
        start_date=start_date,
        end_date=end_date,
        gdd_accumulated=accumulated,
        gdd_required=params.gdd_required,
        t_base_c=params.t_base_c,
        t_upper_c=resolved_t_upper,
        pct_cycle=pct_cycle,
        stage=stage,
        simulated=effective_simulated,
        input_provenance=prov_tuple,
    )
