"""Offline mocked-transport integration tests for ``OpenMeteoProvider`` and ``WeatherSeries``.

Replays the three frozen Open-Meteo reference payloads under ``tests/reference/``
through the real ``kadi._http.HttpClient`` (mocked solely at the ``HttpTransport``
boundary), real ``kadi.cache.CacheStore``, injectable UTC clock, and
``kadi.weather.Weather`` without touching the live network.

Covers ``FR-WE-10``, ``FR-WE-11``, ``FR-WE-14``, ``FR-WE-15``, ``FR-WE-16``,
``FR-WE-20`` to ``FR-WE-24``, ``FR-WE-70``, ``CC-05``, ``CC-06``, ``CC-08`` to
``CC-10``, ``CC-12``, ``CC-13``, ``UC-2``, and ``UC-6``.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from kadi._http import HttpClient, HttpResponse, JsonValue
from kadi.cache import CacheStore
from kadi.config import Settings
from kadi.errors import SourceUnavailableError
from kadi.weather import Location, OpenMeteoProvider, Weather
from kadi.weather.providers import (
    DEFAULT_FORECAST_TTL_S,
    DEFAULT_HISTORY_TTL_S,
    OPEN_METEO_ARCHIVE_URL,
    OPEN_METEO_FORECAST_URL,
)

_REF_ROOT = Path(__file__).resolve().parents[2] / "reference" / "datasets" / "v1.0.0"
_ABOMEY_ERA5_JSON = _REF_ROOT / "uc2" / "open_meteo_era5_abomey_1991_2020_raw.json"
_COTONOU_FORECAST_JSON = _REF_ROOT / "uc5" / "open_meteo_forecast_cotonou_raw.json"
_PARAKOU_FORECAST_JSON = _REF_ROOT / "uc5" / "open_meteo_forecast_parakou_raw.json"


class _StepClock:
    """Controllable UTC clock for deterministic integration testing."""

    def __init__(self, start: datetime) -> None:
        self.now = start

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs: float) -> None:
        self.now = self.now + timedelta(**kwargs)


class _ReferenceReplayTransport:
    """Transport replaying frozen Open-Meteo reference payloads by endpoint/locality."""

    def __init__(self, *, fail_first_n: int = 0, fail_status: int = 503) -> None:
        self._abomey_bytes = _ABOMEY_ERA5_JSON.read_bytes()
        self._cotonou_bytes = _COTONOU_FORECAST_JSON.read_bytes()
        self._parakou_bytes = _PARAKOU_FORECAST_JSON.read_bytes()
        self._remaining_failures = fail_first_n
        self._fail_status = fail_status
        self.calls: list[dict[str, object]] = []

    def send(
        self,
        method: str,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        json_body: JsonValue = None,
        timeout_s: float = 30.0,
        allow_redirects: bool = False,
    ) -> HttpResponse:
        call_params = dict(params) if params is not None else {}
        self.calls.append(
            {
                "method": method,
                "url": url,
                "params": call_params,
                "timeout_s": timeout_s,
            }
        )
        if self._remaining_failures > 0:
            self._remaining_failures -= 1
            return HttpResponse(
                status_code=self._fail_status,
                url=url,
                headers={"Content-Type": "application/json"},
                content=b'{"error": true, "reason": "transient upstream overload"}',
                content_type="application/json",
            )

        if url == OPEN_METEO_ARCHIVE_URL:
            body = self._abomey_bytes
        elif float(call_params["latitude"]) < 7.5:
            body = self._cotonou_bytes
        else:
            body = self._parakou_bytes

        return HttpResponse(
            status_code=200,
            url=url,
            headers={"Content-Type": "application/json; charset=utf-8"},
            content=body,
            content_type="application/json; charset=utf-8",
        )


@pytest.mark.requirement("FR-WE-10")
@pytest.mark.requirement("FR-WE-14")
@pytest.mark.requirement("FR-WE-15")
@pytest.mark.requirement("FR-WE-20")
@pytest.mark.requirement("FR-WE-21")
@pytest.mark.requirement("FR-WE-24")
@pytest.mark.requirement("CC-05")
@pytest.mark.requirement("CC-06")
@pytest.mark.requirement("CC-12")
@pytest.mark.requirement("CC-13")
@pytest.mark.use_case("UC-2")
def test_open_meteo_30_year_frozen_era5_archive_pipeline_and_cache_ttl(
    tmp_path: Path,
) -> None:
    """Replay frozen 30-year Abomey ERA5 archive (1991-2020) end-to-end with caching."""
    abomey = Location(lat=7.1829, lon=1.9912, name="Abomey")
    clock = _StepClock(datetime(2026, 12, 28, 9, 0, tzinfo=UTC))
    settings = Settings(
        cache_dir=tmp_path,
        cache_db_path=tmp_path / "era5_cache.db",
        http_timeout_s=20.0,
        http_max_retries=2,
        http_backoff_base_s=0.25,
    )
    transport = _ReferenceReplayTransport()
    sleeps: list[float] = []

    with (
        HttpClient(settings, transport=transport, sleep=sleeps.append) as client,
        CacheStore(settings.cache_db_path, clock=clock) as cache,
    ):
        provider = OpenMeteoProvider(
            http_client=client,
            cache=cache,
            settings=settings,
            clock=clock,
        )
        weather = Weather(
            lat=abomey.lat,
            lon=abomey.lon,
            name=abomey.name,
            settings=settings,
            cache=cache,
            http_client=client,
            history_provider=provider,
            forecast_provider=provider,
            clock=clock,
        )
        # Constructor performs zero network calls (FR-WE-70).
        assert transport.calls == []

        series = weather._resolve_history_provider().fetch_history(
            weather.location,
            start=date(1991, 1, 1),
            end=date(2020, 12, 31),
        )
        assert len(transport.calls) == 1
        df = series.to_dataframe()
        # 30 years 1991-2020 inclusive = 10 958 calendar days including 8 leap years.
        assert len(df) == 10_958
        assert date(1992, 2, 29) in {d.date() for d in df.index}
        assert date(2000, 2, 29) in {d.date() for d in df.index}
        assert date(2020, 2, 29) in {d.date() for d in df.index}
        assert series.start_date == date(1991, 1, 1)
        assert series.end_date == date(2020, 12, 31)
        assert series.filled_temp_gap_days == 0
        assert series.missing_precip_days == 0
        assert series.simulated is False
        assert series.source == "open-meteo"
        assert series.input_provenance[0].fetched_at_utc == datetime(
            2026, 12, 28, 9, 0, tzinfo=UTC
        )
        assert list(df.columns) == [
            "precip_mm",
            "temp_min_c",
            "temp_max_c",
            "temp_mean_c",
            "source",
        ]

        # Warm cache hit within 365 days -> zero HTTP calls, identical series.
        clock.advance(days=180)
        cached = provider.fetch_history(
            abomey, start=date(1991, 1, 1), end=date(2020, 12, 31)
        )
        assert len(transport.calls) == 1
        assert cached == series

        # Request with Penman variables hits a distinct cache key and converts 10m km/h -> 2m m/s.
        penman = provider.fetch_history(
            abomey,
            start=date(1991, 1, 1),
            end=date(2020, 12, 31),
            include_penman_vars=True,
        )
        assert len(transport.calls) == 2
        df_pm = penman.to_dataframe()
        assert "wind_speed_m_s" in df_pm.columns
        assert "relative_humidity_pct" in df_pm.columns
        assert "solar_radiation_mj_m2" in df_pm.columns
        assert (df_pm["wind_speed_m_s"] >= 0.0).all()
        assert (df_pm["relative_humidity_pct"].between(0.0, 100.0)).all()
        assert (df_pm["solar_radiation_mj_m2"] >= 0.0).all()

        # Advance past 365 days since initial fetch -> base key expired -> fresh fetch.
        clock.advance(seconds=DEFAULT_HISTORY_TTL_S)
        refreshed = provider.fetch_history(
            abomey, start=date(1991, 1, 1), end=date(2020, 12, 31)
        )
        assert len(transport.calls) == 3
        assert (
            refreshed.input_provenance[0].fetched_at_utc
            > series.input_provenance[0].fetched_at_utc
        )


@pytest.mark.requirement("FR-WE-10")
@pytest.mark.requirement("FR-WE-11")
@pytest.mark.requirement("FR-WE-14")
@pytest.mark.requirement("FR-WE-15")
@pytest.mark.requirement("CC-09")
@pytest.mark.requirement("CC-10")
@pytest.mark.use_case("UC-6")
def test_open_meteo_frozen_forecasts_retry_recovery_and_locality_isolation(
    tmp_path: Path,
) -> None:
    """Replay Cotonou and Parakou frozen forecasts with transient retry recovery and isolation."""
    cotonou = Location(lat=6.3654, lon=2.4183, name="Cotonou")
    parakou = Location(lat=9.3372, lon=2.6303, name="Parakou")
    clock = _StepClock(datetime(2026, 12, 13, 6, 0, tzinfo=UTC))
    settings = Settings(
        cache_dir=tmp_path,
        cache_db_path=tmp_path / "fc_cache.db",
        http_timeout_s=15.0,
        http_max_retries=2,
        http_backoff_base_s=0.1,
    )
    # First attempt fails with HTTP 503; retry succeeds transparently via HttpClient.
    transport = _ReferenceReplayTransport(fail_first_n=1, fail_status=503)
    sleeps: list[float] = []

    with (
        HttpClient(settings, transport=transport, sleep=sleeps.append) as client,
        CacheStore(settings.cache_db_path, clock=clock) as cache,
    ):
        provider = OpenMeteoProvider(
            http_client=client, cache=cache, settings=settings, clock=clock
        )
        fc_cotonou = provider.fetch_forecast(cotonou, days=7)
        assert len(transport.calls) == 2  # 1 transient 503 + 1 retry success
        assert sleeps == [0.1]
        assert transport.calls[0]["url"] == OPEN_METEO_FORECAST_URL
        df_cot = fc_cotonou.to_dataframe()
        assert len(df_cot) == 7
        assert fc_cotonou.start_date == date(2026, 12, 13)
        assert fc_cotonou.end_date == date(2026, 12, 19)
        assert df_cot.loc["2026-12-13", "temp_min_c"] == pytest.approx(26.7)
        assert df_cot.loc["2026-12-13", "temp_max_c"] == pytest.approx(32.5)
        assert df_cot.loc["2026-12-13", "temp_mean_c"] == pytest.approx(
            (26.7 + 32.5) / 2.0
        )
        assert df_cot.loc["2026-12-13", "precip_prob_pct"] == pytest.approx(2.0)

        # Distinct locality (Parakou) gets its own cache entry and values.
        fc_parakou = provider.fetch_forecast(parakou, days=7)
        assert len(transport.calls) == 3
        df_par = fc_parakou.to_dataframe()
        assert len(df_par) == 7
        assert not math.isclose(
            float(df_par.loc["2026-12-13", "temp_min_c"]),
            float(df_cot.loc["2026-12-13", "temp_min_c"]),
        )

        # Mutating caller copy leaves cached Cotonou series intact.
        df_cot.loc[:, "precip_mm"] = 888.0
        assert (
            provider.fetch_forecast(cotonou, days=7)
            .to_dataframe()
            .loc["2026-12-13", "precip_mm"]
            == 0.0
        )
        assert len(transport.calls) == 3

        # Expiry after 24h followed by persistent outage raises SourceUnavailableError (no fallback).
        clock.advance(seconds=DEFAULT_FORECAST_TTL_S + 1.0)
        outage_transport = _ReferenceReplayTransport(fail_first_n=10, fail_status=503)
        with HttpClient(
            settings, transport=outage_transport, sleep=lambda _: None
        ) as down_client:
            down_provider = OpenMeteoProvider(
                http_client=down_client, cache=cache, settings=settings, clock=clock
            )
            with pytest.raises(SourceUnavailableError) as exc_down:
                down_provider.fetch_forecast(cotonou, days=7)
            assert exc_down.value.source == "open-meteo"
            assert exc_down.value.status_code == 503
            assert len(outage_transport.calls) == 3  # 1 + 2 retries
