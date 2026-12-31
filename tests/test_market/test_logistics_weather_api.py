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
