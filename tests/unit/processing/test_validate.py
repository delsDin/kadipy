"""Unit tests for ``kadi.processing.validate`` (FR-DA-20 to FR-DA-26, CC-02, CC-03, CC-11)."""

from __future__ import annotations

import dataclasses
import importlib
import inspect
import json
from typing import Any

import numpy as np
import pandas as pd
import pytest

import kadi
import kadi.processing as processing_pkg
from kadi.errors import DataError, ValidationError
from kadi.processing import (
    CheckResult,
    QualityScore,
    ValidationReport,
    check_coordinates,
    check_ranges,
    check_reference,
    check_schema,
    check_unique,
    score,
    validate,
)

# ---------------------------------------------------------------------------
# Public API surface, models, and signatures (CC-11)
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("CC-11")
def test_processing_t8_exports_signatures_and_no_root_reexports() -> None:
    """Verify exact T7+T8 exports, explicit signatures, and zero root re-exports."""
    expected_pkg = [
        "CheckResult",
        "CleaningReport",
        "OutlierResult",
        "QualityScore",
        "ValidationReport",
        "check_coordinates",
        "check_ranges",
        "check_reference",
        "check_schema",
        "check_unique",
        "clean",
        "drop_duplicates",
        "drop_outliers",
        "impute",
        "normalize_text",
        "parse_dates",
        "score",
        "strip_chars",
        "validate",
    ]
    expected_mod = [
        "CheckResult",
        "LogicalType",
        "QualityScore",
        "ValidationReport",
        "check_coordinates",
        "check_ranges",
        "check_reference",
        "check_schema",
        "check_unique",
        "score",
        "validate",
    ]
    assert set(expected_pkg).issubset(set(processing_pkg.__all__))
    assert importlib.import_module("kadi.processing.validate").__all__ == expected_mod

    for sym in (
        "CheckResult",
        "QualityScore",
        "ValidationReport",
        "check_coordinates",
        "check_ranges",
        "check_reference",
        "check_schema",
        "check_unique",
        "score",
        "validate",
    ):
        assert sym not in kadi.__all__

    for legacy in ("Validator", "DataValidator", "validate_df", "quality_score"):
        assert not hasattr(processing_pkg, legacy)

    for fn in (
        check_schema,
        check_ranges,
        check_coordinates,
        check_unique,
        check_reference,
        score,
        validate,
    ):
        sig = inspect.signature(fn)
        for param in sig.parameters.values():
            assert param.kind != inspect.Parameter.VAR_KEYWORD


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-26")
def test_validation_models_are_frozen_slotted_and_json_serializable() -> None:
    """CheckResult, QualityScore, and ValidationReport are frozen, slotted, and serializable."""
    chk = CheckResult(
        name="ranges",
        passed=False,
        failing_rows=(1, 3),
        messages=("Column 'x' has 2 value(s) outside [0.0, 10.0].",),
    )
    qs = QualityScore(
        completeness=1.0,
        consistency=0.9,
        accuracy=0.8,
        overall=0.915,
    )
    report = ValidationReport(ok=False, checks=(chk,), quality_score=qs)

    for obj in (chk, qs, report):
        assert not hasattr(obj, "__dict__")

    with pytest.raises(dataclasses.FrozenInstanceError):
        chk.passed = True  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        qs.overall = 0.0  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        report.ok = True  # type: ignore[misc]

    payload = report.to_dict()
    assert json.loads(json.dumps(payload)) == payload
    assert payload == {
        "ok": False,
        "checks": [
            {
                "name": "ranges",
                "passed": False,
                "failing_rows": [1, 3],
                "messages": ["Column 'x' has 2 value(s) outside [0.0, 10.0]."],
            }
        ],
        "quality_score": {
            "completeness": 1.0,
            "consistency": 0.9,
            "accuracy": 0.8,
            "overall": 0.915,
        },
    }
    assert report.to_dict() is not payload

    unscored = ValidationReport(ok=True, checks=(), quality_score=None)
    assert unscored.to_dict() == {"ok": True, "checks": [], "quality_score": None}


