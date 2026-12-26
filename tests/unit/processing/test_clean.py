"""Unit tests for ``kadi.processing.clean`` (FR-DA-01 to FR-DA-11, CC-02, CC-03, CC-12)."""

from __future__ import annotations

import dataclasses
import importlib
import inspect
import json
import math
from typing import Any

import numpy as np
import pandas as pd
import pytest

import kadi.processing as processing_pkg
from kadi.errors import ValidationError
from kadi.processing import (
    CleaningReport,
    OutlierResult,
    clean,
    drop_duplicates,
    drop_outliers,
    impute,
    normalize_text,
    parse_dates,
    strip_chars,
)

# ---------------------------------------------------------------------------
# Public API surface, models, and signature checks
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("CC-11")
def test_processing_t7_exports_and_explicit_signatures() -> None:
    """Verify exact T7 exports, no legacy shims, and zero **kwargs on public functions."""
    expected = [
        "CleaningReport",
        "OutlierResult",
        "clean",
        "drop_duplicates",
        "drop_outliers",
        "impute",
        "normalize_text",
        "parse_dates",
        "strip_chars",
    ]
    assert set(expected).issubset(set(processing_pkg.__all__))
    assert importlib.import_module("kadi.processing.clean").__all__ == expected
    for removed in (
        "Cleaner",
        "DataCleaner",
        "fill_missing",
        "drop_dupes",
        "norm_text",
    ):
        assert not hasattr(processing_pkg, removed)

    for fn in (
        clean,
        drop_duplicates,
        drop_outliers,
        impute,
        normalize_text,
        parse_dates,
        strip_chars,
    ):
        sig = inspect.signature(fn)
        for param in sig.parameters.values():
            assert param.kind != inspect.Parameter.VAR_KEYWORD


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-11")
def test_result_models_are_frozen_slotted_and_report_to_dict_is_json_safe() -> None:
    """CleaningReport and OutlierResult are frozen, slotted, and serializable."""
    report = CleaningReport(
        input_rows=10,
        output_rows=8,
        duplicates_removed=1,
        values_imputed=2,
        outliers_removed=1,
        dates_parsed=8,
        text_columns_normalized=("crop",),
        steps_applied=("normalize_text", "drop_duplicates"),
        rows_dropped_by_imputation=0,
    )
    assert not hasattr(report, "__dict__")
    with pytest.raises(dataclasses.FrozenInstanceError):
        report.output_rows = 0  # type: ignore[misc]

    as_dict = report.to_dict()
    assert json.loads(json.dumps(as_dict)) == as_dict
    assert as_dict["text_columns_normalized"] == ["crop"]
    assert as_dict["steps_applied"] == ["normalize_text", "drop_duplicates"]
    assert as_dict["rows_dropped_by_imputation"] == 0
    assert report.to_dict() is not as_dict

    out_res = OutlierResult(
        cleaned=pd.DataFrame({"x": [1.0]}),
        excluded=pd.DataFrame({"x": [999.0]}),
        method="iqr",
        threshold=1.5,
    )
    assert not hasattr(out_res, "__dict__")
    with pytest.raises(dataclasses.FrozenInstanceError):
        out_res.threshold = 2.0  # type: ignore[misc]


