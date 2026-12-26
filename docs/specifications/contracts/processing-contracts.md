# Public API Contracts: `kadi.processing` (KadiPy 2.0.0)

| Field | Value |
|---|---|
| Status | Accepted (Phase 3, T1, 2026-12-20; reference data tables gated by G4/DE-3) |
| Target branch | `refactor/v2.0.0` |
| Baseline SHA | `40e18f57cf497bd3fcd33437b1754a9a493451c6` |
| Governing ADRs | `ADR-0003`, `ADR-0004`, `ADR-0005`, `ADR-0006`, `ADR-0008`, `ADR-0009` |
| Requirements | `FR-DA-01` to `FR-DA-44`, `CC-02`, `CC-03`, `CC-04`, `CC-07`, `CC-11`, `CC-12`, `CC-13`, `CC-15` |

## 1. Module Responsibilities and Layer Boundaries

`kadi.processing` provides pure, non-mutating tabular data cleaning, validation, normalization, and declarative reproducible pipelines.

### 1.1 Allowed and Forbidden Imports

```text
kadi.errors  <--  kadi.io  <--  kadi.processing
     ^                                 |
     +---------------------------------+
```

- **Allowed internal imports:** `kadi.io` (public API only) and `kadi.errors`.
- **Forbidden internal imports:** `kadi.cache`, `kadi._http`, `kadi.config`, `kadi._types`, `kadi.weather`, `kadi.market`, `kadi.kidas`, `kadi._sources`, `kadi._utils`, `kadi._legacy`.
- **Pure transformation guarantee:** every public function in `kadi.processing` MUST treat its input `pd.DataFrame` as immutable and never mutate the caller's `DataFrame` in place.
- **No parallel cache (`ADR-0008`):** `Pipeline` delegates caching exclusively through `PipelineCachePort`, satisfied by an adapter over `kadi.cache.CacheStore`. No `pickle` is ever used.

### 1.2 Submodule Layout and `__all__`

```text
kadi/processing/
├── __init__.py   # Public API re-exports
├── clean.py      # drop_duplicates, impute, drop_outliers, parse_dates, normalize_text, strip_chars, clean
├── validate.py   # check_schema, check_ranges, check_coordinates, check_unique, check_reference, score, validate
├── normalize.py  # snake_case_columns, convert_units, convert_currency, to_crop_code, to_market, add_geometry
├── crops.py      # Versioned reference loaders (data tables gated by G4 / DE-3)
└── pipeline.py   # Pipeline, PipelineStep, PipelineCachePort, PipelineResult, PipelineReport
```

Official `kadi.processing.__all__`:

```python
__all__ = [
    "CheckResult",
    "CleaningReport",
    "OutlierResult",
    "Pipeline",
    "PipelineCachePort",
    "PipelineReport",
    "PipelineResult",
    "PipelineStep",
    "QualityScore",
    "StepReport",
    "ValidationReport",
    "add_geometry",
    "check_coordinates",
    "check_ranges",
    "check_reference",
    "check_schema",
    "check_unique",
    "clean",
    "convert_currency",
    "convert_units",
    "drop_duplicates",
    "drop_outliers",
    "impute",
    "normalize_text",
    "parse_dates",
    "score",
    "snake_case_columns",
    "strip_chars",
    "to_crop_code",
    "to_market",
    "validate",
]
```

## 2. Result and Report Models

All public result and report records are frozen, slotted dataclasses (`@dataclass(frozen=True, slots=True)`) using immutable collections (`tuple`, `MappingProxyType` or serialized JSON-safe dicts in `to_dict()`), and never include secrets (`CC-15`).

