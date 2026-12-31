"""Unit tests for ``kadi.weather.providers`` protocols and lifecycle guarantees.

Covers ``FR-WE-10``, ``FR-WE-70``, ``CC-07``, ``CC-11``, and ``ADR-0010``.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd
import pytest

import kadi.weather
from kadi._http import HttpClient, HttpResponse
from kadi._types import ProvenanceEntry
from kadi.cache import CacheStore
from kadi.config import Settings
from kadi.weather import (
    CHIRPS_DEFAULT_AVAILABILITY_LAG_DAYS,
    CHIRPS_V3_DAILY_RNL_URL,
    PROVISIONAL_FORECAST_WEIGHTS,
    SOILGRIDS_CLASSIFICATION_URL,
    WRB_TO_SOIL_CLASS,
    ChirpsProvider,
    ForecastProvider,
    Location,
    OpenMeteoProvider,
    SoilGridsProvider,
    SoilProvider,
    Weather,
    WeatherProvider,
    WeatherSeries,
    build_daily_series,
    fetch_merged_history,
)


class _DummyTransport:
    """Minimal transport that fails if accidentally invoked."""

    def send(
        self,
        method: str,
        url: str,
        *,
        params: object = None,
        headers: object = None,
        json_body: object = None,
        timeout_s: float = 30.0,
        allow_redirects: bool = False,
    ) -> HttpResponse:
        raise AssertionError("Transport should not have been called.")


@pytest.mark.unit
@pytest.mark.requirement("CC-07")
@pytest.mark.requirement("CC-11")
def test_weather_package_exports_exact_t8_public_api() -> None:
    """kadi.weather exposes the exact approved T2-T8 public English symbols (excluding simulation)."""
    expected = [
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
    assert kadi.weather.__all__ == expected
    assert len(kadi.weather.__all__) == 61
    assert "simulated_weather" not in kadi.weather.__all__
    assert "SyntheticWeatherProvider" not in kadi.weather.__all__
    assert not hasattr(kadi.weather, "simulated_weather")
    assert not hasattr(kadi.weather, "SyntheticWeatherProvider")
    for name in expected:
        assert hasattr(kadi.weather, name)
    assert CHIRPS_DEFAULT_AVAILABILITY_LAG_DAYS == 21
    assert CHIRPS_V3_DAILY_RNL_URL.startswith("https://")
    assert SOILGRIDS_CLASSIFICATION_URL.startswith("https://")
    assert callable(fetch_merged_history)
    with pytest.raises(TypeError):
        WRB_TO_SOIL_CLASS["CustomSoil"] = "loamy"  # type: ignore[index]
    with pytest.raises(TypeError):
        PROVISIONAL_FORECAST_WEIGHTS[1] = 0.5  # type: ignore[index]


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-10")
@pytest.mark.requirement("FR-WE-12")
@pytest.mark.requirement("FR-WE-53")
def test_open_meteo_chirps_soilgrids_and_fake_providers_conform_to_protocols() -> None:
    """OpenMeteoProvider, ChirpsProvider, SoilGridsProvider, and fakes satisfy protocols."""
    provider = OpenMeteoProvider()
    assert provider.source_name == "open-meteo"
    assert isinstance(provider, WeatherProvider)
    assert isinstance(provider, ForecastProvider)

    chirps = ChirpsProvider()
    assert chirps.source_name == "chirps"
    assert isinstance(chirps, WeatherProvider)

    soilgrids = SoilGridsProvider()
    assert soilgrids.source_name == "soilgrids"
    assert isinstance(soilgrids, SoilProvider)

    class _FakeProvider:
        source_name = "fake-source"

        def fetch_history(
            self,
            location: Location,
            *,
            start: date,
            end: date,
            ttl_s: float = 31_536_000.0,
        ) -> WeatherSeries:
            prov = (
                ProvenanceEntry("fake-source", False, datetime(2026, 6, 5, tzinfo=UTC)),
            )
            df = pd.DataFrame(
                {
                    "date": [start.isoformat()],
                    "temp_min_c": [23.0],
                    "temp_max_c": [32.0],
                    "precip_mm": [2.0],
                }
            )
            return build_daily_series(
                df,
                location,
                start=start,
                end=end,
                source="fake-source",
                provenance=prov,
            )

        def fetch_forecast(
            self,
            location: Location,
            *,
            days: int = 7,
            ttl_s: float = 86_400.0,
        ) -> WeatherSeries:
            start_d = date(2026, 6, 1)
            end_d = date(2026, 6, days)
            prov = (
                ProvenanceEntry("fake-source", False, datetime(2026, 6, 1, tzinfo=UTC)),
            )
            df = pd.DataFrame(
                {
                    "date": [start_d.isoformat()],
                    "temp_min_c": [24.0],
                    "temp_max_c": [33.0],
                    "precip_mm": [0.0],
                }
            )
            return build_daily_series(
                df,
                location,
                start=start_d,
                end=end_d,
                source="fake-source",
                provenance=prov,
            )

    fake = _FakeProvider()
    assert isinstance(fake, WeatherProvider)
    assert isinstance(fake, ForecastProvider)

    loc = Location(lat=6.3654, lon=2.4183, name="Cotonou")
    hist = fake.fetch_history(loc, start=date(2026, 6, 1), end=date(2026, 6, 2))
    fc = fake.fetch_forecast(loc, days=3)
    assert isinstance(hist, WeatherSeries)
    assert isinstance(fc, WeatherSeries)
    assert len(hist.to_dataframe()) == 2
    assert len(fc.to_dataframe()) == 3


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-70")
def test_open_meteo_provider_context_manager_only_closes_owned_resources(
    tmp_path: Path,
) -> None:
    """Closing OpenMeteoProvider closes only lazily owned resources, never injected ones."""
    settings = Settings(cache_dir=tmp_path, cache_db_path=tmp_path / "injected.db")
    injected_cache = CacheStore(tmp_path / "injected.db")
    injected_http = HttpClient(settings, transport=_DummyTransport())

    closed_flags: list[str] = []
    orig_cache_close = injected_cache.close
    orig_http_close = injected_http.close

    def _track_cache_close() -> None:
        closed_flags.append("cache")
        orig_cache_close()

    def _track_http_close() -> None:
        closed_flags.append("http")
        orig_http_close()

    injected_cache.close = _track_cache_close  # type: ignore[method-assign]
    injected_http.close = _track_http_close  # type: ignore[method-assign]

    with OpenMeteoProvider(http_client=injected_http, cache=injected_cache) as provider:
        assert provider._resolve_http_client() is injected_http
        assert provider._resolve_cache() is injected_cache

    assert closed_flags == []
    injected_cache.close()
    injected_http.close()

    owned_settings = Settings(cache_dir=tmp_path, cache_db_path=tmp_path / "owned.db")
    with OpenMeteoProvider(settings=owned_settings) as owned_provider:
        assert not (tmp_path / "owned.db").exists()
        resolved_client = owned_provider._resolve_http_client()
        resolved_cache = owned_provider._resolve_cache()
        assert resolved_client is not None
        assert resolved_cache is not None
        assert not (tmp_path / "owned.db").exists()

    assert owned_provider._http_client is None
    assert owned_provider._cache is None


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-70")
@pytest.mark.requirement("FR-WE-10")
def test_weather_lazy_resolvers_preserve_zero_io_and_respect_injection(
    tmp_path: Path,
) -> None:
    """Weather lazily wires OpenMeteoProvider only on resolver call and honors injected providers."""
    settings = Settings(cache_dir=tmp_path, cache_db_path=tmp_path / "w.db")
    weather = Weather(lat=9.3372, lon=2.6303, name="Parakou", settings=settings)

    assert weather._cache is None
    assert weather._http_client is None
    assert weather._history_provider is None
    assert weather._forecast_provider is None
    assert not (tmp_path / "w.db").exists()

    hist_prov = weather._resolve_history_provider()
    fc_prov = weather._resolve_forecast_provider()
    assert isinstance(hist_prov, OpenMeteoProvider)
    assert isinstance(fc_prov, OpenMeteoProvider)
    assert hist_prov is fc_prov
    assert not (tmp_path / "w.db").exists()

    weather._resolve_cache().close()
    weather._resolve_http_client().close()

    custom = OpenMeteoProvider(settings=settings)
    weather_injected = Weather(
        lat=6.3654,
        lon=2.4183,
        name="Cotonou",
        history_provider=custom,
        forecast_provider=custom,
    )
    assert weather_injected._resolve_history_provider() is custom
    assert weather_injected._resolve_forecast_provider() is custom
    assert weather_injected._http_client is None
    assert weather_injected._cache is None

    # If history_provider does not implement ForecastProvider, forecast resolves independently.
    class _HistoryOnlyProvider:
        source_name = "history-only"

        def fetch_history(
            self,
            location: Location,
            *,
            start: date,
            end: date,
            ttl_s: float = 31_536_000.0,
        ) -> WeatherSeries:
            raise NotImplementedError

    weather_split = Weather(
        lat=6.3654,
        lon=2.4183,
        name="Cotonou",
        settings=settings,
        history_provider=_HistoryOnlyProvider(),
    )
    resolved_fc = weather_split._resolve_forecast_provider()
    assert isinstance(resolved_fc, OpenMeteoProvider)
    assert resolved_fc is not weather_split._history_provider
    weather_split._resolve_cache().close()
    weather_split._resolve_http_client().close()

    # Weather lazily resolves ChirpsProvider and SoilGridsProvider only on explicit call.
    chirps_prov = weather._resolve_chirps_provider()
    soil_prov = weather._resolve_soil_provider()
    assert isinstance(chirps_prov, ChirpsProvider)
    assert isinstance(soil_prov, SoilGridsProvider)
    assert weather._resolve_chirps_provider() is chirps_prov
    assert weather._resolve_soil_provider() is soil_prov
    assert not (tmp_path / "w.db").exists()

    custom_soil = SoilGridsProvider(settings=settings)
    weather_with_soil = Weather(
        lat=6.3654, lon=2.4183, name="Cotonou", soil_provider=custom_soil
    )
    assert weather_with_soil._resolve_soil_provider() is custom_soil
    assert weather_with_soil._http_client is None
    assert weather_with_soil._cache is None

    # OpenMeteoProvider lazily resolves default Settings only when requested.
    lazy_provider = OpenMeteoProvider()
    assert lazy_provider._settings is None
    loaded = lazy_provider._resolve_settings()
    assert isinstance(loaded, Settings)
    assert lazy_provider._resolve_settings() is loaded
