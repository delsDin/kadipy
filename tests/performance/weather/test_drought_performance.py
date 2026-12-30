"""Performance benchmarks for ``kadi.weather.drought``.

Verifies 30-year SPI-3, Markov transitions, Hurst exponent, and 7-day rain
probability computations remain well within the documented ``< 200 ms`` budget
and substantially faster than the legacy ``230 ms`` Hurst baseline
(``REACTORISATION.md`` section 6).
"""

from __future__ import annotations

import time
from pathlib import Path

import pandas as pd
import pytest

from kadi.weather.drought import (
    hurst_exponent,
    markov_transitions,
    rain_probability,
    spi,
)

_UC2_DAILY_CSV = (
    Path(__file__).resolve().parents[3]
    / "tests/reference/datasets/v1.0.0/uc2/climate_daily_abomey_1991_2020.csv"
)


@pytest.mark.performance
@pytest.mark.requirement("FR-WE-60")
@pytest.mark.requirement("FR-WE-63")
@pytest.mark.requirement("FR-WE-65")
@pytest.mark.requirement("FR-WE-66")
def test_drought_30y_calculations_stay_within_performance_budget() -> None:
    """30-year SPI-3, Markov, Hurst, and 7-day rain_probability stay well under 200 ms each."""
    df = pd.read_csv(_UC2_DAILY_CSV, parse_dates=["date"], index_col="date")
    precip = df["precipitation"]
    forecast = pd.DataFrame(
        {"precip_prob_pct": [10.0, 20.0, 35.0, 40.0, 15.0, 5.0, 10.0, 25.0]},
        index=pd.date_range("2021-01-01", periods=8, freq="D", name="date"),
    )

    # Warm lazy scipy import before timing spi() compute cost.
    spi(precip, window_months=3)

    t0 = time.perf_counter()
    spi(precip, window_months=3)
    spi_s = time.perf_counter() - t0

    t1 = time.perf_counter()
    markov_transitions(precip, min_mm=1.0)
    markov_s = time.perf_counter() - t1

    t2 = time.perf_counter()
    hurst_exponent(precip)
    hurst_s = time.perf_counter() - t2

    t3 = time.perf_counter()
    rain_probability(forecast, precip, days=7, min_mm=1.0)
    rain_s = time.perf_counter() - t3

    assert spi_s < 0.20, f"spi took {spi_s:.3f}s"
    assert markov_s < 0.20, f"markov_transitions took {markov_s:.3f}s"
    assert hurst_s < 0.20, f"hurst_exponent took {hurst_s:.3f}s"
    assert rain_s < 0.20, f"rain_probability took {rain_s:.3f}s"
