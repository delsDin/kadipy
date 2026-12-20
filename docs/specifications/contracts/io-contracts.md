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

Official `kadi.io.__all__`:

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
  - `encoding="auto"` probes UTF-8 (including UTF-8-SIG), Latin-1, and CP1252 deterministically (`FR-IO-02`). Explicit unknown codec names raise `ValidationError(argument="encoding")` (`FR-IO-06`).
  - `sep="auto"` detects among `,`, `;`, `\t`, and `|` from header/sample lines (`FR-IO-03`).
  - `decimal="auto"` detects `.` vs `,` when unambiguous and produces `float` values (`FR-IO-04`). Explicit arguments always override auto-detection.
- **Row slicing (`FR-IO-07`):** `nrows` must be `None` or `>= 0` (`ValidationError(argument="nrows")`); `skip_rows` must be `>= 0` (`ValidationError(argument="skip_rows")`).
- **Missing file (`FR-IO-05`):** raises `SourceUnavailableError(source=str(path))`.
- **Writing (`FR-IO-08`, `CC-14`):** writes UTF-8 CSV with `\n` line endings, returns the resolved `Path`, and is byte-for-byte idempotent for identical inputs.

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

- **Formats (`FR-IO-10`):** supports `.xlsx` via `openpyxl` and `.xls` via `xlrd` (lazy check; raises `ConfigurationError(key="xlrd", extra="xls")` if `.xls` is read without `xlrd`).
- **Sheets (`FR-IO-11`, `FR-IO-12`):** `list_sheets` returns sheet names in workbook order; `read_excel` accepts sheet name (`str`) or 0-based index (`int`), raising `ValidationError(argument="sheet")` if out of range or unknown.
- **Header detection (`FR-IO-13`):** `header="auto"` scans rows independently for the selected sheet only; explicit `header >= 0` overrides detection.
- **Merged cells (`FR-IO-14`):** when `fill_merged_cols` is provided (or automatically for merged cell ranges in `.xlsx`), propagates top-left merged values forward into empty cells of the specified columns.
- **Writing (`FR-IO-15`):** validates non-empty `sheet` name (`ValidationError(argument="sheet")`), writes deterministically, and returns `Path`.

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

- **Root validation (`FR-IO-20`, `FR-IO-23`):** accepts a JSON list of objects or a single JSON object (converted to a 1-row `DataFrame`). Any scalar root (`int`, `float`, `str`, `bool`, `null`) raises `ValidationError(argument="path")` (or `DataError` for malformed JSON syntax).
- **Flattening (`FR-IO-21`):** when `flatten=True`, nested dictionaries are flattened using dotted notation (`location.lat`); nested lists remain values unless explicitly structured as record containers.
- **Writing (`FR-IO-22`):** accepts `orient` in `{"records", "index", "columns", "values"}` only (`ValidationError(argument="orient")` otherwise), writes UTF-8 JSON, and returns `Path`.

### 3.4 `kadi.io.netcdf` (`FR-IO-30` to `FR-IO-33`, `ADR-0009`)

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

- **Lazy dependency guard (`FR-IO-30`, `ADR-0009`):** `xarray` and `netCDF4` are imported lazily inside functions. If unavailable, raises `ConfigurationError(..., key="xarray", extra="geospatial")` (or `key="netCDF4"`).
- **Tabular return (`FR-IO-31`):** `read_netcdf` always returns a flat tabular `pd.DataFrame` with coordinate dimensions materialized as explicit columns, closing the underlying dataset before returning.
- **Spatial slicing (`FR-IO-32`):** `lat_bounds=(min_lat, max_lat)` and `lon_bounds=(min_lon, max_lon)` validate `min <= max` (`ValidationError`) and handle both ascending and descending coordinate axes transparently.
- **Temporal slicing (`FR-IO-33`, `CC-12`):** `time_bounds=(start, end)` accepts ISO 8601 strings, `date`, or `datetime` normalized to UTC, validating `start <= end`.

### 3.5 `kadi.io.api` (`FR-IO-40` to `FR-IO-43`, `ADR-0007`)

```python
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
        json_body: object = None,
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

- **HTTPS and client injection (`ADR-0007`, `CC-08`, `CC-09`, `CC-10`):** `url` must start with `https://` (`ConfigurationError(key="url")` otherwise); `client` is structurally satisfied by `kadi._http.HttpClient`.
- **Container keys (`FR-IO-41`):** recognizes top-level JSON list or object containing one of `data`, `results`, `items`, `records`, `features` (in that deterministic priority order), falling back to a 1-row `DataFrame` for a plain JSON object.
- **Invalid JSON / content-type (`FR-IO-42`):** passes `expected_content_type="application/json"` to `client.get(...)` and surfaces `SourceUnavailableError` including the received `Content-Type` without exposing secrets.
- **Authentication (`FR-IO-43`, `CC-15`):** when `token` is provided (must be non-blank, else `ValidationError(argument="token")`), passes `{"Authorization": f"Bearer {token}"}` exclusively in headers; `token` never appears in URLs, logs, or exceptions.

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

- **`write` (`FR-IO-50`):** dispatches by extension (`.csv`, `.xlsx`, `.xls`, `.json`, `.nc`, `.netcdf`) or HTTPS URL (`format="api"`). Explicit `format` must not contradict a known file extension (contradiction raises `ValidationError(argument="format")`); unknown extensions without `format` raise `ValidationError(argument="target")`.
- **`info` (`FR-IO-51`):** returns immutable `IOInfo`. For CSV files, counts lines and parses header/sample via streaming without loading the full CSV into memory. Unknown extensions raise `ValidationError(argument="path")` (`UC-E10-a`).
- **`ping` (`FR-IO-52`):** for local paths, returns `True` if the file exists and is readable, `False` otherwise (never raises for missing or unreadable paths). For `https://` URLs, requires `client` (`ValidationError(argument="client")` if omitted), issues a `GET` via `client`, and returns `True` on `2xx` or `False` on `SourceUnavailableError` (never leaks `token`). Non-HTTPS URLs (`http://`) return `False` or raise `ConfigurationError` only if validated at `read_api`; for `ping`, any non-HTTPS URL returns `False` without issuing any network call.
