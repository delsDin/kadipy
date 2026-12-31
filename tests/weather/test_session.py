"""Tests historiques adaptés de la façade Weather v2 (arbitrage 4A)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from kadi._types import ProvenanceEntry
from kadi.weather import (
    DroughtResult,
    GDDResult,
    Location,
    OnsetResult,
    Weather,
    WeatherSeries,
    build_daily_series,
)


class _DeterministicProvider:
    """Fournisseur déterministe local comptant les appels."""

    source_name = "open-meteo"

    def __init__(self, *, precip_mm: float = 0.0, temp_c: float = 27.0) -> None:
        self.history_calls = 0
        self.forecast_calls = 0
        self._precip_mm = precip_mm
        self._temp_c = temp_c

    def fetch_history(
        self,
        location: Location,
        *,
        start: date,
        end: date,
        ttl_s: float = 31_536_000.0,
    ) -> WeatherSeries:
        self.history_calls += 1
        dates = pd.date_range(start, end, freq="D")
        rng = np.random.default_rng(123)
        precip = (
            rng.gamma(shape=1.4, scale=6.0, size=len(dates))
            if self._precip_mm < 0
            else np.full(len(dates), self._precip_mm, dtype=np.float64)
        )
        df = pd.DataFrame(
            {
                "date": dates,
                "precip_mm": precip,
                "temp_min_c": np.full(len(dates), self._temp_c - 5.0),
                "temp_max_c": np.full(len(dates), self._temp_c + 5.0),
            }
        )
        prov = (ProvenanceEntry("open-meteo", False, datetime(2026, 6, 1, tzinfo=UTC)),)
        return build_daily_series(
            df,
            location,
            start=start,
            end=end,
            source="open-meteo",
            provenance=prov,
        )

    def fetch_forecast(
        self,
        location: Location,
        *,
        days: int = 7,
        ttl_s: float = 86_400.0,
    ) -> WeatherSeries:
        self.forecast_calls += 1
        start_d = date(2026, 6, 1)
        end_d = start_d + timedelta(days=days - 1)
        dates = pd.date_range(start_d, end_d, freq="D")
        df = pd.DataFrame(
            {
                "date": dates,
                "precip_mm": [0.0] * len(dates),
                "temp_min_c": [22.0] * len(dates),
                "temp_max_c": [32.0] * len(dates),
                "precip_prob_pct": [25.0] * len(dates),
            }
        )
        prov = (ProvenanceEntry("open-meteo", False, datetime(2026, 6, 1, tzinfo=UTC)),)
        return build_daily_series(
            df,
            location,
            start=start_d,
            end=end_d,
            source="open-meteo",
            provenance=prov,
        )


def test_forecast() -> None:
    """forecast() retourne un WeatherSeries immuable pour l'horizon demandé."""
    provider = _DeterministicProvider()
    weather = Weather(
        lat=9.3041,
        lon=2.0890,
        name="Parakou-West",
        history_provider=provider,
        forecast_provider=provider,
    )
    res = weather.forecast(days=7)
    assert isinstance(res, WeatherSeries)
    assert len(res.to_dataframe()) == 7
    assert provider.forecast_calls == 1


def test_history() -> None:
    """history() retourne un WeatherSeries canonique sur la plage demandée."""
    provider = _DeterministicProvider()
    weather = Weather(
        lat=9.3041,
        lon=2.0890,
        name="Parakou-West",
        history_provider=provider,
    )
    res = weather.history(start="2026-05-01", end="2026-05-30")
    assert isinstance(res, WeatherSeries)
    assert len(res.to_dataframe()) == 30
    assert provider.history_calls == 1


def test_onset() -> None:
    """onset() délègue à kadi.weather.season.onset et retourne OnsetResult."""
    provider = _DeterministicProvider(precip_mm=10.0)
    weather = Weather(
        lat=9.3041,
        lon=2.0890,
        name="Parakou-West",
        history_provider=provider,
        clock=lambda: datetime(2026, 12, 31, tzinfo=UTC),
    )
    weather.history(start="2025-01-01", end="2025-12-31")
    res = weather.onset(year=2025)
    assert isinstance(res, OnsetResult)
    assert res.onset_1 == date(2025, 5, 1)
    assert provider.history_calls == 1


def test_growing_degree_days() -> None:
    """growing_degree_days() délègue à kadi.weather.growth et retourne GDDResult."""
    provider = _DeterministicProvider(temp_c=27.0)
    weather = Weather(
        lat=9.3041,
        lon=2.0890,
        name="Parakou-West",
        history_provider=provider,
    )
    res = weather.growing_degree_days(
        crop="maize", start="2026-05-01", end="2026-05-30"
    )
    assert isinstance(res, GDDResult)
    assert res.gdd_accumulated == pytest.approx(510.0)
    assert provider.history_calls == 1


def test_drought() -> None:
    """drought() délègue à kadi.weather.drought sans appeler le fournisseur de prévision."""
    provider = _DeterministicProvider(precip_mm=-1.0)
    weather = Weather(
        lat=9.3041,
        lon=2.0890,
        name="Parakou-West",
        history_provider=provider,
        forecast_provider=provider,
        clock=lambda: datetime(2026, 12, 31, tzinfo=UTC),
    )
    res = weather.drought(method="spi", window_months=3)
    assert isinstance(res, DroughtResult)
    assert res.spi is not None
    assert provider.history_calls == 1
    assert provider.forecast_calls == 0


def test_alias_weather_session_est_retire() -> None:
    """L'ancien alias WeatherSession a été retiré en Phase 4 T2 (ADR-0004)."""
    import kadi.weather.session as session_mod

    with pytest.raises(AttributeError):
        _ = session_mod.WeatherSession


def test_reutilisation_historique_session() -> None:
    """Les appels consécutifs réutilisent l'historique en mémoire (FR-WE-72)."""
    provider = _DeterministicProvider(precip_mm=-1.0, temp_c=25.0)
    session = Weather(
        lat=10.0,
        lon=2.0,
        name="Parakou",
        history_provider=provider,
        forecast_provider=provider,
        clock=lambda: datetime(2026, 12, 31, tzinfo=UTC),
    )
    hist = session.history(start="1996-01-01", end="2025-12-31")
    assert len(hist.to_dataframe()) > 10_000
    _ = session.onset(year=2025)
    _ = session.cessation(year=2025)
    _ = session.growing_degree_days("maize", start="2025-05-01", end="2025-05-10")
    _ = session.drought(method="spi", window_months=3)
    assert provider.history_calls == 1
    assert provider.forecast_calls == 0
