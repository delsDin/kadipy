# KadiPy v1.2.2 to v2.0.0 Migration Guide

This guide documents breaking changes and step-by-step migration patterns from KadiPy `v1.2.2` to KadiPy `v2.0.0` (see `ADR-0004` and `ADR-0006`).

> **Scope note:** KadiPy `v2.0.0` is being delivered incrementally across refactor phases. This document currently covers core infrastructure (Phase 2), the completed `kadi.io` module (Phase 3, lots T2 through T6), the functional `kadi.processing` submodules (`clean`, `validate`, `normalize`, `pipeline`; Phase 3, lots T7 through T10; built-in crop/market reference tables remain gated by `G4` / `DE-3`), the complete removal of legacy `kadi.kidas` (Phase 3, lot T11), and the `kadi.weather` v2.0.0 module (Phase 4, lots T0 through T9, including the retirement of legacy `kadi/weather/{data,phenology,hydrology,risk}.py` and promotion to `quality_validated` under T9.9 technical closure with reserves; see `docs/audit/phase-4/t9-closure-decision.md`). The section for `kadi.market` will be added in Phase 5.

## 1. Core Principles of KadiPy 2.0.0

- **No v1.x compatibility shims (`ADR-0004`):** Legacy stateful `*Source` classes (`Source`, `CSVSource`, `ExcelSource`, `JSONSource`, `NetCDFSource`, `APISource`) and deprecated `*DataSource` aliases (`DataSource`, `CSVDataSource`, `ExcelDataSource`, `JSONDataSource`, `NetCDFDataSource`, `APIDataSource`) are removed from `kadi.io` and the root `kadi` facade.
- **English-only public API (`ADR-0006`, `CC-11`):** All public function names, parameters, types, docstrings, and error messages are in English.
- **Zero import-time side effects (`CC-07`):** Importing `kadi` or `kadi.io` performs no disk I/O, no network requests, and no environment variable reads.
- **Structured exception hierarchy (`kadi.errors`):** Legacy `ReadError`, `WriteError`, and `ConnectError` are replaced by:
  - `ValidationError(message, argument=...)` for invalid caller arguments;
  - `ConfigurationError(message, key=..., extra=...)` for missing optional extras or invalid configuration (including non-HTTPS URLs);
  - `SourceUnavailableError(message, source=..., status_code=...)` for missing/unreadable files, unreachable endpoints, HTTP errors, or non-JSON API responses;
  - `DataError(message)` for malformed, empty, or non-tabular content.

## 2. Migrating `kadi.io` Local Readers and Writers

| v1.2.2 API | v2.0.0 Replacement | Key Behavioral Changes |
|---|---|---|
| `CSVSource(path).read()` | `kadi.io.read_csv(path)` | Deterministic auto-detection (UTF-8 / UTF-8-SIG / CP1252 / Latin-1, `,`/`;`/`\t`/`|`, `.`/`,`), strict `on_bad_lines="error"`, verbatim missing-value preservation. |
| `CSVSource(path).write(df)` | `kadi.io.write_csv(df, path)` | Pure function, UTF-8 without BOM, LF line endings, returns resolved `Path`. |
| `ExcelSource(path).read(sheet=...)` | `kadi.io.read_excel(path, sheet=...)` | Independent per-sheet header detection (`header="auto"`), true `.xlsx` merged-cell propagation only (no global `ffill`), `.xls` read-only via optional `kadipy[xls]`. |
| `ExcelSource(path).sheets()` | `kadi.io.list_sheets(path)` | Returns `tuple[str, ...]` in workbook order. |
| `ExcelSource(path).write(df)` | `kadi.io.write_excel(df, path)` | Writes `.xlsx` only (`.xls` writing is unsupported). |
| `JSONSource(path).read()` | `kadi.io.read_json(path, flatten=True)` | Strict RFC 8259 UTF-8 parsing, iterative flattening without exploding lists, key-collision detection (`DataError`), scalar root rejected with `ValidationError`. |
| `JSONSource(path).write(df)` | `kadi.io.write_json(df, path, orient="records")` | Atomic UTF-8 write supporting `records`, `index`, `columns`, `values`. |
| `NetCDFSource(path).read(...)` | `kadi.io.read_netcdf(path, ...)` | Lazy `xarray`/`netCDF4` imports (`kadipy[geo]`, `ADR-0010`), all variables preserved when `variable=None`, inclusive ascending/descending spatial slicing, UTC `time_bounds`, no implicit Benin bounding box. |
| `NetCDFSource(path).write(df)` | `kadi.io.write_netcdf(df, path, index_cols=...)` | Atomic write via `netcdf4`, lossless `Int64`/`UInt64` and string missing-value preservation. |
| Format-specific write | `kadi.io.write(df, target, format=...)` | Dispatches by extension or HTTPS URL; rejects contradicting `format` or inapplicable arguments. |
| `source.info()` | `kadi.io.info(path, sheet=0)` | Local files only; returns immutable `IOInfo` dataclass; streaming constant-memory row count for CSV and metadata-only inspection for NetCDF. |
| `source.ping()` | `kadi.io.ping(source, client=...)` | Non-raising boolean reachability check for local files and HTTPS URLs. |

