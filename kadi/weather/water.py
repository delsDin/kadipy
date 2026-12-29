"""Hydrology, reference evapotranspiration, and daily root-zone water balance.

Implements pure, deterministic, strictly typed hydrological calculations for
KadiPy 2.0.0:

- Reference evapotranspiration via Hargreaves-Samani (``et0_hargreaves``,
  Allen et al., 1998, FAO-56 Eqs. 21-25 and 52; ``FR-WE-50``) and full daily
  FAO-56 Penman-Monteith (``et0_penman_monteith``, FAO-56 Eqs. 6-8, 11-13,
  17, 19, 21-25, 37-40, and 42; ``FR-WE-51``, ``FR-WE-52``).
- Daily surface runoff via the USDA-SCS Curve Number method with 5-day
  Antecedent Moisture Condition adjustment (``runoff``, USDA-SCS NEH-4, 1972;
  Hawkins et al., 1985; Chow, Maidment & Mays, 1988; ``FR-WE-56``).
- Immutable, documented soil physical parameters (``SOIL_PARAMS``,
  ``SoilParameters``, ``soil_parameters``; ``FR-WE-53``) and FAO-56 crop
  coefficients (``CROP_KC``, ``CropStage``, ``crop_coefficient``;
  ``FR-WE-57``).
- Daily simplified root-zone bucket water balance (``water_balance``,
  ``WaterBalanceResult``; ``FR-WE-54``, ``FR-WE-55``, ``FR-WE-58``) and
  multi-crop stress summary reports (``water_balance_report``,
  ``WaterBalanceReport``; ``FR-X-02``), driven by standard potential crop
  water demand ``ETc = Kc * ET0`` (FAO-56 Ch. 6) without water-stress
  coefficient ``Ks`` / ``RAW`` actual evapotranspiration (``ETa``, FAO-56
  Ch. 8 Eqs. 82-84) and defaulting to an initial root zone at field capacity
  (``initial_deficit_mm = 0.0``, ``reserve_mm = taw_mm``).

All functions are pure (zero network, cache, or filesystem I/O), never mutate
caller-provided DataFrames, never silently replace missing observations with
zeros (``CR-0003`` / ``DC-WE-05``), and require no optional ``geo``
dependencies (``ADR-0010``).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import InitVar, dataclass, field
from datetime import date, datetime
from types import MappingProxyType
from typing import Literal, cast

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from kadi._types import DateInput, ProvenanceEntry
from kadi.errors import DataError, ValidationError
from kadi.weather.location import Location
from kadi.weather.providers import SoilClass
from kadi.weather.series import validate_weather_series

__all__ = [
    "CROP_KC",
    "SOIL_PARAMS",
    "CropStage",
    "SoilParameters",
    "WaterBalanceReport",
    "WaterBalanceResult",
    "crop_coefficient",
    "et0_hargreaves",
    "et0_penman_monteith",
    "runoff",
    "soil_parameters",
    "water_balance",
    "water_balance_report",
]

type CropStage = Literal["initial", "mid", "end"]
type ET0Method = Literal["hargreaves", "penman_monteith"]

_SOLAR_CONSTANT_MJ_M2_MIN: float = 0.0820
_ALBEDO_REFERENCE_CROP: float = 0.23
_STEFAN_BOLTZMANN_MJ_K4_M2_DAY: float = 4.903e-9
_HARGREAVES_COEFF: float = 0.0023
_MIN_ELEVATION_M: float = -500.0
_MAX_ELEVATION_M: float = 9000.0
_AMC1_UPPER_MM: float = 12.5
_AMC3_LOWER_MM: float = 35.5
_VALID_STAGES: tuple[CropStage, ...] = ("initial", "mid", "end")
_VALID_SOIL_CLASSES: tuple[SoilClass, ...] = (
    "ferrallitic",
    "ferruginous",
    "loamy",
    "sandy",
)
_REQUIRED_BASE_COLUMNS: tuple[str, ...] = ("precip_mm", "temp_min_c", "temp_max_c")
_REQUIRED_PENMAN_COLUMNS: tuple[str, ...] = (
    "relative_humidity_pct",
    "wind_speed_m_s",
    "solar_radiation_mj_m2",
)
_DAILY_OUTPUT_COLUMNS: tuple[str, ...] = (
    "precip_mm",
    "runoff_mm",
    "effective_precip_mm",
    "et0_mm",
    "etc_mm",
    "deficit_mm",
    "reserve_mm",
    "stress_index",
)


def _validate_finite_float(
    value: object,
    *,
    argument: str,
    min_value: float | None = None,
    max_value: float | None = None,
    strict_min: bool = False,
) -> float:
    """Validate that ``value`` is a finite real number within optional bounds."""
    if isinstance(value, bool) or not isinstance(value, (int, float, np.number)):
        raise ValidationError(
            f"{argument} must be a finite numeric value, got {type(value).__name__}.",
            argument=argument,
        )
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValidationError(
            f"{argument} must be finite, got {value!r}.",
            argument=argument,
        )
    if min_value is not None:
        if strict_min and numeric <= min_value:
            raise ValidationError(
                f"{argument} must be strictly greater than {min_value}, got {numeric}.",
                argument=argument,
            )
        if not strict_min and numeric < min_value:
            raise ValidationError(
                f"{argument} must be >= {min_value}, got {numeric}.",
                argument=argument,
            )
    if max_value is not None and numeric > max_value:
        raise ValidationError(
            f"{argument} must be <= {max_value}, got {numeric}.",
            argument=argument,
        )
    return numeric


def _validate_day_of_year(day_of_year: object) -> int:
    """Validate calendar day-of-year in ``[1, 366]``."""
    if isinstance(day_of_year, bool) or not isinstance(day_of_year, (int, np.integer)):
        raise ValidationError(
            f"day_of_year must be an integer in [1, 366], got {type(day_of_year).__name__}.",
            argument="day_of_year",
        )
    day = int(day_of_year)
    if day < 1 or day > 366:
        raise ValidationError(
            f"day_of_year must lie in [1, 366], got {day}.",
            argument="day_of_year",
        )
    return day


def _parse_date_input(value: DateInput, *, argument: str) -> date:
    """Parse an ISO date string, ``date``, or ``datetime`` into a ``date``."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            raise ValidationError(
                f"{argument} must be a non-empty ISO date string.",
                argument=argument,
            )
        try:
            return date.fromisoformat(text)
        except ValueError:
            try:
                return datetime.fromisoformat(text).date()
            except ValueError as exc:
                raise ValidationError(
                    f"Invalid ISO date for {argument}: {value!r}.",
                    argument=argument,
                ) from exc
    raise ValidationError(
        f"{argument} must be a date, datetime, or ISO string, got {type(value).__name__}.",
        argument=argument,
    )


