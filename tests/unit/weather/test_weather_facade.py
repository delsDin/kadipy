"""Unit tests for the v2 ``kadi.weather.session.Weather`` facade.

Covers ``FR-WE-11``, ``FR-WE-66``, ``FR-WE-70`` to ``FR-WE-74``, ``FR-X-01``,
``FR-MA-39``, ``ADR-0004``, ``CC-01``, ``CC-05``, and ``CC-06``.
"""

from __future__ import annotations

import inspect
from datetime import UTC, date, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from kadi._types import ProvenanceEntry, RainForecast, RainProbabilityResult
from kadi.errors import DataError, SourceUnavailableError, ValidationError
from kadi.weather import (
    CessationResult,
    DroughtResult,
    GDDResult,
    LocalityReport,
    Location,
    OnsetResult,
    RainProbResult,
    Weather,
    WeatherSeries,
    build_daily_series,
)


class _CountingProvider:
    """Deterministic WeatherProvider + ForecastProvider counting every call."""

    source_name = "open-meteo"

    def __init__(
        self,
        *,
        simulated: bool = False,
        fail_forecast: bool = False,
        fail_history: bool = False,
        forecast_start: date = date(2026, 6, 15),
    ) -> None:
        self.history_calls: list[tuple[date, date, float]] = []
        self.forecast_calls: list[tuple[int, float]] = []
        self.simulated = simulated
        self.fail_forecast = fail_forecast
        self.fail_history = fail_history
        self.forecast_start = forecast_start

    def fetch_history(
        self,
        location: Location,
        *,
        start: date,
        end: date,
        ttl_s: float = 31_536_000.0,
    ) -> WeatherSeries:
        self.history_calls.append((start, end, ttl_s))
        if self.fail_history:
            raise SourceUnavailableError("Archive offline", source="open-meteo")
        dates = pd.date_range(start, end, freq="D")
        rng = np.random.default_rng(77)
        doy = dates.day_of_year.to_numpy()
        rain = np.where(
            (doy >= 121) & (doy <= 290), rng.gamma(1.6, 8.0, len(dates)), 0.0
        )
        df = pd.DataFrame(
            {
                "date": dates,
                "precip_mm": rain,
                "temp_min_c": np.full(len(dates), 22.0),
                "temp_max_c": np.full(len(dates), 32.0),
            }
        )
        prov = (
            ProvenanceEntry(
                source="kadi-synthetic-weather" if self.simulated else "open-meteo",
                simulated=self.simulated,
                fetched_at_utc=datetime(2026, 6, 15, 12, 0, tzinfo=UTC),
            ),
        )
        return build_daily_series(
            df,
            location,
            start=start,
            end=end,
            source=prov[0].source,
            provenance=prov,
            simulated=self.simulated,
        )

    def fetch_forecast(
        self,
        location: Location,
        *,
        days: int = 7,
        ttl_s: float = 86_400.0,
    ) -> WeatherSeries:
        self.forecast_calls.append((days, ttl_s))
        if self.fail_forecast:
            raise SourceUnavailableError("Forecast offline", source="open-meteo")
        end_d = self.forecast_start + timedelta(days=days - 1)
        dates = pd.date_range(self.forecast_start, end_d, freq="D")
        df = pd.DataFrame(
            {
                "date": dates,
                "precip_mm": np.full(len(dates), 4.0),
                "temp_min_c": np.full(len(dates), 23.0),
                "temp_max_c": np.full(len(dates), 31.0),
                "precip_prob_pct": np.linspace(20.0, 80.0, len(dates)),
            }
        )
        prov = (
            ProvenanceEntry(
                source="kadi-synthetic-weather" if self.simulated else "open-meteo",
                simulated=self.simulated,
                fetched_at_utc=datetime(2026, 6, 15, 12, 0, tzinfo=UTC),
            ),
        )
        return build_daily_series(
            df,
            location,
            start=self.forecast_start,
            end=end_d,
            source=prov[0].source,
            provenance=prov,
            simulated=self.simulated,
        )


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-71")
@pytest.mark.requirement("FR-WE-73")
@pytest.mark.requirement("ADR-0004")
def test_weather_surface_has_zero_v1_shims_and_no_simulated_flag() -> None:
    """Weather exposes the exact v2 methods with zero v1 shims or simulated parameter."""
    init_params = inspect.signature(Weather.__init__).parameters
    assert "simulated" not in init_params

    weather = Weather(lat=9.3372, lon=2.6303, name="Parakou")
    assert isinstance(weather, RainForecast)

    required_methods = (
        "forecast",
        "history",
        "onset",
        "cessation",
        "growing_degree_days",
        "drought",
        "rain_probability",
        "water_balance",
        "water_balance_report",
        "locality_report",
    )
    for name in required_methods:
        assert callable(getattr(weather, name))

    forbidden_legacy = (
        "historical",
        "gdd",
        "rain_prob",
        "drought_index",
        "loader",
        "phenology",
        "risk",
        "_load_data",
        "_ensure_data",
        "_init_component",
        "_ensure_components",
        "_setup",
        "_init_all_components",
    )
    for legacy_name in forbidden_legacy:
        assert not hasattr(weather, legacy_name)


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-11")
@pytest.mark.requirement("FR-WE-71")
def test_weather_forecast_validates_days_and_ttl_before_provider_call() -> None:
    """Weather.forecast validates days in [1, 16] and positive ttl_s before calling provider."""
    provider = _CountingProvider()
    weather = Weather(
        lat=9.3372,
        lon=2.6303,
        name="Parakou",
        forecast_provider=provider,
    )

    for bad_days in (0, -1, 17, True, False, 3.5, "7"):
        with pytest.raises(ValidationError) as exc_info:
            weather.forecast(days=bad_days)  # type: ignore[arg-type]
        assert exc_info.value.argument == "days"

    for bad_ttl in (0.0, -5.0, float("nan"), float("inf"), True):
        with pytest.raises(ValidationError) as exc_info:
            weather.forecast(days=3, ttl_s=bad_ttl)  # type: ignore[arg-type]
        assert exc_info.value.argument == "ttl_s"

    assert provider.forecast_calls == []

    fc = weather.forecast(days=5, ttl_s=3600.0)
    assert isinstance(fc, WeatherSeries)
    assert len(fc.to_dataframe()) == 5
    assert provider.forecast_calls == [(5, 3600.0)]


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-71")
@pytest.mark.requirement("FR-WE-72")
def test_weather_history_default_window_subrange_slicing_and_validation() -> None:
    """Weather.history caches loaded ranges, slices sub-ranges without refetch, and validates args."""
    provider = _CountingProvider()

    def clock():
        return datetime(2026, 6, 15, 10, 0, tzinfo=UTC)

    weather = Weather(
        lat=9.3372,
        lon=2.6303,
        name="Parakou",
        history_provider=provider,
        clock=clock,
    )

    for bad_source in ("invalid", "", 123):
        with pytest.raises(ValidationError) as exc_s:
            weather.history(source=bad_source)  # type: ignore[arg-type]
        assert exc_s.value.argument == "source"

    for bad_years in (0, -5, True, "30"):
        with pytest.raises(ValidationError) as exc_y:
            weather.history(years=bad_years)  # type: ignore[arg-type]
        assert exc_y.value.argument == "years"

    with pytest.raises(ValidationError) as exc_range:
        weather.history(start="2025-06-10", end="2025-06-01")
    assert exc_range.value.argument == "start"

    assert provider.history_calls == []

    # Default 30-year window mid-year starts Jan 1, 1996 -> 30 complete calendar years + YTD.
    full = weather.history()
    assert full.start_date == date(1996, 1, 1)
    assert full.end_date == date(2026, 6, 14)
    assert len(provider.history_calls) == 1

    # Sub-range slice reuses cached session series with zero extra provider calls.
    sub = weather.history(start="2020-01-01", end="2020-12-31")
    assert sub.start_date == date(2020, 1, 1)
    assert sub.end_date == date(2020, 12, 31)
    assert len(sub.to_dataframe()) == 366
    assert len(provider.history_calls) == 1

    # Mutating caller's DataFrame never alters the cached session series.
    caller_df = sub.to_dataframe()
    caller_df.loc[:, "precip_mm"] = 999.0
    sub_again = weather.history(start="2020-01-01", end="2020-12-31")
    assert not (sub_again.to_dataframe()["precip_mm"] == 999.0).all()

    # Exact Dec-31 end date yields exactly `years` complete calendar years.
    provider_eoy = _CountingProvider()
    w_eoy = Weather(
        lat=9.3372,
        lon=2.6303,
        name="Parakou",
        history_provider=provider_eoy,
        clock=lambda: datetime(2021, 1, 1, 10, 0, tzinfo=UTC),
    )
    hist_eoy = w_eoy.history(years=30)
    assert hist_eoy.start_date == date(1991, 1, 1)
    assert hist_eoy.end_date == date(2020, 12, 31)


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-71")
@pytest.mark.requirement("FR-WE-72")
@pytest.mark.requirement("FR-WE-74")
def test_weather_session_reuses_history_across_onset_cessation_gdd_and_drought() -> (
    None
):
    """Consecutive onset, cessation, GDD, and drought calls share one history fetch and 0 forecast fetches."""
    provider = _CountingProvider()

    def clock():
        return datetime(2026, 12, 31, 10, 0, tzinfo=UTC)

    weather = Weather(
        lat=9.3372,
        lon=2.6303,
        name="Parakou",
        history_provider=provider,
        forecast_provider=provider,
        clock=clock,
    )

    onset_res = weather.onset(year=2025)
    cess_res = weather.cessation(year=2025)
    gdd_res = weather.growing_degree_days(
        "maize", start="2025-05-01", end="2025-08-31", t_upper=30.0
    )
    spi_res = weather.drought(method="spi", window_months=3)
    markov_res = weather.drought(method="markov", min_mm=1.0)
    hurst_res = weather.drought(method="hurst")

    assert isinstance(onset_res, OnsetResult)
    assert isinstance(cess_res, CessationResult)
    assert isinstance(gdd_res, GDDResult)
    assert gdd_res.t_upper_c == 30.0
    assert isinstance(spi_res, DroughtResult) and spi_res.spi is not None
    assert isinstance(markov_res, DroughtResult) and markov_res.markov is not None
    assert isinstance(hurst_res, DroughtResult) and hurst_res.hurst is not None

    assert len(provider.history_calls) == 1
    assert provider.forecast_calls == []


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-71")
def test_weather_onset_cessation_gdd_drought_validate_arguments_before_io() -> None:
    """Invalid arguments on onset, cessation, GDD, and drought raise ValidationError before I/O."""
    provider = _CountingProvider()
    weather = Weather(
        lat=9.3372,
        lon=2.6303,
        name="Parakou",
        history_provider=provider,
        forecast_provider=provider,
    )

    with pytest.raises(ValidationError) as exc_y:
        weather.onset(year=True)  # type: ignore[arg-type]
    assert exc_y.value.argument == "year"

    with pytest.raises(ValidationError) as exc_cy:
        weather.cessation(year=0)
    assert exc_cy.value.argument == "year"

    with pytest.raises(ValidationError) as exc_crop:
        weather.growing_degree_days("manioc", start="2025-05-01", end="2025-05-10")
    assert exc_crop.value.argument == "crop"

    with pytest.raises(ValidationError) as exc_dates:
        weather.growing_degree_days("maize", start="2025-06-01", end="2025-05-01")
    assert exc_dates.value.argument == "start"

    with pytest.raises(ValidationError) as exc_tupper:
        weather.growing_degree_days(
            "maize", start="2025-05-01", end="2025-05-10", t_upper=8.0
        )
    assert exc_tupper.value.argument == "t_upper"

    with pytest.raises(ValidationError) as exc_method:
        weather.drought(method="combined")  # type: ignore[arg-type]
    assert exc_method.value.argument == "method"

    with pytest.raises(ValidationError) as exc_win:
        weather.drought(method="spi", window_months=25)
    assert exc_win.value.argument == "window_months"

    with pytest.raises(ValidationError) as exc_min:
        weather.drought(method="markov", min_mm=0.0)
    assert exc_min.value.argument == "min_mm"

    assert provider.history_calls == []
    assert provider.forecast_calls == []


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-66")
@pytest.mark.requirement("FR-MA-39")
@pytest.mark.requirement("CC-05")
def test_weather_rain_probability_enforces_facade_invariants_and_rain_forecast() -> (
    None
):
    """Weather.rain_probability validates 4 params, enforces event_aligned=False, and propagates simulated."""
    hist_provider = _CountingProvider(simulated=False)
    fc_provider = _CountingProvider(simulated=True)

    def clock():
        return datetime(2026, 6, 15, 10, 0, tzinfo=UTC)

    weather = Weather(
        lat=6.3654,
        lon=2.4183,
        name="Cotonou",
        history_provider=hist_provider,
        forecast_provider=fc_provider,
        clock=clock,
    )

    assert isinstance(weather, RainForecast)

    # Validates strictly its 4 exposed parameters before calling providers.
    for bad_days in (0, 8, True):
        with pytest.raises(ValidationError) as exc_d:
            weather.rain_probability(days=bad_days)  # type: ignore[arg-type]
        assert exc_d.value.argument == "days"

    with pytest.raises(ValidationError) as exc_m:
        weather.rain_probability(days=1, min_mm=-1.0)
    assert exc_m.value.argument == "min_mm"

    with pytest.raises(ValidationError) as exc_w:
        weather.rain_probability(days=2, forecast_weights={1: 0.5})
    assert exc_w.value.argument == "forecast_weights"

    with pytest.raises(ValidationError) as exc_s:
        weather.rain_probability(days=1, source="bad")  # type: ignore[arg-type]
    assert exc_s.value.argument == "source"

    # Facade never exposes event_aligned or daily_prob_threshold_mm.
    with pytest.raises(TypeError):
        weather.rain_probability(days=1, event_aligned=True)  # type: ignore[call-arg]

    assert hist_provider.history_calls == []
    assert fc_provider.forecast_calls == []

    res = weather.rain_probability(days=3, min_mm=2.5)
    assert isinstance(res, RainProbResult)
    assert isinstance(res, RainProbabilityResult)
    assert res.days == 3
    assert res.event_aligned is False
    assert res.experimental is True
    assert res.calibrated is False
    assert res.markov_event == "daily_sum_ge_2.5mm"
    assert res.forecast_event == "max_hourly_gt_0.1mm"
    assert 0.0 <= res.tomorrow <= 1.0
    # Viral simulated=True because forecast input was simulated while history was real.
    assert res.simulated is True
    assert fc_provider.forecast_calls == [(4, 86_400.0)]
    assert len(hist_provider.history_calls) == 1


