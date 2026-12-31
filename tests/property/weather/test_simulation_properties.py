"""Property-based tests (Hypothesis) for ``kadi.weather.simulation``.

Covers ``FR-WE-22``, ``FR-WE-73``, ``FR-X-06``, and ``CC-05``: physical bounds
of generated meteorological series, bit-identical determinism across seeds and
Benin agroclimatic zones, and viral ``simulated=True`` propagation.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from kadi.weather import Location
from kadi.weather.simulation import SyntheticWeatherProvider

_BENIN_LOCALITIES: tuple[Location, ...] = (
    Location(lat=6.3654, lon=2.4183, name="Cotonou"),
    Location(lat=7.1829, lon=1.9912, name="Abomey"),
    Location(lat=7.7500, lon=2.1833, name="Dassa-Zoume"),
    Location(lat=9.3372, lon=2.6303, name="Parakou"),
    Location(lat=11.8682, lon=3.3833, name="Malanville"),
)


@pytest.mark.property
@pytest.mark.requirement("FR-WE-22")
@pytest.mark.requirement("FR-WE-73")
@pytest.mark.requirement("CC-05")
@settings(max_examples=30, deadline=None)
@given(
    seed=st.integers(min_value=0, max_value=2**31 - 1),
    loc_idx=st.integers(min_value=0, max_value=len(_BENIN_LOCALITIES) - 1),
    year=st.integers(min_value=1995, max_value=2025),
    start_offset=st.integers(min_value=0, max_value=300),
    span_days=st.integers(min_value=1, max_value=45),
    forecast_days=st.integers(min_value=1, max_value=16),
)
def test_property_synthetic_series_obey_physical_bounds_and_determinism(
    seed: int,
    loc_idx: int,
    year: int,
    start_offset: int,
    span_days: int,
    forecast_days: int,
) -> None:
    """Any synthetic history or forecast obeys FR-WE-22 bounds and replays bit-identically."""
    loc = _BENIN_LOCALITIES[loc_idx]
    start_d = date(year, 1, 1) + timedelta(days=start_offset)
    end_d = start_d + timedelta(days=span_days - 1)

    def clock():
        return datetime(2026, 6, 15, 12, 0, tzinfo=UTC)

    p1 = SyntheticWeatherProvider(seed=seed, clock=clock)
    p2 = SyntheticWeatherProvider(seed=seed, clock=clock)

    hist1 = p1.fetch_history(loc, start=start_d, end=end_d)
    hist2 = p2.fetch_history(loc, start=start_d, end=end_d)
    assert hist1 == hist2
    assert hist1.simulated is True
    assert all(
        p.simulated and p.source == "kadi-synthetic-weather"
        for p in hist1.input_provenance
    )

    df = hist1.to_dataframe()
    assert len(df) == span_days
    assert np.isfinite(df["precip_mm"].to_numpy()).all()
    assert (df["precip_mm"] >= 0.0).all()
    assert ((df["temp_min_c"] >= -5.0) & (df["temp_min_c"] <= 55.0)).all()
    assert ((df["temp_max_c"] >= -5.0) & (df["temp_max_c"] <= 55.0)).all()
    assert (df["temp_min_c"] <= df["temp_max_c"]).all()
    assert (
        (df["relative_humidity_pct"] >= 0.0) & (df["relative_humidity_pct"] <= 100.0)
    ).all()
    assert (df["wind_speed_m_s"] >= 0.0).all()
    assert (df["solar_radiation_mj_m2"] >= 0.0).all()

    fc1 = p1.fetch_forecast(loc, days=forecast_days)
    fc2 = p2.fetch_forecast(loc, days=forecast_days)
    assert fc1 == fc2
    assert fc1.simulated is True
    fc_df = fc1.to_dataframe()
    assert len(fc_df) == forecast_days
    assert (
        (fc_df["precip_prob_pct"] >= 0.0) & (fc_df["precip_prob_pct"] <= 100.0)
    ).all()
    assert (fc_df["temp_min_c"] <= fc_df["temp_max_c"]).all()
    assert (fc_df["precip_mm"] >= 0.0).all()