# ---------------------------------------------------------------------------
# FR-DA-20: check_schema
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-20")
def test_check_schema_accepts_all_five_logical_types_and_nullable_dtypes() -> None:
    """All five logical types pass across NumPy and pandas nullable dtypes."""
    df = pd.DataFrame(
        {
            "s_obj": pd.Series(["maize", None, ""], dtype="object"),
            "s_str": pd.Series(["rice", pd.NA, "yam"], dtype="string"),
            "s_null_obj": pd.Series([None, np.nan, pd.NA], dtype="object"),
            "i_np": pd.Series([1, 2, 3], dtype="int64"),
            "i_uint": pd.Series([1, 2, 3], dtype="uint8"),
            "i_null": pd.Series([1, pd.NA, 3], dtype="Int64"),
            "f_np": pd.Series([1.5, np.nan, 3.0], dtype="float64"),
            "f_null": pd.Series([1.5, pd.NA, 3.0], dtype="Float64"),
            "dt_naive": pd.to_datetime(["2026-01-01", "2026-01-02", None]),
            "dt_utc": pd.to_datetime(["2026-01-01", "2026-01-02", None], utc=True),
            "b_np": pd.Series([True, False, True], dtype="bool"),
            "b_null": pd.Series([True, pd.NA, False], dtype="boolean"),
        }
    )
    snapshot = df.copy(deep=True)

    res = check_schema(
        df,
        {
            "s_obj": "str",
            "s_str": "str",
            "s_null_obj": "str",
            "i_np": "int",
            "i_uint": "int",
            "i_null": "int",
            "f_np": "float",
            "f_null": "float",
            "dt_naive": "datetime",
            "dt_utc": "datetime",
            "b_np": "bool",
            "b_null": "bool",
        },
        allow_extra_columns=False,
    )

    assert res == CheckResult(name="schema", passed=True, failing_rows=(), messages=())
    pd.testing.assert_frame_equal(df, snapshot)


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-20")
@pytest.mark.parametrize(
    ("series", "expected_type"),
    [
        (pd.Series([True, False], dtype="bool"), "int"),
        (pd.Series([True, pd.NA], dtype="boolean"), "int"),
        (pd.Series([1, 2], dtype="int64"), "float"),
        (pd.Series([1, 2], dtype="Int64"), "float"),
        (pd.Series([1.0, 2.0], dtype="float64"), "int"),
        (pd.Series(["42", "43"], dtype="object"), "int"),
        (pd.Series(["3.14", "2.71"], dtype="string"), "float"),
        (pd.Series(["2026-01-01", "2026-01-02"], dtype="object"), "datetime"),
        (pd.Series([1700000000, 1700000001], dtype="int64"), "datetime"),
        (pd.Series([0, 1], dtype="int64"), "bool"),
        (pd.Series(["true", "false"], dtype="object"), "bool"),
        (pd.Series(["ok", 42], dtype="object"), "str"),
        (pd.Series([None, None], dtype="object"), "int"),
        (pd.Series([None, None], dtype="object"), "float"),
        (pd.Series([None, None], dtype="object"), "datetime"),
        (pd.Series([None, None], dtype="object"), "bool"),
        (pd.Series([np.nan, np.nan], dtype="float64"), "str"),
        (pd.Series([pd.NA, pd.NA], dtype="Int64"), "str"),
    ],
)
def test_check_schema_rejects_incompatible_logical_types_without_coercion(
    series: pd.Series[Any],
    expected_type: Any,
) -> None:
    """Incompatible dtypes fail schema check without mutating or coercing values."""
    df = pd.DataFrame({"col": series})
    snapshot = df.copy(deep=True)

    res = check_schema(df, {"col": expected_type})

    assert res.name == "schema"
    assert res.passed is False
    assert res.failing_rows == ()
    assert len(res.messages) == 1
    assert "col" in res.messages[0]
    pd.testing.assert_frame_equal(df, snapshot)


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-20")
def test_check_schema_missing_and_extra_columns_and_empty_dataframe() -> None:
    """Missing columns and disallowed extra columns are reported in CheckResult."""
    df = pd.DataFrame({"crop": ["maize"], "extra": [1]})

    res_missing = check_schema(df, {"crop": "str", "price_xof": "float"})
    assert res_missing.passed is False
    assert res_missing.failing_rows == ()
    assert any("price_xof" in msg for msg in res_missing.messages)

    res_extra_ok = check_schema(df, {"crop": "str"}, allow_extra_columns=True)
    assert res_extra_ok.passed is True

    res_extra_fail = check_schema(df, {"crop": "str"}, allow_extra_columns=False)
    assert res_extra_fail.passed is False
    assert any("extra" in msg for msg in res_extra_fail.messages)

    empty_df = pd.DataFrame(
        {"crop": pd.Series([], dtype="string"), "price": pd.Series([], dtype="float64")}
    )
    assert check_schema(empty_df, {"crop": "str", "price": "float"}).passed is True
    assert check_schema(empty_df, {"crop": "str", "price": "int"}).passed is False


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-20")
@pytest.mark.requirement("CC-03")
def test_check_schema_argument_validation() -> None:
    """Malformed arguments or ambiguous duplicate columns raise ValidationError."""
    df = pd.DataFrame({"a": [1]})
    with pytest.raises(ValidationError, match="df"):
        check_schema("not-a-df", {"a": "int"})  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="allow_extra_columns"):
        check_schema(df, {"a": "int"}, allow_extra_columns="yes")  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="schema"):
        check_schema(df, [("a", "int")])  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="schema"):
        check_schema(df, {1: "int"})  # type: ignore[dict-item]
    with pytest.raises(ValidationError, match="schema"):
        check_schema(df, {"a": "number"})  # type: ignore[dict-item]

    dup_df = pd.DataFrame([[1, 2]], columns=["a", "a"])
    with pytest.raises(ValidationError, match="df"):
        check_schema(dup_df, {"a": "int"})


