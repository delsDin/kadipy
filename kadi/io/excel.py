"""Excel reader, sheet inspector, and writer for KadiPy 2.0.0.

Provides purely functional Excel workbook inspection, reading (``.xlsx`` via
``openpyxl`` and ``.xls`` via optional ``xlrd``), and ``.xlsx`` writing
conforming to ``FR-IO-10`` through ``FR-IO-15`` and the normative contracts in
``docs/specifications/contracts/io-contracts.md``.
"""

from __future__ import annotations

import importlib
import logging
import math
import os
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

import pandas as pd

from kadi.errors import (
    ConfigurationError,
    DataError,
    SourceUnavailableError,
    ValidationError,
)

__all__ = [
    "list_sheets",
    "read_excel",
    "write_excel",
]

type PathInput = str | os.PathLike[str]
type _CellEntry = tuple[object, bool]  # (value, is_empty)
type _MergedRange = tuple[int, int, int, int]  # 0-based (r0, r1, c0, c1)

logger = logging.getLogger("kadi.io.excel")

_MAX_HEADER_SCAN_ROWS = 15
_INVALID_SHEET_CHARS: frozenset[str] = frozenset("[]:*?/\\")
_MAX_EXCEL_SHEET_NAME_LEN = 31


def _validate_path_input(path: PathInput) -> Path:
    """Validate and convert a caller-supplied path into a ``Path``."""
    if not isinstance(path, (str, os.PathLike)):
        raise ValidationError(
            "path must be a string or os.PathLike[str]",
            argument="path",
        )
    raw = os.fspath(path)
    if not isinstance(raw, str) or not raw.strip():
        raise ValidationError(
            "path must be a non-empty string path",
            argument="path",
        )
    return Path(raw)


def _validate_read_extension(file_path: Path) -> Literal[".xlsx", ".xls"]:
    """Validate that ``file_path`` has a supported Excel read extension."""
    suffix = file_path.suffix.lower()
    if suffix == ".xlsx":
        return ".xlsx"
    if suffix == ".xls":
        return ".xls"
    raise ValidationError(
        f"Unsupported Excel extension '{file_path.suffix}'; expected '.xlsx' or '.xls'",
        argument="path",
    )


def _validate_write_extension(file_path: Path) -> None:
    """Validate that ``file_path`` uses the ``.xlsx`` extension for writing."""
    if file_path.suffix.lower() != ".xlsx":
        raise ValidationError(
            f"write_excel supports only '.xlsx' files (got '{file_path.suffix}')",
            argument="path",
        )


def _validate_sheet_arg(sheet: object) -> str | int:
    """Validate the ``sheet`` selector (non-empty ``str`` or non-bool ``int >= 0``)."""
    if isinstance(sheet, bool):
        raise ValidationError(
            "sheet must be a non-empty string or non-negative integer, not bool",
            argument="sheet",
        )
    if isinstance(sheet, int):
        if sheet < 0:
            raise ValidationError(
                "sheet index must be non-negative",
                argument="sheet",
            )
        return sheet
    if isinstance(sheet, str):
        if not sheet.strip():
            raise ValidationError(
                "sheet name must be non-empty",
                argument="sheet",
            )
        return sheet
    raise ValidationError(
        "sheet must be a non-empty string or non-negative integer",
        argument="sheet",
    )


def _validate_write_sheet_name(sheet: object) -> str:
    """Validate a destination Excel worksheet name for ``write_excel``."""
    if not isinstance(sheet, str) or not sheet.strip():
        raise ValidationError(
            "sheet must be a non-empty string",
            argument="sheet",
        )
    if len(sheet) > _MAX_EXCEL_SHEET_NAME_LEN:
        raise ValidationError(
            f"sheet name exceeds Excel limit of {_MAX_EXCEL_SHEET_NAME_LEN} characters",
            argument="sheet",
        )
    if any(ch in _INVALID_SHEET_CHARS for ch in sheet):
        raise ValidationError(
            "sheet name contains characters forbidden by Excel ([]:*?/\\)",
            argument="sheet",
        )
    return sheet


