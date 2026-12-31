"""Agroclimatic and weather package for KadiPy 2.0.0.

Importing ``kadi.weather`` performs zero filesystem, environment, or network I/O
and loads neither legacy modules nor optional ``geo`` dependencies (``CC-07``).
Isolated synthetic simulation lives exclusively in :mod:`kadi.weather.simulation`
and is intentionally excluded from ``kadi.weather.__all__`` (``CR-0006`` /
``QU-4-B``). Legacy v1.2.2 domain classes remain lazily resolvable via static
local imports until their coordinated removal in Phase 4 T9; ``WeatherSession``
has been removed per ``ADR-0004``.
"""

from __future__ import annotations

import warnings

from kadi.weather.drought import (
    PROVISIONAL_FORECAST_WEIGHTS,
    DailyRainProb,
    DroughtMethod,
    DroughtResult,
    DroughtSeverity,
    HurstResult,
    MarkovResult,
    RainProbResult,
    SPIResult,
    drought_severity,
    hurst_exponent,
    markov_transitions,
    rain_probability,
    spi,
)
from kadi.weather.growth import (
    CROP_PARAMS,
    CropGrowthParams,
    GDDResult,
    growing_degree_days,
)
from kadi.weather.location import AgroclimaticZone, Location, RainfallRegime
from kadi.weather.providers import (
    CHIRPS_DEFAULT_AVAILABILITY_LAG_DAYS,
    CHIRPS_V3_DAILY_RNL_URL,
    SOILGRIDS_CLASSIFICATION_URL,
    WRB_TO_SOIL_CLASS,
    ChirpsProvider,
    ForecastProvider,
    OpenMeteoProvider,
    SoilClass,
    SoilGridsProvider,
    SoilProvider,
    WeatherProvider,
    WeatherSourceName,
    fetch_merged_history,
)
from kadi.weather.report import (
    LocalityReport,
    export_locality_report,
    locality_report,
)
from kadi.weather.season import (
    CessationResult,
    OnsetResult,
    cessation,
    onset,
)
from kadi.weather.series import (
    WeatherSeries,
    build_daily_series,
    merge_precipitation_series,
    validate_weather_series,
)
from kadi.weather.session import Weather
from kadi.weather.water import (
    CROP_DEPLETION_FRACTION,
    CROP_KC,
    SOIL_PARAMS,
    CropStage,
    SoilParameters,
    WaterBalanceReport,
    WaterBalanceResult,
    crop_coefficient,
    crop_depletion_fraction,
    et0_hargreaves,
    et0_penman_monteith,
    runoff,
    soil_parameters,
    water_balance,
    water_balance_report,
)

__all__ = [
    "CHIRPS_DEFAULT_AVAILABILITY_LAG_DAYS",
    "CHIRPS_V3_DAILY_RNL_URL",
    "CROP_DEPLETION_FRACTION",
    "CROP_KC",
    "CROP_PARAMS",
    "PROVISIONAL_FORECAST_WEIGHTS",
    "SOILGRIDS_CLASSIFICATION_URL",
    "SOIL_PARAMS",
    "WRB_TO_SOIL_CLASS",
    "AgroclimaticZone",
    "CessationResult",
    "ChirpsProvider",
    "CropGrowthParams",
    "CropStage",
    "DailyRainProb",
    "DroughtMethod",
    "DroughtResult",
    "DroughtSeverity",
    "ForecastProvider",
    "GDDResult",
    "HurstResult",
    "LocalityReport",
    "Location",
    "MarkovResult",
    "OnsetResult",
    "OpenMeteoProvider",
    "RainProbResult",
    "RainfallRegime",
    "SPIResult",
    "SoilClass",
    "SoilGridsProvider",
    "SoilParameters",
    "SoilProvider",
    "WaterBalanceReport",
    "WaterBalanceResult",
    "Weather",
    "WeatherProvider",
    "WeatherSeries",
    "WeatherSourceName",
    "build_daily_series",
    "cessation",
    "crop_coefficient",
    "crop_depletion_fraction",
    "drought_severity",
    "et0_hargreaves",
    "et0_penman_monteith",
    "export_locality_report",
    "fetch_merged_history",
    "growing_degree_days",
    "hurst_exponent",
    "locality_report",
    "markov_transitions",
    "merge_precipitation_series",
    "onset",
    "rain_probability",
    "runoff",
    "soil_parameters",
    "spi",
    "validate_weather_series",
    "water_balance",
    "water_balance_report",
]

_DEPRECATED_LEGACY_MAP: dict[str, str] = {
    "WeatherData": "WeatherLoader",
    "RiskIndicators": "Risk",
}


def _resolve_legacy_class(name: str) -> object | None:
    """Resolve an unmigrated Phase 4 legacy class via static lazy import."""
    if name == "WeatherLoader":
        from kadi.weather.data import WeatherLoader

        return WeatherLoader
    if name == "Phenology":
        from kadi.weather.phenology import Phenology

        return Phenology
    if name == "Hydrology":
        from kadi.weather.hydrology import Hydrology

        return Hydrology
    if name == "Risk":
        from kadi.weather.risk import Risk

        return Risk
    return None


def __getattr__(name: str) -> object:
    """Lazily resolve unmigrated Phase 4 legacy weather classes without eager I/O.

    Args:
        name: Requested attribute name on ``kadi.weather``.

    Returns:
        The resolved attribute.

    Raises:
        AttributeError: If ``name`` is not a public export or transitional class.
    """
    legacy = _resolve_legacy_class(name)
    if legacy is not None:
        globals()[name] = legacy
        return legacy

    if name in _DEPRECATED_LEGACY_MAP:
        new_name = _DEPRECATED_LEGACY_MAP[name]
        warnings.warn(
            f"kadi.weather.{name} is deprecated and will be removed in KadiPy v2.0. "
            f"Use {new_name} instead.",
            category=DeprecationWarning,
            stacklevel=2,
        )
        resolved = _resolve_legacy_class(new_name)
        if resolved is not None:
            return resolved

    raise AttributeError(f"module 'kadi.weather' has no attribute '{name}'")
