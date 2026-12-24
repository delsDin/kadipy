"""Unit tests for ``kadi.io.csv`` (FR-IO-01 to FR-IO-08)."""

from __future__ import annotations

import inspect
from pathlib import Path

import pandas as pd
import pytest

import kadi.io
from kadi.errors import DataError, SourceUnavailableError, ValidationError
from kadi.io import read_csv, write_csv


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
def test_io_progressive_exports_and_explicit_signatures() -> None:
    """kadi.io exposes delivered v2 CSV symbols with explicit signatures."""
    assert "read_csv" in kadi.io.__all__
    assert "write_csv" in kadi.io.__all__
    assert not hasattr(kadi.io, "CSVSource")
    assert not hasattr(kadi.io, "read_netcdf")

    for fn in (read_csv, write_csv):
        sig = inspect.signature(fn)
        for param in sig.parameters.values():
            assert param.kind != inspect.Parameter.VAR_KEYWORD


# ---------------------------------------------------------------------------
# FR-IO-01: Standard CSV reading & DataFrame contract
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-01")
@pytest.mark.requirement("CC-11")
@pytest.mark.requirement("CC-13")
def test_read_csv_returns_dataframe_with_range_index_and_raw_columns(
    tmp_path: Path,
) -> None:
    """read_csv preserves source column names, row order, and returns a RangeIndex."""
    csv_file = tmp_path / "prices.csv"
    csv_file.write_text(
        "Nom Culture,Marché,Prix (XOF/kg)\nMaïs,Cotonou,350.5\nRiz,Parakou,420.0\n",
        encoding="utf-8",
    )

    df_str = read_csv(str(csv_file))
    df_path = read_csv(csv_file)
    df_pathlike = read_csv(_CustomPath(csv_file))

    for df in (df_str, df_path, df_pathlike):
        assert isinstance(df, pd.DataFrame)
        assert list(df.columns) == ["Nom Culture", "Marché", "Prix (XOF/kg)"]
        assert isinstance(df.index, pd.RangeIndex)
        assert list(df.index) == [0, 1]
        assert df["Nom Culture"].tolist() == ["Maïs", "Riz"]
        assert df["Prix (XOF/kg)"].tolist() == pytest.approx([350.5, 420.0])


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-01")
@pytest.mark.requirement("CC-02")
def test_read_csv_preserves_empty_whitespace_and_sentinels(tmp_path: Path) -> None:
    """Empty strings, whitespace, and sentinel values are not silently turned into NA."""
    csv_file = tmp_path / "sentinels.csv"
    csv_file.write_text(
        'empty,spaces,neg,na_str,unk\n"","   ",-999,N/A,unknown\n',
        encoding="utf-8",
    )

    df = read_csv(csv_file)
    assert df.loc[0, "empty"] == ""
    assert df.loc[0, "spaces"] == "   "
    assert df.loc[0, "neg"] == -999
    assert df.loc[0, "na_str"] == "N/A"
    assert df.loc[0, "unk"] == "unknown"