def _validate_provenance_and_simulated(
    provenance: tuple[ProvenanceEntry, ...],
    simulated: bool,
) -> tuple[tuple[ProvenanceEntry, ...], bool]:
    """Validate provenance tuple and apply viral simulation flag propagation."""
    if not isinstance(simulated, bool):
        raise ValidationError(
            f"simulated must be a bool, got {type(simulated).__name__}.",
            argument="simulated",
        )
    if not isinstance(provenance, tuple) or any(
        not isinstance(entry, ProvenanceEntry) for entry in provenance
    ):
        raise ValidationError(
            "provenance must be a tuple of ProvenanceEntry instances.",
            argument="provenance",
        )
    effective_simulated = simulated or any(entry.simulated for entry in provenance)
    return provenance, effective_simulated


@dataclass(frozen=True, slots=True)
class SoilParameters:
    """Immutable physical soil parameters for root-zone water balance.

    Attributes:
        soil_class: Canonical English soil class identifier.
        taw_mm: Total Available Water capacity of the root zone in millimeters.
        cn_amc2: USDA-SCS Curve Number under average moisture condition (AMC II).
        ksat_mm_h: Saturated hydraulic conductivity in millimeters per hour.
        source: Documented scientific provenance and validation status.
    """

    soil_class: SoilClass
    taw_mm: float
    cn_amc2: float
    ksat_mm_h: float
    source: str

    def __post_init__(self) -> None:
        """Validate physical parameter bounds and metadata."""
        if self.soil_class not in _VALID_SOIL_CLASSES:
            accepted = ", ".join(_VALID_SOIL_CLASSES)
            raise ValidationError(
                f"Unsupported soil_class {self.soil_class!r}. Accepted classes: {accepted}.",
                argument="soil_class",
            )
        taw = _validate_finite_float(
            self.taw_mm,
            argument="taw_mm",
            min_value=0.0,
            strict_min=True,
        )
        cn = _validate_finite_float(
            self.cn_amc2,
            argument="cn_amc2",
            min_value=0.0,
            max_value=100.0,
            strict_min=True,
        )
        ksat = _validate_finite_float(
            self.ksat_mm_h,
            argument="ksat_mm_h",
            min_value=0.0,
            strict_min=True,
        )
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValidationError(
                "source must be a non-empty provenance string.",
                argument="source",
            )
        object.__setattr__(self, "taw_mm", taw)
        object.__setattr__(self, "cn_amc2", cn)
        object.__setattr__(self, "ksat_mm_h", ksat)


@dataclass(frozen=True, slots=True)
class WaterBalanceResult:
    """Immutable daily and aggregated root-zone water balance result.

    Tabular daily series are defensively deep-copied at construction into a
    private slot and exposed exclusively as fresh deep copies via
    :meth:`to_dataframe` (no mutable ``.daily`` public attribute).

    Note:
        ``total_etc_mm`` and the daily ``etc_mm`` column represent standard
        potential crop water demand (``ETc = Kc * ET0``, FAO-56 Ch. 6), not
        stress-reduced actual evapotranspiration (``ETa = Ks * ETc``, FAO-56
        Ch. 8 Eqs. 82-84). Even when the soil reserve reaches ``0.0 mm``
        (``deficit_mm == taw_mm``), ``etc_mm`` continues to report unreduced
        potential demand while soil depletion stays clamped at ``taw_mm``.
    """

    daily: InitVar[pd.DataFrame]
    crop: str
    soil: SoilParameters
    et0_method: ET0Method
    total_precip_mm: float
    total_effective_precip_mm: float
    total_et0_mm: float
    total_etc_mm: float
    mean_stress_index: float
    stress_days: int
    stress_threshold: float
    simulated: bool
    input_provenance: tuple[ProvenanceEntry, ...]
    _daily: pd.DataFrame = field(init=False, repr=False, compare=False)

    def __post_init__(self, daily: pd.DataFrame) -> None:
        """Store an immutable defensive copy of the daily balance DataFrame."""
        if not isinstance(daily, pd.DataFrame):
            raise ValidationError(
                f"daily must be a pandas DataFrame, got {type(daily).__name__}.",
                argument="daily",
            )
        object.__setattr__(self, "_daily", daily.copy(deep=True))

    def to_dataframe(self) -> pd.DataFrame:
        """Return a fresh deep copy of the daily water balance table.

        Returns:
            pd.DataFrame: Daily table indexed by ``date`` with canonical columns
                ``precip_mm``, ``runoff_mm``, ``effective_precip_mm``,
                ``et0_mm``, ``etc_mm`` (standard potential crop demand
                ``Kc * ET0``, not actual ``ETa``), ``deficit_mm``,
                ``reserve_mm``, and ``stress_index``.
        """
        return self._daily.copy(deep=True)

    def __eq__(self, other: object) -> bool:
        """Compare all public metadata fields and daily DataFrame contents."""
        if not isinstance(other, WaterBalanceResult):
            return NotImplemented
        return (
            self.crop == other.crop
            and self.soil == other.soil
            and self.et0_method == other.et0_method
            and self.total_precip_mm == other.total_precip_mm
            and self.total_effective_precip_mm == other.total_effective_precip_mm
            and self.total_et0_mm == other.total_et0_mm
            and self.total_etc_mm == other.total_etc_mm
            and self.mean_stress_index == other.mean_stress_index
            and self.stress_days == other.stress_days
            and self.stress_threshold == other.stress_threshold
            and self.simulated == other.simulated
            and self.input_provenance == other.input_provenance
            and self._daily.equals(other._daily)
        )


@dataclass(frozen=True, slots=True)
class WaterBalanceReport:
    """Immutable multi-crop water balance and stress-day report (``FR-X-02``)."""

    location: Location
    start_date: date
    end_date: date
    stress_threshold: float
    stress_days_by_crop: Mapping[str, int]
    results_by_crop: Mapping[str, WaterBalanceResult]
    simulated: bool
    input_provenance: tuple[ProvenanceEntry, ...]

    def __post_init__(self) -> None:
        """Freeze exposed mappings in read-only ``MappingProxyType`` views."""
        object.__setattr__(
            self,
            "stress_days_by_crop",
            MappingProxyType(dict(self.stress_days_by_crop)),
        )
        object.__setattr__(
            self,
            "results_by_crop",
            MappingProxyType(dict(self.results_by_crop)),
        )