```python
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

import pandas as pd

type LogicalType = Literal["str", "int", "float", "datetime", "bool"]
type OnErrorPolicy = Literal["raise", "continue"]


@dataclass(frozen=True, slots=True)
class CleaningReport:
    """Summary of cleaning operations applied to a DataFrame (FR-DA-02, FR-DA-11)."""

    input_rows: int
    output_rows: int
    duplicates_removed: int
    values_imputed: int
    outliers_removed: int
    dates_parsed: int
    text_columns_normalized: tuple[str, ...]
    steps_applied: tuple[str, ...]
    rows_dropped_by_imputation: int = 0

    def to_dict(self) -> dict[str, object]: ...


@dataclass(frozen=True, slots=True)
class OutlierResult:
    """Partition of a DataFrame into kept and excluded rows without data loss (FR-DA-06)."""

    cleaned: pd.DataFrame
    excluded: pd.DataFrame
    method: Literal["iqr", "zscore", "mad"]
    threshold: float


@dataclass(frozen=True, slots=True)
class CheckResult:
    """Outcome of a single validation rule (FR-DA-20 to FR-DA-24)."""

    name: str
    passed: bool
    failing_rows: tuple[int, ...]
    messages: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class QualityScore:
    """Weighted data quality metrics in [0.0, 1.0] (FR-DA-25)."""

    completeness: float
    consistency: float
    accuracy: float
    overall: float  # 0.40 * completeness + 0.35 * consistency + 0.25 * accuracy


@dataclass(frozen=True, slots=True)
class ValidationReport:
    """Aggregated validation outcome returned by ``validate`` (FR-DA-26)."""

    ok: bool
    checks: tuple[CheckResult, ...]
    quality_score: QualityScore | None = None

    def to_dict(self) -> dict[str, object]: ...


@dataclass(frozen=True, slots=True)
class StepReport:
    """Execution record for a single pipeline step (FR-DA-41, FR-DA-43)."""

    name: str
    status: Literal["succeeded", "failed", "skipped"]
    rows_in: int
    rows_out: int
    error_type: str | None = None
    error_message: str | None = None
    validation: ValidationReport | None = None

    def to_dict(self) -> dict[str, object]: ...


@dataclass(frozen=True, slots=True)
class PipelineReport:
    """Complete execution report returned by ``Pipeline.run`` (FR-DA-41)."""

    pipeline_version: str
    source: str
    fingerprint: str
    cache_hit: bool
    input_rows: int
    output_rows: int
    steps: tuple[StepReport, ...]
    validation_ok: bool | None = None

    def to_dict(self) -> dict[str, object]: ...


@dataclass(frozen=True, slots=True)
class PipelineResult:
    """Output DataFrame paired with its immutable PipelineReport (FR-DA-40, FR-DA-41)."""

    data: pd.DataFrame
    report: PipelineReport
```

## 3. Submodule Contracts

### 3.1 `kadi.processing.clean` (`FR-DA-01` to `FR-DA-11`)

```python
def drop_duplicates(
    df: pd.DataFrame,
    *,
    subset: Sequence[str] | None = None,
    keep: Literal["first", "last", False] = "first",
) -> tuple[pd.DataFrame, int]: ...


def impute(
    df: pd.DataFrame,
    *,
    strategy: Literal["mean", "median", "ffill", "drop"] = "median",
    columns: Sequence[str] | None = None,
) -> tuple[pd.DataFrame, int]: ...


def drop_outliers(
    df: pd.DataFrame,
    *,
    columns: Sequence[str] | None = None,
    method: Literal["iqr", "zscore", "mad"] = "iqr",
    threshold: float | None = None,
) -> OutlierResult: ...


def parse_dates(
    df: pd.DataFrame,
    *,
    columns: Sequence[str],
    date_format: str | None = None,
) -> pd.DataFrame: ...


def normalize_text(
    df: pd.DataFrame,
    *,
    columns: Sequence[str],
    case: Literal["lower", "upper", "title"] = "lower",
    strip_accents: bool = True,
) -> pd.DataFrame: ...


def strip_chars(
    df: pd.DataFrame,
    *,
    columns: Sequence[str],
    keep: str = "",
) -> pd.DataFrame: ...


def clean(
    df: pd.DataFrame,
    *,
    deduplicate: bool = True,
    deduplicate_subset: Sequence[str] | None = None,
    impute_strategy: Literal["mean", "median", "ffill", "drop"] | None = None,
    impute_columns: Sequence[str] | None = None,
    outlier_method: Literal["iqr", "zscore", "mad"] | None = None,
    outlier_columns: Sequence[str] | None = None,
    outlier_threshold: float | None = None,
    date_columns: Sequence[str] | None = None,
    text_columns: Sequence[str] | None = None,
    text_case: Literal["lower", "upper", "title"] = "lower",
) -> tuple[pd.DataFrame, CleaningReport]: ...
```

- **Common validation and purity rules (D7, `CC-02`, `CC-03`):**
  - Every function validates `isinstance(df, pd.DataFrame)` (`ValidationError(argument="df")`) and rejects duplicate column labels when targeted (`ValidationError(argument="df")`).
  - Column sequence parameters (`subset`, `columns`, `deduplicate_subset`, `impute_columns`, `outlier_columns`, `date_columns`, `text_columns`) reject bare `str`/`bytes`, non-string column names, duplicated names in the selection, unknown columns absent from `df.columns`, and empty sequences where columns are mandatory (`parse_dates`, `normalize_text`, `strip_chars`), raising `ValidationError(argument=...)`.
  - No function mutates `df` in place; output DataFrames are independent copies preserving index semantics and row order per `dataframe-contracts.md` §§2.3, 2.8, and 2.9.