# ---------------------------------------------------------------------------
# FR-IO-02 & FR-IO-06: Encoding auto-detection and explicit codecs
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-02")
@pytest.mark.parametrize(
    ("file_encoding", "text"),
    [
        ("utf-8", "crop,market,price\nMaïs,Cotonou,350\n"),
        ("utf-8-sig", "crop,market,price\nMaïs,Cotonou,350\n"),
        ("latin-1", "crop,market,price\nMaïs,Bohicon,350\n"),
        ("cp1252", "crop,market,note\nMaïs,Cotonou,350€\n"),
    ],
)
def test_read_csv_auto_detects_encodings(
    tmp_path: Path,
    file_encoding: str,
    text: str,
) -> None:
    """encoding='auto' deterministically decodes UTF-8, UTF-8-SIG, Latin-1, and CP1252."""
    csv_file = tmp_path / f"sample_{file_encoding}.csv"
    csv_file.write_bytes(text.encode(file_encoding))

    df = read_csv(csv_file, encoding="auto")

    assert list(df.columns) == ["crop", "market", "note" if "€" in text else "price"]
    assert not df.columns[0].startswith("\ufeff")
    assert df.loc[0, "crop"] == "Maïs"
    if "€" in text:
        assert df.loc[0, "note"] == "350€"


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-02")
def test_read_csv_auto_detects_latin1_with_cp1252_unassigned_byte(
    tmp_path: Path,
) -> None:
    """Bytes unassigned in CP1252 (0x81) deterministically fall back to latin-1."""
    csv_file = tmp_path / "latin1_c1.csv"
    raw = b"crop,tag\nmaize,a\x81b\n"
    csv_file.write_bytes(raw)

    df = read_csv(csv_file, encoding="auto")
    assert df.loc[0, "tag"] == "a\x81b"


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-02")
def test_read_csv_auto_utf8_split_multibyte_across_sample_boundary(
    tmp_path: Path,
) -> None:
    """A multibyte UTF-8 character straddling the 64 KiB sample boundary stays UTF-8."""
    csv_file = tmp_path / "large_utf8.csv"
    header = "id,label\n"
    # Pad so a 2-byte UTF-8 'é' (0xC3 0xA9) starts at byte 65535.
    prefix = header + "1," + ("a" * (65535 - len(header) - 2))
    content = prefix + "é\n2,Maïs\n"
    csv_file.write_bytes(content.encode("utf-8"))

    df = read_csv(csv_file, encoding="auto")
    assert len(df) == 2
    assert str(df.loc[0, "label"]).endswith("é")
    assert df.loc[1, "label"] == "Maïs"


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-06")
@pytest.mark.requirement("CC-03")
def test_read_csv_rejects_unknown_encoding(tmp_path: Path) -> None:
    """Unknown explicit encoding raises ValidationError naming 'encoding'."""
    csv_file = tmp_path / "valid.csv"
    csv_file.write_text("a,b\n1,2\n", encoding="utf-8")

    with pytest.raises(ValidationError) as exc_info:
        read_csv(csv_file, encoding="inconnu_codec_xyz")

    assert exc_info.value.argument == "encoding"
    assert "encoding" in str(exc_info.value)


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-06")
def test_read_csv_explicit_encoding_decode_failure_raises_data_error(
    tmp_path: Path,
) -> None:
    """Explicit known codec that fails to decode bytes raises DataError without fallback."""
    csv_file = tmp_path / "latin1.csv"
    csv_file.write_bytes("crop,city\nMaïs,Bohicon\n".encode("latin-1"))

    with pytest.raises(DataError) as exc_info:
        read_csv(csv_file, encoding="utf-8")

    assert isinstance(exc_info.value.__cause__, UnicodeDecodeError)


# ---------------------------------------------------------------------------
# FR-IO-03: Separator detection and explicit delimiters
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-03")
@pytest.mark.parametrize("delimiter", [",", ";", "\t", "|"])
def test_read_csv_auto_detects_four_candidate_separators(
    tmp_path: Path,
    delimiter: str,
) -> None:
    """sep='auto' detects comma, semicolon, tab, and pipe delimiters."""
    csv_file = tmp_path / "delim.csv"
    lines = [
        delimiter.join(["crop", "market", "price"]),
        delimiter.join(["maize", "Cotonou", "350"]),
        delimiter.join(["rice", "Parakou", "420"]),
    ]
    csv_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    df = read_csv(csv_file, sep="auto")
    assert list(df.columns) == ["crop", "market", "price"]
    assert len(df) == 2


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-03")
def test_read_csv_auto_separator_ignores_delimiters_in_quoted_fields(
    tmp_path: Path,
) -> None:
    """Delimiters inside quoted values do not confuse separator auto-detection."""
    csv_file = tmp_path / "quoted.csv"
    csv_file.write_text(
        'crop,note\n"maize","grade;A;top"\n"rice","grade;B;""prime"""\n',
        encoding="utf-8",
    )

    df = read_csv(csv_file, sep="auto")
    assert list(df.columns) == ["crop", "note"]
    assert df.loc[0, "note"] == "grade;A;top"
    assert df.loc[1, "note"] == 'grade;B;"prime"'


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-03")
def test_read_csv_auto_separator_single_column_file(tmp_path: Path) -> None:
    """Single-column CSV files parse cleanly without raising ambiguity."""
    csv_file = tmp_path / "single_col.csv"
    csv_file.write_text("crop\nmaize\nrice\n", encoding="utf-8")

    df = read_csv(csv_file, sep="auto")
    assert list(df.columns) == ["crop"]
    assert df["crop"].tolist() == ["maize", "rice"]


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-03")
def test_read_csv_auto_separator_ambiguous_tie_raises_data_error(
    tmp_path: Path,
) -> None:
    """When two delimiters tie with equal consistent column counts, DataError is raised."""
    csv_file = tmp_path / "ambiguous_sep.csv"
    csv_file.write_text("a,b;c\n1,2;3\n4,5;6\n", encoding="utf-8")

    with pytest.raises(DataError, match="Ambiguous CSV separator"):
        read_csv(csv_file, sep="auto")


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-03")
@pytest.mark.requirement("CC-03")
def test_read_csv_explicit_non_auto_separator_and_invalid_sep(tmp_path: Path) -> None:
    """Explicit single-char separators outside the auto list work; invalid sep fails."""
    csv_file = tmp_path / "colon.csv"
    csv_file.write_text("crop:qty\nmaize:10\n", encoding="utf-8")

    df = read_csv(csv_file, sep=":")
    assert list(df.columns) == ["crop", "qty"]
    assert df.loc[0, "qty"] == 10

    for bad_sep in ("", "::", "\n", "\r"):
        with pytest.raises(ValidationError) as exc_info:
            read_csv(csv_file, sep=bad_sep)
        assert exc_info.value.argument == "sep"


