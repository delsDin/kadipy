"""Performance budget tests for ``kadi.weather.water``.

Enforces the ``REACTORISATION.md`` section 6 budget: 10-year daily water
balance (``3,650`` days) under ``0.5 s`` for both Hargreaves and Penman-Monteith.
"""

from __future__ import annotations

import math
import time
from pathlib import Path

import pandas as pd
import pytest

from kadi.weather import Location, water_balance

_REPO_ROOT = Path(__file__).resolve().parents[3]
_UC3_10Y_CSV = (
    _REPO_ROOT
    / "tests"
    / "reference"
    / "datasets"
    / "v1.0.0"
    / "uc3"
    / "water_balance_daily_3650d_2011_2020.csv"
)
_WIND_10M_TO_2M = 4.87 / math.log(67.8 * 10.0 - 5.42)


@pytest.mark.performance
@pytest.mark.requirement("FR-WE-54")
@pytest.mark.use_case("UC-3")
def test_water_balance_10_year_performance_under_budget() -> None:
    """10-year daily water balance runs well below the 0.5 s budget."""
    raw = pd.read_csv(_UC3_10Y_CSV)
    df = pd.DataFrame(
        {
            "date": raw["date"],
            "precip_mm": raw["precipitation"],
            "temp_min_c": raw["temperature_min"],
            "temp_max_c": raw["temperature_max"],
            "relative_humidity_pct": raw["relative_humidity_mean"],
            "wind_speed_m_s": raw["wind_speed_10m_mean"] * _WIND_10M_TO_2M / 3.6,
            "solar_radiation_mj_m2": raw["shortwave_radiation_sum"],
        }
    )
    loc = Location(lat=9.3041, lon=2.0890, name="Abomey")

    t0 = time.perf_counter()
    res_h = water_balance(df, loc, crop="maize", soil="loamy")
    elapsed_h = time.perf_counter() - t0
    assert len(res_h.to_dataframe()) == len(df)
    assert elapsed_h < 0.5, (
        f"10y Hargreaves water_balance took {elapsed_h:.3f}s (>= 0.5s)"
    )

    t1 = time.perf_counter()
    res_pm = water_balance(df, loc, crop="maize", soil="loamy", elevation_m=220.0)
    elapsed_pm = time.perf_counter() - t1
    assert len(res_pm.to_dataframe()) == len(df)
    assert elapsed_pm < 0.5, (
        f"10y Penman-Monteith water_balance took {elapsed_pm:.3f}s (>= 0.5s)"
    )