- **`drop_duplicates` (`FR-DA-01`, `FR-DA-02`):** validates `keep` in `{"first", "last", False}` (strictly rejecting `True` or other values with `ValidationError(argument="keep")`) and returns `(cleaned_df, removed_count)` preserving original index labels and relative row order. On an empty DataFrame, validates all arguments and returns `(df.copy(deep=True), 0)`.
- **`impute` (`FR-DA-03`, `FR-DA-04`, D1, D3):**
  - Validates `strategy` in `{"mean", "median", "ffill", "drop"}` (`ValidationError(argument="strategy")`).
  - Default target selection when `columns=None` (D3): `mean` and `median` select numeric columns only (excluding `bool`/`boolean` dtypes); `ffill` and `drop` select all columns.
  - Explicit `columns` containing a non-numeric (or boolean) column for `mean`/`median` raises `ValidationError(argument="columns")`.
  - `ffill` propagates strictly forward in the DataFrame's current row order with zero implicit `bfill` fallback.
  - Return counter unit (D1): returns `(imputed_df, count)` where `count` is the exact number of missing cells filled for `mean`/`median`/`ffill` (all-NA columns remain NA and contribute `0`), and the exact number of rows removed for `drop`.
- **`drop_outliers` (`FR-DA-05`, `FR-DA-06`, `FR-DA-07`, D2, D3):**
  - Validates `method` in `{"iqr", "zscore", "mad"}` (`ValidationError(argument="method")`) and `threshold` as `None` or a finite non-boolean number `> 0` (`ValidationError(argument="threshold")`). Default thresholds: `1.5` (`iqr`), `3.0` (`zscore`), `3.5` (`mad`).
  - When `columns=None`, targets numeric columns only (excluding `bool`/`boolean`); explicit non-numeric (or boolean) columns raise `ValidationError(argument="columns")`.
  - Multi-column union rule: a row is excluded if at least one selected column flags its value as an outlier. Missing values (`None`, `NaN`, `pd.NA`) are NEVER flagged as outliers (`FR-DA-07`).
  - Distribution statistics per column are computed over finite non-missing values only; per `dataframe-contracts.md` §2.6, non-finite `±inf` values are flagged as outliers whenever the column has at least one finite value (if a column has zero finite values, zero entries are flagged):
    - `iqr`: `q1 = Q(0.25)`, `q3 = Q(0.75)`, `iqr = q3 - q1`; values strictly outside `[q1 - threshold * iqr, q3 + threshold * iqr]` are flagged (zero outliers on constant columns).
    - `zscore`: population standard deviation (`ddof=0`); if `std == 0`, zero finite values are flagged; otherwise `|x - mean| / std > threshold`.
    - `mad`: `med = median`, `mad = median(|x - med|)`, scaled by `1.4826`; if `mad == 0`, zero finite values are flagged; otherwise `|x - med| / (1.4826 * mad) > threshold`.
  - Always preserves original index labels and relative order on both `cleaned` and `excluded`, satisfying `len(res.cleaned) + len(res.excluded) == len(df)`.
- **`parse_dates` (`FR-DA-08`, `CC-12`):** requires non-empty `columns` (`ValidationError(argument="columns")`), optional non-empty `str` `date_format` (`ValidationError(argument="date_format")`), converts target columns to timezone-aware UTC (`utc=True`; naive datetimes interpreted as UTC, tz-aware converted to UTC), maps unparseable values to `pd.NaT` without raising, and preserves index and untouched columns.
- **`normalize_text` (`FR-DA-09`, D4) & `strip_chars` (`FR-DA-10`, D4, D5):**
  - Require non-empty `columns`; every target column must have a string dtype (`StringDtype` / Arrow string) or `object` dtype containing exclusively `str` and missing values, else `ValidationError(argument="columns")` (zero implicit `astype(str)` coercion).
  - `normalize_text`: validates `case` in `{"lower", "upper", "title"}` (`ValidationError(argument="case")`) and `strip_accents` as strict `bool` (`ValidationError(argument="strip_accents")`); strips leading/trailing whitespace, removes Unicode combining diacritical marks (`NFKD` + drop category `"Mn"` + `NFC`) when `strip_accents=True` without stripping non-Latin letters, applies target case, and preserves missing values.
  - `strip_chars`: validates `keep` as `str` (`ValidationError(argument="keep")`); retains characters where `ch.isalnum()` is `True` (full Unicode alphanumeric) or `ch in keep` (spaces are removed unless `" "` is in `keep`), preserves `""` as `""` and missing values verbatim.