def _validate_header_arg(header: object) -> int | Literal["auto"]:
    """Validate the ``header`` argument (``'auto'`` or non-bool ``int >= 0``)."""
    if header == "auto":
        return "auto"
    if isinstance(header, bool) or not isinstance(header, int) or header < 0:
        raise ValidationError(
            "header must be 'auto' or a non-negative integer",
            argument="header",
        )
    return header


def _validate_fill_merged_cols_arg(
    fill_merged_cols: object,
    *,
    suffix: Literal[".xlsx", ".xls"],
) -> tuple[str, ...] | None:
    """Validate ``fill_merged_cols`` before opening the workbook."""
    if fill_merged_cols is None:
        return None
    if isinstance(fill_merged_cols, (str, bytes)) or not isinstance(
        fill_merged_cols, Sequence
    ):
        raise ValidationError(
            "fill_merged_cols must be None or a sequence of column names",
            argument="fill_merged_cols",
        )
    cols: list[str] = []
    for item in fill_merged_cols:
        if not isinstance(item, str):
            raise ValidationError(
                "fill_merged_cols entries must be strings",
                argument="fill_merged_cols",
            )
        cols.append(item)
    validated = tuple(cols)
    if suffix == ".xls" and validated:
        raise ValidationError(
            "Merged-cell propagation is supported only for '.xlsx' files",
            argument="fill_merged_cols",
        )
    return validated


def _ensure_readable_file(file_path: Path) -> None:
    """Ensure ``file_path`` exists and is not a directory."""
    if not file_path.exists():
        raise SourceUnavailableError(
            f"Excel file not found: '{file_path}'",
            source=str(file_path),
        )
    if file_path.is_dir():
        raise SourceUnavailableError(
            f"Excel path is a directory: '{file_path}'",
            source=str(file_path),
        )


def _import_openpyxl() -> Any:
    """Lazily import ``openpyxl``."""
    try:
        return importlib.import_module("openpyxl")
    except ImportError as exc:
        raise ConfigurationError(
            "openpyxl is required to read and write '.xlsx' workbooks",
            key="openpyxl",
        ) from exc


def _import_xlrd() -> Any:
    """Lazily import optional ``xlrd`` for ``.xls`` reading (ADR-0009)."""
    try:
        return importlib.import_module("xlrd")
    except ImportError as exc:
        raise ConfigurationError(
            "Reading '.xls' files requires optional dependency 'xlrd' "
            "(install with: pip install 'kadipy[xls]')",
            key="xlrd",
            extra="xls",
        ) from exc


def _is_missing_scalar(value: object) -> bool:
    """Return ``True`` for missing scalar values per dataframe-contracts.md §2.4."""
    if value is None:
        return True
    if isinstance(value, str):
        return False
    if isinstance(value, float) and math.isnan(value):
        return True
    return value is pd.NA or value is pd.NaT


def _extract_openpyxl_cell(cell: Any) -> _CellEntry:
    """Convert an ``openpyxl`` cell into ``(value, is_empty)``.

    Explicit empty strings stored as ``inlineStr`` or shared strings (``s``)
    are returned as ``("", False)`` so they are not confused with truly empty
    Excel cells (``(None, True)``).
    """
    value: object = cell.value
    if value is None:
        if getattr(cell, "data_type", None) in ("s", "inlineStr"):
            return ("", False)
        return (None, True)
    if _is_missing_scalar(value):
        return (value, True)
    return (value, False)


