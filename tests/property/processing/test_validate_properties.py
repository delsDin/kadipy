"""Property-based tests for ``kadi.processing.validate`` (FR-DA-20 to FR-DA-26)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from kadi.processing import (
    check_coordinates,
    check_ranges,
    check_reference,
    check_schema,
    check_unique,
    score,
    validate,
)

_FINITE_FLOAT = st.floats(
    min_value=-1e4,
    max_value=1e4,
    allow_nan=False,
    allow_infinity=False,
)
_FLOAT_WITH_SPECIALS = st.one_of(
    _FINITE_FLOAT,
    st.just(float("nan")),
    st.just(float("inf")),
    st.just(float("-inf")),
)


@pytest.mark.property
@pytest.mark.requirement("FR-DA-21")
@settings(max_examples=30, deadline=None)
@given(
    values=st.lists(_FLOAT_WITH_SPECIALS, min_size=0, max_size=25),
    a=_FINITE_FLOAT,
    b=_FINITE_FLOAT,
    pad=st.floats(min_value=0.0, max_value=1e3, allow_nan=False, allow_infinity=False),
)
def test_check_ranges_monotonicity_positions_and_non_mutation(
    values: list[float],
    a: float,
    b: float,
    pad: float,
) -> None:
    """Widening a range interval never increases failing rows and never mutates input."""
    low, high = (a, b) if a <= b else (b, a)
    df = pd.DataFrame(
        {"x": pd.Series(values, dtype="float64")},
        index=list(range(100, 100 + len(values))),
    )
    snapshot = df.copy(deep=True)

    narrow = check_ranges(df, {"x": (low, high)})
    wide = check_ranges(df, {"x": (low - pad, high + pad)})

    assert list(narrow.failing_rows) == sorted(set(narrow.failing_rows))
    assert all(0 <= pos < len(df) for pos in narrow.failing_rows)
    assert set(wide.failing_rows).issubset(set(narrow.failing_rows))
    pd.testing.assert_frame_equal(df, snapshot)


@pytest.mark.property
@pytest.mark.requirement("FR-DA-23")
@settings(max_examples=30, deadline=None)
@given(
    rows=st.lists(
        st.tuples(
            st.integers(min_value=0, max_value=5),
            st.integers(min_value=0, max_value=5),
        ),
        min_size=1,
        max_size=20,
    ),
    dup_idx=st.integers(min_value=0, max_value=19),
)
def test_check_unique_appending_duplicate_flags_entire_group(
    rows: list[tuple[int, int]],
    dup_idx: int,
) -> None:
    """Appending an existing row makes both original and appended positions fail."""
    chosen = rows[dup_idx % len(rows)]
    extended = [*rows, chosen]
    df = pd.DataFrame(extended, columns=["k1", "k2"])
    snapshot = df.copy(deep=True)

    res = check_unique(df, subset=["k1", "k2"])

    assert res.passed is False
    assert list(res.failing_rows) == sorted(set(res.failing_rows))
    assert all(0 <= pos < len(df) for pos in res.failing_rows)
    matching_positions = {i for i, r in enumerate(extended) if r == chosen}
    assert matching_positions.issubset(set(res.failing_rows))
    pd.testing.assert_frame_equal(df, snapshot)


@pytest.mark.property
@pytest.mark.requirement("FR-DA-24")
@settings(max_examples=30, deadline=None)
@given(
    values=st.lists(
        st.one_of(st.none(), st.sampled_from(["maize", "rice", "yam", "sorghum"])),
        min_size=0,
        max_size=25,
    ),
    base_allowed=st.sets(st.sampled_from(["maize", "rice", "yam"]), max_size=3),
    extra_allowed=st.sets(st.sampled_from(["yam", "sorghum", "millet"]), max_size=3),
)
def test_check_reference_expanding_allowed_set_never_adds_failures(
    values: list[str | None],
    base_allowed: set[str],
    extra_allowed: set[str],
) -> None:
    """Adding permitted reference values can only keep or shrink failing_rows."""
    df = pd.DataFrame({"crop": pd.Series(values, dtype="object")})
    snapshot = df.copy(deep=True)

    res_small = check_reference(df, column="crop", allowed_values=base_allowed)
    res_large = check_reference(
        df, column="crop", allowed_values=base_allowed | extra_allowed
    )

    assert list(res_small.failing_rows) == sorted(set(res_small.failing_rows))
    assert all(0 <= pos < len(df) for pos in res_small.failing_rows)
    assert set(res_large.failing_rows).issubset(set(res_small.failing_rows))
    pd.testing.assert_frame_equal(df, snapshot)


@pytest.mark.property
@pytest.mark.requirement("FR-DA-22")
@settings(max_examples=25, deadline=None)
@given(
    lats=st.lists(
        st.floats(min_value=6.0, max_value=12.5, allow_nan=False, allow_infinity=False),
        min_size=1,
        max_size=15,
    ),
    lons=st.lists(
        st.floats(min_value=0.7, max_value=3.9, allow_nan=False, allow_infinity=False),
        min_size=1,
        max_size=15,
    ),
)
def test_check_coordinates_in_study_area_always_passes_and_swapped_fails(
    lats: list[float],
    lons: list[float],
) -> None:
    """Points inside Benin always pass; swapping lat and lon always fails with swap message."""
    n = min(len(lats), len(lons))
    df_valid = pd.DataFrame({"lat": lats[:n], "lon": lons[:n]})
    df_swapped = pd.DataFrame({"lat": lons[:n], "lon": lats[:n]})

    res_valid = check_coordinates(df_valid, lat_col="lat", lon_col="lon")
    assert res_valid.passed is True
    assert res_valid.failing_rows == ()

    res_swapped = check_coordinates(df_swapped, lat_col="lat", lon_col="lon")
    assert res_swapped.passed is False
    assert res_swapped.failing_rows == tuple(range(n))
    assert any("swapped" in msg.lower() for msg in res_swapped.messages)


@pytest.mark.property
@pytest.mark.requirement("FR-DA-25")
@pytest.mark.requirement("FR-DA-26")
@settings(max_examples=30, deadline=None)
@given(
    xs=st.lists(_FLOAT_WITH_SPECIALS, min_size=1, max_size=20),
    keys=st.lists(st.integers(min_value=0, max_value=4), min_size=1, max_size=20),
)
def test_score_bounds_and_weighted_formula_invariant(
    xs: list[float],
    keys: list[int],
) -> None:
    """QualityScore metrics lie in [0, 1] and satisfy exact 0.40/0.35/0.25 weighting."""
    n = min(len(xs), len(keys))
    df = pd.DataFrame(
        {
            "k": pd.Series(keys[:n], dtype="int64"),
            "x": pd.Series(xs[:n], dtype="float64"),
        }
    )
    snapshot = df.copy(deep=True)

    qs = score(df)
    for metric in (qs.completeness, qs.consistency, qs.accuracy, qs.overall):
        assert 0.0 <= metric <= 1.0
    expected_overall = min(
        1.0,
        max(0.0, 0.40 * qs.completeness + 0.35 * qs.consistency + 0.25 * qs.accuracy),
    )
    assert np.isclose(qs.overall, expected_overall)

    ok, report = validate(
        df,
        schema={"k": "int", "x": "float"},
        ranges={"x": (-1e3, 1e3)},
        unique_subset=["k"],
    )
    assert ok == all(c.passed for c in report.checks)
    assert report.quality_score is not None
    for metric in (
        report.quality_score.completeness,
        report.quality_score.consistency,
        report.quality_score.accuracy,
        report.quality_score.overall,
    ):
        assert 0.0 <= metric <= 1.0
    assert check_schema(df, {"k": "int", "x": "float"}).passed is True
    pd.testing.assert_frame_equal(df, snapshot)
