"""
Tests de WeatherLoader : récupération depuis l'API, le cache SQLite, et normalisation des données.
"""

import pytest
import numpy as np
import pandas as pd
from unittest.mock import patch

from kadi.weather.data import WeatherLoader, WeatherData
from kadi.weather.location import Location


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def location():
    """Localisation de test : Abomey (zone Centre, régime bimodal)."""
    return Location(latitude=9.3041, longitude=2.0890, name="Abomey")


@pytest.fixture
def df_forecast_7j():
    """DataFrame de prévisions météo sur 7 jours."""
    dates = pd.date_range(start='2026-06-29', periods=7)
    return pd.DataFrame({
        'date': dates,
        'temperature_min': [22.0] * 7,
        'temperature_max': [32.0] * 7,
        'temperature_mean': [27.0] * 7,
        'precipitation': [0.0] * 7,
        'humidity': [60.0] * 7,
    })


@pytest.fixture
def df_historique_30j():
    """DataFrame historique sur 30 jours."""
    dates = pd.date_range(start='2026-06-01', periods=30)
    return pd.DataFrame({
        'date': dates,
        'temperature_min': [22.0] * 30,
        'temperature_max': [32.0] * 30,
        'temperature_mean': [27.0] * 30,
        'precipitation': [5.0] * 30,
        'humidity': [70.0] * 30,
    })


# ---------------------------------------------------------------------------
# Tests de récupération des prévisions
# ---------------------------------------------------------------------------

@patch('kadi.weather.data.WeatherLoader._to_cache')
@patch('kadi.weather.data.WeatherLoader._fetch_forecast')
@patch('kadi.weather.data.WeatherLoader._from_cache')
def test_forecast_retourne_donnees(mock_cache, mock_fetch, mock_save, location, df_forecast_7j):
    """get_forecast() doit retourner un DataFrame non vide de 7 jours."""
    # Cache vide : force l'appel API
    mock_cache.return_value = pd.DataFrame()
    df = df_forecast_7j.set_index('date')
    mock_fetch.return_value = df

    weather = WeatherLoader(location)
    result = weather.get_forecast(days=7)

    assert not result.empty
    assert len(result) == 7
    mock_fetch.assert_called_once_with(days=7)


# ---------------------------------------------------------------------------
# Tests de récupération de l'historique
# ---------------------------------------------------------------------------

@patch('kadi.weather.data.WeatherLoader._to_cache')
@patch('kadi.weather.data.WeatherLoader._fetch_historical')
@patch('kadi.weather.data.WeatherLoader._from_cache')
def test_historical_retourne_donnees(mock_cache, mock_fetch, mock_save, location, df_historique_30j):
    """get_historical() doit retourner un DataFrame non vide de 30 jours."""
    mock_cache.return_value = pd.DataFrame()
    df = df_historique_30j.set_index('date')
    mock_fetch.return_value = df

    weather = WeatherLoader(location)
    result = weather.get_historical(months=1)

    assert not result.empty
    assert len(result) == 30
    # Le paramètre source='both' est la valeur par défaut depuis l'intégration CHIRPS
    mock_fetch.assert_called_once_with(days=30, source='both')


# ---------------------------------------------------------------------------
# Tests de la normalisation des données
# ---------------------------------------------------------------------------

def test_normalize_corrige_temperature_aberrante(location):
    """Les températures hors [-5, 55]°C doivent être interpolées."""
    weather = WeatherLoader(location)
    dates = pd.date_range(start='2026-06-01', periods=5)
    df = pd.DataFrame({
        'date': dates,
        # Jour 3 (index 2) : température aberrante à 99°C
        'temperature_min': [22.0, 22.0, 99.0, 22.0, 22.0],
        'temperature_max': [32.0, 32.0, 32.0, 32.0, 32.0],
        'precipitation': [0.0, 5.0, 3.0, 3.0, 0.0],
    })

    result = weather._normalize(df)

    # Après interpolation, la valeur aberrante doit être < 55
    assert result['temperature_min'].iloc[2] < 55.0


