"""Unit tests for ``kadi.io.excel`` (FR-IO-10 to FR-IO-15)."""

from __future__ import annotations

import inspect
import struct
import sys
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

import kadi.io
from kadi.errors import (
    ConfigurationError,
    DataError,
    SourceUnavailableError,
    ValidationError,
)
from kadi.io import list_sheets, read_excel, write_excel


class _CustomPath:
    """Minimal ``os.PathLike[str]`` wrapper for PathInput contract tests."""

    def __init__(self, target: Path) -> None:
        self._target = target

    def __fspath__(self) -> str:
        return str(self._target)


class _BiffErrorCell:
    """Sentinel representing a BIFF5 ``BOOLERR`` Excel error cell code."""

    def __init__(self, code: int) -> None:
        self.code = code


def _biff_record(opcode: int, payload: bytes) -> bytes:
    """Encode a single BIFF5 binary record."""
    return struct.pack("<HH", opcode, len(payload)) + payload


def _build_biff5_sheet(rows: list[list[object]]) -> bytes:
    """Encode a BIFF5 worksheet substream readable by ``xlrd``."""
    out = bytearray()
    out += _biff_record(0x0809, struct.pack("<HHHH", 0x0500, 0x0010, 0, 0))
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            if val is None:
                out += _biff_record(0x0201, struct.pack("<HHH", r, c, 0))
            elif isinstance(val, _BiffErrorCell):
                out += _biff_record(0x0205, struct.pack("<HHHBB", r, c, 0, val.code, 1))
            elif isinstance(val, bool):
                out += _biff_record(0x0205, struct.pack("<HHHBB", r, c, 0, int(val), 0))
            elif isinstance(val, (int, float)):
                out += _biff_record(0x0203, struct.pack("<HHHd", r, c, 0, float(val)))
            elif isinstance(val, str):
                raw = val.encode("latin-1")
                out += _biff_record(
                    0x0204, struct.pack("<HHHH", r, c, 0, len(raw)) + raw
                )
    out += _biff_record(0x000A, b"")
    return bytes(out)


def _build_minimal_xls(sheets: list[tuple[str, list[list[object]]]]) -> bytes:
    """Build a valid multi-sheet BIFF5 ``.xls`` workbook in pure Python."""
    sheet_streams = [_build_biff5_sheet(rows) for _, rows in sheets]
    bof = _biff_record(0x0809, struct.pack("<HHHH", 0x0500, 0x0005, 0, 0))
    codepage = _biff_record(0x0042, struct.pack("<H", 1252))
    eof = _biff_record(0x000A, b"")
    bs_placeholders = b"".join(
        _biff_record(
            0x0085,
            struct.pack("<IBBB", 0, 0, 0, len(name.encode("latin-1")))
            + name.encode("latin-1"),
        )
        for name, _ in sheets
    )
    offset = len(bof) + len(codepage) + len(bs_placeholders) + len(eof)
    boundsheets = bytearray()
    for (name, _), stream in zip(sheets, sheet_streams, strict=True):
        raw_name = name.encode("latin-1")
        boundsheets += _biff_record(
            0x0085,
            struct.pack("<IBBB", offset, 0, 0, len(raw_name)) + raw_name,
        )
        offset += len(stream)
    return bof + codepage + bytes(boundsheets) + eof + b"".join(sheet_streams)


# ---------------------------------------------------------------------------
# Public API surface & signatures
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("CC-11")
def test_excel_public_exports_and_explicit_signatures() -> None:
    """kadi.io exports the three Excel v2 functions with zero **kwargs."""
    for name in ("list_sheets", "read_excel", "write_excel"):
        assert name in kadi.io.__all__
    assert not hasattr(kadi.io, "ExcelSource")
    assert not hasattr(kadi.io, "read_netcdf")

    for fn in (list_sheets, read_excel, write_excel):
        sig = inspect.signature(fn)
        for param in sig.parameters.values():
            assert param.kind != inspect.Parameter.VAR_KEYWORD


