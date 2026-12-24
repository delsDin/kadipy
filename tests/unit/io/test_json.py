"""Unit tests for ``kadi.io.json`` (FR-IO-20 to FR-IO-23)."""

from __future__ import annotations

import inspect
import json
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import kadi.io
from kadi.errors import DataError, SourceUnavailableError, ValidationError
from kadi.io import JsonOrient, read_json, write_json


class _CustomPath:
    """Minimal ``os.PathLike[str]`` wrapper for PathInput contract tests."""

    def __init__(self, target: Path) -> None:
        self._target = target

    def __fspath__(self) -> str:
        return str(self._target)


# ---------------------------------------------------------------------------
# Public API surface & signatures
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("CC-11")
def test_json_public_exports_and_explicit_signatures() -> None:
    """kadi.io exports JsonOrient, read_json, and write_json with zero **kwargs."""
    for name in ("JsonOrient", "read_json", "write_json"):
        assert name in kadi.io.__all__
    assert JsonOrient is not None
    assert not hasattr(kadi.io, "JSONSource")
    assert not hasattr(kadi.io, "JSONDataSource")
    assert not hasattr(kadi.io, "read_netcdf")

    for fn in (read_json, write_json):
        sig = inspect.signature(fn)
        for param in sig.parameters.values():
            assert param.kind != inspect.Parameter.VAR_KEYWORD