# ---------------------------------------------------------------------------
# FR-IO-04: Decimal separator handling
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-04")
def test_read_csv_decimal_comma_and_dot_produce_floats(tmp_path: Path) -> None:
    """Both '3,14' and '3.14' parse into float columns regardless of semicolon sep."""
    comma_file = tmp_path / "comma_dec.csv"
    comma_file.write_text("crop;val;neg\nmaize;3,14;-12,5\n", encoding="utf-8")

    dot_semi_file = tmp_path / "dot_semi.csv"
    dot_semi_file.write_text("crop;val;neg\nmaize;3.14;-12.5\n", encoding="utf-8")

    df_comma = read_csv(comma_file)
    df_dot_semi = read_csv(dot_semi_file)

    assert pd.api.types.is_float_dtype(df_comma["val"])
    assert df_comma.loc[0, "val"] == pytest.approx(3.14)
    assert df_comma.loc[0, "neg"] == pytest.approx(-12.5)

    # Semicolon column separator does NOT force comma decimal when dot decimals exist.
    assert pd.api.types.is_float_dtype(df_dot_semi["val"])
    assert df_dot_semi.loc[0, "val"] == pytest.approx(3.14)
    assert df_dot_semi.loc[0, "neg"] == pytest.approx(-12.5)


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-04")
def test_read_csv_mixed_decimals_in_auto_mode_raises_data_error(tmp_path: Path) -> None:
    """Mixed '.' and ',' decimal numbers raise DataError in decimal='auto' mode."""
    csv_file = tmp_path / "mixed_dec.csv"
    csv_file.write_text("crop;a;b\nmaize;3,14;2.71\n", encoding="utf-8")

    with pytest.raises(DataError, match="Ambiguous decimal separator"):
        read_csv(csv_file, decimal="auto")

    # Explicit decimal overrides auto-detection without failing.
    df_explicit = read_csv(csv_file, decimal=",")
    assert df_explicit.loc[0, "a"] == pytest.approx(3.14)
    assert df_explicit.loc[0, "b"] == "2.71"


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-04")
@pytest.mark.requirement("CC-03")
def test_read_csv_invalid_or_conflicting_decimal_raises_validation_error(
    tmp_path: Path,
) -> None:
    """Unsupported decimal value or sep=',' + decimal=',' raises ValidationError."""
    csv_file = tmp_path / "comma_sep.csv"
    csv_file.write_text("a,b\n1,2\n", encoding="utf-8")

    with pytest.raises(ValidationError) as exc_info:
        read_csv(csv_file, decimal=";")  # type: ignore[arg-type]
    assert exc_info.value.argument == "decimal"

    with pytest.raises(ValidationError) as conflict_explicit:
        read_csv(csv_file, sep=",", decimal=",")
    assert conflict_explicit.value.argument == "decimal"

    with pytest.raises(ValidationError) as conflict_auto_sep:
        read_csv(csv_file, sep="auto", decimal=",")
    assert conflict_auto_sep.value.argument == "decimal"