def _extract_xlrd_cell(cell: Any, xlrd_mod: Any, datemode: int) -> _CellEntry:
    """Convert an ``xlrd`` cell into ``(value, is_empty)``."""
    ctype: int = cell.ctype
    if ctype in (xlrd_mod.XL_CELL_EMPTY, xlrd_mod.XL_CELL_BLANK):
        return (None, True)
    if ctype == xlrd_mod.XL_CELL_TEXT:
        return (str(cell.value), False)
    if ctype == xlrd_mod.XL_CELL_NUMBER:
        num = float(cell.value)
        return (int(num) if num.is_integer() else num, False)
    if ctype == xlrd_mod.XL_CELL_DATE:
        return (xlrd_mod.xldate_as_datetime(cell.value, datemode), False)
    if ctype == xlrd_mod.XL_CELL_BOOLEAN:
        return (bool(cell.value), False)
    if ctype == xlrd_mod.XL_CELL_ERROR:
        error_map: dict[int, str] = xlrd_mod.biffh.error_text_from_code
        error_code = int(cell.value)
        return (error_map.get(error_code, f"#ERROR({error_code})"), False)
    return (None, True)


def _resolve_sheet_name(sheet_names: tuple[str, ...], sheet: str | int) -> str:
    """Resolve a validated ``sheet`` name or 0-based index against ``sheet_names``."""
    if isinstance(sheet, int):
        if sheet >= len(sheet_names):
            raise ValidationError(
                f"Sheet index {sheet} is out of range "
                f"(workbook has {len(sheet_names)} sheets)",
                argument="sheet",
            )
        return sheet_names[sheet]
    if sheet not in sheet_names:
        raise ValidationError(
            f"Unknown sheet name '{sheet}'",
            argument="sheet",
        )
    return sheet


def _detect_header_index(
    raw_grid: list[list[_CellEntry]],
    *,
    header: int | Literal["auto"],
    sheet_name: str,
) -> int:
    """Determine the 0-based header row index from ``raw_grid``."""
    n_rows = len(raw_grid)
    if header != "auto":
        if header >= n_rows:
            raise ValidationError(
                f"Header row index {header} is out of range for sheet "
                f"'{sheet_name}' ({n_rows} rows)",
                argument="header",
            )
        return header

    scan_limit = min(n_rows, _MAX_HEADER_SCAN_ROWS)
    best_index: int | None = None
    best_count = 0
    for idx in range(scan_limit):
        non_empty = sum(1 for _, is_empty in raw_grid[idx] if not is_empty)
        if non_empty > best_count:
            best_count = non_empty
            best_index = idx

    if best_index is None:
        raise DataError(
            f"Excel sheet '{sheet_name}' contains no non-empty header row "
            f"within the first {_MAX_HEADER_SCAN_ROWS} rows"
        )
    return best_index


def _resolve_allowed_merge_columns(
    columns: list[str],
    fill_merged_cols: tuple[str, ...] | None,
    *,
    sheet_name: str,
) -> set[int] | None:
    """Resolve ``fill_merged_cols`` names into unique 0-based column indices."""
    if fill_merged_cols is None:
        return None
    allowed: set[int] = set()
    for name in fill_merged_cols:
        matches = [idx for idx, col in enumerate(columns) if col == name]
        if not matches:
            raise ValidationError(
                f"Column '{name}' in fill_merged_cols not found in sheet '{sheet_name}'",
                argument="fill_merged_cols",
            )
        if len(matches) > 1:
            raise ValidationError(
                f"Column '{name}' in fill_merged_cols is ambiguous "
                f"(matches {len(matches)} duplicated columns)",
                argument="fill_merged_cols",
            )
        allowed.add(matches[0])
    return allowed


def _apply_merged_ranges(
    raw_grid: list[list[_CellEntry]],
    data_grid: list[list[_CellEntry]],
    *,
    merged_ranges: list[_MergedRange],
    header_idx: int,
    allowed_cols: set[int] | None,
) -> None:
    """Propagate top-left values strictly within true ``.xlsx`` merged ranges."""
    n_rows = len(raw_grid)
    n_cols = len(raw_grid[header_idx]) if raw_grid else 0
    data_start = header_idx + 1

    for r0, r1, c0, c1 in merged_ranges:
        if r0 >= n_rows or c0 >= n_cols:
            continue
        top_val, top_empty = raw_grid[r0][c0]
        if top_empty:
            continue
        row_start = max(r0, data_start)
        row_end = min(r1 + 1, n_rows)
        col_end = min(c1 + 1, n_cols)
        for r in range(row_start, row_end):
            data_row = data_grid[r - data_start]
            for c in range(c0, col_end):
                if allowed_cols is not None and c not in allowed_cols:
                    continue
                if data_row[c][1]:
                    data_row[c] = (top_val, False)