- **`clean` (`FR-DA-11`, D1, D6):**
  - Validates all options and any supplied column selections up front before running transformations, and applies enabled steps in fixed documented order: (1) `normalize_text`, (2) `parse_dates`, (3) `drop_duplicates`, (4) `impute`, (5) `drop_outliers`.
  - `CleaningReport` distinguishes `values_imputed` (cells filled by `mean`/`median`/`ffill`) from `rows_dropped_by_imputation` (rows dropped by `impute(strategy="drop")`) (D1), and records `dates_parsed` as the count of non-missing source entries across `date_columns` producing valid non-`NaT` UTC timestamps (D6). `to_dict()` returns a fresh JSON-serializable dictionary with lists for tuple fields.

### 3.2 `kadi.processing.validate` (`FR-DA-20` to `FR-DA-26`)

```python
def check_schema(
    df: pd.DataFrame,
    schema: Mapping[str, LogicalType],
    *,
    allow_extra_columns: bool = True,
) -> CheckResult: ...


def check_ranges(
    df: pd.DataFrame,
    bounds: Mapping[str, tuple[float | None, float | None]],
) -> CheckResult: ...


def check_coordinates(
    df: pd.DataFrame,
    *,
    lat_col: str,
    lon_col: str,
    lat_bounds: tuple[float, float] = (6.0, 12.5),
    lon_bounds: tuple[float, float] = (0.7, 3.9),
) -> CheckResult: ...


def check_unique(
    df: pd.DataFrame,
    *,
    subset: Sequence[str],
) -> CheckResult: ...


def check_reference(
    df: pd.DataFrame,
    *,
    column: str,
    allowed_values: Collection[object],
) -> CheckResult: ...


def score(
    df: pd.DataFrame,
    *,
    checks: Sequence[CheckResult] | None = None,
) -> QualityScore: ...


def validate(
    df: pd.DataFrame,
    *,
    schema: Mapping[str, LogicalType] | None = None,
    ranges: Mapping[str, tuple[float | None, float | None]] | None = None,
    coordinates: tuple[str, str] | None = None,
    unique_subset: Sequence[str] | None = None,
    references: Mapping[str, Collection[object]] | None = None,
    compute_score: bool = True,
) -> tuple[bool, ValidationReport]: ...
```

- **Common validation and purity rules (`CC-02`, `CC-03`, `CC-15`):**
  - Every function validates `isinstance(df, pd.DataFrame)` (`ValidationError(argument="df")`) and rejects duplicate column labels in `df.columns` whenever a targeted column selection is ambiguous (`ValidationError(argument="df")`).
  - No function mutates `df` in place, reorders rows, coerces values, or accesses files/network. `kadi.processing.validate` depends internally on `kadi.errors` only and never imports `kadi.processing.clean`.
  - All `CheckResult.failing_rows` tuples contain strictly ascending, deduplicated 0-based positional row indices (never index labels). Messages are deterministic, English, and never expose raw cell values (`CC-15`).
  - `ValidationReport.to_dict()` returns a fresh JSON-serializable dictionary representing tuples as lists.