## 3. Migrating from `APISource` to Stateless `read_api` / `write_api` (`ADR-0007`)

In `v1.2.2`, `APISource` was a stateful class that imported `requests` directly, owned its own retry loop and throttling state, allowed plain `http://`, and issued `HEAD` requests in `ping()`.

In `v2.0.0`, `kadi.io.api` is strictly stateless and transport-agnostic:

1. **HTTPS is mandatory (`CC-08`):** Non-HTTPS URLs raise `ConfigurationError(key="url")` in `read_api` / `write_api` and return `False` without network calls in `ping()`.
2. **Explicit client injection (`ADR-0007`):** Callers construct `Settings` and `HttpClient` explicitly and pass `client=...` to `read_api`, `write_api`, `write(..., format="api")`, and remote `ping()`. `kadi.io` never instantiates a hidden global client or reads environment variables implicitly.
3. **Transport policies live in `kadi._http`:** Timeouts (`CC-09`), bounded exponential retries on `GET` (`CC-10`), no automatic retries on `POST`, cross-origin secret stripping, and secret redaction (`CC-15`) are handled by `HttpClient`.
4. **Bearer authentication (`FR-IO-43`):** `token` is transmitted exclusively via the `Authorization: Bearer <token>` header and never placed in URLs, query parameters, payloads, logs, or exception messages.
5. **Container priority (`FR-IO-41`):** `read_api` inspects top-level JSON objects in strict priority order `data` -> `results` -> `items` -> `records` -> `features` before falling back to a single-row `DataFrame`.
6. **Strict JSON POST payload:** `write_api` sends a strict RFC 8259 JSON `records` array (omitting the DataFrame index) and raises `DataError` on non-finite floats, duplicate columns, or non-serializable objects instead of calling `str()` implicitly.
7. **`ping()` uses `GET` and `info()` is local-only:** `HttpRequester` exposes `get` and `post` only; `ping()` uses `GET` without enforcing a JSON `Content-Type`, and `info()` inspects local files only (rejecting URLs with `ValidationError`).

### Before (KadiPy v1.2.2)

```python
import os
import pandas as pd
from kadi.kidas.sources.api_source import APISource

api_token = os.environ["MY_API_TOKEN"]
source = APISource("https://api.example.org/v1/prices", token=api_token, rate_limit=5.0)

if source.ping():
    df = source.read(params={"crop": "maize"})
    source.write(pd.DataFrame({"crop": ["maize"], "price": [250]}))
```

### After (KadiPy v2.0.0)

```python
import os
import pandas as pd
import kadi
from kadi._http import HttpClient
from kadi.config import load as load_settings

api_token = os.environ["MY_API_TOKEN"]
settings = load_settings()

with HttpClient(settings) as client:
    endpoint = "https://api.example.org/v1/prices"
    if kadi.ping(endpoint, client=client, token=api_token, timeout_s=5.0):
        df = kadi.read_api(
            endpoint,
            client=client,
            params={"crop": "maize"},
            token=api_token,
            timeout_s=10.0,
        )
        ok = kadi.write_api(
            pd.DataFrame({"crop": ["maize"], "price": [250]}),
            endpoint,
            client=client,
            token=api_token,
            timeout_s=10.0,
        )
```