# ---------------------------------------------------------------------------
# FR-IO-07: nrows and skip_rows
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-07")
def test_read_csv_nrows_and_skip_rows_combinations(tmp_path: Path) -> None:
    """skip_rows skips physical preamble lines; nrows limits data rows after header."""
    csv_file = tmp_path / "preamble.csv"
    csv_file.write_text(
        "# Metadata report: 2026\n"
        "# Source: Field survey\n"
        "crop;price\n"
        "maize;100,5\n"
        "rice;200,5\n"
        "sorghum;300,5\n",
        encoding="utf-8",
    )

    df_all = read_csv(csv_file, skip_rows=2)
    assert list(df_all.columns) == ["crop", "price"]
    assert df_all["crop"].tolist() == ["maize", "rice", "sorghum"]
    assert df_all["price"].tolist() == pytest.approx([100.5, 200.5, 300.5])

    df_two = read_csv(csv_file, skip_rows=2, nrows=2)
    assert df_two["crop"].tolist() == ["maize", "rice"]

    df_zero = read_csv(csv_file, skip_rows=2, nrows=0)
    assert list(df_zero.columns) == ["crop", "price"]
    assert len(df_zero) == 0
    assert isinstance(df_zero.index, pd.RangeIndex)


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-07")
@pytest.mark.requirement("CC-03")
@pytest.mark.parametrize("bad_value", [-1, True, False, 1.5, "2"])
def test_read_csv_invalid_nrows_and_skip_rows_raise_validation_error(
    tmp_path: Path,
    bad_value: object,
) -> None:
    """Negative, boolean, or non-integer nrows/skip_rows raise ValidationError."""
    csv_file = tmp_path / "simple.csv"
    csv_file.write_text("a,b\n1,2\n", encoding="utf-8")

    with pytest.raises(ValidationError) as err_nrows:
        read_csv(csv_file, nrows=bad_value)  # type: ignore[arg-type]
    assert err_nrows.value.argument == "nrows"

    with pytest.raises(ValidationError) as err_skip:
        read_csv(csv_file, skip_rows=bad_value)  # type: ignore[arg-type]
    assert err_skip.value.argument == "skip_rows"


# ---------------------------------------------------------------------------
# FR-IO-05 & error taxonomy (missing, directory, empty, header-only, malformed)
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-05")
@pytest.mark.requirement("CC-01")
def test_read_csv_missing_file_and_directory_raise_source_unavailable(
    tmp_path: Path,
) -> None:
    """Missing files and directory paths raise SourceUnavailableError with source."""
    missing = tmp_path / "does_not_exist.csv"
    with pytest.raises(SourceUnavailableError) as err_missing:
        read_csv(missing)
    assert err_missing.value.source == str(missing)

    with pytest.raises(SourceUnavailableError) as err_dir:
        read_csv(tmp_path)
    assert err_dir.value.source == str(tmp_path)


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-05")
@pytest.mark.requirement("CC-01")
def test_read_csv_os_permission_error_raises_source_unavailable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """OS permission failures at open() boundary translate to SourceUnavailableError."""
    csv_file = tmp_path / "locked.csv"
    csv_file.write_text("a,b\n1,2\n", encoding="utf-8")

    def _deny_open(self: Path, *args: object, **kwargs: object) -> object:
        raise PermissionError("Permission denied")

    monkeypatch.setattr(Path, "open", _deny_open)

    with pytest.raises(SourceUnavailableError) as exc_info:
        read_csv(csv_file)
    assert exc_info.value.source == str(csv_file)
    assert isinstance(exc_info.value.__cause__, PermissionError)


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-01")
@pytest.mark.requirement("CC-03")
@pytest.mark.parametrize("bad_path", ["", "   ", 123, None])
def test_read_csv_rejects_invalid_path_input(bad_path: object) -> None:
    """Blank or non-PathLike paths raise ValidationError naming 'path'."""
    with pytest.raises(ValidationError) as exc_info:
        read_csv(bad_path)  # type: ignore[arg-type]
    assert exc_info.value.argument == "path"


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-01")
def test_read_csv_empty_whitespace_and_header_only_files(tmp_path: Path) -> None:
    """Empty and whitespace-only files raise DataError; header-only returns empty DF."""
    empty_file = tmp_path / "empty.csv"
    empty_file.write_bytes(b"")
    with pytest.raises(DataError):
        read_csv(empty_file)

    blank_file = tmp_path / "blank.csv"
    blank_file.write_text("   \n\t\n", encoding="utf-8")
    with pytest.raises(DataError):
        read_csv(blank_file)

    header_only = tmp_path / "header_only.csv"
    header_only.write_text("crop,price_xof\n", encoding="utf-8")
    df_empty = read_csv(header_only)
    assert list(df_empty.columns) == ["crop", "price_xof"]
    assert len(df_empty) == 0
    assert isinstance(df_empty.index, pd.RangeIndex)

    with pytest.raises(DataError):
        read_csv(header_only, skip_rows=5)


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-01")
@pytest.mark.parametrize(
    "malformed_content",
    [
        'a,b\n"unclosed,2\n3,4\n',
        "a,b\n1,2\n3,4,5\n",
        "a,b\n1,2,3\n4,5,6\n",
        "a,b,c\n1,2,3\n4,5\n",
    ],
)
def test_read_csv_malformed_csv_raises_data_error(
    tmp_path: Path,
    malformed_content: str,
) -> None:
    """Unclosed quotes and inconsistent column counts raise DataError without data loss."""
    bad_file = tmp_path / "malformed.csv"
    bad_file.write_text(malformed_content, encoding="utf-8")

    with pytest.raises(DataError):
        read_csv(bad_file)


