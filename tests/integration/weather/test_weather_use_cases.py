"""Offline end-to-end use-case tests for ``kadi.weather`` (UC-2, UC-3, UC-5, UC-6, UC-8).

Intentionally omits ``@pytest.mark.integration`` so these deterministic,
offline, frozen-dataset system scenarios execute in the default blocking CI
suite across Python 3.12, 3.13, 3.14, and ``tests-no-geo``.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
import pandas as pd
import pytest

from kadi._http import HttpClient, HttpResponse
from kadi._types import ProvenanceEntry, RainForecast, RainProbabilityResult
from kadi.cache import CacheStore
from kadi.config import Settings
from kadi.errors import DataError, SourceUnavailableError, ValidationError
from kadi.weather import (
    CessationResult,
    DroughtResult,
    GDDResult,
    LocalityReport,
    Location,
    OnsetResult,
    OpenMeteoProvider,
    RainProbResult,
    SoilParameters,
    WaterBalanceReport,
    WaterBalanceResult,
    Weather,
    WeatherSeries,
    build_daily_series,
    et0_penman_monteith,
    export_locality_report,
)
from kadi.weather.simulation import SyntheticWeatherProvider, simulated_weather

_REPO_ROOT = Path(__file__).resolve().parents[3]
_UC2_ARCHIVE_JSON = (
    _REPO_ROOT
    / "tests/reference/datasets/v1.0.0/uc2/open_meteo_era5_abomey_1991_2020_raw.json"
)
_UC2_GDD_ORACLE = _REPO_ROOT / "tests/reference/oracles/uc2/gdd_maize_2020_oracle.json"
_UC3_WB_ORACLE = (
    _REPO_ROOT / "tests/reference/oracles/uc3/water_balance_invariants_oracle.json"
)
_UC5_FC_COTONOU = (
    _REPO_ROOT
    / "tests/reference/datasets/v1.0.0/uc5/open_meteo_forecast_cotonou_raw.json"
)


class _FrozenOpenMeteoTransport:
    """Offline mock transport serving frozen Open-Meteo archive and forecast payloads."""

    def __init__(
        self,
        *,
        archive_payload: bytes | None = None,
        forecast_payload: bytes | None = None,
        fail_archive: bool = False,
        fail_forecast: bool = False,
    ) -> None:
        self._archive_bytes = archive_payload
        self._forecast_bytes = forecast_payload
        self._fail_archive = fail_archive
        self._fail_forecast = fail_forecast
        self.archive_calls = 0
        self.forecast_calls = 0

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
        parsed = urlsplit(url)
        if parsed.scheme == "https" and parsed.hostname == "archive-api.open-meteo.com":
            self.archive_calls += 1
            if self._fail_archive or self._archive_bytes is None:
                raise SourceUnavailableError("Archive unavailable", source="open-meteo")
            return HttpResponse(
                status_code=200,
                headers={"content-type": "application/json"},
                content=self._archive_bytes,
                content_type="application/json",
                url=url,
            )
        self.forecast_calls += 1
        if self._fail_forecast or self._forecast_bytes is None:
            raise SourceUnavailableError("Forecast unavailable", source="open-meteo")
        payload = json.loads(self._forecast_bytes.decode("utf-8"))
        if isinstance(params, dict) and "forecast_days" in params:
            n_days = int(params["forecast_days"])
            daily = payload.get("daily", {})
            payload["daily"] = {
                k: v[:n_days] if isinstance(v, list) else v for k, v in daily.items()
            }
        return HttpResponse(
            status_code=200,
            headers={"content-type": "application/json"},
            content=json.dumps(payload).encode("utf-8"),
            content_type="application/json",
            url=url,
        )


def _make_frozen_weather(
    tmp_path: Path,
    *,
    lat: float = 9.3041,
    lon: float = 2.0890,
    name: str = "Abomey-Grid",
    fail_archive: bool = False,
    fail_forecast: bool = False,
    clock_dt: datetime = datetime(2021, 1, 1, 9, 0, tzinfo=UTC),
) -> tuple[Weather, _FrozenOpenMeteoTransport, HttpClient, CacheStore]:
    """Create a Weather facade backed by OpenMeteoProvider over frozen JSON fixtures."""
    transport = _FrozenOpenMeteoTransport(
        archive_payload=_UC2_ARCHIVE_JSON.read_bytes(),
        forecast_payload=_UC5_FC_COTONOU.read_bytes(),
        fail_archive=fail_archive,
        fail_forecast=fail_forecast,
    )
    settings = Settings(
        cache_dir=tmp_path,
        cache_db_path=tmp_path / "uc_cache.db",
        http_max_retries=0,
    )
    client = HttpClient(settings, transport=transport)
    cache = CacheStore(tmp_path / "uc_cache.db", clock=lambda: clock_dt)
    provider = OpenMeteoProvider(
        http_client=client,
        cache=cache,
        settings=settings,
        clock=lambda: clock_dt,
    )
    weather = Weather(
        lat=lat,
        lon=lon,
        name=name,
        settings=settings,
        cache=cache,
        http_client=client,
        history_provider=provider,
        forecast_provider=provider,
        clock=lambda: clock_dt,
    )
    return weather, transport, client, cache


@pytest.mark.system
@pytest.mark.use_case("UC-2")
@pytest.mark.requirement("FR-WE-01")
@pytest.mark.requirement("FR-WE-02")
@pytest.mark.requirement("FR-WE-03")
@pytest.mark.requirement("FR-WE-30")
@pytest.mark.requirement("FR-WE-34")
@pytest.mark.requirement("FR-WE-40")
@pytest.mark.requirement("FR-WE-60")
@pytest.mark.requirement("FR-WE-62")
@pytest.mark.requirement("FR-WE-70")
@pytest.mark.requirement("FR-WE-71")
@pytest.mark.requirement("FR-WE-72")
@pytest.mark.requirement("FR-WE-74")
def test_uc2_end_to_end_nominal_alternatives_and_errors(tmp_path: Path) -> None:
    """UC-2: Full seasonal characterization, oracle parity, single fetch (A4), A1-A3, and E2-a..E2-e."""
    weather, transport, client, cache = _make_frozen_weather(tmp_path)
    try:
        assert weather.location.zone == "north"
        assert weather.location.regime == "unimodal"
        assert transport.archive_calls == 0

        # Nominal UC-2 steps 1-6: onset, cessation, GDD, SPI-3 all share 1 archive fetch (A4).
        hist = weather.history(start="1991-01-01", end="2020-12-31")
        onset_res = weather.onset(year=2020)
        cess_res = weather.cessation(year=2020)
        gdd_oracle = json.loads(_UC2_GDD_ORACLE.read_text(encoding="utf-8"))
        gdd_uncapped = weather.growing_degree_days(
            "maize", start="2020-05-01", end="2020-08-28"
        )
        gdd_capped = weather.growing_degree_days(
            "maize", start="2020-05-01", end="2020-08-28", t_upper=30.0
        )
        drought_res = weather.drought(method="spi", window_months=3)

        assert transport.archive_calls == 1
        assert transport.forecast_calls == 0

        assert isinstance(hist, WeatherSeries) and hist.simulated is False
        assert isinstance(onset_res, OnsetResult)
        assert onset_res.onset_1 == date(2020, 5, 22)
        assert onset_res.algorithm == "sivakumar"
        assert onset_res.reliable is True
        assert onset_res.years_count == 30

        assert isinstance(cess_res, CessationResult)
        assert cess_res.cessation_1 == date(2020, 10, 10)
        assert cess_res.duration_days_1 == 141

        assert isinstance(gdd_uncapped, GDDResult)
        assert gdd_uncapped.gdd_accumulated == pytest.approx(
            gdd_oracle["independent_values"]["gdd_simple_tbase10_no_cap"], abs=1e-4
        )
        assert gdd_capped.gdd_accumulated == pytest.approx(
            gdd_oracle["independent_values"]["gdd_capped_tbase10_tupper30"], abs=1e-4
        )

        assert isinstance(drought_res, DroughtResult) and drought_res.spi is not None
        assert drought_res.spi.window_months == 3
        assert drought_res.spi.reference_month == 12
        assert drought_res.spi.sample_years == 30
        assert drought_res.spi.spi == pytest.approx(-0.650328, abs=1e-5)
        assert drought_res.spi.severity == "near_normal"

        # UC-E2-d: unknown crop -> ValidationError.
        with pytest.raises(ValidationError) as exc_crop:
            weather.growing_degree_days("manioc", start="2020-05-01", end="2020-05-10")
        assert exc_crop.value.argument == "crop"
    finally:
        client.close()
        cache.close()

    # A1 (bimodal/transitional) and A3 (isolated simulated_weather).
    sim_south = simulated_weather(
        6.3654,
        2.4183,
        "Cotonou",
        seed=42,
        clock=lambda: datetime(2026, 12, 31, tzinfo=UTC),
    )
    south_onset = sim_south.onset(year=2025)
    assert south_onset.algorithm == "walter_anyadike"
    assert south_onset.regime == "bimodal"
    assert south_onset.simulated is True

    # A2: dry series returns None for onset without out-of-window date.
    class _DryProvider:
        source_name = "open-meteo"

        def fetch_history(
            self,
            location: Location,
            *,
            start: date,
            end: date,
            ttl_s: float = 31_536_000.0,
        ) -> WeatherSeries:
            dates = pd.date_range(start, end, freq="D")
            df = pd.DataFrame(
                {
                    "date": dates,
                    "precip_mm": [0.0] * len(dates),
                    "temp_min_c": [np.nan] * len(dates),
                    "temp_max_c": [np.nan] * len(dates),
                }
            )
            prov = (
                ProvenanceEntry("open-meteo", False, datetime(2026, 1, 1, tzinfo=UTC)),
            )
            return build_daily_series(
                df, location, start=start, end=end, source="open-meteo", provenance=prov
            )

    w_dry = Weather(
        lat=9.3372, lon=2.6303, name="Parakou", history_provider=_DryProvider()
    )
    w_dry.history(start="2025-01-01", end="2025-12-31")
    assert w_dry.onset(year=2025).onset_1 is None
    # UC-E2-c: < 30 years for SPI -> DataError with CC-02 counts.
    with pytest.raises(DataError) as exc_spi:
        w_dry.drought(method="spi", window_months=3)
    assert exc_spi.value.required_count == 30
    # UC-E2-e: missing temperatures -> DataError (distinct from 0.0 GDD).
    with pytest.raises(DataError):
        w_dry.growing_degree_days("maize", start="2025-05-01", end="2025-05-10")

    # UC-E2-a: out-of-Benin coordinates -> ValidationError.
    with pytest.raises(ValidationError):
        Weather(lat=6.13, lon=1.22, name="Lome")

    # UC-E2-b: provider unavailable -> SourceUnavailableError, no silent simulation.
    w_fail, _t, c_fail, k_fail = _make_frozen_weather(
        tmp_path / "fail_uc2", fail_archive=True
    )
    try:
        with pytest.raises(SourceUnavailableError):
            w_fail.onset(year=2020)
    finally:
        c_fail.close()
        k_fail.close()


@pytest.mark.system
@pytest.mark.use_case("UC-3")
@pytest.mark.requirement("FR-WE-50")
@pytest.mark.requirement("FR-WE-51")
@pytest.mark.requirement("FR-WE-52")
@pytest.mark.requirement("FR-WE-53")
@pytest.mark.requirement("FR-WE-54")
@pytest.mark.requirement("FR-WE-55")
@pytest.mark.requirement("FR-WE-56")
@pytest.mark.requirement("FR-WE-57")
@pytest.mark.requirement("FR-WE-58")
@pytest.mark.requirement("FR-X-02")
def test_uc3_end_to_end_water_balance_report_alternatives_and_errors(
    tmp_path: Path,
) -> None:
    """UC-3: Nominal FAO-56 Ch. 8 water balance, multi-crop report, A1-A4, and E3-a..E3-d."""
    weather, transport, client, cache = _make_frozen_weather(tmp_path)
    try:
        weather.history(start="1991-01-01", end="2020-12-31")
        wb = weather.water_balance(
            crop="maize",
            soil="loamy",
            start="2020-05-01",
            end="2020-08-28",
        )
        assert isinstance(wb, WaterBalanceResult)
        wb_df = wb.to_dataframe()
        oracle = json.loads(_UC3_WB_ORACLE.read_text(encoding="utf-8"))
        assert float(wb_df["et0_mm"].sum()) == pytest.approx(
            oracle["independent_et0_hargreaves_mm"]["sum"], abs=1e-3
        )
        assert np.allclose(
            wb_df["reserve_mm"] + wb_df["deficit_mm"], wb.soil.taw_mm, atol=1e-9
        )
        assert np.allclose(
            wb_df["etc_mm"], wb_df["eta_mm"] + wb_df["unmet_etc_mm"], atol=1e-9
        )

        # A2: multi-crop water_balance_report reusing cached history (FR-X-02).
        report = weather.water_balance_report(
            crops=("maize", "rice"),
            soil="loamy",
            start="2020-05-01",
            end="2020-08-28",
        )
        assert isinstance(report, WaterBalanceReport)
        assert set(report.results_by_crop.keys()) == {"maize", "rice"}
        assert set(report.stress_days_by_crop.keys()) == {"maize", "rice"}

        # A3 (explicit SoilParameters) & A4 (explicit depletion_fraction).
        custom_soil = SoilParameters(
            soil_class="loamy",
            taw_mm=140.0,
            cn_amc2=75.0,
            ksat_mm_h=12.0,
            source="Field measurement",
        )
        wb_custom = weather.water_balance(
            crop="rice",
            soil=custom_soil,
            start="2020-05-01",
            end="2020-08-28",
            depletion_fraction=0.25,
        )
        assert wb_custom.soil == custom_soil
        assert transport.archive_calls == 1

        # UC-E3-a & UC-E3-b: invalid soil / crop -> ValidationError.
        with pytest.raises(ValidationError):
            weather.water_balance(
                crop="maize",
                soil="argileux",
                start="2020-05-01",
                end="2020-05-10",  # type: ignore[arg-type]
            )
        with pytest.raises(ValidationError):
            weather.water_balance(
                crop="manioc", soil="loamy", start="2020-05-01", end="2020-05-10"
            )
    finally:
        client.close()
        cache.close()

    # A1 (Penman-Monteith) & UC-E3-c (invalid RH).
    sim = simulated_weather(9.3372, 2.6303, "Parakou", seed=5)
    wb_pm = sim.water_balance(
        crop="maize",
        soil="loamy",
        start="2025-05-01",
        end="2025-05-20",
        elevation_m=324.0,
    )
    assert wb_pm.et0_method == "penman_monteith"

    with pytest.raises(ValidationError):
        et0_penman_monteith(
            temp_min_c=20.0,
            temp_max_c=32.0,
            relative_humidity_pct=120.0,
            wind_speed_m_s=2.0,
            solar_radiation_mj_m2=20.0,
            lat_deg=9.3,
            elevation_m=300.0,
            day_of_year=150,
        )

    # UC-E3-d: missing precipitation raises DataError with affected ISO date.
    class _NanPrecipProvider:
        source_name = "open-meteo"

        def fetch_history(
            self,
            location: Location,
            *,
            start: date,
            end: date,
            ttl_s: float = 31_536_000.0,
        ) -> WeatherSeries:
            dates = pd.date_range(start, end, freq="D")
            df = pd.DataFrame(
                {
                    "date": dates,
                    "precip_mm": [2.0, np.nan, 0.0][: len(dates)],
                    "temp_min_c": [22.0] * len(dates),
                    "temp_max_c": [32.0] * len(dates),
                }
            )
            prov = (
                ProvenanceEntry("open-meteo", False, datetime(2026, 1, 1, tzinfo=UTC)),
            )
            return build_daily_series(
                df, location, start=start, end=end, source="open-meteo", provenance=prov
            )

    w_nan = Weather(
        lat=9.3372, lon=2.6303, name="Parakou", history_provider=_NanPrecipProvider()
    )
    with pytest.raises(DataError, match="2025-05-02"):
        w_nan.water_balance(
            crop="maize", soil="loamy", start="2025-05-01", end="2025-05-03"
        )


@pytest.mark.system
@pytest.mark.use_case("UC-5")
@pytest.mark.requirement("FR-MA-39")
@pytest.mark.requirement("FR-WE-66")
@pytest.mark.requirement("FR-WE-67")
def test_uc5_weather_satisfies_rain_forecast_protocol_and_market_bridge(
    tmp_path: Path,
) -> None:
    """UC-5 (weather side): Weather satisfies RainForecast without circular import and feeds logistics bridge."""
    weather, _transport, client, cache = _make_frozen_weather(
        tmp_path, lat=6.3654, lon=2.4183, name="Cotonou"
    )
    try:
        weather.history(start="1991-01-01", end="2020-12-31")
        assert isinstance(weather, RainForecast)

        res = weather.rain_probability(days=6)
        assert isinstance(res, RainProbResult)
        assert isinstance(res, RainProbabilityResult)
        assert res.days == 6
        assert res.event_aligned is False
        assert res.experimental is True
        assert res.calibrated is False
        assert 0.0 <= res.tomorrow <= 1.0

        # Fake consumer depending strictly on kadi._types.RainForecast.
        def _fake_market_road_factor(rain_source: RainForecast) -> float:
            prob = rain_source.rain_probability(days=1)
            assert isinstance(prob, RainProbabilityResult)
            return 1.0 + 0.4 * prob.tomorrow

        factor = _fake_market_road_factor(weather)
        assert factor == pytest.approx(1.0 + 0.4 * res.tomorrow, abs=1e-12)

        # Transitional legacy market bridge consumes Weather.rain_probability natively (4A).
        from kadi.market.logistics import _rain_prob

        assert _rain_prob(weather) == pytest.approx(res.tomorrow, abs=1e-12)
    finally:
        client.close()
        cache.close()


@pytest.mark.system
@pytest.mark.use_case("UC-6")
@pytest.mark.requirement("FR-X-01")
@pytest.mark.requirement("FR-X-05")
@pytest.mark.requirement("FR-X-06")
@pytest.mark.requirement("CC-01")
@pytest.mark.requirement("CC-06")
@pytest.mark.requirement("CC-14")
def test_uc6_locality_report_export_reproducibility_and_error_paths(
    tmp_path: Path,
) -> None:
    """UC-6: LocalityReport generation, lossless JSON/CSV export, reproducibility, and E6-a..E6-c."""
    weather, _transport, client, cache = _make_frozen_weather(tmp_path)
    try:
        weather.history(start="1991-01-01", end="2020-12-31")
        report = weather.locality_report(
            crops=("maize", "sorghum"),
            sowing_date="2020-05-01",
            reference_date="2020-08-28",
            spi_window_months=3,
            forecast_days=6,
        )
        assert isinstance(report, LocalityReport)
        assert report.simulated is False
        assert report.onset is not None and report.onset.onset_1 == date(2020, 5, 22)
        assert report.cessation is not None
        assert set(report.gdd.keys()) == {"maize", "sorghum"}
        assert report.spi is not None and report.spi.severity == "near_normal"
        assert report.rain_probability is not None and report.rain_probability.days == 6
        assert report.unavailable_indicators == {}

        # Export JSON (A1) & CSV (FR-X-05) via kadi.io.write and verify reproducibility (A2).
        json_1 = export_locality_report(report, tmp_path / "abomey_1.json")
        json_2 = export_locality_report(report, tmp_path / "abomey_2.json")
        assert json_1.read_bytes() == json_2.read_bytes()

        csv_1 = export_locality_report(report, tmp_path / "abomey_1.csv")
        csv_2 = export_locality_report(report, tmp_path / "abomey_2.csv")
        assert csv_1.read_bytes() == csv_2.read_bytes()

        parsed_json = json.loads(json_1.read_text(encoding="utf-8"))
        assert parsed_json[0]["simulated"] is False
        assert parsed_json[0]["input_provenance"][0]["source"] == "open-meteo"
        assert len(parsed_json[0]["rain_probability"]["horizons"]) == 6

        parsed_csv = pd.read_csv(csv_1)
        assert bool(parsed_csv.loc[0, "simulated"]) is False
        assert "open-meteo" in str(parsed_csv.loc[0, "input_provenance"])

        # UC-E6-c: missing export directory raises SourceUnavailableError naming the path.
        with pytest.raises(SourceUnavailableError) as exc_dir:
            export_locality_report(report, tmp_path / "missing_dir" / "out.json")
        assert "missing_dir" in str(exc_dir.value)
    finally:
        client.close()
        cache.close()

    # UC-E6-a: forecast failure degrades rain_probability explicitly without fallback.
    w_no_fc, _t2, c2, k2 = _make_frozen_weather(tmp_path / "no_fc", fail_forecast=True)
    try:
        w_no_fc.history(start="1991-01-01", end="2020-12-31")
        degraded = w_no_fc.locality_report(
            crops=("maize",),
            sowing_date="2020-05-01",
            reference_date="2020-08-28",
            forecast_days=6,
        )
        assert degraded.onset is not None
        assert degraded.spi is not None
        assert degraded.rain_probability is None
        assert "rain_probability" in degraded.unavailable_indicators
        assert (
            "SourceUnavailableError"
            in degraded.unavailable_indicators["rain_probability"]
        )
    finally:
        c2.close()
        k2.close()


@pytest.mark.system
@pytest.mark.use_case("UC-8")
@pytest.mark.requirement("FR-WE-73")
@pytest.mark.requirement("FR-WE-74")
@pytest.mark.requirement("FR-X-06")
@pytest.mark.requirement("CC-01")
@pytest.mark.requirement("CC-05")
@pytest.mark.requirement("CC-06")
def test_uc8_isolated_weather_simulation_determinism_mixing_and_no_fallback(
    tmp_path: Path,
) -> None:
    """UC-8 (weather side): Deterministic isolated simulation, viral mixing (A1), and E8-a."""

    def clock():
        return datetime(2026, 10, 15, 10, 0, tzinfo=UTC)

    w1 = simulated_weather(9.3372, 2.6303, "Parakou", seed=2026, clock=clock)
    w2 = simulated_weather(9.3372, 2.6303, "Parakou", seed=2026, clock=clock)

    rep1 = w1.locality_report(
        crops=("maize",),
        sowing_date="2025-05-15",
        reference_date="2025-09-15",
        forecast_days=7,
    )
    rep2 = w2.locality_report(
        crops=("maize",),
        sowing_date="2025-05-15",
        reference_date="2025-09-15",
        forecast_days=7,
    )
    assert rep1.to_dict() == rep2.to_dict()
    assert rep1.simulated is True
    assert rep1.input_provenance[0].source == "kadi-synthetic-weather"

    out_1 = export_locality_report(rep1, tmp_path / "uc8_1.json")
    out_2 = export_locality_report(rep2, tmp_path / "uc8_2.json")
    assert out_1.read_bytes() == out_2.read_bytes()

    # A1: mixing real history + synthetic forecast produces simulated=True virally (CC-05).
    w_real, _t, client, cache = _make_frozen_weather(tmp_path / "mix")
    try:
        sim_fc = SyntheticWeatherProvider(seed=9, clock=clock)
        w_mixed = Weather(
            lat=9.3041,
            lon=2.0890,
            name="Abomey-Mixed",
            history_provider=w_real._resolve_history_provider(),
            forecast_provider=sim_fc,
            clock=clock,
        )
        w_mixed.history(start="1991-01-01", end="2020-12-31")
        mixed_rp = w_mixed.rain_probability(days=3)
        assert mixed_rp.simulated is True
        sources = {p.source for p in mixed_rp.input_provenance}
        assert {"open-meteo", "kadi-synthetic-weather"}.issubset(sources)
    finally:
        client.close()
        cache.close()

    # UC-E8-a: production Weather never activates simulation when offline.
    w_offline, _t3, c3, k3 = _make_frozen_weather(
        tmp_path / "offline", fail_archive=True, fail_forecast=True
    )
    try:
        with pytest.raises(SourceUnavailableError):
            w_offline.forecast(days=3)
    finally:
        c3.close()
        k3.close()
