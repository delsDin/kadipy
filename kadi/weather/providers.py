"""Provider protocols and source types for ``kadi.weather``.

Defines the injectable provider contracts (``WeatherProvider``,
``ForecastProvider``, ``SoilProvider``) and canonical source/soil type aliases
for ``kadi.weather`` without performing any I/O or implementing network
adapters (concrete Open-Meteo, CHIRPS, and SoilGrids providers are scheduled
for later Phase 4 lots).
"""

from __future__ import annotations

from datetime import date
from typing import Literal, Protocol, runtime_checkable

from kadi._types import ProvenanceEntry
from kadi.weather.location import Location

__all__ = [
    "ForecastProvider",
    "SoilClass",
    "SoilProvider",
    "WeatherProvider",
    "WeatherSourceName",
]

type WeatherSourceName = Literal["open-meteo", "chirps", "merged"]
type SoilClass = Literal["ferruginous", "ferrallitic", "sandy", "loamy"]


@runtime_checkable
class WeatherProvider(Protocol):
    """Protocol for historical daily weather providers."""

    source_name: str

    def fetch_history(
        self,
        location: Location,
        *,
        start: date,
        end: date,
        ttl_s: float = 31_536_000.0,
    ) -> object:
        """Fetch historical daily weather observations for a locality."""
        ...  # pragma: no cover


@runtime_checkable
class ForecastProvider(Protocol):
    """Protocol for short-term daily weather forecast providers."""

    source_name: str

    def fetch_forecast(
        self,
        location: Location,
        *,
        days: int = 7,
        ttl_s: float = 86_400.0,
    ) -> object:
        """Fetch short-term daily weather forecasts for a locality."""
        ...  # pragma: no cover


@runtime_checkable
class SoilProvider(Protocol):
    """Protocol for locality soil classification providers."""

    source_name: str

    def fetch_soil_class(
        self,
        location: Location,
        *,
        ttl_s: float = 31_536_000.0,
    ) -> tuple[SoilClass, ProvenanceEntry]:
        """Fetch the canonical English soil class and provenance for a locality."""
        ...  # pragma: no cover