# ---------------------------------------------------------------------------
# FR-DA-01 & FR-DA-02: drop_duplicates
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-01")
@pytest.mark.requirement("FR-DA-02")
@pytest.mark.parametrize(
    ("keep", "expected_index", "expected_removed"),
    [
        ("first", [10, 30], 2),
        ("last", [30, 40], 2),
        (False, [30], 3),
    ],
)
def test_drop_duplicates_respects_keep_subset_and_preserves_index(
    keep: Any,
    expected_index: list[int],
    expected_removed: int,
) -> None:
    """Drop duplicates honors first/last/False, preserves original index and order."""
    df = pd.DataFrame(
        {"crop": ["maize", "maize", "rice", "maize"], "price": [100, 110, 200, 120]},
        index=[10, 20, 30, 40],
    )
    snapshot = df.copy(deep=True)

    cleaned, removed = drop_duplicates(df, subset=["crop"], keep=keep)

    assert removed == expected_removed
    assert list(cleaned.index) == expected_index
    pd.testing.assert_frame_equal(df, snapshot)


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-01")
@pytest.mark.requirement("CC-02")
@pytest.mark.requirement("CC-03")
def test_drop_duplicates_empty_nested_mutation_isolation_and_validation() -> None:
    """Drop duplicates handles empty frames, isolates nested objects, and validates args."""
    empty = pd.DataFrame({"a": pd.Series([], dtype="int64")})
    out_empty, removed_empty = drop_duplicates(empty, subset=["a"])
    assert len(out_empty) == 0 and removed_empty == 0 and out_empty is not empty

    # Nested mutable container isolation (§9.4), including lists/dicts inside tuples.
    nested = pd.DataFrame(
        {
            "id": [1, 2],
            "name": ["  Bénin ", " Parakou "],
            "meta": [(["maize"], {"k": 1}), ({"nested": ["x"]},)],
        }
    )
    cleaned, removed = drop_duplicates(nested, subset=["id"])
    assert removed == 0
    cleaned.loc[0, "meta"][0].append("rice")
    cleaned.loc[0, "meta"][1]["k"] = 999
    cleaned.loc[1, "meta"][0]["nested"].append("y")
    assert nested.loc[0, "meta"] == (["maize"], {"k": 1})
    assert nested.loc[1, "meta"] == ({"nested": ["x"]},)

    normed = normalize_text(nested, columns=["name"])
    normed.loc[0, "meta"][0].append("sorghum")
    assert nested.loc[0, "meta"] == (["maize"], {"k": 1})

    # Validation errors.
    with pytest.raises(ValidationError) as exc_df:
        drop_duplicates([{"a": 1}])  # type: ignore[arg-type]
    assert exc_df.value.argument == "df"

    for bad_subset in ("a", ["missing"], [], ["a", "a"], [123]):
        with pytest.raises(ValidationError) as exc_sub:
            drop_duplicates(empty, subset=bad_subset)  # type: ignore[arg-type]
        assert exc_sub.value.argument == "subset"

    for bad_keep in (True, "all", None, 1):
        with pytest.raises(ValidationError) as exc_keep:
            drop_duplicates(empty, keep=bad_keep)  # type: ignore[arg-type]
        assert exc_keep.value.argument == "keep"


