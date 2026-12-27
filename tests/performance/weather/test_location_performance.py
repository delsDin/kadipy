"""Performance budget tests for pure-Python Benin ADM0 ``Location`` checks."""

from __future__ import annotations

import time

import pytest

from kadi.weather import Location


@pytest.mark.performance
@pytest.mark.requirement("FR-WE-02")
def test_location_pure_python_covers_stays_within_budget() -> None:
    """Pure-Python covers validation on 8,864-vertex ADM0 polygon stays < 10 ms/call."""
    # Warm up bytecode cache
    _ = Location(lat=6.3654, lon=2.4183, name="Cotonou")

    iterations = 100
    t0 = time.perf_counter()
    for _ in range(iterations):
        _ = Location(lat=6.3654, lon=2.4183, name="Cotonou")
    avg_ms = (time.perf_counter() - t0) / iterations * 1000.0
    assert avg_ms < 10.0, (
        f"Location covers check took {avg_ms:.3f} ms/call (budget < 10 ms)"
    )
