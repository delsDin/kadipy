# Tabular DataFrame Contracts (KadiPy 2.0.0)

| Field | Value |
|---|---|
| Status | Accepted (Phase 3, T1, 2026-12-20; `DE-1` bounds parameterized, `G4`/`DE-3` reference tables open) |
| Target branch | `refactor/v2.0.0` |
| Baseline SHA | `40e18f57cf497bd3fcd33437b1754a9a493451c6` |
| Governing ADRs | `ADR-0002`, `ADR-0003`, `ADR-0004`, `ADR-0006`, `ADR-0009` |
| Requirements | `FR-IO-01..52`, `FR-DA-01..44`, `CC-02`, `CC-03`, `CC-11`, `CC-12`, `CC-13`, `CC-14` |
| Related Use Cases | `UC-1`, `UC-7`, `UC-10` |

## 1. Purpose

This specification defines the common tabular `pandas.DataFrame` invariants shared by `kadi.io` and `kadi.processing`, together with the canonical schemas used by `UC-1` (price surveys) and `UC-10` (pre-ingestion quality diagnostics). Implementation lots `T2` through `T10` MUST conform to these rules without introducing implicit type coercions, hidden mutations, or undocumented defaults.

## 2. Common Tabular Contract

### 2.1 Columns and Naming (`CC-11`, `CC-13`, `FR-DA-30`)

- Public column names in normalized KadiPy schemas are lowercase ASCII `snake_case` in English (`CC-11`).
- Physical and monetary units MUST be explicit in column names whenever a column carries a measured quantity or price (`CC-13`), for example `mass_kg`, `price_xof_per_kg`, `price_xof`, `precipitation_mm`, `temp_min_c`, `lat`, `lon`.
- Duplicate column names in input DataFrames are rejected by `snake_case_columns` with `ValidationError(argument="df")` (`FR-DA-30`).
- `snake_case_columns` normalizes Unicode strings via NFKD decomposition + ASCII encoding (dropping combining marks), replaces non-alphanumeric runs with `_`, strips leading/trailing `_`, lowercases the result, and raises `ValidationError(argument="df")` if any column becomes empty or collides with another column (for example, `"Prix"` and `"prix"` both mapping to `"prix"`).
- Raw readers in `kadi.io` preserve source column names as read; they never silently rename or slugify columns.

### 2.2 Logical Types (`FR-DA-20`)

`check_schema` validates columns against five logical types without mutating or coercing values:

| Logical type | Accepted pandas / NumPy dtypes | Rejected examples |
|---|---|---|
| `"str"` | `object` containing only `str` or null values, `pandas.StringDtype` (`string`, `str`), Arrow string dtype | `int64`, `float64`, `bool`, mixed `object` containing `int` or `dict` |
| `"int"` | NumPy signed/unsigned integers (`int8`..`int64`, `uint8`..`uint64`), pandas nullable integers (`Int8`..`Int64`, `UInt8`..`UInt64`) | `bool`, `float64`, numeric strings (`"42"`) |
| `"float"` | NumPy floating (`float32`, `float64`), pandas nullable floating (`Float32`, `Float64`), and integer dtypes ONLY when explicitly widened? **No:** `"float"` strictly matches floating dtypes; integer columns fail `"float"` unless converted explicitly | `int64`, `bool`, numeric strings (`"3.14"`) |
| `"datetime"` | `datetime64[ns]`, `datetime64[ns, tz]`, `datetime64[us, tz]`, or any pandas `DatetimeTZDtype` | Unparsed ISO strings (`"2026-01-01"`), integer epochs |
| `"bool"` | NumPy `bool`, pandas nullable `boolean` | `0`/`1` integers, `"true"`/`"false"` strings |

Notes:

- `bool` is NEVER accepted as `"int"` (despite Python `isinstance(True, int)`).
- Columns containing exclusively null values (`all NaN` / `None` / `pd.NA`) match `"str"`, `"float"`, `"int"`, `"datetime"`, or `"bool"` ONLY if their pandas dtype itself matches the declared logical type; an untyped `object` all-null column matches `"str"` only.

### 2.3 Index Semantics

- **Readers (`kadi.io`):** return a fresh `RangeIndex(0, n)` unless an explicit index restoration is requested by the format contract (for example, `write_csv(..., index=True)` writes the index as a column; `read_csv` produces `RangeIndex`).
- **Row-preserving transforms (`impute` except `drop`, `parse_dates`, `normalize_text`, `strip_chars`, `snake_case_columns`, `convert_units`, `convert_currency`, `to_crop_code`, `to_market`, `add_geometry`):** preserve the exact input `Index` and row order.
- **Row-filtering transforms (`drop_duplicates`, `impute(strategy="drop")`, `drop_outliers`):** preserve the original row labels from the input `Index` on both kept and excluded frames so excluded rows remain traceable back to source rows (`FR-DA-06`). Callers who want a contiguous index call `.reset_index(drop=True)` explicitly.
- **Validation reports (`CheckResult.failing_rows`):** report 0-based positional row indices (`tuple[int, ...]`, strictly sorted ascending without duplicates) referring to positions in the input `DataFrame` passed to the validator.

