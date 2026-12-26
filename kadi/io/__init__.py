"""Input and output readers, writers, and generic dispatch for KadiPy 2.0.0.

This package exposes purely functional I/O utilities decoupled from domain
modules and legacy ``kadi.kidas`` sources (ADR-0002, ADR-0004, ADR-0007).
Among internal KadiPy modules, ``kadi.io`` depends strictly on ``kadi.errors``.
"""

from __future__ import annotations

import csv as _stdlib_csv
import itertools
import logging
import math
import os
import re
import stat
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

import pandas as pd

from kadi.errors import (
    ConfigurationError,
    DataError,
    SourceUnavailableError,
    ValidationError,
)
from kadi.io.api import (
    HttpRequester,
    HttpResponseLike,
    _build_auth_headers,
    _is_2xx_status,
    _validate_client,
    _validate_timeout_s,
    _validate_token,
    read_api,
    write_api,
)
from kadi.io.csv import (
    _detect_encoding,
    _detect_separator,
    _find_first_non_empty_line,
    _read_raw_sample,
    _read_text_sample,
    read_csv,
    write_csv,
)
from kadi.io.excel import (
    _MAX_HEADER_SCAN_ROWS,
    _CellEntry,
    _detect_header_index,
    _extract_openpyxl_cell,
    _extract_raw_columns,
    _extract_xlrd_cell,
    _import_openpyxl,
    _import_xlrd,
    _resolve_sheet_name,
    _trim_trailing_empty_rows,
    _validate_sheet_arg,
    list_sheets,
    read_excel,
    write_excel,
)
from kadi.io.json import JsonOrient, read_json, write_json
from kadi.io.netcdf import (
    _NETCDF_ENGINE,
    _import_netcdf_engines,
    read_netcdf,
    write_netcdf,
)

__all__ = [
    "HttpRequester",
    "HttpResponseLike",
    "IOFormat",
    "IOInfo",
    "JsonOrient",
    "info",
    "list_sheets",
    "ping",
    "read_api",
    "read_csv",
    "read_excel",
    "read_json",
    "read_netcdf",
    "write",
    "write_api",
    "write_csv",
    "write_excel",
    "write_json",
    "write_netcdf",
]

type PathInput = str | os.PathLike[str]
type IOFormat = Literal["csv", "excel", "json", "netcdf", "api"]

logger = logging.getLogger("kadi.io")

_URL_SCHEME_RE = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*)://")
_VALID_FORMATS: frozenset[str] = frozenset({"csv", "excel", "json", "netcdf", "api"})
_EXTENSION_TO_FORMAT: dict[str, IOFormat] = {
    ".csv": "csv",
    ".xlsx": "excel",
    ".xls": "excel",
    ".json": "json",
    ".nc": "netcdf",
    ".netcdf": "netcdf",
}


@dataclass(frozen=True, slots=True)
class IOInfo:
    """Immutable metadata summary returned by :func:`info` (FR-IO-51).

    Attributes:
        format: Detected source format (``"csv"``, ``"excel"``, ``"json"``,
            or ``"netcdf"``).
        path: Resolved absolute path to the local file.
        size_bytes: File size in bytes as reported by ``os.stat``.
        n_rows: Number of tabular data rows.
        n_cols: Number of tabular columns.
        columns: Column names in tabular order, if available.
        sheets: Worksheet names in workbook order (Excel only, else ``None``).
        encoding: Detected or contractual text encoding (CSV/JSON only, else ``None``).
    """

    format: IOFormat
    path: str
    size_bytes: int | None
    n_rows: int | None
    n_cols: int | None
    columns: tuple[str, ...] | None = None
    sheets: tuple[str, ...] | None = None
    encoding: str | None = None


def _extract_url_scheme(raw: str) -> str | None:
    """Return lowercase URI scheme if ``raw`` starts with ``scheme://``."""
    match = _URL_SCHEME_RE.match(raw.strip())
    return match.group(1).lower() if match is not None else None


def _validate_path_string(value: object, *, argument: str) -> str:
    """Validate that ``value`` is a non-blank ``PathInput`` and return its ``str``."""
    if not isinstance(value, (str, os.PathLike)):
        raise ValidationError(
            f"{argument} must be a string or os.PathLike[str]",
            argument=argument,
        )
    raw = os.fspath(value)
    if not isinstance(raw, str) or not raw.strip():
        raise ValidationError(
            f"{argument} must be a non-empty string path or URL",
            argument=argument,
        )
    return raw