# ---------------------------------------------------------------------------
# FR-DA-03 & FR-DA-04: impute
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-03")
@pytest.mark.requirement("FR-DA-04")
def test_impute_mean_median_ffill_and_drop_strategies() -> None:
    """Impute applies mean, median, strict forward-only ffill, and drop with exact counts."""
    idx = ["r0", "r1", "r2", "r3", "r4"]
    df = pd.DataFrame(
        {
            "price": [np.nan, 100.0, np.nan, 200.0, 300.0],
            "qty": pd.Series([1, pd.NA, 2, 3, 4], index=idx, dtype="Int64"),
            "crop": [None, "maize", None, "rice", ""],
            "flag": [True, False, True, False, True],
        },
        index=idx,
    )
    snapshot = df.copy(deep=True)

    # mean: targets numeric non-bool only when columns=None; widens Int64 for 2.5 mean.
    mean_df, mean_count = impute(df, strategy="mean")
    assert mean_count == 3
    assert list(mean_df.index) == list(df.index)
    assert mean_df.loc["r0", "price"] == pytest.approx(200.0)
    assert mean_df.loc["r2", "price"] == pytest.approx(200.0)
    assert float(mean_df.loc["r1", "qty"]) == pytest.approx(2.5)
    assert pd.isna(mean_df.loc["r0", "crop"])
    assert mean_df.loc["r4", "crop"] == ""

    # median: exact integer median 2.5 -> widens Int64; on explicit price column -> 200.0.
    med_df, med_count = impute(df, strategy="median", columns=["price"])
    assert med_count == 2
    assert med_df.loc["r0", "price"] == pytest.approx(200.0)
    assert pd.isna(med_df.loc["r1", "qty"])

    # ffill: NEVER backfills leading NA; preserves row order.
    ff_df, ff_count = impute(df, strategy="ffill", columns=["price", "crop"])
    assert ff_count == 2
    assert pd.isna(ff_df.loc["r0", "price"])
    assert ff_df.loc["r2", "price"] == 100.0
    assert pd.isna(ff_df.loc["r0", "crop"])
    assert ff_df.loc["r2", "crop"] == "maize"

    # drop: removes rows with NA in target columns, preserves remaining index labels.
    drop_df, dropped = impute(df, strategy="drop", columns=["price"])
    assert dropped == 2
    assert list(drop_df.index) == ["r1", "r3", "r4"]

    pd.testing.assert_frame_equal(df, snapshot)


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-03")
@pytest.mark.requirement("FR-DA-04")
@pytest.mark.requirement("CC-02")
@pytest.mark.requirement("CC-03")
def test_impute_all_null_no_missing_empty_and_validation_errors() -> None:
    """Impute handles all-NA columns, no-missing frames, empty frames, and bad arguments."""
    all_na = pd.DataFrame({"x": [np.nan, np.nan], "s": ["a", "b"], "b": [True, False]})
    out_all_na, count_all_na = impute(all_na, strategy="mean", columns=["x"])
    assert count_all_na == 0
    assert out_all_na["x"].isna().all()

    complete = pd.DataFrame({"x": [1.0, 2.0]})
    out_complete, count_complete = impute(complete, strategy="median")
    assert count_complete == 0
    pd.testing.assert_frame_equal(out_complete, complete)

    # Non-numeric and boolean columns rejected for mean/median (even on empty DataFrame).
    empty_mixed = pd.DataFrame(
        {"s": pd.Series([], dtype="string"), "b": pd.Series([], dtype="bool")}
    )
    for strat in ("mean", "median"):
        for col in ("s", "b"):
            with pytest.raises(ValidationError) as exc_col:
                impute(empty_mixed, strategy=strat, columns=[col])  # type: ignore[arg-type]
            assert exc_col.value.argument == "columns"

    empty_num = pd.DataFrame({"x": pd.Series([], dtype="float64")})
    out_empty, count_empty = impute(empty_num, strategy="mean")
    assert len(out_empty) == 0 and count_empty == 0

    with pytest.raises(ValidationError) as exc_strat:
        impute(complete, strategy="mode")  # type: ignore[arg-type]
    assert exc_strat.value.argument == "strategy"

    # Non-string integer column labels are preserved verbatim when columns=None.
    int_col_df = pd.DataFrame(
        {
            1: [10.0, np.nan, 11.0, 10.5, 999.0],
            2: ["a", None, "b", "c", "d"],
        }
    )
    imp_mean_int, n_mean_int = impute(int_col_df, strategy="mean")
    assert n_mean_int == 1
    assert list(imp_mean_int.columns) == [1, 2]
    assert pd.notna(imp_mean_int.loc[1, 1])

    imp_ff_int, n_ff_int = impute(int_col_df, strategy="ffill")
    assert n_ff_int == 2
    assert imp_ff_int.loc[1, 2] == "a"

    imp_drop_int, n_drop_int = impute(int_col_df, strategy="drop")
    assert n_drop_int == 1 and len(imp_drop_int) == 4

    out_int = drop_outliers(int_col_df, method="iqr")
    assert list(out_int.excluded.index) == [4]
    assert list(out_int.cleaned.columns) == [1, 2]

    # Duplicate columns in DataFrame rejected when targeted.
    dup_df = pd.DataFrame([[1.0, 2.0]], columns=["x", "x"])
    with pytest.raises(ValidationError) as exc_dup:
        impute(dup_df, strategy="mean", columns=["x"])
    assert exc_dup.value.argument == "df"


