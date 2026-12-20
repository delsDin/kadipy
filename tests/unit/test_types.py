"""Unit tests for kadi._types shared Protocols and immutable records."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta, timezone

import pytest

from kadi._types import ProvenanceEntry, RainForecast, RainProbabilityResult


@pytest.mark.unit
@pytest.mark.requirement("CC-12")
def test_provenance_entry_valid_and_invariants() -> None:
    """ProvenanceEntry enforces non-empty source and timezone-aware UTC timestamp."""
    ts = datetime(2026, 5, 15, 12, 0, tzinfo=UTC)
    entry = ProvenanceEntry(source="open-meteo", simulated=False, fetched_at_utc=ts)
    assert entry.source == "open-meteo"
    assert entry.simulated is False
    assert entry.fetched_at_utc == ts

    with pytest.raises(FrozenInstanceError):
        entry.simulated = True  # type: ignore[misc]

    with pytest.raises(ValueError, match="non-empty"):
        ProvenanceEntry(source="  ", simulated=False, fetched_at_utc=ts)

    with pytest.raises(ValueError, match="timezone-aware"):
        ProvenanceEntry(
            source="open-meteo",
            simulated=False,
            fetched_at_utc=datetime(2026, 5, 15, 12, 0),
        )

    # Non-UTC timezone-aware timestamp must be normalized to UTC (CC-12).
    wat_tz = timezone(timedelta(hours=1))
    wat_ts = datetime(2026, 5, 15, 13, 0, tzinfo=wat_tz)
    normalized = ProvenanceEntry(
        source="open-meteo", simulated=False, fetched_at_utc=wat_ts
    )
    assert normalized.fetched_at_utc.tzinfo == UTC
    assert normalized.fetched_at_utc == datetime(2026, 5, 15, 12, 0, tzinfo=UTC)


@pytest.mark.unit
@pytest.mark.requirement("FR-MA-62")
def test_rain_probability_result_bounds_and_protocol() -> None:
    """RainProbabilityResult validates [0.0, 1.0] and days >= 1; RainForecast is runtime-checkable."""
    ts = datetime(2026, 5, 15, 12, 0, tzinfo=UTC)
    prov = (ProvenanceEntry(source="open-meteo", simulated=False, fetched_at_utc=ts),)
    res = RainProbabilityResult(
        tomorrow=0.65, days=1, simulated=False, input_provenance=prov
    )
    assert res.tomorrow == 0.65

    with pytest.raises(ValueError, match=r"\[0\.0, 1\.0\]"):
        RainProbabilityResult(
            tomorrow=1.2, days=1, simulated=False, input_provenance=prov
        )

    with pytest.raises(ValueError, match=">= 1"):
        RainProbabilityResult(
            tomorrow=0.2, days=0, simulated=False, input_provenance=prov
        )

    class _FakeWeather:
        def rain_probability(self, days: int = 1) -> RainProbabilityResult:
            return RainProbabilityResult(
                tomorrow=0.3, days=days, simulated=False, input_provenance=prov
            )

    class _NotWeather:
        pass

    assert isinstance(_FakeWeather(), RainForecast)
    assert not isinstance(_NotWeather(), RainForecast)