def _resolve_write_format(
    raw_target: str,
    explicit_format: object,
) -> IOFormat:
    """Resolve and cross-validate the target format for :func:`write`."""
    if explicit_format is not None and (
        not isinstance(explicit_format, str) or explicit_format not in _VALID_FORMATS
    ):
        raise ValidationError(
            f"format must be None or one of {sorted(_VALID_FORMATS)}",
            argument="format",
        )

    scheme = _extract_url_scheme(raw_target)
    inferred: IOFormat | None
    if scheme is not None:
        if scheme in ("http", "https"):
            inferred = "api"
        else:
            if explicit_format is not None and explicit_format != "api":
                raise ValidationError(
                    f"Explicit format '{explicit_format}' contradicts URL target",
                    argument="format",
                )
            if explicit_format == "api":
                return "api"
            raise ValidationError(
                f"Unsupported URL scheme '{scheme}' for write target",
                argument="target",
            )
    else:
        suffix = Path(raw_target).suffix.lower()
        inferred = _EXTENSION_TO_FORMAT.get(suffix)

    if explicit_format is not None:
        if inferred is not None and inferred != explicit_format:
            raise ValidationError(
                f"Explicit format '{explicit_format}' contradicts target "
                f"(inferred '{inferred}')",
                argument="format",
            )
        resolved: IOFormat = explicit_format  # type: ignore[assignment]
        return resolved

    if inferred is None:
        raise ValidationError(
            f"Cannot infer output format from target '{raw_target}'",
            argument="target",
        )
    return inferred


def _validate_local_write_options(
    *,
    resolved_format: IOFormat,
    index: bool,
    client: object,
    token: object,
    timeout_s: object,
) -> None:
    """Reject API-only parameters and unsupported ``index=True`` on local writes."""
    if client is not None:
        raise ValidationError(
            "client is only valid when format='api'",
            argument="client",
        )
    if token is not None:
        raise ValidationError(
            "token is only valid when format='api'",
            argument="token",
        )
    if timeout_s is not None:
        raise ValidationError(
            "timeout_s is only valid when format='api'",
            argument="timeout_s",
        )
    if index and resolved_format in ("json", "netcdf"):
        raise ValidationError(
            f"index=True is not supported for format '{resolved_format}'",
            argument="index",
        )


def write(
    data: pd.DataFrame,
    target: PathInput,
    *,
    format: IOFormat | None = None,
    index: bool = False,
    client: HttpRequester | None = None,
    token: str | None = None,
    timeout_s: float | None = None,
) -> Path | bool:
    """Write a DataFrame to a local file or HTTPS API endpoint (FR-IO-50).

    Dispatches by file extension (``.csv``, ``.xlsx``, ``.xls``, ``.json``,
    ``.nc``, ``.netcdf``) or HTTPS URL when ``format`` is ``None``, delegating
    directly to the corresponding specialized writer without duplicating format
    logic.

    Args:
        data: Tabular ``pandas.DataFrame`` to write (never mutated).
        target: Destination local file path or HTTPS API URL.
        format: Optional explicit output format. Must not contradict a known
            target extension or URL scheme.
        index: Whether to write the DataFrame index (valid for ``"csv"`` and
            ``"excel"`` only; passing ``True`` for ``"json"``, ``"netcdf"``,
            or ``"api"`` raises ``ValidationError``).
        client: Injected :class:`HttpRequester` required when writing to an API.
        token: Optional Bearer token for ``format="api"``.
        timeout_s: Optional per-call timeout in seconds for ``format="api"``.

    Returns:
        Resolved ``Path`` for local file targets, or ``True`` for HTTPS API
        targets.

    Raises:
        ValidationError: If any argument is invalid, the format cannot be
            inferred, explicit ``format`` contradicts ``target``, or
            format-incompatible options are provided.
        ConfigurationError: If an API target is non-HTTPS or an optional
            dependency is missing.
        DataError: If ``data`` cannot be serialized to the target format.
        SourceUnavailableError: If the local destination or remote API is
            unavailable.

    Example:
        >>> import tempfile
        >>> from pathlib import Path
        >>> import pandas as pd
        >>> with tempfile.TemporaryDirectory() as tmp:
        ...     out = write(pd.DataFrame({"a": [1]}), Path(tmp) / "data.csv")
        ...     out.suffix
        '.csv'
    """
    if not isinstance(data, pd.DataFrame):
        raise ValidationError(
            "data must be a pandas.DataFrame",
            argument="data",
        )
    raw_target = _validate_path_string(target, argument="target")
    if not isinstance(index, bool):
        raise ValidationError("index must be a boolean", argument="index")

    resolved_format = _resolve_write_format(raw_target, format)

    if resolved_format == "api":
        if index:
            raise ValidationError(
                "index=True is not supported for format 'api'",
                argument="index",
            )
        if client is None:
            raise ValidationError(
                "client is required when writing to an API target",
                argument="client",
            )
        return write_api(
            data,
            raw_target,
            client=client,
            token=token,
            timeout_s=timeout_s,
        )

    _validate_local_write_options(
        resolved_format=resolved_format,
        index=index,
        client=client,
        token=token,
        timeout_s=timeout_s,
    )

    if resolved_format == "csv":
        return write_csv(data, raw_target, index=index)
    if resolved_format == "excel":
        return write_excel(data, raw_target, index=index)
    if resolved_format == "json":
        return write_json(data, raw_target)
    return write_netcdf(data, raw_target)


