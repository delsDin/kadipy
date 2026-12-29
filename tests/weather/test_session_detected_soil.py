"""Verify soil selection isolation on the migrated ``Weather.water_balance`` facade."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pandas as pd

from kadi._types import ProvenanceEntry
from kadi.weather import Location, Weather, WeatherSeries, build_daily_series
from kadi.weather.providers import SoilClass


class _StaticHistoryProvider:
    """Deterministic history provider counting calls for FR-WE-72 verification."""

    source_name = "open-meteo"

    def __init__(self) -> None:
        self.calls = 0

    def fetch_history(
        self,
        location: Location,
        *,
        start: date,
        end: date,
        ttl_s: float = 31_536_000.0,
    ) -> WeatherSeries:
        self.calls += 1
        dates = pd.date_range(start, end, freq="D")
        df = pd.DataFrame(
            {
                "date": dates,
                "precip_mm": [0.0] * len(dates),
                "temp_min_c": [22.0] * len(dates),
                "temp_max_c": [32.0] * len(dates),
            }
        )
        prov = (
            ProvenanceEntry("open-meteo", False, datetime(2026, 1, 10, tzinfo=UTC)),
        )
        return build_daily_series(
            df,
            location,
            start=start,
            end=end,
            source="open-meteo",
            provenance=prov,
        )


class _StaticSoilProvider:
    """Deterministic SoilProvider counting calls."""

    source_name = "soilgrids"

    def __init__(self, soil_class: SoilClass) -> None:
        self._soil_class = soil_class
        self.calls = 0

    def fetch_soil_class(
        self,
        location: Location,
        *,
        ttl_s: float = 31_536_000.0,
    ) -> tuple[SoilClass, ProvenanceEntry]:
        self.calls += 1
        return (
            self._soil_class,
            ProvenanceEntry("soilgrids", False, datetime(2026, 1, 10, tzinfo=UTC)),
        )


def test_sol_explicite_ne_remplace_pas_la_detection() -> None:
    """Explicit soil parameter never overwrites cached detected soil or triggers extra calls."""
    history_provider = _StaticHistoryProvider()
    soil_provider = _StaticSoilProvider("ferrallitic")
    weather = Weather(
        lat=9.0,
        lon=2.0,
        history_provider=history_provider,
        soil_provider=soil_provider,
    )

    detected = weather.water_balance(
        crop="maize",
        start="2026-01-01",
        end="2026-01-05",
    )
    assert detected.soil.soil_class == "ferrallitic"
    assert soil_provider.calls == 1
    assert history_provider.calls == 1

    explicit = weather.water_balance(
        crop="maize",
        soil="sandy",
        start="2026-01-01",
        end="2026-01-05",
    )
    assert explicit.soil.soil_class == "sandy"
    assert not explicit.to_dataframe().equals(detected.to_dataframe())
    assert soil_provider.calls == 1
    assert history_provider.calls == 1

    detected_again = weather.water_balance(
        crop="maize",
        start="2026-01-01",
        end="2026-01-05",
    )
    assert detected_again == detected
    assert soil_provider.calls == 1
    assert history_provider.calls == 1
