# Public API Contracts: `kadi.io` (KadiPy 2.0.0)

| Field | Value |
|---|---|
| Status | Accepted (Phase 3, T1, 2026-12-20) |
| Target branch | `refactor/v2.0.0` |
| Baseline SHA | `40e18f57cf497bd3fcd33437b1754a9a493451c6` |
| Governing ADRs | `ADR-0002`, `ADR-0004`, `ADR-0005`, `ADR-0006`, `ADR-0007`, `ADR-0009` |
| Requirements | `FR-IO-01` to `FR-IO-52`, `CC-01`, `CC-03`, `CC-04`, `CC-07`, `CC-08`, `CC-09`, `CC-10`, `CC-11`, `CC-12`, `CC-14`, `CC-15` |

## 1. Module Responsibilities and Layer Boundaries

`kadi.io` provides purely functional readers, writers, metadata inspection, and reachability checks for tabular, NetCDF, and HTTPS JSON API sources.

### 1.1 Allowed and Forbidden Imports

```text
kadi.errors  <--  kadi.io  <--  kadi.processing
```

- **Allowed internal imports:** `kadi.errors` only (leaf exception module with zero internal dependencies).
- **Forbidden internal imports:** `kadi._http`, `kadi.config`, `kadi.cache`, `kadi._types`, `kadi.processing`, `kadi.weather`, `kadi.market`, `kadi.kidas`, `kadi._sources`, `kadi._utils`, `kadi._legacy`.
- **Import-time side effects (`CC-07`):** importing `kadi.io` or any submodule performs zero disk I/O, zero network calls, zero `os.environ` reads, and zero eager imports of `xarray`, `netCDF4`, `xlrd`, or `shapely`.
- **No v1.x shims (`ADR-0004`):** legacy `*Source` classes (`Source`, `CSVSource`, `ExcelSource`, `JSONSource`, `NetCDFSource`, `APISource`) are not part of the v2.0.0 `kadi.io` public API.

### 1.2 Submodule Layout and `__all__`

```text
kadi/io/
├── __init__.py   # Public re-exports and generic write / info / ping dispatch
├── csv.py        # read_csv, write_csv
├── excel.py      # read_excel, write_excel, list_sheets
├── json.py       # read_json, write_json
├── netcdf.py     # read_netcdf, write_netcdf
└── api.py        # HttpResponseLike, HttpRequester, read_api, write_api
```

Official final target `kadi.io.__all__` (once all Phase 3 I/O lots `T2` through `T6` are implemented):

```python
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
```

**Progressive Export Policy during Phase 3 Migration:**

- During incremental Phase 3 lots (`T2` to `T6`), `kadi.io.__all__` exposes **only** the v2 symbols that are actually implemented in that lot (for example, `["read_csv", "write_csv"]` in lot `T2`). No placeholder functions or broken exports may appear in `__all__`.
- **Root package synchronization (`kadi/__init__.py`):** the root facade lazily re-exports only the v2 I/O functions currently delivered by `kadi.io` (starting with `read_csv` and `write_csv` in `T2`), removing legacy `*Source` classes, unmigrated I/O helpers, and deprecated I/O aliases (`DataSource`, `CSVDataSource`, `ExcelDataSource`, `JSONDataSource`, `NetCDFDataSource`, `APIDataSource`) per `ADR-0004`. Non-I/O root exports (`Weather`, `Market`, legacy `kadi.kidas` classes) remain untouched until their respective migration phases.

## 2. Shared Types, Path Conventions, and Error Taxonomy

### 2.1 Common Types

```python
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from os import PathLike
from typing import Literal, Protocol

type PathInput = str | PathLike[str]
type DateInput = str | date | datetime
type IOFormat = Literal["csv", "excel", "json", "netcdf", "api"]
type JsonOrient = Literal["records", "index", "columns", "values"]


@dataclass(frozen=True, slots=True)
class IOInfo:
    """Immutable metadata summary returned by ``kadi.io.info`` (FR-IO-51)."""

    format: IOFormat
    path: str
    size_bytes: int | None
    n_rows: int | None
    n_cols: int | None
    columns: tuple[str, ...] | None = None
    sheets: tuple[str, ...] | None = None
    encoding: str | None = None
```

### 2.2 Path and Resource Conventions

- All local file functions accept `PathInput` (`str | os.PathLike[str]`), validated as non-blank (`ValidationError(argument="path")`).
- File handles are always opened with context managers and closed before returning.
- Local writers (`write_csv`, `write_excel`, `write_json`, `write_netcdf`, `write`) create missing parent directories only when `create_parents=True` (default `True`), overwrite existing files deterministically, and never leave partial state on validation failure.
- No arbitrary `**kwargs` are accepted on any public `kadi.io` function.

### 2.3 Error Translation Boundary

