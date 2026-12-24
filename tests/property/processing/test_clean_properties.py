"""Property-based tests for ``kadi.processing.clean`` (FR-DA-01 to FR-DA-11)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from kadi.processing import (
    clean,
    drop_duplicates,
    drop_outliers,
    impute,
    normalize_text,
    parse_dates,
    strip_chars,
)

_FINITE_OR_NA = st.one_of(
    st.just(float("nan")),
    st.floats(min_value=-1e4, max_value=1e4, allow_nan=False, allow_infinity=False),
)

_TEXT_OR_NONE = st.one_of(
    st.none(),
    st.text(
        alphabet=st.characters(
            blacklist_categories=("Cs", "Cc"),
            max_codepoint=0x03FF,
        ),
        min_size=0,
        max_size=15,
    ),
)


@pytest.mark.property
@pytest.mark.requirement("FR-DA-01")
@pytest.mark.requirement("FR-DA-02")
@settings(max_examples=25, deadline=None)
@given(
    rows=st.lists(
        st.tuples(
            st.integers(min_value=0, max_value=4), st.integers(min_value=0, max_value=4)
        ),
        min_size=0,
        max_size=20,
    ),
    keep=st.sampled_from(["first", "last", False]),
)
def test_drop_duplicates_count_order_and_non_mutation_property(
    rows: list[tuple[int, int]],
    keep: str | bool,
) -> None:
    """Drop duplicates never adds rows, preserves relative order, and reports exact count."""
    df = pd.DataFrame(rows, columns=["a", "b"])
    snapshot = df.copy(deep=True)

    cleaned, removed = drop_duplicates(df, keep=keep)  # type: ignore[arg-type]

    assert removed == len(df) - len(cleaned)
    assert len(cleaned) <= len(df)
    assert list(cleaned.index) == sorted(cleaned.index)
    pd.testing.assert_frame_equal(df, snapshot)


@pytest.mark.property
@pytest.mark.requirement("FR-DA-03")
@settings(max_examples=25, deadline=None)
@given(
    values=st.lists(_FINITE_OR_NA, min_size=0, max_size=20),
    strategy=st.sampled_from(["mean", "median", "ffill"]),
)
def test_impute_never_modifies_existing_values_and_ffill_respects_leading_na(
    values: list[float],
    strategy: str,
) -> None:
    """Impute preserves all non-missing cells and ffill never fills leading NaNs."""
    df = pd.DataFrame({"x": pd.Series(values, dtype="float64")})
    snapshot = df.copy(deep=True)

    out, filled_count = impute(df, strategy=strategy)  # type: ignore[arg-type]

    pd.testing.assert_frame_equal(df, snapshot)
    non_na_mask = df["x"].notna()
    np.testing.assert_array_equal(
        out.loc[non_na_mask, "x"].to_numpy(),
        df.loc[non_na_mask, "x"].to_numpy(),
    )
    assert filled_count == int((df["x"].isna() & out["x"].notna()).sum())

    if strategy == "ffill":
        first_valid = df["x"].first_valid_index()
        if first_valid is None:
            assert out["x"].isna().all()
        else:
            assert (
                out.loc[: first_valid - 1, "x"].isna().all()
                if first_valid > 0
                else True
            )


@pytest.mark.property
@pytest.mark.requirement("FR-DA-05")
@pytest.mark.requirement("FR-DA-06")
@pytest.mark.requirement("FR-DA-07")
@settings(max_examples=30, deadline=None)
@given(
    values=st.lists(_FINITE_OR_NA, min_size=0, max_size=25),
    method=st.sampled_from(["iqr", "zscore", "mad"]),
)
def test_drop_outliers_lossless_partition_and_missing_never_excluded(
    values: list[float],
    method: str,
) -> None:
    """Partition is lossless, index-preserving, and missing values are never outliers."""
    df = pd.DataFrame({"x": pd.Series(values, dtype="float64")})
    snapshot = df.copy(deep=True)

    res = drop_outliers(df, columns=["x"], method=method)  # type: ignore[arg-type]

    pd.testing.assert_frame_equal(df, snapshot)
    assert len(res.cleaned) + len(res.excluded) == len(df)
    assert sorted(list(res.cleaned.index) + list(res.excluded.index)) == list(df.index)
    # FR-DA-07: missing values MUST NEVER appear in excluded.
    assert not bool(res.excluded["x"].isna().any())


@pytest.mark.property
@pytest.mark.requirement("FR-DA-08")
@pytest.mark.requirement("CC-12")
@settings(max_examples=20, deadline=None)
@given(
    items=st.lists(
        st.one_of(
            st.just("2026-06-01"),
            st.just("2026-06-15T10:30:00+02:00"),
            st.just("not_a_date"),
            st.none(),
        ),
        min_size=0,
        max_size=15,
    )
)
def test_parse_dates_always_produces_utc_and_coerces_invalid_to_nat(
    items: list[str | None],
) -> None:
    """Parse dates outputs UTC dtype and maps unparseable values to NaT."""
    df = pd.DataFrame({"d": pd.Series(items, dtype=object)})
    snapshot = df.copy(deep=True)

    out = parse_dates(df, columns=["d"])

    pd.testing.assert_frame_equal(df, snapshot)
    assert str(out["d"].dt.tz) == "UTC"
    for idx, raw in enumerate(items):
        if raw in (None, "not_a_date"):
            assert pd.isna(out.loc[idx, "d"])
        else:
            assert pd.notna(out.loc[idx, "d"])


@pytest.mark.property
@pytest.mark.requirement("FR-DA-09")
@settings(max_examples=25, deadline=None)
@given(
    values=st.lists(_TEXT_OR_NONE, min_size=0, max_size=15),
    case=st.sampled_from(["lower", "upper", "title"]),
    strip_accents=st.booleans(),
)
def test_normalize_text_preserves_nulls_and_is_idempotent(
    values: list[str | None],
    case: str,
    strip_accents: bool,
) -> None:
    """Normalize text preserves null positions and is idempotent."""
    df = pd.DataFrame({"s": pd.Series(values, dtype=object)})
    once = normalize_text(
        df,
        columns=["s"],
        case=case,  # type: ignore[arg-type]
        strip_accents=strip_accents,
    )
    twice = normalize_text(
        once,
        columns=["s"],
        case=case,  # type: ignore[arg-type]
        strip_accents=strip_accents,
    )

    assert once["s"].isna().tolist() == df["s"].isna().tolist()
    pd.testing.assert_frame_equal(once, twice)


@pytest.mark.property
@pytest.mark.requirement("FR-DA-10")
@settings(max_examples=25, deadline=None)
@given(
    values=st.lists(_TEXT_OR_NONE, min_size=0, max_size=15),
    keep=st.text(alphabet=" -_./", min_size=0, max_size=3),
)
def test_strip_chars_only_retains_alnum_or_keep_and_preserves_nulls(
    values: list[str | None],
    keep: str,
) -> None:
    """Strip chars retains exclusively Unicode alnum or keep chars and keeps nulls."""
    df = pd.DataFrame({"s": pd.Series(values, dtype=object)})
    out = strip_chars(df, columns=["s"], keep=keep)

    assert out["s"].isna().tolist() == df["s"].isna().tolist()
    keep_set = set(keep)
    for val in out["s"].dropna().tolist():
        assert all(ch.isalnum() or ch in keep_set for ch in val)


@pytest.mark.property
@pytest.mark.requirement("FR-DA-11")
@settings(max_examples=20, deadline=None)
@given(values=st.lists(_FINITE_OR_NA, min_size=0, max_size=15))
def test_clean_is_deterministic_across_repeated_calls(values: list[float]) -> None:
    """Identical inputs and parameters yield identical DataFrames and CleaningReports."""
    df = pd.DataFrame(
        {
            "x": pd.Series(values, dtype="float64"),
            "label": pd.Series(
                [f"  Item {i} " for i in range(len(values))], dtype=object
            ),
        }
    )
    out1, rep1 = clean(
        df,
        deduplicate=True,
        impute_strategy="median",
        outlier_method="iqr",
        text_columns=["label"],
    )
    out2, rep2 = clean(
        df,
        deduplicate=True,
        impute_strategy="median",
        outlier_method="iqr",
        text_columns=["label"],
    )

    pd.testing.assert_frame_equal(out1, out2)
    assert rep1 == rep2
