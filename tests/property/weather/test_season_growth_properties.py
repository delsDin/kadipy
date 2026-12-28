"""Property-based tests (Hypothesis) for ``kadi.weather.season`` and ``kadi.weather.growth``.

Verifies chronological invariants (``FR-WE-32``, ``FR-WE-35``) and thermal-time
algebraic invariants (``FR-WE-40``, ``FR-WE-42``) across randomized valid inputs.
"""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from kadi.weather.growth import CROP_PARAMS, growing_degree_days
from kadi.weather.location import Location
from kadi.weather.season import cessation, onset

_LOCATIONS = (
    Location(lat=9.3372, lon=2.6303, name="Parakou"),
    Location(lat=7.75, lon=2.1833, name="Dassa"),
    Location(lat=6.3654, lon=2.4183, name="Cotonou"),
)
_YEAR_2025_INDEX = pd.date_range("2025-01-01", "2025-12-31", freq="D")


@pytest.mark.property
@pytest.mark.requirement("FR-WE-32")
@pytest.mark.requirement("FR-WE-35")
@settings(max_examples=60, deadline=None)
@given(
    loc_idx=st.integers(min_value=0, max_value=2),
    monthly_rain=st.lists(
        st.floats(min_value=0.0, max_value=15.0, allow_nan=False, allow_infinity=False),
        min_size=12,
        max_size=12,
    ),
    threshold_mm=st.floats(
        min_value=1.0, max_value=80.0, allow_nan=False, allow_infinity=False
    ),
)
def test_property_season_onset_bounds_and_cessation_never_precedes_onset(
    loc_idx: int,
    monthly_rain: list[float],
    threshold_mm: float,
) -> None:
    """Onset always stays within its seasonal window and cessation is never earlier than onset."""
    loc = _LOCATIONS[loc_idx]
    daily_values = [monthly_rain[ts.month - 1] for ts in _YEAR_2025_INDEX]
    precip = pd.Series(daily_values, index=_YEAR_2025_INDEX, dtype="float64")

    on = onset(precip, loc, year=2025)
    cess = cessation(precip, loc, year=2025, onset_result=on, threshold_mm=threshold_mm)

    if loc.regime == "unimodal":
        assert on.onset_2 is None
        assert cess.cessation_2 is None
        assert cess.duration_days_2 is None
        if on.onset_1 is not None:
            assert date(2025, 5, 1) <= on.onset_1 <= date(2025, 12, 31)
    else:
        if on.onset_1 is not None:
            assert date(2025, 1, 1) <= on.onset_1 <= date(2025, 7, 31)
        if on.onset_2 is not None:
            assert date(2025, 8, 1) <= on.onset_2 <= date(2025, 12, 31)

    if on.onset_1 is not None and cess.cessation_1 is not None:
        assert cess.cessation_1 >= on.onset_1
        assert cess.duration_days_1 == (cess.cessation_1 - on.onset_1).days
        assert cess.duration_days_1 >= 0
    if on.onset_2 is not None and cess.cessation_2 is not None:
        assert cess.cessation_2 >= on.onset_2
        assert cess.duration_days_2 == (cess.cessation_2 - on.onset_2).days
        assert cess.duration_days_2 >= 0


@pytest.mark.property
@pytest.mark.requirement("FR-WE-40")
@pytest.mark.requirement("FR-WE-42")
@settings(max_examples=80, deadline=None)
@given(
    crop=st.sampled_from(sorted(CROP_PARAMS)),
    pairs=st.lists(
        st.tuples(
            st.floats(
                min_value=-5.0, max_value=45.0, allow_nan=False, allow_infinity=False
            ),
            st.floats(
                min_value=0.0, max_value=10.0, allow_nan=False, allow_infinity=False
            ),
        ),
        min_size=1,
        max_size=60,
    ),
    t_upper_offset=st.floats(
        min_value=1.0, max_value=25.0, allow_nan=False, allow_infinity=False
    ),
)
def test_property_gdd_non_negative_capped_monotonic_and_stage_consistent(
    crop: str,
    pairs: list[tuple[float, float]],
    t_upper_offset: float,
) -> None:
    """GDD is non-negative, capped GDD <= uncapped GDD, pct_cycle in [0, 100], stage consistent."""
    idx = pd.date_range("2025-05-01", periods=len(pairs), freq="D")
    tmin = pd.Series([p[0] for p in pairs], index=idx, dtype="float64")
    tmax = pd.Series([p[0] + p[1] for p in pairs], index=idx, dtype="float64")
    t_upper = CROP_PARAMS[crop].t_base_c + t_upper_offset

    res_uncapped = growing_degree_days(
        tmin, tmax, crop, start=idx[0].date(), end=idx[-1].date()
    )
    res_capped = growing_degree_days(
        tmin, tmax, crop, start=idx[0].date(), end=idx[-1].date(), t_upper=t_upper
    )

    assert res_uncapped.gdd_accumulated >= 0.0
    assert res_capped.gdd_accumulated >= 0.0
    assert res_capped.gdd_accumulated <= res_uncapped.gdd_accumulated + 1e-9
    assert 0.0 <= res_uncapped.pct_cycle <= 100.0
    assert 0.0 <= res_capped.pct_cycle <= 100.0

    for res in (res_uncapped, res_capped):
        if res.pct_cycle > 90.0:
            assert res.stage == "maturity"
        elif res.pct_cycle > 60.0:
            assert res.stage == "flowering"
        else:
            assert res.stage == "vegetative"