| Exception (`kadi.errors`) | Conditions |
|---|---|
| `ValidationError` | Invalid argument value (unknown `encoding`, unsupported extension, invalid `orient`, negative `nrows`/`skip_rows`, scalar JSON root, missing `client` for remote URL, non-DataFrame input). Always includes `argument`. |
| `SourceUnavailableError` | Local file does not exist (`FR-IO-05`), path is a directory, OS permission error reading/writing, remote API unreachable, HTTP error, or non-JSON API response (`FR-IO-42`). Preserves safe `__cause__` and never leaks secrets (`CC-15`). |
| `ConfigurationError` | Required optional dependency missing (`xlrd` for `.xls` with `extra="xls"`; `xarray`/`netCDF4` for NetCDF with `extra="geospatial"`, per `ADR-0009`), or non-HTTPS URL (`CC-08`). |
| `DataError` | Source exists and is readable, but content is syntactically malformed or cannot be parsed into a tabular `DataFrame` (corrupted CSV/Excel/JSON/NetCDF payload, incompatible dimensions). |

## 3. Submodule Contracts

### 3.1 `kadi.io.csv` (`FR-IO-01` to `FR-IO-08`, `CC-14`)

```python
def read_csv(
    path: PathInput,
    *,
    encoding: str = "auto",
    sep: str = "auto",
    decimal: Literal["auto", ".", ","] = "auto",
    nrows: int | None = None,
    skip_rows: int = 0,
) -> pd.DataFrame: ...


def write_csv(
    data: pd.DataFrame,
    path: PathInput,
    *,
    index: bool = False,
    create_parents: bool = True,
) -> Path: ...
```

- **Auto-detection (`encoding="auto"`, `sep="auto"`, `decimal="auto"`):**
  - `encoding="auto"` probes a bounded sample (up to 64 KiB) deterministically (`FR-IO-02`):
    1. UTF-8 BOM (`0xEF 0xBB 0xBF`) selects `utf-8-sig` (stripping the BOM from the first column header).
    2. Otherwise strict UTF-8 decoding (including pure ASCII) selects `utf-8`.
    3. Otherwise presence of printable CP1252-specific bytes (`0x80..0x9F` excluding unassigned bytes `0x81, 0x8D, 0x8F, 0x90, 0x9D`) selects `cp1252`.
    4. Otherwise selects `latin-1` (noting that `0xA0..0xFF` bytes decode to identical Unicode code points in both Latin-1 and CP1252).
    Explicit unknown codec names raise `ValidationError(argument="encoding")` (`FR-IO-06`); explicit known codecs that fail to decode file bytes raise `DataError` without silent fallback.
  - `sep` explicit must be a single non-empty character other than `\r` or `\n` (`ValidationError(argument="sep")` otherwise) and is not restricted to the four auto-detection candidates. `sep="auto"` evaluates `,`, `;`, `\t`, and `|` over up to the first 50 non-empty parsed records using standard CSV quoting so delimiters inside quoted fields are ignored (`FR-IO-03`): a unique candidate with the highest consistent column count (`>= 2`) is selected; if zero candidates yield `>= 2` columns (single-column CSV), `,` is used; if two or more candidates tie at the highest consistent count (`>= 2`), `DataError` is raised (zero arbitrary fallback).
  - `decimal` explicit must be `"."` or `","` (`ValidationError(argument="decimal")` otherwise) and cannot equal `","` when the resolved column separator is `","` (`ValidationError(argument="decimal")`). `decimal="auto"` inspects parsed data cells in the sample for unambiguous numeric decimal tokens (`^[+-]?\d+\.\d+$` vs `^[+-]?\d+,\d+$`): exclusively comma-decimals (with `sep != ","`) selects `","`; exclusively dot-decimals or no decimals selects `"."`; mixed dot-decimal and comma-decimal tokens in the same file raise `DataError` (`FR-IO-04`). Explicit arguments always override auto-detection.
- **Row slicing and header (`FR-IO-07`):** `nrows` must be `None` or a non-bool `int >= 0` (`ValidationError(argument="nrows")`), limiting the number of **data rows** returned after the header (`nrows=0` returns an empty `DataFrame` with parsed columns and `RangeIndex(0)`). `skip_rows` must be a non-bool `int >= 0` (`ValidationError(argument="skip_rows")`), skipping the first `skip_rows` physical lines from the beginning of the file (before the header); the first non-skipped line is parsed as the column header.
- **Empty, header-only, malformed files, and missing values:**
  - A 0-byte or whitespace-only file (or one where all lines are skipped by `skip_rows`) raises `DataError`.
  - A header-only file (1 header line, 0 data rows) returns a valid empty `DataFrame` with the parsed columns and `RangeIndex(0)`.
  - Malformed CSV content (unclosed quotes, inconsistent field counts across rows) raises `DataError` strictly (`on_bad_lines="error"`), with zero silent row drops.
  - Empty strings `""`, whitespace-only strings, and sentinels (`-999`, `"N/A"`, `"unknown"`) are preserved verbatim (`keep_default_na=False`) per `dataframe-contracts.md` section 2.4.
