# Public API and Architecture Contracts: `kadi.weather` (KadiPy 2.0.0)

| Field | Value |
|---|---|
| Status | Approved by maintainer (`2026-12-27`, Phase 4 T1 merged via PR #352 `c75576b` and PR #353 `ab50bf8`; `CR-0001`/`DC-WE-01` implemented in T2 PR #355 `34a5960`; `CR-0002`/`DC-WE-02` applied in PR #354 `e201b04`, `Location` implemented in PR #355 `34a5960` and `season` implemented in PR #362 `f5aa204`; `CR-0003`/`DC-WE-05` applied in PR #357 `3606709` and implemented in T3 PR #358 `9a12bc4`; T4 merged in PR #360 `b4433b6`; T5 merged in PR #362 `f5aa204`; `CR-0004`/`DC-WE-06` applied via PR #365 `bea7670` and implemented with `1A-i`/`2A`/`3A`/`4A` in T6 PR #364 `bb25898` and PR #366 `6cc2c36`; `CR-0005`/`DC-WE-03` applied via PR #367 `02fad73` and implemented in T7 PR #368 `ce27741` / PR #369 `267e2a5`, head `61947d9`, `17/17` blocking CI green + real-network job succeeded; `CR-0006`/`DC-WE-04` applied via PR #370 `4b7a2e0` and implemented with `Weather` facade, `report`, and `simulation` in T8 PR #371 `055b7b1`, head `6a83044`, `17/17` blocking CI green + real-network job succeeded; T9 final audit and legacy removal remain ahead; external expert reviews remain tracked in Section 19.2) |
| Target branch | `refactor/v2.0.0` |
| Input baseline SHA | `ab50bf8333a03f3e4a4af10badd6df408cc32a25` (PR #353 merged after PR #352 `c75576b`, PR #351 `38acd47`, and PR #350 `7aed7d1`) |
| Governing ADRs | `ADR-0001`, `ADR-0004`, `ADR-0005`, `ADR-0006`, `ADR-0010` (`D6`) |
| Governing requirements | `FR-WE-01` to `FR-WE-74` (50), `FR-MA-39` (1), `CC-01` to `CC-15` (13 applicable), `FR-X-01`, `FR-X-02`, `FR-X-05`, `FR-X-06`, `FR-X-07` |
| Governing use cases | `UC-2`, `UC-3`, `UC-5` (`RainForecast`), `UC-6`, `UC-8`, `UC-9` |

> **Governance note:** This document defines the target contracts for KadiPy `2.0.0` for Phase 4 (lots T2 to T8). All six Phase 4 Change Requests (`CR-0001`/`DC-WE-01` Benin ADM0 polygon, `CR-0002`/`DC-WE-02` `centre` -> `transitional` regime, `CR-0003`/`DC-WE-05` no zero-filling on missing precipitation, `CR-0004`/`DC-WE-06` FAO-56 Chapter 8 `RAW`, realized `Ks`, `ETa`, unmet evaporative demand, deep percolation, pre-period AMC seeding / neutral AMC II fallback, `ksat_mm_h` descriptor clarification, exact daily mass closure, and atomic missing-data rejection, `CR-0005`/`DC-WE-03` WMO-No. 1090 calendar-month SPI, strict incomplete-month exclusion, 7 McKee SPI classes, and strict Hurst missing-data rules, and `CR-0006`/`DC-WE-04` isolated simulation module `kadi.weather.simulation`, `QU-4-B`) have been approved, applied, and implemented through T2-T8 (`PR #354` to `PR #371`; Section 19.1). T9 final audit, physical legacy removal, and registry promotion remain ahead.

---

## 1. Status, Scope, Governing Requirements, and ADRs

`kadi.weather` provides agroclimatic data access, validated daily weather series construction, phenology, crop thermal time (GDD), hydrology and soil water balance, drought and short-term rain probability indicators, locality reporting, and an isolated offline simulation entrypoint for Benin.

### 1.1 Binding Architectural Decisions

- **`ADR-0001` (`D1`):** Importable package `kadi`, PyPI distribution `kadipy`.
- **`ADR-0004` (`D4`):** Clean API break from `v1.x`. Zero compatibility shims, zero deprecated parameter aliases (`latitude`, `longitude`, `cache_dir`, `window_months`, `months_back`), zero `__getattr__` lazy aliases, and zero legacy method wrappers (`historical`, `gdd`, `rain_prob`, `et0_fao56_penman`, `compute_water_balance`, `detect_zone`, etc.).
- **`ADR-0005` (`D5`):** Python `>=3.12` syntax (`from __future__ import annotations`, PEP 604 unions `X | Y`, PEP 695 `type` aliases, `mypy --strict`).
- **`ADR-0006` (`D8`):** All public identifiers, module names, parameter names, dataclass fields, DataFrame columns, docstrings (Google style), error messages, and technical contracts are in English.
- **`ADR-0010` (`D6-C`):** Open-Meteo is the default weather provider; CHIRPS v3.0 is strictly explicit and optional behind the unified extra `geo` (`xarray`, `netCDF4`, `shapely`, `rioxarray`, `rasterio`); SoilGrids is strictly separated from `geo` and uses only `kadi._http` and `kadi.cache.CacheStore`.

### 1.2 Binding Phase 4 T1 Decisions

| Decision | Approved choice | Normative impact |
|---|---|---|
| `D6` | `D6-C` (Open-Meteo default, CHIRPS v3.0 explicit behind `extra="geo"`, SoilGrids outside `geo`) | `ADR-0010` (maintainer `Accepted`; agronomist follow-up before T4); `pyproject.toml` updated post-T1 |
| `DE-1` | `DE-1-A` (full unsimplified UN SALB / HDX `cod-ab-ben` ADM0 polygon compiled in pure-Python constant module `_benin_boundary.py`, `CRS84`, pure-Python `covers`, `0` deg buffer, zero `shapely`, zero constructor file I/O; later `kadi.processing.check_coordinates` alignment planned) | Maintainer approved (geomatician follow-up optional); satisfies `FR-WE-02` & `FR-WE-70`; `CR-0001` (`DC-WE-01`) formally `approved` and `applied` in `EXIGENCE.md`, `USE-CASE.md`, and `traceability-matrix.csv` |
| `DE-2` | `DE-2A-2` (`transitional` regime for `centre`), Sivakumar + progressive cumulative Walter-Anyadike + `cessation >= onset` + `reliable >= 30y`, `DE-2C-3` (7 McKee SPI classes using `very_wet`), `DE-2D-1` (WMO-No. 1090 calendar-month SPI), GDD no-cap default + `t_upper` | Maintainer T1 direction approved (agronomist/climatologist follow-up open); `CR-0002` (`DC-WE-02`, `FR-WE-03`, `FR-WE-31`) implemented; `CR-0005` (`DC-WE-03`, `FR-WE-60` to `FR-WE-62`, `FR-WE-65`) applied (PR #367 `02fad73`) and implemented in T7 (PR #368 `ce27741`); WMO SPI-3 oracle `OR-WE-10` verified |
| `DE-6` | `DE-6-A` (experimental rain-risk score in `[0, 1]`, `experimental=True, calibrated=False, event_aligned=False`, `J+1..J+7`, combining Open-Meteo max-hourly `precipitation_probability_max` (`> 0.1 mm`) with pure daily-sum Markov $p_0 P^k$ (`>= min_mm`, default `1.0 mm`) via provisional horizon-decaying weights, frozen subclass `RainProbResult`) | Maintainer approved experimental score (empirical calibration, daily ensemble alignment, and climatologist sign-off open); satisfies `FR-WE-66`, `FR-WE-67`, `FR-MA-39` |
| `QU-1` | `QU-1-A` (CSV and JSON only in v2.0.0 via `LocalityReport` + `kadi.io.write`; HTML/PDF deferred) | Maintainer approved (field advisor follow-up post-v2.0.0); satisfies `FR-X-01`, `FR-X-05` |
| `QU-4` | `QU-4-B` (dedicated offline module `kadi.weather.simulation`, no `simulated` argument on production `Weather(...)`) | Maintainer approved; `CR-0006` (`DC-WE-04`, `FR-WE-73`, `UC-2` A3, `UC-8`) applied (PR #370 `4b7a2e0`) and implemented in T8 (PR #371 `055b7b1`, head `6a83044`); trainer follow-up remains `pending` |

---

## 2. Public API Inventory and Exact Signatures

### 2.1 Submodule Layout

```text
kadi/weather/
├── __init__.py      # Public API re-exports (no I/O or heavy third-party imports at import time)
├── _benin_boundary.py  # Internal compiled pure-Python tuple constants for UN SALB Benin ADM0 (zero runtime file I/O)
├── location.py      # Location, AgroclimaticZone, RainfallRegime, Benin ADM0 pure-Python covers check
├── providers.py     # WeatherProvider, ForecastProvider, SoilProvider protocols; OpenMeteoProvider, ChirpsProvider, SoilGridsProvider
├── series.py        # build_daily_series, merge_precipitation_series, validate_weather_series, WeatherSeries
├── season.py        # onset, cessation, OnsetResult, CessationResult
├── growth.py        # CROP_PARAMS, CropGrowthParams, growing_degree_days, GDDResult
├── water.py         # SOIL_PARAMS, CROP_KC, CROP_DEPLETION_FRACTION, et0_hargreaves, et0_penman_monteith, runoff, soil_parameters, crop_coefficient, crop_depletion_fraction, water_balance, water_balance_report, WaterBalanceResult, WaterBalanceReport
├── drought.py       # spi, drought_severity, markov_transitions, hurst_exponent, rain_probability, DroughtSeverity, SPIResult, MarkovResult, HurstResult, DailyRainProb, RainProbResult
├── report.py        # locality_report, export_locality_report, LocalityReport
├── simulation.py    # simulated_weather, SyntheticWeatherProvider (isolated training/demo entrypoint, QU-4-B)
└── session.py       # Weather facade conforming to kadi._types.RainForecast
```

### 2.2 Legacy-to-v2 Public Name Mapping (`ADR-0004`, `FR-WE-71`)

| Legacy v1.2.2 symbol | Target v2.0.0 symbol | Status |
|---|---|---|
| `Weather.historical()` / `WeatherSession` | `Weather.history(...)` / `Weather` | Renamed; v1 alias removed |
| `Weather.gdd()` / `Phenology.gdd()` | `Weather.growing_degree_days(...)` / `growth.growing_degree_days(...)` | Renamed; v1 alias removed |
| `Weather.rain_prob()` / `Risk.rain_prob()` | `Weather.rain_probability(...)` / `drought.rain_probability(...)` | Renamed; satisfies `RainForecast` |
| `Risk.markov()` | `drought.markov_transitions(...)` | Renamed; functional API |
| `Risk.hurst()` | `drought.hurst_exponent(...)` | Renamed; functional API |
| `Risk._severity()` | `drought.drought_severity(...)` | Promoted to public 7-class McKee function |
| `Hydrology.et0_fao56_penman()` | `water.et0_penman_monteith(...)` | Renamed; FAO-56 Eq. 6/17/19/37-39 fixed |
| `Hydrology.runoff_cn()` | `water.runoff(...)` | Renamed; SCS-CN AMC I/II/III |
| `Hydrology.soil_params()` | `water.soil_parameters(...)` | Renamed; English soil class keys |
| `Hydrology.crop_kc()` | `water.crop_coefficient(...)` | Renamed; stages `initial`, `mid`, `end` |
| `WeatherData` / `WeatherLoader` | `OpenMeteoProvider`, `ChirpsProvider`, `SoilGridsProvider` | Replaced by injected providers + `CacheStore` |

### 2.3 Target `kadi.weather.__all__`

```python
__all__ = [
    "CHIRPS_DEFAULT_AVAILABILITY_LAG_DAYS",
    "CHIRPS_V3_DAILY_RNL_URL",
    "CROP_DEPLETION_FRACTION",
    "CROP_KC",
    "CROP_PARAMS",
    "PROVISIONAL_FORECAST_WEIGHTS",
    "SOILGRIDS_CLASSIFICATION_URL",
    "SOIL_PARAMS",
    "WRB_TO_SOIL_CLASS",
    "AgroclimaticZone",
    "CessationResult",
    "ChirpsProvider",
    "CropGrowthParams",
    "CropStage",
    "DailyRainProb",
    "DroughtMethod",
    "DroughtResult",
    "DroughtSeverity",
    "ForecastProvider",
    "GDDResult",
    "HurstResult",
    "LocalityReport",
    "Location",
    "MarkovResult",
    "OnsetResult",
    "OpenMeteoProvider",
    "RainProbResult",
    "RainfallRegime",
    "SPIResult",
    "SoilClass",
    "SoilGridsProvider",
    "SoilParameters",
    "SoilProvider",
    "WaterBalanceReport",
    "WaterBalanceResult",
    "Weather",
    "WeatherProvider",
    "WeatherSeries",
    "WeatherSourceName",
    "build_daily_series",
    "cessation",
    "crop_coefficient",
    "crop_depletion_fraction",
    "drought_severity",
    "et0_hargreaves",
    "et0_penman_monteith",
    "export_locality_report",
    "fetch_merged_history",
    "growing_degree_days",
    "hurst_exponent",
    "locality_report",
    "markov_transitions",
    "merge_precipitation_series",
    "onset",
    "rain_probability",
    "runoff",
    "soil_parameters",
    "spi",
    "validate_weather_series",
    "water_balance",
    "water_balance_report",
]
```

> **Isolation rule (`QU-4-B`):** `simulated_weather` and `SyntheticWeatherProvider` live exclusively in `kadi.weather.simulation` and are **not** re-exported in `kadi.weather.__all__`, ensuring training/demo simulation requires an explicit import from `kadi.weather.simulation`.

### 2.4 Core Public Function and Method Signatures

```python
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import InitVar, dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Literal

import pandas as pd

from kadi._http import HttpClient
from kadi._types import DateInput, ProvenanceEntry, RainForecast, RainProbabilityResult
from kadi.cache import CacheStore
from kadi.config import Settings

type AgroclimaticZone = Literal["south", "centre", "north"]
type RainfallRegime = Literal["bimodal", "transitional", "unimodal"]
type WeatherSourceName = Literal["open-meteo", "chirps", "merged"]
type CropStage = Literal["initial", "mid", "end"]
type SoilClass = Literal["ferruginous", "ferrallitic", "sandy", "loamy"]
type DroughtMethod = Literal["spi", "markov", "hurst", "combined"]
type DroughtSeverity = Literal[
    "extremely_wet",
    "very_wet",
    "moderately_wet",
    "near_normal",
    "moderately_dry",
    "severely_dry",
    "extremely_dry",
]
```

**Location (`kadi.weather.location`):**
```python
@dataclass(frozen=True, slots=True)
class Location:
    lat: float
    lon: float
    name: str | None = None
    zone: AgroclimaticZone = field(init=False)
    regime: RainfallRegime = field(init=False)
```

**Series (`kadi.weather.series`):**
```python
def validate_weather_series(
    df: pd.DataFrame,
    *,
    require_temperature: bool = True,
    require_precipitation: bool = True,
) -> pd.DataFrame: ...

def build_daily_series(
    df: pd.DataFrame,
    location: Location,
    *,
    start: DateInput,
    end: DateInput,
    source: str,
    provenance: tuple[ProvenanceEntry, ...],
    max_gap_days: int = 3,
    unpublished_dates: tuple[date, ...] = (),
    simulated: bool = False,
) -> WeatherSeries: ...

def merge_precipitation_series(
    primary: WeatherSeries,
    secondary: WeatherSeries,
    *,
    primary_label: str = "chirps",
    secondary_label: str = "open-meteo",
) -> WeatherSeries: ...

def fetch_merged_history(
    location: Location,
    *,
    start: DateInput,
    end: DateInput,
    primary_provider: WeatherProvider,
    secondary_provider: WeatherProvider,
    ttl_s: float = 31_536_000.0,
) -> WeatherSeries: ...
```

**Season (`kadi.weather.season`):**
```python
def onset(
    precip_mm: pd.Series,
    location: Location,
    *,
    year: int | None = None,
    provenance: tuple[ProvenanceEntry, ...] = (),
    simulated: bool = False,
    sivakumar_start: tuple[int, int] = (5, 1),
    sivakumar_trigger_mm: float = 20.0,
    sivakumar_trigger_days: int = 3,
    sivakumar_dry_window_days: int = 30,
    sivakumar_max_dry_spell_days: int = 7,
    sivakumar_dry_day_mm: float = 1.0,
    walter_threshold_mm: float = 50.8,
    anyadike_fraction: float = 0.083,
) -> OnsetResult: ...

def cessation(
    precip_mm: pd.Series,
    location: Location,
    *,
    year: int | None = None,
    onset_result: OnsetResult | None = None,
    threshold_mm: float = 20.0,
    provenance: tuple[ProvenanceEntry, ...] = (),
    simulated: bool = False,
) -> CessationResult: ...
```

**Growth (`kadi.weather.growth`):**
```python
def growing_degree_days(
    temp_min_c: pd.Series,
    temp_max_c: pd.Series,
    crop: str,
    *,
    start: DateInput,
    end: DateInput,
    t_upper: float | None = None,
    provenance: tuple[ProvenanceEntry, ...] = (),
    simulated: bool = False,
) -> GDDResult: ...
```

**Water (`kadi.weather.water`):**
```python
def et0_hargreaves(
    temp_min_c: float,
    temp_max_c: float,
    day_of_year: int,
    lat_deg: float,
) -> float: ...

def et0_penman_monteith(
    temp_min_c: float,
    temp_max_c: float,
    wind_speed_m_s: float,
    solar_radiation_mj_m2: float,
    *,
    lat_deg: float,
    day_of_year: int,
    elevation_m: float,
    relative_humidity_pct: float | None = None,
    rh_min_pct: float | None = None,
    rh_max_pct: float | None = None,
) -> float: ...

def runoff(
    precip_mm: float,
    cn_amc2: float,
    *,
    prior_5d_precip_mm: float = 0.0,
) -> float: ...

def soil_parameters(soil: SoilClass | str) -> SoilParameters: ...

def crop_coefficient(crop: str, stage: CropStage | str) -> float: ...

def crop_depletion_fraction(
    crop: str,
    *,
    etc_mm: float | None = None,
) -> float: ...

def water_balance(
    series: pd.DataFrame,
    location: Location,
    *,
    crop: str,
    soil: SoilClass | SoilParameters,
    stage: CropStage = "mid",
    elevation_m: float | None = None,
    initial_deficit_mm: float = 0.0,
    stress_threshold: float = 0.5,
    depletion_fraction: float | None = None,
    prior_precip_mm: Sequence[float] | None = None,
    provenance: tuple[ProvenanceEntry, ...] = (),
    simulated: bool = False,
) -> WaterBalanceResult: ...

def water_balance_report(
    series: pd.DataFrame,
    location: Location,
    *,
    crops: Sequence[str],
    soil: SoilClass | SoilParameters,
    start: DateInput,
    end: DateInput,
    stage: CropStage = "mid",
    elevation_m: float | None = None,
    initial_deficit_mm: float = 0.0,
    stress_threshold: float = 0.5,
    depletion_fraction: float | None = None,
    prior_precip_mm: Sequence[float] | None = None,
    provenance: tuple[ProvenanceEntry, ...] = (),
    simulated: bool = False,
) -> WaterBalanceReport: ...
```

**Report (`kadi.weather.report`):**
```python
def locality_report(
    weather: Weather,
    *,
    crops: Sequence[str] = ("maize",),
    sowing_date: DateInput | None = None,
    reference_date: DateInput | None = None,
    spi_window_months: int = 3,
    forecast_days: int = 7,
    source: WeatherSourceName = "open-meteo",
) -> LocalityReport: ...

def export_locality_report(
    report: LocalityReport,
    path: str | Path,
    *,
    fmt: Literal["json", "csv"] | None = None,
) -> Path: ...
```

**Drought and Rain Probability (`kadi.weather.drought`):**
```python
def spi(
    precip_mm: pd.Series,
    *,
    window_months: int = 3,
    provenance: tuple[ProvenanceEntry, ...] = (),
    simulated: bool = False,
) -> SPIResult: ...

def drought_severity(spi_value: float) -> DroughtSeverity: ...

def markov_transitions(
    precip_mm: pd.Series,
    *,
    min_mm: float = 1.0,
    min_transitions: int = 30,
    provenance: tuple[ProvenanceEntry, ...] = (),
    simulated: bool = False,
) -> MarkovResult: ...

def hurst_exponent(
    precip_mm: pd.Series,
    *,
    max_window_days: int = 1095,
    provenance: tuple[ProvenanceEntry, ...] = (),
    simulated: bool = False,
) -> HurstResult: ...

def rain_probability(
    forecast: pd.DataFrame,
    historical_precip_mm: pd.Series,
    *,
    days: int = 1,
    min_mm: float = 1.0,
    daily_prob_threshold_mm: float | None = None,
    event_aligned: bool = False,
    forecast_weights: Mapping[int, float] | None = None,
    issue_date: DateInput | None = None,
    issued_at_utc: datetime | None = None,
    provenance: tuple[ProvenanceEntry, ...] = (),
    simulated: bool = False,
) -> RainProbResult: ...
```

**Facade (`kadi.weather.session`):**
```python
class Weather:
    def __init__(
        self,
        lat: float,
        lon: float,
        name: str | None = None,
        *,
        settings: Settings | None = None,
        cache: CacheStore | None = None,
        http_client: HttpClient | None = None,
        history_provider: WeatherProvider | None = None,
        forecast_provider: ForecastProvider | None = None,
        soil_provider: SoilProvider | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None: ...

    @property
    def location(self) -> Location: ...

    def forecast(
        self,
        days: int = 7,
        *,
        ttl_s: float = 86_400.0,
    ) -> WeatherSeries: ...

    def history(
        self,
        *,
        start: DateInput | None = None,
        end: DateInput | None = None,
        years: int = 30,
        source: WeatherSourceName = "open-meteo",
        ttl_s: float = 31_536_000.0,
    ) -> WeatherSeries: ...

    def onset(
        self,
        *,
        year: int | None = None,
        source: WeatherSourceName = "open-meteo",
    ) -> OnsetResult: ...

    def cessation(
        self,
        *,
        year: int | None = None,
        source: WeatherSourceName = "open-meteo",
    ) -> CessationResult: ...

    def growing_degree_days(
        self,
        crop: str,
        *,
        start: DateInput,
        end: DateInput,
        t_upper: float | None = None,
        source: WeatherSourceName = "open-meteo",
    ) -> GDDResult: ...

    def drought(
        self,
        *,
        method: DroughtMethod = "spi",
        window_months: int = 3,
        min_mm: float = 1.0,
        source: WeatherSourceName = "open-meteo",
    ) -> DroughtResult: ...

    def rain_probability(
        self,
        days: int = 1,
        *,
        min_mm: float = 1.0,
        forecast_weights: Mapping[int, float] | None = None,
        source: WeatherSourceName = "open-meteo",
    ) -> RainProbResult: ...

    def water_balance(
        self,
        *,
        crop: str,
        soil: SoilClass | SoilParameters | None = None,
        start: DateInput | None = None,
        end: DateInput | None = None,
        stage: CropStage = "mid",
        elevation_m: float | None = None,
        initial_deficit_mm: float = 0.0,
        stress_threshold: float = 0.5,
        depletion_fraction: float | None = None,
        prior_precip_mm: Sequence[float] | None = None,
        source: WeatherSourceName = "open-meteo",
    ) -> WaterBalanceResult: ...

    def locality_report(
        self,
        *,
        crops: Sequence[str] = ("maize",),
        sowing_date: DateInput | None = None,
        reference_date: DateInput | None = None,
        spi_window_months: int = 3,
        forecast_days: int = 7,
        source: WeatherSourceName = "open-meteo",
    ) -> LocalityReport: ...

    def water_balance_report(
        self,
        *,
        crops: Sequence[str],
        soil: SoilClass | SoilParameters | None = None,
        start: DateInput,
        end: DateInput,
        stage: CropStage = "mid",
        elevation_m: float | None = None,
        initial_deficit_mm: float = 0.0,
        stress_threshold: float = 0.5,
        depletion_fraction: float | None = None,
        prior_precip_mm: Sequence[float] | None = None,
        source: WeatherSourceName = "open-meteo",
    ) -> WaterBalanceReport: ...
```

---

## 3. `Weather` Constructor and Lifecycle Guarantees

### 3.1 Distinction Between `CC-07` and `FR-WE-70`

- **Import guarantee (`CC-07`):** Importing `kadi` or `kadi.weather` MUST perform zero network calls, zero filesystem reads/writes, zero environment reads, zero SQLite initialization, and zero eager imports of optional `geo` packages (`xarray`, `netCDF4`, `shapely`, `rioxarray`, `rasterio`).
- **Constructor guarantee (`FR-WE-70`):** Calling `Weather(lat, lon, name=None, ...)` validates `(lat, lon)` via `Location(lat, lon, name)` against immutable in-memory Python tuple constants from `kadi/weather/_benin_boundary.py` and stores injected references. Neither `Location(...)` nor `Weather(...)` opens, reads, or writes any file on disk. It MUST perform:
  - zero file reads (`open`, `Path.open`, `Path.read_text`, `json.load`, `importlib.resources`) and zero file writes;
  - zero HTTP requests;
  - zero SQLite database creation, cache initialization, or directory creation (never creating `~/.kadi/cache.db`);
  - zero SoilGrids queries;
  - zero environment variable lookups unless `settings` is lazily resolved on the first operational call.

### 3.2 Lazy Initialization, Session Caching, and No Redundant Calls

- **In-memory session history cache (`FR-WE-72`):** Historical series fetched via `history(...)` are cached inside the `Weather` instance keyed by `(source, start_date, end_date)`. Consecutive calls to `onset()`, `cessation()`, `growing_degree_days()`, `drought()`, and `water_balance()` over the same request range reuse the in-memory `WeatherSeries` without calling the provider again.
- **No unnecessary provider calls:**
  - `drought(method="spi" | "markov" | "hurst")` MUST NOT fetch forecasts.
  - Pure scalar functions (`et0_hargreaves`, `et0_penman_monteith`, `runoff`, `soil_parameters`, `crop_coefficient`, `drought_severity`) MUST NOT require a `Weather` instance, history, or SoilGrids.
  - `water_balance(crop=..., soil="loamy")` with an explicit `soil` argument MUST NOT call `SoilGridsProvider`. Only `soil=None` triggers lazy resolution via `SoilGridsProvider` (and raises `SourceUnavailableError` if unreachable, with zero fallback).
- **Parameter-safe isolation:** Passing a different `source`, `start`, `end`, `soil`, or `crop` to a method MUST NOT mutate or overwrite previously cached parameters or SoilGrids detections on the `Weather` instance.
- **No simulation switch on production `Weather(...)` (`QU-4-B`):** Production `Weather(...)` has no `simulated` argument. Simulation instances are constructed exclusively through `kadi.weather.simulation.simulated_weather(...)`.

---

## 4. Location and Geographic Scope (`DE-1`, `DE-2`)

### 4.1 Coordinate Validation (`FR-WE-01`, `FR-WE-02`)

1. Reject non-numeric, `bool`, `NaN`, `+inf`, and `-inf` inputs with `ValidationError(..., argument="lat" | "lon")`.
2. Validate global WGS84 range (`lat` in `[-90.0, 90.0]`, `lon` in `[-180.0, 180.0]`), raising `ValidationError(..., argument="lat" | "lon")` otherwise.
3. Validate study-area membership against the frozen **full unsimplified Benin national ADM0 boundary** (`DE-1-A`):
   - **Authoritative source:** HDX OCHA COD-AB Benin (`cod-ab-ben`, `ben_admin0.geojson`, source UN SALB / FAO GAUL edge-matched, `valid_from: 2023-06-01`, `updated: 2026-12-18`, `version: 1`).
   - **Packaging and zero runtime file I/O (`FR-WE-70`, `CC-07`):** Generated offline from `ben_admin0.geojson` in lot T2 and frozen as an internal pure-Python constant module `kadi/weather/_benin_boundary.py` exposing compiled immutable tuple rings (`BENIN_ADM0_RINGS: tuple[tuple[tuple[float, float], ...], ...]`) alongside attribution and provenance constants (`SOURCE`, `VERSION`, `UPDATED`, `LICENSE`, `SOURCE_SHA256`). Because coordinates live as compiled Python constants rather than a runtime data file read with `open()`/`json.load()`, both `Location(...)` and `Weather(...)` guarantee strictly zero file reads, zero writes, zero cache initialization, and zero network calls.
   - **CRS and axis order:** `urn:ogc:def:crs:OGC:1.3:CRS84` (WGS84 `EPSG:4326`), stored in `(longitude, latitude)` order inside `BENIN_ADM0_RINGS`; `Location(lat, lon)` accepts `(latitude, longitude)` and passes `(lon, lat)` to the spatial predicate.
   - **Geometry and predicate:** Full unsimplified `MultiPolygon` (`1` part, `0` holes, `8,864` vertices, valid, area `115,436.09 km^2`, envelope `lat [6.234061, 12.408611]`, `lon [0.774570, 3.851700]`), evaluated by a **pure-Python ray-casting + exact segment-inclusion predicate (`covers` semantics)** preceded by an envelope fast-reject check, with **zero buffer (`0.0 deg`)** and **zero `shapely` dependency**.
   - **Error diagnostic (`FR-WE-02`):** Out-of-study-area coordinates (including Paris, Lome, Aneho, Badagry, Lagos, Gaya, Diapaga, Gulf of Guinea, and swapped Benin coordinates such as `(2.4183, 6.3654)`) raise `ValidationError` naming `"lat"` / `"lon"` and stating that coordinates must lie inside the Benin national boundary (`WGS84`).

### 4.2 Static Agroclimatic Zoning (`FR-WE-03`, `DE-2A-2`, `DC-WE-02`)

`Location.zone` and `Location.regime` are purely static, deterministic functions of `lat` (zero I/O, distinct from observed seasonal climatology):

| Latitude interval (WGS84) | `zone` | `regime` | Climatological basis |
|---|---|---|---|
| `lat < 7.5` | `"south"` | `"bimodal"` | Sub-equatorial two-season climate (Boko 1988; Houndenou 1999) |
| `7.5 <= lat < 9.0` | `"centre"` | `"transitional"` | Central Benin transition belt (Zou-North / Collines; Yabi & Afouda 2012) |
| `lat >= 9.0` | `"north"` | `"unimodal"` | Sudanian / Sudano-Sahelian single-season climate (Boko 1988; INRAB) |

### 4.3 Immutability (`FR-WE-04`)

`Location` is `@dataclass(frozen=True, slots=True)`. Any attempt to reassign an attribute raises `FrozenInstanceError`.

---

## 5. Provider Protocols and Source-Specific Behavior

All providers are decoupled behind `Protocol` interfaces, carry zero domain science logic, accept an injected `HttpClient` (`kadi._http`), `CacheStore` (`kadi.cache`), and `clock`, and return normalized tabular/structured payloads with UTC `ProvenanceEntry`.

### 5.1 Provider Protocols

```python
class WeatherProvider(Protocol):
    source_name: str
    def fetch_history(
        self,
        location: Location,
        *,
        start: date,
        end: date,
        ttl_s: float = 31_536_000.0,
    ) -> WeatherSeries: ...

class ForecastProvider(Protocol):
    source_name: str
    def fetch_forecast(
        self,
        location: Location,
        *,
        days: int = 7,
        ttl_s: float = 86_400.0,
    ) -> WeatherSeries: ...

class SoilProvider(Protocol):
    source_name: str
    def fetch_soil_class(
        self,
        location: Location,
        *,
        ttl_s: float = 31_536_000.0,
    ) -> tuple[SoilClass, ProvenanceEntry]: ...
```

### 5.2 `OpenMeteoProvider` (Default Source, Base Install)

- **Endpoints (HTTPS only, `CC-08`):**
  - Forecast: `https://api.open-meteo.com/v1/forecast` (`FR-WE-10`, `FR-WE-11`).
  - Archive (ERA5): `https://archive-api.open-meteo.com/v1/archive` (`FR-WE-10`).
- **Requested daily variables:**
  - Forecast: `temperature_2m_min`, `temperature_2m_max`, `precipitation_sum`, `precipitation_probability_max` (horizon `forecast_days` in `[1, 16]`; `days < 1` or `days > 16` raises `ValidationError(..., argument="days")`, `FR-WE-11`; query timezone fixed to `"Africa/Porto-Novo"`). `precipitation_probability_max` (mapped to `precip_prob_pct`) is the daily maximum of hourly precipitation probabilities (`> 0.1 mm/h`), never a daily accumulation exceedance probability.
  - Archive: `temperature_2m_min`, `temperature_2m_max`, `precipitation_sum` by default (`include_penman_vars: bool = False` keyword-only option on `OpenMeteoProvider.fetch_history(...)`, keeping the `WeatherProvider` protocol unchanged). When `include_penman_vars=True`, additionally requests `shortwave_radiation_sum`, `wind_speed_10m_mean` (converted explicitly from `km/h` or `m/s` at 10 m to `m/s` at 2 m via FAO-56 Eq. 47: $u_2 = u_{10} \cdot 4.87 / \ln(67.8 \times 10 - 5.42)$), and `relative_humidity_2m_mean`.
- **Schema validation (`FR-WE-16`):** Missing required keys (`daily`, `time`, or requested arrays), duplicate or invalid ISO dates, non-contiguous forecast horizons, mismatched array lengths, non-numeric/non-finite entries, or non-JSON responses raise `SourceUnavailableError(..., source="open-meteo")` without caching or fallback.
- **Licensing disclosure:** ERA5 reanalysis data (ECMWF / Copernicus Climate Change Service) is licensed under CC BY 4.0; the hosted free Open-Meteo API tier is strictly restricted to non-commercial use (commercial deployments require an official Open-Meteo commercial API plan or a compliant AGPLv3 self-hosted deployment). Documentation must state this clearly.

### 5.3 `ChirpsProvider` (Explicit Optional Source Behind `extra="geo"`, `ADR-0010`)

- **Activation:** Only invoked when caller explicitly instantiates `ChirpsProvider` or invokes `fetch_merged_history(...)` / `source="chirps"` or `"merged"`.
- **Optional dependency gate (`FR-WE-13`, `ADR-0010`):** Lazily imports `rasterio` at call time (`fetch_history`). If missing, raises `ConfigurationError(..., key="rasterio", extra="geo")` before issuing any HTTP call.
- **Target official endpoint (`D6-C`):** CHC/UCSB CHIRPS v3.0 daily `rnl` GeoTIFFs (`CHIRPS_V3_DAILY_RNL_URL = "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/daily/final/rnl"`, public domain / CC BY 4.0; legacy `CHIRPS-2.0/` returns HTTP 404 and CHIRPS v2.0 production ends Dec 2026).
- **Publication lag rule (`FR-WE-12`):** Official CHIRPS v3.0 Final products are published in the third week of the following month (`CHIRPS_DEFAULT_AVAILABILITY_LAG_DAYS = 21` days after month end, configurable). Dates whose publication is not yet established are **strictly excluded** from the returned series and listed explicitly in `WeatherSeries.unpublished_dates` (never filled with `0.0` and never silently substituted by Open-Meteo).
- **NoData, CRS validation, and dry days (`CR-0003` / `DC-WE-05`):** Raster NoData (`-9999.0`), `NaN`, or negative fill pixels are converted to `NaN` (counted in `missing_precip_days`); dry days measured at `0.0 mm` are preserved. Every raster must declare a valid CRS: rasters with missing, empty, or untransformable CRS raise `SourceUnavailableError(..., source="chirps")`. For `EPSG:4326` (WGS84), `(loc.lon, loc.lat)` is indexed directly; for any other valid geographic (for example `EPSG:4269`) or projected (for example `EPSG:32631`) CRS, WGS84 coordinates are transformed explicitly into the dataset CRS via `rasterio.warp.transform` before checking bounds and indexing the pixel. Non-finite `+/-inf` pixels or transformed coordinates outside raster bounds raise `SourceUnavailableError(..., source="chirps")`.
- **No silent fallback (`CC-01`):** Network failure, HTTP 403/404/5xx, empty/oversized payload (`max_response_bytes = 64 MiB`), or corrupted GeoTIFF raises `SourceUnavailableError(..., source="chirps")` without caching or fallback. Requests exceeding `max_days_per_request` (default `92`) raise `ValidationError(argument="end")`.
- **Transport and cache alignment (`CC-08` to `CC-10`, `FR-WE-14`):** All HTTP requests run exclusively through `kadi._http.HttpClient` and decode in memory via `rasterio.io.MemoryFile` (zero disk GeoTIFFs, zero `/vsicurl/` bypass). Extracted daily values are cached per `(endpoint, lat, lon, date)` in `kadi.cache.CacheStore` (`namespace="weather.chirps.history"`, `schema_version="weather.chirps.v1"`, default `ttl_s = 31_536_000.0`, zero `pickle`). Daily CHIRPS v3.0 `rnl` combines pentadal CHIRPS totals with ERA5 daily disaggregation.

### 5.4 `SoilGridsProvider` (Base Install, Strictly Separated From `geo`, `ADR-0010`)

- **Endpoint:** `SOILGRIDS_CLASSIFICATION_URL = "https://rest.isric.org/soilgrids/v2.0/classification/query"` (CC BY 4.0) via `kadi._http.HttpClient`.
- **Zero `geo` dependency:** Consumes lightweight JSON (`~200 B`) with stdlib `json` only.
- **WRB-to-`SoilClass` mapping (`PARAM-WE-05`):** Immutable `WRB_TO_SOIL_CLASS: Mapping[str, SoilClass]` mapping 32 FAO/IUSS WRB Reference Soil Groups (supporting singular/plural ISRIC labels and WRB qualifiers) to canonical English `SoilClass` (`"ferruginous"`, `"ferrallitic"`, `"sandy"`, `"loamy"`).
- **No silent fallback (`CC-01`):** Replaces legacy silent `"ferrugineux"` fallback. Timeout, HTTP failure, malformed JSON, or unmapped/missing WRB class raises `SourceUnavailableError(..., source="soilgrids")` without caching.
- **Caching:** Cached in `CacheStore` under namespace `"weather.soilgrids"` (`schema_version="weather.soilgrids.v1"`) keyed by exact `(endpoint, lat, lon, number_classes)` with default `ttl_s = 31_536_000.0` (365 days), configurable per call.

---

## 6. Weather Time Series Schema and Canonical Units (`CC-13`)

Every weather tabular payload uses a daily `DatetimeIndex` named `"date"` (sorted ascending, unique daily timestamps, normalized to midnight) and canonical English column names with explicit units:

| Column name | Dtype | Unit | Physical domain (`FR-WE-22`) | Required in |
|---|---|---|---|---|
| `precip_mm` | `float64` | `mm/day` | `>= 0.0` (finite or `NaN`) | History, Forecast |
| `temp_min_c` | `float64` | `degC` | `[-5.0, 55.0]` (finite or `NaN`) | History, Forecast |
| `temp_max_c` | `float64` | `degC` | `[-5.0, 55.0]` and `>= temp_min_c` when both finite | History, Forecast |
| `temp_mean_c` | `float64` | `degC` | `(temp_min_c + temp_max_c) / 2.0` (`FR-WE-24`) | History, Forecast |
| `precip_prob_pct` | `float64` | `%` | `[0.0, 100.0]` (finite or `NaN`); Open-Meteo `v1/forecast` `precipitation_probability_max` ($\max_h P(\text{rain}_h > 0.1\text{ mm})$), never eligible for `event_aligned=True` | Forecast (Open-Meteo) |
| `daily_precip_prob_pct` | `float64` | `%` | `[0.0, 100.0]` (finite or `NaN`); daily accumulation exceedance probability $P(\sum_{h=0}^{23} \text{rain}_h \ge \text{daily\_prob\_threshold\_mm})$ from a documented daily ensemble or calibrated model | Optional (required for `event_aligned=True`) |
| `relative_humidity_pct` | `float64` | `%` | `[0.0, 100.0]` (finite or `NaN`) | Optional (PM ET0) |
| `wind_speed_m_s` | `float64` | `m/s` (at 2 m) | `>= 0.0` (finite or `NaN`) | Optional (PM ET0) |
| `solar_radiation_mj_m2` | `float64` | `MJ/m^2/day` | `>= 0.0` (finite or `NaN`) | Optional (PM ET0) |
| `source` | `string` / `object` | identifier | Non-empty source tag per day (`FR-WE-23`) | History, Merged |

- **Non-mutation guarantee:** All functions in `kadi.weather.series`, `season`, `growth`, `water`, and `drought` treat caller-supplied `pd.DataFrame` and `pd.Series` as immutable and never mutate them in place.

---

## 7. Date, Time, and Timezone Conventions (`CC-12`)

- **Accepted date inputs (`DateInput`):** ISO-8601 `str` (`"YYYY-MM-DD"` or ISO datetime), `datetime.date`, or `datetime.datetime`. Invalid formats or `start > end` raise `ValidationError`.
- **Two distinct temporal concepts:**
  1. **Observation / forecast calendar dates (`date`):** Local calendar day of Benin (`Africa/Porto-Novo`, UTC+1, no DST; represented as timezone-naive normalized `datetime64[ns]` calendar dates in daily indices or `datetime.date` on result records). Date ranges `[start, end]` are **closed (inclusive on both endpoints)**.
  2. **Retrieval and issuance timestamps (`fetched_at_utc`, `issued_at_utc`, `generated_at_utc`):** Strictly timezone-aware `datetime` normalized to `datetime.UTC` (`CC-12`, enforced by `ProvenanceEntry.__post_init__`).
- **Leap years:** Calendar month lengths (`29` days in February on leap years) and day-of-year (`1..366`) are preserved natively without forcing `365`-day or `30`-day month approximations.
- **No premature rounding:** Intermediate scientific computations retain full IEEE-754 `float64` precision. Display rounding is never applied before oracle comparisons or downstream equations.

---

## 8. Missing Data, Validation, and Continuity Rules (`FR-WE-20` to `FR-WE-24`)

- **Daily continuity (`FR-WE-20`):** `build_daily_series` reindexes onto a complete daily calendar grid `pd.date_range(start, end, freq="D")` with no missing dates and no duplicate dates.
- **Physical validation (`FR-WE-22`):** Any finite temperature outside `[-5.0, 55.0] degC`, any `temp_min_c > temp_max_c`, any negative `precip_mm`, any `+/-inf`, any `relative_humidity_pct` outside `[0.0, 100.0]`, or any negative `wind_speed_m_s` / `solar_radiation_mj_m2` raises `ValidationError` naming the offending column/argument.
- **Temperature gap filling (`FR-WE-21`):** Consecutive interior missing runs of length `1..3` days (`max_gap_days=3`) in `temp_min_c` and `temp_max_c` are filled independently by linear interpolation between flanking valid observations; runs of `>= 4` consecutive missing days and leading/trailing edge gaps remain completely `NaN` (no partial interpolation). `WeatherSeries.filled_temp_gap_days` counts the number of **distinct calendar days** on which at least one temperature column (`temp_min_c` or `temp_max_c`) was interpolated (`0 <= filled_temp_gap_days <= len(df)`). `temp_mean_c` is computed as `(temp_min_c + temp_max_c) / 2.0` (`FR-WE-24`) after gap handling.
- **Precipitation gap policy (`CR-0003` / `DC-WE-05` on `FR-WE-21`, formally approved and applied `2026-12-28`, and `CR-0004` / `DC-WE-06` on `FR-WE-54`, `FR-WE-58`):** Missing precipitation values (`NaN`) are **never** filled with `0.0`, regardless of gap length (`1..3` days or `>= 4` days), and are counted in `WeatherSeries.missing_precip_days`. Unpublished CHIRPS dates are strictly excluded and listed in `WeatherSeries.unpublished_dates` (`FR-WE-12`). In downstream root-zone water balance (`water_balance`, `water_balance_report`), any missing precipitation (`NaN`), missing required variable (`temp_min_c`, `temp_max_c`, or Penman-Monteith inputs when `elevation_m` is set), or calendar gap is rejected atomically before any reservoir state update via `DataError` (`CC-02` counts plus affected ISO dates `YYYY-MM-DD` in the message), preserving the strict distinction between a dry day (`0.0 mm`) and an unavailable observation (`NaN`).

---

## 9. Provenance Records and Source Fusion (`CC-05`, `CC-06`, `FR-WE-23`)

- Every provider fetch produces an immutable `kadi._types.ProvenanceEntry(source=..., simulated=..., fetched_at_utc=...)`.
- Every `kadi.weather` result dataclass exposes:
  - `simulated: bool`
  - `input_provenance: tuple[ProvenanceEntry, ...]`
- **Viral simulation propagation (`CC-05`):** Whenever multiple inputs are combined (series fusion, `rain_probability`, `water_balance`, `locality_report`), `result.simulated = any(entry.simulated for entry in combined_provenance) or any_input_simulated`.
- **Multi-source fusion (`FR-WE-23`):** `merge_precipitation_series(primary, secondary)` keeps `primary` (`"chirps"`) wherever `primary` has a valid non-missing observation, falls back to `secondary` (`"open-meteo"`) only when fusion was explicitly requested by the caller (`source="merged"`), records the exact winning source tag day-by-day in column `source`, preserves `unpublished_dates`, and concatenates both `input_provenance` tuples without deduplicating distinct retrieval timestamps.

---

## 10. Scientific Algorithms and Parameter References

| Domain | Function | Governing formula / method | Primary scientific reference | Key parameters and constraints |
|---|---|---|---|---|
| Unimodal onset (`FR-WE-30`) | `onset` (`north`) | First day `t >= May 1` with 3-day sum `>= 20.0 mm` and no dry spell (`< 1.0 mm/d`) `> 7` consecutive days in next `30` days | Sivakumar (1988), *Agric. Forest Meteorol.* 42(4), 295-305 | All thresholds explicit parameters; windows containing `NaN` never trigger; `None` if absent (`FR-WE-32`) |
| Bimodal / transitional onset (`FR-WE-31`, `DC-WE-02`) | `onset` (`south`, `centre`) | Progressive cumulative Walter (`>= 50.8 mm`) and Anyadike (`>= 8.3%` of window total) hybrid midpoint on `S1` (`Jan 1..Jul 31`) and `S2` (`Aug 1..Dec 31`) | Walter (1967), *Nigerian Geogr. J.* 10, 123-128; Anyadike (1993), *Int. J. Climatol.* 13(5), 567-580 | Fixes legacy non-cumulative month test; returned in `(S1, S2)` order; `onset_2=None` allowed (`FR-WE-32`) |
| Cessation (`FR-WE-34`, `FR-WE-35`) | `cessation` | Backward cumulative sum from window end (`Jul 31` for S1, `Dec 31` for S2/unimodal): last date with remaining rain `>= 20.0 mm` | `EXIGENCE.md` `FR-WE-34`, `FR-WE-35` | Strict invariant `cessation >= onset` (else `None`); `duration_days = (cessation - onset).days` or `None` |
| Climatological reliability (`FR-WE-36`) | `onset`, `cessation` | Count of complete calendar years `years_count` | WMO climatological normal standard (30 years) | `reliable = (years_count >= 30)`; computes without blocking when `< 30` |
| Thermal time (`FR-WE-40` to `44`) | `growing_degree_days` | `sum(max(0.0, (tmin + tmax) / 2.0 - Tbase))` (optional `t_upper: float \| None = None` cap before mean) | McMaster & Wilhelm (1997), *Agric. Forest Meteorol.* 87, 291-300 | `pct_cycle = min(100.0, 100.0 * gdd / gdd_required)`; stages: `vegetative` (`<= 60%`), `flowering` (`60 < pct <= 90%`), `maturity` (`> 90%`); `DataError` on absent temps vs `0.0` below `Tbase` |
| Reference ET0 (Hargreaves, `FR-WE-50`) | `et0_hargreaves` | `0.408 * 0.0023 * Ra * (Tmean + 17.8) * sqrt(max(0, Tmax - Tmin))` | Allen et al. (1998), FAO-56 Eq. 52 (with Eqs. 21-25 for `Ra`) | Clamped `>= 0.0`; validated against `water_balance_invariants_oracle.json` (`sum=543.3461`) |
| Reference ET0 (Penman-Monteith, `FR-WE-51`, `52`) | `et0_penman_monteith` | Full daily FAO-56 Penman-Monteith (`G = 0`, explicit `elevation_m`, `P` Eq. 7, `gamma` Eq. 8, `delta` Eq. 13, `es` Eqs. 11-12, `ea` Eq. 17 or Eq. 19, `Rso` Eq. 37, `Rns` Eq. 38, `Rnl` Eq. 39) | Allen et al. (1998), FAO-56 Eq. 6 & Example 18 (Uccle, `3.88` -> `3.9 mm/day`) | Fixes legacy hardcoded `z=200 m` and `rnl=0.2*Rs`; validates `RH` in `[0, 100]` and `wind_speed_m_s >= 0` (`ValidationError`) |
| Runoff (`FR-WE-56`, `CR-0004` / `DC-WE-06`) | `runoff` | SCS-CN with AMC I (`< 12.5 mm`), AMC II (`[12.5, 35.5]`), AMC III (`> 35.5 mm`), `S = 25400/CN - 254`, `Ia = 0.2*S` | USDA-SCS (1972) / NEH-4; Mishra & Singh (2003) | `0.0` when `precip_mm <= Ia`; in daily `water_balance` / `water_balance_report`, optional `prior_precip_mm` (`0..5` finite daily totals `>= 0.0 mm`) or automatic extraction of contiguous finite pre-`start` days seeds the 5-day AMC window, defaulting to neutral AMC II (`cn_amc2`) whenever `< 5` antecedent days are known |
| Water balance (`FR-WE-54`, `55`, `58`, `CR-0004` / `DC-WE-06`) | `water_balance`, `crop_depletion_fraction` | FAO-56 Ch. 8 daily root-zone balance: `p_i = clip(p_base + 0.04*(5.0 - ETc_i), 0.10, 0.80)`, `RAW_i = p_i * TAW`, `D_ref = max(0, dr_prev - P_eff)`, `Ks_eq84 = 1.0` if `D_ref <= RAW_i` else `max(0, (TAW - D_ref) / (TAW - RAW_i))`, realized `Ks = min(Ks_eq84, (reserve_prev + P_eff) / ETc)` when `ETc > 0` (else `Ks_eq84`), `ETa = Ks * ETc`, `unmet_etc = ETc - ETa`, `DP = max(0, P_eff - ETa - dr_prev)`, `dr = dr_prev - P_eff + ETa + DP`, `reserve = TAW - dr`, `stress_index = 1.0 - Ks` | Allen et al. (1998), FAO-56 Ch. 8 (Eqs. 81, 83, 84, 85, 88 & Table 22 Footnotes 2 & 4) | `CROP_DEPLETION_FRACTION` (`maize=0.55`, `rice=0.20` with Footnote 4 saturation caveat, `cassava=0.35` Year 1, `sorghum=0.55`, `tomato=0.40`), optional `depletion_fraction` override in `(0.0, 1.0)`, optional `prior_precip_mm` (`0..5` days); `SoilParameters.ksat_mm_h` (`FR-WE-53`) is a normative soil physical descriptor not consumed by daily SCS-CN / FAO-56 Ch. 8 equations; strict atomic completeness check before reservoir state update (`DataError` identifying missing ISO dates on empty series, calendar gaps, or `NaN` precip/weather inputs, never imputing `0.0 mm`); exact mass closure `reserve_i - reserve_prev == P_eff - ETa - DP`, `ETa == Ks * ETc`, `ETc == ETa + unmet_etc`, `unmet_etc == stress_index * ETc`, `reserve + deficit == TAW`, `0 <= deficit <= TAW` |
| SPI (`FR-WE-60` to `62`, `DE-2C-3`, `DE-2D-1`, `CR-0005` / `DC-WE-03`) | `spi`, `drought_severity` | **WMO-No. 1090 calendar-month stratified** `window_months`-month totals (integer `window_months` in `[1, 24]`, standard scales `1, 3, 6, 12`), Gamma MLE (`floc=0`), `H(x) = q + (1 - q) * G(x)` (`H(0) = q`), `norm.ppf(clip(H, 1e-6, 1-1e-6))` | McKee et al. (1993); WMO (2012), *SPI User Guide* (`WMO-No. 1090`) | `>= 30` complete occurrences of target calendar month, `>= 10` positive totals, and non-degenerate Gamma fit (`DataError` otherwise); strictly excludes incomplete calendar months (missing days or `NaN`, never imputing `0.0`); 7 exact McKee categories |
| Markov (`FR-WE-63`, `64`) | `markov_transitions` | First-order 2-state chain (`wet` if `precip_mm >= min_mm`, else `dry`) over valid adjacent pairs | Gabriel & Neumann (1962) | Pairs with `NaN` skipped; each row sums to `1.0` when observed; `DataError` if transitions `< min_transitions` |
| Hurst (`FR-WE-65`, `CR-0005` / `DC-WE-03`) | `hurst_exponent` | Rescaled range (R/S) log-log regression over non-overlapping complete blocks (`min_w=10`, geometric growth `1.5`) | Hurst (1951); Mandelbrot & Wallis (1969) | Daily reindex when `DatetimeIndex` (never dropping dates or imputing `0.0`), skips blocks containing `NaN` or zero std; minimum `100` finite observations and `>= 3` valid scales (`DataError`); clamped to `[0.01, 0.99]` |

### 10.1 Exact 7-Class McKee SPI Boundaries (`DE-2C-3`, `DC-WE-03`)

| `DroughtSeverity` | Mathematical interval | Boundary behavior |
|---|---|---|
| `"extremely_wet"` | `SPI >= 2.0` | `2.0 -> "extremely_wet"` |
| `"very_wet"` | `1.5 <= SPI < 2.0` | `1.5 -> "very_wet"` |
| `"moderately_wet"` | `1.0 <= SPI < 1.5` | `1.0 -> "moderately_wet"` |
| `"near_normal"` | `-1.0 < SPI < 1.0` | `0.0 -> "near_normal"` |
| `"moderately_dry"` | `-1.5 < SPI <= -1.0` | `-1.0 -> "moderately_dry"` |
| `"severely_dry"` | `-2.0 < SPI <= -1.5` | `-1.5 -> "severely_dry"` |
| `"extremely_dry"` | `SPI <= -2.0` | `-2.0 -> "extremely_dry"` |

Any non-finite `spi_value` (`NaN`, `+inf`, `-inf`) or `bool` raises `ValidationError(..., argument="spi_value")`.

---

## 11. Result Records and Immutability Rules (`FR-WE-74`)

All public result models are `@dataclass(frozen=True, slots=True)` with immutable collections (`tuple`, `MappingProxyType` or read-only views). No result model exposes a direct mutable `pd.DataFrame` or `pd.Series` public attribute: tabular payloads (`WeatherSeries`, `WaterBalanceResult`) are copied into private internal slots at construction and exposed **exclusively** as fresh deep copies via `.to_dataframe()`, symmetric with `LocalityReport.to_dataframe()`. No single generic dict-wrapper replaces specialized result types.

```python
@dataclass(frozen=True, slots=True)
class WeatherSeries:
    data: InitVar[pd.DataFrame]
    location: Location
    start_date: date
    end_date: date
    source: str
    unpublished_dates: tuple[date, ...]
    filled_temp_gap_days: int
    missing_precip_days: int
    simulated: bool
    input_provenance: tuple[ProvenanceEntry, ...]
    _data: pd.DataFrame = field(init=False, repr=False, compare=False)

    def __post_init__(self, data: pd.DataFrame) -> None:
        object.__setattr__(self, "_data", data.copy(deep=True))

    def to_dataframe(self) -> pd.DataFrame:
        return self._data.copy(deep=True)

    def __eq__(self, other: object) -> bool: ...  # compares all public fields and self._data.equals(other._data)

@dataclass(frozen=True, slots=True)
class OnsetResult:
    onset_1: date | None
    onset_2: date | None
    year: int
    algorithm: Literal["sivakumar", "walter_anyadike"]
    zone: AgroclimaticZone
    regime: RainfallRegime
    years_count: int
    reliable: bool
    simulated: bool
    input_provenance: tuple[ProvenanceEntry, ...]

@dataclass(frozen=True, slots=True)
class CessationResult:
    cessation_1: date | None
    cessation_2: date | None
    duration_days_1: int | None
    duration_days_2: int | None
    year: int
    total_rainfall_mm: float
    zone: AgroclimaticZone
    regime: RainfallRegime
    years_count: int
    reliable: bool
    simulated: bool
    input_provenance: tuple[ProvenanceEntry, ...]

@dataclass(frozen=True, slots=True)
class CropGrowthParams:
    crop: str
    t_base_c: float
    gdd_required: float
    t_upper_c: float | None
    source: str

@dataclass(frozen=True, slots=True)
class GDDResult:
    crop: str
    start_date: date
    end_date: date
    gdd_accumulated: float
    gdd_required: float
    t_base_c: float
    t_upper_c: float | None
    pct_cycle: float
    stage: Literal["vegetative", "flowering", "maturity"]
    simulated: bool
    input_provenance: tuple[ProvenanceEntry, ...]

@dataclass(frozen=True, slots=True)
class SoilParameters:
    soil_class: SoilClass
    taw_mm: float
    cn_amc2: float
    ksat_mm_h: float  # Normative soil physical descriptor (FR-WE-53); not consumed by daily SCS-CN / FAO-56 Ch. 8 equations
    source: str

@dataclass(frozen=True, slots=True)
class WaterBalanceResult:
    daily: InitVar[pd.DataFrame]
    crop: str
    soil: SoilParameters
    et0_method: Literal["hargreaves", "penman_monteith"]
    total_precip_mm: float
    total_effective_precip_mm: float
    total_et0_mm: float
    total_etc_mm: float
    total_eta_mm: float
    total_unmet_etc_mm: float
    total_deep_percolation_mm: float
    mean_stress_index: float
    stress_days: int
    stress_threshold: float
    simulated: bool
    input_provenance: tuple[ProvenanceEntry, ...]
    _daily: pd.DataFrame = field(init=False, repr=False, compare=False)

    def __post_init__(self, daily: pd.DataFrame) -> None:
        object.__setattr__(self, "_daily", daily.copy(deep=True))

    def to_dataframe(self) -> pd.DataFrame:
        return self._daily.copy(deep=True)

    def __eq__(self, other: object) -> bool: ...  # compares all public fields and self._daily.equals(other._daily)

# Canonical daily columns of WaterBalanceResult.to_dataframe() (CR-0004 / DC-WE-06):
# precip_mm, runoff_mm, effective_precip_mm, et0_mm, etc_mm, raw_mm, ks,
# eta_mm, unmet_etc_mm, deep_percolation_mm, deficit_mm, reserve_mm, stress_index

@dataclass(frozen=True, slots=True)
class WaterBalanceReport:
    location: Location
    start_date: date
    end_date: date
    stress_threshold: float
    stress_days_by_crop: Mapping[str, int]
    results_by_crop: Mapping[str, WaterBalanceResult]
    simulated: bool
    input_provenance: tuple[ProvenanceEntry, ...]

@dataclass(frozen=True, slots=True)
class SPIResult:
    spi: float
    severity: DroughtSeverity
    window_months: int
    reference_month: int
    sample_years: int
    zero_probability: float
    precip_total_mm: float
    simulated: bool
    input_provenance: tuple[ProvenanceEntry, ...]

@dataclass(frozen=True, slots=True)
class MarkovResult:
    p_dry_dry: float
    p_dry_wet: float
    p_wet_dry: float
    p_wet_wet: float
    min_mm: float
    transitions_count: int
    simulated: bool
    input_provenance: tuple[ProvenanceEntry, ...]

@dataclass(frozen=True, slots=True)
class HurstResult:
    hurst_exponent: float
    sample_days: int
    max_window_days: int
    simulated: bool
    input_provenance: tuple[ProvenanceEntry, ...]

@dataclass(frozen=True, slots=True)
class DroughtResult:
    method: DroughtMethod
    spi: SPIResult | None
    markov: MarkovResult | None
    hurst: HurstResult | None
    simulated: bool
    input_provenance: tuple[ProvenanceEntry, ...]
```

#### Tabular DataFrame Immutability Contract (`WeatherSeries` and `WaterBalanceResult`)

1. **No public mutable `DataFrame` attributes:** Neither `WeatherSeries` nor `WaterBalanceResult` exposes a `.data` or `.daily` attribute on instances (`hasattr(series, "data") is False`, `hasattr(balance, "daily") is False`). Tabular payloads are accepted via `InitVar[pd.DataFrame]` at construction and stored exclusively in private slots (`_data`, `_daily`).
2. **Defensive copy on construction:** `__post_init__` deep-copies the input frame (`copy(deep=True)`). Mutating the caller's original `DataFrame` after constructing `WeatherSeries` or `WaterBalanceResult` never alters the stored payload.
3. **Defensive copy on `.to_dataframe()`:** Calling `.to_dataframe()` on `WeatherSeries`, `WaterBalanceResult`, or `LocalityReport` always returns a fresh deep copy (`copy(deep=True)`). Mutating the returned frame (for example `df.loc[:, "precip_mm"] = 0.0` or `df.loc[:, "deficit_mm"] = 0.0`) never alters the originating result object, subsequent `.to_dataframe()` calls, or any cached `Weather` in-memory session series (`FR-WE-72`).
4. **Value equality on tabular results:** `__eq__` on `WeatherSeries` and `WaterBalanceResult` compares all public fields together with `DataFrame.equals(...)` on the internal frame, preventing both pandas' ambiguous-truth-value `ValueError` and false equality when tabular contents differ.

### 11.1 Locality Report Schema (`UC-6`, `FR-X-01`, `FR-X-05`, `QU-1-A`)

```python
@dataclass(frozen=True, slots=True)
class LocalityReport:
    location: Location
    generated_at_utc: datetime
    reference_date: date
    period_start: date | None
    period_end: date | None
    onset: OnsetResult | None
    cessation: CessationResult | None
    gdd: Mapping[str, GDDResult]
    spi: SPIResult | None
    rain_probability: RainProbResult | None
    unavailable_indicators: Mapping[str, str]
    simulated: bool
    input_provenance: tuple[ProvenanceEntry, ...]

    def to_dict(self) -> dict[str, object]: ...
    def to_dataframe(self) -> pd.DataFrame: ...
```

- **Partial output semantics (`UC-E6-a`, `UC-E6-b`):** If an optional component fails (for example forecast endpoint unavailable while history succeeds, or history too short for SPI), `locality_report` sets that field to `None`, records the exact error class and reason in `unavailable_indicators[indicator_name]`, and never substitutes fallback numbers.
- **Supported export formats (`QU-1-A`):** **CSV and JSON only** in v2.0.0 via `export_locality_report(report, path)` delegating to `kadi.io.write` (JSON default for lossless nested structure; CSV flat summary table with explicit units, `simulated`, and serialized `input_provenance`). HTML and PDF formats are explicitly deferred beyond v2.0.0.
- **Reproducibility (`CC-14`, `FR-X-06`):** Two executions with identical inputs produce identical JSON and CSV payloads excluding `generated_at_utc` (and identical byte-for-byte when an explicit `clock` is injected).

---

## 12. Forecast Probability and `RainForecast` Conformance (`DE-6-A`, `FR-MA-39`)

### 12.1 Structural Conformance Without Modifying `kadi._types`

`kadi._types` (Phase 2, `quality_validated`) defines:
- `RainProbabilityResult(tomorrow: float, days: int, simulated: bool, input_provenance: tuple[ProvenanceEntry, ...])`
- `RainForecast.rain_probability(days: int = 1) -> RainProbabilityResult`

`kadi.weather.drought` defines a concise **frozen subclass** (`RainProbResult`, using `"prob"` in weather-owned type names to avoid verbose identifiers, while preserving the method name `rain_probability` mandated by `kadi._types.RainForecast`, `FR-WE-66`, `FR-WE-71`, and `FR-MA-39`). Both `isinstance(res, RainProbabilityResult)` and `isinstance(weather, RainForecast)` return `True` without modifying `kadi/_types.py` or introducing any dependency on `kadi.market`:

```python
@dataclass(frozen=True, slots=True)
class DailyRainProb:
    horizon_days: int            # 1..7 (J+1..J+7)
    valid_date: date             # issue_date + timedelta(days=horizon_days)
    prob: float                  # Experimental rain-risk score in [0.0, 1.0] (calibrated daily prob only when event_aligned and calibrated are True)
    forecast_prob: float | None  # Forecast input in [0.0, 1.0] (from precip_prob_pct or daily_precip_prob_pct), None if missing
    markov_prob: float           # Pure Markov k-step daily-sum prob P(daily_sum >= min_mm) in [0.0, 1.0]
    forecast_weight: float       # Effective weight applied to forecast term

@dataclass(frozen=True, slots=True)
class RainProbResult(RainProbabilityResult):
    horizons: tuple[DailyRainProb, ...] = ()
    min_mm: float = 1.0
    issued_at_utc: datetime | None = None
    method: str = "experimental_open_meteo_max_hourly_markov_score"
    forecast_event: str = "max_hourly_gt_0.1mm"
    markov_event: str = field(init=False)
    event_aligned: bool = False
    calibrated: bool = False
    experimental: bool = True

    def __post_init__(self) -> None:
        """Validate bounds, derive markov_event, and enforce alignment invariants."""
        RainProbabilityResult.__post_init__(self)
        if (
            isinstance(self.min_mm, bool)
            or not math.isfinite(self.min_mm)
            or self.min_mm <= 0.0
        ):
            raise ValueError(
                f"RainProbResult.min_mm must be finite and > 0.0, got {self.min_mm}."
            )
        derived_markov_event = f"daily_sum_ge_{float(self.min_mm)}mm"
        object.__setattr__(self, "markov_event", derived_markov_event)
        if self.event_aligned and self.forecast_event != derived_markov_event:
            raise ValueError(
                "RainProbResult.event_aligned=True requires forecast_event == markov_event "
                f"(got forecast_event={self.forecast_event!r}, "
                f"markov_event={derived_markov_event!r})."
            )
```

> **Slots compatibility note:** Because `RainProbResult` uses `@dataclass(frozen=True, slots=True)`, calling `RainProbabilityResult.__post_init__(self)` explicitly (rather than zero-argument `super().__post_init__()`) guarantees portable execution of the base validation across Python 3.12, 3.13, and 3.14, followed by `RainProbResult`'s own invariants, while preserving dataclass immutability via `object.__setattr__`.

Examples of deterministic `markov_event` synchronization with `min_mm`:
- `min_mm = 1.0` -> `markov_event == "daily_sum_ge_1.0mm"`
- `min_mm = 2.5` -> `markov_event == "daily_sum_ge_2.5mm"`
- `min_mm = 5.0` -> `markov_event == "daily_sum_ge_5.0mm"`

#### Error Contract: Public Input Validation (`ValidationError`) vs Direct Construction Invariants (`ValueError`)

The validation responsibilities are strictly partitioned according to the parameters actually exposed by each public interface, while `RainProbResult` independently enforces defensive dataclass invariants:

1. **`drought.rain_probability(...)` (`ValidationError`, full functional interface):**
   Validates caller-supplied arguments and input data **before** constructing `RainProbResult`, raising `ValidationError` on any violation:
   - `days`: integer in `1..7` (rejecting `bool`);
   - `min_mm`: finite numeric value `> 0.0` (rejecting `bool`);
   - `forecast_weights` (when provided): keys covering `1..days`, finite non-negative numeric values in `[0.0, 1.0]` (rejecting `bool`);
   - forecast probability values (in `precip_prob_pct` in default mode, or `daily_precip_prob_pct` when `event_aligned=True`): finite values must lie in `[0.0, 100.0]` (out-of-range finite values raise `ValidationError`; missing / `NaN` / non-finite entries are excluded per `FR-WE-67` without inflating risk to `1.0`);
   - when `event_aligned=True` (exclusively on `drought.rain_probability(...)`):
     - `daily_prob_threshold_mm` must be provided as a finite numeric value `> 0.0` (rejecting `bool`) and equal to `min_mm` (`math.isclose(daily_prob_threshold_mm, min_mm, rel_tol=0.0, abs_tol=1e-9)`);
     - `daily_precip_prob_pct` column must be present in `forecast`;
     - `provenance` must be non-empty, fail-closed: it must include at least one recognized daily-sum ensemble or calibrated daily forecast source (`"open-meteo-ensemble-daily"`, `"ecmwf-ens-daily"`, `"noaa-gefs-daily"`, `"meteo-benin-daily-calibrated"`) and must not include any Open-Meteo `v1/forecast` max-hourly source (`"open-meteo"`, `"open-meteo-forecast"`, `"open-meteo-v1-forecast"`); any unrecognized, arbitrary, or historical-only source is rejected;
     - forecast event and Markov event must be demonstrably compatible (`forecast_event == markov_event`); any input frame or metadata that cannot demonstrate event alignment is rejected with `ValidationError`.
2. **`Weather.rain_probability(...)` (`ValidationError`, facade interface):**
   Signature remains unchanged:
   `(self, days: int = 1, *, min_mm: float = 1.0, forecast_weights: Mapping[int, float] | None = None, source: WeatherSourceName = "open-meteo") -> RainProbResult`.
   Validates **exclusively** its four exposed parameters before delegating, raising `ValidationError` on any violation:
   - `days`: integer in `1..7` (rejecting `bool`);
   - `min_mm`: finite numeric value `> 0.0` (rejecting `bool`);
   - `forecast_weights` (when provided): keys covering `1..days`, finite non-negative numeric values in `[0.0, 1.0]` (rejecting `bool`);
   - `source`: must be an allowed `WeatherSourceName` (`"open-meteo"`, `"chirps"`, or `"merged"`).
   - `Weather.rain_probability(...)` does **not** expose and is **not** responsible for validating `daily_prob_threshold_mm`, `daily_precip_prob_pct`, daily-sum forecast provenance, or `event_aligned`.
   - **Mandatory facade invariant:** `Weather.rain_probability(...)` **always** returns a `RainProbResult` with `event_aligned=False` (alongside `experimental=True`, `calibrated=False`). It never implicitly enables aligned mode or claims a daily-sum probability that was not explicitly supplied and validated.
3. **`RainProbResult(...)` direct construction (`ValueError`, defensive dataclass invariants):**
   Protects its structural invariants independently of the caller:
   - base `RainProbabilityResult` invariants (`tomorrow` outside `[0.0, 1.0]` or `days < 1`), explicitly enforced via `RainProbabilityResult.__post_init__(self)`;
   - `min_mm` non-finite, `<= 0.0`, or `bool`;
   - `event_aligned=True` with incompatible events (`forecast_event != markov_event`, where `markov_event` is always derived from `min_mm`).

| Situation | Expected exception |
|---|---|
| Invalid argument or non-compliant forecast input in `drought.rain_probability(...)` | `ValidationError` |
| Invalid exposed argument (`days`, `min_mm`, `forecast_weights`, `source`) in `Weather.rain_probability(...)` | `ValidationError` |
| Direct `RainProbResult(...)` construction with invalid `min_mm` (or invalid base `tomorrow` / `days`) | `ValueError` |
| Direct `RainProbResult(...)` construction with `event_aligned=True` and `forecast_event != markov_event` | `ValueError` |

### 12.2 Scientific Semantics, `event_aligned` Requirements, and Guarantees (`DE-6-A`)

1. **Non-equivalence of Open-Meteo max-hourly probability and daily-sum Markov probability:**
   - Open-Meteo `v1/forecast` daily `precipitation_probability_max` (column `precip_prob_pct`, `%` in `[0.0, 100.0]`) represents $\max_{h \in \{0..23\}} P(\text{rain}_h > 0.1\text{ mm})$, the maximum across the 24 hours of a day of the probability that a **single hour** receives $> 0.1\text{ mm}$.
   - The Markov chain evaluates the **daily accumulation event** $P\left(\sum_{h=0}^{23} \text{rain}_h \ge \text{min\_mm}\right)$ (default agronomic wet-day threshold `min_mm = 1.0` mm, finite and `> 0.0`, else `ValidationError`), systematically encoded on every result as `markov_event = f"daily_sum_ge_{float(min_mm)}mm"`.
   - **Critical probability-theory limitation:** Even if `min_mm` were set to `0.1 mm`, matching the numeric threshold does **not** make the two probabilistic events equivalent: $\max_{h} P(\text{rain}_h > 0.1\text{ mm}) \le P(\bigcup_h \{\text{rain}_h > 0.1\text{ mm}\}) \le P(\sum_h \text{rain}_h \ge 0.1\text{ mm})$, and hourly rain events are temporally correlated across convective storms. Consequently, `precip_prob_pct` from `v1/forecast` MUST NEVER be treated as equivalent to a daily-sum exceedance probability.
2. **Default experimental mode and facade invariant (`event_aligned=False`, `experimental=True`, `calibrated=False`):**
   - `Weather.rain_probability(days=1, *, min_mm=1.0, forecast_weights=None, source="open-meteo")` consumes Open-Meteo `v1/forecast` (`precip_prob_pct`), validates **only** its four exposed parameters (`days`, `min_mm`, `forecast_weights`, `source`) with `ValidationError`, does **not** accept `daily_prob_threshold_mm`, `daily_precip_prob_pct`, daily forecast provenance, or `event_aligned`, and **always** returns a result with `event_aligned=False`, `experimental=True`, and `calibrated=False`. It never implicitly activates aligned mode or claims a daily-sum probability.
   - Its output (as well as `drought.rain_probability(..., event_aligned=False)`) is explicitly classified as an **experimental bounded rain-risk score in `[0.0, 1.0]`**, **not** a calibrated joint probability over a single event, carrying `forecast_event="max_hourly_gt_0.1mm"` and `markov_event=f"daily_sum_ge_{float(min_mm)}mm"` (for example `"daily_sum_ge_1.0mm"` when `min_mm=1.0`, `"daily_sum_ge_5.0mm"` when `min_mm=5.0`).
   - `RainProbResult.tomorrow` (`horizons[0].prob`) remains strictly bounded in `[0.0, 1.0]`, satisfying the structural `RainForecast` contract (`FR-MA-39`) while allowing downstream consumers (`kadi.market`) to inspect `experimental`, `calibrated`, `event_aligned`, `forecast_event`, and `markov_event`.
3. **Strict requirements for `event_aligned=True` (exclusively on functional API `drought.rain_probability(...)`):**
   - Validating `daily_prob_threshold_mm`, `daily_precip_prob_pct`, daily-sum provenance, and event compatibility belongs **exclusively** to `drought.rain_probability(...)`. Activating `event_aligned=True` is permitted **only** when ALL of the following input requirements are verified:
     - **Input variable and range:** `forecast` MUST contain the dedicated column **`daily_precip_prob_pct`** (Section 6, `float64`, `%` with finite values validated in `[0.0, 100.0]`, `NaN` handled per item 5), NOT the Open-Meteo max-hourly column `precip_prob_pct`.
     - **Explicit matching threshold:** `daily_prob_threshold_mm` MUST be provided as a finite float `> 0.0` (rejecting `bool`) matching `min_mm` (`math.isclose(daily_prob_threshold_mm, min_mm, rel_tol=0.0, abs_tol=1e-9)`).
     - **Documented daily provenance (fail-closed allow-list):** `provenance` MUST be non-empty, MUST contain at least one recognized daily-sum ensemble or calibrated daily forecast source whose daily accumulation semantics are explicitly documented (`"open-meteo-ensemble-daily"`, `"ecmwf-ens-daily"`, `"noaa-gefs-daily"`, `"meteo-benin-daily-calibrated"`), and MUST NOT contain an Open-Meteo `v1/forecast` max-hourly source (`"open-meteo"`, `"open-meteo-forecast"`, `"open-meteo-v1-forecast"`). Any undocumented, arbitrary, or historical-only source (for example `"chirps"`, `"soilgrids"`, `"kadi-synthetic-weather"`, or an unrecognized custom label) is rejected with `ValidationError(..., argument="provenance")`.
     - **Derived event labels and compatibility:** `forecast_event` is constructed automatically as `f"daily_sum_ge_{float(daily_prob_threshold_mm)}mm"`, verified equal to `markov_event = f"daily_sum_ge_{float(min_mm)}mm"`.
   - **Rejection on non-compliant inputs (`ValidationError` before result construction):** If any requirement above is missing, inconsistent, or fails to demonstrate event alignment (missing `daily_precip_prob_pct`, finite probability outside `[0.0, 100.0]`, `daily_prob_threshold_mm is None` or `!= min_mm`, empty `provenance`, unrecognized/historical-only source, or max-hourly Open-Meteo source), `drought.rain_probability(..., event_aligned=True)` MUST raise `ValidationError` before instantiating `RainProbResult` and MUST NEVER silently emit `event_aligned=True`. Direct invalid construction of `RainProbResult(...)` independently enforces defensive invariants with `ValueError` (Section 12.1). Even when `event_aligned=True`, `calibrated` remains `False` and `experimental` remains `True` until empirical calibration is validated (Section 19.2).
4. **Strict horizons (`days` in `1..7`):** `days < 1`, `days > 7`, or `isinstance(days, bool)` raises `ValidationError(..., argument="days")`. Horizon `k` corresponds strictly to `issue_date + timedelta(days=k)` (`J+1` = tomorrow, never `J+0` today).
5. **Missing forecast values (`FR-WE-67`):** Finite forecast probability values outside `[0.0, 100.0]` raise `ValidationError`. If a day's forecast probability is `NaN`/non-finite, it is excluded (`forecast_prob=None`) and never inflates risk to `1.0` (that day falls back explicitly to `markov_prob` with `forecast_weight=0.0`, while keeping `forecast_prob=None` visible in `DailyRainProb`).
6. **Pure Markov propagation:** Computes transition matrix `P` via `markov_transitions(historical_precip_mm, min_mm=min_mm)` and propagates pure multi-step probabilities `p_markov(k) = (p_0 @ P**k)[wet]` from the last valid observed day. Never feeds the blended score back into `current_p_wet`. Never uses a silent `0.5/0.5` fallback (`DataError` if historical transitions `< 30`).
7. **Provisional horizon-decaying weights (`DE-6-A`):**
   - `PROVISIONAL_FORECAST_WEIGHTS: Mapping[int, float]` defaults to `w_fc(k) = 0.85 - 0.075 * (k - 1)`:
     `{1: 0.85, 2: 0.775, 3: 0.70, 4: 0.625, 5: 0.55, 6: 0.475, 7: 0.40}`, with `w_markov(k) = 1.0 - w_fc(k)`.
   - Caller may override via `forecast_weights` (validated with `ValidationError`: keys covering `1..days`, finite non-negative numeric values in `[0.0, 1.0]`, rejecting `bool`).
   - **Path to `event_aligned=True` and `calibrated=True`:** Replacing `v1/forecast` `precip_prob_pct` with `daily_precip_prob_pct` derived from daily ensemble members (for example Open-Meteo Ensemble API `P_ens(daily_sum >= min_mm)`), followed by chronological horizon-by-horizon calibration (Brier score, ECE, log-loss) against paired Beninese rain-gauge observations and climatologist sign-off (Section 19.2).

---

## 13. Simulation Mode and Reproducibility (`QU-4-B`, `UC-8`, `DC-WE-04`)

### 13.1 Isolated Entrypoint

Production `Weather(...)` exposes **no** `simulated` flag. Training, demonstrations, and offline deterministic scenarios use the dedicated module `kadi.weather.simulation`:

```python
def simulated_weather(
    lat: float,
    lon: float,
    name: str | None = None,
    *,
    seed: int | None = None,
    clock: Callable[[], datetime] | None = None,
) -> Weather: ...
```

### 13.2 Non-Negotiable Safety Invariants

1. **Zero network and zero persistent cache:** `SyntheticWeatherProvider` never constructs or calls `kadi._http.HttpClient` and never reads from or writes to `kadi.cache.CacheStore`.
2. **Deterministic reproducibility:** Uses a local `numpy.random.default_rng(...)` (never mutating global `np.random` state). When an explicit integer `seed` is passed, generation is bit-identical across runs for the same `(seed, lat, lon, dates)`. When `seed is None` (default), a fresh `numpy.random.SeedSequence()` is created and its resolved integer entropy is exposed on the provider (`provider.seed`) for inspection and replay.
3. **Physical validity:** Generated series obey `FR-WE-22` bounds (`temp_min_c <= temp_max_c` within `[-5.0, 55.0]`, `precip_mm >= 0.0`, `precip_prob_pct` in `[0.0, 100.0]`) and follow zone-appropriate seasonality (`south` bimodal, `centre` transitional, `north` unimodal).
4. **Canonical provenance and viral flagging (`CC-05`, `CC-06`):** Every generated payload carries `ProvenanceEntry(source="kadi-synthetic-weather", simulated=True, fetched_at_utc=...)`. All downstream methods and CSV/JSON exports carry `simulated=True`. Combining a real input with a simulated input forces `simulated=True`.
5. **No automatic activation (`CC-01`):** A real `Weather(...)` call failing on network or missing cache raises `SourceUnavailableError` and never switches to `SyntheticWeatherProvider`.

---

## 14. Error Taxonomy and No-Fallback Policy (`kadi.errors`)

All errors raised by `kadi.weather` inherit exclusively from `kadi.errors.KadiError` (zero imports from legacy `kadi.exceptions`).

| Condition | Exception class | Required diagnostic attributes |
|---|---|---|
| Out-of-range WGS84 or outside Benin ADM0 polygon (`FR-WE-01`, `02`) | `ValidationError` | `argument="lat"` or `"lon"` (message specifies Benin WGS84 study area) |
| Invalid `days` (`<1` or `>16` forecast; `<1` or `>7` rain prob), `min_mm <= 0`, `window_months` outside `[1, 24]`, invalid `source`, `method`, `stage`, `crop`, `soil`, non-finite SPI, `RH` outside `[0, 100]`, `wind_speed_m_s < 0`, out-of-range temperature/negative precip (`FR-WE-22`, `43`, `52`, `53`, `57`, `60`, `62`) | `ValidationError` | `argument=<param_name>` (listing accepted values for closed sets such as crops, soils, stages) |
| Empty series, missing temperatures for GDD (`FR-WE-44`), empty/incomplete water-balance series (missing required columns, calendar gaps, or `NaN` observations such as missing `precip_mm`, never assimilated to `0.0 mm`, blocked before any reservoir state update, `FR-WE-58`, `CR-0004`), `< 30` complete target-month windows, `< 10` positive sums, or degenerate/constant/non-convergent Gamma fit for SPI (`FR-WE-61`, `CR-0005`), `< 30` Markov transitions, `< 100` finite days or `< 3` valid R/S scales for Hurst | `DataError` | `required_count`, `available_count`, `missing_count` whenever countable (`CC-02`); for `water_balance` / `water_balance_report` incomplete series, message also identifies affected chronological ISO dates (`YYYY-MM-DD`, up to 10 dates then `... (+N more)`) while keeping `kadi.errors.DataError` signature unchanged |
| HTTP timeout, DNS/TLS error, HTTP 4xx/5xx after retries, malformed provider JSON/schema (`FR-WE-16`), CHIRPS unavailable, SoilGrids unavailable or unmapped | `SourceUnavailableError` | `source="open-meteo" \| "chirps" \| "soilgrids"`, `status_code` when HTTP |
| Missing `geo` optional dependency when calling CHIRPS (`FR-WE-13`), non-HTTPS endpoint URL (`CC-08`), invalid `Settings` | `ConfigurationError` | `key=<package_or_setting>`, `extra="geo"` for missing optional deps |
| Attempt to mutate a frozen result or `Location` (`FR-WE-04`) | `dataclasses.FrozenInstanceError` | Standard Python `AttributeError` subclass |

**Strict no-fallback rule (`CC-01`):** No method may substitute default soil `"ferruginous"`, `0.5/0.5` Markov probabilities, synthetic weather, `0.0` for unpublished CHIRPS dates, or `1.0` for unknown `Kc` stages.

---

## 15. Cache, TTL, Network, and Retry Behavior (`FR-WE-14`, `FR-WE-15`, `CC-08` to `CC-10`)

- **Unified cache (`kadi.cache.CacheStore`):**
  - Replaces legacy SQLite `WeatherLoader` cache and `~/.kadi/soilgrids_cache.json`.
  - Lazily instantiated on first operational call (never in `Weather.__init__`, `FR-WE-70`).
  - Deterministic keys via `build_cache_key(namespace, parts)` with explicit `schema_version` (`"weather.open_meteo.v1"`, `"weather.chirps.v1"`, `"weather.soilgrids.v1"`). Open-Meteo keys distinguish `endpoint`, `lat`, `lon`, `days` (forecast) or `(start, end)` (history), requested `variables`, and `timezone` without exposing secrets; each cached Open-Meteo entry is stored as a single atomic RFC 8259 JSON record alongside its UTC `ProvenanceEntry(source="open-meteo", simulated=False, fetched_at_utc=...)`.
  - Zero `pickle` serialization (uses `CacheStore` Arrow IPC / JSON).
  - **Default TTLs (`FR-WE-14`, `FR-WE-15`), all overridable per call:**
    - Forecast (`"weather.open_meteo.forecast"`): `86_400.0 s` (24 hours).
    - Historical (`"weather.open_meteo.history"`, `"weather.chirps.history"`): `31_536_000.0 s` (365 days).
    - SoilGrids (`"weather.soilgrids"`): `31_536_000.0 s` (365 days).
  - Injectable `clock: Callable[[], datetime]` passed into `CacheStore` for deterministic TTL tests.
- **Unified HTTP transport (`kadi._http.HttpClient`):**
  - HTTPS-only including redirects (`CC-08`).
  - Explicit per-call timeout from `Settings.http_timeout_s` (`30.0 s` default, `CC-09`).
  - Bounded exponential-backoff retries on idempotent GET (`Settings.http_max_retries=3`, `Settings.http_backoff_base_s=1.0`, `CC-10`).
  - Secret redaction in logs and error messages (`CC-15`); never calls `print()`, uses `logging.getLogger("kadi.weather")`.

---

## 16. Optional Dependencies and Lazy Imports (`ADR-0010`)

| Dependency | Package group (post-T1) | Consumer in `kadi.weather` | Import timing | Error when missing |
|---|---|---|---|---|
| `pandas`, `numpy`, `scipy`, `requests` | Base dependencies | Core weather computations, HTTP, Gamma/normal SPI | Module or lazy as needed (zero I/O `CC-07`) | N/A (base) |
| `xarray`, `netCDF4`, `rioxarray`, `rasterio` | `extra="geo"` | `ChirpsProvider` only | Strictly lazy inside CHIRPS call | `ConfigurationError(key=<pkg>, extra="geo")` |
| `shapely` | `extra="geo"` | Not used by `kadi.weather` (`DE-1` is pure Python) | N/A | N/A |

- Unified `extra="geo"` (`xarray>=2023.1`, `netCDF4>=1.6`, `shapely>=2.0`, `rioxarray>=0.14`, `rasterio>=1.3`) applied in Phase 4 T4 (`pyproject.toml`, `uv.lock`, `kadi/io/netcdf.py`, `kadi/processing/normalize.py`, `kadi/weather/providers.py`, `ADR-0009` superseded by `ADR-0010`), verified in CI both with (`--extra geo`) and without (`tests-no-geo`) optional geospatial packages.

---

## 17. Dependency Boundaries and Import Contracts

### 17.1 Target Internal Dependency Graph

```text
kadi.errors  <--  kadi._types, kadi.config, kadi.cache, kadi._http, kadi.io
                                           ^
                                           |
kadi.weather  --->  kadi.errors, kadi.config, kadi.cache, kadi._http, kadi._types, kadi.io
kadi.market   --->  kadi.errors, kadi.config, kadi.cache, kadi._http, kadi._types, kadi.io
                    (interacts with weather ONLY via kadi._types.RainForecast)
```

### 17.2 Enforced `import-linter` Invariants

1. **Mutual independence:** `kadi.weather` and `kadi.market` MUST NEVER import each other (`weather-and-market-independence`).
2. **Acyclic top-level siblings:** `no-circular-dependencies-between-top-level-packages`.
3. **Zero legacy runtime dependencies at Phase 4 completion:** By lot T9, `kadi.weather` imports nothing from `kadi._legacy`, `kadi.exceptions`, `kadi._sources`, or `kadi._utils` (legacy modules still needed by `kadi.market` remain untouched until Phase 5).
4. **Planned post-T1 alignment for `kadi.processing.check_coordinates` (`DE-1`):** `kadi.processing` is currently restricted by `processing-must-import-only-io-and-errors`. During T2, the Benin ADM0 pure-Python `covers` predicate lives in `kadi.weather.location` (zero contract change to Phase 3 modules). When executing the later approved alignment of `kadi.processing.check_coordinates` (`FR-DA-22`), the pure-Python geometry leaf will be factored into a stdlib-only internal leaf module (for example `kadi._geo`) with an explicit approved `import-linter` update so `kadi.processing` and `kadi.weather` remain strictly independent.

---

## 18. Test Markers, Oracles, Tolerances, and Coverage Expectations

Every migrated `kadi.weather` submodule (T2 to T8) must satisfy all mandatory quality gates (`REACTORISATION.md` §§3.2, 6, 9.2-9.4; `EXIGENCE.md` §10) before promotion to `quality_validated` in `module-migration-registry.json`:

- **Static gates:** `ruff check`, `ruff format --check`, `C901 <= 10`, `mypy --strict` (after removing `kadi.weather.*` from `ignore_errors` in `pyproject.toml`), `interrogate` `100 %` on public API, `import-linter` `0` broken contracts.
- **Coverage:** `>= 90 %` combined lines + branches on `kadi.weather`, `>= 85 %` global.
- **Required test suites:**
  - `tests/unit/weather/` (normal, boundary, typed error paths, tabular immutability tests verifying that `WeatherSeries` and `WaterBalanceResult` expose no mutable `.data` / `.daily` public attributes and that mutating either constructor input frames or `.to_dataframe()` outputs never alters stored results or session cache, and explicit T6 missing-precipitation tests verifying `DataError` with ISO dates on single/multiple `NaN` `precip_mm` vs dry `0.0 mm` days, zero `0.0 mm` imputation, and no reservoir state update on incomplete series);
  - Doctests (`pytest --doctest-modules kadi/weather`);
  - `tests/property/weather/` (`hypothesis` invariants: `cessation >= onset`, `reserve + deficit == taw`, `0 <= deficit <= taw`, exact FAO-56 Ch. 8 daily mass conservation `reserve_t - reserve_prev == precip_eff - eta - dp` and `etc == eta + unmet_etc`, Markov row sums `= 1`, SPI/rain probability bounds, `Location` determinism);
  - `tests/security/weather/` (isolated subprocess `CC-07` import check, separate `FR-WE-70` constructor zero-I/O check, HTTPS enforcement `CC-08`, missing `geo` extra `FR-WE-13`, secret redaction `CC-15`, zero `pickle`);
  - `tests/performance/weather/` (budgets from `REACTORISATION.md` §6: `water_balance` 10y `< 0.5 s`, `onset`/`cessation` 30y `< 0.2 s`, `Location` pure-Python `covers` `< 10 ms`);
  - `tests/integration/weather/` and `tests/system/` (`UC-2`, `UC-3`, `UC-5` `RainForecast` contract, `UC-6`, `UC-8`, `UC-9` offline with mocked transports);
  - Real-network smoke tests kept isolated in `tests/integrations/` (non-blocking CI job, never used as substitute for deterministic offline verification).
- **Traceability markers:** Every test carries `@pytest.mark.requirement("<ID>")` and `@pytest.mark.use_case("<UC>")` where applicable; `0` orphan weather requirements at Phase 4 closure.
- **Scientific oracles and tolerances:** Frozen P0.3 oracles in `tests/reference/` remain untouched; independent Phase 4 oracles (FAO-56 Example 18 `3.88` / `3.9 mm/day` tol `<= 0.05 mm/day`, FAO-56 Hargreaves `543.3461` tol `<= 1e-3`, WMO-No. 1090 calendar-month SPI-3 `-0.6503` OND / `-0.8218` DJF tol `<= 0.01`, synthetic Sivakumar / Walter-Anyadike / cessation / Markov / Hurst series) are specified in `docs/audit/phase-4/t1-decisions-and-contracts-review.md` §8.

---

## 19. Explicitly Deferred Questions, Change Requests, and Open Gates

### 19.1 Change Requests Lifecycle (`DC-WE-01` to `DC-WE-06`)

Every Change Request below distinguishes three strictly separate governance stages:
1. **T1 maintainer direction:** `approved_in_T1` (`2026-12-27`, validates the target design in T1 only; `n/a` for post-T1 review CRs);
2. **Formal Change Request dossier (`docs/changes/CR-NNNN-*.md`):** `not_opened` until formally authored and approved (`approved`);
3. **Normative document application (`EXIGENCE.md`, `USE-CASE.md`, `traceability-matrix.csv`):** `not_applied` until applied (`applied`), which is **mandatory before the start of the affected implementation lot**.

| CR ID | Target document / requirement | Change summary | T1 direction | CR & normative status | Blocking gate (must be applied before start of) |
|---|---|---|---|---|---|
| `DC-WE-01` (`CR-0001`) | `EXIGENCE.md` §1 line 24, `FR-WE-02`, `USE-CASE.md` `UC-2` | Replace provisional rectangular bbox text with the full unsimplified UN SALB / HDX Benin ADM0 polygon (`DE-1-A`) | `approved_in_T1` | **`implemented`** (`2026-12-27`/`2026-12-28`, PR #354 `e201b04`, PR #355 `34a5960`, `docs/changes/CR-0001-dc-we-01-benin-adm0-study-area.md`) | **T2** (`kadi.weather.location`, satisfied and merged) |
| `DC-WE-02` (`CR-0002`) | `EXIGENCE.md` §1, `FR-WE-03`, `FR-WE-31`, `USE-CASE.md` `UC-2` | Add `"transitional"` as canonical 3rd rainfall regime for `"centre"` (`7.5 <= lat < 9.0`), using bimodal Walter-Anyadike with `onset_2=None` permitted (`DE-2A-2`) | `approved_in_T1` | **`implemented`** (`2026-12-27`/`2026-12-28`, PR #354 `e201b04`, `Location` T2 PR #355 `34a5960`, `season` T5 PR #362 `f5aa204`) | **T2** (`location`, merged) and **T5** (`season`, merged) |
| `DC-WE-03` (`CR-0005`) | `EXIGENCE.md` `FR-WE-60`, `FR-WE-61`, `FR-WE-62`, `FR-WE-65`, `USE-CASE.md` `UC-2`, `weather-contracts.md` | Adopt WMO-No. 1090 calendar-month stratified SPI (`window_months` in `[1, 24]`, strict incomplete-month exclusion, `H(0) = q`, `DataError` on degenerate/constant Gamma fit), the 7 symmetric McKee (1993) / WMO-No. 1090 SPI categories (`very_wet`) with exact non-overlapping boundaries (`DE-2C-3`, `DE-2D-1`), and strict `hurst_exponent` missing-data / complete-block R/S rules (`3C-1`) | `approved_in_T1` | **`implemented`** (`2026-12-30`/`2026-12-31`, PR #367 `02fad73`, PR #368 `ce27741`, `17/17` blocking CI checks green on `61947d9`, `docs/changes/CR-0005-dc-we-03-spi-wmo-mckee-classes.md`) | **T7** (`drought`, satisfied and merged) |
| `DC-WE-04` (`CR-0006`) | `EXIGENCE.md` `FR-WE-73`, `USE-CASE.md` `UC-2` A3 & `UC-8` | Replace `Weather(..., simulated=True)` with the isolated training/demo module `kadi.weather.simulation.simulated_weather(..., seed=None)` and `SyntheticWeatherProvider` kept strictly outside `kadi.weather.__all__` (`QU-4-B`) | `approved_in_T1` | **`implemented`** (`2026-12-31`, PR #370 `4b7a2e0`, PR #371 `055b7b1`, `17/17` blocking CI checks green + real-network job succeeded on `6a83044`, `docs/changes/CR-0006-dc-we-04-isolated-weather-simulation.md`) | **T8** (`session` / `report` / `simulation`, satisfied and merged) |
| `DC-WE-05` (`CR-0003`) | `EXIGENCE.md` `FR-WE-21` | Remove automatic `0.0` filling on `1..3`-day precipitation gaps; leave all missing precipitation values as `NaN` and count them in `missing_precip_days` (`FR-WE-21` Option B) | `approved_in_T1` | **`implemented`** (`2026-12-28`, PR #357 `3606709`, PR #358 `9a12bc4`, `docs/changes/CR-0003-dc-we-05-missing-precipitation-nan.md`) | **T3** (`series`, satisfied and merged) |
| `DC-WE-06` (`CR-0004`) | `EXIGENCE.md` `FR-WE-54`, `FR-WE-56`, `FR-WE-58`, `USE-CASE.md` `UC-3`, `weather-contracts.md` | Adopt FAO-56 Chapter 8 root-zone water balance (`RAW`, realized `Ks` on post-infiltration `D_ref` capped by available water when `ETc > 0`, `ETa = Ks * ETc`, `unmet_etc_mm = stress_index * ETc`, `deep_percolation_mm`, `stress_index = 1 - Ks`, Footnote 2 daily `p_i`, optional `depletion_fraction`, exact mass closure), SCS-CN pre-period AMC seeding (`prior_precip_mm`, contiguous pre-`start` extraction, neutral AMC II fallback when `< 5` antecedent days known), normative descriptor clarification for `ksat_mm_h`, and explicit atomic `DataError` rejection with affected ISO dates on missing `precip_mm`/daily inputs (never imputing `0.0 mm`) | `n/a` (post-T1 PR #364 review) | **`implemented`** (`2026-12-29`, PR #365 `bea7670`, PR #364 `bb25898`, `17/17` blocking CI checks green on `e3fe89e`, `docs/changes/CR-0004-dc-we-06-fao56-water-stress-balance.md`) | **T6** (`water`, satisfied and merged) |

### 19.2 Preserved Open Reserves and Deferred Gates

- **`G4 / DE-3` (`open`):** Crop reference tables (FAO codes) and market container weights remain blocked; `kadi.weather` defines only minimal agronomic calculation parameters (`CROP_PARAMS`, `CROP_KC`, `CROP_DEPLETION_FRACTION`, `SOIL_PARAMS`) with documented sources and never creates a crop/market/container registry.
- **`QU-5` (`open`):** Reference-table update governance remains open alongside `DE-3`.
- **`SPEC-006` (`open`):** Cross-cutting clarifications (`CC-01`, `CC-02`, `FR-DA-30`, `FR-MA-07`) remain explicitly open.
- **`D7` (`open`):** Price forecasting experimental gate belongs strictly to Phase 5 (`kadi.market`).
- **`FR-X-07` (cross-module locality/market coherence):** Spans `kadi.weather` and `kadi.market`; `Location` provides validated WGS84 `(lat, lon)` coordinates in Phase 4, while the cross-module distance-coherence check with market coordinates is completed in Phase 5.
- **`DE-6` calibration and event alignment (`open` re-examination condition):** `rain_probability` remains flagged `event_aligned=False, calibrated=False, experimental=True` (explicitly qualified as an experimental rain-risk score) until daily-sum forecast probabilities defined over the same `daily_sum >= min_mm` event (for example from daily ensemble member totals) are evaluated chronologically by horizon (Brier score, ECE, log-loss) against paired Beninese rain-gauge observations across at least one full monsoon cycle and signed off by a climate specialist.
- **External expert reviews (explicitly distinct from maintainer decisions, `pending`):** Maintainer approval of T1 records the governance and architecture decisions for KadiPy 2.0.0, but does **not** substitute for external domain validation. Direct reviews by a Beninese agronomist/climatologist (`DE-2`, `DE-6` calibration, `PARAM-WE-01..04`, CHIRPS v3.0 access mode before T4/T5/T7), geomatician (`DE-1` optional direct IGN Benin export check), field advisor (`QU-1` post-v2.0.0 HTML/PDF need), and trainer (`QU-4` before T8) remain tracked as explicit follow-up conditions in `docs/audit/phase-4/t1-decisions-and-contracts-review.md`.