- **`check_schema` (`FR-DA-20`):** validates `schema` as a `Mapping[str, LogicalType]` and `allow_extra_columns` as strict `bool` (`ValidationError(argument="schema" | "allow_extra_columns")`). Checks required column presence, strict logical types (`str`, `int`, `float`, `datetime`, `bool`) per `dataframe-contracts.md` §2.2 without coercing values, and unexpected extra columns when `allow_extra_columns=False`. Missing columns, type mismatches, and disallowed extra columns are reported in `CheckResult(name="schema", passed=False, failing_rows=(), messages=...)` (not raised as `ValidationError`).
- **`check_ranges` (`FR-DA-21`):** validates `bounds` as a `Mapping` (`bounds={}` is valid and passes); every targeted column must exist and have a numeric non-boolean dtype, and each bound must be a 2-tuple `(low, high)` of finite non-boolean numbers or `None` with `low <= high` (`ValidationError(argument="bounds")`). Closed intervals `[low, high]`; missing values (`None`, `NaN`, `pd.NA`) are ignored; `+inf`/`-inf` are flagged whenever a finite bound excludes them. Multi-column failures are returned as the sorted unique union of row positions.
- **`check_coordinates` (`FR-DA-22`, `DE-1`):** requires distinct numeric non-boolean columns (`lat_col != lon_col`, `ValidationError(argument="lat_col" | "lon_col")`) and finite non-boolean bounds within WGS84 (`lat_bounds` in `[-90.0, 90.0]`, `lon_bounds` in `[-180.0, 180.0]`, `low <= high`; defaults `(6.0, 12.5)` and `(0.7, 3.9)` parameterized pending `DE-1`). Missing coordinates (`NaN`/`pd.NA`) are ignored (if one coordinate on a row is missing while the other is non-finite or out of bounds, the row is still flagged). Non-finite coordinates (`±inf`), out-of-WGS84 values, out-of-study-area values, and likely swapped `(lat, lon)` rows (finite `(lat, lon)` outside study bounds while `(lon, lat)` falls inside study bounds) are flagged with explicit messages.
- **`check_unique` (`FR-DA-23`):** requires a non-empty sequence of distinct string column names (`subset`, rejecting bare `str`/`bytes` and unhashable column values with `ValidationError(argument="subset")`). Flags all rows belonging to any duplicate group on `subset` using `pandas.DataFrame.duplicated(subset=..., keep=False)` semantics (including `None`/`NaN`/`pd.NA` equivalence).
- **`check_reference` (`FR-DA-24`):** validates `column` (`str` in `df.columns`) and `allowed_values` (a `Collection` excluding bare `str`/`bytes`/`bytearray`, `ValidationError(argument="allowed_values")`). Performs zero implicit normalization or coercion, treats `bool` strictly distinct from `int`/`float`, ignores top-level missing values, handles unhashable values and `numpy.ndarray` elements without crashing (comparing arrays by shape and element values with `dataframe-contracts.md` §2.4 missing-value equivalence for `None`, `NaN`, `np.nan`, `pd.NA`, and `pd.NaT`, without coercing `ndarray` to `list`), and flags all non-null rows when `allowed_values` is empty.
- **`score` (`FR-DA-25`, `CC-02`):** validates `checks` (`None` or `Sequence[CheckResult]` with valid 0-based row positions in `[0, len(df))`, `ValidationError(argument="checks")`) and raises `DataError(..., required_count=1, available_count=0)` on an empty DataFrame (`len(df) == 0` or `len(df.columns) == 0`). Applies the deterministic weights `0.40 * completeness + 0.35 * consistency + 0.25 * accuracy`, clamped to `[0.0, 1.0]`, per `dataframe-contracts.md` §2.10; when `checks is None`, standalone `consistency` uses `df.duplicated()` on standard columns and hash-bucketed value-based row comparison whenever an `object` column contains unhashable values or `numpy.ndarray` elements (using the same array equality and §2.4 missing-value equivalence rules as `check_reference`), and non-finite numeric cells in `accuracy` count `±inf` (while missing `NaN`/`pd.NA` values are accounted for in `completeness`).
- **`validate` (`FR-DA-26`, `CC-02`):** validates all arguments up front (`ValidationError` naming the offending parameter), runs enabled checks in fixed deterministic order (`schema` -> `ranges` -> `coordinates` -> `unique` -> `reference` in `references` insertion order), and returns `(report.ok, report)` where `ok` is `all(c.passed for c in report.checks)` (`ok=True`, `checks=()` when no check is enabled). When `compute_score=True`, computes `score(df, checks=report.checks if report.checks else None)` on non-empty DataFrames, or sets `quality_score=None` on empty DataFrames (`len(df) == 0` or `len(df.columns) == 0`) without raising `DataError`.

### 3.3 `kadi.processing.normalize` (`FR-DA-30` to `FR-DA-36`)

```python
def snake_case_columns(df: pd.DataFrame) -> pd.DataFrame: ...


def convert_units(
    df: pd.DataFrame,
    *,
    column: str,
    from_unit: str,
    to_unit: str = "kg",
    output_column: str | None = None,
) -> pd.DataFrame: ...


def convert_currency(
    df: pd.DataFrame,
    *,
    column: str,
    from_currency: Literal["XOF", "EUR", "USD"],
    to_currency: Literal["XOF", "EUR", "USD"],
    rate: float,
    output_column: str | None = None,
) -> pd.DataFrame: ...


def to_crop_code(
    df: pd.DataFrame,
    *,
    column: str,
    output_column: str | None = None,
    mapping: Mapping[str, str] | None = None,
) -> pd.DataFrame: ...


def to_market(
    df: pd.DataFrame,
    *,
    column: str,
    output_column: str | None = None,
    reference: Mapping[str, Mapping[str, object]] | None = None,
) -> pd.DataFrame: ...


def add_geometry(
    df: pd.DataFrame,
    *,
    lat_col: str,
    lon_col: str,
    geometry_col: str = "geometry",
) -> pd.DataFrame: ...
```