def _trim_trailing_empty_rows(
    data_grid: list[list[_CellEntry]],
) -> list[list[_CellEntry]]:
    """Remove trailing rows whose cells are all empty."""
    end = len(data_grid)
    while end > 0 and all(is_empty for _, is_empty in data_grid[end - 1]):
        end -= 1
    return data_grid[:end]


def _extract_raw_columns(header_row: list[_CellEntry]) -> list[str]:
    """Convert raw header cells into verbatim string column labels."""
    labels: list[str] = []
    for val, is_empty in header_row:
        if is_empty:
            labels.append("")
        elif isinstance(val, str):
            labels.append(val)
        else:
            labels.append(str(val))
    return labels


def _load_xlsx_sheet(
    file_path: Path,
    *,
    sheet: str | int,
) -> tuple[str, list[list[_CellEntry]], list[_MergedRange]]:
    """Load raw cell grid and merged ranges for one ``.xlsx`` sheet via ``openpyxl``."""
    openpyxl = _import_openpyxl()
    invalid_file_exc = openpyxl.utils.exceptions.InvalidFileException
    wb: Any = None
    try:
        wb = openpyxl.load_workbook(file_path, data_only=True, read_only=False)
        sheet_names = tuple(str(name) for name in wb.sheetnames)
        sheet_name = _resolve_sheet_name(sheet_names, sheet)
        ws = wb[sheet_name]
        max_row: int = ws.max_row or 0
        max_col: int = ws.max_column or 0
        if max_row == 0 or max_col == 0:
            raw_grid: list[list[_CellEntry]] = []
        else:
            raw_grid = [
                [_extract_openpyxl_cell(cell) for cell in row]
                for row in ws.iter_rows(
                    min_row=1,
                    max_row=max_row,
                    min_col=1,
                    max_col=max_col,
                )
            ]
        merged: list[_MergedRange] = [
            (
                int(rng.min_row) - 1,
                int(rng.max_row) - 1,
                int(rng.min_col) - 1,
                int(rng.max_col) - 1,
            )
            for rng in ws.merged_cells.ranges
        ]
        return (sheet_name, raw_grid, merged)
    except ValidationError:
        raise
    except OSError as exc:
        raise SourceUnavailableError(
            f"Unable to read Excel file '{file_path}'",
            source=str(file_path),
        ) from exc
    except (
        zipfile.BadZipFile,
        ET.ParseError,
        KeyError,
        ValueError,
        EOFError,
        TypeError,
        invalid_file_exc,
    ) as exc:
        raise DataError(f"Failed to read Excel workbook '{file_path}'") from exc
    finally:
        if wb is not None:
            wb.close()


def _load_xls_sheet(
    file_path: Path,
    *,
    sheet: str | int,
) -> tuple[str, list[list[_CellEntry]]]:
    """Load raw cell grid for one ``.xls`` sheet via optional ``xlrd``."""
    xlrd = _import_xlrd()
    wb: Any = None
    try:
        wb = xlrd.open_workbook(str(file_path), on_demand=True)
        sheet_names = tuple(str(name) for name in wb.sheet_names())
        sheet_name = _resolve_sheet_name(sheet_names, sheet)
        ws = wb.sheet_by_name(sheet_name)
        datemode: int = wb.datemode
        raw_grid: list[list[_CellEntry]] = [
            [_extract_xlrd_cell(ws.cell(r, c), xlrd, datemode) for c in range(ws.ncols)]
            for r in range(ws.nrows)
        ]
        return (sheet_name, raw_grid)
    except ValidationError:
        raise
    except OSError as exc:
        raise SourceUnavailableError(
            f"Unable to read Excel file '{file_path}'",
            source=str(file_path),
        ) from exc
    except (xlrd.biffh.XLRDError, ValueError, EOFError, IndexError, TypeError) as exc:
        raise DataError(f"Failed to read Excel workbook '{file_path}'") from exc
    finally:
        if wb is not None:
            wb.release_resources()


