"""Property-based tests (Hypothesis) for ``kadi.weather.drought``.

Verifies mathematical and statistical invariants across ``drought_severity``,
``markov_transitions``, ``hurst_exponent``, and ``rain_probability``.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from kadi._types import RainProbabilityResult
from kadi.weather.drought import (
    PROVISIONAL_FORECAST_WEIGHTS,
    drought_severity,
    hurst_exponent,
    markov_transitions,
    rain_probability,
)

_SEVERITY_ORDER: dict[str, int] = {
    "extremely_dry": 0,
    "severely_dry": 1,
    "moderately_dry": 2,
    "near_normal": 3,
    "moderately_wet": 4,
    "very_wet": 5,
    "extremely_wet": 6,
}


@pytest.mark.property
@pytest.mark.requirement("FR-WE-62")
@settings(max_examples=120, deadline=None)
@given(
    a=st.floats(min_value=-10.0, max_value=10.0, allow_nan=False, allow_infinity=False),
    b=st.floats(min_value=-10.0, max_value=10.0, allow_nan=False, allow_infinity=False),
)
def test_drought_severity_is_exhaustive_and_monotonic(a: float, b: float) -> None:
    """drought_severity partitions all finite reals monotonically into 7 valid classes."""
    lo, hi = (a, b) if a <= b else (b, a)
    sev_lo = drought_severity(lo)
    sev_hi = drought_severity(hi)
    assert sev_lo in _SEVERITY_ORDER
    assert sev_hi in _SEVERITY_ORDER
    assert _SEVERITY_ORDER[sev_lo] <= _SEVERITY_ORDER[sev_hi]


@pytest.mark.property
@pytest.mark.requirement("FR-WE-63")
@pytest.mark.requirement("FR-WE-64")
@settings(max_examples=80, deadline=None)
@given(
    values=st.lists(
        st.one_of(
            st.floats(
                min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False
            ),
            st.just(float("nan")),
        ),
        min_size=45,
        max_size=120,
    ),
    min_mm=st.floats(
        min_value=0.1, max_value=20.0, allow_nan=False, allow_infinity=False
    ),
)
def test_markov_transitions_rows_are_stochastic_when_observed(
    values: list[float],
    min_mm: float,
) -> None:
    """Observed Markov rows lie in [0, 1] and sum strictly to 1.0; unobserved rows are (0, 0)."""
    arr = np.asarray(values, dtype=np.float64)
    valid_pairs = (~np.isnan(arr[:-1])) & (~np.isnan(arr[1:]))
    n_valid = int(np.sum(valid_pairs))
    if n_valid < 30:
        return

    res = markov_transitions(pd.Series(arr), min_mm=min_mm, min_transitions=30)
    assert res.transitions_count == n_valid
    for p in (res.p_dry_dry, res.p_dry_wet, res.p_wet_dry, res.p_wet_wet):
        assert 0.0 <= p <= 1.0

    prev_valid = arr[:-1][valid_pairs]
    has_dry_from = bool((prev_valid < min_mm).any())
    has_wet_from = bool((prev_valid >= min_mm).any())

    if has_dry_from:
        assert math.isclose(res.p_dry_dry + res.p_dry_wet, 1.0, abs_tol=1e-12)
    else:
        assert (res.p_dry_dry, res.p_dry_wet) == (0.0, 0.0)

    if has_wet_from:
        assert math.isclose(res.p_wet_dry + res.p_wet_wet, 1.0, abs_tol=1e-12)
    else:
        assert (res.p_wet_dry, res.p_wet_wet) == (0.0, 0.0)


@pytest.mark.property
@pytest.mark.requirement("FR-WE-65")
@settings(max_examples=50, deadline=None)
@given(
    seed=st.integers(min_value=0, max_value=10_000),
    n=st.integers(min_value=120, max_value=600),
    scale=st.floats(
        min_value=0.1, max_value=50.0, allow_nan=False, allow_infinity=False
    ),
)
def test_hurst_exponent_always_bounded_within_0_01_to_0_99(
    seed: int,
    n: int,
    scale: float,
) -> None:
    """Any valid non-constant series of length >= 120 produces Hurst in [0.01, 0.99]."""
    rng = np.random.default_rng(seed)
    series = pd.Series(rng.normal(loc=0.0, scale=scale, size=n))
    res = hurst_exponent(series)
    assert 0.01 <= res.hurst_exponent <= 0.99
    assert res.sample_days == n


@pytest.mark.property
@pytest.mark.requirement("FR-WE-66")
@pytest.mark.requirement("FR-WE-67")
@pytest.mark.requirement("FR-MA-39")
@settings(max_examples=60, deadline=None)
@given(
    days=st.integers(min_value=1, max_value=7),
    min_mm=st.floats(
        min_value=0.1, max_value=10.0, allow_nan=False, allow_infinity=False
    ),
    probs=st.lists(
        st.one_of(
            st.floats(
                min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False
            ),
            st.just(float("nan")),
            st.just(float("inf")),
        ),
        min_size=8,
        max_size=8,
    ),
)
def test_rain_probability_bounds_convex_blend_and_markov_event_invariants(
    days: int,
    min_mm: float,
    probs: list[float],
) -> None:
    """rain_probability always returns bounded scores matching exact convex blending and RainProbabilityResult."""
    hist = pd.Series(
        [0.0, 15.0, 15.0, 0.0] * 15,
        index=pd.date_range("2026-01-01", periods=60, freq="D", name="date"),
    )
    fc = pd.DataFrame(
        {"precip_prob_pct": probs},
        index=pd.date_range("2026-03-02", periods=8, freq="D", name="date"),
    )

    res = rain_probability(fc, hist, days=days, min_mm=min_mm)
    assert isinstance(res, RainProbabilityResult)
    assert res.days == days
    assert len(res.horizons) == days
    assert res.tomorrow == res.horizons[0].prob
    assert res.markov_event == f"daily_sum_ge_{float(min_mm)}mm"
    assert res.experimental is True
    assert res.calibrated is False
    assert res.event_aligned is False

    for k, item in enumerate(res.horizons, start=1):
        assert item.horizon_days == k
        assert 0.0 <= item.prob <= 1.0
        assert 0.0 <= item.markov_prob <= 1.0
        if math.isfinite(probs[k]):
            w_fc = PROVISIONAL_FORECAST_WEIGHTS[k]
            expected = w_fc * (probs[k] / 100.0) + (1.0 - w_fc) * item.markov_prob
            assert item.forecast_prob == pytest.approx(probs[k] / 100.0, abs=1e-12)
            assert item.forecast_weight == pytest.approx(w_fc, abs=1e-12)
            assert item.prob == pytest.approx(expected, abs=1e-12)
        else:
            assert item.forecast_prob is None
            assert item.forecast_weight == 0.0
            assert item.prob == pytest.approx(item.markov_prob, abs=1e-12)