def _inspect_csv_info(
    file_path: Path,
    *,
    resolved_str: str,
    size_bytes: int,
) -> IOInfo:
    """Inspect CSV metadata via bounded sampling and constant-memory streaming."""
    raw_sample, raw_truncated = _read_raw_sample(file_path)
    if not raw_sample:
        raise DataError(f"CSV file '{file_path}' is empty")
    resolved_encoding = _detect_encoding(raw_sample, truncated=raw_truncated)
    sample_text, sample_truncated = _read_text_sample(
        file_path,
        encoding=resolved_encoding,
        skip_rows=0,
    )
    resolved_sep = _detect_separator(
        sample_text,
        truncated=sample_truncated,
        file_path=file_path,
    )

    try:
        with file_path.open("r", encoding=resolved_encoding, newline="") as handle:
            first_line, _ = _find_first_non_empty_line(handle, file_path)
            reader = _stdlib_csv.reader(
                itertools.chain([first_line], handle),
                delimiter=resolved_sep,
                quotechar='"',
                strict=True,
            )
            header = next(reader, None)
            if header is None:
                raise DataError(f"CSV file '{file_path}' contains no header row")
            expected_cols = len(header)
            n_rows = 0
            for row in reader:
                if not row:
                    continue
                if len(row) != expected_cols:
                    raise DataError(
                        f"Inconsistent column count in CSV file '{file_path}': "
                        f"expected {expected_cols}, got {len(row)}"
                    )
                n_rows += 1
    except DataError:
        raise
    except (_stdlib_csv.Error, UnicodeDecodeError) as exc:
        raise DataError(f"Malformed CSV file '{file_path}'") from exc
    except OSError as exc:
        raise SourceUnavailableError(
            f"Unable to read CSV file '{file_path}'",
            source=str(file_path),
        ) from exc

    return IOInfo(
        format="csv",
        path=resolved_str,
        size_bytes=size_bytes,
        n_rows=n_rows,
        n_cols=len(header),
        columns=tuple(header),
        sheets=None,
        encoding=resolved_encoding,
    )