- **Missing file (`FR-IO-05`):** raises `SourceUnavailableError(source=str(path))` (also when `path` is a directory or unreadable due to OS permissions).
- **Writing (`FR-IO-08`, `CC-14`):** validates `isinstance(data, pd.DataFrame)` (`ValidationError(argument="data")`) and non-blank `PathInput` (`ValidationError(argument="path")`) before touching the filesystem; writes comma-separated UTF-8 without BOM with `\n` line endings and `na_rep=""`; does not mutate `data`; returns `Path(path).resolve()`, and is byte-for-byte idempotent for identical inputs.

### 3.2 `kadi.io.excel` (`FR-IO-10` to `FR-IO-15`, `CC-14`)

```python
def list_sheets(path: PathInput) -> tuple[str, ...]: ...


def read_excel(
    path: PathInput,
    *,
    sheet: str | int = 0,
    header: int | Literal["auto"] = "auto",
    fill_merged_cols: Sequence[str] | None = None,
) -> pd.DataFrame: ...


def write_excel(
    data: pd.DataFrame,
    path: PathInput,
    *,
    sheet: str = "Sheet1",
    index: bool = False,
    create_parents: bool = True,
) -> Path: ...
```

- **Supported formats and reading engines (`FR-IO-10`):**
  - `list_sheets` and `read_excel` support `.xlsx` via `openpyxl` and `.xls` via `xlrd` (imported lazily; reading or listing a `.xls` workbook without `xlrd` raises `ConfigurationError(key="xlrd", extra="xls")`).
  - Any other file extension raises `ValidationError(argument="path")`.
  - Raw source column names are preserved verbatim and `read_excel` returns a fresh `RangeIndex`, matching `dataframe-contracts.md`.
- **Sheet selection and parameter validation (`FR-IO-11`, `FR-IO-12`):**
  - `list_sheets` returns sheet names in workbook order as `tuple[str, ...]`.
  - `sheet` accepts a non-empty sheet name (`str`) or a 0-based non-negative integer index (`int`, strictly rejecting `bool` even though `bool` subclasses `int`).
  - Unknown sheet names, empty/blank sheet names, negative indices, out-of-range indices, or invalid types raise `ValidationError(argument="sheet")`.
- **Header detection (`FR-IO-13`):**
  - `header` accepts strictly `"auto"` or a non-boolean integer `>= 0` (`ValidationError(argument="header")` otherwise).
  - When `header="auto"`:
    - Detection runs independently on the selected sheet only.
    - Scanning is bounded to the first 15 rows (`_MAX_HEADER_SCAN_ROWS = 15`).
    - Each candidate row is scored by its count of non-empty cells; the row with the highest non-empty cell count is selected as the header, breaking ties deterministically in favor of the first encountered row. A cell is empty if it is a blank/empty Excel cell (`openpyxl` `None`, `xlrd` `XL_CELL_EMPTY` / `XL_CELL_BLANK`) or a missing value per `dataframe-contracts.md` section 2.4 (`None`, `NaN`, `pd.NA`, `NaT`); explicit text cells (including `""` or whitespace strings) are non-empty per `dataframe-contracts.md` section 2.4.
    - Rows preceding the selected header row are ignored in the returned `DataFrame`.
    - If all rows in the scan window are empty (or the sheet is empty), `read_excel` raises `DataError`.
    - Automatic detection is a heuristic; callers who know the exact header row index should pass `header=<int>`.
  - When `header` is an explicit integer `>= 0`, it must designate an existing row in the selected sheet; an index past the sheet's last row raises `ValidationError(argument="header")`.
- **Merged cells (`FR-IO-14`):**
  - Merged-cell propagation applies **only** to true merged cell ranges recorded in a `.xlsx` workbook: for each merged range, the top-left cell value is propagated exclusively into the empty cells belonging to that same merged range.
  - Global forward-fill (`ffill`) across the DataFrame is strictly forbidden; ordinary empty cells outside any merged range MUST remain empty.
  - When `fill_merged_cols=None`, merged-cell propagation applies across all columns covered by merged ranges in `.xlsx`.
  - When `fill_merged_cols` is provided (a sequence of column names), propagation is restricted exclusively to the listed columns while all other columns remain unchanged. Any column name in `fill_merged_cols` absent from the read `DataFrame`, or matching more than one duplicated column name in the read `DataFrame`, raises `ValidationError(argument="fill_merged_cols")` (eliminating positional ambiguity; callers with duplicated headers may use `fill_merged_cols=None` to propagate all `.xlsx` merged ranges by cell coordinates).
  - Merged-cell propagation is restricted to `.xlsx` in Phase 3 (`T3`). Reading `.xls` with `fill_merged_cols=None` performs no merged-cell propagation; passing a non-empty `fill_merged_cols` for a `.xls` file raises `ValidationError(argument="fill_merged_cols")` (no silent no-op).
