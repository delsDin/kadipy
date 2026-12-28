"""Unit tests for ``kadi.weather.providers.OpenMeteoProvider``.

Covers ``FR-WE-10``, ``FR-WE-11``, ``FR-WE-14``, ``FR-WE-15``, ``FR-WE-16``,
``CC-05``, ``CC-06``, ``CC-08`` to ``CC-10``, ``CC-12``, and ``CC-13``.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import requests

from kadi._http import HttpClient, HttpResponse, JsonValue
from kadi.cache import CacheStore
from kadi.config import Settings
from kadi.errors import ConfigurationError, SourceUnavailableError, ValidationError
from kadi.weather.location import Location
from kadi.weather.providers import (
    DEFAULT_FORECAST_TTL_S,
    DEFAULT_HISTORY_TTL_S,
    OPEN_METEO_ARCHIVE_URL,
    OPEN_METEO_FORECAST_URL,
    OpenMeteoProvider,
)


class _MutableClock:
    """Deterministic controllable UTC clock for cache TTL tests."""

    def __init__(self, current: datetime) -> None:
        self.current = current

    def __call__(self) -> datetime:
        return self.current

    def advance(self, **kwargs: float) -> None:
        self.current = self.current + timedelta(**kwargs)


class _ScriptedTransport:
    """Mocked HTTP transport recording every call and replaying scripted outcomes."""

    def __init__(self, responses: list[HttpResponse | Exception]) -> None:
        self._responses = list(responses)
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
        self.calls.append(
            {
                "method": method,
                "url": url,
                "params": dict(params) if params is not None else {},
                "headers": dict(headers) if headers is not None else {},
                "timeout_s": timeout_s,
                "allow_redirects": allow_redirects,
            }
        )
        if not self._responses:
            raise AssertionError("No more scripted responses available.")
        outcome = self._responses.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def _json_response(
    payload: Any,
    *,
    url: str = OPEN_METEO_FORECAST_URL,
    status_code: int = 200,
    content_type: str = "application/json; charset=utf-8",
) -> HttpResponse:
    return HttpResponse(
        status_code=status_code,
        url=url,
        headers={"Content-Type": content_type},
        content=json.dumps(payload).encode("utf-8"),
        content_type=content_type,
    )


def _sample_forecast_payload(
    days: int = 3, start: date = date(2026, 6, 1)
) -> dict[str, object]:
    times = [(start + timedelta(days=i)).isoformat() for i in range(days)]
    return {
        "latitude": 6.3654,
        "longitude": 2.4183,
        "timezone": "Africa/Porto-Novo",
        "daily": {
            "time": times,
            "temperature_2m_min": [24.0 + i * 0.25 for i in range(days)],
            "temperature_2m_max": [31.5 + i * 0.25 for i in range(days)],
            "precipitation_sum": [
                0.0 if i == 0 else float(i) * 1.5 for i in range(days)
            ],
            "precipitation_probability_max": [10 * i % 100 for i in range(days)],
        },
    }


def _sample_archive_payload(
    *,
    include_penman: bool = False,
    wind_unit: str = "km/h",
) -> dict[str, object]:
    daily: dict[str, object] = {
        "time": ["2026-05-01", "2026-05-02", "2026-05-03"],
        "temperature_2m_min": [23.0, None, 25.0],
        "temperature_2m_max": [33.0, None, 35.0],
        "precipitation_sum": [0.0, None, 12.4],
    }
    units: dict[str, str] = {
        "time": "iso8601",
        "temperature_2m_min": "°C",
        "temperature_2m_max": "°C",
        "precipitation_sum": "mm",
    }
    if include_penman:
        daily["shortwave_radiation_sum"] = [19.5, 20.1, 18.2]
        daily["wind_speed_10m_mean"] = [7.2, None, 10.8]
        daily["relative_humidity_2m_mean"] = [74.0, 76.0, 80.0]
        units["shortwave_radiation_sum"] = "MJ/m²"
        units["wind_speed_10m_mean"] = wind_unit
        units["relative_humidity_2m_mean"] = "%"
    return {
        "latitude": 9.3372,
        "longitude": 2.6303,
        "timezone": "Africa/Porto-Novo",
        "daily_units": units,
        "daily": daily,
    }


def _make_provider(
    tmp_path: Path,
    responses: list[HttpResponse | Exception],
    *,
    clock: _MutableClock | None = None,
    max_retries: int = 0,
    forecast_url: str = OPEN_METEO_FORECAST_URL,
    archive_url: str = OPEN_METEO_ARCHIVE_URL,
) -> tuple[OpenMeteoProvider, _ScriptedTransport, CacheStore, list[float]]:
    active_clock = clock or _MutableClock(datetime(2026, 6, 1, 10, 0, tzinfo=UTC))
    settings = Settings(
        cache_dir=tmp_path,
        cache_db_path=tmp_path / "cache.db",
        http_timeout_s=12.0,
        http_max_retries=max_retries,
        http_backoff_base_s=0.5,
    )
    sleeps: list[float] = []
    transport = _ScriptedTransport(responses)
    client = HttpClient(settings, transport=transport, sleep=sleeps.append)
    cache = CacheStore(tmp_path / "cache.db", clock=active_clock)
    provider = OpenMeteoProvider(
        http_client=client,
        cache=cache,
        settings=settings,
        clock=active_clock,
        forecast_url=forecast_url,
        archive_url=archive_url,
    )
    return provider, transport, cache, sleeps


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-10")
@pytest.mark.requirement("FR-WE-11")
@pytest.mark.requirement("CC-12")
@pytest.mark.requirement("CC-13")
@pytest.mark.use_case("UC-6")
@pytest.mark.parametrize("days", [1, 7, 16])
def test_fetch_forecast_accepts_valid_horizons_and_maps_canonical_columns(
    tmp_path: Path,
    days: int,
) -> None:
    """Forecast accepts 1..16 days, sends Benin timezone, and returns canonical WeatherSeries."""
    loc = Location(lat=6.3654, lon=2.4183, name="Cotonou")
    clock = _MutableClock(datetime(2026, 6, 1, 8, 30, tzinfo=UTC))
    provider, transport, cache, _ = _make_provider(
        tmp_path, [_json_response(_sample_forecast_payload(days=days))], clock=clock
    )
    try:
        series = provider.fetch_forecast(loc, days=days)
        assert len(transport.calls) == 1
        call = transport.calls[0]
        assert call["url"] == OPEN_METEO_FORECAST_URL
        assert call["params"] == {
            "latitude": "6.3654",
            "longitude": "2.4183",
            "daily": (
                "temperature_2m_min,temperature_2m_max,"
                "precipitation_sum,precipitation_probability_max"
            ),
            "forecast_days": str(days),
            "timezone": "Africa/Porto-Novo",
        }
        assert call["timeout_s"] == 12.0

        df = series.to_dataframe()
        assert len(df) == days
        assert list(df.columns) == [
            "precip_mm",
            "temp_min_c",
            "temp_max_c",
            "temp_mean_c",
            "precip_prob_pct",
            "source",
        ]
        assert df["temp_mean_c"].iloc[0] == pytest.approx((24.0 + 31.5) / 2.0)
        assert df["precip_mm"].iloc[0] == 0.0
        assert (df["source"] == "open-meteo").all()
        assert series.source == "open-meteo"
        assert series.simulated is False
        assert series.unpublished_dates == ()
        assert len(series.input_provenance) == 1
        assert series.input_provenance[0].source == "open-meteo"
        assert series.input_provenance[0].simulated is False
        assert series.input_provenance[0].fetched_at_utc == datetime(
            2026, 6, 1, 8, 30, tzinfo=UTC
        )
    finally:
        cache.close()


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-11")
@pytest.mark.parametrize("bad_days", [0, -1, 17, 30, True, False, 7.0, "7", None])
def test_fetch_forecast_rejects_invalid_days_before_http_or_cache(
    tmp_path: Path,
    bad_days: object,
) -> None:
    """Out-of-range or non-integer forecast horizons raise ValidationError without I/O."""
    loc = Location(lat=6.3654, lon=2.4183, name="Cotonou")
    provider, transport, cache, _ = _make_provider(tmp_path, [])
    try:
        with pytest.raises(ValidationError) as exc_info:
            provider.fetch_forecast(loc, days=bad_days)  # type: ignore[arg-type]
        assert exc_info.value.argument == "days"
        assert transport.calls == []
        assert not (tmp_path / "cache.db").exists()
    finally:
        cache.close()


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-10")
@pytest.mark.requirement("FR-WE-21")
@pytest.mark.requirement("CC-13")
@pytest.mark.use_case("UC-2")
def test_fetch_history_maps_archive_applies_gap_policy_and_optional_penman_vars(
    tmp_path: Path,
) -> None:
    """Archive fetch handles base variables, DC-WE-05 gaps, and optional Penman conversion."""
    loc = Location(lat=9.3372, lon=2.6303, name="Parakou")
    provider, transport, cache, _ = _make_provider(
        tmp_path,
        [
            _json_response(
                _sample_archive_payload(include_penman=False),
                url=OPEN_METEO_ARCHIVE_URL,
            ),
            _json_response(
                _sample_archive_payload(include_penman=True, wind_unit="km/h"),
                url=OPEN_METEO_ARCHIVE_URL,
            ),
            _json_response(
                _sample_archive_payload(include_penman=True, wind_unit="m/s"),
                url=OPEN_METEO_ARCHIVE_URL,
            ),
        ],
    )
    try:
        base = provider.fetch_history(
            loc,
            start="2026-05-01",
            end=date(2026, 5, 3),
        )
        assert transport.calls[0]["url"] == OPEN_METEO_ARCHIVE_URL
        assert transport.calls[0]["params"] == {
            "latitude": "9.3372",
            "longitude": "2.6303",
            "start_date": "2026-05-01",
            "end_date": "2026-05-03",
            "daily": "temperature_2m_min,temperature_2m_max,precipitation_sum",
            "timezone": "Africa/Porto-Novo",
        }
        df_base = base.to_dataframe()
        assert list(df_base.columns) == [
            "precip_mm",
            "temp_min_c",
            "temp_max_c",
            "temp_mean_c",
            "source",
        ]
        # 1-day temperature gap interpolated; missing precip preserved as NaN (DC-WE-05).
        assert df_base.loc["2026-05-02", "temp_min_c"] == pytest.approx(24.0)
        assert df_base.loc["2026-05-02", "temp_max_c"] == pytest.approx(34.0)
        assert df_base.loc["2026-05-02", "temp_mean_c"] == pytest.approx(29.0)
        assert np.isnan(df_base.loc["2026-05-02", "precip_mm"])
        assert df_base.loc["2026-05-01", "precip_mm"] == 0.0
        assert base.filled_temp_gap_days == 1
        assert base.missing_precip_days == 1

        # Requesting Penman variables uses a distinct cache key and converts wind speed via FAO-56 Eq. 47.
        penman_kmh = provider.fetch_history(
            loc,
            start="2026-05-01",
            end="2026-05-03",
            include_penman_vars=True,
        )
        df_pm = penman_kmh.to_dataframe()
        assert "wind_speed_m_s" in df_pm.columns
        assert "relative_humidity_pct" in df_pm.columns
        assert "solar_radiation_mj_m2" in df_pm.columns
        expected_factor = 4.87 / math.log(67.8 * 10.0 - 5.42)
        assert df_pm.loc["2026-05-01", "wind_speed_m_s"] == pytest.approx(
            (7.2 / 3.6) * expected_factor
        )
        assert np.isnan(df_pm.loc["2026-05-02", "wind_speed_m_s"])

        # m/s unit reported by Open-Meteo scales only by height factor (no /3.6).
        loc_other = Location(lat=6.3654, lon=2.4183, name="Cotonou")
        penman_ms = provider.fetch_history(
            loc_other,
            start="2026-05-01",
            end="2026-05-03",
            include_penman_vars=True,
        )
        assert penman_ms.to_dataframe().loc[
            "2026-05-01", "wind_speed_m_s"
        ] == pytest.approx(7.2 * expected_factor)
    finally:
        cache.close()

    # Missing daily_units defaults wind_speed_10m_mean conversion cleanly to km/h.
    no_units_payload = _sample_archive_payload(include_penman=True)
    del no_units_payload["daily_units"]
    provider_nu, _, cache_nu, _ = _make_provider(
        tmp_path / "nu",
        [_json_response(no_units_payload, url=OPEN_METEO_ARCHIVE_URL)],
    )
    try:
        nu_series = provider_nu.fetch_history(
            loc,
            start="2026-05-01",
            end="2026-05-03",
            include_penman_vars=True,
        )
        expected_factor = 4.87 / math.log(67.8 * 10.0 - 5.42)
        assert nu_series.to_dataframe().loc[
            "2026-05-01", "wind_speed_m_s"
        ] == pytest.approx((7.2 / 3.6) * expected_factor)
    finally:
        cache_nu.close()


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-10")
@pytest.mark.requirement("CC-08")
def test_provider_validates_arguments_dates_ttl_and_https(tmp_path: Path) -> None:
    """Invalid location, dates, ttl_s, URLs, timezone, and non-HTTPS raise typed errors."""
    loc = Location(lat=9.3372, lon=2.6303, name="Parakou")
    provider, transport, cache, _ = _make_provider(tmp_path, [])
    try:
        with pytest.raises(ValidationError) as exc_loc:
            provider.fetch_forecast("not-a-location")  # type: ignore[arg-type]
        assert exc_loc.value.argument == "location"

        with pytest.raises(ValidationError) as exc_order:
            provider.fetch_history(loc, start="2026-05-10", end="2026-05-01")
        assert exc_order.value.argument == "start"

        for bad_ttl in (0, -5.0, float("nan"), float("inf"), True, "60"):
            with pytest.raises(ValidationError) as exc_ttl:
                provider.fetch_forecast(loc, days=3, ttl_s=bad_ttl)  # type: ignore[arg-type]
            assert exc_ttl.value.argument == "ttl_s"

        with pytest.raises(ValidationError) as exc_pm:
            provider.fetch_history(
                loc,
                start="2026-05-01",
                end="2026-05-02",
                include_penman_vars="yes",  # type: ignore[arg-type]
            )
        assert exc_pm.value.argument == "include_penman_vars"

        with pytest.raises(ValidationError) as exc_url:
            OpenMeteoProvider(forecast_url="   ")
        assert exc_url.value.argument == "forecast_url"

        with pytest.raises(ValidationError) as exc_tz:
            OpenMeteoProvider(timezone="")
        assert exc_tz.value.argument == "timezone"

        assert transport.calls == []
    finally:
        cache.close()

    insecure, insecure_transport, insecure_cache, _ = _make_provider(
        tmp_path,
        [],
        forecast_url="http://api.open-meteo.com/v1/forecast",
        archive_url="http://archive-api.open-meteo.com/v1/archive",
    )
    try:
        with pytest.raises(ConfigurationError) as exc_http_fc:
            insecure.fetch_forecast(loc, days=3)
        assert exc_http_fc.value.key == "url"

        with pytest.raises(ConfigurationError) as exc_http_hist:
            insecure.fetch_history(loc, start="2026-05-01", end="2026-05-02")
        assert exc_http_hist.value.key == "url"
        assert insecure_transport.calls == []
    finally:
        insecure_cache.close()


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-16")
@pytest.mark.parametrize(
    "bad_payload",
    [
        ["not-an-object"],
        {"error": True, "reason": "bad request"},
        {"latitude": 6.3},
        {"daily": "not-a-dict"},
        {"daily": {"time": []}},
        {"daily": {"time": [123]}},
        {"daily": {"time": ["not-a-date"]}},
        {
            "daily": {
                "time": ["2026-06-01", "2026-06-01"],
                "temperature_2m_min": [24.0, 24.0],
                "temperature_2m_max": [32.0, 32.0],
                "precipitation_sum": [0.0, 0.0],
                "precipitation_probability_max": [10, 10],
            }
        },
        {
            "daily": {
                "time": ["2026-06-01", "2026-06-05"],
                "temperature_2m_min": [24.0, 24.0],
                "temperature_2m_max": [32.0, 32.0],
                "precipitation_sum": [0.0, 0.0],
                "precipitation_probability_max": [10, 10],
            }
        },
        {
            "daily": {
                "time": ["2026-06-01"],
                "temperature_2m_min": [24.0],
                "temperature_2m_max": [32.0],
                "precipitation_sum": [0.0],
                "precipitation_probability_max": [10],
            }
        },
        {
            "daily": {
                "time": ["2026-06-01", "2026-06-02"],
                "temperature_2m_min": [24.0, 24.5],
                "temperature_2m_max": [32.0, 32.5],
                "precipitation_sum": [0.0, 1.0],
            }
        },
        {
            "daily": {
                "time": ["2026-06-01", "2026-06-02"],
                "temperature_2m_min": [24.0],
                "temperature_2m_max": [32.0, 32.5],
                "precipitation_sum": [0.0, 1.0],
                "precipitation_probability_max": [10, 20],
            }
        },
        {
            "daily": {
                "time": ["2026-06-01", "2026-06-02"],
                "temperature_2m_min": "not-a-list",
                "temperature_2m_max": [32.0, 32.5],
                "precipitation_sum": [0.0, 1.0],
                "precipitation_probability_max": [10, 20],
            }
        },
        {
            "daily": {
                "time": ["2026-06-01", "2026-06-02"],
                "temperature_2m_min": [True, 24.5],
                "temperature_2m_max": [32.0, 32.5],
                "precipitation_sum": [0.0, 1.0],
                "precipitation_probability_max": [10, 20],
            }
        },
    ],
)
def test_fetch_forecast_rejects_malformed_schema_with_source_unavailable(
    tmp_path: Path,
    bad_payload: object,
) -> None:
    """Malformed Open-Meteo payloads raise SourceUnavailableError without caching."""
    loc = Location(lat=6.3654, lon=2.4183, name="Cotonou")
    provider, _, cache, _ = _make_provider(tmp_path, [_json_response(bad_payload)])
    try:
        with pytest.raises(SourceUnavailableError) as exc_info:
            provider.fetch_forecast(loc, days=2)
        assert exc_info.value.source == "open-meteo"
        assert cache.stats().total_entries == 0
    finally:
        cache.close()


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-16")
@pytest.mark.requirement("CC-09")
@pytest.mark.requirement("CC-10")
def test_provider_handles_non_json_http_errors_timeouts_and_unsupported_wind_unit(
    tmp_path: Path,
) -> None:
    """Non-JSON, HTTP 5xx/4xx, timeout, and bad wind units raise SourceUnavailableError."""
    loc = Location(lat=6.3654, lon=2.4183, name="Cotonou")

    html_resp = HttpResponse(
        status_code=200,
        url=OPEN_METEO_FORECAST_URL,
        headers={"Content-Type": "application/json"},
        content=b"<html>oops</html>",
        content_type="application/json",
    )
    provider_html, _, cache_html, _ = _make_provider(tmp_path / "h1", [html_resp])
    try:
        with pytest.raises(SourceUnavailableError) as exc_html:
            provider_html.fetch_forecast(loc, days=2)
        assert exc_html.value.source == "open-meteo"
        assert cache_html.stats().total_entries == 0
    finally:
        cache_html.close()

    # Retryable 503 exhausted with bounded exponential backoff via kadi._http.
    err_503 = _json_response({"error": True}, status_code=503)
    provider_503, transport_503, cache_503, sleeps_503 = _make_provider(
        tmp_path / "h2", [err_503, err_503, err_503], max_retries=2
    )
    try:
        with pytest.raises(SourceUnavailableError) as exc_503:
            provider_503.fetch_forecast(loc, days=2)
        assert exc_503.value.source == "open-meteo"
        assert exc_503.value.status_code == 503
        assert len(transport_503.calls) == 3
        assert sleeps_503 == [0.5, 1.0]
        assert cache_503.stats().total_entries == 0
    finally:
        cache_503.close()

    # Network timeout raises SourceUnavailableError without fallback.
    provider_to, _, cache_to, _ = _make_provider(
        tmp_path / "h3", [requests.Timeout("timed out")], max_retries=0
    )
    try:
        with pytest.raises(SourceUnavailableError) as exc_to:
            provider_to.fetch_history(loc, start="2026-05-01", end="2026-05-02")
        assert exc_to.value.source == "open-meteo"
        assert cache_to.stats().total_entries == 0
    finally:
        cache_to.close()

    # Unsupported wind unit in daily_units raises SourceUnavailableError.
    bad_wind = _sample_archive_payload(include_penman=True, wind_unit="knots")
    provider_w, _, cache_w, _ = _make_provider(
        tmp_path / "h4", [_json_response(bad_wind, url=OPEN_METEO_ARCHIVE_URL)]
    )
    try:
        with pytest.raises(SourceUnavailableError) as exc_w:
            provider_w.fetch_history(
                loc, start="2026-05-01", end="2026-05-03", include_penman_vars=True
            )
        assert exc_w.value.source == "open-meteo"
    finally:
        cache_w.close()

    # Non-string wind unit raises SourceUnavailableError.
    bad_wind_type = _sample_archive_payload(include_penman=True)
    bad_wind_type["daily_units"]["wind_speed_10m_mean"] = 42  # type: ignore[index]
    provider_wt, _, cache_wt, _ = _make_provider(
        tmp_path / "h5", [_json_response(bad_wind_type, url=OPEN_METEO_ARCHIVE_URL)]
    )
    try:
        with pytest.raises(SourceUnavailableError) as exc_wt:
            provider_wt.fetch_history(
                loc, start="2026-05-01", end="2026-05-03", include_penman_vars=True
            )
        assert exc_wt.value.source == "open-meteo"
    finally:
        cache_wt.close()

    # Non-standard JSON NaN/Infinity tokens are rejected with SourceUnavailableError.
    nan_resp = HttpResponse(
        status_code=200,
        url=OPEN_METEO_FORECAST_URL,
        headers={"Content-Type": "application/json"},
        content=(
            b'{"daily":{"time":["2026-06-01"],'
            b'"temperature_2m_min":[NaN],"temperature_2m_max":[32.0],'
            b'"precipitation_sum":[0.0],"precipitation_probability_max":[10]}}'
        ),
        content_type="application/json",
    )
    provider_nan, _, cache_nan, _ = _make_provider(tmp_path / "h6", [nan_resp])
    try:
        with pytest.raises(SourceUnavailableError) as exc_nan:
            provider_nan.fetch_forecast(loc, days=1)
        assert exc_nan.value.source == "open-meteo"
    finally:
        cache_nan.close()


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-22")
def test_provider_rejects_impossible_physical_values_without_caching(
    tmp_path: Path,
) -> None:
    """Physically impossible API values raise ValidationError and are never cached."""
    loc = Location(lat=6.3654, lon=2.4183, name="Cotonou")
    bad_physical = _sample_forecast_payload(days=2)
    bad_physical["daily"]["precipitation_sum"] = [-2.5, 0.0]  # type: ignore[index]

    provider, _, cache, _ = _make_provider(tmp_path, [_json_response(bad_physical)])
    try:
        with pytest.raises(ValidationError) as exc_info:
            provider.fetch_forecast(loc, days=2)
        assert exc_info.value.argument == "precip_mm"
        assert cache.stats().total_entries == 0
    finally:
        cache.close()


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-14")
@pytest.mark.requirement("FR-WE-15")
@pytest.mark.requirement("CC-12")
def test_cache_ttl_default_override_expiration_isolation_and_recovery(
    tmp_path: Path,
) -> None:
    """Cache serves hits within TTL, expires deterministically, isolates keys, and recovers from corruption."""
    clock = _MutableClock(datetime(2026, 6, 1, 12, 0, tzinfo=UTC))
    cotonou = Location(lat=6.3654, lon=2.4183, name="Cotonou")
    parakou = Location(lat=9.3372, lon=2.6303, name="Parakou")

    p1 = _sample_forecast_payload(days=3, start=date(2026, 6, 1))
    p2 = _sample_forecast_payload(days=3, start=date(2026, 6, 2))
    p_parakou = _sample_forecast_payload(days=3, start=date(2026, 6, 1))
    p_parakou["daily"]["precipitation_sum"] = [10.0, 20.0, 30.0]  # type: ignore[index]

    provider, transport, cache, _ = _make_provider(
        tmp_path,
        [
            _json_response(p1),
            _json_response(p_parakou),
            _json_response(p2),
            requests.ConnectionError("offline after expiry"),
        ],
        clock=clock,
    )
    try:
        # 1. Cold miss -> 1 HTTP call
        first = provider.fetch_forecast(cotonou, days=3)
        assert len(transport.calls) == 1
        assert cache.stats().total_entries == 1

        # 2. Warm hit just before 24h expiry -> 0 additional HTTP calls, identical provenance
        clock.advance(seconds=DEFAULT_FORECAST_TTL_S - 1.0)
        second = provider.fetch_forecast(cotonou, days=3)
        assert len(transport.calls) == 1
        assert second == first
        assert second.input_provenance == first.input_provenance

        # Mutating caller's copy never affects cached entry
        mutated = second.to_dataframe()
        mutated.loc[:, "precip_mm"] = 999.0
        assert (
            provider.fetch_forecast(cotonou, days=3).to_dataframe()["precip_mm"].iloc[0]
            == 0.0
        )

        # 3. Different locality -> distinct cache key -> 2nd HTTP call
        parakou_fc = provider.fetch_forecast(parakou, days=3)
        assert len(transport.calls) == 2
        assert parakou_fc.to_dataframe()["precip_mm"].iloc[0] == 10.0

        # 4. Advance past 24h default TTL -> expired -> 3rd HTTP call with custom short TTL
        clock.advance(seconds=2.0)
        refreshed = provider.fetch_forecast(cotonou, days=3, ttl_s=60.0)
        assert len(transport.calls) == 3
        assert refreshed.start_date == date(2026, 6, 2)
        assert (
            refreshed.input_provenance[0].fetched_at_utc
            > first.input_provenance[0].fetched_at_utc
        )

        # 5. Custom 60s TTL expires -> network failure raises without returning stale data
        clock.advance(seconds=61.0)
        with pytest.raises(SourceUnavailableError) as exc_offline:
            provider.fetch_forecast(cotonou, days=3, ttl_s=60.0)
        assert exc_offline.value.source == "open-meteo"
        assert len(transport.calls) == 4
    finally:
        cache.close()

    # Archive default 365-day TTL test + corrupted JSON payload recovery
    hist_clock = _MutableClock(datetime(2026, 1, 1, 0, 0, tzinfo=UTC))
    hist_provider, hist_transport, hist_cache, _ = _make_provider(
        tmp_path / "hist",
        [
            _json_response(_sample_archive_payload(), url=OPEN_METEO_ARCHIVE_URL),
            _json_response(_sample_archive_payload(), url=OPEN_METEO_ARCHIVE_URL),
            _json_response(_sample_archive_payload(), url=OPEN_METEO_ARCHIVE_URL),
        ],
        clock=hist_clock,
    )
    try:
        h1 = hist_provider.fetch_history(parakou, start="2026-05-01", end="2026-05-03")
        assert len(hist_transport.calls) == 1

        # 365 days - 1s: still a hit
        hist_clock.advance(seconds=DEFAULT_HISTORY_TTL_S - 1.0)
        h2 = hist_provider.fetch_history(parakou, start="2026-05-01", end="2026-05-03")
        assert len(hist_transport.calls) == 1
        assert h2 == h1

        # 365 days + 1s: expired -> re-fetches
        hist_clock.advance(seconds=2.0)
        _ = hist_provider.fetch_history(parakou, start="2026-05-01", end="2026-05-03")
        assert len(hist_transport.calls) == 2

        # Tampered cached JSON records of various invalid shapes trigger warn+delete+refetch.
        from kadi._types import ProvenanceEntry
        from kadi.cache import build_cache_key

        key = build_cache_key(
            "weather.open_meteo.history",
            {
                "endpoint": OPEN_METEO_ARCHIVE_URL,
                "lat": parakou.lat,
                "lon": parakou.lon,
                "start": "2026-05-01",
                "end": "2026-05-03",
                "variables": "temperature_2m_min,temperature_2m_max,precipitation_sum",
                "timezone": "Africa/Porto-Novo",
            },
        )
        tampered_payloads: list[object] = [
            ["not-a-dict"],
            {"corrupted": True},
            {
                "start_date": "bad-date",
                "end_date": "2026-05-03",
                "dates": ["2026-05-01"],
                "columns": {},
            },
            {
                "start_date": "2026-05-01",
                "end_date": "2026-05-03",
                "dates": [],
                "columns": {},
            },
            {
                "start_date": "2026-05-01",
                "end_date": "2026-05-03",
                "dates": ["2026-05-01"],
                "columns": {"temp_min_c": [23.0]},
            },
            {
                "start_date": "2026-05-01",
                "end_date": "2026-05-03",
                "dates": ["2026-05-01"],
                "columns": {
                    "temp_min_c": [True],
                    "temp_max_c": [33.0],
                    "precip_mm": [0.0],
                },
            },
        ]
        for idx, bad_cached in enumerate(tampered_payloads, start=3):
            hist_transport._responses.append(
                _json_response(_sample_archive_payload(), url=OPEN_METEO_ARCHIVE_URL)
            )
            hist_cache.set(
                "weather.open_meteo.history",
                key,
                bad_cached,  # type: ignore[arg-type]
                schema_version="weather.open_meteo.v1",
                provenance=ProvenanceEntry("open-meteo", False, hist_clock()),
                ttl_s=3600.0,
            )
            recovered = hist_provider.fetch_history(
                parakou, start="2026-05-01", end="2026-05-03"
            )
            assert len(hist_transport.calls) == idx
            assert recovered.source == "open-meteo"
    finally:
        hist_cache.close()


@pytest.mark.unit
@pytest.mark.requirement("CC-12")
def test_provider_normalizes_naive_clock_to_utc(tmp_path: Path) -> None:
    """A naive injected clock is normalized to timezone-aware UTC in ProvenanceEntry."""
    loc = Location(lat=6.3654, lon=2.4183, name="Cotonou")
    naive_clock = _MutableClock(datetime(2026, 6, 1, 14, 0))
    provider, _, cache, _ = _make_provider(
        tmp_path,
        [_json_response(_sample_forecast_payload(days=2))],
        clock=naive_clock,
    )
    try:
        series = provider.fetch_forecast(loc, days=2)
        fetched = series.input_provenance[0].fetched_at_utc
        assert fetched.tzinfo == UTC
        assert fetched == datetime(2026, 6, 1, 14, 0, tzinfo=UTC)
    finally:
        cache.close()
