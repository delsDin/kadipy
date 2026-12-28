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
    ForecastProvider,
    Location,
    OpenMeteoProvider,
    Weather,
    WeatherProvider,
    WeatherSeries,
    build_daily_series,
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
def test_weather_package_exports_exact_t3_public_api() -> None:
    """kadi.weather exposes the exact approved T2+T3 public English symbols."""
    expected = [
        "AgroclimaticZone",
        "ForecastProvider",
        "Location",
        "OpenMeteoProvider",
        "RainfallRegime",
        "SoilClass",
        "SoilProvider",
        "Weather",
        "WeatherProvider",
        "WeatherSeries",
        "WeatherSourceName",
        "build_daily_series",
        "merge_precipitation_series",
        "validate_weather_series",
    ]
    assert kadi.weather.__all__ == expected
    for name in expected:
        assert hasattr(kadi.weather, name)


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-10")
def test_open_meteo_and_fake_providers_conform_to_protocols() -> None:
    """OpenMeteoProvider and custom fake adapters satisfy WeatherProvider and ForecastProvider."""
    provider = OpenMeteoProvider()
    assert provider.source_name == "open-meteo"
    assert isinstance(provider, WeatherProvider)
    assert isinstance(provider, ForecastProvider)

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

    # OpenMeteoProvider lazily resolves default Settings only when requested.
    lazy_provider = OpenMeteoProvider()
    assert lazy_provider._settings is None
    loaded = lazy_provider._resolve_settings()
    assert isinstance(loaded, Settings)
    assert lazy_provider._resolve_settings() is loaded
