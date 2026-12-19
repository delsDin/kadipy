"""Shared internal type aliases, Protocols, and immutable result records.

Only types consumed by two or more modules belong here (D-TYPES-01).
Module-specific structures stay in their owning module.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Protocol, runtime_checkable

__all__ = [
    "DateInput",
    "ProvenanceEntry",
    "RainForecast",
    "RainProbabilityResult",
]

type DateInput = str | date | datetime


@dataclass(frozen=True, slots=True)
class ProvenanceEntry:
    """Immutable provenance record identifying a data source and simulation status.

    Args:
        source: Canonical source identifier (for example ``"open-meteo"`` or
            ``"wfp-hapi"``).
        simulated: Whether the data was synthetically generated.
        fetched_at_utc: Timezone-aware UTC timestamp of retrieval.

    Raises:
        ValueError: If ``source`` is blank or ``fetched_at_utc`` is naive.
    """

    source: str
    simulated: bool
    fetched_at_utc: datetime

    def __post_init__(self) -> None:
        """Validate provenance invariants and normalize timestamp to UTC (CC-12)."""
        if not self.source.strip():
            raise ValueError("ProvenanceEntry.source must be a non-empty string.")
        if self.fetched_at_utc.tzinfo is None:
            raise ValueError("ProvenanceEntry.fetched_at_utc must be timezone-aware.")
        object.__setattr__(self, "fetched_at_utc", self.fetched_at_utc.astimezone(UTC))


@dataclass(frozen=True, slots=True)
class RainProbabilityResult:
    """Typed rain probability summary exchanged between weather and market modules.

    Args:
        tomorrow: Rain probability for the next day in ``[0.0, 1.0]``.
        days: Forecast horizon in days (must be ``>= 1``).
        simulated: Whether any underlying input was simulated.
        input_provenance: Tuple of provenance entries contributing to the result.

    Raises:
        ValueError: If ``tomorrow`` is outside ``[0.0, 1.0]`` or ``days < 1``.
    """

    tomorrow: float
    days: int
    simulated: bool
    input_provenance: tuple[ProvenanceEntry, ...]

    def __post_init__(self) -> None:
        """Validate probability bounds and forecast horizon."""
        if not (0.0 <= self.tomorrow <= 1.0):
            raise ValueError(
                f"RainProbabilityResult.tomorrow must be in [0.0, 1.0], "
                f"got {self.tomorrow}."
            )
        if self.days < 1:
            raise ValueError(
                f"RainProbabilityResult.days must be >= 1, got {self.days}."
            )


@runtime_checkable
class RainForecast(Protocol):
    """Structural interface decoupling ``kadi.market`` from ``kadi.weather``."""

    def rain_probability(self, days: int = 1) -> RainProbabilityResult:
        """Return a typed rain probability forecast for the next ``days`` days."""
        ...