def _to_openpyxl_scalar(value: object) -> object:
    """Convert a pandas/NumPy cell value to a native ``openpyxl`` scalar."""
    if value is None:
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return value
    if _is_missing_scalar(value):
        return None
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()
    item_fn = getattr(value, "item", None)
    if callable(item_fn):
        native = item_fn()
        return None if _is_missing_scalar(native) else native
    return value


def list_sheets(path: PathInput) -> tuple[str, ...]:
    """List worksheet names in workbook order for a ``.xlsx`` or ``.xls`` file.

    Args:
        path: Local path to the Excel workbook (``str`` or ``os.PathLike[str]``).

    Returns:
        Tuple of worksheet names in workbook order.

    Raises:
        ValidationError: If ``path`` is blank, invalid, or uses an unsupported
            extension.
        SourceUnavailableError: If the file does not exist, is a directory, or
            cannot be opened for reading.
        ConfigurationError: If reading a ``.xls`` file when ``xlrd`` is not
            installed (``key="xlrd"``, ``extra="xls"``).
        DataError: If the workbook is unreadable or corrupted.

    Example:
        >>> import tempfile
        >>> from pathlib import Path
        >>> import pandas as pd
        >>> with tempfile.TemporaryDirectory() as tmp:
        ...     target = Path(tmp) / "book.xlsx"
        ...     _ = write_excel(pd.DataFrame({"a": [1]}), target, sheet="Prices")
        ...     list_sheets(target)
        ('Prices',)
    """
    file_path = _validate_path_input(path)
    suffix = _validate_read_extension(file_path)
    _ensure_readable_file(file_path)

    if suffix == ".xlsx":
        openpyxl = _import_openpyxl()
        invalid_file_exc = openpyxl.utils.exceptions.InvalidFileException
        wb: Any = None
        try:
            wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
            return tuple(str(name) for name in wb.sheetnames)
        except OSError as exc:
            raise SourceUnavailableError(
                f"Unable to read Excel file '{file_path}'",
                source=str(file_path),
            ) from exc
        except (
            zipfile.BadZipFile,
            ET.ParseError,
            KeyError,
            ValueError,
            EOFError,
            TypeError,
            invalid_file_exc,
        ) as exc:
            raise DataError(f"Failed to read Excel workbook '{file_path}'") from exc
        finally:
            if wb is not None:
                wb.close()

    xlrd = _import_xlrd()
    wb_xls: Any = None
    try:
        wb_xls = xlrd.open_workbook(str(file_path), on_demand=True)
        return tuple(str(name) for name in wb_xls.sheet_names())
    except OSError as exc:
        raise SourceUnavailableError(
            f"Unable to read Excel file '{file_path}'",
            source=str(file_path),
        ) from exc
    except (xlrd.biffh.XLRDError, ValueError, EOFError, IndexError, TypeError) as exc:
        raise DataError(f"Failed to read Excel workbook '{file_path}'") from exc
    finally:
        if wb_xls is not None:
            wb_xls.release_resources()