def _count_streaming_excel_rows(
    ws: Any,
    *,
    sheet_name: str,
) -> tuple[tuple[str, ...], int]:
    """Stream an ``openpyxl`` read-only sheet to determine columns and data row count."""
    row_iter = ws.iter_rows(values_only=False)
    scan_rows: list[list[_CellEntry]] = []
    for _ in range(_MAX_HEADER_SCAN_ROWS):
        raw_row = next(row_iter, None)
        if raw_row is None:
            break
        scan_rows.append([_extract_openpyxl_cell(cell) for cell in raw_row])

    header_idx = _detect_header_index(scan_rows, header="auto", sheet_name=sheet_name)
    header_entries = list(scan_rows[header_idx])
    max_width = max((len(r) for r in scan_rows), default=len(header_entries))

    n_rows = 0
    trailing_empty = 0

    def _consume_data_row(entries: list[_CellEntry]) -> None:
        nonlocal max_width, n_rows, trailing_empty
        if len(entries) > max_width:
            max_width = len(entries)
        if any(not is_empty for _, is_empty in entries):
            n_rows += trailing_empty + 1
            trailing_empty = 0
        else:
            trailing_empty += 1

    for row_entries in scan_rows[header_idx + 1 :]:
        _consume_data_row(row_entries)
    for raw_row in row_iter:
        _consume_data_row([_extract_openpyxl_cell(cell) for cell in raw_row])

    if len(header_entries) < max_width:
        header_entries.extend([(None, True)] * (max_width - len(header_entries)))
    columns = tuple(_extract_raw_columns(header_entries))
    return (columns, n_rows)


def _inspect_xlsx_info(
    file_path: Path,
    *,
    sheet: str | int,
    resolved_str: str,
    size_bytes: int,
) -> IOInfo:
    """Inspect ``.xlsx`` workbook metadata via ``openpyxl`` read-only streaming."""
    openpyxl = _import_openpyxl()
    invalid_file_exc = openpyxl.utils.exceptions.InvalidFileException
    wb: Any = None
    try:
        wb = openpyxl.load_workbook(file_path, data_only=True, read_only=True)
        sheets = tuple(str(name) for name in wb.sheetnames)
        sheet_name = _resolve_sheet_name(sheets, sheet)
        columns, n_rows = _count_streaming_excel_rows(
            wb[sheet_name],
            sheet_name=sheet_name,
        )
    except (ValidationError, DataError):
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

    return IOInfo(
        format="excel",
        path=resolved_str,
        size_bytes=size_bytes,
        n_rows=n_rows,
        n_cols=len(columns),
        columns=columns,
        sheets=sheets,
        encoding=None,
    )


def _inspect_xls_info(
    file_path: Path,
    *,
    sheet: str | int,
    resolved_str: str,
    size_bytes: int,
) -> IOInfo:
    """Inspect ``.xls`` workbook metadata via optional lazy ``xlrd``."""
    xlrd = _import_xlrd()
    wb: Any = None
    try:
        wb = xlrd.open_workbook(str(file_path), on_demand=True)
        sheets = tuple(str(name) for name in wb.sheet_names())
        sheet_name = _resolve_sheet_name(sheets, sheet)
        ws = wb.sheet_by_name(sheet_name)
        datemode: int = wb.datemode
        raw_grid: list[list[_CellEntry]] = [
            [_extract_xlrd_cell(ws.cell(r, c), xlrd, datemode) for c in range(ws.ncols)]
            for r in range(ws.nrows)
        ]
        header_idx = _detect_header_index(
            raw_grid,
            header="auto",
            sheet_name=sheet_name,
        )
        columns = tuple(_extract_raw_columns(raw_grid[header_idx]))
        data_rows = _trim_trailing_empty_rows(raw_grid[header_idx + 1 :])
        n_rows = len(data_rows)
    except (ValidationError, DataError):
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

    return IOInfo(
        format="excel",
        path=resolved_str,
        size_bytes=size_bytes,
        n_rows=n_rows,
        n_cols=len(columns),
        columns=columns,
        sheets=sheets,
        encoding=None,
    )


def _inspect_json_info(
    file_path: Path,
    *,
    resolved_str: str,
    size_bytes: int,
) -> IOInfo:
    """Inspect JSON file metadata using default ``read_json`` rules."""
    df = read_json(file_path)
    columns = tuple(str(col) for col in df.columns)
    return IOInfo(
        format="json",
        path=resolved_str,
        size_bytes=size_bytes,
        n_rows=len(df),
        n_cols=len(columns),
        columns=columns,
        sheets=None,
        encoding="utf-8",
    )