@pytest.mark.unit
@pytest.mark.requirement("FR-X-01")
@pytest.mark.requirement("CC-01")
def test_weather_locality_report_partial_degradation_and_source_routing() -> None:
    """Weather.locality_report handles forecast failure cleanly (UC-E6-a) and propagates history failure."""

    def clock():
        return datetime(2026, 6, 15, 10, 0, tzinfo=UTC)

    fc_down = _CountingProvider(fail_forecast=True)
    weather = Weather(
        lat=9.3372,
        lon=2.6303,
        name="Parakou",
        history_provider=fc_down,
        forecast_provider=fc_down,
        clock=clock,
    )

    rep = weather.locality_report(
        crops=("maize", "sorghum"),
        sowing_date="2025-05-15",
        reference_date="2025-09-15",
    )
    assert isinstance(rep, LocalityReport)
    assert rep.onset is not None
    assert rep.cessation is not None
    assert set(rep.gdd.keys()) == {"maize", "sorghum"}
    assert rep.spi is not None
    assert rep.rain_probability is None
    assert "rain_probability" in rep.unavailable_indicators
    assert "SourceUnavailableError" in rep.unavailable_indicators["rain_probability"]

    # History provider failure must propagate without silent fallback (CC-01).
    hist_down = _CountingProvider(fail_history=True)
    w_down = Weather(
        lat=9.3372,
        lon=2.6303,
        name="Parakou",
        history_provider=hist_down,
        forecast_provider=hist_down,
        clock=clock,
    )
    with pytest.raises(SourceUnavailableError):
        w_down.locality_report()


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-71")
def test_weather_source_routing_chirps_and_merged_use_chirps_provider() -> None:
    """Explicit source='chirps' and source='merged' route through _chirps_provider."""
    om_provider = _CountingProvider()
    chirps_provider = _CountingProvider()
    weather = Weather(
        lat=9.3372,
        lon=2.6303,
        name="Parakou",
        history_provider=om_provider,
    )
    weather._chirps_provider = chirps_provider

    c_hist = weather.history(start="2025-05-01", end="2025-05-10", source="chirps")
    assert len(c_hist.to_dataframe()) == 10
    assert len(chirps_provider.history_calls) == 1
    assert om_provider.history_calls == []

    m_hist = weather.history(start="2025-06-01", end="2025-06-10", source="merged")
    assert len(m_hist.to_dataframe()) == 10
    assert len(chirps_provider.history_calls) == 2
    assert len(om_provider.history_calls) == 1


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-71")
def test_weather_history_and_onset_raise_data_error_when_target_year_missing() -> None:
    """When history does not cover target year, season raises DataError cleanly."""
    provider = _CountingProvider()
    weather = Weather(
        lat=9.3372,
        lon=2.6303,
        name="Parakou",
        history_provider=provider,
        clock=lambda: datetime(2026, 6, 15, tzinfo=UTC),
    )
    weather.history(start="2025-01-01", end="2025-01-10")
    with pytest.raises(DataError):
        weather.drought(method="spi", window_months=3)


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-71")
@pytest.mark.requirement("FR-WE-72")
@pytest.mark.requirement("FR-WE-53")
def test_explicit_soil_does_not_overwrite_cached_detected_soil() -> None:
    """Explicit soil override never replaces cached SoilGrids detection or adds calls."""

    class _StaticSoilProvider:
        source_name = "soilgrids"

        def __init__(self, soil_class: str) -> None:
            self._soil_class = soil_class
            self.calls = 0

        def fetch_soil_class(
            self,
            location: Location,
            *,
            ttl_s: float = 31_536_000.0,
        ) -> tuple[str, ProvenanceEntry]:
            self.calls += 1
            return (
                self._soil_class,
                ProvenanceEntry("soilgrids", False, datetime(2026, 1, 10, tzinfo=UTC)),
            )

    history_provider = _CountingProvider()
    soil_provider = _StaticSoilProvider("ferrallitic")
    weather = Weather(
        lat=9.0,
        lon=2.0,
        history_provider=history_provider,
        soil_provider=soil_provider,  # type: ignore[arg-type]
    )

    detected = weather.water_balance(
        crop="maize",
        start="2026-01-01",
        end="2026-01-05",
    )
    assert detected.soil.soil_class == "ferrallitic"
    assert soil_provider.calls == 1
    assert len(history_provider.history_calls) == 1

    explicit = weather.water_balance(
        crop="maize",
        soil="sandy",
        start="2026-01-01",
        end="2026-01-05",
    )
    assert explicit.soil.soil_class == "sandy"
    assert not explicit.to_dataframe().equals(detected.to_dataframe())
    assert soil_provider.calls == 1
    assert len(history_provider.history_calls) == 1

    detected_again = weather.water_balance(
        crop="maize",
        start="2026-01-01",
        end="2026-01-05",
    )
    assert detected_again == detected
    assert soil_provider.calls == 1
    assert len(history_provider.history_calls) == 1


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-71")
@pytest.mark.requirement("FR-WE-72")
@pytest.mark.requirement("FR-WE-12")
def test_weather_open_meteo_history_never_invokes_chirps_and_reuses_30y_session() -> (
    None
):
    """Open-Meteo history avoids CHIRPS, computes exact GDD/onset, and reuses 30y cache."""
    from unittest.mock import patch

    provider = _CountingProvider()

    def _clock() -> datetime:
        return datetime(2026, 12, 31, tzinfo=UTC)

    with patch("kadi.weather.providers.ChirpsProvider.fetch_history") as mock_chirps:
        weather = Weather(
            lat=9.337,
            lon=2.630,
            name="Parakou",
            history_provider=provider,
            forecast_provider=provider,
            clock=_clock,
        )
        hist = weather.history(
            start="1996-01-01", end="2025-12-31", source="open-meteo"
        )
        assert len(hist.to_dataframe()) > 10_000
        onset_res = weather.onset(year=2025)
        cess_res = weather.cessation(year=2025)
        gdd_res = weather.growing_degree_days(
            crop="maize", start="2025-05-01", end="2025-05-30"
        )
        drought_res = weather.drought(method="spi", window_months=3)
        fc_res = weather.forecast(days=7)

    mock_chirps.assert_not_called()
    assert isinstance(onset_res, OnsetResult)
    assert isinstance(cess_res, CessationResult)
    assert isinstance(gdd_res, GDDResult)
    assert gdd_res.gdd_accumulated == pytest.approx(510.0)
    assert isinstance(drought_res, DroughtResult)
    assert drought_res.spi is not None
    assert isinstance(fc_res, WeatherSeries)
    assert len(fc_res.to_dataframe()) == 7
    assert len(provider.history_calls) == 1
    assert len(provider.forecast_calls) == 1
    assert provider.forecast_calls[0][0] == 7