- **Writing scope (`FR-IO-15`, `CC-14`):**
  - `write_excel` writes **only** `.xlsx` files via `openpyxl`. Any other extension (including `.xls`) raises `ValidationError(argument="path")`. The `xlrd` dependency and `xls` extra are read-only and do not enable `.xls` writing.
  - Validates `isinstance(data, pd.DataFrame)` (`ValidationError(argument="data")`), non-blank `PathInput` (`ValidationError(argument="path")`), non-empty `sheet` (`ValidationError(argument="sheet")`), and boolean `index`/`create_parents` before touching the filesystem.
  - Creates missing parent directories when `create_parents=True` (raises `SourceUnavailableError` if missing and `create_parents=False`), does not mutate `data`, writes deterministically, and returns `Path(path).resolve()`.
- **Error translation boundary (`kadi.errors`):**
  - Missing file, directory path, or OS read/write failure -> `SourceUnavailableError(source=str(path))` (preserving safe `__cause__`).
  - Unreadable or corrupted workbook, or empty header scan window -> `DataError`.
  - Invalid `path`, unsupported extension, unknown/out-of-range `sheet`, invalid/out-of-range/boolean `header`, unknown or ambiguous/duplicated `fill_merged_cols` column or `.xls` with non-empty `fill_merged_cols`, non-`DataFrame` `data` -> `ValidationError(argument=...)`.
  - Missing `xlrd` when reading or listing `.xls` -> `ConfigurationError(key="xlrd", extra="xls")`.
  - Engine-specific exceptions (`openpyxl`, `xlrd`, `zipfile`, `pandas`) are never leaked directly through the public API.

### 3.3 `kadi.io.json` (`FR-IO-20` to `FR-IO-23`, `CC-14`)

```python
def read_json(
    path: PathInput,
    *,
    flatten: bool = True,
    sep: str = ".",
) -> pd.DataFrame: ...


def write_json(
    data: pd.DataFrame,
    path: PathInput,
    *,
    orient: JsonOrient = "records",
    indent: int | None = 2,
    create_parents: bool = True,
) -> Path: ...
```

- **Path, extension, encoding, and strict RFC 8259 parsing (`FR-IO-20`, `CC-03`):**
  - `read_json` and `write_json` require a non-blank `PathInput` with a `.json` extension (case-insensitive; any other extension raises `ValidationError(argument="path")`).
  - `read_json` decodes strictly as UTF-8 (no `errors="replace"` fallback); invalid UTF-8 bytes, empty files, malformed JSON syntax, non-standard JSON constants (`NaN`, `Infinity`, `-Infinity`), or duplicate keys within the same JSON object raise `DataError`.
  - Missing files, directory paths, or OS read/write errors raise `SourceUnavailableError(source=str(path))`.
- **Root validation and tabular structure (`FR-IO-20`, `FR-IO-23`):**
  - Any scalar JSON root (`int`, `float`, `str`, `bool`, `null`) raises `ValidationError(argument="path")`.
  - A single JSON object root is treated as a 1-row `DataFrame` (`RangeIndex(0, 1)`); an empty object `{}` returns a 1-row, 0-column `DataFrame`.
  - A JSON array root must contain exclusively JSON objects (`dict`); an empty array `[]` returns a 0-row, 0-column `DataFrame` (`RangeIndex(0)`). Any array root containing a non-object element (scalar, `null`, or nested array) raises `DataError`.
  - Missing keys across records produce missing values in the resulting `DataFrame`, with column order determined by first appearance across records; JSON `null` maps to missing values while `""`, whitespace strings, and sentinels (`"N/A"`, `"unknown"`, `-999`) are preserved verbatim per `dataframe-contracts.md` §2.4.
- **Flattening (`FR-IO-21`):**
  - `flatten` must be a `bool` (`ValidationError(argument="flatten")` otherwise); `sep` must be a non-empty `str` (`sep != ""`, multi-character separators allowed; `ValidationError(argument="sep")` otherwise).
  - When `flatten=True`, nested non-empty dictionaries are flattened recursively using `sep` without modifying source keys; nested lists (including lists of dictionaries) remain atomic cell values and are never exploded into indexed columns or extra rows; empty nested dictionaries (`{}`) are preserved as `{}` cells without silent omission.
  - When `flatten=False`, nested dictionaries are preserved verbatim as cell objects (no implicit `pd.json_normalize`).
  - If two distinct paths flatten to the same column name (for example, literal key `"a.b"` and nested path `a -> b`), `read_json` raises `DataError` (zero silent overwrite).
