"""Performance budget tests for pure-Python Benin ADM0 ``Location`` checks."""

from __future__ import annotations

import statistics
import time

import pytest

from kadi.weather import Location

# Representative Benin coordinates spanning South, Centre, North, border, and the
# densest latitude strip (strip 215, 694 edges along northern river meanders).
_BENCHMARK_POINTS: tuple[tuple[str, float, float], ...] = (
    ("Cotonou", 6.3654, 2.4183),
    ("Dassa-Zoume", 7.75, 2.1833),
    ("Parakou", 9.3372, 2.6303),
    ("Malanville", 11.8682, 3.3833),
    ("Northern dense strip", 11.4318, 2.8),
)


@pytest.mark.performance
@pytest.mark.requirement("FR-WE-02")
def test_location_pure_python_covers_stays_within_budget() -> None:
    """Pure-Python covers validation on 8,864-vertex ADM0 polygon stays < 10 ms/call.

    Uses the median across 5 timed rounds (100 constructions per round spanning
    representative Benin latitudes including the densest strip) to filter
    transient shared-runner preemption noise while catching real regressions.
    """
    # Warm up bytecode and compiled constants.
    for name, lat, lon in _BENCHMARK_POINTS:
        _ = Location(lat=lat, lon=lon, name=name)

    rounds = 5
    calls_per_round = 100
    n_points = len(_BENCHMARK_POINTS)
    round_avg_ms: list[float] = []

    for _ in range(rounds):
        t0 = time.perf_counter()
        for step in range(calls_per_round):
            name, lat, lon = _BENCHMARK_POINTS[step % n_points]
            _ = Location(lat=lat, lon=lon, name=name)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        round_avg_ms.append(elapsed_ms / calls_per_round)

    median_ms = statistics.median(round_avg_ms)
    assert median_ms < 10.0, (
        f"Location covers check median took {median_ms:.3f} ms/call "
        f"(rounds={[round(v, 3) for v in round_avg_ms]}, budget < 10 ms)"
    )
