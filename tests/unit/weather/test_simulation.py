"""Unit tests for ``kadi.weather.simulation`` (``CR-0006``, ``QU-4-B``, ``UC-8``)."""

from __future__ import annotations

from datetime import UTC, date, datetime

import numpy as np
import pytest

import kadi.weather
from kadi._types import RainForecast
from kadi.errors import ValidationError
from kadi.weather import (
    ForecastProvider,
    Location,
    SoilProvider,
    Weather,
    WeatherProvider,
)
from kadi.weather.simulation import SyntheticWeatherProvider, simulated_weather


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-73")
@pytest.mark.requirement("CC-05")
def test_simulation_symbols_stay_outside_public_weather_all() -> None:
    """QU-4-B: simulated_weather and SyntheticWeatherProvider stay outside kadi.weather.__all__."""
    assert "simulated_weather" not in kadi.weather.__all__
    assert "SyntheticWeatherProvider" not in kadi.weather.__all__
    assert not hasattr(kadi.weather, "simulated_weather")
    assert not hasattr(kadi.weather, "SyntheticWeatherProvider")


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-73")
@pytest.mark.requirement("FR-X-06")
def test_synthetic_provider_protocols_determinism_replay_and_global_rng_isolation() -> (
    None
):
    """SyntheticWeatherProvider satisfies all 3 protocols, replays bit-identically, and leaves global RNG untouched."""

    def clock():
        return datetime(2026, 6, 15, 8, 0, tzinfo=UTC)

    loc = Location(lat=9.3372, lon=2.6303, name="Parakou")

    p1 = SyntheticWeatherProvider(seed=42, clock=clock)
    p2 = SyntheticWeatherProvider(seed=42, clock=clock)
    p_other = SyntheticWeatherProvider(seed=43, clock=clock)

    assert p1.source_name == "kadi-synthetic-weather"
    assert isinstance(p1, WeatherProvider)
    assert isinstance(p1, ForecastProvider)
    assert isinstance(p1, SoilProvider)
    assert p1.seed == 42

    # Global numpy.random state must remain completely unchanged.
    np.random.seed(999)
    before_state = np.random.get_state()[1].copy()

    h1 = p1.fetch_history(loc, start=date(2020, 1, 1), end=date(2020, 12, 31))
    f1 = p1.fetch_forecast(loc, days=7)
    s1, prov1 = p1.fetch_soil_class(loc)

    # Reverse call order on p2 must still produce bit-identical results.
    f2 = p2.fetch_forecast(loc, days=7)
    h2 = p2.fetch_history(loc, start=date(2020, 1, 1), end=date(2020, 12, 31))
    s2, prov2 = p2.fetch_soil_class(loc)

    after_state = np.random.get_state()[1].copy()
    assert np.array_equal(before_state, after_state)

    assert h1 == h2
    assert f1 == f2
    assert (s1, prov1) == (s2, prov2)
    assert h1.simulated is True
    assert f1.simulated is True
    assert prov1.simulated is True
    assert prov1.source == "kadi-synthetic-weather"

    # Sub-range slice matches exact days of wider multi-year request.
    h_wide = p1.fetch_history(loc, start=date(2019, 1, 1), end=date(2021, 12, 31))
    wide_2020 = h_wide.to_dataframe().loc["2020-01-01":"2020-12-31"]
    assert wide_2020.equals(h1.to_dataframe())

    # Different seed produces distinct synthetic precipitation/temperatures.
    h_other = p_other.fetch_history(loc, start=date(2020, 1, 1), end=date(2020, 12, 31))
    assert not h_other.to_dataframe().equals(h1.to_dataframe())

    # seed=None exposes resolved positive int seed allowing exact replay.
    p_auto = SyntheticWeatherProvider(seed=None, clock=clock)
    assert isinstance(p_auto.seed, int) and p_auto.seed >= 0
    p_replay = SyntheticWeatherProvider(seed=p_auto.seed, clock=clock)
    assert p_auto.fetch_history(
        loc, start=date(2024, 2, 25), end=date(2024, 3, 2)
    ) == p_replay.fetch_history(loc, start=date(2024, 2, 25), end=date(2024, 3, 2))


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-73")
@pytest.mark.requirement("FR-WE-22")
@pytest.mark.parametrize(
    ("lat", "lon", "name", "expected_zone", "expected_regime", "expected_soil"),
    [
        (6.3654, 2.4183, "Cotonou", "south", "bimodal", "ferrallitic"),
        (7.7500, 2.1833, "Dassa-Zoume", "centre", "transitional", "ferruginous"),
        (9.3372, 2.6303, "Parakou", "north", "unimodal", "ferruginous"),
    ],
)
def test_simulated_weather_end_to_end_across_all_three_benin_zones(
    lat: float,
    lon: float,
    name: str,
    expected_zone: str,
    expected_regime: str,
    expected_soil: str,
) -> None:
    """simulated_weather supports all Weather methods across south, centre, and north Benin."""

    def clock():
        return datetime(2026, 10, 15, 10, 0, tzinfo=UTC)

    w = simulated_weather(lat, lon, name, seed=101, clock=clock)
    assert isinstance(w, Weather)
    assert isinstance(w, RainForecast)
    assert (w.location.zone, w.location.regime) == (expected_zone, expected_regime)

    hist = w.history(start="1996-01-01", end="2025-12-31")
    fc = w.forecast(days=7)
    onset_res = w.onset(year=2025)
    cess_res = w.cessation(year=2025)
    gdd_res = w.growing_degree_days("maize", start="2025-05-15", end="2025-08-15")
    spi_res = w.drought(method="spi", window_months=3)
    mk_res = w.drought(method="markov")
    hurst_res = w.drought(method="hurst")
    rp_res = w.rain_probability(days=5)
    wb_harg = w.water_balance(
        crop="maize", soil=None, start="2025-05-15", end="2025-06-15"
    )
    wb_pm = w.water_balance(
        crop="maize",
        soil="loamy",
        start="2025-05-15",
        end="2025-06-15",
        elevation_m=250.0,
    )
    wb_rep = w.water_balance_report(
        crops=("maize", "rice"),
        soil="loamy",
        start="2025-05-15",
        end="2025-06-15",
    )
    loc_rep = w.locality_report(
        crops=("maize",),
        sowing_date="2025-05-15",
        reference_date="2025-09-15",
        forecast_days=7,
    )

    # Even explicit chirps/merged calls stay offline and synthetic on simulated_weather.
    chirps_hist = w.history(start="2025-05-01", end="2025-05-05", source="chirps")
    merged_hist = w.history(start="2025-06-01", end="2025-06-05", source="merged")

    assert wb_harg.soil.soil_class == expected_soil
    assert wb_pm.et0_method == "penman_monteith"
    assert onset_res.onset_1 is not None
    assert cess_res.cessation_1 is not None
    assert spi_res.spi is not None
    assert mk_res.markov is not None
    assert hurst_res.hurst is not None
    assert rp_res.event_aligned is False
    assert loc_rep.unavailable_indicators == {}

    for obj in (
        hist,
        fc,
        onset_res,
        cess_res,
        gdd_res,
        spi_res,
        mk_res,
        hurst_res,
        rp_res,
        wb_harg,
        wb_pm,
        wb_rep,
        loc_rep,
        chirps_hist,
        merged_hist,
    ):
        assert obj.simulated is True
        assert any(
            p.source == "kadi-synthetic-weather" and p.simulated
            for p in obj.input_provenance
        )


