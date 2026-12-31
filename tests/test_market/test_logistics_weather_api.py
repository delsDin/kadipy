"""Tests d'intégration de l'API météo dans la logistique."""

import warnings
from unittest.mock import MagicMock, create_autospec

from kadi._types import RainProbabilityResult
from kadi.market.logistics import _rain_prob
from kadi.weather import Weather


def test_rain_prob_api_actuelle():
    """Consomme nativement Weather.rain_probability -> RainProbabilityResult sans avertissement."""
    weather = create_autospec(Weather, instance=True)
    weather.rain_probability.return_value = RainProbabilityResult(
        tomorrow=0.9,
        days=1,
        simulated=False,
        input_provenance=(),
    )
    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        assert _rain_prob(weather) == 0.9
    weather.rain_probability.assert_called_once_with(days=1)


def test_rain_prob_api_historique():
    """Conserve la compatibilité transitoire avec un mock dict pour la Phase 5."""
    weather = MagicMock(spec=["rain_probability"])
    weather.rain_probability.return_value = {"tomorrow": 0.7}
    assert _rain_prob(weather) == 0.7
    weather.rain_probability.assert_called_once_with(days=1)


def test_rain_prob_signature_legacy_explicite_sans_double_appel():
    """Dispatch par signature vers days_ahead sans provoquer d'appel v2 en échec."""
    calls = []

    class _LegacyWeather:
        def rain_probability(self, days_ahead: int = 1) -> dict:
            calls.append(days_ahead)
            return {"tomorrow": 0.65}

    assert _rain_prob(_LegacyWeather()) == 0.65
    assert calls == [1]


def test_rain_prob_type_error_interne_ne_reessaie_pas_en_legacy():
    """Un TypeError levé dans le corps de rain_probability n'entraîne aucun second appel."""
    calls = []

    class _BrokenV2Weather:
        def rain_probability(self, days: int = 1) -> RainProbabilityResult:
            calls.append(days)
            raise TypeError("internal type bug")

    assert _rain_prob(_BrokenV2Weather()) == 0.0
    assert calls == [1]