# ---------------------------------------------------------------------------
# FR-IO-08 & CC-14: write_csv
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-08")
@pytest.mark.requirement("CC-14")
def test_write_csv_utf8_lf_no_bom_idempotent_and_non_mutating(
    tmp_path: Path,
) -> None:
    """write_csv writes UTF-8 without BOM, LF endings, returns resolved Path, and is idempotent."""
    original = pd.DataFrame(
        {"crop": ["Maïs", "Riz"], "price_xof": [350.5, 420.0]},
        index=["r1", "r2"],
    )
    snapshot = original.copy(deep=True)
    target = tmp_path / "nested" / "sub" / "export.csv"

    first_path = write_csv(original, target)
    first_bytes = first_path.read_bytes()

    assert first_path == target.resolve()
    assert not first_bytes.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" not in first_bytes
    assert first_bytes.decode("utf-8") == "crop,price_xof\nMaïs,350.5\nRiz,420.0\n"

    # Overwriting produces identical bytes (CC-14) and never mutates input DataFrame.
    second_path = write_csv(original, target)
    assert second_path == first_path
    assert second_path.read_bytes() == first_bytes
    pd.testing.assert_frame_equal(original, snapshot)

    # Round-trip reading returns expected values and a fresh RangeIndex.
    reloaded = read_csv(first_path)
    assert list(reloaded.columns) == ["crop", "price_xof"]
    assert list(reloaded.index) == [0, 1]
    assert reloaded["crop"].tolist() == ["Maïs", "Riz"]
    assert reloaded["price_xof"].tolist() == pytest.approx([350.5, 420.0])


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-08")
def test_write_csv_with_index_true_writes_index_as_column(tmp_path: Path) -> None:
    """index=True writes the DataFrame index as column 0; read_csv yields a RangeIndex."""
    df = pd.DataFrame({"price": [100, 200]}, index=pd.Index(["a", "b"], name="row_id"))
    target = tmp_path / "with_index.csv"

    out = write_csv(df, target, index=True)
    assert out.read_text(encoding="utf-8") == "row_id,price\na,100\nb,200\n"

    reloaded = read_csv(out)
    assert list(reloaded.columns) == ["row_id", "price"]
    assert isinstance(reloaded.index, pd.RangeIndex)
    assert reloaded["row_id"].tolist() == ["a", "b"]


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-08")
@pytest.mark.requirement("CC-03")
def test_write_csv_validation_and_create_parents_false(tmp_path: Path) -> None:
    """write_csv prevalidates arguments and respects create_parents=False."""
    df = pd.DataFrame({"a": [1]})

    with pytest.raises(ValidationError) as err_data:
        write_csv([{"a": 1}], tmp_path / "out.csv")  # type: ignore[arg-type]
    assert err_data.value.argument == "data"
    assert not (tmp_path / "out.csv").exists()

    with pytest.raises(ValidationError) as err_path:
        write_csv(df, "   ")
    assert err_path.value.argument == "path"

    with pytest.raises(ValidationError) as err_index:
        write_csv(df, tmp_path / "out.csv", index="yes")  # type: ignore[arg-type]
    assert err_index.value.argument == "index"

    with pytest.raises(ValidationError) as err_parents:
        write_csv(df, tmp_path / "out.csv", create_parents=1)  # type: ignore[arg-type]
    assert err_parents.value.argument == "create_parents"

    missing_parent = tmp_path / "absent_dir" / "out.csv"
    with pytest.raises(SourceUnavailableError) as err_missing_dir:
        write_csv(df, missing_parent, create_parents=False)
    assert err_missing_dir.value.source == str(missing_parent)
    assert not missing_parent.parent.exists()

    with pytest.raises(SourceUnavailableError) as err_dir_target:
        write_csv(df, tmp_path)
    assert err_dir_target.value.source == str(tmp_path)


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-08")
def test_write_csv_os_error_raises_source_unavailable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """OS failures during write translate to SourceUnavailableError with __cause__."""
    df = pd.DataFrame({"a": [1]})
    target = tmp_path / "readonly.csv"

    def _deny_open(self: Path, *args: object, **kwargs: object) -> object:
        raise PermissionError("Read-only filesystem")

    monkeypatch.setattr(Path, "open", _deny_open)

    with pytest.raises(SourceUnavailableError) as exc_info:
        write_csv(df, target)
    assert exc_info.value.source == str(target)
    assert isinstance(exc_info.value.__cause__, PermissionError)