> **Security note:** Never hardcode tokens in source files and never print or log `api_token` or `headers`. Load credentials from environment variables or a secret manager and pass `token=...` directly to `read_api`, `write_api`, `write`, or `ping`.

### Substituting a Custom or Test HTTP Client

Because `read_api`, `write_api`, `write`, and `ping` depend only on the structural protocols `kadi.io.HttpRequester` and `kadi.io.HttpResponseLike`, tests and custom integrations can inject any lightweight object implementing `get(...)` and `post(...)` without importing `requests` or `kadi._http`.

## 4. Migrating from `kadi.kidas` to `kadi.processing` and `kadi.cache` (`ADR-0003`, `ADR-0004`, `ADR-0008`)

In `v1.2.2`, `kadi.kidas` exposed stateful classes (`Cleaner`, `Validator`, `Normalizer`, `Pipeline`, `Cache`), deprecated aliases (`DataCleaner`, `DataValidator`, `DataNormalizer`, `DataPipeline`, `DataCache`, `load_clean`, `load_and_clean`), implicit caching backed by `pickle` (`~/.kadi/kidas_cache/kidas_cache.db`), and hard-coded reference dictionaries.

In `v2.0.0`, `kadi.processing` provides pure, non-mutating functions and a declarative, serializable `Pipeline` without `pickle` or implicit side effects.

### 4.1 Function Mapping (`clean`, `validate`, `normalize`, `pipeline`)

| v1.2.2 API (`kadi.kidas`) | v2.0.0 Replacement (`kadi.processing`) | Key Behavioral Changes |
|---|---|---|
| `Cleaner().drop_dupes(df, ...)` | `kadi.processing.drop_duplicates(df, ...)` | Pure function returning `(DataFrame, int)` without mutating `df`. |
| `Cleaner().fill_missing(df, ...)` | `kadi.processing.impute(df, strategy=..., columns=...)` | Explicit strategy (`mean`, `median`, `ffill`, `drop`), returns `(DataFrame, int)`. |
| `Cleaner().remove_outliers(df, ...)` | `kadi.processing.drop_outliers(df, ...)` | Returns immutable `OutlierResult(cleaned, excluded, method, threshold)` without silent data loss. |
| `Cleaner().fix_dates(df, ...)` | `kadi.processing.parse_dates(df, columns=..., date_format=...)` | Explicit UTC parsing without mutating untouched columns. |
| `Cleaner().clean_text(df, ...)` | `kadi.processing.normalize_text(df, ...)` / `strip_chars(df, ...)` | Pure Unicode text normalization and explicit character stripping. |
| `Cleaner().clean(df, ...)` | `kadi.processing.clean(df, ...)` | Fixed deterministic order returning `(DataFrame, CleaningReport)`. |
| `Validator().check_*(df, ...)` | `check_schema`, `check_ranges`, `check_coordinates`, `check_unique`, `check_reference` | Pure checks returning immutable `CheckResult` with 0-based row positions and safe English messages (no raw cell values). |
| `Validator().quality_score(df)` | `kadi.processing.score(df, checks=...)` | Deterministic `QualityScore` (`0.40 * completeness + 0.35 * consistency + 0.25 * accuracy`). |
| `Validator().validate(df, ...)` | `kadi.processing.validate(df, ...)` | Returns `(ok, ValidationReport)` with optional `QualityScore`. |
| `Normalizer().norm_cols(df)` | `kadi.processing.snake_case_columns(df)` | ASCII NFKD normalization with explicit collision detection (`ValidationError`). |
| `Normalizer().convert_units(df, ...)` | `kadi.processing.convert_units(df, ...)` | Exact kilogram-base table, `float64` output, zero implicit rounding. |
| `Normalizer().convert_currency(df, ...)` | `kadi.processing.convert_currency(df, ..., rate=...)` | Explicit finite `rate > 0` required (zero implicit rates, zero network calls). |
| `Normalizer().std_crops(df, ...)` | `kadi.processing.to_crop_code(df, ..., mapping=...)` | Explicit `mapping` required while built-in tables are gated by `G4` / `DE-3` (`ConfigurationError(key="crops_reference")` if omitted). |
| `Normalizer().std_markets(df, ...)` | `kadi.processing.to_market(df, ..., reference=...)` | Explicit `reference` required while `G4` / `DE-3` is open; adds `market_lat` and `market_lon` `float64` columns. |
| `Normalizer().add_geometry(df, ...)` | `kadi.processing.add_geometry(df, lat_col=..., lon_col=...)` | Lazy `shapely` import (`kadipy[geo]`, `ADR-0010`), WGS84 `EPSG:4326` validation. |
| `Pipeline().load(...).add_step(...).run(cache=True)` | `kadi.processing.Pipeline(steps=[PipelineStep(...)]).run(source, cache=adapter)` | Declarative allowlisted steps, JSON-serializable (`to_dict` / `from_dict`), deterministic SHA-256 fingerprint, explicit `PipelineCachePort` injection. |