_SOIL_PARAMS_DATA: dict[SoilClass, SoilParameters] = {
    "ferruginous": SoilParameters(
        soil_class="ferruginous",
        taw_mm=100.0,
        cn_amc2=82.0,
        ksat_mm_h=15.0,
        source=(
            "Provisional reference assumption (FAO-56 Table 19 / USDA-SCS NEH-4 / "
            "inherited KadiPy v1.2.2 baseline for standard root depth; not field-measured; "
            "pending Benin pedologist/INRAB validation)."
        ),
    ),
    "ferrallitic": SoilParameters(
        soil_class="ferrallitic",
        taw_mm=130.0,
        cn_amc2=75.0,
        ksat_mm_h=35.0,
        source=(
            "Provisional reference assumption (FAO-56 Table 19 / USDA-SCS NEH-4 / "
            "inherited KadiPy v1.2.2 baseline for standard root depth; not field-measured; "
            "pending Benin pedologist/INRAB validation)."
        ),
    ),
    "sandy": SoilParameters(
        soil_class="sandy",
        taw_mm=60.0,
        cn_amc2=65.0,
        ksat_mm_h=100.0,
        source=(
            "Provisional reference assumption (FAO-56 Table 19 / USDA-SCS NEH-4 / "
            "inherited KadiPy v1.2.2 baseline for standard root depth; not field-measured; "
            "pending Benin pedologist/INRAB validation)."
        ),
    ),
    "loamy": SoilParameters(
        soil_class="loamy",
        taw_mm=150.0,
        cn_amc2=78.0,
        ksat_mm_h=10.0,
        source=(
            "Provisional reference assumption (FAO-56 Table 19 / USDA-SCS NEH-4 / "
            "inherited KadiPy v1.2.2 baseline for standard root depth; differs from "
            "uc3/soil_crop_params.json 120.0 mm assumption; not field-measured; "
            "pending Benin pedologist/INRAB validation)."
        ),
    ),
}

SOIL_PARAMS: Mapping[SoilClass, SoilParameters] = MappingProxyType(_SOIL_PARAMS_DATA)

_CROP_KC_DATA: dict[str, Mapping[CropStage, float]] = {
    "maize": MappingProxyType({"initial": 0.30, "mid": 1.20, "end": 0.35}),
    "rice": MappingProxyType({"initial": 1.05, "mid": 1.20, "end": 0.90}),
    "cassava": MappingProxyType({"initial": 0.30, "mid": 0.80, "end": 0.30}),
    "sorghum": MappingProxyType({"initial": 0.30, "mid": 1.00, "end": 0.55}),
    "tomato": MappingProxyType({"initial": 0.60, "mid": 1.15, "end": 0.70}),
}

CROP_KC: Mapping[str, Mapping[CropStage, float]] = MappingProxyType(_CROP_KC_DATA)


def soil_parameters(soil: SoilClass | str) -> SoilParameters:
    """Return documented physical parameters for a canonical English soil class.

    Args:
        soil: Canonical English soil class name (``"ferruginous"``,
            ``"ferrallitic"``, ``"sandy"``, or ``"loamy"``). Leading/trailing
            whitespace and casing are normalized.

    Returns:
        SoilParameters: Immutable soil parameter record with ``taw_mm``,
            ``cn_amc2``, ``ksat_mm_h``, and explicit provisional provenance.

    Raises:
        ValidationError: If ``soil`` is not a supported English soil class.

    Example:
        >>> params = soil_parameters("loamy")
        >>> (params.soil_class, params.taw_mm, params.cn_amc2)
        ('loamy', 150.0, 78.0)
    """
    accepted = ", ".join(_VALID_SOIL_CLASSES)
    if not isinstance(soil, str) or not soil.strip():
        raise ValidationError(
            f"soil must be a non-empty soil class string. Accepted classes: {accepted}.",
            argument="soil",
        )
    normalized = soil.strip().lower()
    if normalized not in _SOIL_PARAMS_DATA:
        raise ValidationError(
            f"Unsupported soil class {soil!r}. Accepted classes: {accepted}.",
            argument="soil",
        )
    return _SOIL_PARAMS_DATA[normalized]


def crop_coefficient(crop: str, stage: CropStage | str) -> float:
    """Return the FAO-56 Table 12 crop coefficient (``Kc``) for a crop and stage.

    Source: Allen, Pereira, Raes & Smith (1998), *FAO Irrigation and Drainage
    Paper No. 56*, Table 12 (maize dry grain, rice, cassava year 1, grain
    sorghum, tomato). Legacy French aliases (``"manioc"``) and abbreviated stage
    names (``"ini"``) are rejected per ``ADR-0004`` and ``ADR-0006``.

    Args:
        crop: Canonical English crop name (``"maize"``, ``"rice"``,
            ``"cassava"``, ``"sorghum"``, or ``"tomato"``).
        stage: FAO-56 phenological stage (``"initial"``, ``"mid"``, or ``"end"``).

    Returns:
        float: Dimensionless crop coefficient ``Kc``.

    Raises:
        ValidationError: If ``crop`` or ``stage`` is not recognized.

    Example:
        >>> crop_coefficient("maize", "mid")
        1.2
    """
    accepted_crops = ", ".join(sorted(_CROP_KC_DATA))
    if not isinstance(crop, str) or not crop.strip():
        raise ValidationError(
            f"crop must be a non-empty crop name. Accepted crops: {accepted_crops}.",
            argument="crop",
        )
    crop_key = crop.strip().lower()
    if crop_key not in _CROP_KC_DATA:
        raise ValidationError(
            f"Unsupported crop {crop!r}. Accepted crops: {accepted_crops}.",
            argument="crop",
        )

    accepted_stages = ", ".join(_VALID_STAGES)
    if not isinstance(stage, str) or not stage.strip():
        raise ValidationError(
            f"stage must be a non-empty stage name. Accepted stages: {accepted_stages}.",
            argument="stage",
        )
    stage_key = stage.strip().lower()
    if stage_key not in _VALID_STAGES:
        raise ValidationError(
            f"Unsupported stage {stage!r}. Accepted stages: {accepted_stages}.",
            argument="stage",
        )
    return _CROP_KC_DATA[crop_key][stage_key]


def _extraterrestrial_radiation_scalar(day_of_year: int, lat_deg: float) -> float:
    """Compute daily extraterrestrial radiation Ra in MJ/m2/day (FAO-56 Eqs. 21-25)."""
    lat_rad = math.radians(lat_deg)
    dr = 1.0 + 0.033 * math.cos(2.0 * math.pi * day_of_year / 365.0)
    delta = 0.409 * math.sin(2.0 * math.pi * day_of_year / 365.0 - 1.39)
    if abs(lat_deg) == 90.0:
        sign_prod = lat_deg * delta
        cos_ws = -1.0 if sign_prod > 0.0 else (1.0 if sign_prod < 0.0 else 0.0)
    else:
        cos_ws = max(-1.0, min(1.0, -math.tan(lat_rad) * math.tan(delta)))
    omega_s = math.acos(cos_ws)
    ra = (
        (24.0 * 60.0 / math.pi)
        * _SOLAR_CONSTANT_MJ_M2_MIN
        * dr
        * (
            omega_s * math.sin(lat_rad) * math.sin(delta)
            + math.cos(lat_rad) * math.cos(delta) * math.sin(omega_s)
        )
    )
    return max(0.0, ra)