# ---------------------------------------------------------------------------
# Exact header preservation (dataframe-contracts.md §2.1)
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-01")
@pytest.mark.requirement("CC-11")
def test_read_csv_preserves_duplicate_empty_and_raw_headers(tmp_path: Path) -> None:
    """Duplicate, empty, spaced, quoted, skip_rows, and UTF-8-SIG headers are exact."""
    dup_file = tmp_path / "dup_headers.csv"
    dup_file.write_text("a,a,b\n1,2,3\n", encoding="utf-8")
    df_dup = read_csv(dup_file)
    assert list(df_dup.columns) == ["a", "a", "b"]
    assert df_dup.iloc[0].tolist() == [1, 2, 3]

    empty_hdr = tmp_path / "empty_headers.csv"
    empty_hdr.write_text(",b,,d\n1,2,3,4\n", encoding="utf-8")
    df_empty_hdr = read_csv(empty_hdr)
    assert list(df_empty_hdr.columns) == ["", "b", "", "d"]
    assert df_empty_hdr.iloc[0].tolist() == [1, 2, 3, 4]

    spaced = tmp_path / "spaced_headers.csv"
    spaced.write_text("Nom Culture, Prix (XOF/kg) \nMaïs,350\n", encoding="utf-8")
    df_spaced = read_csv(spaced)
    assert list(df_spaced.columns) == ["Nom Culture", " Prix (XOF/kg) "]

    quoted_hdr = tmp_path / "quoted_header.csv"
    quoted_hdr.write_text('"crop,name";price\nmaize;350\n', encoding="utf-8")
    df_quoted = read_csv(quoted_hdr)
    assert list(df_quoted.columns) == ["crop,name", "price"]

    skip_dup = tmp_path / "skip_dup.csv"
    skip_dup.write_bytes("# preamble line\na,a,, Price \n1,2,3,4\n".encode("utf-8-sig"))
    df_skip = read_csv(skip_dup, skip_rows=1)
    assert list(df_skip.columns) == ["a", "a", "", " Price "]

    bom_dup = tmp_path / "bom_dup.csv"
    bom_dup.write_bytes("a,a,\n1,2,3\n".encode("utf-8-sig"))
    df_bom = read_csv(bom_dup)
    assert list(df_bom.columns) == ["a", "a", ""]
    assert not df_bom.columns[0].startswith("\ufeff")