# ---------------------------------------------------------------------------
# FR-IO-11: list_sheets
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-11")
@pytest.mark.requirement("FR-IO-10")
def test_list_sheets_xlsx_preserves_workbook_order(tmp_path: Path) -> None:
    """list_sheets returns a tuple of worksheet names in exact workbook order."""
    xlsx_path = tmp_path / "multi.xlsx"
    wb = openpyxl.Workbook()
    ws1 = wb.active
    assert ws1 is not None
    ws1.title = "Janvier"
    wb.create_sheet("Fevrier")
    wb.create_sheet("Mars")
    wb.save(xlsx_path)
    wb.close()

    for inp in (str(xlsx_path), xlsx_path, _CustomPath(xlsx_path)):
        sheets = list_sheets(inp)
        assert isinstance(sheets, tuple)
        assert sheets == ("Janvier", "Fevrier", "Mars")


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-11")
@pytest.mark.requirement("CC-01")
@pytest.mark.requirement("CC-03")
def test_list_sheets_errors_for_missing_corrupted_and_invalid_path(
    tmp_path: Path,
) -> None:
    """list_sheets translates missing, directory, invalid extension, and corrupt files."""
    with pytest.raises(ValidationError) as err_blank:
        list_sheets("   ")
    assert err_blank.value.argument == "path"

    with pytest.raises(ValidationError) as err_ext:
        list_sheets(tmp_path / "data.csv")
    assert err_ext.value.argument == "path"

    missing = tmp_path / "missing.xlsx"
    with pytest.raises(SourceUnavailableError) as err_missing:
        list_sheets(missing)
    assert err_missing.value.source == str(missing)

    dir_xlsx = tmp_path / "folder.xlsx"
    dir_xlsx.mkdir()
    with pytest.raises(SourceUnavailableError) as err_dir:
        list_sheets(dir_xlsx)
    assert err_dir.value.source == str(dir_xlsx)

    corrupt = tmp_path / "corrupt.xlsx"
    corrupt.write_bytes(b"not a valid zip or xlsx workbook")
    with pytest.raises(DataError):
        list_sheets(corrupt)


# ---------------------------------------------------------------------------
# FR-IO-12: Sheet selection & parameter validation
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-12")
@pytest.mark.use_case("UC-1")
@pytest.mark.parametrize("selector", [0, 1, "First", "Second"])
def test_read_excel_selects_sheet_by_name_or_index(
    tmp_path: Path,
    selector: str | int,
) -> None:
    """read_excel loads the requested sheet by name or 0-based index."""
    xlsx_path = tmp_path / "sheets.xlsx"
    wb = openpyxl.Workbook()
    ws1 = wb.active
    assert ws1 is not None
    ws1.title = "First"
    ws1.append(["crop", "price"])
    ws1.append(["maize", 350])
    ws2 = wb.create_sheet("Second")
    ws2.append(["market", "qty"])
    ws2.append(["Cotonou", 42])
    wb.save(xlsx_path)
    wb.close()

    df = read_excel(xlsx_path, sheet=selector)
    assert isinstance(df.index, pd.RangeIndex)
    if selector in (0, "First"):
        assert list(df.columns) == ["crop", "price"]
        assert df.loc[0, "crop"] == "maize"
    else:
        assert list(df.columns) == ["market", "qty"]
        assert df.loc[0, "market"] == "Cotonou"


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-12")
@pytest.mark.requirement("CC-03")
@pytest.mark.parametrize("bad_sheet", [True, False, -1, 5, "", "   ", "Unknown", 1.5])
def test_read_excel_rejects_invalid_sheet_selector(
    tmp_path: Path,
    bad_sheet: object,
) -> None:
    """Invalid, out-of-range, unknown, or boolean sheet selectors raise ValidationError."""
    xlsx_path = tmp_path / "one.xlsx"
    write_excel(pd.DataFrame({"a": [1]}), xlsx_path, sheet="Data")

    with pytest.raises(ValidationError) as exc_info:
        read_excel(xlsx_path, sheet=bad_sheet)  # type: ignore[arg-type]
    assert exc_info.value.argument == "sheet"