### 4.2 Migrating the Pipeline and Replacing Legacy `pickle` Cache (`ADR-0008`)

1. **No automatic migration or deletion of legacy `pickle` caches:** Legacy `~/.kadi/kidas_cache/kidas_cache.db` files created by `kadi.kidas.cache.Cache` use Python `pickle` and are intentionally **never** opened, deserialized, converted, or deleted automatically by KadiPy `v2.0.0`. Recompute results into `kadi.cache.CacheStore`, which serializes DataFrames using Arrow IPC (when `pyarrow` is installed) or canonical JSON `orient="table"` (`D-CACHE-01`). Users may manually back up and remove legacy `~/.kadi/kidas_cache/` files at their own discretion.
2. **Explicit cache injection via `CacheStorePipelineAdapter`:** `kadi.processing.Pipeline` never opens SQLite directly and never imports `kadi.cache`. Callers instantiate `kadi.cache.CacheStore` and wrap it with `kadi.cache.CacheStorePipelineAdapter`, then pass `cache=adapter` to `Pipeline.run(...)`.
3. **Deterministic invalidation:** Local file sources are hashed via streaming SHA-256 before cache lookup (modifying file bytes invalidates the cache automatically), Excel `read_params={"sheet": ...}` are included in the fingerprint so sheets never collide, and HTTPS API sources require an explicit `source_digest` whenever `cache` is provided. Tokens and headers are strictly excluded from fingerprints, cache keys, reports, and logs (`CC-15`).
4. **Validation failure policy:** A failed validation step (`ok=False` or `passed=False`) follows `step.on_error`: `"raise"` raises `DataError` immediately, whereas `"continue"` records a failed `StepReport` (with structured `validation` details), keeps the last valid DataFrame, sets `report.validation_ok = False`, and executes subsequent steps.
5. **`kadi.kidas` removed with no compatibility shims (`ADR-0003`, `ADR-0004`):** The legacy `kadi.kidas` package, its root exports (`Cleaner`, `Validator`, `Normalizer`, `Cache`, `Pipeline`), and its deprecated aliases (`DataCleaner`, `DataValidator`, `DataNormalizer`, `DataCache`, `DataPipeline`, `load_clean`, `load_and_clean`) have been removed. Importing `kadi.kidas` raises `ModuleNotFoundError`, and all production code under `kadi/` is verified by an AST security scan to contain zero `pickle` or unsafe deserialization calls. Built-in crop and market reference tables remain deferred under `G4` / `DE-3` (provide explicit `mapping` / `reference` arguments to `to_crop_code` / `to_market`).

### Before (KadiPy v1.2.2)

```python
from kadi.kidas import Pipeline

df, report = (
    Pipeline()
    .load("harvest_2024.xlsx", sheet="North")
    .add_step("norm_cols")
    .add_step("drop_dupes")
    .run(cache=True)
)
```

### After (KadiPy v2.0.0)

```python
from pathlib import Path
from kadi.cache import CacheStore, CacheStorePipelineAdapter
from kadi.processing import Pipeline, PipelineStep

pipeline = Pipeline(
    steps=[
        PipelineStep("normalize", "snake_case_columns"),
        PipelineStep("clean", "drop_duplicates"),
        PipelineStep(
            "validate",
            "check_ranges",
            params={"bounds": {"price": (0.0, 10000.0)}},
            on_error="continue",
        ),
    ],
    name="harvest_north",
)

with CacheStore(Path(".cache/kadi_v2.db")) as store:
    adapter = CacheStorePipelineAdapter(store)
    result = pipeline.run(
        "harvest_2024.xlsx",
        read_params={"sheet": "North"},
        cache=adapter,
        cache_ttl_s=3600.0,
    )
    df = result.data
    report = result.report
```