- **Writing (`FR-IO-22`, `CC-14`):**
  - Validates `isinstance(data, pd.DataFrame)` (`ValidationError(argument="data")`), `.json` `path` (`ValidationError(argument="path")`), `orient` in `{"records", "index", "columns", "values"}` (`ValidationError(argument="orient")`), `indent` as `None` or a non-boolean `int >= 0` (`ValidationError(argument="indent")`), and `create_parents` as `bool` (`ValidationError(argument="create_parents")`) before touching the filesystem.
  - Label representation and collision checks by orientation:
    - `records`: omits the DataFrame index; duplicate column names or column names colliding after `str(label)` conversion raise `DataError`.
    - `index` and `columns`: encode row/column labels as JSON object string keys; duplicate labels or collisions after `str(label)` conversion (for example, `1` and `"1"`) on either columns or index raise `DataError`.
    - `values`: omits both index and column labels, so duplicate labels are permitted.
  - Supported cell values: missing values (`None`, `NaN`, `pd.NA`, `pd.NaT`) serialize to JSON `null`; finite `bool`, `int`, `float`, `str`, NumPy scalars, `date`/`datetime`/`pd.Timestamp` (ISO 8601), `list`, and `dict` serialize deterministically; non-finite floats (`+inf`, `-inf`) and unsupported arbitrary Python objects raise `DataError` (strict RFC 8259 output, zero permissive `default_handler`).
  - Serializes completely in memory as UTF-8 without BOM (`ensure_ascii=False`) before writing atomically via a temporary file in the destination directory and `os.replace`, does not mutate `data`, creates parent directories only when `create_parents=True` (raising `SourceUnavailableError` if missing when `False`), and returns `Path(path).resolve()`.

### 3.4 `kadi.io.netcdf` (`FR-IO-30` to `FR-IO-33`, `CC-07`, `CC-12`, `CC-14`, `ADR-0009`)

```python
def read_netcdf(
    path: PathInput,
    *,
    variable: str | None = None,
    lat_bounds: tuple[float, float] | None = None,
    lon_bounds: tuple[float, float] | None = None,
    time_bounds: tuple[DateInput, DateInput] | None = None,
) -> pd.DataFrame: ...


def write_netcdf(
    data: pd.DataFrame,
    path: PathInput,
    *,
    index_cols: Sequence[str] | None = None,
    create_parents: bool = True,
) -> Path: ...
```

- **Path, extension, engine, and lazy dependency guard (`FR-IO-30`, `CC-07`, `ADR-0009`):**
  - `read_netcdf` and `write_netcdf` accept `.nc` and `.netcdf` paths (case-insensitive; any other suffix or blank path raises `ValidationError(argument="path")`).
  - `xarray` and `netCDF4` are imported lazily only inside `read_netcdf` / `write_netcdf` (zero eager import on `import kadi`, `kadi.io`, or `kadi.io.netcdf`). If `xarray` is unavailable, raises `ConfigurationError(..., key="xarray", extra="geospatial")`; if `netCDF4` is unavailable, raises `ConfigurationError(..., key="netCDF4", extra="geospatial")`.
  - Both reading and writing explicitly use `engine="netcdf4"` (no silent fallback to another backend).
  - Missing files, directory paths, or OS read/write errors raise `SourceUnavailableError(source=str(path))`. Corrupted files or incompatible dataset structures raise `DataError`.
- **Variable selection and tabular return (`FR-IO-31`):**
  - When `variable=None`, all data variables in the dataset are preserved in the returned `DataFrame` (never silently selecting only the first variable). A dataset with zero data variables raises `DataError`.
  - When `variable` is provided, it must be a non-empty `str` naming an existing data variable in the dataset (`ValidationError(argument="variable")` otherwise).
  - The dataset is opened in a context manager guaranteeing closure on both success and error; all data are materialized in memory into an independent `pd.DataFrame` with dimension/coordinate columns followed by selected data variables, a fresh `RangeIndex(0, n)`, verbatim source column names, and preserved missing values. Name collisions between dimensions/coordinates and data variables raise `DataError`.
  - No implicit regional bounding box (such as Benin) is applied when `lat_bounds`/`lon_bounds` are `None`.
- **Spatial slicing (`FR-IO-32`):**
  - `lat_bounds=(min_lat, max_lat)` and `lon_bounds=(min_lon, max_lon)` must be 2-element tuples/sequences of finite non-boolean numbers with `min <= max` (`ValidationError(argument="lat_bounds" | "lon_bounds")` otherwise).
  - Unambiguous geographic WGS84 coordinate aliases (case-insensitive exact match): `("lat", "latitude")` for latitude and `("lon", "longitude")` for longitude (projected `x`/`y` axes are not inferred as WGS84). Presence of multiple matching aliases raises `DataError`.
  - Spatial coordinates are required only when the corresponding bound is supplied; missing, multidimensional (`ndim != 1`), or non-strictly-monotonic (including repeated values) axes raise `DataError`.
  - Selection is **inclusive** at both endpoints (`[min, max]`), supports both strictly ascending and strictly descending axes transparently without reordering the source axis, and returns an empty `DataFrame` with expected columns and `RangeIndex(0)` when no points match.