### 2.4 Missing Value Semantics

- KadiPy treats Python `None`, `float("nan")`, `np.nan`, `pd.NA`, `pd.NaT` (including `np.datetime64("NaT")` and `np.timedelta64("NaT")`), and complex scalars with a `NaN` real or imaginary component as missing values (`pd.isna(v)` is `True`).
- Empty strings `""` and whitespace-only strings `"   "` are NOT implicitly converted to missing values by readers or validators unless explicitly cleaned; `check_schema` treats `""` as `"str"`, and `check_reference` treats `""` as a non-null value.
- Sentinel values such as `-999`, `"N/A"`, or `"unknown"` are NEVER treated as missing silently.
- **`drop_outliers` (`FR-DA-07`):** missing values MUST NEVER be classified as outliers and MUST always stay in `OutlierResult.cleaned`.
- **`check_ranges` (`FR-DA-21`) & `check_reference` (`FR-DA-24`):** missing values are ignored (not flagged as range or reference violations); missingness is measured separately by `score().completeness`.

### 2.5 Date and Time Contract (`CC-12`, `FR-DA-08`, `FR-IO-33`)

- Accepted scalar date inputs (`DateInput`): ISO 8601 strings (`"YYYY-MM-DD"`, `"YYYY-MM-DDTHH:MM:SS"`, `"YYYY-MM-DDTHH:MM:SSZ"`, or with explicit UTC offset), `datetime.date`, and `datetime.datetime`.
- Naive `date` or `datetime` inputs are interpreted as UTC (`00:00:00+00:00` for `date`).
- Timezone-aware inputs with non-UTC offsets are converted to UTC.
- `parse_dates` (`FR-DA-08`) converts target columns to UTC timezone-aware pandas datetimes (`utc=True`). Unparseable entries become `pd.NaT` without raising an exception.
- Invalid scalar `DateInput` passed to function arguments (such as `read_netcdf(time_bounds=...)`) raises `ValidationError` naming the argument (`CC-03`, `CC-12`).

### 2.6 Numeric Precision, Non-Finite Values, and Rounding

- Floating-point columns use IEEE 754 `float64` by default.
- Positive and negative infinities (`+inf`, `-inf`) are non-finite:
  - `check_ranges` flags `+inf` / `-inf` as out of bounds whenever a finite bound applies.
  - `drop_outliers` excludes infinite values from distribution statistics (mean/std/quantiles) and flags finite/infinite handling deterministically (non-finite `±inf` values are flagged as outliers unless the column has zero finite values).
  - `convert_currency` rejects non-finite or non-positive `rate` (`not math.isfinite(rate) or rate <= 0`) with `ValidationError(argument="rate")`.
- `QualityScore` metrics (`FR-DA-25`) are bounded in `[0.0, 1.0]` and computed with standard IEEE 754 double precision:
  - `overall = 0.40 * completeness + 0.35 * consistency + 0.25 * accuracy` (clamped to `[0.0, 1.0]` to guard against floating-point overshoot such as `1.0000000000000002`).

### 2.7 Coordinates and Geometry Contract (`FR-DA-22`, `FR-DA-36`, `DE-1`)

- Coordinate Reference System (CRS): **WGS84 (`EPSG:4326`)**, decimal degrees.
- Legal global bounds: `lat` in `[-90.0, 90.0]`, `lon` in `[-180.0, 180.0]`.
- Study-area default bounds in `check_coordinates`: `lat_bounds=(6.0, 12.5)`, `lon_bounds=(0.7, 3.9)` (Benin bounding box from `EXIGENCE.md` section 1; parameterized so it remains configurable while `DE-1` is open).
- Likely swapped coordinates detection (`FR-DA-22`): a row `(lat, lon)` that falls outside `(lat_bounds, lon_bounds)` while `(lon, lat)` falls inside `(lat_bounds, lon_bounds)` MUST be reported as a likely latitude/longitude swap in `CheckResult.messages` and `CheckResult.failing_rows`.
- `add_geometry` (`FR-DA-36`): constructs `shapely.geometry.Point(lon, lat)` (explicit `(x=longitude, y=latitude)` GIS order). Rows where either `lat` or `lon` is missing (`pd.isna`) receive `None` without raising.

### 2.8 Non-Mutation and Row Order Stability

- **Zero in-place mutation:** every function in `kadi.processing` returns a new `pd.DataFrame` (or a result object wrapping new `pd.DataFrame` instances). After calling any function `fn(df, ...)`, `df.equals(df_snapshot)` and column dtypes/order MUST remain unchanged, including for nested mutable Python objects if copied/transformed.
- **Row order stability:** no function in `kadi.io` or `kadi.processing` silently reorders rows. `impute(strategy="ffill")` propagates forward in the DataFrame's existing row order (callers sort explicitly beforehand if chronological order is not already established).

### 2.9 Empty DataFrame Semantics (`CC-02`)

