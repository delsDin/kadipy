"""Offline UC-3 integration and oracle verification for ``kadi.weather.water`` and ``Weather``.

Intentionally omits ``@pytest.mark.integration`` so these deterministic offline
oracle and facade tests run in the default blocking CI suite. Replays the
frozen Abomey 2020 maize cycle dataset against the frozen
``tests/reference/oracles/uc3/water_balance_invariants_oracle.json`` oracle
(``OR-WE-07``) and validates ``UC-3`` main and alternative flows (A1
Penman-Monteith, A2 multi-crop report ``FR-X-02``, A3 explicit ``SoilParameters``,
``FR-WE-72`` session history reuse, and zero-fallback ``SoilGridsProvider``).
"""

from __future__ import annotations

import json
import math
from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd
import pytest

from kadi._types import ProvenanceEntry
from kadi.errors import DataError, SourceUnavailableError, ValidationError
from kadi.weather import (
    Location,
    SoilClass,
    SoilParameters,
    Weather,
    WeatherSeries,
    build_daily_series,
    water_balance,
)

_REPO_ROOT = Path(__file__).resolve().parents[3]
_UC3_MAIZE_CSV = (
    _REPO_ROOT
    / "tests"
    / "reference"
    / "datasets"
    / "v1.0.0"
    / "uc3"
    / "water_balance_maize_cycle_2020.csv"
)
_UC3_ORACLE_JSON = (
    _REPO_ROOT
    / "tests"
    / "reference"
    / "oracles"
    / "uc3"
    / "water_balance_invariants_oracle.json"
)
_WIND_10M_TO_2M = 4.87 / math.log(67.8 * 10.0 - 5.42)


def _load_uc3_canonical_df(*, include_penman: bool = True) -> pd.DataFrame:
    """Load the frozen UC-3 120-day CSV mapped to canonical v2 columns."""
    raw = pd.read_csv(_UC3_MAIZE_CSV)
    data: dict[str, object] = {
        "date": raw["date"],
        "precip_mm": raw["precipitation"],
        "temp_min_c": raw["temperature_min"],
        "temp_max_c": raw["temperature_max"],
    }
    if include_penman:
        data["relative_humidity_pct"] = raw["relative_humidity_mean"]
        data["wind_speed_m_s"] = raw["wind_speed_10m_mean"] * _WIND_10M_TO_2M / 3.6
        data["solar_radiation_mj_m2"] = raw["shortwave_radiation_sum"]
    return pd.DataFrame(data)


class _CountingHistoryProvider:
    """Mock WeatherProvider returning the frozen UC-3 series and counting calls."""

    source_name = "open-meteo"

    def __init__(self, df: pd.DataFrame, *, simulated: bool = False) -> None:
        self._df = df
        self._simulated = simulated
        self.calls: list[tuple[date, date]] = []

    def fetch_history(
        self,
        location: Location,
        *,
        start: date,
        end: date,
        ttl_s: float = 31_536_000.0,
    ) -> WeatherSeries:
        self.calls.append((start, end))
        prov = (
            ProvenanceEntry(
                "open-meteo",
                self._simulated,
                datetime(2026, 6, 1, 12, 0, tzinfo=UTC),
            ),
        )
        return build_daily_series(
            self._df,
            location,
            start=start,
            end=end,
            source="open-meteo",
            provenance=prov,
            simulated=self._simulated,
        )


class _CountingSoilProvider:
    """Mock SoilProvider counting calls or raising SourceUnavailableError."""

    source_name = "soilgrids"

    def __init__(
        self,
        soil_class: SoilClass | None = "loamy",
        *,
        fail: bool = False,
    ) -> None:
        self._soil_class = soil_class
        self._fail = fail
        self.calls = 0

    def fetch_soil_class(
        self,
        location: Location,
        *,
        ttl_s: float = 31_536_000.0,
    ) -> tuple[SoilClass, ProvenanceEntry]:
        self.calls += 1
        if self._fail or self._soil_class is None:
            raise SourceUnavailableError("SoilGrids offline", source="soilgrids")
        return (
            self._soil_class,
            ProvenanceEntry(
                "soilgrids", False, datetime(2026, 6, 1, 12, 5, tzinfo=UTC)
            ),
        )


