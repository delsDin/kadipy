# `kadi.weather` (KadiPy 2.0.0)

The `kadi.weather` package provides agroclimatic data access, validated daily weather series construction, phenology, crop thermal time (GDD), FAO-56 hydrology and soil water balance, WMO drought and short-term rain-risk indicators, locality reporting, and an isolated offline simulation entrypoint for Benin.

## Architecture

All public APIs are English-only (`ADR-0006`), strictly typed (`mypy --strict`), and perform zero network, filesystem, or cache I/O on import (`CC-07`) or `Weather` facade construction (`FR-WE-70`). All 16 public value and result records are immutable dataclasses (`@dataclass(frozen=True, slots=True)`) returning defensive copies via `.to_dataframe()` for tabular payloads, whereas the `Weather` facade itself is stateful and lazily initializes and caches its providers, HTTP client, `CacheStore`, and in-memory session state on demand.

```text
kadi/weather/
  __init__.py          # 61 public v2 exports (simulation excluded by design)
  _benin_boundary.py   # Compiled UN SALB / HDX Benin ADM0 polygon (pure Python)
  location.py          # Location, AgroclimaticZone, RainfallRegime
  providers.py         # OpenMeteoProvider (default), ChirpsProvider (extra geo), SoilGridsProvider
  series.py            # WeatherSeries, build_daily_series, merge_precipitation_series, validate_weather_series
  season.py            # onset (Sivakumar / Walter-Anyadike), cessation
  growth.py            # growing_degree_days, CROP_PARAMS, CropGrowthParams, GDDResult
  water.py             # et0_hargreaves, et0_penman_monteith, runoff, water_balance, water_balance_report
  drought.py           # spi (WMO-No. 1090), drought_severity (7 McKee classes), markov_transitions, hurst_exponent, rain_probability
  report.py            # LocalityReport, locality_report, export_locality_report (CSV/JSON)
  simulation.py        # Isolated offline simulated_weather and SyntheticWeatherProvider (outside __all__)
  session.py           # Weather facade conforming structurally to kadi._types.RainForecast
```

## Quick Start

```python
from kadi.weather import Location, Weather, export_locality_report

loc = Location(lat=9.3372, lon=2.6303, name="Parakou")
print(loc.zone, loc.regime)  # "north", "unimodal"

weather = Weather(lat=9.3372, lon=2.6303, name="Parakou")
forecast = weather.forecast(days=7)
history = weather.history(start="1996-01-01", end="2025-12-31")
onset_res = weather.onset(year=2025)
cess_res = weather.cessation(year=2025)
gdd_res = weather.growing_degree_days(
    crop="maize", start="2025-05-01", end="2025-08-28"
)
balance = weather.water_balance(
    crop="maize", soil="ferruginous", start="2025-05-01", end="2025-08-28"
)
drought_res = weather.drought(method="spi", window_months=3)
rain_res = weather.rain_probability(days=3)
report = weather.locality_report(crops=("maize",), sowing_date="2025-05-01")
export_locality_report(report, "parakou_report.json")
```

## Isolated Offline Simulation (`CR-0006` / `QU-4-B`)

Production `Weather(...)` has no `simulated` argument and never switches to synthetic data on network failure (`CC-01`). Training, demonstrations, and offline deterministic workflows use the isolated module `kadi.weather.simulation`:

```python
from kadi.weather.simulation import simulated_weather

demo = simulated_weather(lat=9.3372, lon=2.6303, name="Parakou", seed=42)
demo_report = demo.locality_report(crops=("maize",), sowing_date="2025-05-15")
assert demo_report.simulated is True
```

Synthetic series are strictly for training, demonstrations, and offline tests; they are not scientific evidence and must never support real agronomic or financial decisions.

## Optional Dependencies (`ADR-0010`)

- Base install runs Open-Meteo, SoilGrids, `Location`, phenology, GDD, hydrology, drought, locality reporting, and simulation without any geospatial packages.
- `ChirpsProvider` requires the optional `geo` extra (`pip install "kadipy[geo]"`); calling CHIRPS without it raises `ConfigurationError(..., extra="geo")`.

## Scientific Reserves and Migration

- `CROP_PARAMS` (`gdd_required`), `SOIL_PARAMS`, and SCS-CN AMC thresholds remain explicitly documented as provisional pending Benin agronomist/pedologist (INRAB) validation; custom `SoilParameters`, `t_upper`, and `depletion_fraction` can be injected explicitly.
- `rain_probability` (`RainProbResult`) is flagged `experimental=True`, `calibrated=False`, `event_aligned=False` (`DE-6`) pending empirical calibration against paired Beninese rain-gauge observations.
- See `docs/migration.md` (Section 5) and `docs/specifications/contracts/weather-contracts.md` for full v1.2.2 to v2.0.0 migration details and normative contracts.