# ---------------------------------------------------------------------------
# FR-IO-13: header="auto" & explicit header
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-13")
@pytest.mark.use_case("UC-1")
def test_read_excel_auto_header_is_independent_per_sheet(tmp_path: Path) -> None:
    """header='auto' detects different header offsets independently per sheet."""
    xlsx_path = tmp_path / "offset_headers.xlsx"
    wb = openpyxl.Workbook()
    ws1 = wb.active
    assert ws1 is not None
    ws1.title = "Early"
    ws1.append(["crop", "price"])
    ws1.append(["maize", 300])

    ws2 = wb.create_sheet("Shifted")
    ws2.append(["Survey Report 2026"])
    ws2.append([None, None, None])
    ws2.append(["market", "crop", "price_xof"])
    ws2.append(["Parakou", "rice", 450])
    wb.save(xlsx_path)
    wb.close()

    df1 = read_excel(xlsx_path, sheet="Early", header="auto")
    df2 = read_excel(xlsx_path, sheet="Shifted", header="auto")

    assert list(df1.columns) == ["crop", "price"]
    assert df1.loc[0, "crop"] == "maize"
    assert list(df2.columns) == ["market", "crop", "price_xof"]
    assert len(df2) == 1
    assert df2.loc[0, "market"] == "Parakou"


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-13")
def test_read_excel_auto_header_respects_15_row_limit_and_tie_break(
    tmp_path: Path,
) -> None:
    """Scan stops at 15 rows and breaks ties deterministically in favor of first row."""
    xlsx_path = tmp_path / "scan_rules.xlsx"
    wb = openpyxl.Workbook()

    # Sheet 1: Tie between row 2 (index 1) and row 3 (index 2) -> pick index 1.
    ws_tie = wb.active
    assert ws_tie is not None
    ws_tie.title = "Tie"
    ws_tie.append(["Banner"])
    ws_tie.append(["col_a", "col_b"])
    ws_tie.append(["first_data_a", "first_data_b"])
    ws_tie.append(["second_a", "second_b"])

    # Sheet 2: Wider row at row 16 (index 15) must NOT override row 1 (index 0).
    ws_limit = wb.create_sheet("Limit15")
    ws_limit.append(["h1", "h2"])
    for i in range(14):
        ws_limit.append([f"v{i}", i])
    # Row 16 (0-based index 15) has 4 non-empty cells, outside the 15-row window.
    ws_limit.append(["x1", "x2", "x3", "x4"])

    # Sheet 3: First 15 rows are completely empty, data starts on row 16 -> DataError.
    ws_empty_window = wb.create_sheet("EmptyWindow")
    ws_empty_window.cell(16, 1, "late_h1")
    ws_empty_window.cell(16, 2, "late_h2")

    # Sheet 4: Completely empty sheet -> DataError.
    wb.create_sheet("CompletelyEmpty")

    wb.save(xlsx_path)
    wb.close()

    df_tie = read_excel(xlsx_path, sheet="Tie", header="auto")
    assert list(df_tie.columns) == ["col_a", "col_b"]
    assert df_tie["col_a"].tolist() == ["first_data_a", "second_a"]

    df_limit = read_excel(xlsx_path, sheet="Limit15", header="auto")
    assert list(df_limit.columns)[:2] == ["h1", "h2"]
    assert len(df_limit) == 15

    with pytest.raises(DataError):
        read_excel(xlsx_path, sheet="EmptyWindow", header="auto")

    with pytest.raises(DataError):
        read_excel(xlsx_path, sheet="CompletelyEmpty", header="auto")


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-13")
@pytest.mark.requirement("CC-11")
def test_read_excel_distinguishes_empty_cells_from_explicit_empty_and_space_strings(
    tmp_path: Path,
) -> None:
    """Truly empty cells are excluded from score; explicit '' and '   ' count as non-empty."""
    xlsx_path = tmp_path / "empty_vs_str.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    # Row 1: 2 non-empty cells + 2 truly empty cells (score = 2).
    ws.cell(1, 1, "title")
    ws.cell(1, 2, "subtitle")
    ws.cell(1, 3, None)
    ws.cell(1, 4, None)
    # Row 2: explicit "" (inlineStr), "   ", "a", "a" -> all 4 non-empty (score = 4).
    ws.cell(2, 1, "")
    ws.cell(2, 2, "   ")
    ws.cell(2, 3, "a")
    ws.cell(2, 4, "a")
    # Row 3: data preserving "", "   ", None (truly empty), "N/A".
    ws.cell(3, 1, "")
    ws.cell(3, 2, "   ")
    ws.cell(3, 3, None)
    ws.cell(3, 4, "N/A")
    wb.save(xlsx_path)
    wb.close()

    df = read_excel(xlsx_path, header="auto")
    assert list(df.columns) == ["", "   ", "a", "a"]
    assert df.iloc[0, 0] == ""
    assert df.iloc[0, 1] == "   "
    assert pd.isna(df.iloc[0, 2])
    assert df.iloc[0, 3] == "N/A"


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-13")
@pytest.mark.requirement("CC-03")
def test_read_excel_explicit_header_valid_and_invalid(tmp_path: Path) -> None:
    """Explicit header selects the exact 0-based row and rejects bool/negative/OOB."""
    xlsx_path = tmp_path / "explicit_hdr.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["Title", "Info"])
    ws.append(["crop", "price"])
    ws.append(["maize", 250])
    wb.save(xlsx_path)
    wb.close()

    df = read_excel(xlsx_path, header=1)
    assert list(df.columns) == ["crop", "price"]
    assert df.loc[0, "crop"] == "maize"

    for bad_header in (True, False, -1, 3, 99, "manual", 1.5):
        with pytest.raises(ValidationError) as exc_info:
            read_excel(xlsx_path, header=bad_header)  # type: ignore[arg-type]
        assert exc_info.value.argument == "header"