# ---------------------------------------------------------------------------
# Logical CSV record sampling (multiline quoted fields & bounded sample limit)
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-03")
@pytest.mark.requirement("FR-IO-04")
def test_read_csv_multiline_quoted_fields_and_embedded_blank_lines(
    tmp_path: Path,
) -> None:
    """Quoted newlines, secondary-line delimiters, and blank lines stay intact."""
    csv_file = tmp_path / "multiline.csv"
    csv_file.write_text(
        "crop;note;price\n"
        'maize;"first line\nsecond,line;with;delims\n\nfourth line";3,14\n'
        'rice;"simple\nnote";2,50\n',
        encoding="utf-8",
    )

    df = read_csv(csv_file)
    assert list(df.columns) == ["crop", "note", "price"]
    assert len(df) == 2
    assert df.loc[0, "note"] == "first line\nsecond,line;with;delims\n\nfourth line"
    assert df.loc[1, "note"] == "simple\nnote"
    assert df["price"].tolist() == pytest.approx([3.14, 2.50])


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-03")
@pytest.mark.requirement("FR-IO-04")
def test_read_csv_samples_logical_records_past_50_physical_lines(
    tmp_path: Path,
) -> None:
    """Logical record cap (50) spans >50 physical lines caused by multiline cells."""
    lines = ["crop;note;price\n"]
    # 12 logical records x 6 physical lines = 72 physical lines (> 50 physical lines).
    # Only the 12th logical record contains a comma decimal.
    for idx in range(11):
        lines.append(f'crop_{idx};"l1\nl2\nl3\nl4\nl5\nl6";{idx + 1}\n')
    lines.append('crop_11;"a\nb\nc\nd\ne\nf";12,75\n')

    csv_file = tmp_path / "many_physical_lines.csv"
    csv_file.write_text("".join(lines), encoding="utf-8")

    df = read_csv(csv_file)
    assert list(df.columns) == ["crop", "note", "price"]
    assert len(df) == 12
    assert pd.api.types.is_float_dtype(df["price"])
    assert df.loc[11, "price"] == pytest.approx(12.75)
    assert df.loc[0, "note"] == "l1\nl2\nl3\nl4\nl5\nl6"


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-03")
@pytest.mark.requirement("FR-IO-04")
def test_read_csv_bounded_sample_truncation_is_deterministic(tmp_path: Path) -> None:
    """Records straddling or exceeding bounded sample limits behave deterministically."""
    # Case A: Quoted multiline record straddling the 64 KiB soft limit (< 128 KiB)
    # completes cleanly within the bounded extension window.
    soft_payload = ("line_data\n" * 7_000).strip()  # ~70 KiB (> 64 KiB, < 128 KiB)
    soft_file = tmp_path / "soft_boundary.csv"
    soft_file.write_text(
        f'crop;note;price\nmaize;"{soft_payload}";4,25\n',
        encoding="utf-8",
    )
    df_soft = read_csv(soft_file)
    assert list(df_soft.columns) == ["crop", "note", "price"]
    assert df_soft.loc[0, "note"] == soft_payload
    assert df_soft.loc[0, "price"] == pytest.approx(4.25)

    # Case B: Header + first complete record fit before a >128 KiB record (two 70 KiB cells).
    part_a = "x" * 70_000
    part_b = "y" * 70_000
    with_prefix = tmp_path / "huge_second_row.csv"
    with_prefix.write_text(
        f'crop;col_a;col_b;price\nmaize;s1;s2;1,50\nrice;"{part_a}";"{part_b}";2,50\n',
        encoding="utf-8",
    )
    df_prefix = read_csv(with_prefix)
    assert list(df_prefix.columns) == ["crop", "col_a", "col_b", "price"]
    assert len(df_prefix) == 2
    assert df_prefix.loc[1, "col_a"] == part_a
    assert df_prefix.loc[1, "col_b"] == part_b
    assert df_prefix["price"].tolist() == pytest.approx([1.50, 2.50])

    # Case C: First record itself exceeds the 128 KiB hard cap -> deterministic DataError.
    huge_header = tmp_path / "huge_first_record.csv"
    huge_header.write_text(
        f'"{part_a}","{part_b}",price\nv1,v2,3.14\n',
        encoding="utf-8",
    )
    with pytest.raises(DataError, match="sample limit exceeded"):
        read_csv(huge_header)

    # Supplying explicit sep and decimal bypasses auto-detection sampling cleanly.
    df_explicit = read_csv(huge_header, sep=",", decimal=".")
    assert list(df_explicit.columns) == [part_a, part_b, "price"]
    assert df_explicit.loc[0, "price"] == pytest.approx(3.14)


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-01")
@pytest.mark.requirement("CC-11")
def test_read_csv_preserves_single_column_empty_and_whitespace_headers(
    tmp_path: Path,
) -> None:
    """Single-column quoted empty or whitespace headers are preserved verbatim."""
    empty_single = tmp_path / "single_empty_header.csv"
    empty_single.write_text('""\nvalue\n', encoding="utf-8")
    df_empty = read_csv(empty_single)
    assert list(df_empty.columns) == [""]
    assert df_empty.iloc[:, 0].tolist() == ["value"]

    space_single = tmp_path / "single_space_header.csv"
    space_single.write_text('"   "\nvalue\n', encoding="utf-8")
    df_space = read_csv(space_single)
    assert list(df_space.columns) == ["   "]
    assert df_space.iloc[:, 0].tolist() == ["value"]

    unquoted_space = tmp_path / "single_unquoted_space_header.csv"
    unquoted_space.write_text("   \nvalue\n", encoding="utf-8")
    df_unquoted_space = read_csv(unquoted_space)
    assert list(df_unquoted_space.columns) == ["   "]
    assert df_unquoted_space.iloc[:, 0].tolist() == ["value"]

    df_unquoted_space_zero = read_csv(unquoted_space, nrows=0)
    assert list(df_unquoted_space_zero.columns) == ["   "]
    assert len(df_unquoted_space_zero) == 0

    # nrows=1 over a whitespace data row followed by non-whitespace data must not fail.
    ws_row_then_val = tmp_path / "ws_header_ws_row_then_val.csv"
    ws_row_then_val.write_text("   \n   \nvalue\n", encoding="utf-8")
    df_ws_one = read_csv(ws_row_then_val, nrows=1)
    assert list(df_ws_one.columns) == ["   "]
    assert df_ws_one.iloc[:, 0].tolist() == ["   "]

    df_ws_all = read_csv(ws_row_then_val)
    assert list(df_ws_all.columns) == ["   "]
    assert df_ws_all.iloc[:, 0].tolist() == ["   ", "value"]

    # Whitespace-only files remain DataError even with explicit sep/decimal.
    ws_only = tmp_path / "whitespace_only_explicit.csv"
    ws_only.write_text("   \n\t\n", encoding="utf-8")
    with pytest.raises(DataError):
        read_csv(ws_only, sep=",", decimal=".")
    with pytest.raises(DataError):
        read_csv(ws_only, sep=",", decimal=".", nrows=0)


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-03")
@pytest.mark.requirement("FR-IO-01")
def test_read_csv_handles_midfield_unquoted_quotes_and_escaped_quotes(
    tmp_path: Path,
) -> None:
    """Sampling matches csv.reader rules for unquoted mid-field quotes and escapes."""
    unquoted = tmp_path / "unquoted_midfield_quote.csv"
    unquoted.write_text('a,b\nab"cd,1\nx,y\n', encoding="utf-8")
    df_unquoted = read_csv(unquoted)
    assert list(df_unquoted.columns) == ["a", "b"]
    assert df_unquoted["a"].tolist() == ['ab"cd', "x"]
    assert df_unquoted["b"].tolist() == ["1", "y"]

    escaped = tmp_path / "escaped_quotes.csv"
    escaped.write_text('a,b\n"ab""cd",1\n"e""f",2\n', encoding="utf-8")
    df_escaped = read_csv(escaped)
    assert list(df_escaped.columns) == ["a", "b"]
    assert df_escaped["a"].tolist() == ['ab"cd', 'e"f']
    assert df_escaped["b"].tolist() == [1, 2]