def _inspect_netcdf_info(
    file_path: Path,
    *,
    resolved_str: str,
    size_bytes: int,
) -> IOInfo:
    """Inspect NetCDF dimensions, coordinates, and variables without loading data."""
    xr = _import_netcdf_engines()
    try:
        with xr.open_dataset(file_path, engine=_NETCDF_ENGINE) as ds:
            data_vars = [str(name) for name in ds.data_vars]
            if not data_vars:
                raise DataError(f"NetCDF file '{file_path}' contains no data variables")

            dim_names = [str(d) for d in ds.dims]
            coord_names = [str(c) for c in ds.coords]
            collisions = (set(dim_names) | set(coord_names)) & set(data_vars)
            if collisions:
                raise DataError(
                    f"Name collision between NetCDF coordinates and variables: "
                    f"{sorted(collisions)}"
                )

            extra_coords = [c for c in coord_names if c not in dim_names]
            columns = tuple(dim_names + extra_coords + data_vars)
            n_rows = math.prod(int(ds.sizes[d]) for d in ds.dims) if ds.dims else 1
    except (ConfigurationError, DataError):
        raise
    except PermissionError as exc:
        raise SourceUnavailableError(
            f"Unable to read NetCDF file '{file_path}'",
            source=str(file_path),
        ) from exc
    except (OSError, ValueError, TypeError, RuntimeError, KeyError) as exc:
        raise DataError(f"Failed to read NetCDF metadata from '{file_path}'") from exc

    return IOInfo(
        format="netcdf",
        path=resolved_str,
        size_bytes=size_bytes,
        n_rows=n_rows,
        n_cols=len(columns),
        columns=columns,
        sheets=None,
        encoding=None,
    )


def _resolve_info_target(
    path: PathInput,
    sheet: str | int,
) -> tuple[Path, str, IOFormat, str | int, int]:
    """Validate ``info`` inputs and verify that the local file is stat-able."""
    raw_path = _validate_path_string(path, argument="path")
    if _extract_url_scheme(raw_path) is not None:
        raise ValidationError(
            "info() inspects local files only and does not accept URLs",
            argument="path",
        )
    validated_sheet = _validate_sheet_arg(sheet)

    file_path = Path(raw_path)
    suffix = file_path.suffix.lower()
    fmt = _EXTENSION_TO_FORMAT.get(suffix)
    if fmt is None:
        raise ValidationError(
            f"Unsupported file extension '{file_path.suffix or '(none)'}'",
            argument="path",
        )
    if fmt != "excel" and validated_sheet != 0:
        raise ValidationError(
            "sheet parameter is only valid for Excel files",
            argument="sheet",
        )

    try:
        file_stat = file_path.stat()
    except FileNotFoundError as exc:
        raise SourceUnavailableError(
            f"File not found: '{file_path}'",
            source=str(file_path),
        ) from exc
    except OSError as exc:
        raise SourceUnavailableError(
            f"Unable to stat file '{file_path}'",
            source=str(file_path),
        ) from exc

    if stat.S_ISDIR(file_stat.st_mode):
        raise SourceUnavailableError(
            f"Path is a directory: '{file_path}'",
            source=str(file_path),
        )

    return (file_path, suffix, fmt, validated_sheet, file_stat.st_size)


def info(
    path: PathInput,
    *,
    sheet: str | int = 0,
) -> IOInfo:
    r"""Inspect metadata for a local CSV, Excel, JSON, or NetCDF file (FR-IO-51).

    For CSV files, parses the header and counts logical records via streaming
    without loading the full DataFrame into memory. For NetCDF files, reads
    dimension and variable metadata without materializing variable arrays.

    Args:
        path: Local file path (URLs are rejected with ``ValidationError``).
        sheet: Worksheet name or 0-based index for Excel files (default ``0``).
            Supplying a non-default value for non-Excel files raises
            ``ValidationError``.

    Returns:
        An immutable :class:`IOInfo` summary.

    Raises:
        ValidationError: If ``path`` is blank, is a URL, has an unsupported
            extension, or if ``sheet`` is invalid or non-default for a
            non-Excel format.
        SourceUnavailableError: If the file does not exist, is a directory, or
            cannot be opened.
        ConfigurationError: If a required optional dependency (``xlrd`` or
            ``xarray``/``netCDF4``) is missing.
        DataError: If the file is empty or syntactically malformed.

    Example:
        >>> import tempfile
        >>> from pathlib import Path
        >>> with tempfile.TemporaryDirectory() as tmp:
        ...     target = Path(tmp) / "sample.csv"
        ...     _ = target.write_text("crop,price\nmaize,250\nrice,400\n", encoding="utf-8")
        ...     meta = info(target)
        ...     (meta.format, meta.n_rows, meta.n_cols, meta.columns)
        ('csv', 2, 2, ('crop', 'price'))
    """
    file_path, suffix, fmt, validated_sheet, size_bytes = _resolve_info_target(
        path,
        sheet,
    )
    resolved_str = str(file_path.resolve())

    if fmt == "csv":
        return _inspect_csv_info(
            file_path,
            resolved_str=resolved_str,
            size_bytes=size_bytes,
        )
    if fmt == "excel":
        inspector = _inspect_xls_info if suffix == ".xls" else _inspect_xlsx_info
        return inspector(
            file_path,
            sheet=validated_sheet,
            resolved_str=resolved_str,
            size_bytes=size_bytes,
        )
    if fmt == "json":
        return _inspect_json_info(
            file_path,
            resolved_str=resolved_str,
            size_bytes=size_bytes,
        )
    return _inspect_netcdf_info(
        file_path,
        resolved_str=resolved_str,
        size_bytes=size_bytes,
    )


