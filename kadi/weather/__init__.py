"""Agroclimatic and weather package for KadiPy 2.0.0.

Importing ``kadi.weather`` performs zero filesystem, environment, or network I/O
and loads neither legacy modules nor optional ``geo`` dependencies (``CC-07``).
Unmigrated v1.2.2 domain classes (including the ``Weather`` facade scheduled
for lot T8) remain lazily resolvable via static local imports until their
scheduled Phase 4 lots (T3 to T8).
"""

from __future__ import annotations

import warnings

from kadi.weather.location import AgroclimaticZone, Location, RainfallRegime
from kadi.weather.providers import (
    ForecastProvider,
    SoilClass,
    SoilProvider,
    WeatherProvider,
    WeatherSourceName,
)

__all__ = [
    "AgroclimaticZone",
    "ForecastProvider",
    "Location",
    "RainfallRegime",
    "SoilClass",
    "SoilProvider",
    "WeatherProvider",
    "WeatherSourceName",
]

_DEPRECATED_LEGACY_MAP: dict[str, str] = {
    "WeatherSession": "Weather",
    "WeatherData": "WeatherLoader",
    "RiskIndicators": "Risk",
}


def _resolve_legacy_class(name: str) -> object | None:
    """Resolve an unmigrated Phase 4 legacy class via static lazy import."""
    if name == "Weather":
        from kadi.weather.session import Weather

        return Weather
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
