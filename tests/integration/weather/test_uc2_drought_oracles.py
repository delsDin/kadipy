"""Offline UC-2 and UC-5 integration oracle tests for ``kadi.weather.drought``.

Intentionally omits ``@pytest.mark.integration`` so deterministic offline
scientific oracle checks (``OR-WE-10``, ``OR-WE-11``, ``OR-WE-12``) run inside
the default blocking CI test suite without modifying any frozen fixture under
``tests/reference/``.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd
import pytest
from scipy import stats

from kadi._types import ProvenanceEntry, RainForecast, RainProbabilityResult
from kadi.errors import DataError
from kadi.weather.drought import (
    RainProbResult,
    hurst_exponent,
    markov_transitions,
    rain_probability,
    spi,
)
from kadi.weather.location import Location
from kadi.weather.series import build_daily_series

_REPO_ROOT = Path(__file__).resolve().parents[3]
_UC2_DAILY_CSV = (
    _REPO_ROOT
    / "tests/reference/datasets/v1.0.0/uc2/climate_daily_abomey_1991_2020.csv"
)
_UC2_POOLED_ORACLE = _REPO_ROOT / "tests/reference/oracles/uc2/spi_3m_oracle.json"
_UC5_FC_COTONOU = (
    _REPO_ROOT
    / "tests/reference/datasets/v1.0.0/uc5/open_meteo_forecast_cotonou_raw.json"
)
_UC5_FC_PARAKOU = (
    _REPO_ROOT
    / "tests/reference/datasets/v1.0.0/uc5/open_meteo_forecast_parakou_raw.json"
)


def _load_abomey_30y_series() -> tuple[pd.DataFrame, tuple[ProvenanceEntry, ...]]:
    """Load the frozen 30-year Abomey daily dataset via build_daily_series."""
    raw = pd.read_csv(_UC2_DAILY_CSV)
    canonical = pd.DataFrame(
        {
            "date": raw["date"],
            "precip_mm": raw["precipitation"],
            "temp_min_c": raw["temperature_min"],
            "temp_max_c": raw["temperature_max"],
        }
    )
    abomey = Location(lat=9.3041, lon=2.0890, name="Abomey")
    prov = (
        ProvenanceEntry(
            source="open-meteo",
            simulated=False,
            fetched_at_utc=datetime(2026, 1, 1, tzinfo=UTC),
        ),
    )
    series = build_daily_series(
        canonical,
        abomey,
        start=date(1991, 1, 1),
        end=date(2020, 12, 31),
        source="open-meteo",
        provenance=prov,
    )
    return series.to_dataframe(), prov


def _load_frozen_forecast_df(path: Path) -> pd.DataFrame:
    """Parse a frozen Open-Meteo v1/forecast JSON fixture into canonical daily columns."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    daily = payload["daily"]
    return pd.DataFrame(
        {
            "temp_min_c": daily["temperature_2m_min"],
            "temp_max_c": daily["temperature_2m_max"],
            "precip_mm": daily["precipitation_sum"],
            "precip_prob_pct": daily["precipitation_probability_max"],
        },
        index=pd.DatetimeIndex(daily["time"], name="date"),
    )


@pytest.mark.requirement("FR-WE-60")
@pytest.mark.requirement("FR-WE-61")
@pytest.mark.requirement("FR-WE-62")
@pytest.mark.use_case("UC-2")
def test_or_we_10_abomey_30y_wmo_stratified_spi3_ond_and_djf_non_regression() -> None:
    """OR-WE-10: WMO-No. 1090 calendar-month stratified SPI-3 on frozen Abomey 1991-2020 dataset."""
    df, prov = _load_abomey_30y_series()
    precip = df["precip_mm"]

    # 1. OND 2020 (n=30 complete Dec occurrences, 73.4 mm) -> WMO-No. 1090 SPI-3 = -0.6503 (near_normal).
    ond_res = spi(precip, window_months=3, provenance=prov, simulated=False)
    assert ond_res.window_months == 3
    assert ond_res.reference_month == 12
    assert ond_res.sample_years == 30
    assert ond_res.zero_probability == 0.0
    assert ond_res.precip_total_mm == pytest.approx(73.4, abs=1e-6)
    assert ond_res.spi == pytest.approx(-0.6503, abs=0.01)
    assert ond_res.severity == "near_normal"
    assert ond_res.simulated is False
    assert ond_res.input_provenance == prov

    # Frozen historical P0.3 pooled oracle remains intact and strictly distinct from WMO stratified SPI.
    pooled_oracle = json.loads(_UC2_POOLED_ORACLE.read_text(encoding="utf-8"))
    assert pooled_oracle["independent_values"]["spi_3m"] == pytest.approx(-0.5043)

    # 2. Raw slice 1991-01-01..2020-02-29 has only 29 complete DJF windows (1990-12 absent) -> DataError.
    djf_raw = precip.loc[: pd.Timestamp("2020-02-29")]
    with pytest.raises(DataError) as exc_djf:
        spi(djf_raw, window_months=3)
    assert exc_djf.value.required_count == 30
    assert exc_djf.value.available_count == 29
    assert exc_djf.value.missing_count == 1

    # 3. With complete Dec 1990 (0.0 mm Harmattan baseline) prepended -> 30 complete DJF windows;
    # confirms WMO stratification eliminates legacy pooled false severe drought (-1.9947) -> near_normal.
    dec_1990 = pd.Series(
        0.0,
        index=pd.date_range("1990-12-01", "1990-12-31", freq="D", name="date"),
        name="precip_mm",
        dtype="float64",
    )
    djf_30y = pd.concat([dec_1990, djf_raw])
    djf_res = spi(djf_30y, window_months=3, provenance=prov)

    # Independent WMO-No. 1090 calculation on the same 30 DJF totals.
    monthly = djf_30y.resample("ME").sum()
    djf_totals = monthly.rolling(3).sum().dropna()
    djf_feb = djf_totals[djf_totals.index.month == 2].to_numpy(dtype=float)
    assert len(djf_feb) == 30
    q_djf = float((djf_feb == 0.0).mean())
    shape, loc, scale = stats.gamma.fit(djf_feb[djf_feb > 0.0], floc=0.0)
    expected_djf_spi = float(
        stats.norm.ppf(
            q_djf
            + (1.0 - q_djf) * stats.gamma.cdf(djf_feb[-1], shape, loc=loc, scale=scale)
        )
    )

    assert djf_res.reference_month == 2
    assert djf_res.sample_years == 30
    assert djf_res.precip_total_mm == pytest.approx(0.1, abs=1e-6)
    assert djf_res.spi == pytest.approx(expected_djf_spi, abs=1e-6)
    assert djf_res.severity == "near_normal"
    assert djf_res.spi > -1.0