def test_normalize_corrige_precipitation_negative(location):
    """Les précipitations négatives doivent être remises à 0."""
    weather = WeatherLoader(location)
    dates = pd.date_range(start='2026-06-01', periods=3)
    df = pd.DataFrame({
        'date': dates,
        'temperature_min': [22.0, 22.0, 22.0],
        'temperature_max': [32.0, 32.0, 32.0],
        'precipitation': [5.0, -3.0, 0.0],   # -3 est physiquement impossible
    })

    result = weather._normalize(df)

    # Aucune précipitation ne doit être négative
    assert (result['precipitation'] >= 0.0).all()


def test_normalize_ajoute_data_quality(location):
    """La normalisation doit générer une colonne 'data_quality'."""
    weather = WeatherLoader(location)
    dates = pd.date_range(start='2026-06-01', periods=5)
    df = pd.DataFrame({
        'date': dates,
        'temperature_min': [22.0] * 5,
        'temperature_max': [32.0] * 5,
        'precipitation': [0.0] * 5,
    })

    result = weather._normalize(df)

    assert 'data_quality' in result.columns
    # Données complètes : qualité = 1.0
    assert (result['data_quality'] == 1.0).all()


def test_normalize_dataframe_vide_retourne_vide(location):
    """Un DataFrame vide en entrée doit être retourné vide sans exception."""
    weather = WeatherLoader(location)
    result = weather._normalize(pd.DataFrame())
    assert result.empty


def test_normalize_calcule_temperature_mean(location):
    """temperature_mean doit être calculée comme moyenne de min et max si absente."""
    weather = WeatherLoader(location)
    dates = pd.date_range(start='2026-06-01', periods=3)
    df = pd.DataFrame({
        'date': dates,
        'temperature_min': [20.0, 22.0, 24.0],
        'temperature_max': [30.0, 32.0, 34.0],
        'precipitation': [0.0, 0.0, 0.0],
    })

    result = weather._normalize(df)

    assert 'temperature_mean' in result.columns
    # Vérification du calcul : (20+30)/2 = 25
    assert result['temperature_mean'].iloc[0] == pytest.approx(25.0)


def test_alias_retrocompatibilite_weather_data(location):
    """L'ancien alias WeatherData doit pointer vers WeatherLoader."""
    assert WeatherData is WeatherLoader
    weather = WeatherData(location)
    assert isinstance(weather, WeatherLoader)


def test_cache_distingue_coordonnees_homonymes(tmp_path, monkeypatch):
    """Deux parcelles homonymes de coordonnées distinctes ne partagent pas le cache."""
    import kadi._legacy.cache as cache_module
    import kadi._legacy.config as config_module

    db_path = tmp_path / "weather.db"
    monkeypatch.setattr(cache_module, "CACHE_DB", db_path)
    monkeypatch.setattr(config_module, "CACHE_DB", db_path)

    dates = pd.date_range("2025-05-01", periods=1)
    df_nord = pd.DataFrame(
        {
            "temperature_min": [24.0],
            "temperature_max": [34.0],
            "precipitation": [0.0],
        },
        index=dates,
    )
    df_sud = pd.DataFrame(
        {
            "temperature_min": [21.0],
            "temperature_max": [29.0],
            "precipitation": [12.0],
        },
        index=dates,
    )

    parcelle_nord = WeatherLoader(Location(10.0, 2.0, name="audit"))
    parcelle_sud = WeatherLoader(Location(6.0, 1.0, name="audit"))

    parcelle_nord._to_cache(df_nord, "historical")
    # Une parcelle homonyme à d'autres coordonnées ne doit pas lire ces données
    assert parcelle_sud._from_cache("2025-05-01", "2025-05-01").empty

    # Lors d'une mise à jour en conflit, les coordonnées stockées doivent suivre
    parcelle_sud._to_cache(df_sud, "historical")
    lu_sud = parcelle_sud._from_cache("2025-05-01", "2025-05-01")
    assert not lu_sud.empty
    assert lu_sud["precipitation"].iloc[0] == pytest.approx(12.0)
    assert parcelle_nord._from_cache("2025-05-01", "2025-05-01").empty