# ---------------------------------------------------------------------------
# FR-DA-21: check_ranges
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-21")
def test_check_ranges_closed_bounds_missing_inf_and_union() -> None:
    """Closed bounds accept endpoints, ignore NA, flag +/-inf, and union positions."""
    df = pd.DataFrame(
        {
            "price": [0.0, 50.0, 100.0, -0.01, 100.01, np.nan, np.inf, -np.inf],
            "qty": pd.array([1, 12, 10, 5, 12, pd.NA, 5, 5], dtype="Int64"),
        },
        index=["r0", "r1", "r2", "r3", "r4", "r5", "r6", "r7"],
    )
    snapshot = df.copy(deep=True)

    res = check_ranges(df, {"price": (0.0, 100.0), "qty": (1, 10)})
    assert res.name == "ranges"
    assert res.passed is False
    # price fails at 3, 4, 6, 7; qty fails at 1, 4 -> sorted unique union (1, 3, 4, 6, 7)
    assert res.failing_rows == (1, 3, 4, 6, 7)
    assert len(res.messages) == 2
    pd.testing.assert_frame_equal(df, snapshot)

    # Open upper bound: -inf fails, +inf allowed
    res_low_only = check_ranges(df, {"price": (0.0, None)})
    assert res_low_only.failing_rows == (3, 7)

    # Open lower bound: +inf fails, -inf allowed
    res_high_only = check_ranges(df, {"price": (None, 100.0)})
    assert res_high_only.failing_rows == (4, 6)

    # Both open: passes even with inf
    assert check_ranges(df, {"price": (None, None)}).passed is True

    # Empty bounds mapping is valid and passes
    assert check_ranges(df, {}) == CheckResult(
        name="ranges", passed=True, failing_rows=(), messages=()
    )

    # Empty DataFrame validates columns and passes
    empty_df = pd.DataFrame({"price": pd.Series([], dtype="float64")})
    assert check_ranges(empty_df, {"price": (0.0, 10.0)}).passed is True


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-21")
@pytest.mark.requirement("CC-03")
def test_check_ranges_argument_validation() -> None:
    """Invalid bounds, non-numeric/boolean columns, and unknown columns raise ValidationError."""
    df = pd.DataFrame({"x": [1.0, 2.0], "flag": [True, False], "txt": ["a", "b"]})

    with pytest.raises(ValidationError, match="df"):
        check_ranges(None, {"x": (0.0, 5.0)})  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="bounds"):
        check_ranges(df, [("x", (0.0, 5.0))])  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="bounds"):
        check_ranges(df, {"missing": (0.0, 5.0)})
    with pytest.raises(ValidationError, match="bounds"):
        check_ranges(df, {"flag": (0.0, 1.0)})
    with pytest.raises(ValidationError, match="bounds"):
        check_ranges(df, {"txt": (0.0, 1.0)})
    with pytest.raises(ValidationError, match="bounds"):
        check_ranges(df, {"x": (10.0, 5.0)})
    with pytest.raises(ValidationError, match="bounds"):
        check_ranges(df, {"x": (float("-inf"), 5.0)})
    with pytest.raises(ValidationError, match="bounds"):
        check_ranges(df, {"x": (0.0, float("nan"))})
    with pytest.raises(ValidationError, match="bounds"):
        check_ranges(df, {"x": (False, 5.0)})
    with pytest.raises(ValidationError, match="bounds"):
        check_ranges(df, {"x": [0.0, 5.0]})  # type: ignore[dict-item]

    dup_df = pd.DataFrame([[1.0, 2.0]], columns=["x", "x"])
    with pytest.raises(ValidationError, match="df"):
        check_ranges(dup_df, {"x": (0.0, 5.0)})


# ---------------------------------------------------------------------------
# FR-DA-22: check_coordinates
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-22")
def test_check_coordinates_wgs84_study_bounds_swaps_missing_and_non_finite() -> None:
    """Detect WGS84 violations, study-area violations, swaps, and non-finite coords."""
    df = pd.DataFrame(
        {
            "lat": [
                6.37,  # 0: valid Cotonou
                12.5,  # 1: exact study upper bound
                2.43,  # 2: likely swapped Cotonou (lon=6.37)
                48.85,  # 3: outside Benin (Paris)
                95.0,  # 4: outside WGS84
                np.nan,  # 5: both missing -> ignored
                48.85,  # 6: lon missing, lat outside study -> flagged
                np.inf,  # 7: non-finite -> flagged
            ],
            "lon": [
                2.43,  # 0
                0.7,  # 1: exact study lower bound
                6.37,  # 2
                2.35,  # 3
                2.0,  # 4
                np.nan,  # 5
                np.nan,  # 6
                2.0,  # 7
            ],
        },
        index=[100, 101, 102, 103, 104, 105, 106, 107],
    )
    snapshot = df.copy(deep=True)

    res = check_coordinates(df, lat_col="lat", lon_col="lon")
    assert res.name == "coordinates"
    assert res.passed is False
    assert res.failing_rows == (2, 3, 4, 6, 7)
    joined = " ".join(res.messages).lower()
    assert "non-finite" in joined
    assert "wgs84" in joined
    assert "swapped" in joined
    assert "study-area" in joined
    pd.testing.assert_frame_equal(df, snapshot)

    # Custom bounds accepting Paris
    paris_df = pd.DataFrame({"lat": [48.85], "lon": [2.35]})
    assert (
        check_coordinates(
            paris_df,
            lat_col="lat",
            lon_col="lon",
            lat_bounds=(42.0, 51.5),
            lon_bounds=(-5.0, 9.0),
        ).passed
        is True
    )

    # Empty DataFrame passes
    empty_df = pd.DataFrame(
        {"lat": pd.Series([], dtype="float64"), "lon": pd.Series([], dtype="float64")}
    )
    assert check_coordinates(empty_df, lat_col="lat", lon_col="lon").passed is True


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-22")
@pytest.mark.requirement("CC-03")
def test_check_coordinates_argument_validation() -> None:
    """Invalid coordinate column names, dtypes, and bounds raise ValidationError."""
    df = pd.DataFrame({"lat": [6.37], "lon": [2.43], "flag": [True], "txt": ["6.37"]})

    with pytest.raises(ValidationError, match="df"):
        check_coordinates([], lat_col="lat", lon_col="lon")  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="lat_col"):
        check_coordinates(df, lat_col="missing", lon_col="lon")
    with pytest.raises(ValidationError, match="lon_col"):
        check_coordinates(df, lat_col="lat", lon_col="missing")
    with pytest.raises(ValidationError, match="lon_col"):
        check_coordinates(df, lat_col="lat", lon_col="lat")
    with pytest.raises(ValidationError, match="lat_col"):
        check_coordinates(df, lat_col="flag", lon_col="lon")
    with pytest.raises(ValidationError, match="lon_col"):
        check_coordinates(df, lat_col="lat", lon_col="txt")
    with pytest.raises(ValidationError, match="lat_bounds"):
        check_coordinates(df, lat_col="lat", lon_col="lon", lat_bounds=(12.5, 6.0))
    with pytest.raises(ValidationError, match="lat_bounds"):
        check_coordinates(df, lat_col="lat", lon_col="lon", lat_bounds=(-95.0, 10.0))
    with pytest.raises(ValidationError, match="lon_bounds"):
        check_coordinates(df, lat_col="lat", lon_col="lon", lon_bounds=(0.0, 181.0))
    with pytest.raises(ValidationError, match="lon_bounds"):
        check_coordinates(
            df, lat_col="lat", lon_col="lon", lon_bounds=(0.0, float("inf"))
        )
    with pytest.raises(ValidationError, match="lat_bounds"):
        check_coordinates(
            df,
            lat_col="lat",
            lon_col="lon",
            lat_bounds=[6.0, 12.5],  # type: ignore[arg-type]
        )