| Operation | Empty DataFrame (`len(df) == 0`) behavior |
|---|---|
| `drop_duplicates(df)` | Validates `subset`/`keep`, returns `(df.copy(deep=True), 0)` |
| `impute(df)` | Validates `strategy`/`columns` (including non-numeric check for `mean`/`median`), returns `(df.copy(deep=True), 0)` |
| `drop_outliers(df)` | Validates `columns`/`method`/`threshold`, returns `OutlierResult(cleaned=df.copy(deep=True), excluded=df.copy(deep=True), ...)` |
| `parse_dates`, `normalize_text`, `strip_chars`, `convert_units`, `convert_currency`, `add_geometry` | Validates arguments/columns, returns copied empty `DataFrame` with expected columns |
| `clean(df)` | Validates configuration, returns `(df.copy(deep=True), CleaningReport(input_rows=0, output_rows=0, ...))` |
| `check_schema(df, schema)` | Checks column presence and dtypes as usual |
| `check_ranges`, `check_coordinates`, `check_unique`, `check_reference` | Validates column existence; passes with `failing_rows=()`, `messages=()` |
| `score(df)` | Raises `DataError` (`CC-02`: 0 observations available; prevents fabricating a quality score on an empty dataset) |
| `validate(df, ..., compute_score=True)` | When `df` is empty, `quality_score` is `None` (partial aggregate report per `CC-02`) and `checks` still run normally |

### 2.10 Deterministic `score()` Formula (`FR-DA-25`, `CC-02`)

For a non-empty `DataFrame` (`len(df) > 0` and `len(df.columns) > 0`):

- **`completeness`**: fraction of non-null cells across the entire DataFrame:
  `non_null_cells / (len(df) * len(df.columns))`.
- **`consistency`**:
  - When `checks` is provided: if any schema check (`name == "schema"`) failed, `consistency = 0.0`; otherwise `1.0 - (len(union_failing_rows_consistency) / len(df))` across `unique` and `reference` checks (if none provided, `1.0`).
  - When `checks is None`: `1.0 - (duplicated_row_count / len(df))`, using `df.duplicated()` (`keep="first"`) on standard columns, and falling back to hash-bucketed value-based row comparison whenever an `object` column contains unhashable values or `numpy.ndarray` elements (matching arrays by shape and element values with §2.4 missing-value equivalence rather than object identity, keeping `bool` strictly distinct from numerics and never coercing `ndarray` to `list`).
- **`accuracy`**:
  - When `checks` is provided: `1.0 - (len(union_failing_rows_accuracy) / len(df))` across `ranges` and `coordinates` checks (if none provided, `1.0`).
  - When `checks is None`: `1.0 - (non_finite_numeric_cells / total_numeric_cells)` over numeric columns (or `1.0` if no numeric columns exist).
- **`overall`**: `min(1.0, max(0.0, 0.40 * completeness + 0.35 * consistency + 0.25 * accuracy))`.

## 3. Canonical Domain Schemas for Phase 3 Use Cases

### 3.1 UC-1 Price Survey Schema (`UC-1`, `FR-X-03`, `CC-13`)

Minimum required input columns (before or after `snake_case_columns`):

| Column (normalized) | Logical type | Unit / convention | Required | Notes |
|---|---|---|---|---|
| `crop` | `"str"` | Source crop name (mapped to `crop_code` via `to_crop_code` once `G4` is resolved or with explicit `mapping`) | Yes | Non-empty string |
| `market` | `"str"` | Market name (normalized via `to_market` once `G4` is resolved or with explicit `reference`) | Yes | Non-empty string |
| `date` | `"datetime"` | UTC (`CC-12`) | Yes | Parsed via `parse_dates` |
| `price_xof` (or `price_<currency>`) | `"float"` | Explicit currency unit (`CC-13`) | Yes | Strictly `>= 0` in range validation |
| `unit` (or `mass_kg` / `price_xof_per_kg`) | `"str"` / `"float"` | Mass unit from `units-and-currencies.md` or converted kg column | Yes | Converted via `convert_units` |

Composite uniqueness key validated in `UC-1`: `("market", "crop", "date")` (`FR-DA-23`).

### 3.2 UC-10 Spatial / Location Quality Schema (`UC-10`, `FR-DA-22`, `FR-DA-36`)

| Column (normalized) | Logical type | Unit / CRS | Required | Notes |
|---|---|---|---|---|
| `lat` | `"float"` | Decimal degrees, WGS84 (`EPSG:4326`) | Yes (for spatial checks) | Checked against `[-90, 90]` and study area `lat_bounds` |
| `lon` | `"float"` | Decimal degrees, WGS84 (`EPSG:4326`) | Yes (for spatial checks) | Checked against `[-180, 180]` and study area `lon_bounds` |
| `geometry` | `object` (`shapely.geometry.Point \| None`) | WGS84 (`EPSG:4326`), `(lon, lat)` order | Optional (added by `add_geometry`) | `None` when `lat` or `lon` is missing |