def _extraterrestrial_radiation_array(
    day_of_year: NDArray[np.float64],
    lat_deg: float,
) -> NDArray[np.float64]:
    """Compute vectorized daily extraterrestrial radiation Ra (FAO-56 Eqs. 21-25)."""
    lat_rad = math.radians(lat_deg)
    dr = 1.0 + 0.033 * np.cos(2.0 * math.pi * day_of_year / 365.0)
    delta = 0.409 * np.sin(2.0 * math.pi * day_of_year / 365.0 - 1.39)
    if abs(lat_deg) == 90.0:
        sign_prod = lat_deg * delta
        cos_ws = np.where(sign_prod > 0.0, -1.0, np.where(sign_prod < 0.0, 1.0, 0.0))
    else:
        cos_ws = np.clip(-math.tan(lat_rad) * np.tan(delta), -1.0, 1.0)
    omega_s = np.arccos(cos_ws)
    ra = (
        (24.0 * 60.0 / math.pi)
        * _SOLAR_CONSTANT_MJ_M2_MIN
        * dr
        * (
            omega_s * math.sin(lat_rad) * np.sin(delta)
            + math.cos(lat_rad) * np.cos(delta) * np.sin(omega_s)
        )
    )
    return cast("NDArray[np.float64]", np.maximum(0.0, ra))


def _saturation_vapor_pressure(temp_c: float) -> float:
    """Compute saturation vapor pressure e0(T) in kPa (FAO-56 Eq. 11)."""
    return 0.6108 * math.exp((17.27 * temp_c) / (temp_c + 237.3))


def et0_hargreaves(
    temp_min_c: float,
    temp_max_c: float,
    day_of_year: int,
    lat_deg: float,
) -> float:
    """Compute daily reference evapotranspiration via Hargreaves-Samani (FAO-56 Eq. 52).

    Source: Allen, Pereira, Raes & Smith (1998), *FAO Irrigation and Drainage
    Paper No. 56*, Eqs. 21-25 (extraterrestrial radiation ``Ra``) and Eq. 52.

    Args:
        temp_min_c: Daily minimum air temperature in degrees Celsius.
        temp_max_c: Daily maximum air temperature in degrees Celsius.
        day_of_year: Calendar day of year in ``[1, 366]``.
        lat_deg: Latitude in WGS84 decimal degrees in ``[-90.0, 90.0]``.

    Returns:
        float: Daily reference evapotranspiration ``ET0`` in ``mm/day`` (``>= 0.0``).

    Raises:
        ValidationError: If inputs are non-finite, out of physical bounds, or
            ``temp_min_c > temp_max_c``.

    Example:
        >>> round(et0_hargreaves(22.0, 32.0, 180, 9.3041), 4)
        4.877
    """
    tmin = _validate_finite_float(temp_min_c, argument="temp_min_c")
    tmax = _validate_finite_float(temp_max_c, argument="temp_max_c")
    if tmin > tmax:
        raise ValidationError(
            f"temp_min_c ({tmin}) must be <= temp_max_c ({tmax}).",
            argument="temp_min_c",
        )
    doy = _validate_day_of_year(day_of_year)
    lat = _validate_finite_float(
        lat_deg,
        argument="lat_deg",
        min_value=-90.0,
        max_value=90.0,
    )

    ra = _extraterrestrial_radiation_scalar(doy, lat)
    tmean = (tmax + tmin) / 2.0
    et0 = 0.408 * _HARGREAVES_COEFF * ra * (tmean + 17.8) * math.sqrt(tmax - tmin)
    return float(max(0.0, et0))


def _resolve_actual_vapor_pressure(
    es_tmin: float,
    es_tmax: float,
    *,
    relative_humidity_pct: float | None,
    rh_min_pct: float | None,
    rh_max_pct: float | None,
) -> float:
    """Validate humidity inputs and compute actual vapor pressure ea (FAO-56 Eqs. 17/19)."""
    has_mean = relative_humidity_pct is not None
    has_min = rh_min_pct is not None
    has_max = rh_max_pct is not None

    if has_mean and (has_min or has_max):
        raise ValidationError(
            "Provide either relative_humidity_pct or (rh_min_pct, rh_max_pct), not both.",
            argument="relative_humidity_pct",
        )
    if has_mean:
        rh_mean = _validate_finite_float(
            relative_humidity_pct,
            argument="relative_humidity_pct",
            min_value=0.0,
            max_value=100.0,
        )
        return (rh_mean / 100.0) * ((es_tmin + es_tmax) / 2.0)

    if not (has_min and has_max):
        missing_arg = (
            "relative_humidity_pct"
            if not has_min and not has_max
            else ("rh_max_pct" if has_min else "rh_min_pct")
        )
        raise ValidationError(
            "Provide either relative_humidity_pct or both rh_min_pct and rh_max_pct.",
            argument=missing_arg,
        )
    rh_min = _validate_finite_float(
        rh_min_pct,
        argument="rh_min_pct",
        min_value=0.0,
        max_value=100.0,
    )
    rh_max = _validate_finite_float(
        rh_max_pct,
        argument="rh_max_pct",
        min_value=0.0,
        max_value=100.0,
    )
    if rh_min > rh_max:
        raise ValidationError(
            f"rh_min_pct ({rh_min}) must be <= rh_max_pct ({rh_max}).",
            argument="rh_min_pct",
        )
    return (es_tmin * (rh_max / 100.0) + es_tmax * (rh_min / 100.0)) / 2.0