# ---------------------------------------------------------------------------
# FR-DA-23: check_unique
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-23")
def test_check_unique_composite_groups_missing_and_index_preservation() -> None:
    """All occurrences of every duplicate group are flagged as 0-based positions."""
    df = pd.DataFrame(
        {
            "market": [
                "Cotonou",
                "Parakou",
                "Cotonou",
                "Parakou",
                "Bohicon",
                None,
                None,
            ],
            "crop": ["maize", "rice", "maize", "rice", "yam", "maize", "maize"],
            "price": [250, 400, 260, 410, 300, 200, 210],
        },
        index=["a", "b", "c", "d", "e", "f", "g"],
    )
    snapshot = df.copy(deep=True)

    res = check_unique(df, subset=["market", "crop"])
    assert res.name == "unique"
    assert res.passed is False
    # Groups: (0, 2), (1, 3), and (5, 6) via DataFrame.duplicated NA equivalence
    assert res.failing_rows == (0, 1, 2, 3, 5, 6)
    assert len(res.messages) == 1
    pd.testing.assert_frame_equal(df, snapshot)

    # Unique key passes
    assert check_unique(df, subset=["price"]).passed is True

    # Empty DataFrame passes
    empty_df = pd.DataFrame({"market": pd.Series([], dtype="string")})
    assert check_unique(empty_df, subset=["market"]).passed is True


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-23")
@pytest.mark.requirement("CC-03")
def test_check_unique_argument_validation_and_unhashable() -> None:
    """Bare strings, empty subsets, unknown columns, and unhashable cells raise ValidationError."""
    df = pd.DataFrame({"a": [1, 2], "obj": [[1], [1]]})

    with pytest.raises(ValidationError, match="df"):
        check_unique({}, subset=["a"])  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="subset"):
        check_unique(df, subset="a")
    with pytest.raises(ValidationError, match="subset"):
        check_unique(df, subset=[])
    with pytest.raises(ValidationError, match="subset"):
        check_unique(df, subset=["a", "a"])
    with pytest.raises(ValidationError, match="subset"):
        check_unique(df, subset=["missing"])
    with pytest.raises(ValidationError, match="subset"):
        check_unique(df, subset=[1])  # type: ignore[list-item]
    with pytest.raises(ValidationError, match="subset"):
        check_unique(df, subset=["obj"])

    dup_df = pd.DataFrame([[1, 2]], columns=["a", "a"])
    with pytest.raises(ValidationError, match="df"):
        check_unique(dup_df, subset=["a"])