- **Temporal slicing (`FR-IO-33`, `CC-12`):**
  - `time_bounds=(start, end)` must be a 2-element pair of valid `DateInput` values (`str` ISO 8601, `date`, or `datetime`) normalized to UTC (naive dates/datetimes interpreted as UTC; tz-aware converted to UTC) with `start <= end` (`ValidationError(argument="time_bounds")` otherwise).
  - Locates the exact case-insensitive `"time"` coordinate (missing or non-1D/non-monotonic when `time_bounds` is supplied raises `DataError`).
  - Supports UTC-compatible `datetime64` axes with **inclusive** selection preserving source order (empty `DataFrame` with expected columns when out of range). Non-Gregorian `cftime` calendars that cannot be converted losslessly to UTC raise `DataError`.
- **Writing (`FR-IO-30`, `CC-14`):**
  - Validates `isinstance(data, pd.DataFrame)` (`ValidationError(argument="data")`), `.nc`/`.netcdf` `path` (`ValidationError(argument="path")`), `index_cols` (`None` or non-empty sequence of distinct existing column names, rejecting bare `str`/`bytes` and requiring at least one remaining data column; `ValidationError(argument="index_cols")`), and boolean `create_parents` (`ValidationError(argument="create_parents")`) before touching the filesystem.
  - Rejects empty-column DataFrames (`len(data.columns) == 0`), duplicate or non-string/empty column names, and unsupported Python objects in `object` columns (such as `dict`, `list`, arbitrary instances, or mixed types; zero silent `astype(str)`) with `DataError`. Zero-row DataFrames with valid typed columns write a valid 0-length NetCDF dataset.
  - Dimension model:
    - `index_cols=None`: creates an explicit `"row"` dimension (`0..n-1`, ignoring any pandas `Index`) and writes every DataFrame column as a data variable over `("row",)`. A DataFrame already containing a column named `"row"` raises `DataError` to prevent collision.
    - `index_cols=(...)`: turns the listed columns into sorted Dataset dimensions/coordinates and remaining columns into data variables; duplicate coordinate tuples across `index_cols` raise `DataError`. With multiple columns in `index_cols`, the writer constructs the rectilinear Cartesian grid of sorted unique values per coordinate level; absent coordinate combinations (sparse grids) are filled with missing values (`NaN`/`pd.NA`).
  - Supported dtypes and lossless missing-value preservation:
    - Floating-point (`float*`), boolean, and `datetime64` (tz-aware datetimes normalized to UTC, naive treated as UTC) columns preserve missing values via `NaN` / `NaT`.
    - Nullable integer columns (`Int8`..`Int64`, `UInt8`..`UInt64`) with missing values are stored in their native NetCDF4 integer dtype using an unused integer `_FillValue` (raising `DataError` if no free sentinel exists) rather than silently casting to `float64`; on read, unscaled 64-bit integer variables (`int64`/`uint64`) carrying `_FillValue` are decoded losslessly to pandas nullable `Int64`/`UInt64` with `pd.NA`, preserving integers above `2**53` without precision loss.
    - String columns (`StringDtype` or string `object` columns) containing missing values (`None`/`pd.NA`) use a collision-free CF string `_FillValue` so empty strings `""` remain distinct from missing values after round-trip per `dataframe-contracts.md` §2.4.
  - Writes atomically to a temporary `.nc` file in `path.parent` using `engine="netcdf4"`, closes the backend before `os.replace`, cleans up the temporary file unconditionally on failure, preserves any existing target file on error, never mutates `data`, creates parents only when `create_parents=True` (else `SourceUnavailableError`), and returns `Path(path).resolve()`. Semantic round-trip equality (dimensions, coordinates, variables, values) is guaranteed rather than HDF5 byte-for-byte identity.

### 3.5 `kadi.io.api` (`FR-IO-40` to `FR-IO-43`, `ADR-0007`)

```python
type _JsonValue = (
    Mapping[str, _JsonValue]
    | Sequence[_JsonValue]
    | bool
    | float
    | int
    | str
    | None
)


class HttpResponseLike(Protocol):
    @property
    def status_code(self) -> int: ...
    @property
    def url(self) -> str: ...
    @property
    def headers(self) -> Mapping[str, str]: ...
    @property
    def content_type(self) -> str | None: ...
    def json(self) -> object: ...


class HttpRequester(Protocol):
    def get(
        self,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = None,
    ) -> HttpResponseLike: ...

    def post(
        self,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        json_body: _JsonValue = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = None,
    ) -> HttpResponseLike: ...


def read_api(
    url: str,
    *,
    client: HttpRequester,
    params: Mapping[str, str] | None = None,
    token: str | None = None,
    timeout_s: float | None = None,
    flatten: bool = True,
) -> pd.DataFrame: ...


def write_api(
    data: pd.DataFrame,
    url: str,
    *,
    client: HttpRequester,
    token: str | None = None,
    timeout_s: float | None = None,
) -> bool: ...
```