def et0_penman_monteith(
    temp_min_c: float,
    temp_max_c: float,
    wind_speed_m_s: float,
    solar_radiation_mj_m2: float,
    *,
    lat_deg: float,
    day_of_year: int,
    elevation_m: float,
    relative_humidity_pct: float | None = None,
    rh_min_pct: float | None = None,
    rh_max_pct: float | None = None,
) -> float:
    """Compute full daily FAO-56 Penman-Monteith reference evapotranspiration.

    Source: Allen, Pereira, Raes & Smith (1998), *FAO Irrigation and Drainage
    Paper No. 56*, Eqs. 6, 7, 8, 11-13, 17, 19, 21-25, 37-40, and 42 (``G = 0``
    at the daily timescale; Example 18 Uccle benchmark: ``3.88 mm/day`` ->
    ``3.9 mm/day`` published).

    Args:
        temp_min_c: Daily minimum air temperature in degrees Celsius.
        temp_max_c: Daily maximum air temperature in degrees Celsius.
        wind_speed_m_s: Wind speed measured at 2 m height in ``m/s`` (``>= 0.0``).
        solar_radiation_mj_m2: Incoming shortwave solar radiation in ``MJ/m2/day``
            (``>= 0.0``).
        lat_deg: Latitude in WGS84 decimal degrees in ``[-90.0, 90.0]``.
        day_of_year: Calendar day of year in ``[1, 366]``.
        elevation_m: Station elevation above sea level in meters
            (``[-500.0, 9000.0]``).
        relative_humidity_pct: Mean daily relative humidity in ``[0.0, 100.0] %``
            (FAO-56 Eq. 19). Mutually exclusive with ``rh_min_pct``/``rh_max_pct``.
        rh_min_pct: Daily minimum relative humidity in ``[0.0, 100.0] %``
            (paired with ``rh_max_pct`` for FAO-56 Eq. 17).
        rh_max_pct: Daily maximum relative humidity in ``[0.0, 100.0] %``
            (paired with ``rh_min_pct`` for FAO-56 Eq. 17).

    Returns:
        float: Daily reference evapotranspiration ``ET0`` in ``mm/day`` (``>= 0.0``).

    Raises:
        ValidationError: If any input is non-finite, out of physical bounds, or
            humidity inputs are missing or contradictory.

    Example:
        >>> round(
        ...     et0_penman_monteith(
        ...         12.3,
        ...         21.5,
        ...         2.078,
        ...         22.07,
        ...         lat_deg=50.80,
        ...         day_of_year=187,
        ...         elevation_m=100.0,
        ...         rh_min_pct=63.0,
        ...         rh_max_pct=84.0,
        ...     ),
        ...     4,
        ... )
        3.8801
    """
    tmin = _validate_finite_float(temp_min_c, argument="temp_min_c", min_value=-100.0)
    tmax = _validate_finite_float(temp_max_c, argument="temp_max_c", min_value=-100.0)
    if tmin > tmax:
        raise ValidationError(
            f"temp_min_c ({tmin}) must be <= temp_max_c ({tmax}).",
            argument="temp_min_c",
        )
    u2 = _validate_finite_float(
        wind_speed_m_s,
        argument="wind_speed_m_s",
        min_value=0.0,
    )
    rs = _validate_finite_float(
        solar_radiation_mj_m2,
        argument="solar_radiation_mj_m2",
        min_value=0.0,
    )
    lat = _validate_finite_float(
        lat_deg,
        argument="lat_deg",
        min_value=-90.0,
        max_value=90.0,
    )
    doy = _validate_day_of_year(day_of_year)
    elev = _validate_finite_float(
        elevation_m,
        argument="elevation_m",
        min_value=_MIN_ELEVATION_M,
        max_value=_MAX_ELEVATION_M,
    )

    tmean = (tmax + tmin) / 2.0
    p_atm = 101.3 * (((293.0 - 0.0065 * elev) / 293.0) ** 5.26)
    gamma = 0.000665 * p_atm
    es_tmean = _saturation_vapor_pressure(tmean)
    delta = (4098.0 * es_tmean) / ((tmean + 237.3) ** 2)

    es_tmin = _saturation_vapor_pressure(tmin)
    es_tmax = _saturation_vapor_pressure(tmax)
    es = (es_tmin + es_tmax) / 2.0
    ea = _resolve_actual_vapor_pressure(
        es_tmin,
        es_tmax,
        relative_humidity_pct=relative_humidity_pct,
        rh_min_pct=rh_min_pct,
        rh_max_pct=rh_max_pct,
    )
    vpd = max(0.0, es - ea)

    ra = _extraterrestrial_radiation_scalar(doy, lat)
    rso = (0.75 + 2.0e-5 * elev) * ra
    rs_rso = min(1.0, rs / rso) if rso > 0.0 else 0.5
    rns = (1.0 - _ALBEDO_REFERENCE_CROP) * rs
    t_k_mean_4 = (((tmax + 273.16) ** 4) + ((tmin + 273.16) ** 4)) / 2.0
    rnl = (
        _STEFAN_BOLTZMANN_MJ_K4_M2_DAY
        * t_k_mean_4
        * (0.34 - 0.14 * math.sqrt(max(0.0, ea)))
        * (1.35 * rs_rso - 0.35)
    )
    rn = rns - rnl

    numerator = 0.408 * delta * rn + gamma * (900.0 / (tmean + 273.0)) * u2 * vpd
    denominator = delta + gamma * (1.0 + 0.34 * u2)
    return float(max(0.0, numerator / denominator))


def runoff(
    precip_mm: float,
    cn_amc2: float,
    *,
    prior_5d_precip_mm: float = 0.0,
) -> float:
    """Compute daily surface runoff using the USDA-SCS Curve Number method.

    Source: USDA-SCS (1972), *National Engineering Handbook Section 4*;
    Hawkins, Hjelmfelt & Zevenbergen (1985); Chow, Maidment & Mays (1988).
    AMC transitions follow the KadiPy Phase 4 contract thresholds
    (``< 12.5 mm`` AMC I, ``[12.5, 35.5] mm`` AMC II, ``> 35.5 mm`` AMC III).

    Args:
        precip_mm: Daily rainfall total in millimeters (``>= 0.0``).
        cn_amc2: Curve Number under average moisture condition (AMC II) in
            ``(0.0, 100.0]``.
        prior_5d_precip_mm: Cumulative precipitation over the 5 preceding days
            in millimeters (``>= 0.0``).

    Returns:
        float: Daily surface runoff in millimeters (``0.0`` when
            ``precip_mm <= Ia``).

    Raises:
        ValidationError: If any input is non-finite or outside physical bounds.

    Example:
        >>> round(runoff(50.0, 80.0, prior_5d_precip_mm=20.0), 4)
        13.8025
    """
    precip = _validate_finite_float(precip_mm, argument="precip_mm", min_value=0.0)
    cn2 = _validate_finite_float(
        cn_amc2,
        argument="cn_amc2",
        min_value=0.0,
        max_value=100.0,
        strict_min=True,
    )
    prior_5d = _validate_finite_float(
        prior_5d_precip_mm,
        argument="prior_5d_precip_mm",
        min_value=0.0,
    )

    if precip == 0.0:
        return 0.0
    if cn2 == 100.0:
        return float(precip)

    if prior_5d < _AMC1_UPPER_MM:
        cn = cn2 / (2.281 - 0.0128 * cn2)
    elif prior_5d > _AMC3_LOWER_MM:
        cn = min(100.0, cn2 / (0.427 + 0.00573 * cn2))
    else:
        cn = cn2

    retention_s = (25400.0 / cn) - 254.0
    initial_abstraction = 0.2 * retention_s
    if precip <= initial_abstraction:
        return 0.0
    return float(((precip - initial_abstraction) ** 2) / (precip + 0.8 * retention_s))


def _resolve_soil(soil: SoilClass | SoilParameters) -> SoilParameters:
    """Resolve either a canonical soil class name or an explicit ``SoilParameters``."""
    if isinstance(soil, SoilParameters):
        return soil
    return soil_parameters(soil)