# ---------------------------------------------------------------------------
# FR-DA-05, FR-DA-06 & FR-DA-07: drop_outliers
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-05")
@pytest.mark.requirement("FR-DA-06")
@pytest.mark.requirement("FR-DA-07")
@pytest.mark.parametrize("method", ["iqr", "zscore", "mad"])
def test_drop_outliers_detects_known_outlier_and_preserves_missing_values(
    method: Any,
) -> None:
    """IQR, zscore, and MAD isolate the known outlier while keeping NaN rows in cleaned."""
    df = pd.DataFrame(
        {
            "price": [
                100.0,
                101.0,
                99.0,
                102.0,
                98.0,
                100.5,
                101.5,
                99.5,
                100.0,
                101.0,
                np.nan,
                5000.0,
            ],
            "tag": [f"t{i}" for i in range(12)],
        },
        index=[f"row_{i}" for i in range(12)],
    )
    snapshot = df.copy(deep=True)

    res = drop_outliers(df, columns=["price"], method=method)

    assert isinstance(res, OutlierResult)
    assert res.method == method
    assert len(res.cleaned) + len(res.excluded) == len(df)
    assert list(res.excluded.index) == ["row_11"]
    assert "row_10" in res.cleaned.index  # NaN never flagged (FR-DA-07)
    pd.testing.assert_frame_equal(df, snapshot)


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-05")
@pytest.mark.requirement("FR-DA-06")
def test_drop_outliers_infinities_zero_dispersion_multicolumn_and_empty() -> None:
    """Verify +-inf handling, constant/zero-MAD columns, multi-column union, and empty df."""
    # +-inf excluded from stats and flagged when finite values exist.
    inf_df = pd.DataFrame({"x": [10.0, 11.0, 10.5, math.inf, -math.inf, np.nan]})
    res_inf = drop_outliers(inf_df, method="iqr")
    assert list(res_inf.excluded.index) == [3, 4]
    assert list(res_inf.cleaned.index) == [0, 1, 2, 5]

    # Column with zero finite values -> zero rows flagged (dataframe-contracts §2.6).
    only_inf = pd.DataFrame({"x": [math.inf, -math.inf, np.nan]})
    res_only_inf = drop_outliers(only_inf, method="zscore")
    assert len(res_only_inf.excluded) == 0 and len(res_only_inf.cleaned) == 3

    # Constant column: zero outliers for iqr, zscore, mad.
    const_df = pd.DataFrame({"x": [5.0, 5.0, 5.0, 5.0, 5.0]})
    for m in ("iqr", "zscore", "mad"):
        res_const = drop_outliers(const_df, method=m)  # type: ignore[arg-type]
        assert len(res_const.excluded) == 0

    # MAD == 0 with majority identical values -> deterministic zero finite exclusions.
    zero_mad = pd.DataFrame({"x": [10.0, 10.0, 10.0, 10.0, 500.0]})
    res_zmad = drop_outliers(zero_mad, method="mad")
    assert len(res_zmad.excluded) == 0

    # Multi-column union rule (row excluded if outlier in ANY targeted column).
    multi = pd.DataFrame(
        {
            "a": [10.0, 10.2, 9.8, 10.1, 999.0, 10.0],
            "b": [50.0, 50.1, 49.9, 50.0, 50.2, -999.0],
        }
    )
    res_multi = drop_outliers(multi, method="iqr")
    assert list(res_multi.excluded.index) == [4, 5]

    # No numeric columns when columns=None -> keeps all rows.
    text_only = pd.DataFrame({"s": ["a", "b"], "flag": [True, False]})
    res_text = drop_outliers(text_only, method="iqr")
    assert len(res_text.cleaned) == 2 and len(res_text.excluded) == 0

    # Empty DataFrame preserves columns and effective threshold.
    empty = pd.DataFrame({"x": pd.Series([], dtype="float64")})
    res_empty = drop_outliers(empty, method="mad", threshold=2.5)
    assert len(res_empty.cleaned) == 0 and len(res_empty.excluded) == 0
    assert res_empty.threshold == 2.5


@pytest.mark.unit
@pytest.mark.requirement("CC-03")
def test_drop_outliers_validation_errors() -> None:
    """Invalid method, threshold, or non-numeric columns raise ValidationError."""
    df = pd.DataFrame({"x": [1.0, 2.0], "s": ["a", "b"], "b": [True, False]})

    with pytest.raises(ValidationError) as exc_m:
        drop_outliers(df, method="tukey")  # type: ignore[arg-type]
    assert exc_m.value.argument == "method"

    for bad_t in (True, False, 0, -1.5, float("nan"), float("inf"), "3.0"):
        with pytest.raises(ValidationError) as exc_t:
            drop_outliers(df, threshold=bad_t)  # type: ignore[arg-type]
        assert exc_t.value.argument == "threshold"

    for bad_col in ("s", "b"):
        with pytest.raises(ValidationError) as exc_c:
            drop_outliers(df, columns=[bad_col])
        assert exc_c.value.argument == "columns"