def read_excel(
    path: PathInput,
    *,
    sheet: str | int = 0,
    header: int | Literal["auto"] = "auto",
    fill_merged_cols: Sequence[str] | None = None,
) -> pd.DataFrame:
    """Read a worksheet from a ``.xlsx`` or ``.xls`` workbook into a DataFrame.

    Preserves raw source column names (including duplicates, empty strings, and
    whitespace), returns a fresh ``RangeIndex``, detects headers independently
    per sheet within the first 15 rows when ``header="auto"``, and propagates
    values strictly within true ``.xlsx`` merged cell ranges without global
    forward-fill.

    Args:
        path: Local path to the Excel workbook (``str`` or ``os.PathLike[str]``).
        sheet: Worksheet name or 0-based integer index (``bool`` rejected).
        header: ``"auto"`` for deterministic 15-row header detection or an
            explicit 0-based non-negative integer row index (``bool`` rejected).
        fill_merged_cols: ``None`` to propagate all true ``.xlsx`` merged
            ranges by coordinates, or a sequence of unique column names to
            restrict propagation to those columns. Non-empty sequences are
            rejected for ``.xls`` files.

    Returns:
        Parsed ``pd.DataFrame`` with raw source columns and a fresh
        ``RangeIndex``.

    Raises:
        ValidationError: If any argument, sheet selector, header index, or
            ``fill_merged_cols`` entry is invalid.
        SourceUnavailableError: If the file does not exist, is a directory, or
            cannot be opened for reading.
        ConfigurationError: If reading a ``.xls`` file without optional ``xlrd``
            (``key="xlrd"``, ``extra="xls"``).
        DataError: If the workbook is unreadable/corrupted or the auto-header
            scan window is empty.

    Example:
        >>> import tempfile
        >>> from pathlib import Path
        >>> import pandas as pd
        >>> with tempfile.TemporaryDirectory() as tmp:
        ...     target = Path(tmp) / "prices.xlsx"
        ...     _ = write_excel(pd.DataFrame({"crop": ["maize"], "price": [350]}), target)
        ...     df = read_excel(target)
        ...     (list(df.columns), df.loc[0, "crop"])
        (['crop', 'price'], 'maize')
    """
    file_path = _validate_path_input(path)
    suffix = _validate_read_extension(file_path)
    validated_sheet = _validate_sheet_arg(sheet)
    validated_header = _validate_header_arg(header)
    validated_merge_cols = _validate_fill_merged_cols_arg(
        fill_merged_cols,
        suffix=suffix,
    )

    _ensure_readable_file(file_path)

    merged_ranges: list[_MergedRange] = []
    if suffix == ".xlsx":
        sheet_name, raw_grid, merged_ranges = _load_xlsx_sheet(
            file_path,
            sheet=validated_sheet,
        )
    else:
        sheet_name, raw_grid = _load_xls_sheet(file_path, sheet=validated_sheet)

    header_idx = _detect_header_index(
        raw_grid,
        header=validated_header,
        sheet_name=sheet_name,
    )
    columns = _extract_raw_columns(raw_grid[header_idx])
    data_grid = [list(row) for row in raw_grid[header_idx + 1 :]]

    if suffix == ".xlsx":
        allowed_cols = _resolve_allowed_merge_columns(
            columns,
            validated_merge_cols,
            sheet_name=sheet_name,
        )
        if merged_ranges and data_grid:
            _apply_merged_ranges(
                raw_grid,
                data_grid,
                merged_ranges=merged_ranges,
                header_idx=header_idx,
                allowed_cols=allowed_cols,
            )

    trimmed_grid = _trim_trailing_empty_rows(data_grid)
    rows_out = [[val for val, _ in row] for row in trimmed_grid]
    df = pd.DataFrame(rows_out, columns=pd.Index(columns))

    logger.debug(
        "Read Excel '%s' sheet '%s' (%d rows, %d columns)",
        file_path.name,
        sheet_name,
        len(df),
        len(df.columns),
    )
    return df


def _ensure_writable_parent(
    file_path: Path,
    *,
    create_parents: bool,
) -> None:
    """Validate destination is not a directory and prepare its parent directory."""
    if file_path.exists() and file_path.is_dir():
        raise SourceUnavailableError(
            f"Destination path is a directory: '{file_path}'",
            source=str(file_path),
        )
    parent_dir = file_path.parent
    if create_parents:
        try:
            parent_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise SourceUnavailableError(
                f"Unable to create parent directory '{parent_dir}'",
                source=str(file_path),
            ) from exc
    elif not parent_dir.exists():
        raise SourceUnavailableError(
            f"Parent directory does not exist: '{parent_dir}'",
            source=str(file_path),
        )