- **Common validation and purity rules (`CC-02`, `CC-03`, `CC-07`, `CC-11`, `CC-13`, `CC-15`):**
  - Every function validates `isinstance(df, pd.DataFrame)` (`ValidationError(argument="df")`), rejects duplicate column labels in `df.columns` whenever targeted (`ValidationError(argument="df")`), returns an independent copy isolating nested mutable Python objects in `object` columns, and preserves exact row order, index labels, untouched columns, and missing values (`dataframe-contracts.md` §2.4).
  - `output_column` collision rule (`T9-C3`): when `output_column is None` (or `output_column == column`), the result replaces `column` in the returned copy; when `output_column` is a non-empty string different from `column`, an existing column with the same name raises `ValidationError(argument="output_column")`. Empty/blank or non-string `output_column` raises `ValidationError(argument="output_column")`.
  - Lookup-key normalization (`T9-C2`, shared by `to_crop_code` and `to_market`): deterministic `strip()` -> Unicode `NFKD` -> drop combining marks (category `"Mn"`) -> `NFC` -> `casefold()` -> collapse internal whitespace runs to a single space (`" ".join(s.split())`). Zero fuzzy matching and zero implicit punctuation removal. Source column must be a string column (`StringDtype`, Arrow string, or `object` containing exclusively `str` and missing values), else `ValidationError(argument="column")`.
  - `kadi.processing.normalize` imports `kadi.errors` only internally, performs zero disk/network/environment access, and never imports `shapely` at module import time (`ADR-0009`).
- **`snake_case_columns` (`FR-DA-30`, `T9-C1`):** requires every input column label to be a `str` (`ValidationError(argument="df")` for non-string or duplicated labels), normalizes column names via `NFKD` + ASCII encoding (dropping combining marks), replaces non-alphanumeric runs with `_`, strips leading/trailing `_`, lowercases, and raises `ValidationError(argument="df")` on empty resulting names or collisions (e.g., `"Prix"` and `"prix"`).
- **`convert_units` (`FR-DA-31`, `FR-DA-32`, `T9-C3`):** requires a real numeric column (excluding `bool` and `complex`, `ValidationError(argument="column")`) and converts through the exact kilogram base table in `units-and-currencies.md` §2 (`from_unit`, `to_unit` stripped and lowercased; unknown unit raises `ValidationError(argument="from_unit" | "to_unit")` listing all canonical accepted units). Outputs `float64` preserving missing values with zero implicit rounding.
- **`convert_currency` (`FR-DA-33`, `T9-C3`):** requires a real numeric column (excluding `bool` and `complex`), strict uppercase ISO codes in `{"XOF", "EUR", "USD"}` (`ValidationError(argument="from_currency" | "to_currency")`), and a mandatory finite non-boolean `rate > 0` (`ValidationError(argument="rate")`, requiring `rate == 1.0` when `from_currency == to_currency`), representing `1 from_currency = rate to_currency`. Zero implicit rates and zero network calls.
- **`to_crop_code` (`FR-DA-34`, `T9-C2`, `T9-C4`, `T9-C8`):** **G4 / DE-3 gate applies to built-in reference tables.** When `mapping is None` while `G4`/`DE-3` is open, raises `ConfigurationError(..., key="crops_reference")` without creating placeholder datasets or falling back to legacy dictionaries. When `mapping` is provided (`Mapping[str, str]` with non-empty string keys and non-empty string codes; collisions after `T9-C2` normalization raise `ValidationError(argument="mapping")`), preserves missing values and raises `ValidationError(argument="column")` on any unknown non-missing crop without leaking raw cell values (`CC-15`).
- **`to_market` (`FR-DA-35`, `T9-C2`, `T9-C5`, `T9-C6`, `T9-C8`):** **G4 / DE-3 gate applies to built-in reference tables.** When `reference is None` while `G4`/`DE-3` is open, raises `ConfigurationError(..., key="markets_reference")`. When `reference` is provided (`Mapping[str, Mapping[str, object]]`), each entry must provide non-empty string `"name"` and finite non-boolean WGS84 `"lat"` (`[-90.0, 90.0]`) and `"lon"` (`[-180.0, 180.0]`), with `T9-C2` key collision detection (`ValidationError(argument="reference")`). Adds `float64` coordinate columns `"market_lat"` and `"market_lon"` (ratified Option 6B; raises `ValidationError(argument="df")` if either already exists in `df.columns`, or `ValidationError(argument="output_column")` if `output_column` collides with them). Preserves missing inputs silently; unknown non-missing market values populate missing output name (`None`/`NA`) and `np.nan` coordinates while emitting a safe `WARNING` on logger `kadi.processing.normalize` (`CC-15`).
- **`add_geometry` (`FR-DA-36`, `ADR-0009`, `T9-C3`, `T9-C7`):** requires distinct real numeric columns (`lat_col != lon_col`, excluding `bool` and `complex`), non-empty `geometry_col` not already present in `df.columns` (`ValidationError(argument="geometry_col")`), and valid finite WGS84 coordinates for every non-missing entry (`ValidationError(argument="lat_col" | "lon_col")` on `±inf` or out-of-range values). Lazily imports `shapely.geometry.Point` inside the function (`ConfigurationError(key="shapely", extra="geospatial")` with `__cause__` if missing), creates `Point(float(lon), float(lat))` (`EPSG:4326`), and stores `None` for rows where either `lat` or `lon` is missing.