# ---------------------------------------------------------------------------
# FR-DA-08 & CC-12: parse_dates
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-08")
@pytest.mark.requirement("CC-12")
def test_parse_dates_utc_mixed_formats_explicit_format_and_already_datetime() -> None:
    """Parse mixed ISO dates, offsets, naive/aware datetimes, explicit formats, and NaT."""
    df = pd.DataFrame(
        {
            "mixed": [
                "2026-06-01",
                "2026-06-01T12:00:00Z",
                "2026-06-01T14:00:00+02:00",
                "not-a-date",
                None,
            ],
            "naive_dt": pd.to_datetime(
                ["2026-01-01", "2026-01-02", None, "2026-01-04", "2026-01-05"]
            ),
            "paris_dt": pd.to_datetime(
                [
                    "2026-06-01 14:00",
                    "2026-06-02 14:00",
                    None,
                    "2026-06-04 14:00",
                    "2026-06-05 14:00",
                ]
            ).tz_localize("Europe/Paris"),
            "keep_col": [1, 2, 3, 4, 5],
        },
        index=["a", "b", "c", "d", "e"],
    )
    snapshot = df.copy(deep=True)

    parsed = parse_dates(df, columns=["mixed", "naive_dt", "paris_dt"])

    assert list(parsed.index) == ["a", "b", "c", "d", "e"]
    for col in ("mixed", "naive_dt", "paris_dt"):
        assert str(parsed[col].dt.tz) == "UTC"
    assert parsed.loc["b", "mixed"] == parsed.loc["c", "mixed"]
    assert pd.isna(parsed.loc["d", "mixed"])
    assert pd.isna(parsed.loc["e", "mixed"])
    assert parsed.loc["a", "paris_dt"].hour == 12  # UTC+2 -> UTC
    pd.testing.assert_frame_equal(df, snapshot)

    # Explicit date_format strictly enforced.
    fmt_df = pd.DataFrame({"d": ["01/06/2026", "2026-06-01", None]})
    fmt_out = parse_dates(fmt_df, columns=["d"], date_format="%d/%m/%Y")
    assert str(fmt_out["d"].dt.tz) == "UTC"
    assert fmt_out.loc[0, "d"] == pd.Timestamp("2026-06-01T00:00:00Z")
    assert pd.isna(fmt_out.loc[1, "d"])
    assert pd.isna(fmt_out.loc[2, "d"])

    # Empty DataFrame gets UTC dtype.
    empty = pd.DataFrame({"d": pd.Series([], dtype="string")})
    empty_out = parse_dates(empty, columns=["d"])
    assert len(empty_out) == 0 and str(empty_out["d"].dt.tz) == "UTC"

    # Validation errors.
    with pytest.raises(ValidationError) as exc_fmt:
        parse_dates(fmt_df, columns=["d"], date_format="   ")
    assert exc_fmt.value.argument == "date_format"

    with pytest.raises(ValidationError) as exc_cols:
        parse_dates(fmt_df, columns=[])
    assert exc_cols.value.argument == "columns"