@pytest.mark.requirement("FR-WE-63")
@pytest.mark.requirement("FR-WE-64")
@pytest.mark.requirement("FR-WE-65")
@pytest.mark.use_case("UC-2")
def test_or_we_11_abomey_30y_markov_and_hurst_persistence() -> None:
    """OR-WE-11: Markov transitions and Hurst persistence on frozen 30-year Abomey series."""
    df, prov = _load_abomey_30y_series()
    precip = df["precip_mm"]

    markov = markov_transitions(precip, min_mm=1.0, provenance=prov)
    assert markov.transitions_count == len(precip) - 1
    assert markov.p_dry_dry + markov.p_dry_wet == pytest.approx(1.0, abs=1e-12)
    assert markov.p_wet_dry + markov.p_wet_wet == pytest.approx(1.0, abs=1e-12)
    # Realistic monsoon clustering: wet days follow wet days more often than dry days.
    assert markov.p_wet_wet > markov.p_dry_wet
    assert markov.simulated is False
    assert markov.input_provenance == prov

    hurst = hurst_exponent(precip, provenance=prov)
    assert hurst.sample_days == len(precip)
    assert 0.50 < hurst.hurst_exponent < 0.99
    assert hurst.simulated is False
    assert hurst.input_provenance == prov


@pytest.mark.requirement("FR-WE-66")
@pytest.mark.requirement("FR-WE-67")
@pytest.mark.requirement("FR-MA-39")
@pytest.mark.use_case("UC-5")
def test_or_we_12_frozen_open_meteo_forecasts_and_rain_forecast_protocol() -> None:
    """OR-WE-12: Frozen Cotonou/Parakou forecasts feed rain_probability and satisfy RainForecast without kadi.market."""
    df_hist, prov = _load_abomey_30y_series()
    hist_precip = df_hist["precip_mm"]

    cotonou_fc = _load_frozen_forecast_df(_UC5_FC_COTONOU)
    parakou_fc = _load_frozen_forecast_df(_UC5_FC_PARAKOU)

    # Frozen Open-Meteo 7-day files cover J+0 (2026-12-13) through J+6 (2026-12-19) -> days=6 succeeds.
    cotonou_res = rain_probability(
        cotonou_fc, hist_precip, days=6, min_mm=1.0, provenance=prov
    )
    assert isinstance(cotonou_res, RainProbResult)
    assert isinstance(cotonou_res, RainProbabilityResult)
    assert cotonou_res.days == 6
    assert cotonou_res.horizons[0].valid_date == date(2026, 12, 14)
    assert cotonou_res.horizons[-1].valid_date == date(2026, 12, 19)
    assert cotonou_res.experimental is True
    assert cotonou_res.calibrated is False
    assert cotonou_res.event_aligned is False
    assert cotonou_res.forecast_event == "max_hourly_gt_0.1mm"
    assert cotonou_res.markov_event == "daily_sum_ge_1.0mm"
    assert 0.0 <= cotonou_res.tomorrow <= 1.0

    # Requesting days=7 when J+7 (2026-12-20) is absent raises explicit DataError (CC-02).
    with pytest.raises(DataError) as exc_7d:
        rain_probability(parakou_fc, hist_precip, days=7, min_mm=1.0, provenance=prov)
    assert exc_7d.value.required_count == 7
    assert exc_7d.value.available_count == 6
    assert exc_7d.value.missing_count == 1

    # Structural RainForecast protocol compatibility for kadi.market consumers (FR-MA-39).
    class _WeatherRainAdapter:
        def rain_probability(self, days: int = 1) -> RainProbabilityResult:
            return rain_probability(
                cotonou_fc, hist_precip, days=days, min_mm=1.0, provenance=prov
            )

    def _mock_market_road_factor(weather: RainForecast | None) -> float:
        if weather is None:
            return 1.0
        result = weather.rain_probability(days=1)
        assert isinstance(result, RainProbabilityResult)
        return 1.0 + 0.5 * result.tomorrow

    adapter = _WeatherRainAdapter()
    assert isinstance(adapter, RainForecast)
    assert _mock_market_road_factor(None) == 1.0
    factor = _mock_market_road_factor(adapter)
    assert factor == pytest.approx(1.0 + 0.5 * cotonou_res.tomorrow, abs=1e-12)