def _ping_local_file(file_path: Path) -> bool:
    """Return ``True`` if ``file_path`` is an existing readable regular file."""
    try:
        if not file_path.is_file():
            return False
        with file_path.open("rb"):
            return True
    except OSError:
        return False


def _ping_https_url(
    url: str,
    *,
    client: HttpRequester | None,
    token: str | None,
    timeout_s: float | None,
) -> bool:
    """Check reachability of an HTTPS URL via ``client.get`` without body checks."""
    validated_client: HttpRequester = _validate_client(client, method="get")
    cleaned = url.strip()
    try:
        parsed = urlsplit(cleaned)
        _ = parsed.port
    except ValueError:
        return False
    if not parsed.hostname:
        return False

    headers = _build_auth_headers(token)
    try:
        response = validated_client.get(
            cleaned,
            headers=headers,
            timeout_s=timeout_s,
            expected_content_type=None,
        )
    except (
        SourceUnavailableError,
        ConfigurationError,
        TimeoutError,
        ConnectionError,
        OSError,
    ):
        return False

    return _is_2xx_status(response.status_code)


def ping(
    source: PathInput,
    *,
    client: HttpRequester | None = None,
    token: str | None = None,
    timeout_s: float | None = None,
) -> bool:
    r"""Check whether a local file or HTTPS URL is reachable (FR-IO-52).

    Returns ``False`` without raising for missing/unreadable local files,
    directories, non-HTTPS URLs, or unreachable HTTPS endpoints. Programming
    and argument validation errors (such as missing ``client`` for an HTTPS
    URL or invalid ``token``/``timeout_s``) still raise ``ValidationError``.

    Args:
        source: Local file path or URL to check.
        client: Injected :class:`HttpRequester` required when ``source`` is an
            HTTPS URL.
        token: Optional Bearer token transmitted only via the ``Authorization``
            header for HTTPS checks.
        timeout_s: Optional per-call timeout in seconds for HTTPS checks.

    Returns:
        ``True`` if the local file is readable or the HTTPS endpoint responds
        with HTTP ``2xx``; ``False`` otherwise.

    Raises:
        ValidationError: If ``source`` is blank, ``token`` or ``timeout_s`` is
            invalid, a supplied ``client`` does not implement a callable ``get``
            method (for any source kind), or ``client`` is omitted for an HTTPS
            URL.

    Example:
        >>> import tempfile
        >>> from pathlib import Path
        >>> with tempfile.TemporaryDirectory() as tmp:
        ...     target = Path(tmp) / "ok.csv"
        ...     _ = target.write_text("a\n1\n", encoding="utf-8")
        ...     (ping(target), ping(Path(tmp) / "missing.csv"))
        (True, False)
    """
    raw_source = _validate_path_string(source, argument="source")
    validated_token = _validate_token(token)
    validated_timeout = _validate_timeout_s(timeout_s)
    if client is not None:
        _validate_client(client, method="get")

    scheme = _extract_url_scheme(raw_source)
    if scheme is None:
        return _ping_local_file(Path(raw_source))
    if scheme != "https":
        return False
    return _ping_https_url(
        raw_source,
        client=client,
        token=validated_token,
        timeout_s=validated_timeout,
    )