def _prepare_water_balance_frame(
    series: pd.DataFrame,
    *,
    elevation_m: float | None,
) -> tuple[pd.DataFrame, ET0Method]:
    """Validate and align daily meteorological inputs without mutating ``series``."""
    if not isinstance(series, pd.DataFrame):
        raise ValidationError(
            f"series must be a pandas DataFrame, got {type(series).__name__}.",
            argument="series",
        )
    if series.empty:
        raise DataError(
            "Meteorological series is empty; cannot compute water balance.",
            required_count=1,
            available_count=0,
            missing_count=1,
        )

    missing_base = [col for col in _REQUIRED_BASE_COLUMNS if col not in series.columns]
    if missing_base:
        missing_str = ", ".join(missing_base)
        raise DataError(
            f"Missing required meteorological column(s) for water balance: {missing_str}.",
            required_count=len(_REQUIRED_BASE_COLUMNS),
            available_count=len(_REQUIRED_BASE_COLUMNS) - len(missing_base),
            missing_count=len(missing_base),
        )

    validated = validate_weather_series(
        series,
        require_temperature=True,
        require_precipitation=True,
    )

    if elevation_m is not None:
        missing_penman = [
            col for col in _REQUIRED_PENMAN_COLUMNS if col not in validated.columns
        ]
        if missing_penman:
            missing_str = ", ".join(missing_penman)
            raise DataError(
                "elevation_m was provided for FAO-56 Penman-Monteith ET0, but required "
                f"column(s) are missing: {missing_str}.",
                required_count=len(_REQUIRED_PENMAN_COLUMNS),
                available_count=len(_REQUIRED_PENMAN_COLUMNS) - len(missing_penman),
                missing_count=len(missing_penman),
            )
        method: ET0Method = "penman_monteith"
        required_cols = _REQUIRED_BASE_COLUMNS + _REQUIRED_PENMAN_COLUMNS
    else:
        method = "hargreaves"
        required_cols = _REQUIRED_BASE_COLUMNS

    expected_grid = pd.date_range(
        start=validated.index[0],
        end=validated.index[-1],
        freq="D",
        name="date",
    )
    aligned = validated.loc[:, list(required_cols)].reindex(expected_grid)
    valid_mask = aligned.notna().all(axis=1)
    available_count = int(valid_mask.sum())
    required_count = len(expected_grid)
    if available_count < required_count:
        missing_count = required_count - available_count
        raise DataError(
            "Incomplete daily meteorological series for water balance: "
            f"{missing_count} of {required_count} day(s) have missing values or calendar gaps.",
            required_count=required_count,
            available_count=available_count,
            missing_count=missing_count,
        )
    return aligned, method


def _compute_et0_arrays(
    aligned: pd.DataFrame,
    *,
    lat_deg: float,
    et0_method: ET0Method,
    elevation_m: float | None,
) -> NDArray[np.float64]:
    """Compute vectorized daily ET0 array for either Hargreaves or Penman-Monteith."""
    tmin = aligned["temp_min_c"].to_numpy(dtype=np.float64)
    tmax = aligned["temp_max_c"].to_numpy(dtype=np.float64)
    dates = cast("pd.DatetimeIndex", aligned.index)
    doy = dates.day_of_year.to_numpy(dtype=np.float64)
    ra = _extraterrestrial_radiation_array(doy, lat_deg)
    tmean = (tmax + tmin) / 2.0

    if et0_method == "hargreaves":
        et0 = (
            0.408
            * _HARGREAVES_COEFF
            * ra
            * (tmean + 17.8)
            * np.sqrt(np.maximum(0.0, tmax - tmin))
        )
        return cast("NDArray[np.float64]", np.maximum(0.0, et0))

    assert elevation_m is not None
    rh_mean = aligned["relative_humidity_pct"].to_numpy(dtype=np.float64)
    u2 = aligned["wind_speed_m_s"].to_numpy(dtype=np.float64)
    rs = aligned["solar_radiation_mj_m2"].to_numpy(dtype=np.float64)

    p_atm = 101.3 * (((293.0 - 0.0065 * elevation_m) / 293.0) ** 5.26)
    gamma = 0.000665 * p_atm
    es_tmean = 0.6108 * np.exp((17.27 * tmean) / (tmean + 237.3))
    delta = (4098.0 * es_tmean) / ((tmean + 237.3) ** 2)

    es_tmin = 0.6108 * np.exp((17.27 * tmin) / (tmin + 237.3))
    es_tmax = 0.6108 * np.exp((17.27 * tmax) / (tmax + 237.3))
    es = (es_tmin + es_tmax) / 2.0
    ea = (rh_mean / 100.0) * es
    vpd = np.maximum(0.0, es - ea)

    rso = (0.75 + 2.0e-5 * elevation_m) * ra
    with np.errstate(divide="ignore", invalid="ignore"):
        raw_ratio = np.where(rso > 0.0, rs / rso, 0.5)
    rs_rso = np.clip(raw_ratio, 0.0, 1.0)
    rns = (1.0 - _ALBEDO_REFERENCE_CROP) * rs
    t_k_mean_4 = (((tmax + 273.16) ** 4) + ((tmin + 273.16) ** 4)) / 2.0
    rnl = (
        _STEFAN_BOLTZMANN_MJ_K4_M2_DAY
        * t_k_mean_4
        * (0.34 - 0.14 * np.sqrt(np.maximum(0.0, ea)))
        * (1.35 * rs_rso - 0.35)
    )
    rn = rns - rnl
    numerator = 0.408 * delta * rn + gamma * (900.0 / (tmean + 273.0)) * u2 * vpd
    denominator = delta + gamma * (1.0 + 0.34 * u2)
    return cast("NDArray[np.float64]", np.maximum(0.0, numerator / denominator))


def _compute_runoff_array(
    precip_series: pd.Series,
    cn_amc2: float,
) -> NDArray[np.float64]:
    """Compute vectorized daily SCS-CN surface runoff with 5-day AMC adjustment."""
    precip_arr = precip_series.to_numpy(dtype=np.float64)
    if cn_amc2 == 100.0:
        return cast(
            "NDArray[np.float64]", np.array(precip_arr, dtype=np.float64, copy=True)
        )

    prior_5d = (
        precip_series.shift(1)
        .rolling(window=5, min_periods=0)
        .sum()
        .fillna(0.0)
        .to_numpy(dtype=np.float64)
    )
    cn1 = cn_amc2 / (2.281 - 0.0128 * cn_amc2)
    cn3 = min(100.0, cn_amc2 / (0.427 + 0.00573 * cn_amc2))
    cn_arr = np.where(
        prior_5d < _AMC1_UPPER_MM,
        cn1,
        np.where(prior_5d > _AMC3_LOWER_MM, cn3, cn_amc2),
    )
    s_arr = (25400.0 / cn_arr) - 254.0
    ia_arr = 0.2 * s_arr
    with np.errstate(divide="ignore", invalid="ignore"):
        raw_runoff = ((precip_arr - ia_arr) ** 2) / (precip_arr + 0.8 * s_arr)
    return cast(
        "NDArray[np.float64]",
        np.where((precip_arr > 0.0) & (precip_arr > ia_arr), raw_runoff, 0.0),
    )


def _simulate_bucket_arrays(
    effective_precip_arr: NDArray[np.float64],
    etc_arr: NDArray[np.float64],
    *,
    taw_mm: float,
    initial_deficit_mm: float,
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]:
    """Run the sequential FAO-56 Ch. 8 root-zone bucket update."""
    n = len(effective_precip_arr)
    deficit_arr = np.empty(n, dtype=np.float64)
    reserve_arr = np.empty(n, dtype=np.float64)
    stress_arr = np.empty(n, dtype=np.float64)

    deficit = initial_deficit_mm
    for idx in range(n):
        deficit = min(
            taw_mm, max(0.0, deficit - effective_precip_arr[idx] + etc_arr[idx])
        )
        deficit_arr[idx] = deficit
        reserve_arr[idx] = taw_mm - deficit
        stress_arr[idx] = deficit / taw_mm
    return deficit_arr, reserve_arr, stress_arr