# ---------------------------------------------------------------------------
# FR-IO-14: True .xlsx merged cells (zero global ffill)
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-14")
@pytest.mark.use_case("UC-1")
def test_read_excel_fills_only_true_xlsx_merged_ranges_without_global_ffill(
    tmp_path: Path,
) -> None:
    """Only cells inside true .xlsx merged ranges are filled; ordinary blanks stay NA."""
    xlsx_path = tmp_path / "merged.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None

    # Shifted header with merged banner on row 1 to verify coordinate alignment.
    ws.cell(1, 1, "Benin Price Bulletin")
    ws.merge_cells("A1:D1")
    ws.append(["market", "crop", "grade", "price"])
    # Rows 3..5: A3:A5 merged ("Cotonou"), B3:C3 horizontal merge ("maize").
    ws.append(["Cotonou", "maize", None, 350])
    ws.append([None, "rice", None, 420])  # C4 is ordinary empty -> MUST stay empty!
    ws.append([None, None, "A", 500])  # B5 is ordinary empty -> MUST stay empty!
    # Row 6: A6 is ordinary empty below merged A3:A5 -> MUST stay empty!
    ws.append([None, "sorghum", "B", 290])
    ws.merge_cells("A3:A5")
    ws.merge_cells("B3:C3")
    wb.save(xlsx_path)
    wb.close()

    # Default fill_merged_cols=None fills both A3:A5 and B3:C3, leaving ordinary empties untouched.
    df_all = read_excel(xlsx_path, header="auto")
    assert list(df_all.columns) == ["market", "crop", "grade", "price"]
    assert df_all["market"].iloc[:3].tolist() == ["Cotonou", "Cotonou", "Cotonou"]
    assert pd.isna(df_all.loc[3, "market"])
    assert df_all.loc[0, "grade"] == "maize"
    assert pd.isna(df_all.loc[1, "grade"])
    assert pd.isna(df_all.loc[2, "crop"])

    # Restricting to ["market"] leaves horizontal merge on "grade" untouched.
    df_only_market = read_excel(xlsx_path, header="auto", fill_merged_cols=["market"])
    assert df_only_market["market"].iloc[:3].tolist() == [
        "Cotonou",
        "Cotonou",
        "Cotonou",
    ]
    assert pd.isna(df_only_market.loc[0, "grade"])
    assert pd.isna(df_only_market.loc[3, "market"])


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-14")
@pytest.mark.requirement("CC-03")
def test_read_excel_fill_merged_cols_duplicate_and_missing_column_rules(
    tmp_path: Path,
) -> None:
    """fill_merged_cols=None handles duplicate headers; explicit list rejects absent/duplicated."""
    xlsx_path = tmp_path / "dup_merged.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["market", "market", "price"])
    ws.append(["Cotonou", "Dantokpa", 350])
    ws.append([None, None, 400])
    ws.merge_cells("A2:A3")
    ws.merge_cells("B2:B3")
    wb.save(xlsx_path)
    wb.close()

    # None operates by coordinates and preserves duplicated column names.
    df_coords = read_excel(xlsx_path, fill_merged_cols=None)
    assert list(df_coords.columns) == ["market", "market", "price"]
    assert df_coords.iloc[:, 0].tolist() == ["Cotonou", "Cotonou"]
    assert df_coords.iloc[:, 1].tolist() == ["Dantokpa", "Dantokpa"]

    # Explicit duplicated name is ambiguous -> ValidationError.
    with pytest.raises(ValidationError) as err_dup:
        read_excel(xlsx_path, fill_merged_cols=["market"])
    assert err_dup.value.argument == "fill_merged_cols"

    # Unknown column name -> ValidationError.
    with pytest.raises(ValidationError) as err_missing:
        read_excel(xlsx_path, fill_merged_cols=["nonexistent"])
    assert err_missing.value.argument == "fill_merged_cols"

    # Bare string or non-string items -> ValidationError.
    with pytest.raises(ValidationError) as err_str:
        read_excel(xlsx_path, fill_merged_cols="price")
    assert err_str.value.argument == "fill_merged_cols"

    with pytest.raises(ValidationError) as err_item:
        read_excel(xlsx_path, fill_merged_cols=[123])  # type: ignore[list-item]
    assert err_item.value.argument == "fill_merged_cols"