# ---------------------------------------------------------------------------
# FR-IO-20 & FR-IO-23: root shapes, record assembly, and scalar rejection
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-20")
@pytest.mark.use_case("UC-1")
def test_read_json_list_and_single_object_roots(tmp_path: Path) -> None:
    """Read both a JSON array of records and a single JSON object root."""
    list_path = tmp_path / "prices.json"
    list_path.write_text(
        json.dumps(
            [
                {"market": "Dantokpa", "crop": "maïs", "price_xof": 350},
                {"market": "Parakou", "crop": "riz", "price_xof": 420, "note": "ok"},
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    df_list = read_json(_CustomPath(list_path))
    assert list(df_list.columns) == ["market", "crop", "price_xof", "note"]
    assert isinstance(df_list.index, pd.RangeIndex)
    assert list(df_list.index) == [0, 1]
    assert df_list.loc[0, "crop"] == "maïs"
    assert pd.isna(df_list.loc[0, "note"])
    assert df_list.loc[1, "note"] == "ok"

    obj_path = tmp_path / "single.json"
    obj_path.write_text('{"market": "Bohicon", "price_xof": 300}', encoding="utf-8")
    df_obj = read_json(obj_path)
    assert len(df_obj) == 1
    assert list(df_obj.columns) == ["market", "price_xof"]
    assert df_obj.loc[0, "market"] == "Bohicon"


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-20")
def test_read_json_empty_array_and_empty_object_roots(tmp_path: Path) -> None:
    """Empty JSON array returns 0x0 DataFrame; empty object returns 1x0 DataFrame."""
    empty_arr = tmp_path / "empty_list.json"
    empty_arr.write_text("[]", encoding="utf-8")
    df_arr = read_json(empty_arr)
    assert df_arr.shape == (0, 0)
    assert isinstance(df_arr.index, pd.RangeIndex)

    empty_obj = tmp_path / "empty_obj.json"
    empty_obj.write_text("{}", encoding="utf-8")
    df_obj = read_json(empty_obj)
    assert df_obj.shape == (1, 0)
    assert isinstance(df_obj.index, pd.RangeIndex)


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-23")
@pytest.mark.requirement("CC-03")
@pytest.mark.parametrize("payload", ["42", "3.14", '"hello"', "true", "false", "null"])
def test_read_json_rejects_scalar_root_with_validation_error(
    tmp_path: Path,
    payload: str,
) -> None:
    """Scalar JSON roots raise ValidationError(argument='path')."""
    path = tmp_path / "scalar.json"
    path.write_text(payload, encoding="utf-8")
    with pytest.raises(ValidationError) as exc_info:
        read_json(path)
    assert exc_info.value.argument == "path"


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-20")
@pytest.mark.parametrize(
    "payload",
    [
        "[1, 2, 3]",
        '[{"a": 1}, "bad"]',
        '[{"a": 1}, null]',
        '[{"a": 1}, [1, 2]]',
    ],
)
def test_read_json_rejects_non_object_array_elements(
    tmp_path: Path,
    payload: str,
) -> None:
    """JSON arrays containing non-object elements raise DataError."""
    path = tmp_path / "bad_array.json"
    path.write_text(payload, encoding="utf-8")
    with pytest.raises(DataError):
        read_json(path)


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-20")
def test_read_json_preserves_empty_strings_whitespace_and_sentinels(
    tmp_path: Path,
) -> None:
    """JSON null maps to NA while '', whitespace, and sentinels stay verbatim."""
    path = tmp_path / "values.json"
    path.write_text(
        json.dumps(
            [
                {
                    "empty": "",
                    "spaces": "   ",
                    "na_str": "N/A",
                    "unknown": "unknown",
                    "sentinel_num": -999,
                    "real_null": None,
                }
            ]
        ),
        encoding="utf-8",
    )
    df = read_json(path)
    assert df.loc[0, "empty"] == ""
    assert df.loc[0, "spaces"] == "   "
    assert df.loc[0, "na_str"] == "N/A"
    assert df.loc[0, "unknown"] == "unknown"
    assert df.loc[0, "sentinel_num"] == -999
    assert pd.isna(df.loc[0, "real_null"])


# ---------------------------------------------------------------------------
# FR-IO-21: flattening, nested lists, empty dicts, custom sep, collisions
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-21")
@pytest.mark.use_case("UC-6")
def test_read_json_flattens_nested_dicts_and_preserves_lists_and_empty_dicts(
    tmp_path: Path,
) -> None:
    """Flatten nested dicts with sep while keeping lists and {} intact."""
    path = tmp_path / "nested.json"
    path.write_text(
        json.dumps(
            [
                {
                    "crop": "maize",
                    "location": {"lat": 9.3, "lon": 2.4, "admin": {"country": "BJ"}},
                    "tags": ["rainfed", "local"],
                    "observations": [{"day": 1, "mm": 12.0}, {"day": 2, "mm": 0.0}],
                    "meta": {},
                }
            ]
        ),
        encoding="utf-8",
    )

    df = read_json(path)
    assert list(df.columns) == [
        "crop",
        "location.lat",
        "location.lon",
        "location.admin.country",
        "tags",
        "observations",
        "meta",
    ]
    assert df.loc[0, "location.lat"] == pytest.approx(9.3)
    assert df.loc[0, "location.admin.country"] == "BJ"
    assert df.loc[0, "tags"] == ["rainfed", "local"]
    assert df.loc[0, "observations"] == [
        {"day": 1, "mm": 12.0},
        {"day": 2, "mm": 0.0},
    ]
    assert df.loc[0, "meta"] == {}

    # Custom multi-character separator.
    df_sep = read_json(path, sep="__")
    assert "location__admin__country" in df_sep.columns
    assert df_sep.loc[0, "location__lat"] == pytest.approx(9.3)

    # flatten=False preserves nested dictionaries verbatim without json_normalize.
    df_raw = read_json(path, flatten=False)
    assert list(df_raw.columns) == ["crop", "location", "tags", "observations", "meta"]
    assert df_raw.loc[0, "location"] == {
        "lat": 9.3,
        "lon": 2.4,
        "admin": {"country": "BJ"},
    }
    assert df_raw.loc[0, "meta"] == {}


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-21")
def test_read_json_flattening_collision_and_key_with_sep(tmp_path: Path) -> None:
    """Flattening collisions raise DataError; non-colliding sep keys are preserved."""
    collision_a = tmp_path / "collision_a.json"
    collision_a.write_text('{"a.b": 1, "a": {"b": 2}}', encoding="utf-8")
    with pytest.raises(DataError):
        read_json(collision_a)

    collision_b = tmp_path / "collision_b.json"
    collision_b.write_text('{"a": {"b.c": 1}, "a.b": {"c": 2}}', encoding="utf-8")
    with pytest.raises(DataError):
        read_json(collision_b)

    # With flatten=False, literal "a.b" and nested "a" do not collide.
    df_no_flat = read_json(collision_a, flatten=False)
    assert list(df_no_flat.columns) == ["a.b", "a"]
    assert df_no_flat.loc[0, "a.b"] == 1
    assert df_no_flat.loc[0, "a"] == {"b": 2}

    # Non-colliding key containing sep and empty string key are preserved verbatim.
    literal_sep = tmp_path / "literal_sep.json"
    literal_sep.write_text('{"a.b": 10, "": "blank_key"}', encoding="utf-8")
    df_lit = read_json(literal_sep)
    assert list(df_lit.columns) == ["a.b", ""]
    assert df_lit.loc[0, "a.b"] == 10
    assert df_lit.loc[0, ""] == "blank_key"


# ---------------------------------------------------------------------------
# Strict UTF-8, RFC 8259 parsing, duplicate keys, and file/argument errors
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-20")
@pytest.mark.requirement("CC-01")
@pytest.mark.requirement("CC-03")
def test_read_json_encoding_malformed_duplicate_keys_and_os_errors(
    tmp_path: Path,
) -> None:
    """Reject bad UTF-8, empty/malformed JSON, duplicate keys, NaN/Inf, and bad paths."""
    bad_utf8 = tmp_path / "latin1.json"
    bad_utf8.write_bytes(b'{"crop": "ma\xefs"}')
    with pytest.raises(DataError):
        read_json(bad_utf8)

    empty_file = tmp_path / "empty.json"
    empty_file.write_text("   \n", encoding="utf-8")
    with pytest.raises(DataError):
        read_json(empty_file)

    malformed = tmp_path / "broken.json"
    malformed.write_text('{"crop": "maize"', encoding="utf-8")
    with pytest.raises(DataError):
        read_json(malformed)

    dup_keys = tmp_path / "dup_keys.json"
    dup_keys.write_text('{"a": 1, "a": 2}', encoding="utf-8")
    with pytest.raises(DataError):
        read_json(dup_keys)

    for token in ("NaN", "Infinity", "-Infinity"):
        non_std = tmp_path / f"const_{token}.json"
        non_std.write_text(f'{{"val": {token}}}', encoding="utf-8")
        with pytest.raises(DataError):
            read_json(non_std)

    missing = tmp_path / "missing.json"
    with pytest.raises(SourceUnavailableError) as err_missing:
        read_json(missing)
    assert err_missing.value.source == str(missing)

    dir_path = tmp_path / "folder.json"
    dir_path.mkdir()
    with pytest.raises(SourceUnavailableError) as err_dir:
        read_json(dir_path)
    assert err_dir.value.source == str(dir_path)

    for bad_path in ("", "   ", 123, tmp_path / "data.csv", tmp_path / "noext"):
        with pytest.raises(ValidationError) as err_path:
            read_json(bad_path)  # type: ignore[arg-type]
        assert err_path.value.argument == "path"

    valid = tmp_path / "ok.json"
    valid.write_text('{"a": 1}', encoding="utf-8")

    with pytest.raises(ValidationError) as err_flat:
        read_json(valid, flatten="yes")  # type: ignore[arg-type]
    assert err_flat.value.argument == "flatten"

    for bad_sep in ("", 123, None):
        with pytest.raises(ValidationError) as err_sep:
            read_json(valid, sep=bad_sep)  # type: ignore[arg-type]
        assert err_sep.value.argument == "sep"


# ---------------------------------------------------------------------------
# FR-IO-22 & CC-14: write_json across all four orientations
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-22")
@pytest.mark.requirement("CC-14")
@pytest.mark.use_case("UC-6")
def test_write_json_all_four_orientations_and_structure(tmp_path: Path) -> None:
    """Write records, index, columns, and values orientations with exact JSON shapes."""
    df = pd.DataFrame(
        {
            "crop": ["maïs", "riz"],
            "price_xof": [350, None],
            "tags": [["local"], ["imported", "white"]],
            "meta": [{"zone": "south"}, {}],
        },
        index=pd.Index(["r1", "r2"], name="row_id"),
    )
    snapshot = df.copy(deep=True)

    rec_path = tmp_path / "records.json"
    out_rec = write_json(df, rec_path, orient="records", indent=2)
    assert out_rec == rec_path.resolve()
    raw_rec = out_rec.read_text(encoding="utf-8")
    assert "maïs" in raw_rec  # ensure_ascii=False, UTF-8 without BOM
    assert not out_rec.read_bytes().startswith(b"\xef\xbb\xbf")
    assert json.loads(raw_rec) == [
        {
            "crop": "maïs",
            "price_xof": 350.0,
            "tags": ["local"],
            "meta": {"zone": "south"},
        },
        {
            "crop": "riz",
            "price_xof": None,
            "tags": ["imported", "white"],
            "meta": {},
        },
    ]

    idx_path = tmp_path / "index.json"
    write_json(df, idx_path, orient="index", indent=None)
    raw_idx = idx_path.read_text(encoding="utf-8")
    assert "\n" not in raw_idx  # indent=None produces compact JSON
    assert json.loads(raw_idx) == {
        "r1": {
            "crop": "maïs",
            "price_xof": 350.0,
            "tags": ["local"],
            "meta": {"zone": "south"},
        },
        "r2": {
            "crop": "riz",
            "price_xof": None,
            "tags": ["imported", "white"],
            "meta": {},
        },
    }

    col_path = tmp_path / "columns.json"
    write_json(df, col_path, orient="columns")
    assert json.loads(col_path.read_text(encoding="utf-8")) == {
        "crop": {"r1": "maïs", "r2": "riz"},
        "price_xof": {"r1": 350.0, "r2": None},
        "tags": {"r1": ["local"], "r2": ["imported", "white"]},
        "meta": {"r1": {"zone": "south"}, "r2": {}},
    }

    val_path = tmp_path / "values.json"
    write_json(df, val_path, orient="values")
    assert json.loads(val_path.read_text(encoding="utf-8")) == [
        ["maïs", 350.0, ["local"], {"zone": "south"}],
        ["riz", None, ["imported", "white"], {}],
    ]

    # Non-mutation of input DataFrame and byte-for-byte reproducibility.
    pd.testing.assert_frame_equal(df, snapshot)
    rec_path_2 = tmp_path / "records_2.json"
    write_json(df, rec_path_2, orient="records", indent=2)
    assert rec_path.read_bytes() == rec_path_2.read_bytes()


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-22")
def test_write_json_dates_numpy_scalars_and_empty_frames(tmp_path: Path) -> None:
    """Serialize dates, timestamps, NumPy scalars, nullable NA, and empty DataFrames."""
    df = pd.DataFrame(
        {
            "d": [date(2026, 6, 15), None],
            "ts": [pd.Timestamp("2026-06-15T12:00:00Z"), pd.NaT],
            "dt": [datetime(2026, 6, 15, 8, 30, tzinfo=UTC), None],
            "i": pd.Series([np.int64(7), pd.NA], dtype="Int64"),
            "b": [np.bool_(True), np.bool_(False)],
            "txt": ["", "N/A"],
        }
    )
    out = write_json(df, tmp_path / "types.json")
    loaded = json.loads(out.read_text(encoding="utf-8"))
    assert loaded == [
        {
            "d": "2026-06-15",
            "ts": "2026-06-15T12:00:00+00:00",
            "dt": "2026-06-15T08:30:00+00:00",
            "i": 7,
            "b": True,
            "txt": "",
        },
        {
            "d": None,
            "ts": None,
            "dt": None,
            "i": None,
            "b": False,
            "txt": "N/A",
        },
    ]

    empty_df = pd.DataFrame()
    out_empty = write_json(empty_df, tmp_path / "empty.json", orient="records")
    assert json.loads(out_empty.read_text(encoding="utf-8")) == []


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-22")
@pytest.mark.requirement("CC-03")
def test_write_json_label_collisions_serialization_and_validation_errors(
    tmp_path: Path,
) -> None:
    """Reject duplicate/colliding labels per orient, non-finite floats, and bad args."""
    dup_cols = pd.DataFrame([[1, 2]], columns=["a", "a"])
    for orient in ("records", "index", "columns"):
        with pytest.raises(DataError):
            write_json(dup_cols, tmp_path / f"dup_{orient}.json", orient=orient)  # type: ignore[arg-type]

    # orient="values" omits labels, so duplicate labels are allowed.
    out_vals = write_json(dup_cols, tmp_path / "dup_values.json", orient="values")
    assert json.loads(out_vals.read_text(encoding="utf-8")) == [[1, 2]]

    # String-conversion collision (1 vs "1") in index for index/columns orients.
    colliding_idx = pd.DataFrame({"val": [10, 20]}, index=[1, "1"])
    for orient in ("index", "columns"):
        with pytest.raises(DataError):
            write_json(colliding_idx, tmp_path / f"col_{orient}.json", orient=orient)  # type: ignore[arg-type]
    # orient="records" omits index, so index collision does not block it.
    out_rec = write_json(colliding_idx, tmp_path / "col_records.json", orient="records")
    assert json.loads(out_rec.read_text(encoding="utf-8")) == [
        {"val": 10},
        {"val": 20},
    ]

    # Non-finite floats and non-serializable objects raise DataError without touching disk.
    for bad_df in (
        pd.DataFrame({"x": [float("inf")]}),
        pd.DataFrame({"x": [float("-inf")]}),
        pd.DataFrame({"x": [object()]}),
        pd.DataFrame({"x": [{1: "non_str_key"}]}),
    ):
        target = tmp_path / "unserializable.json"
        with pytest.raises(DataError):
            write_json(bad_df, target)
        assert not target.exists()

    # Argument validations before filesystem side effects.
    good = pd.DataFrame({"a": [1]})
    with pytest.raises(ValidationError) as err_data:
        write_json([{"a": 1}], tmp_path / "out.json")  # type: ignore[arg-type]
    assert err_data.value.argument == "data"

    for bad_path in (tmp_path / "out.csv", tmp_path / "out.txt", "", "   "):
        with pytest.raises(ValidationError) as err_path:
            write_json(good, bad_path)
        assert err_path.value.argument == "path"

    for bad_orient in ("split", "table", "", 123):
        with pytest.raises(ValidationError) as err_orient:
            write_json(good, tmp_path / "out.json", orient=bad_orient)  # type: ignore[arg-type]
        assert err_orient.value.argument == "orient"

    for bad_indent in (-1, True, False, "2", 1.5):
        with pytest.raises(ValidationError) as err_indent:
            write_json(good, tmp_path / "out.json", indent=bad_indent)  # type: ignore[arg-type]
        assert err_indent.value.argument == "indent"

    with pytest.raises(ValidationError) as err_parents:
        write_json(good, tmp_path / "out.json", create_parents=1)  # type: ignore[arg-type]
    assert err_parents.value.argument == "create_parents"


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-22")
@pytest.mark.requirement("CC-01")
def test_write_json_parents_atomic_failure_and_os_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Respect create_parents, preserve target on failed atomic replace, wrap OSError."""
    df = pd.DataFrame({"a": [1]})

    nested_target = tmp_path / "sub" / "dir" / "out.json"
    with pytest.raises(SourceUnavailableError) as err_no_parent:
        write_json(df, nested_target, create_parents=False)
    assert err_no_parent.value.source == str(nested_target)
    assert not nested_target.parent.exists()

    written = write_json(df, nested_target, create_parents=True)
    assert written == nested_target.resolve()
    assert json.loads(written.read_text(encoding="utf-8")) == [{"a": 1}]

    dir_target = tmp_path / "dir.json"
    dir_target.mkdir()
    with pytest.raises(SourceUnavailableError) as err_dir:
        write_json(df, dir_target)
    assert err_dir.value.source == str(dir_target)

    # Simulate os.replace failure: existing file remains intact and temp file is cleaned.
    existing = tmp_path / "existing.json"
    existing.write_text('[{"a": 99}]', encoding="utf-8")

    def _fail_replace(src: object, dst: object) -> None:
        raise PermissionError("Replace denied")

    monkeypatch.setattr("kadi.io.json.os.replace", _fail_replace)
    with pytest.raises(SourceUnavailableError) as err_replace:
        write_json(df, existing)
    assert err_replace.value.source == str(existing)
    assert isinstance(err_replace.value.__cause__, PermissionError)
    assert json.loads(existing.read_text(encoding="utf-8")) == [{"a": 99}]
    leftovers = [p for p in tmp_path.iterdir() if p.name.endswith(".tmp")]
    assert leftovers == []


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-22")
@pytest.mark.requirement("CC-14")
def test_write_json_unencodable_surrogate_raises_data_error_without_temp_leak(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unencodable UTF-8 surrogates raise DataError with intact target and zero .tmp."""
    surrogate_df = pd.DataFrame({"text": ["bad\ud800value"]})

    # Existing target file must stay completely intact and no .tmp file may remain.
    existing = tmp_path / "existing_utf8.json"
    existing.write_text('[{"text": "original"}]', encoding="utf-8")

    with pytest.raises(DataError) as err_surrogate:
        write_json(surrogate_df, existing)
    assert isinstance(err_surrogate.value.__cause__, UnicodeEncodeError)
    assert json.loads(existing.read_text(encoding="utf-8")) == [{"text": "original"}]
    assert [p for p in tmp_path.iterdir() if p.name.endswith(".tmp")] == []

    # Missing parent directory must not be created if UTF-8 encoding fails in memory.
    absent_target = tmp_path / "never_created" / "out.json"
    with pytest.raises(DataError):
        write_json(surrogate_df, absent_target, create_parents=True)
    assert not absent_target.parent.exists()

    # Non-OSError exception during atomic replacement still cleans up the temp file.
    ok_df = pd.DataFrame({"a": [1]})
    safe_target = tmp_path / "safe_target.json"
    safe_target.write_text('[{"a": 0}]', encoding="utf-8")

    def _fail_unexpected(src: object, dst: object) -> None:
        raise RuntimeError("unexpected failure during replace")

    monkeypatch.setattr("kadi.io.json.os.replace", _fail_unexpected)
    with pytest.raises(RuntimeError, match="unexpected failure"):
        write_json(ok_df, safe_target)
    assert json.loads(safe_target.read_text(encoding="utf-8")) == [{"a": 0}]
    assert [p for p in tmp_path.iterdir() if p.name.endswith(".tmp")] == []