# ---------------------------------------------------------------------------
# FR-DA-24: check_reference
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-24")
def test_check_reference_membership_strict_bool_empty_and_unhashable() -> None:
    """Reference membership performs zero coercion, ignores NA, and separates bool from int."""
    df = pd.DataFrame(
        {"crop": ["maize", "MAIZE", "maize ", "", None, "rice", "cassava"]},
        index=[10, 20, 30, 40, 50, 60, 70],
    )
    snapshot = df.copy(deep=True)

    res = check_reference(df, column="crop", allowed_values={"maize", "rice"})
    assert res.name == "reference"
    assert res.passed is False
    # "MAIZE", "maize ", "", "cassava" fail; None ignored
    assert res.failing_rows == (1, 2, 3, 6)
    pd.testing.assert_frame_equal(df, snapshot)

    # Empty reference flags all non-null values
    res_empty = check_reference(df, column="crop", allowed_values=set())
    assert res_empty.failing_rows == (0, 1, 2, 3, 5, 6)

    # Strict bool vs int separation and no str/int coercion
    mixed = pd.DataFrame(
        {"v": pd.Series([1, True, "1", False, 0, None], dtype="object")}
    )
    res_ints = check_reference(mixed, column="v", allowed_values={0, 1})
    assert res_ints.failing_rows == (1, 2, 3)

    res_bools = check_reference(mixed, column="v", allowed_values={True})
    assert res_bools.failing_rows == (0, 2, 3, 4)

    # Unhashable allowed/cell values work safely without TypeError
    nested = pd.DataFrame({"tags": pd.Series([["a"], ["b"], None], dtype="object")})
    res_nested = check_reference(nested, column="tags", allowed_values=[["a"]])
    assert res_nested.failing_rows == (1,)

    # Empty DataFrame passes
    empty_df = pd.DataFrame({"crop": pd.Series([], dtype="string")})
    assert check_reference(empty_df, column="crop", allowed_values=set()).passed is True


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-24")
@pytest.mark.requirement("CC-03")
def test_check_reference_argument_validation() -> None:
    """Invalid column or bare string allowed_values raises ValidationError."""
    df = pd.DataFrame({"crop": ["maize"]})
    with pytest.raises(ValidationError, match="df"):
        check_reference(123, column="crop", allowed_values={"maize"})  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="column"):
        check_reference(df, column="missing", allowed_values={"maize"})
    with pytest.raises(ValidationError, match="column"):
        check_reference(df, column=0, allowed_values={"maize"})  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="allowed_values"):
        check_reference(df, column="crop", allowed_values="maize")
    with pytest.raises(ValidationError, match="allowed_values"):
        check_reference(df, column="crop", allowed_values=b"maize")
    with pytest.raises(ValidationError, match="allowed_values"):
        check_reference(df, column="crop", allowed_values=None)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# FR-DA-25 & CC-02: score
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-25")
@pytest.mark.requirement("CC-02")
def test_score_hand_calculated_standalone_and_checked_formulas() -> None:
    """Verify exact completeness, consistency, accuracy, and 40/35/25 overall formula."""
    # 4 rows x 2 cols = 8 cells; 1 NaN -> completeness = 7/8 = 0.875
    # Duplicate rows (keep='first'): row 1 duplicates row 0 -> dup_count=1 -> consistency = 1 - 1/4 = 0.75
    # Numeric col 'x' has 4 cells, 1 inf -> accuracy = 1 - 1/4 = 0.75 (NaN is in completeness, not accuracy)
    df = pd.DataFrame(
        {
            "k": ["a", "a", "b", "c"],
            "x": [1.0, 1.0, np.nan, np.inf],
        }
    )
    qs = score(df)
    assert qs.completeness == pytest.approx(7 / 8)
    assert qs.consistency == pytest.approx(0.75)
    assert qs.accuracy == pytest.approx(0.75)
    assert qs.overall == pytest.approx(0.40 * (7 / 8) + 0.35 * 0.75 + 0.25 * 0.75)

    # Checked mode: union without double-counting across unique+reference and ranges+coordinates
    checks = [
        CheckResult(name="schema", passed=True, failing_rows=(), messages=()),
        CheckResult(name="unique", passed=False, failing_rows=(0, 1), messages=("d",)),
        CheckResult(
            name="reference", passed=False, failing_rows=(1, 2), messages=("r",)
        ),
        CheckResult(name="ranges", passed=False, failing_rows=(3,), messages=("b",)),
        CheckResult(
            name="coordinates", passed=False, failing_rows=(3,), messages=("c",)
        ),
    ]
    qs_checked = score(df, checks=checks)
    # consistency union = {0, 1, 2} -> 1 - 3/4 = 0.25
    # accuracy union = {3} -> 1 - 1/4 = 0.75
    assert qs_checked.consistency == pytest.approx(0.25)
    assert qs_checked.accuracy == pytest.approx(0.75)
    assert qs_checked.overall == pytest.approx(
        0.40 * (7 / 8) + 0.35 * 0.25 + 0.25 * 0.75
    )

    # Failed schema check forces consistency = 0.0
    schema_fail = [
        CheckResult(name="schema", passed=False, failing_rows=(), messages=("m",))
    ]
    qs_schema_fail = score(df, checks=schema_fail)
    assert qs_schema_fail.consistency == 0.0
    assert qs_schema_fail.accuracy == 1.0

    # No numeric columns -> standalone accuracy = 1.0
    text_df = pd.DataFrame({"a": ["x", "y"], "b": [True, False]})
    assert score(text_df).accuracy == 1.0

    # Duplicate column labels and unhashable object cells handled safely
    dup_col_df = pd.DataFrame([[1.0, 2.0], [1.0, 2.0]], columns=["a", "a"])
    assert score(dup_col_df).consistency == pytest.approx(0.5)

    unhashable_df = pd.DataFrame(
        {"items": pd.Series([[1, 2], [1, 2], [3]], dtype="object")}
    )
    assert score(unhashable_df).consistency == pytest.approx(2 / 3)


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-25")
@pytest.mark.requirement("CC-02")
@pytest.mark.requirement("CC-03")
def test_score_empty_dataframe_raises_data_error_and_invalid_checks_raise_validation_error() -> (
    None
):
    """Empty DataFrames raise DataError with missing_count; invalid checks raise ValidationError."""
    with pytest.raises(DataError) as exc_rows:
        score(pd.DataFrame({"a": pd.Series([], dtype="float64")}))
    assert exc_rows.value.missing_count == 1
    assert "1" in str(exc_rows.value)

    with pytest.raises(DataError) as exc_cols:
        score(pd.DataFrame(index=[0, 1]))
    assert exc_cols.value.missing_count == 1

    df = pd.DataFrame({"a": [1.0, 2.0]})
    with pytest.raises(ValidationError, match="checks"):
        score(df, checks="invalid")  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="checks"):
        score(df, checks=[123])  # type: ignore[list-item]
    with pytest.raises(ValidationError, match="checks"):
        score(
            df,
            checks=[
                CheckResult(
                    name="ranges", passed=False, failing_rows=(5,), messages=("x",)
                )
            ],
        )
    with pytest.raises(ValidationError, match="checks"):
        score(
            df,
            checks=[
                CheckResult(
                    name="ranges", passed=False, failing_rows=(-1,), messages=("x",)
                )
            ],
        )
    with pytest.raises(ValidationError, match="checks"):
        score(
            df,
            checks=[
                CheckResult(
                    name="ranges",
                    passed=False,
                    failing_rows=(True,),  # type: ignore[arg-type]
                    messages=("x",),
                )
            ],
        )