# ---------------------------------------------------------------------------
# FR-IO-10 & ADR-0009: .xls reading and missing xlrd optional extra
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-10")
@pytest.mark.requirement("CC-04")
def test_xls_without_xlrd_raises_configuration_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reading or listing .xls without xlrd raises ConfigurationError(key='xlrd', extra='xls')."""
    xls_path = tmp_path / "legacy.xls"
    xls_path.write_bytes(_build_minimal_xls([("Markets", [["crop"], ["maize"]])]))

    monkeypatch.setitem(sys.modules, "xlrd", None)

    with pytest.raises(ConfigurationError) as err_list:
        list_sheets(xls_path)
    assert err_list.value.key == "xlrd"
    assert err_list.value.extra == "xls"

    with pytest.raises(ConfigurationError) as err_read:
        read_excel(xls_path)
    assert err_read.value.key == "xlrd"
    assert err_read.value.extra == "xls"


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-14")
@pytest.mark.requirement("CC-03")
def test_xls_rejects_non_empty_fill_merged_cols(tmp_path: Path) -> None:
    """Passing a non-empty fill_merged_cols for .xls raises ValidationError."""
    xls_path = tmp_path / "legacy.xls"
    xls_path.write_bytes(_build_minimal_xls([("Markets", [["crop"], ["maize"]])]))

    with pytest.raises(ValidationError) as exc_info:
        read_excel(xls_path, fill_merged_cols=["crop"])
    assert exc_info.value.argument == "fill_merged_cols"


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-10")
@pytest.mark.requirement("FR-IO-11")
@pytest.mark.requirement("FR-IO-13")
def test_xls_list_and_read_with_xlrd_extra_installed(tmp_path: Path) -> None:
    """When optional xlrd is installed, list_sheets and read_excel parse .xls accurately."""
    pytest.importorskip("xlrd")

    xls_path = tmp_path / "markets.xls"
    xls_path.write_bytes(
        _build_minimal_xls(
            [
                (
                    "Markets",
                    [
                        ["crop", "price", "note"],
                        ["maize", 350.5, ""],
                        ["rice", None, "   "],
                    ],
                ),
                (
                    "Shifted",
                    [
                        ["Report Header"],
                        [None, None, None],
                        ["city", "qty", "active"],
                        ["Cotonou", 10, True],
                    ],
                ),
            ]
        )
    )

    assert list_sheets(xls_path) == ("Markets", "Shifted")

    df_markets = read_excel(xls_path, sheet="Markets")
    assert list(df_markets.columns) == ["crop", "price", "note"]
    assert df_markets["crop"].tolist() == ["maize", "rice"]
    assert df_markets.loc[0, "price"] == pytest.approx(350.5)
    assert pd.isna(df_markets.loc[1, "price"])
    assert df_markets.loc[0, "note"] == ""
    assert df_markets.loc[1, "note"] == "   "

    df_shifted = read_excel(xls_path, sheet=1, header="auto")
    assert list(df_shifted.columns) == ["city", "qty", "active"]
    assert df_shifted.loc[0, "city"] == "Cotonou"
    assert df_shifted.loc[0, "qty"] == 10
    assert bool(df_shifted.loc[0, "active"]) is True

    df_no_merge = read_excel(xls_path, sheet="Markets", fill_merged_cols=[])
    assert df_no_merge.equals(df_markets)

    # XL_CELL_ERROR cells preserve Excel error text (matching .xlsx openpyxl behavior)
    # and are never silently dropped as empty cells.
    err_xls = tmp_path / "errors.xls"
    err_xls.write_bytes(
        _build_minimal_xls(
            [
                (
                    "Errors",
                    [
                        ["crop", "ratio", "status"],
                        ["maize", _BiffErrorCell(0x07), _BiffErrorCell(0x0F)],
                    ],
                )
            ]
        )
    )
    df_errors = read_excel(err_xls)
    assert list(df_errors.columns) == ["crop", "ratio", "status"]
    assert df_errors.loc[0, "ratio"] == "#DIV/0!"
    assert df_errors.loc[0, "status"] == "#VALUE!"

    corrupt_xls = tmp_path / "corrupt.xls"
    corrupt_xls.write_bytes(b"corrupted biff payload")
    with pytest.raises(DataError):
        list_sheets(corrupt_xls)
    with pytest.raises(DataError):
        read_excel(corrupt_xls)


# ---------------------------------------------------------------------------
# FR-IO-15 & CC-14: write_excel
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-15")
@pytest.mark.requirement("CC-14")
@pytest.mark.use_case("UC-1")
@pytest.mark.use_case("UC-6")
def test_write_excel_roundtrip_index_parents_and_non_mutation(tmp_path: Path) -> None:
    """write_excel writes .xlsx cleanly, returns resolved Path, and never mutates data."""
    original = pd.DataFrame(
        [
            ["Maïs", "", "   ", 350.5],
            ["Riz", None, "N/A", 420.0],
        ],
        columns=pd.Index(["crop", "empty_or_na", "text", "price_xof"]),
        index=pd.Index(["r1", "r2"], name="row_id"),
    )
    snapshot = original.copy(deep=True)
    target = tmp_path / "nested" / "sub" / "prices.xlsx"

    written = write_excel(original, target, sheet="Bulletin", index=False)
    assert written == target.resolve()
    assert list_sheets(written) == ("Bulletin",)
    pd.testing.assert_frame_equal(original, snapshot)

    reloaded = read_excel(written, sheet="Bulletin")
    assert list(reloaded.columns) == ["crop", "empty_or_na", "text", "price_xof"]
    assert isinstance(reloaded.index, pd.RangeIndex)
    assert reloaded["crop"].tolist() == ["Maïs", "Riz"]
    assert reloaded.loc[0, "empty_or_na"] == ""
    assert pd.isna(reloaded.loc[1, "empty_or_na"])
    assert reloaded.loc[0, "text"] == "   "
    assert reloaded.loc[1, "text"] == "N/A"
    assert reloaded["price_xof"].tolist() == pytest.approx([350.5, 420.0])

    # Repeated write produces identical reloaded data (logical idempotency CC-14).
    written_again = write_excel(original, target, sheet="Bulletin", index=False)
    assert written_again == written
    reloaded_again = read_excel(written_again, sheet="Bulletin")
    pd.testing.assert_frame_equal(reloaded, reloaded_again)

    # index=True writes index as first column.
    with_idx = tmp_path / "with_index.xlsx"
    write_excel(original, with_idx, index=True)
    reloaded_idx = read_excel(with_idx)
    assert list(reloaded_idx.columns)[0] == "row_id"
    assert reloaded_idx["row_id"].tolist() == ["r1", "r2"]


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-15")
@pytest.mark.requirement("CC-03")
def test_write_excel_rejects_xls_invalid_args_and_missing_parent(
    tmp_path: Path,
) -> None:
    """write_excel enforces .xlsx-only, argument types, and create_parents=False."""
    df = pd.DataFrame({"a": [1]})

    for bad_path in (tmp_path / "old.xls", tmp_path / "data.csv", tmp_path / "noext"):
        with pytest.raises(ValidationError) as err_ext:
            write_excel(df, bad_path)
        assert err_ext.value.argument == "path"
        assert not bad_path.exists()

    with pytest.raises(ValidationError) as err_data:
        write_excel([{"a": 1}], tmp_path / "out.xlsx")  # type: ignore[arg-type]
    assert err_data.value.argument == "data"

    for bad_sheet in ("", "   ", "a" * 32, "bad:name", "bad/name", 123):
        with pytest.raises(ValidationError) as err_sheet:
            write_excel(df, tmp_path / "out.xlsx", sheet=bad_sheet)  # type: ignore[arg-type]
        assert err_sheet.value.argument == "sheet"

    with pytest.raises(ValidationError) as err_idx:
        write_excel(df, tmp_path / "out.xlsx", index="no")  # type: ignore[arg-type]
    assert err_idx.value.argument == "index"

    with pytest.raises(ValidationError) as err_parents:
        write_excel(df, tmp_path / "out.xlsx", create_parents=1)  # type: ignore[arg-type]
    assert err_parents.value.argument == "create_parents"

    missing_parent = tmp_path / "absent" / "out.xlsx"
    with pytest.raises(SourceUnavailableError) as err_missing_parent:
        write_excel(df, missing_parent, create_parents=False)
    assert err_missing_parent.value.source == str(missing_parent)
    assert not missing_parent.parent.exists()

    dir_target = tmp_path / "dir.xlsx"
    dir_target.mkdir()
    with pytest.raises(SourceUnavailableError) as err_dir:
        write_excel(df, dir_target)
    assert err_dir.value.source == str(dir_target)


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-15")
@pytest.mark.requirement("CC-01")
def test_write_excel_os_error_raises_source_unavailable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """OS errors during openpyxl.Workbook.save translate to SourceUnavailableError."""
    df = pd.DataFrame({"a": [1]})
    target = tmp_path / "locked.xlsx"

    def _deny_save(self: object, filename: object) -> None:
        raise PermissionError("Read-only filesystem")

    monkeypatch.setattr(openpyxl.Workbook, "save", _deny_save)

    with pytest.raises(SourceUnavailableError) as exc_info:
        write_excel(df, target)
    assert exc_info.value.source == str(target)
    assert isinstance(exc_info.value.__cause__, PermissionError)


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-15")
def test_write_excel_illegal_character_raises_data_error(tmp_path: Path) -> None:
    """Translate openpyxl IllegalCharacterError into public DataError."""
    illegal_exc = openpyxl.utils.exceptions.IllegalCharacterError

    bad_value_df = pd.DataFrame({"value": ["bad\x01value"]})
    with pytest.raises(DataError) as err_val:
        write_excel(bad_value_df, tmp_path / "bad_val.xlsx")
    assert isinstance(err_val.value.__cause__, illegal_exc)

    bad_header_df = pd.DataFrame({"col\x01name": [1]})
    with pytest.raises(DataError) as err_hdr:
        write_excel(bad_header_df, tmp_path / "bad_hdr.xlsx")
    assert isinstance(err_hdr.value.__cause__, illegal_exc)