### 3.4 `kadi.processing.pipeline` (`FR-DA-40` to `FR-DA-44`, `ADR-0008`)

```python
@dataclass(frozen=True, slots=True)
class PipelineStep:
    """Serializable declarative step definition."""

    kind: Literal["clean", "validate", "normalize"]
    operation: str
    params: Mapping[str, object] = ...
    on_error: OnErrorPolicy = "raise"

    def to_dict(self) -> dict[str, object]: ...

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> PipelineStep: ...


class PipelineCachePort(Protocol):
    """Local cache port satisfied by an adapter over kadi.cache.CacheStore (ADR-0008)."""

    def get_dataframe(
        self,
        namespace: str,
        key: str,
        *,
        expected_schema_version: str,
    ) -> tuple[pd.DataFrame, dict[str, object]] | None: ...

    def set_dataframe(
        self,
        namespace: str,
        key: str,
        df: pd.DataFrame,
        metadata: dict[str, object],
        *,
        schema_version: str,
        source: str,
        simulated: bool,
        fetched_at_utc: datetime,
        ttl_s: float | None,
    ) -> None: ...


class Pipeline:
    """Declarative, reproducible, cache-aware data processing pipeline."""

    SCHEMA_VERSION: str = "2.0.0"

    def __init__(
        self,
        steps: Sequence[PipelineStep],
        *,
        name: str = "pipeline",
    ) -> None: ...

    @property
    def name(self) -> str: ...

    @property
    def steps(self) -> tuple[PipelineStep, ...]: ...

    def to_dict(self) -> dict[str, object]: ...

    @classmethod
    def from_dict(cls, config: Mapping[str, object]) -> Pipeline: ...

    def fingerprint(
        self,
        *,
        source_id: str,
        source_digest: str,
        read_params: Mapping[str, object] | None = None,
    ) -> str: ...

    def run(
        self,
        source: PathInput | pd.DataFrame,
        *,
        read_params: Mapping[str, object] | None = None,
        cache: PipelineCachePort | None = None,
        cache_ttl_s: float | None = None,
        client: HttpRequester | None = None,
        token: str | None = None,
        source_digest: str | None = None,
    ) -> PipelineResult: ...
```

- **Declarative allowlist and canonical serialization (`FR-DA-40`, `FR-DA-42`, `T10-C5`):**
  - `kind` must be one of `"clean"`, `"validate"`, or `"normalize"`, and `operation` must match an explicit static allowlist of registered public functions from `kadi.processing.clean`, `kadi.processing.validate`, or `kadi.processing.normalize`. Dynamic imports (`importlib`, `getattr`, `eval`, `exec`) and `pickle` are strictly forbidden.
  - `PipelineStep.params` is frozen at construction time and restricted to deterministic JSON-compatible values (`str`, `int`, finite `float`, `bool`, `None`, sequences serialized as JSON arrays, and string-keyed mappings). Non-finite floats, callables, non-string dict keys, arbitrary objects (no `repr()` fallback), unknown parameter names for the target operation, and `"df"` are rejected with `ValidationError`.
  - `Pipeline.to_dict()` / `Pipeline.from_dict()` use the versioned canonical schema `{"schema_version": "2.0.0", "name": <str>, "steps": [...]}` and strictly reject unknown keys or unsupported `schema_version` values (`ValidationError`).