@pytest.mark.unit
@pytest.mark.requirement("FR-WE-73")
def test_simulation_validation_errors() -> None:
    """Invalid seeds, clocks, locations, dates, days, and TTLs raise ValidationError."""
    loc = Location(lat=9.3372, lon=2.6303, name="Parakou")
    prov = SyntheticWeatherProvider(seed=1)

    for bad_seed in (-1, True, False, 1.5, "42"):
        with pytest.raises(ValidationError) as exc_s:
            SyntheticWeatherProvider(seed=bad_seed)  # type: ignore[arg-type]
        assert exc_s.value.argument == "seed"

    with pytest.raises(ValidationError) as exc_clk:
        SyntheticWeatherProvider(clock="bad")  # type: ignore[arg-type]
    assert exc_clk.value.argument == "clock"

    bad_clock_prov = SyntheticWeatherProvider(
        seed=1,
        clock=lambda: "not-a-datetime",  # type: ignore[arg-type, return-value]
    )
    with pytest.raises(ValidationError) as exc_clk_ret:
        bad_clock_prov.fetch_soil_class(loc)
    assert exc_clk_ret.value.argument == "clock"

    with pytest.raises(ValidationError) as exc_loc:
        prov.fetch_history("bad", start=date(2025, 1, 1), end=date(2025, 1, 2))  # type: ignore[arg-type]
    assert exc_loc.value.argument == "location"

    with pytest.raises(ValidationError) as exc_d1:
        prov.fetch_history(
            loc,
            start=datetime(2025, 1, 1),  # type: ignore[arg-type]
            end=date(2025, 1, 2),
        )
    assert exc_d1.value.argument == "start"

    with pytest.raises(ValidationError) as exc_d2:
        prov.fetch_history(
            loc,
            start=date(2025, 1, 2),
            end=datetime(2025, 1, 3),  # type: ignore[arg-type]
        )
    assert exc_d2.value.argument == "end"

    with pytest.raises(ValidationError) as exc_ord:
        prov.fetch_history(loc, start=date(2025, 1, 5), end=date(2025, 1, 1))
    assert exc_ord.value.argument == "start"

    with pytest.raises(ValidationError) as exc_days:
        prov.fetch_forecast(loc, days=17)
    assert exc_days.value.argument == "days"

    with pytest.raises(ValidationError) as exc_ttl:
        prov.fetch_forecast(loc, days=3, ttl_s=0.0)
    assert exc_ttl.value.argument == "ttl_s"

    # Coordinates outside Benin are rejected by simulated_weather via Location.
    with pytest.raises(ValidationError):
        simulated_weather(48.8566, 2.3522, "Paris", seed=1)

    # Naive datetime clock is normalized to UTC cleanly (CC-12).
    naive_prov = SyntheticWeatherProvider(
        seed=5,
        clock=lambda: datetime(2026, 6, 15, 8, 0),
    )
    _soil, soil_prov = naive_prov.fetch_soil_class(loc)
    assert soil_prov.fetched_at_utc.tzinfo == UTC