def _populate_worksheet(ws: Any, data: pd.DataFrame, *, index: bool) -> None:
    """Write column headers and DataFrame rows into an ``openpyxl`` worksheet."""
    col_headers = ["" if _is_missing_scalar(col) else str(col) for col in data.columns]
    if not index:
        ws.append(col_headers)
        for row_vals in data.itertuples(index=False, name=None):
            ws.append([_to_openpyxl_scalar(v) for v in row_vals])
        return

    idx_header = "" if data.index.name is None else str(data.index.name)
    ws.append([idx_header, *col_headers])
    for idx_val, row_vals in zip(
        data.index.tolist(),
        data.itertuples(index=False, name=None),
        strict=True,
    ):
        ws.append(
            [
                _to_openpyxl_scalar(idx_val),
                *(_to_openpyxl_scalar(v) for v in row_vals),
            ]
        )


def write_excel(
    data: pd.DataFrame,
    path: PathInput,
    *,
    sheet: str = "Sheet1",
    index: bool = False,
    create_parents: bool = True,
) -> Path:
    """Write a pandas DataFrame to a ``.xlsx`` workbook via ``openpyxl``.

    Preserves missing values as empty Excel cells and explicit empty strings as
    string cells, does not mutate ``data``, and writes deterministically.

    Args:
        data: Tabular ``pd.DataFrame`` to serialize.
        path: Destination ``.xlsx`` file path (``str`` or ``os.PathLike[str]``).
        sheet: Non-empty destination worksheet name.
        index: Whether to write the DataFrame index as the first column.
        create_parents: Whether to create missing parent directories.

    Returns:
        Resolved ``Path`` to the written ``.xlsx`` file.

    Raises:
        ValidationError: If ``data`` is not a ``DataFrame``, ``path`` is blank
            or does not end in ``.xlsx``, ``sheet`` is invalid, or boolean
            flags have invalid types.
        SourceUnavailableError: If the parent directory does not exist (when
            ``create_parents=False``), ``path`` is a directory, or an OS error
            prevents writing.
        DataError: If ``data`` contains values that cannot be serialized by
            ``openpyxl``.

    Example:
        >>> import tempfile
        >>> from pathlib import Path
        >>> import pandas as pd
        >>> with tempfile.TemporaryDirectory() as tmp:
        ...     out = write_excel(pd.DataFrame({"a": [1, 2]}), Path(tmp) / "out.xlsx")
        ...     out.suffix
        '.xlsx'
    """
    if not isinstance(data, pd.DataFrame):
        raise ValidationError("data must be a pandas.DataFrame", argument="data")
    file_path = _validate_path_input(path)
    _validate_write_extension(file_path)
    validated_sheet = _validate_write_sheet_name(sheet)
    if not isinstance(index, bool):
        raise ValidationError("index must be a boolean", argument="index")
    if not isinstance(create_parents, bool):
        raise ValidationError(
            "create_parents must be a boolean",
            argument="create_parents",
        )

    _ensure_writable_parent(file_path, create_parents=create_parents)

    openpyxl = _import_openpyxl()
    illegal_char_exc = openpyxl.utils.exceptions.IllegalCharacterError
    sheet_title_exc = openpyxl.utils.exceptions.SheetTitleException
    wb = openpyxl.Workbook()
    try:
        ws = wb.active
        ws.title = validated_sheet
        _populate_worksheet(ws, data, index=index)
        wb.save(file_path)
    except OSError as exc:
        raise SourceUnavailableError(
            f"Unable to write Excel file '{file_path}'",
            source=str(file_path),
        ) from exc
    except sheet_title_exc as exc:
        raise ValidationError(
            f"Invalid Excel sheet name '{validated_sheet}'",
            argument="sheet",
        ) from exc
    except (ValueError, TypeError, illegal_char_exc) as exc:
        raise DataError(
            f"Failed to serialize DataFrame to Excel file '{file_path}'"
        ) from exc
    finally:
        wb.close()

    resolved = file_path.resolve()
    logger.debug(
        "Wrote Excel '%s' sheet '%s' (%d rows, %d columns)",
        resolved.name,
        validated_sheet,
        len(data),
        len(data.columns),
    )
    return resolved
