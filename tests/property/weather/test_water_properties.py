"""Property-based tests for ``kadi.weather.water`` hydrological invariants.

Covers ``FR-WE-50``, ``FR-WE-51``, ``FR-WE-54``, ``FR-WE-55``, and ``FR-WE-56``
using Hypothesis with deterministic derandomized execution.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from kadi.weather.location import Location
from kadi.weather.water import (
    CropStage,
    SoilParameters,
    crop_coefficient,
    et0_hargreaves,
    et0_penman_monteith,
    runoff,
    water_balance,
)

_ABOMEY = Location(lat=9.3041, lon=2.0890, name="Abomey")


@pytest.mark.property
@pytest.mark.requirement("FR-WE-54")
@pytest.mark.requirement("FR-WE-55")
@settings(max_examples=40, deadline=None, derandomize=True)
@given(
    n_days=st.integers(min_value=1, max_value=45),
    precip_vals=st.lists(
        st.floats(
            min_value=0.0, max_value=120.0, allow_nan=False, allow_infinity=False
        ),
        min_size=45,
        max_size=45,
    ),
    tmin_vals=st.lists(
        st.floats(
            min_value=12.0, max_value=28.0, allow_nan=False, allow_infinity=False
        ),
        min_size=45,
        max_size=45,
    ),
    tdiff_vals=st.lists(
        st.floats(min_value=0.0, max_value=18.0, allow_nan=False, allow_infinity=False),
        min_size=45,
        max_size=45,
    ),
    taw_mm=st.floats(
        min_value=2.0, max_value=300.0, allow_nan=False, allow_infinity=False
    ),
    cn_amc2=st.floats(
        min_value=35.0, max_value=100.0, allow_nan=False, allow_infinity=False
    ),
    init_frac=st.floats(
        min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False
    ),
    crop=st.sampled_from(["maize", "rice", "cassava", "sorghum", "tomato"]),
    stage=st.sampled_from(["initial", "mid", "end"]),
    depletion_override=st.one_of(
        st.none(),
        st.floats(
            min_value=0.05, max_value=0.95, allow_nan=False, allow_infinity=False
        ),
    ),
    prior_precip=st.one_of(
        st.none(),
        st.lists(
            st.floats(
                min_value=0.0, max_value=60.0, allow_nan=False, allow_infinity=False
            ),
            min_size=0,
            max_size=5,
        ),
    ),
)
def test_property_water_balance_conservation_and_bounds(
    n_days: int,
    precip_vals: list[float],
    tmin_vals: list[float],
    tdiff_vals: list[float],
    taw_mm: float,
    cn_amc2: float,
    init_frac: float,
    crop: str,
    stage: CropStage,
    depletion_override: float | None,
    prior_precip: list[float] | None,
) -> None:
    """water_balance obeys unconditional FAO-56 Ch. 8 mass conservation and Ks/ETa coherence even at low TAW."""
    dates = pd.date_range("2020-05-01", periods=n_days, freq="D", name="date")
    tmin = tmin_vals[:n_days]
    tmax = [lo + dt for lo, dt in zip(tmin, tdiff_vals[:n_days], strict=True)]
    df = pd.DataFrame(
        {
            "precip_mm": precip_vals[:n_days],
            "temp_min_c": tmin,
            "temp_max_c": tmax,
        },
        index=dates,
    )
    soil = SoilParameters("loamy", taw_mm, cn_amc2, 15.0, "Hypothesis synthetic")
    init_def = init_frac * taw_mm
    init_reserve = taw_mm - init_def

    result = water_balance(
        df,
        _ABOMEY,
        crop=crop,
        soil=soil,
        stage=stage,
        initial_deficit_mm=init_def,
        depletion_fraction=depletion_override,
        prior_precip_mm=prior_precip,
    )
    daily = result.to_dataframe()
    kc = crop_coefficient(crop, stage)

    assert (daily["deficit_mm"] >= 0.0).all()
    assert (daily["deficit_mm"] <= taw_mm + 1e-12).all()
    assert (daily["reserve_mm"] >= 0.0).all()
    assert (daily["reserve_mm"] <= taw_mm + 1e-12).all()
    assert (
        float((daily["reserve_mm"] + daily["deficit_mm"] - taw_mm).abs().max()) <= 1e-9
    )
    assert (daily["raw_mm"] >= 0.10 * taw_mm - 1e-12).all()
    assert (daily["raw_mm"] <= 0.80 * taw_mm + 1e-12).all()
    assert (daily["ks"] >= 0.0).all()
    assert (daily["ks"] <= 1.0 + 1e-12).all()
    assert np.allclose(daily["stress_index"], 1.0 - daily["ks"], atol=1e-12)
    assert (daily["stress_index"] >= 0.0).all()
    assert (daily["stress_index"] <= 1.0 + 1e-12).all()
    assert (daily["runoff_mm"] >= 0.0).all()
    assert (daily["runoff_mm"] <= daily["precip_mm"] + 1e-12).all()
    assert (daily["effective_precip_mm"] >= 0.0).all()
    assert (daily["et0_mm"] >= 0.0).all()
    assert np.allclose(daily["etc_mm"], daily["et0_mm"] * kc, atol=1e-12)
    assert (daily["eta_mm"] >= 0.0).all()
    assert (daily["eta_mm"] <= daily["etc_mm"] + 1e-12).all()
    assert np.allclose(daily["eta_mm"], daily["ks"] * daily["etc_mm"], atol=1e-9)
    assert (daily["unmet_etc_mm"] >= 0.0).all()
    assert np.allclose(
        daily["unmet_etc_mm"], daily["stress_index"] * daily["etc_mm"], atol=1e-9
    )
    assert np.allclose(
        daily["etc_mm"], daily["eta_mm"] + daily["unmet_etc_mm"], atol=1e-9
    )
    assert (daily["deep_percolation_mm"] >= 0.0).all()

    # Unconditional daily mass closure on EVERY day (zero silent clipping)
    prev_reserve = init_reserve
    for idx in range(n_days):
        cur_reserve = float(daily["reserve_mm"].iloc[idx])
        p_eff = float(daily["effective_precip_mm"].iloc[idx])
        eta = float(daily["eta_mm"].iloc[idx])
        dp = float(daily["deep_percolation_mm"].iloc[idx])
        assert cur_reserve - prev_reserve == pytest.approx(p_eff - eta - dp, abs=1e-9)
        prev_reserve = cur_reserve

    # Unconditional cumulative mass closure and demand partitioning
    final_reserve = float(daily["reserve_mm"].iloc[-1])
    assert final_reserve - init_reserve == pytest.approx(
        result.total_effective_precip_mm
        - result.total_eta_mm
        - result.total_deep_percolation_mm,
        abs=1e-7,
    )
    assert result.total_precip_mm == pytest.approx(
        float(daily["runoff_mm"].sum()) + result.total_effective_precip_mm,
        abs=1e-7,
    )
    assert result.total_etc_mm == pytest.approx(
        result.total_eta_mm + result.total_unmet_etc_mm,
        abs=1e-7,
    )


@pytest.mark.property
@pytest.mark.requirement("FR-WE-56")
@settings(max_examples=60, deadline=None, derandomize=True)
@given(
    precip_mm=st.floats(
        min_value=0.0, max_value=250.0, allow_nan=False, allow_infinity=False
    ),
    delta_mm=st.floats(
        min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False
    ),
    cn_amc2=st.floats(
        min_value=30.0, max_value=100.0, allow_nan=False, allow_infinity=False
    ),
)
def test_property_runoff_bounds_amc_ordering_and_effective_precip_monotonicity(
    precip_mm: float,
    delta_mm: float,
    cn_amc2: float,
) -> None:
    """Runoff is bounded in [0, P], ordered AMC I <= AMC II <= AMC III, and P - Q increases in P."""
    q1 = runoff(precip_mm, cn_amc2, prior_5d_precip_mm=5.0)
    q2 = runoff(precip_mm, cn_amc2, prior_5d_precip_mm=20.0)
    q3 = runoff(precip_mm, cn_amc2, prior_5d_precip_mm=50.0)

    assert 0.0 <= q1 <= q2 + 1e-12
    assert q2 <= q3 + 1e-12
    assert q3 <= precip_mm + 1e-12

    p_higher = precip_mm + delta_mm
    q2_higher = runoff(p_higher, cn_amc2, prior_5d_precip_mm=20.0)
    assert q2_higher >= q2 - 1e-12
    assert (p_higher - q2_higher) >= (precip_mm - q2) - 1e-12


@pytest.mark.property
@pytest.mark.requirement("FR-WE-50")
@pytest.mark.requirement("FR-WE-51")
@settings(max_examples=40, deadline=None, derandomize=True)
@given(
    tmin=st.floats(
        min_value=5.0, max_value=28.0, allow_nan=False, allow_infinity=False
    ),
    tdiff=st.floats(
        min_value=0.0, max_value=14.0, allow_nan=False, allow_infinity=False
    ),
    tdiff_extra=st.floats(
        min_value=0.0, max_value=6.0, allow_nan=False, allow_infinity=False
    ),
    doy=st.integers(min_value=1, max_value=366),
    lat_deg=st.floats(
        min_value=-60.0, max_value=60.0, allow_nan=False, allow_infinity=False
    ),
    rh=st.floats(
        min_value=10.0, max_value=100.0, allow_nan=False, allow_infinity=False
    ),
    wind=st.floats(min_value=0.0, max_value=8.0, allow_nan=False, allow_infinity=False),
    rs=st.floats(min_value=0.0, max_value=28.0, allow_nan=False, allow_infinity=False),
    elev=st.floats(
        min_value=0.0, max_value=2500.0, allow_nan=False, allow_infinity=False
    ),
)
def test_property_et0_non_negative_hargreaves_monotonic_and_vector_scalar_parity(
    tmin: float,
    tdiff: float,
    tdiff_extra: float,
    doy: int,
    lat_deg: float,
    rh: float,
    wind: float,
    rs: float,
    elev: float,
) -> None:
    """ET0 formulas are finite/non-negative, Hargreaves grows with Tmax, and Eq.17 matches Eq.19 at RHmin=RHmax."""
    tmax = tmin + tdiff
    et0_h_lo = et0_hargreaves(tmin, tmax, doy, lat_deg)
    et0_h_hi = et0_hargreaves(tmin, tmax + tdiff_extra, doy, lat_deg)
    assert np.isfinite(et0_h_lo) and et0_h_lo >= 0.0
    assert np.isfinite(et0_h_hi) and et0_h_hi >= et0_h_lo - 1e-12

    et0_pm_eq19 = et0_penman_monteith(
        tmin,
        tmax,
        wind,
        rs,
        lat_deg=lat_deg,
        day_of_year=doy,
        elevation_m=elev,
        relative_humidity_pct=rh,
    )
    et0_pm_eq17_same = et0_penman_monteith(
        tmin,
        tmax,
        wind,
        rs,
        lat_deg=lat_deg,
        day_of_year=doy,
        elevation_m=elev,
        rh_min_pct=rh,
        rh_max_pct=rh,
    )
    assert np.isfinite(et0_pm_eq19) and et0_pm_eq19 >= 0.0
    # When RHmin == RHmax == RHmean, FAO-56 Eq. 17 collapses identically to Eq. 19
    assert et0_pm_eq17_same == pytest.approx(et0_pm_eq19, abs=1e-12)