- **Structural `HttpRequester` compatibility (`ADR-0007`):** `kadi.io.api` defines a private recursive JSON type alias `_JsonValue` matching the exact value domain of `kadi._http.JsonValue` without importing `kadi._http`. This guarantees contravariant structural compatibility between `kadi._http.HttpClient.post` and `HttpRequester.post` under `mypy --strict` while keeping `kadi.io.api.__all__` strictly equal to `["HttpRequester", "HttpResponseLike", "read_api", "write_api"]`.
- **Argument and URL validation (`CC-03`, `CC-08`, `CC-09`, `FR-IO-43`):**
  - `url`: non-string, empty, or whitespace-only values raise `ValidationError(argument="url")`; non-HTTPS schemes or URLs without a valid hostname raise `ConfigurationError(key="url")`. The URL path and query string are preserved verbatim (never stripped or rewritten).
  - `client`: must provide callable `get` (for `read_api`) or `post` (for `write_api`), else `ValidationError(argument="client")`.
  - `params` (`read_api`): `None` or a `Mapping[str, str]` with string keys and string values (`ValidationError(argument="params")` otherwise); never mutated and passed directly to the transport. No token is ever injected into `params`.
  - `token`: `None` disables authentication; otherwise must be a non-blank `str` (`ValidationError(argument="token")`). Passed exclusively as `headers={"Authorization": f"Bearer {token}"}`; never placed in URLs, query parameters, payloads, logs, or exception messages (`CC-15`).
  - `timeout_s`: `None` delegates the default timeout to `client`; otherwise must be a finite, non-boolean real number `> 0` (`ValidationError(argument="timeout_s")` for `bool`, `<= 0`, `NaN`, or `inf`).
  - `flatten` (`read_api`): strict `bool` (`ValidationError(argument="flatten")` otherwise).
- **GET response handling and tabular normalization (`FR-IO-40`, `FR-IO-41`, `FR-IO-42`):**
  - `read_api` calls `client.get(url, params=params, headers=headers, timeout_s=timeout_s, expected_content_type="application/json")`.
  - Requires a `2xx` status code (`200 <= status_code < 300`) and a JSON media type (`application/json` or `application/*+json`, case-insensitive, ignoring parameters such as `; charset=utf-8`). Non-`2xx` statuses, missing/incompatible `Content-Type`, malformed JSON bodies, or transport/network failures raise `SourceUnavailableError` reporting the received `Content-Type` (when relevant) and safe host only (never full URL, query string, headers, or token).
  - JSON payload extraction:
    - A top-level JSON array must contain exclusively JSON objects (`dict`); `[]` returns an empty `DataFrame` (`RangeIndex(0)`). Any non-object element raises `DataError`.
    - A top-level JSON object is checked for container keys in strict priority order: `data` -> `results` -> `items` -> `records` -> `features` (never merging containers or choosing by length). If a container key is present, its value must be either a `dict` (single record) or a `list` of `dict` objects (`[]` -> empty `DataFrame`); any other value raises `DataError`. If none of the five keys is present, the top-level object itself is treated as a single record.
    - Any scalar JSON root (`int`, `float`, `str`, `bool`, `None`) raises `DataError`.
  - When `flatten=True`, nested non-empty dictionaries are flattened iteratively with `"."` without exploding lists and preserving `{}` cells; key collisions raise `DataError` (never silent overwrite). When `flatten=False`, nested dictionaries remain cell values. Returns a `pd.DataFrame` with a fresh `RangeIndex`.
- **POST serialization and response handling (`FR-IO-40`, `FR-IO-43`, `CC-15`):**
  - `write_api` validates `isinstance(data, pd.DataFrame)` (`ValidationError(argument="data")`) and all other arguments before calling `client.post(...)`.
  - Serializes `data` as a strict JSON `records` array (omitting the DataFrame index) without mutating `data`: `None`, `NaN`, `pd.NA`, and `pd.NaT` become JSON `null`; JSON-native values, NumPy scalars, and `date`/`datetime`/`pd.Timestamp` (ISO 8601) are converted explicitly; duplicate/colliding column names, non-finite floats (`+inf`, `-inf`), or unsupported Python objects raise `DataError` (no implicit `str()` fallback). DataFrame contents are never logged.
  - Calls `client.post(url, headers=headers, json_body=payload, timeout_s=timeout_s)`.
  - Returns `True` on `2xx` status code; non-`2xx` statuses or transport failures raise `SourceUnavailableError` without exposing token, headers, or full URL.

### 3.6 Generic Dispatch (`FR-IO-50` to `FR-IO-52`)

```python
def write(
    data: pd.DataFrame,
    target: PathInput,
    *,
    format: IOFormat | None = None,
    index: bool = False,
    client: HttpRequester | None = None,
    token: str | None = None,
    timeout_s: float | None = None,
) -> Path | bool: ...


def info(
    path: PathInput,
    *,
    sheet: str | int = 0,
) -> IOInfo: ...


def ping(
    source: PathInput,
    *,
    client: HttpRequester | None = None,
    token: str | None = None,
    timeout_s: float | None = None,
) -> bool: ...
```