@pytest.mark.requirement("FR-WE-50")
@pytest.mark.requirement("FR-WE-51")
@pytest.mark.requirement("FR-WE-54")
@pytest.mark.requirement("FR-WE-55")
@pytest.mark.requirement("FR-WE-72")
@pytest.mark.requirement("FR-X-02")
@pytest.mark.use_case("UC-3")
def test_uc3_frozen_abomey_oracle_and_weather_facade_end_to_end() -> None:
    """UC-3 frozen 120-day cycle matches OR-WE-07 oracle and verifies Weather session reuse."""
    oracle = json.loads(_UC3_ORACLE_JSON.read_text(encoding="utf-8"))
    expected_et0 = oracle["independent_et0_hargreaves_mm"]
    loc = Location(lat=9.3041, lon=2.0890, name="Abomey")
    df_full = _load_uc3_canonical_df(include_penman=True)

    # 1. Pure function matches frozen OR-WE-07 oracle to 4 decimal places
    pure_res = water_balance(df_full, loc, crop="maize", soil="loamy")
    pure_daily = pure_res.to_dataframe()
    assert pure_res.et0_method == "hargreaves"
    assert len(pure_daily) == 120
    assert float(pure_daily["et0_mm"].min()) == pytest.approx(
        expected_et0["min"], abs=1e-4
    )
    assert float(pure_daily["et0_mm"].mean()) == pytest.approx(
        expected_et0["mean"], abs=1e-4
    )
    assert float(pure_daily["et0_mm"].max()) == pytest.approx(
        expected_et0["max"], abs=1e-4
    )
    assert float(pure_daily["et0_mm"].sum()) == pytest.approx(
        expected_et0["sum"], abs=1e-4
    )
    assert (
        float((pure_daily["reserve_mm"] + pure_daily["deficit_mm"] - 150.0).abs().max())
        == 0.0
    )
    # FAO-56 Ch. 8 cumulative mass conservation and demand partitioning on real 120d dataset
    assert float(pure_daily["reserve_mm"].iloc[-1]) - 150.0 == pytest.approx(
        pure_res.total_effective_precip_mm
        - pure_res.total_eta_mm
        - pure_res.total_deep_percolation_mm,
        abs=1e-9,
    )
    assert pure_res.total_etc_mm == pytest.approx(
        pure_res.total_eta_mm + pure_res.total_unmet_etc_mm,
        abs=1e-9,
    )

    # 2. Migrated Weather facade reuses history and does not call SoilGrids for explicit soil
    history_prov = _CountingHistoryProvider(df_full)
    soil_prov = _CountingSoilProvider("loamy")
    weather = Weather(
        lat=loc.lat,
        lon=loc.lon,
        name=loc.name,
        history_provider=history_prov,
        soil_provider=soil_prov,
        clock=lambda: datetime(2020, 8, 29, 10, 0, tzinfo=UTC),
    )

    facade_h = weather.water_balance(
        crop="maize",
        soil="loamy",
        start="2020-05-01",
        end="2020-08-28",
    )
    assert facade_h.et0_method == "hargreaves"
    assert facade_h.total_et0_mm == pytest.approx(expected_et0["sum"], abs=1e-4)
    assert len(history_prov.calls) == 1
    assert soil_prov.calls == 0

    # Sub-period call reuses cached in-memory history (FR-WE-72: zero additional fetch)
    # AND automatically seeds 5-day SCS-CN AMC from cached pre-start days (2020-05-05..09)
    sub_h = weather.water_balance(
        crop="maize",
        soil="loamy",
        start="2020-05-10",
        end="2020-06-10",
    )
    sub_df = sub_h.to_dataframe()
    assert len(sub_df) == 32
    assert len(history_prov.calls) == 1
    full_slice = facade_h.to_dataframe().loc["2020-05-10":"2020-06-10"]
    assert sub_df["runoff_mm"].tolist() == pytest.approx(
        full_slice["runoff_mm"].tolist(), abs=1e-12
    )

    # UC-3 A1: Penman-Monteith with explicit elevation_m
    facade_pm = weather.water_balance(
        crop="maize",
        soil="loamy",
        start="2020-05-01",
        end="2020-08-28",
        elevation_m=220.0,
    )
    assert facade_pm.et0_method == "penman_monteith"
    assert facade_pm.total_et0_mm > 0.0
    assert facade_pm.total_et0_mm != pytest.approx(facade_h.total_et0_mm, abs=1.0)
    assert len(history_prov.calls) == 2

    # UC-3 A2: Multi-crop water_balance_report reuses cached history (0 extra fetch)
    report = weather.water_balance_report(
        crops=("maize", "cassava", "sorghum"),
        soil="loamy",
        start="2020-05-01",
        end="2020-08-28",
        stress_threshold=0.5,
    )
    assert len(history_prov.calls) == 2
    assert soil_prov.calls == 0
    assert set(report.stress_days_by_crop.keys()) == {"maize", "cassava", "sorghum"}
    assert report.results_by_crop["maize"].total_et0_mm == pytest.approx(
        expected_et0["sum"], abs=1e-4
    )

    # UC-3 A3: Explicit custom SoilParameters (taw=120 mm from soil_crop_params.json)
    custom_soil = SoilParameters(
        soil_class="loamy",
        taw_mm=120.0,
        cn_amc2=78.0,
        ksat_mm_h=10.0,
        source="Explicit UC-3 plot measurement",
    )
    custom_res = weather.water_balance(
        crop="maize",
        soil=custom_soil,
        start="2020-05-01",
        end="2020-08-28",
        initial_deficit_mm=60.0,
    )
    custom_df = custom_res.to_dataframe()
    assert (
        float((custom_df["reserve_mm"] + custom_df["deficit_mm"] - 120.0).abs().max())
        == 0.0
    )
    assert soil_prov.calls == 0

    # UC-3 A4: Explicit depletion_fraction override on facade water_balance & report
    override_res = weather.water_balance(
        crop="maize",
        soil="loamy",
        start="2020-05-01",
        end="2020-08-28",
        depletion_fraction=0.30,
    )
    override_rep = weather.water_balance_report(
        crops=("maize", "rice"),
        soil="loamy",
        start="2020-05-01",
        end="2020-08-28",
        depletion_fraction=0.30,
    )
    assert override_res == override_rep.results_by_crop["maize"]
    assert override_res.total_eta_mm <= facade_h.total_eta_mm + 1e-12
    assert len(history_prov.calls) == 2
    assert soil_prov.calls == 0


