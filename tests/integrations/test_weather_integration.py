"""Real-network smoke tests for ``kadi.weather.Weather``."""

from datetime import date, timedelta

import pytest

from kadi.errors import DataError
from kadi.weather import GDDResult, RainProbResult, Weather, WeatherSeries


@pytest.fixture
def session(tmp_path):
    """Initialize a live-network Weather session for Parakou (North Benin)."""
    from kadi.config import Settings

    settings = Settings(
        cache_dir=tmp_path,
        cache_db_path=tmp_path / "weather_live.db",
        http_timeout_s=20.0,
        http_max_retries=1,
    )
    return Weather(lat=9.3333, lon=2.6333, name="Parakou", settings=settings)


@pytest.mark.integration
def test_forecast_integration(session):
    """Verify Weather.forecast retrieves live Open-Meteo daily forecast."""
    res = session.forecast(days=3)
    assert isinstance(res, WeatherSeries)
    assert res.location.name == "Parakou"
    df = res.to_dataframe()
    assert len(df) == 3
    assert "temp_min_c" in df.columns
    assert "temp_max_c" in df.columns
    assert "precip_mm" in df.columns
    assert "precip_prob_pct" in df.columns


@pytest.mark.integration
def test_historical_integration(session):
    """Verify Weather.history retrieves live Open-Meteo archive data."""
    end_d = date.today() - timedelta(days=5)
    start_d = end_d - timedelta(days=29)
    series = session.history(start=start_d, end=end_d)
    assert isinstance(series, WeatherSeries)
    df = series.to_dataframe()
    assert len(df) == 30
    assert "temp_min_c" in df.columns
    assert "precip_mm" in df.columns


@pytest.mark.integration
def test_phenology_and_hydrology_integration(session):
    """Verify growing_degree_days and water_balance on live Open-Meteo data."""
    end_d = date.today() - timedelta(days=5)
    start_d = end_d - timedelta(days=29)

    try:
        gdd = session.growing_degree_days(
            crop="maize",
            start=start_d,
            end=end_d,
        )
        assert isinstance(gdd, GDDResult)
        assert gdd.crop == "maize"
        assert gdd.gdd_accumulated >= 0.0
    except DataError:
        pytest.skip("Insufficient live historical temperature data for GDD.")

    try:
        wb = session.water_balance(
            crop="maize",
            soil="ferruginous",
            start=start_d,
            end=end_d,
        )
        wb_df = wb.to_dataframe()
        assert not wb_df.empty
        assert "deficit_mm" in wb_df.columns
        assert "reserve_mm" in wb_df.columns
    except DataError:
        pytest.skip("Insufficient live historical data for water balance.")


@pytest.mark.integration
def test_risk_indicators_integration(session):
    """Verify Weather.rain_probability on live Open-Meteo data."""
    try:
        prob = session.rain_probability(days=3)
        assert isinstance(prob, RainProbResult)
        assert prob.days == 3
        assert 0.0 <= prob.tomorrow <= 1.0
        assert prob.event_aligned is False
    except DataError:
        pytest.skip("Insufficient live data for rain probability.")


@pytest.mark.integration
@pytest.mark.network
def test_soilgrids_provider_live_network_smoke(tmp_path):
    """Live network smoke test for v2 SoilGridsProvider on one Benin coordinate."""
    from kadi._http import HttpClient
    from kadi.cache import CacheStore
    from kadi.config import Settings
    from kadi.weather import Location, SoilGridsProvider

    loc = Location(lat=9.3372, lon=2.6303, name="Parakou")
    settings = Settings(
        cache_dir=tmp_path,
        cache_db_path=tmp_path / "sg_live.db",
        http_timeout_s=20.0,
        http_max_retries=1,
    )
    with (
        HttpClient(settings) as client,
        CacheStore(tmp_path / "sg_live.db") as cache,
        SoilGridsProvider(http_client=client, cache=cache, settings=settings) as sg,
    ):
        soil_class, provenance = sg.fetch_soil_class(loc)

    assert soil_class in {"ferruginous", "ferrallitic", "sandy", "loamy"}
    assert provenance.source == "soilgrids"
    assert provenance.simulated is False


@pytest.mark.integration
@pytest.mark.network
def test_chirps_provider_live_network_smoke(tmp_path):
    """Live network smoke test for v2 ChirpsProvider on one published CHIRPS v3.0 day."""
    pytest.importorskip("rasterio")
    from kadi._http import HttpClient
    from kadi.cache import CacheStore
    from kadi.config import Settings
    from kadi.weather import ChirpsProvider, Location

    loc = Location(lat=9.3372, lon=2.6303, name="Parakou")
    settings = Settings(
        cache_dir=tmp_path,
        cache_db_path=tmp_path / "chirps_live.db",
        http_timeout_s=30.0,
        http_max_retries=1,
    )
    with (
        HttpClient(settings) as client,
        CacheStore(tmp_path / "chirps_live.db") as cache,
        ChirpsProvider(
            http_client=client,
            cache=cache,
            settings=settings,
            max_days_per_request=1,
        ) as chirps,
    ):
        series = chirps.fetch_history(loc, start="2025-07-15", end="2025-07-15")

    df = series.to_dataframe()
    assert series.source == "chirps"
    assert len(df) == 1
    assert series.unpublished_dates == ()
    assert df["source"].iloc[0] == "chirps"