def water_balance(
    series: pd.DataFrame,
    location: Location,
    *,
    crop: str,
    soil: SoilClass | SoilParameters,
    stage: CropStage = "mid",
    elevation_m: float | None = None,
    initial_deficit_mm: float = 0.0,
    stress_threshold: float = 0.5,
    provenance: tuple[ProvenanceEntry, ...] = (),
    simulated: bool = False,
) -> WaterBalanceResult:
    """Compute a daily simplified root-zone bucket water balance.

    Uses standard potential crop water demand ``ETc = Kc * ET0`` (FAO-56 Ch. 6)
    with bounded daily depletion ``deficit_t = clip(deficit_{t-1} - P_eff_t +
    ETc_t, 0, TAW)`` and ``reserve_t = TAW - deficit_t``. Does **not** compute
    water-stress-reduced actual evapotranspiration (``ETa = Ks * ETc`` via
    ``RAW = p * TAW``, FAO-56 Ch. 8 Eqs. 82-84): when soil water is exhausted
    (``reserve_mm == 0.0``, ``deficit_mm == taw_mm``), depletion remains
    clamped at ``taw_mm`` while ``etc_mm`` and ``total_etc_mm`` still report
    unreduced potential crop demand ``ETc``.

    By default ``initial_deficit_mm = 0.0``, which assumes the root zone starts
    at field capacity (``reserve_mm = taw_mm``, 100 % full available water on
    day 0). Callers starting in dry-season conditions without a spin-up period
    should pass an explicit ``initial_deficit_mm > 0.0``.

    Selects ``"penman_monteith"`` if and only if ``elevation_m`` is explicitly
    provided and all three Penman-Monteith meteorological columns
    (``relative_humidity_pct``, ``wind_speed_m_s``, ``solar_radiation_mj_m2``)
    are present in ``series``; raises :class:`DataError` if ``elevation_m`` is
    provided without those columns, and uses ``"hargreaves"`` when
    ``elevation_m is None``. Missing days or ``NaN`` entries raise
    :class:`DataError` without ever substituting zeros (``FR-WE-58``,
    ``CR-0003``).

    Args:
        series: Canonical daily weather DataFrame containing at least
            ``precip_mm``, ``temp_min_c``, and ``temp_max_c`` (indexed by or
            containing a ``date`` column). Never mutated in place.
        location: Validated immutable :class:`Location`.
        crop: Canonical English crop name from :data:`CROP_KC`.
        soil: Canonical English soil class name or explicit
            :class:`SoilParameters` instance.
        stage: FAO-56 crop stage (``"initial"``, ``"mid"``, or ``"end"``).
        elevation_m: Optional station elevation in meters (``[-500.0, 9000.0]``).
            When provided, activates full FAO-56 Penman-Monteith ``ET0``.
        initial_deficit_mm: Starting soil water depletion in ``[0.0, taw_mm]``.
            Defaults to ``0.0``, corresponding to a soil initially at field
            capacity (``reserve_mm = taw_mm``, 100 % available water). Pass an
            explicit positive value (for example ``0.5 * taw_mm``) when
            starting outside wet/field-capacity conditions.
        stress_threshold: Stress index threshold in ``[0.0, 1.0]``; days with
            ``stress_index > stress_threshold`` are counted in ``stress_days``.
        provenance: Immutable tuple of :class:`ProvenanceEntry` metadata.
        simulated: Whether any upstream input is simulated (viral propagation).

    Returns:
        WaterBalanceResult: Immutable result containing summary totals,
            strictly counted ``stress_days``, provenance, and defensive deep-copy
            access to daily outputs via :meth:`WaterBalanceResult.to_dataframe`.

    Raises:
        ValidationError: If any argument, crop, stage, soil, or physical weather
            value violates contract bounds.
        DataError: If ``series`` is empty, missing required columns, or contains
            calendar gaps or ``NaN`` values.

    Example:
        >>> import pandas as pd
        >>> loc = Location(lat=9.3041, lon=2.0890, name="Abomey")
        >>> df = pd.DataFrame(
        ...     {
        ...         "date": ["2020-05-01", "2020-05-02"],
        ...         "precip_mm": [10.0, 0.0],
        ...         "temp_min_c": [23.0, 23.0],
        ...         "temp_max_c": [33.0, 33.0],
        ...     }
        ... )
        >>> res = water_balance(df, loc, crop="maize", soil="loamy")
        >>> (res.et0_method, res.soil.soil_class, len(res.to_dataframe()))
        ('hargreaves', 'loamy', 2)
    """
    if not isinstance(location, Location):
        raise ValidationError(
            f"location must be a Location instance, got {type(location).__name__}.",
            argument="location",
        )
    kc = crop_coefficient(crop, stage)
    crop_key = crop.strip().lower()
    soil_params = _resolve_soil(soil)
    init_def = _validate_finite_float(
        initial_deficit_mm,
        argument="initial_deficit_mm",
        min_value=0.0,
        max_value=soil_params.taw_mm,
    )
    threshold = _validate_finite_float(
        stress_threshold,
        argument="stress_threshold",
        min_value=0.0,
        max_value=1.0,
    )
    elev = (
        None
        if elevation_m is None
        else _validate_finite_float(
            elevation_m,
            argument="elevation_m",
            min_value=_MIN_ELEVATION_M,
            max_value=_MAX_ELEVATION_M,
        )
    )
    clean_prov, eff_sim = _validate_provenance_and_simulated(provenance, simulated)

    aligned, et0_method = _prepare_water_balance_frame(series, elevation_m=elev)
    precip_series = aligned["precip_mm"]
    precip_arr = precip_series.to_numpy(dtype=np.float64)
    runoff_arr = _compute_runoff_array(precip_series, soil_params.cn_amc2)
    effective_precip_arr = np.maximum(0.0, precip_arr - runoff_arr)
    et0_arr = _compute_et0_arrays(
        aligned,
        lat_deg=location.lat,
        et0_method=et0_method,
        elevation_m=elev,
    )
    etc_arr = et0_arr * kc
    deficit_arr, reserve_arr, stress_arr = _simulate_bucket_arrays(
        effective_precip_arr,
        etc_arr,
        taw_mm=soil_params.taw_mm,
        initial_deficit_mm=init_def,
    )

    daily_df = pd.DataFrame(
        {
            "precip_mm": precip_arr,
            "runoff_mm": runoff_arr,
            "effective_precip_mm": effective_precip_arr,
            "et0_mm": et0_arr,
            "etc_mm": etc_arr,
            "deficit_mm": deficit_arr,
            "reserve_mm": reserve_arr,
            "stress_index": stress_arr,
        },
        index=aligned.index,
        columns=list(_DAILY_OUTPUT_COLUMNS),
    )

    return WaterBalanceResult(
        daily=daily_df,
        crop=crop_key,
        soil=soil_params,
        et0_method=et0_method,
        total_precip_mm=float(np.sum(precip_arr)),
        total_effective_precip_mm=float(np.sum(effective_precip_arr)),
        total_et0_mm=float(np.sum(et0_arr)),
        total_etc_mm=float(np.sum(etc_arr)),
        mean_stress_index=float(np.mean(stress_arr)),
        stress_days=int(np.sum(stress_arr > threshold)),
        stress_threshold=threshold,
        simulated=eff_sim,
        input_provenance=clean_prov,
    )