## 5. Migrating `kadi.weather` from `v1.2.2` to `v2.0.0` (`ADR-0004`, `ADR-0006`, `ADR-0010`)

In `v1.2.2`, `kadi.weather` exposed stateful legacy classes (`WeatherLoader`, `Phenology`, `Hydrology`, `Risk`), deprecated aliases (`WeatherSession`, `WeatherData`, `RiskIndicators`), French labels (`Sud`, `Centre`, `Nord`, `ferrugineux`, `manioc`, `deficit_eau`), implicit SQLite/JSON cache creation inside constructors, silent fallbacks (for example `0.0 mm` precipitation imputation, `"ferrugineux"` default soil, `0.5/0.5` Markov probabilities, CHIRPS fallback to Open-Meteo), and dictionary return values.

In `v2.0.0`, the legacy modules `kadi/weather/{data,phenology,hydrology,risk}.py` and all v1.x shims (`__getattr__`, `WeatherSession`, `WeatherData`, `RiskIndicators`, `historical`, `gdd`, `rain_prob`, `drought_index`) are removed. Importing those legacy submodules raises `ModuleNotFoundError`.

### 5.1 API and Behavior Mapping

| v1.2.2 API (`kadi.weather`) | v2.0.0 Replacement (`kadi.weather`) | Key Behavioral Changes |
|---|---|---|
| `Location(lat, lon, name)` (mutable, bbox, French zones) | `kadi.weather.Location(lat, lon, name)` | `@dataclass(frozen=True, slots=True)`, full UN SALB Benin ADM0 polygon pure-Python `covers` (`CR-0001`), English zones (`south`, `centre`, `north`) and regimes (`bimodal`, `transitional`, `unimodal`, `CR-0002`), zero constructor I/O (`FR-WE-70`). |
| `WeatherLoader` / `WeatherData` | `OpenMeteoProvider`, `ChirpsProvider`, `SoilGridsProvider`, `fetch_merged_history`, `build_daily_series`, `merge_precipitation_series`, `validate_weather_series`, `WeatherSeries` | Transport via `kadi._http.HttpClient`, cache via `kadi.cache.CacheStore` (zero `pickle`), Open-Meteo default, CHIRPS v3.0 opt-in behind `kadipy[geo]` (`ADR-0010`), SoilGrids outside `geo` with zero `"ferrugineux"` fallback, missing precipitation preserved as `NaN` (`CR-0003`), tabular payloads accessed via `.to_dataframe()`. |
| `Phenology.onset()` / `cessation()` / `gdd()` | `kadi.weather.onset(...)`, `cessation(...)`, `growing_degree_days(...)`, `CROP_PARAMS` | Pure functions returning frozen `OnsetResult`, `CessationResult`, `GDDResult`; progressive cumulative Walter-Anyadike (`bimodal`/`transitional`), invariant `cessation >= onset`, `reliable = (years_count >= 30)`, English crop names only (no `"manioc"` alias), optional `t_upper`, `DataError` on missing temperatures. |
| `Hydrology.et0_*` / `runoff_cn` / `compute_water_balance` | `et0_hargreaves`, `et0_penman_monteith`, `runoff`, `water_balance`, `water_balance_report`, `SOIL_PARAMS`, `CROP_KC`, `CROP_DEPLETION_FRACTION` | FAO-56 Penman-Monteith with explicit `elevation_m` and Eq. 39 net longwave radiation; FAO-56 Chapter 8 root-zone water balance (`RAW`, realized `Ks`, `ETa`, `unmet_etc_mm`, `deep_percolation_mm`, exact mass closure, pre-period AMC seeding, atomic `DataError` with ISO dates on missing data, `CR-0004`); English soil classes (`ferruginous`, `ferrallitic`, `sandy`, `loamy`) and stages (`initial`, `mid`, `end`). |
| `Risk.spi()` / `markov()` / `hurst()` / `rain_prob()` | `spi`, `drought_severity`, `markov_transitions`, `hurst_exponent`, `rain_probability`, `RainProbResult` | WMO-No. 1090 calendar-month stratified SPI (`window_months` in `1..24`, strict incomplete-month exclusion, `H(0) = q`), 7 symmetric McKee classes (`extremely_wet` to `extremely_dry`, `CR-0005`), vectorized R/S Hurst, experimental bounded rain-risk score (`DE-6-A`: `experimental=True`, `calibrated=False`, `event_aligned=False`, horizons `J+1..J+7`, no `0.5/0.5` fallback). |
| `Weather(...)` facade (`historical`, `gdd`, `rain_prob`, `loader`) | `kadi.weather.Weather(...)` (`location`, `forecast`, `history`, `onset`, `cessation`, `growing_degree_days`, `drought`, `rain_probability`, `water_balance`, `water_balance_report`, `locality_report`) | Zero I/O or cache creation in `__init__` (`FR-WE-70`), in-memory session reuse (`FR-WE-72`), structural conformance to `kadi._types.RainForecast`, immutable frozen result records (`FR-WE-74`), no `simulated` flag on production `Weather(...)`. |
| New in v2.0.0 (`UC-6`, `QU-1-A`) | `LocalityReport`, `locality_report`, `export_locality_report` | Offline locality summary with explicit `unavailable_indicators` degradation and CSV/JSON export via `kadi.io.write` including `simulated` and `input_provenance`. |
| New in v2.0.0 (`UC-8`, `CR-0006` / `QU-4-B`) | `kadi.weather.simulation.simulated_weather` (intentionally excluded from `kadi.weather.__all__`) | Dedicated offline training/demo entrypoint (`0` network, `0` persistent cache, `0` `geo`), deterministic local `default_rng` via `seed`, canonical `kadi-synthetic-weather` provenance, viral `simulated=True`. |