# ---------------------------------------------------------------------------
# FR-DA-26 & CC-02: validate
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-26")
@pytest.mark.requirement("CC-02")
def test_validate_deterministic_order_scoring_empty_and_vacuous_cases() -> None:
    """Validate aggregates checks in fixed order, handles empty DataFrames, and supports no-check calls."""
    df = pd.DataFrame(
        {
            "crop": ["maize", "maize", "unknown"],
            "market": ["Cotonou", "Cotonou", "Parakou"],
            "price": [250.0, 250.0, -5.0],
            "lat": [6.37, 6.37, 2.43],
            "lon": [2.43, 2.43, 6.37],
        }
    )
    snapshot = df.copy(deep=True)

    ok, report = validate(
        df,
        schema={"crop": "str", "price": "float"},
        ranges={"price": (0.0, 1000.0)},
        coordinates=("lat", "lon"),
        unique_subset=["market", "crop"],
        references={"crop": {"maize", "rice"}, "market": {"Cotonou", "Parakou"}},
        compute_score=True,
    )

    assert ok is False
    assert report.ok is False
    assert [c.name for c in report.checks] == [
        "schema",
        "ranges",
        "coordinates",
        "unique",
        "reference",
        "reference",
    ]
    assert report.checks[0].passed is True
    assert report.checks[1].failing_rows == (2,)
    assert report.checks[2].failing_rows == (2,)
    assert report.checks[3].failing_rows == (0, 1)
    assert report.checks[4].failing_rows == (2,)
    assert report.checks[5].passed is True
    assert report.quality_score is not None
    # consistency union = {0, 1, 2} -> 0.0; accuracy union = {2} -> 2/3
    assert report.quality_score.consistency == pytest.approx(0.0)
    assert report.quality_score.accuracy == pytest.approx(2 / 3)
    pd.testing.assert_frame_equal(df, snapshot)

    # compute_score=False -> quality_score is None
    ok_no_score, rep_no_score = validate(
        df, schema={"crop": "str"}, compute_score=False
    )
    assert ok_no_score is True
    assert rep_no_score.quality_score is None

    # No checks enabled (ratified Option 2A): ok=True, checks=(), standalone score
    ok_vacuous, rep_vacuous = validate(df)
    assert ok_vacuous is True
    assert rep_vacuous.checks == ()
    assert rep_vacuous.quality_score == score(df)

    # Empty DataFrame: checks still run, quality_score=None (no DataError)
    empty_df = pd.DataFrame({"crop": pd.Series([], dtype="string")})
    ok_empty, rep_empty = validate(
        empty_df,
        schema={"crop": "str", "missing_col": "float"},
        compute_score=True,
    )
    assert ok_empty is False
    assert len(rep_empty.checks) == 1
    assert rep_empty.quality_score is None


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-26")
@pytest.mark.requirement("CC-03")
def test_validate_rejects_invalid_arguments_upfront(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Invalid arguments raise ValidationError naming the parameter before checks run."""
    df = pd.DataFrame({"a": [1.0], "b": [2.0]})
    validate_mod = importlib.import_module("kadi.processing.validate")

    called = False

    def _boom(*args: Any, **kwargs: Any) -> Any:
        nonlocal called
        called = True
        raise AssertionError(
            "check_schema should not run when upfront validation fails"
        )

    monkeypatch.setattr(validate_mod, "check_schema", _boom)

    with pytest.raises(ValidationError, match="references"):
        validate(df, schema={"a": "float"}, references={"a": "bare-string"})
    assert called is False

    with pytest.raises(ValidationError, match="compute_score"):
        validate(df, compute_score=1)  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="coordinates"):
        validate(df, coordinates=("a",))  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="coordinates"):
        validate(df, coordinates=("a", "a"))
    with pytest.raises(ValidationError, match="unique_subset"):
        validate(df, unique_subset="a")
    with pytest.raises(ValidationError, match="ranges"):
        validate(df, ranges={"a": (10.0, 1.0)})
    with pytest.raises(ValidationError, match="references"):
        validate(df, references="not-a-mapping")  # type: ignore[arg-type]


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-21")
@pytest.mark.requirement("FR-DA-22")
@pytest.mark.requirement("FR-DA-25")
@pytest.mark.requirement("CC-03")
def test_complex_dtypes_and_complex_bounds_are_rejected_as_real_numerics() -> None:
    """Complex columns and complex scalar bounds are never treated as real numerics."""
    df = pd.DataFrame(
        {
            "z_lat": pd.Series([6.37 + 100j, 9.34 + 0j], dtype="complex128"),
            "lon": pd.Series([2.43, 2.63], dtype="float64"),
            "x": pd.Series([1.0, 2.0], dtype="float64"),
        }
    )

    with pytest.raises(ValidationError, match="bounds"):
        check_ranges(df, {"z_lat": (0.0, 20.0)})
    with pytest.raises(ValidationError, match="bounds"):
        check_ranges(df, {"x": (np.complex128(0 + 1j), 10.0)})  # type: ignore[dict-item]
    with pytest.raises(ValidationError, match="lat_col"):
        check_coordinates(df, lat_col="z_lat", lon_col="lon")
    with pytest.raises(ValidationError, match="lat_bounds"):
        check_coordinates(
            df,
            lat_col="x",
            lon_col="lon",
            lat_bounds=(1 + 2j, 10.0),  # type: ignore[arg-type]
        )

    # Standalone score excludes complex columns from real numeric accuracy without casting
    complex_only = pd.DataFrame(
        {"z": pd.Series([1 + 2j, complex(float("inf"), 1.0)], dtype="complex128")}
    )
    assert score(complex_only).accuracy == 1.0


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-24")
@pytest.mark.requirement("FR-DA-25")
def test_unhashable_numpy_arrays_are_compared_safely_in_reference_and_score() -> None:
    """Multi-element NumPy arrays in object columns never trigger ambiguous truth-value errors."""
    df = pd.DataFrame(
        {
            "vec": pd.Series(
                [
                    np.array([1, 2]),
                    np.array([1, 3]),
                    np.array([1, 2, 3]),
                    [1, 2],
                    None,
                ],
                dtype="object",
            )
        }
    )

    res = check_reference(df, column="vec", allowed_values=[np.array([1, 2])])
    assert res.passed is False
    # Only row 0 matches np.array([1, 2]); rows 1, 2, 3 fail; row 4 (None) is ignored
    assert res.failing_rows == (1, 2, 3)

    # Comparing a non-array cell against an ndarray candidate also stays safe
    res_list = check_reference(df, column="vec", allowed_values=[[1, 2]])
    assert res_list.failing_rows == (0, 1, 2)

    # Standalone score on a DataFrame with multi-element NumPy arrays detects exact duplicates
    arr_df = pd.DataFrame(
        {
            "vec": pd.Series(
                [np.array([1, 2]), np.array([1, 2]), np.array([3, 4])],
                dtype="object",
            )
        }
    )
    qs = score(arr_df)
    # 1 duplicate out of 3 rows -> consistency = 2/3
    assert qs.consistency == pytest.approx(2 / 3)
    assert qs.overall == pytest.approx(0.40 * 1.0 + 0.35 * (2 / 3) + 0.25 * 1.0)


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-24")
@pytest.mark.requirement("FR-DA-25")
def test_object_numpy_arrays_containing_pd_na_do_not_raise_in_reference_or_score() -> (
    None
):
    """Object NumPy arrays containing pd.NA are compared safely and deduplicated accurately."""
    arr_na = np.array([pd.NA], dtype=object)
    arr_pair = np.array([1, pd.NA], dtype=object)
    arr_other = np.array([1, 2], dtype=object)
    df = pd.DataFrame(
        {"values": pd.Series([arr_na, arr_pair, arr_other], dtype="object")}
    )

    res_match = check_reference(
        df,
        column="values",
        allowed_values=[arr_na.copy(), arr_pair.copy()],
    )
    assert res_match.passed is False
    assert res_match.failing_rows == (2,)

    res_int_mismatch = check_reference(
        df,
        column="values",
        allowed_values=[np.array([1], dtype="int64")],
    )
    assert res_int_mismatch.passed is False
    assert res_int_mismatch.failing_rows == (0, 1, 2)

    # Two distinct rows with equal pd.NA object arrays -> exactly 1 duplicate out of 3 rows
    dup_df = pd.DataFrame(
        {
            "values": pd.Series(
                [
                    np.array([pd.NA], dtype=object),
                    np.array([pd.NA], dtype=object),
                    np.array([1, pd.NA], dtype=object),
                ],
                dtype="object",
            )
        }
    )
    qs = score(dup_df)
    assert qs.completeness == 1.0
    assert qs.consistency == pytest.approx(2 / 3)
    assert qs.accuracy == 1.0
    assert qs.overall == pytest.approx(0.40 * 1.0 + 0.35 * (2 / 3) + 0.25 * 1.0)


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-24")
@pytest.mark.requirement("FR-DA-25")
def test_numpy_arrays_with_nan_nat_and_bool_separation_in_reference_and_score() -> None:
    """Arrays with np.nan/pd.NaT/datetime64 NaT match equivalently; bool arrays stay distinct from int."""
    nan_float = np.array([1.0, np.nan], dtype="float64")
    nan_obj = np.array([1.0, np.nan], dtype=object)
    nat_obj = np.array([pd.NaT], dtype=object)
    nat_dt = np.array([np.datetime64("NaT", "D")])
    bool_arr = np.array([True, False], dtype=bool)
    int_arr = np.array([1, 0], dtype="int64")

    ref_df = pd.DataFrame(
        {
            "arr": pd.Series(
                [nan_float, nan_obj, nat_obj, nat_dt, bool_arr, int_arr],
                dtype="object",
            )
        }
    )
    res_missing = check_reference(
        ref_df,
        column="arr",
        allowed_values=[
            np.array([1.0, np.nan], dtype="float64"),
            np.array([pd.NaT], dtype=object),
            np.array([np.datetime64("NaT", "D")]),
        ],
    )
    # Rows 0..3 match (float NaN, object NaN, object NaT, datetime64 NaT); rows 4..5 fail
    assert res_missing.failing_rows == (4, 5)

    # Strict bool vs int separation on NumPy arrays
    res_bool_only = check_reference(
        ref_df,
        column="arr",
        allowed_values=[np.array([True, False], dtype=bool)],
    )
    assert res_bool_only.failing_rows == (0, 1, 2, 3, 5)

    # Exact duplicate counting in score() with np.nan, pd.NaT, and hash-bucketed scalar columns
    dup_missing_df = pd.DataFrame(
        {
            "id": ["a", "a", "b", "b", "c"],
            "arr": pd.Series(
                [
                    np.array([1.0, np.nan], dtype="float64"),
                    np.array([1.0, np.nan], dtype="float64"),
                    np.array([pd.NaT], dtype=object),
                    np.array([pd.NaT], dtype=object),
                    np.array([np.datetime64("NaT", "D")]),
                ],
                dtype="object",
            ),
        }
    )
    # Row 1 duplicates row 0, row 3 duplicates row 2 -> 2 duplicates out of 5 rows -> consistency = 3/5
    qs = score(dup_missing_df)
    assert qs.completeness == 1.0
    assert qs.consistency == pytest.approx(3 / 5)
    assert qs.accuracy == 1.0
    assert qs.overall == pytest.approx(0.40 * 1.0 + 0.35 * (3 / 5) + 0.25 * 1.0)


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-25")
def test_score_content_bucketed_ndarray_deduplication_scales_and_preserves_soundness() -> (
    None
):
    """Same-shape NumPy arrays hash by normalized content while keeping cross-dtype soundness."""
    # Cross-dtype equal arrays (float64 NaN vs object pd.NA) and bool vs int separation
    mixed_df = pd.DataFrame(
        {
            "vec": pd.Series(
                [
                    np.array([1.0, np.nan], dtype="float64"),
                    np.array([1, pd.NA], dtype=object),
                    np.array([True, False], dtype=bool),
                    np.array([1, 0], dtype="int64"),
                ],
                dtype="object",
            )
        }
    )
    # Row 1 duplicates row 0; row 2 (bool) != row 3 (int) -> 1 duplicate out of 4 rows
    qs_mixed = score(mixed_df)
    assert qs_mixed.consistency == pytest.approx(3 / 4)

    # Single-column DataFrame with 2,000 same-shape (2,) arrays and 1 exact duplicate
    n_unique = 2000
    vectors = [np.array([i, i + 1], dtype="int64") for i in range(n_unique)]
    vectors.append(np.array([0, 1], dtype="int64"))
    large_df = pd.DataFrame({"vec": pd.Series(vectors, dtype="object")})
    qs_large = score(large_df)
    assert qs_large.consistency == pytest.approx(n_unique / (n_unique + 1))


@pytest.mark.unit
@pytest.mark.requirement("FR-DA-24")
@pytest.mark.requirement("FR-DA-25")
def test_complex_nan_arrays_share_bucket_and_match_in_score_and_reference() -> None:
    """Complex arrays containing NaN hash and compare consistently with np.array_equal."""
    arr_a = np.array([complex(float("nan"), 1.0)], dtype="complex128")
    arr_b = np.array([complex(float("nan"), 2.0)], dtype="complex128")
    arr_c = np.array([1.0 + 2.0j], dtype="complex128")
    arr_obj = np.array([complex(1.0, float("nan"))], dtype=object)

    df = pd.DataFrame({"vec": pd.Series([arr_a, arr_b, arr_c], dtype="object")})
    # arr_b duplicates arr_a under np.array_equal(..., equal_nan=True) -> 1 duplicate out of 3
    qs = score(df)
    assert qs.consistency == pytest.approx(2 / 3)

    res = check_reference(
        pd.DataFrame({"vec": pd.Series([arr_a, arr_obj, arr_c], dtype="object")}),
        column="vec",
        allowed_values=[arr_b],
    )
    assert res.failing_rows == (2,)