def _validate_crop_sequence(crops: Sequence[str], stage: CropStage) -> tuple[str, ...]:
    """Validate a non-empty, duplicate-free sequence of canonical crop names."""
    if isinstance(crops, (str, bytes)) or not isinstance(crops, Sequence):
        raise ValidationError(
            "crops must be a non-empty sequence of crop names.",
            argument="crops",
        )
    if len(crops) == 0:
        raise ValidationError(
            "crops must contain at least one crop name.",
            argument="crops",
        )
    normalized: list[str] = []
    seen: set[str] = set()
    for item in crops:
        _ = crop_coefficient(item, stage)
        crop_key = item.strip().lower()
        if crop_key in seen:
            raise ValidationError(
                f"Duplicate crop {crop_key!r} in crops sequence.",
                argument="crops",
            )
        seen.add(crop_key)
        normalized.append(crop_key)
    return tuple(normalized)


def _slice_series_closed_period(
    series: pd.DataFrame,
    *,
    start_date: date,
    end_date: date,
) -> pd.DataFrame:
    """Slice ``series`` over the closed ``[start_date, end_date]`` calendar grid."""
    if not isinstance(series, pd.DataFrame):
        raise ValidationError(
            f"series must be a pandas DataFrame, got {type(series).__name__}.",
            argument="series",
        )
    expected_grid = pd.date_range(
        start=start_date,
        end=end_date,
        freq="D",
        name="date",
    )
    required_days = len(expected_grid)
    if series.empty:
        raise DataError(
            f"Meteorological series is empty for period {start_date} to {end_date}.",
            required_count=required_days,
            available_count=0,
            missing_count=required_days,
        )
    missing_base = [col for col in _REQUIRED_BASE_COLUMNS if col not in series.columns]
    if missing_base:
        missing_str = ", ".join(missing_base)
        raise DataError(
            f"Missing required meteorological column(s) for water balance: {missing_str}.",
            required_count=len(_REQUIRED_BASE_COLUMNS),
            available_count=len(_REQUIRED_BASE_COLUMNS) - len(missing_base),
            missing_count=len(missing_base),
        )
    validated = validate_weather_series(
        series,
        require_temperature=True,
        require_precipitation=True,
    )
    start_ts = pd.Timestamp(start_date)
    end_ts = pd.Timestamp(end_date)
    sliced = validated.loc[(validated.index >= start_ts) & (validated.index <= end_ts)]
    if len(sliced) < required_days:
        missing_count = required_days - len(sliced)
        raise DataError(
            f"Meteorological series covers {len(sliced)} of {required_days} required day(s) "
            f"between {start_date} and {end_date}.",
            required_count=required_days,
            available_count=len(sliced),
            missing_count=missing_count,
        )
    return sliced


def water_balance_report(
    series: pd.DataFrame,
    location: Location,
    *,
    crops: Sequence[str],
    soil: SoilClass | SoilParameters,
    start: DateInput,
    end: DateInput,
    stage: CropStage = "mid",
    elevation_m: float | None = None,
    initial_deficit_mm: float = 0.0,
    stress_threshold: float = 0.5,
    provenance: tuple[ProvenanceEntry, ...] = (),
    simulated: bool = False,
) -> WaterBalanceReport:
    """Compute a multi-crop water balance and stress-day report over ``[start, end]``.

    Implements ``FR-X-02`` and ``UC-3`` alternative scenario A2 over the closed
    calendar range ``[start, end]``, counting days with
    ``stress_index > stress_threshold`` for every requested crop. Inherits the
    modeling assumptions of :func:`water_balance`: ``etc_mm`` reports standard
    potential crop demand (``ETc = Kc * ET0``, not actual ``ETa``) and
    ``initial_deficit_mm = 0.0`` assumes initial field capacity
    (``reserve_mm = taw_mm``).

    Args:
        series: Canonical daily weather DataFrame covering ``[start, end]``.
            Never mutated in place.
        location: Validated immutable :class:`Location`.
        crops: Non-empty sequence of unique canonical English crop names.
        soil: Canonical English soil class name or explicit
            :class:`SoilParameters` instance.
        start: Inclusive start date of the reporting period.
        end: Inclusive end date of the reporting period.
        stage: FAO-56 crop stage (``"initial"``, ``"mid"``, or ``"end"``).
        elevation_m: Optional station elevation in meters for Penman-Monteith.
        initial_deficit_mm: Starting soil water depletion in ``[0.0, taw_mm]``.
            Defaults to ``0.0`` (field capacity, ``reserve_mm = taw_mm``).
        stress_threshold: Stress index threshold in ``[0.0, 1.0]``.
        provenance: Immutable tuple of :class:`ProvenanceEntry` metadata.
        simulated: Whether any upstream input is simulated (viral propagation).

    Returns:
        WaterBalanceReport: Immutable report mapping each crop to its stress
            day count and full :class:`WaterBalanceResult`.

    Raises:
        ValidationError: If ``crops``, dates, soil, stage, or numeric parameters
            are invalid.
        DataError: If ``series`` does not cover the full ``[start, end]`` range
            or contains missing observations.
    """
    if not isinstance(location, Location):
        raise ValidationError(
            f"location must be a Location instance, got {type(location).__name__}.",
            argument="location",
        )
    start_date = _parse_date_input(start, argument="start")
    end_date = _parse_date_input(end, argument="end")
    if start_date > end_date:
        raise ValidationError(
            f"start ({start_date}) must be <= end ({end_date}).",
            argument="start",
        )
    crop_keys = _validate_crop_sequence(crops, stage)
    soil_params = _resolve_soil(soil)
    threshold = _validate_finite_float(
        stress_threshold,
        argument="stress_threshold",
        min_value=0.0,
        max_value=1.0,
    )
    clean_prov, eff_sim = _validate_provenance_and_simulated(provenance, simulated)
    sliced = _slice_series_closed_period(
        series, start_date=start_date, end_date=end_date
    )

    results: dict[str, WaterBalanceResult] = {}
    stress_days_map: dict[str, int] = {}
    for crop_key in crop_keys:
        result = water_balance(
            sliced,
            location,
            crop=crop_key,
            soil=soil_params,
            stage=stage,
            elevation_m=elevation_m,
            initial_deficit_mm=initial_deficit_mm,
            stress_threshold=threshold,
            provenance=clean_prov,
            simulated=eff_sim,
        )
        results[crop_key] = result
        stress_days_map[crop_key] = result.stress_days

    return WaterBalanceReport(
        location=location,
        start_date=start_date,
        end_date=end_date,
        stress_threshold=threshold,
        stress_days_by_crop=stress_days_map,
        results_by_crop=results,
        simulated=eff_sim,
        input_provenance=clean_prov,
    )