- **Source dispatch and deterministic fingerprint (`FR-DA-44`, `T10-C2`):**
  - Local files (`.csv`, `.xlsx`, `.xls`, `.json`, `.nc`, `.netcdf`) are read through public `kadi.io` readers (`read_csv`, `read_excel`, `read_json`, `read_netcdf`); `source_id` is the normalized resolved file path and `source_digest` is the streaming SHA-256 hex digest of the file bytes computed before cache lookup (modifying file content invalidates the cache).
  - In-memory `pd.DataFrame` inputs are never mutated (`CC-03`), use `source_id="dataframe"`, and compute a deterministic SHA-256 `source_digest` over column names, full dtypes (including `CategoricalDtype.categories`, category element dtype, and `ordered` for both columns and index levels), index, row order, and cell values. Supported cell types are KadiPy §2.4 missing scalars, `bool`, `int`, `float`, `complex`, `str`, `bytes`/`bytearray`, `datetime`/`Timestamp`/`datetime64`, `timedelta`/`Timedelta`/`timedelta64`, `numpy.ndarray`, `list`, `tuple`, `Mapping`, and WKB-bearing geometry objects (such as `shapely` geometries); unsupported arbitrary Python objects raise `ValidationError(argument="source")` with zero `repr()` fallback. Passing `read_params`, `client`, or `token` with a `DataFrame` source raises `ValidationError`.
  - HTTPS URLs (`https://...`) are read through `kadi.io.read_api` with explicit `client` injection (`ADR-0007`, `CC-08`; non-HTTPS URLs raise `ConfigurationError`). Embedded URL credentials and sensitive query parameter names (including `token`, `access_token`, `refresh_token`, `client_secret`, `api_key`, `x-api-key`, `authorization`, `password`, `signature`, `sig`, `credential`, and variants) are rejected (`ValidationError(argument="source")`). URL query strings are stripped from `source_id`, `PipelineReport.source`, and cache provenance (`https://host[:port]/path` only, `CC-15`), while validated non-secret query pairs still participate in the SHA-256 digest so distinct queries never collide. Per ratified `T10-C2` (Option 2A), when `cache is not None` for an HTTPS URL, an explicit non-empty `source_digest` is required (`ValidationError(argument="source_digest")` if omitted).
  - `Pipeline.fingerprint(...)` returns the lowercase SHA-256 hex digest over canonical JSON combining `SCHEMA_VERSION`, `source_id`, `source_digest`, normalized `read_params` (including Excel `sheet` so multi-sheet workbooks never collide), and canonical serialized `steps`. Sensitive key names are recursively rejected across nested mappings and sequences (`list`/`tuple`) in `read_params`, and `token` / `headers` are strictly excluded from fingerprints, cache keys, reports, and logs (`CC-15`).
- **Validation details, error policy, and reports (`FR-DA-41`, `FR-DA-43`, `UC-7`, `T10-C1`, `T10-C4`):**
  - Per ratified `T10-C1` (Option 1A), `StepReport` carries `validation: ValidationReport | None = None`. A `validate` step stores its returned `ValidationReport`; a single-check step (`check_schema`, `check_ranges`, `check_coordinates`, `check_unique`, `check_reference`) wraps its `CheckResult` in `ValidationReport(ok=result.passed, checks=(result,), quality_score=None)`; a `score` step wraps its `QualityScore` in `ValidationReport(ok=True, checks=(), quality_score=result)`. `StepReport.to_dict()` and `PipelineReport.to_dict()` serialize all step and validation details into fresh JSON-safe dictionaries without raw cell values or secrets.
  - Per ratified `T10-C4` (Option 4A), a failed validation (`passed=False` or `ok=False`) is governed by `step.on_error`: `on_error="raise"` halts immediately and raises `DataError` (distinct from `ValidationError` reserved for invalid caller arguments); `on_error="continue"` records `StepReport(..., status="failed", error_type="DataError", error_message=..., validation=...)`, preserves the last valid `DataFrame`, sets `PipelineReport.validation_ok = False`, and continues executing subsequent steps. Any `KadiError` raised by a `clean`, `validate`, or `normalize` step follows the same `on_error` policy. `PipelineReport.validation_ok` is `None` if no `kind="validate"` step ran, `True` if all executed validation steps passed, and `False` otherwise. The literal `"skipped"` is retained in `StepReport.status` for contract compatibility; v2.0.0 pipelines emit `"succeeded"` or `"failed"` only (no silent step skipping).
- **Cache hit behavior and adapter storage (`FR-DA-44`, `ADR-0008`, `T10-C3`):**
  - When `cache` is provided and returns a matching `(df, metadata)` for `(namespace="processing.pipeline", key=fingerprint, expected_schema_version=SCHEMA_VERSION)`, `run()` strictly validates that the cached metadata's `pipeline_version`, `source`, and `fingerprint` match the expected execution identity and that all fields have valid strict types (booleans, non-negative non-boolean integers, allowed step statuses, finite score floats). Valid hits skip reading/recomputing the source and return `PipelineResult(data=df_copy, report=PipelineReport(..., cache_hit=True))`; malformed or mismatched metadata logs a warning and falls back to recomputation.
  - Per ratified `T10-C3` (Option 3A), `kadi.cache.CacheStorePipelineAdapter` implements `PipelineCachePort` structurally without importing `kadi.processing`. Inside the single SQLite `CacheStore` and the same `namespace`, it atomically writes the DataFrame (`data:<key>`) and JSON metadata (`meta:<key>`) in a single SQLite transaction with identical `schema_version`, `ProvenanceEntry`, and `ttl_s`. A cache hit is valid only when both entries exist and pass type/schema validation; incomplete or corrupted pairs are cleaned up and returned as a miss (`None`). `CacheStore.invalidate_namespace(namespace)` invalidates both data and metadata entries together with zero `pickle` and zero secondary SQLite database.