# ---------------------------------------------------------------------------
# FR-DA-09 & FR-DA-10: normalize_text and strip_chars
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-09")
def test_normalize_text_cases_unicode_accents_nulls_and_dtype_validation() -> None:
    """Normalize text trims, strips combining accents preserving non-Latin scripts, and keeps nulls."""
    idx = [5, 4, 3, 2, 1, 0]
    df = pd.DataFrame(
        {
            "city": ["  Éléphant  ", "  Cotonou ", "  Μαΐς  ", "", None, np.nan],
            "str_col": pd.Series(
                ["  Maïs ", pd.NA, "Riz", "Sorgho", "Igname", "Mil"],
                index=idx,
                dtype="string",
            ),
            "price": [1, 2, 3, 4, 5, 6],
        },
        index=idx,
    )
    snapshot = df.copy(deep=True)

    lower_out = normalize_text(
        df, columns=["city", "str_col"], case="lower", strip_accents=True
    )
    assert lower_out.loc[5, "city"] == "elephant"
    assert lower_out.loc[4, "city"] == "cotonou"
    assert (
        lower_out.loc[3, "city"] == "μαις"
    )  # Greek letters preserved without combining marks
    assert lower_out.loc[2, "city"] == ""
    assert pd.isna(lower_out.loc[1, "city"])
    assert pd.isna(lower_out.loc[0, "city"])
    assert lower_out.loc[5, "str_col"] == "mais"
    assert pd.isna(lower_out.loc[4, "str_col"])
    assert list(lower_out.index) == [5, 4, 3, 2, 1, 0]

    upper_keep_acc = normalize_text(
        df, columns=["city"], case="upper", strip_accents=False
    )
    assert upper_keep_acc.loc[5, "city"] == "ÉLÉPHANT"

    title_out = normalize_text(df, columns=["city"], case="title", strip_accents=True)
    assert title_out.loc[5, "city"] == "Elephant"
    pd.testing.assert_frame_equal(df, snapshot)

    # Unicode idempotence regressions (U+0130 'İ', U+01F0 'ǰ', U+00B8 '¸').
    unicode_edge = pd.DataFrame({"city": ["AİA", "ǰa", "¸"]})
    for strip_flag in (False, True):
        once_u = normalize_text(
            unicode_edge,
            columns=["city"],
            case="title",
            strip_accents=strip_flag,
        )
        twice_u = normalize_text(
            once_u,
            columns=["city"],
            case="title",
            strip_accents=strip_flag,
        )
        pd.testing.assert_frame_equal(once_u, twice_u)

    # Incompatible columns rejected without implicit astype(str).
    with pytest.raises(ValidationError) as exc_num:
        normalize_text(df, columns=["price"])
    assert exc_num.value.argument == "columns"

    mixed_obj = pd.DataFrame({"mixed": ["ok", 42]})
    with pytest.raises(ValidationError) as exc_mixed:
        normalize_text(mixed_obj, columns=["mixed"])
    assert exc_mixed.value.argument == "columns"

    with pytest.raises(ValidationError) as exc_case:
        normalize_text(df, columns=["city"], case="camel")  # type: ignore[arg-type]
    assert exc_case.value.argument == "case"

    with pytest.raises(ValidationError) as exc_acc:
        normalize_text(df, columns=["city"], strip_accents="yes")  # type: ignore[arg-type]
    assert exc_acc.value.argument == "strip_accents"


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-10")
def test_strip_chars_unicode_spaces_keep_nulls_and_validation() -> None:
    """Strip chars keeps Unicode alphanumerics plus keep chars; spaces stripped unless kept."""
    df = pd.DataFrame(
        {
            "label": ["Bénin #1! (Nord)", "AB-12/3", "Μαΐς 2026!", "", None],
            "num": [1, 2, 3, 4, 5],
        }
    )
    snapshot = df.copy(deep=True)

    default_out = strip_chars(df, columns=["label"])
    assert default_out["label"].iloc[:4].tolist() == [
        "Bénin1Nord",
        "AB123",
        "Μαΐς2026",
        "",
    ]
    assert pd.isna(default_out["label"].iloc[4])

    kept_out = strip_chars(df, columns=["label"], keep=" -")
    assert kept_out["label"].iloc[:3].tolist() == [
        "Bénin 1 Nord",
        "AB-123",
        "Μαΐς 2026",
    ]
    pd.testing.assert_frame_equal(df, snapshot)

    with pytest.raises(ValidationError) as exc_keep:
        strip_chars(df, columns=["label"], keep=123)  # type: ignore[arg-type]
    assert exc_keep.value.argument == "keep"

    with pytest.raises(ValidationError) as exc_col:
        strip_chars(df, columns=["num"])
    assert exc_col.value.argument == "columns"