@pytest.mark.requirement("CC-01")
@pytest.mark.requirement("FR-WE-53")
@pytest.mark.requirement("FR-WE-72")
@pytest.mark.use_case("UC-3")
def test_weather_facade_soil_detection_zero_fallback_and_validation() -> None:
    """Weather.water_balance raises SourceUnavailableError if SoilGrids fails and validates before I/O."""
    df_full = _load_uc3_canonical_df(include_penman=False)
    history_prov = _CountingHistoryProvider(df_full)
    failing_soil = _CountingSoilProvider(fail=True)

    weather = Weather(
        lat=9.3041,
        lon=2.0890,
        name="Abomey",
        history_provider=history_prov,
        soil_provider=failing_soil,
        clock=lambda: datetime(2020, 8, 29, 10, 0),  # naive clock handled cleanly
    )

    # Invalid source / crop / dates rejected BEFORE any provider call
    with pytest.raises(ValidationError) as exc_src:
        weather.water_balance(crop="maize", soil="loamy", source="invalid")  # type: ignore[arg-type]
    assert exc_src.value.argument == "source"
    with pytest.raises(ValidationError) as exc_crop:
        weather.water_balance(crop="manioc", soil="loamy")
    assert exc_crop.value.argument == "crop"
    with pytest.raises(ValidationError) as exc_rep_dates:
        weather.water_balance_report(
            crops=("maize",), soil="loamy", start="2020-08-01", end="2020-05-01"
        )
    assert exc_rep_dates.value.argument == "start"
    with pytest.raises(ValidationError) as exc_wb_p:
        weather.water_balance(crop="maize", soil="loamy", depletion_fraction=0.0)
    assert exc_wb_p.value.argument == "depletion_fraction"
    with pytest.raises(ValidationError) as exc_rep_p:
        weather.water_balance_report(
            crops=("maize",),
            soil="loamy",
            start="2020-05-01",
            end="2020-05-10",
            depletion_fraction=1.0,
        )
    assert exc_rep_p.value.argument == "depletion_fraction"
    with pytest.raises(ValidationError) as exc_wb_prior:
        weather.water_balance(
            crop="maize", soil="loamy", prior_precip_mm=[1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
        )
    assert exc_wb_prior.value.argument == "prior_precip_mm"
    with pytest.raises(ValidationError) as exc_rep_prior:
        weather.water_balance_report(
            crops=("maize",),
            soil="loamy",
            start="2020-05-01",
            end="2020-05-10",
            prior_precip_mm=[-5.0],
        )
    assert exc_rep_prior.value.argument == "prior_precip_mm"
    assert history_prov.calls == []
    assert failing_soil.calls == 0

    # soil=None with failing SoilGrids raises SourceUnavailableError (no silent fallback)
    with pytest.raises(SourceUnavailableError) as exc_sg:
        weather.water_balance(crop="maize", start="2020-05-01", end="2020-05-10")
    assert exc_sg.value.source == "soilgrids"
    assert failing_soil.calls == 1
    assert history_prov.calls == []

    # elevation_m without Penman columns raises DataError (3A-1: no silent Hargreaves fallback)
    with pytest.raises(DataError):
        weather.water_balance(
            crop="maize",
            soil="loamy",
            start="2020-05-01",
            end="2020-05-10",
            elevation_m=220.0,
        )

    # Report with soil=None combines weather and soil provenance
    ok_soil = _CountingSoilProvider("ferruginous")
    weather_ok = Weather(
        lat=9.3041,
        lon=2.0890,
        name="Abomey",
        history_provider=_CountingHistoryProvider(df_full),
        soil_provider=ok_soil,
    )
    rep = weather_ok.water_balance_report(
        crops=("maize", "rice"),
        start="2020-05-01",
        end="2020-05-10",
    )
    assert ok_soil.calls == 1
    assert {entry.source for entry in rep.input_provenance} == {
        "open-meteo",
        "soilgrids",
    }
    assert rep.results_by_crop["maize"].soil.soil_class == "ferruginous"

    # Default dates (start=None, end=None) and superset cache reuse (Penman -> Hargreaves)
    df_pm = _load_uc3_canonical_df(include_penman=True)
    pm_prov = _CountingHistoryProvider(df_pm)
    weather_pm = Weather(
        lat=9.3041,
        lon=2.0890,
        name="Abomey",
        history_provider=pm_prov,
        clock=lambda: datetime(2020, 8, 29, 10, 0),
    )
    res_pm = weather_pm.water_balance(
        crop="maize",
        soil="loamy",
        start="2020-05-01",
        end="2020-08-28",
        elevation_m=220.0,
    )
    assert res_pm.et0_method == "penman_monteith"
    # Subsequent Hargreaves query over identical range reuses cached Penman superset (0 extra fetch)
    res_h_reused = weather_pm.water_balance(
        crop="maize",
        soil="loamy",
        start="2020-05-01",
        end="2020-08-28",
    )
    assert res_h_reused.et0_method == "hargreaves"
    assert len(pm_prov.calls) == 1

    # Default end=None resolves to yesterday in Benin local time via injected clock
    res_default_end = weather_pm.water_balance(
        crop="maize",
        soil="loamy",
        start="2020-08-20",
    )
    assert len(res_default_end.to_dataframe()) == 9
    assert len(pm_prov.calls) == 1

    # Invalid start > end on water_balance and invalid elevation_m on report
    with pytest.raises(ValidationError) as exc_wb_dates:
        weather_pm.water_balance(
            crop="maize", soil="loamy", start="2020-08-28", end="2020-05-01"
        )
    assert exc_wb_dates.value.argument == "start"
    with pytest.raises(ValidationError) as exc_rep_elev:
        weather_pm.water_balance_report(
            crops=("maize",),
            soil="loamy",
            start="2020-05-01",
            end="2020-05-10",
            elevation_m=9500.0,
        )
    assert exc_rep_elev.value.argument == "elevation_m"


@pytest.mark.requirement("FR-WE-10")
@pytest.mark.requirement("FR-WE-23")
@pytest.mark.requirement("FR-WE-51")
@pytest.mark.requirement("FR-WE-58")
@pytest.mark.use_case("UC-3")
def test_weather_facade_open_meteo_penman_transport_and_source_routing(
    tmp_path: Path,
) -> None:
    """Weather.water_balance wires OpenMeteoProvider(include_penman_vars=True), merged, and chirps."""
    from kadi._http import HttpClient, HttpResponse
    from kadi.cache import CacheStore
    from kadi.config import Settings
    from kadi.weather import OpenMeteoProvider

    seen_urls: list[str] = []

    class _PenmanTransport:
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
            seen_urls.append(f"{url}|{params}")
            payload = {
                "daily_units": {"wind_speed_10m_mean": "km/h"},
                "daily": {
                    "time": ["2020-05-01", "2020-05-02", "2020-05-03"],
                    "temperature_2m_min": [23.0, 23.5, 22.8],
                    "temperature_2m_max": [33.0, 34.0, 32.5],
                    "precipitation_sum": [0.0, 5.0, 0.0],
                    "shortwave_radiation_sum": [22.0, 21.5, 22.5],
                    "wind_speed_10m_mean": [7.2, 8.0, 6.5],
                    "relative_humidity_2m_mean": [68.0, 72.0, 66.0],
                },
            }
            return HttpResponse(
                status_code=200,
                url=url,
                headers={"Content-Type": "application/json"},
                content=json.dumps(payload).encode("utf-8"),
                content_type="application/json",
            )

    settings = Settings(cache_dir=tmp_path, cache_db_path=tmp_path / "pm.db")
    clock = lambda: datetime(2020, 6, 1, tzinfo=UTC)  # noqa: E731
    with (
        HttpClient(settings, transport=_PenmanTransport()) as client,
        CacheStore(tmp_path / "pm.db", clock=clock) as cache,
    ):
        om = OpenMeteoProvider(
            http_client=client, cache=cache, settings=settings, clock=clock
        )
        weather = Weather(
            lat=9.3041,
            lon=2.0890,
            name="Abomey",
            history_provider=om,
            clock=clock,
        )
        res_pm = weather.water_balance(
            crop="maize",
            soil="loamy",
            start="2020-05-01",
            end="2020-05-03",
            elevation_m=220.0,
        )
        assert res_pm.et0_method == "penman_monteith"
        assert len(res_pm.to_dataframe()) == 3
        assert len(seen_urls) == 1
        assert "relative_humidity_2m_mean" in seen_urls[0]

        # Test source='merged' and source='chirps' routing via fake CHIRPS provider
        class _FakeChirpsProvider:
            source_name = "chirps"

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
                        "precip_mm": [2.0] * len(dates),
                        "temp_min_c": [float("nan")] * len(dates),
                        "temp_max_c": [float("nan")] * len(dates),
                    }
                )
                prov = (ProvenanceEntry("chirps", False, clock()),)
                return build_daily_series(
                    df,
                    location,
                    start=start,
                    end=end,
                    source="chirps",
                    provenance=prov,
                )

        weather._chirps_provider = _FakeChirpsProvider()
        res_merged = weather.water_balance(
            crop="maize",
            soil="loamy",
            start="2020-05-01",
            end="2020-05-03",
            source="merged",
        )
        assert res_merged.total_precip_mm == pytest.approx(6.0)
        assert {p.source for p in res_merged.input_provenance} == {
            "chirps",
            "open-meteo",
        }

        # CHIRPS alone has no temperature columns -> clean DataError (no fake temperatures)
        with pytest.raises(DataError) as exc_chirps:
            weather.water_balance(
                crop="maize",
                soil="loamy",
                start="2020-05-01",
                end="2020-05-03",
                source="chirps",
            )
        assert "2020-05-01" in str(exc_chirps.value)