### 5.2 Optional Geospatial Extra (`ADR-0010`) and Scientific Reserves

1. **Unified `geo` extra:** Install `pip install "kadipy[geo]"` only when using `ChirpsProvider`, `read_netcdf`, `write_netcdf`, or `add_geometry`. Calling them without `geo` raises `ConfigurationError(..., extra="geo")`. Standard Open-Meteo, SoilGrids, phenology, hydrology, drought, locality reporting, and isolated simulation run without any geospatial package.
2. **Legacy caches untouched:** KadiPy `v2.0.0` never opens, migrates, or deletes legacy `~/.kadi/cache.db` or `~/.kadi/soilgrids_cache.json` files.
3. **Explicit scientific limits:** `CROP_PARAMS.gdd_required`, `SOIL_PARAMS`, and SCS-CN AMC thresholds remain explicitly marked as provisional pending Benin agronomist/pedologist (INRAB) validation; `rain_probability` remains flagged `experimental=True, calibrated=False, event_aligned=False` (`DE-6`) pending paired Beninese rain-gauge calibration.

### Before (KadiPy v1.2.2)

```python
from kadi.weather import Weather

w = Weather(lat=9.34, lon=2.63, name="Parakou")
gdd = w.gdd(crop="maize", start="2025-05-01")
bilan = w.water_balance(crop="maize", soil_type="ferrugineux")
risque = w.rain_prob(days=3)
```

### After (KadiPy v2.0.0)

```python
from kadi.weather import Weather, export_locality_report
from kadi.weather.simulation import simulated_weather

# Production workflow (zero I/O at construction; requires network or CacheStore)
w = Weather(lat=9.34, lon=2.63, name="Parakou")
gdd = w.growing_degree_days(crop="maize", start="2025-05-01", end="2025-08-28")
balance = w.water_balance(
    crop="maize", soil="ferruginous", start="2025-05-01", end="2025-08-28"
)
daily_df = balance.to_dataframe()
rain = w.rain_probability(days=3)

# Isolated offline training/demo workflow (explicit import outside kadi.weather.__all__)
demo = simulated_weather(lat=9.34, lon=2.63, name="Parakou", seed=42)
report = demo.locality_report(crops=("maize",), sowing_date="2025-05-15")
export_locality_report(report, "parakou_demo.json")
```