- **`write` (`FR-IO-50`):**
  - Validates `isinstance(data, pd.DataFrame)` (`ValidationError(argument="data")`), non-blank `target` (`ValidationError(argument="target")`), `format` as `None` or one of `{"csv", "excel", "json", "netcdf", "api"}` (`ValidationError(argument="format")`), and strict boolean `index` (`ValidationError(argument="index")`) before performing any I/O.
  - When `format is None`, infers format from known suffixes (`.csv` -> `"csv"`, `.xlsx`/`.xls` -> `"excel"`, `.json` -> `"json"`, `.nc`/`.netcdf` -> `"netcdf"`) or HTTP/HTTPS URL schemes (`https://`, `http://` -> `"api"`). Unknown extensions or non-URL targets without explicit `format` raise `ValidationError(argument="target")`.
  - Any contradiction between explicit `format` and a known extension or URL scheme raises `ValidationError(argument="format")`.
  - `.xls` is recognized as `"excel"` and delegated to `write_excel`, which raises `ValidationError(argument="path")` because `.xls` writing is unsupported (`xlrd` is read-only).
  - `index=True` is valid only for `"csv"` and `"excel"`; passing `index=True` for `"json"`, `"netcdf"`, or `"api"` raises `ValidationError(argument="index")` rather than silently ignoring it.
  - API-only arguments (`client`, `token`, `timeout_s`): for `"api"`, `client=None` raises `ValidationError(argument="client")` and non-HTTPS URLs raise `ConfigurationError(key="url")`; for local formats (`"csv"`, `"excel"`, `"json"`, `"netcdf"`), supplying any non-`None` `client`, `token`, or `timeout_s` raises `ValidationError(argument=...)` instead of ignoring it.
  - Delegates directly to `write_csv`, `write_excel`, `write_json`, `write_netcdf`, or `write_api` without duplicating serialization logic, preserving writer exceptions and returning `Path` (local) or `bool` (API).
- **`info` (`FR-IO-51`):**
  - Inspects local files only; remote URLs (`http://`, `https://`, etc.) raise `ValidationError(argument="path")` with zero network calls.
  - Validates `sheet` unconditionally (non-empty `str` or non-bool `int >= 0`, else `ValidationError(argument="sheet")`); supplying a non-default `sheet` (`sheet != 0`) for non-Excel formats raises `ValidationError(argument="sheet")`.
  - Returns immutable `IOInfo(format=..., path=str(resolved_path), size_bytes=..., n_rows=..., n_cols=..., columns=..., sheets=..., encoding=...)`, with non-applicable optional fields set to `None`. Unknown extensions raise `ValidationError(argument="path")` (`UC-E10-a`); missing files, directories, or OS errors raise `SourceUnavailableError`.
  - Format-specific inspection:
    - **CSV (`.csv`):** resolves encoding and delimiter via bounded sample (same deterministic rules as `read_csv`) and counts logical CSV data records via streaming `csv.reader` (honoring quoted multiline fields) without loading the full `DataFrame` in memory; sets `encoding` to the detected codec and `sheets=None`.
    - **Excel (`.xlsx`, `.xls`):** populates `sheets` in workbook order, sets `encoding=None`, and inspects the selected `sheet` with `header="auto"` rules (using read-only streaming for `.xlsx` and lazy `xlrd` for `.xls`, raising `ConfigurationError(key="xlrd", extra="xls")` if `xlrd` is missing).
    - **JSON (`.json`):** parses using `read_json` default rules (`flatten=True`, `sep="."`); sets `encoding="utf-8"` and `sheets=None`.
    - **NetCDF (`.nc`, `.netcdf`):** lazily imports `xarray` and `netCDF4` (`ConfigurationError(key=..., extra="geospatial")` if missing), inspects dimensions, coordinates, and data variables without calling `.load()` on variable arrays, sets `columns` to materialized dimension/coordinate columns followed by data variables, `n_rows` to the tabular row count (product of used dimension sizes, or `1` for 0-D scalar variables), `n_cols=len(columns)`, `sheets=None`, and `encoding=None`.
- **`ping` (`FR-IO-52`):**
  - Validates `source` is a non-blank `PathInput` (`ValidationError(argument="source")`), and validates `client`, `token`, and `timeout_s` whenever supplied (`ValidationError` on invalid values, regardless of whether `source` is a local path, an HTTPS URL, or a non-HTTPS URL).
  - For local paths: returns `True` if the path refers to an existing readable regular file, and `False` if the path is missing, is a directory, or cannot be opened for reading (never raises for unreachable local paths and never issues network calls).
  - For `https://` URLs: requires `client` (`ValidationError(argument="client")` if omitted or invalid), issues a `GET` request via `client.get(url, headers=headers, timeout_s=timeout_s)` without `expected_content_type`, and returns `True` on `2xx` or `False` on non-`2xx`, `SourceUnavailableError`, or invalid/missing host (never leaks `token` or full URL).
  - For any non-HTTPS URL scheme (including `http://`, `ftp://`, `file://`): returns `False` immediately without issuing any network call (after validating any supplied `client`, `token`, or `timeout_s`).