# ---------------------------------------------------------------------------
# FR-DA-11: clean orchestrator
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-11")
def test_clean_applies_fixed_order_and_produces_consistent_report() -> None:
    """Clean executes normalize_text -> parse_dates -> drop_duplicates -> impute -> drop_outliers."""
    df = pd.DataFrame(
        {
            "city": [
                "  Bénin  ",
                "benin",  # Duplicate AFTER normalize_text + parse_dates!
                "Parakou",
                "Kandi",
                "Natitingou",
                "Abomey",
                "Bohicon",
                "Ouidah",
                "Lokossa",
                "Savalou",
                "Djougou",
            ],
            "date": [
                "2026-06-01T00:00:00Z",
                "2026-06-01T02:00:00+02:00",  # Same UTC timestamp as row 0!
                "2026-06-02",
                "2026-06-03",
                "invalid-date",
                None,
                "2026-06-06",
                "2026-06-07",
                "2026-06-08",
                "2026-06-09",
                "2026-06-10",
            ],
            "price": [
                100.0,
                100.0,
                101.0,
                np.nan,
                99.0,
                100.5,
                102.0,
                98.5,
                101.5,
                99.5,
                9999.0,
            ],
        }
    )
    snapshot = df.copy(deep=True)

    cleaned, report = clean(
        df,
        deduplicate=True,
        impute_strategy="median",
        impute_columns=["price"],
        outlier_method="iqr",
        outlier_columns=["price"],
        date_columns=["date"],
        text_columns=["city"],
        text_case="lower",
    )

    assert report.steps_applied == (
        "normalize_text",
        "parse_dates",
        "drop_duplicates",
        "impute",
        "drop_outliers",
    )
    assert report.input_rows == 11
    assert report.text_columns_normalized == ("city",)
    # 11 rows total: 1 None, 1 invalid -> 9 valid parsed source dates before dedup.
    assert report.dates_parsed == 9
    assert report.duplicates_removed == 1
    assert report.values_imputed == 1
    assert report.rows_dropped_by_imputation == 0
    assert report.outliers_removed == 1
    assert report.output_rows == len(cleaned) == 9
    assert cleaned["price"].isna().sum() == 0
    pd.testing.assert_frame_equal(df, snapshot)


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-11")
def test_clean_drop_imputation_disabled_steps_empty_and_validation() -> None:
    """Clean separates rows_dropped_by_imputation (D1), allows disabling steps, and validates."""
    df = pd.DataFrame({"a": [1.0, np.nan, 2.0], "b": ["x", "y", "z"]})

    dropped_df, drop_report = clean(
        df,
        deduplicate=False,
        impute_strategy="drop",
        impute_columns=["a"],
    )
    assert len(dropped_df) == 2
    assert drop_report.steps_applied == ("impute",)
    assert drop_report.values_imputed == 0
    assert drop_report.rows_dropped_by_imputation == 1
    assert drop_report.duplicates_removed == 0

    noop_df, noop_report = clean(df, deduplicate=False)
    assert noop_report.steps_applied == ()
    assert noop_report.input_rows == noop_report.output_rows == 3
    pd.testing.assert_frame_equal(noop_df, df)

    empty = pd.DataFrame({"a": pd.Series([], dtype="float64")})
    empty_out, empty_report = clean(empty, impute_strategy="mean", outlier_method="iqr")
    assert len(empty_out) == 0
    assert empty_report.input_rows == 0 and empty_report.output_rows == 0

    with pytest.raises(ValidationError) as exc_dedup:
        clean(df, deduplicate="yes")  # type: ignore[arg-type]
    assert exc_dedup.value.argument == "deduplicate"

    with pytest.raises(ValidationError) as exc_thresh:
        clean(df, outlier_threshold=-2.0)
    assert exc_thresh.value.argument == "outlier_threshold"


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-11")
@pytest.mark.requirement("CC-03")
def test_clean_validates_numeric_column_types_before_running_any_step(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Upfront validation rejects non-numeric impute/outlier columns before normalize_text runs."""
    clean_module = importlib.import_module("kadi.processing.clean")
    df = pd.DataFrame({"city": ["Bénin", "Parakou"], "price": [100.0, 200.0]})

    def _forbid_normalize(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("normalize_text must not execute when validation fails")

    monkeypatch.setattr(clean_module, "normalize_text", _forbid_normalize)

    with pytest.raises(ValidationError) as exc_imp:
        clean(
            df,
            text_columns=["city"],
            impute_strategy="mean",
            impute_columns=["city"],
        )
    assert exc_imp.value.argument == "impute_columns"

    with pytest.raises(ValidationError) as exc_out:
        clean(
            df,
            text_columns=["city"],
            outlier_method="iqr",
            outlier_columns=["city"],
        )
    assert exc_out.value.argument == "outlier_columns"


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-11")
@pytest.mark.requirement("CC-03")
def test_clean_rejects_date_columns_overlapping_numeric_steps_before_execution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Overlap between date_columns and numeric impute/outlier columns fails before parse_dates."""
    clean_module = importlib.import_module("kadi.processing.clean")
    df = pd.DataFrame({"value": [100, 200, 300, 400, 500]})

    def _forbid_parse_dates(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("parse_dates must not execute when validation fails")

    monkeypatch.setattr(clean_module, "parse_dates", _forbid_parse_dates)

    for strat in ("mean", "median"):
        with pytest.raises(ValidationError) as exc_imp:
            clean(
                df,
                date_columns=["value"],
                impute_strategy=strat,  # type: ignore[arg-type]
                impute_columns=["value"],
            )
        assert exc_imp.value.argument == "impute_columns"
        assert "value" in str(exc_imp.value)

    with pytest.raises(ValidationError) as exc_out:
        clean(
            df,
            date_columns=["value"],
            outlier_method="iqr",
            outlier_columns=["value"],
        )
    assert exc_out.value.argument == "outlier_columns"
    assert "value" in str(exc_out.value)
