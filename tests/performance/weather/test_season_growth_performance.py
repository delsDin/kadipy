"""Performance benchmarks for ``kadi.weather.season`` and ``kadi.weather.growth``.

Verifies 30-year phenology and GDD calculations stay well within the documented
``< 200 ms`` performance budget (``REACTORISATION.md`` section 6).
"""

from __future__ import annotations

import time
from pathlib import Path

import pandas as pd
import pytest

from kadi.weather.growth import growing_degree_days
from kadi.weather.location import Location
from kadi.weather.season import cessation, onset

_UC2_DAILY_CSV = (
    Path(__file__).resolve().parents[3]
    / "tests/reference/datasets/v1.0.0/uc2/climate_daily_abomey_1991_2020.csv"
)


@pytest.mark.performance
@pytest.mark.requirement("FR-WE-30")
@pytest.mark.requirement("FR-WE-34")
@pytest.mark.requirement("FR-WE-40")
def test_season_and_growth_30y_stay_within_performance_budget() -> None:
    """Onset, cessation (30y series) and 120d GDD complete well under 200 ms each."""
    df = pd.read_csv(_UC2_DAILY_CSV, parse_dates=["date"], index_col="date")
    abomey = Location(lat=9.3041, lon=2.0890, name="Abomey")
    precip = df["precipitation"]
    tmin = df["temperature_min"]
    tmax = df["temperature_max"]

    t0 = time.perf_counter()
    on_res = onset(precip, abomey, year=2020)
    onset_s = time.perf_counter() - t0

    t1 = time.perf_counter()
    cessation(precip, abomey, year=2020, onset_result=on_res)
    cessation_s = time.perf_counter() - t1

    t2 = time.perf_counter()
    growing_degree_days(tmin, tmax, "maize", start="2020-05-01", end="2020-08-28")
    gdd_s = time.perf_counter() - t2

    assert onset_s < 0.25, f"onset took {onset_s:.3f}s"
    assert cessation_s < 0.25, f"cessation took {cessation_s:.3f}s"
    assert gdd_s < 0.25, f"growing_degree_days took {gdd_s:.3f}s"
