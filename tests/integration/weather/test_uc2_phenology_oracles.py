"""Offline UC-2 integration and frozen independent oracle tests for T5.

Intentionally omits ``@pytest.mark.integration`` so these deterministic offline
oracle checks run in the default blocking CI suite (``UC-2``, ``FR-WE-30`` to
``FR-WE-36``, ``FR-WE-40`` to ``FR-WE-44``).
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd
import pytest

from kadi._types import ProvenanceEntry
from kadi.weather.growth import growing_degree_days
from kadi.weather.location import Location
from kadi.weather.season import cessation, onset
from kadi.weather.series import build_daily_series

_REPO_ROOT = Path(__file__).resolve().parents[3]
_UC2_DAILY_CSV = (
    _REPO_ROOT
    / "tests/reference/datasets/v1.0.0/uc2/climate_daily_abomey_1991_2020.csv"
)
_UC2_GDD_ORACLE = _REPO_ROOT / "tests/reference/oracles/uc2/gdd_maize_2020_oracle.json"
_UC2_V122_CAPTURE = _REPO_ROOT / "tests/reference/outputs/v1.2.2/uc2/result.json"


@pytest.mark.requirement("FR-WE-30")
@pytest.mark.requirement("FR-WE-34")
@pytest.mark.requirement("FR-WE-35")
@pytest.mark.requirement("FR-WE-36")
@pytest.mark.requirement("FR-WE-40")
@pytest.mark.requirement("FR-WE-41")
@pytest.mark.requirement("FR-WE-42")
@pytest.mark.use_case("UC-2")
def test_uc2_abomey_30y_frozen_dataset_matches_independent_gdd_oracle_and_season_baseline() -> (
    None
):
    """End-to-end UC-2: build_daily_series -> onset, cessation, growing_degree_days on frozen 30y data."""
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
    df = series.to_dataframe()
    assert len(df) == 10_958

    oracle = json.loads(_UC2_GDD_ORACLE.read_text(encoding="utf-8"))
    v122 = json.loads(_UC2_V122_CAPTURE.read_text(encoding="utf-8"))

    # 1. Independent GDD oracle (McMaster & Wilhelm 1997): uncapped and capped at 30 degC.
    gdd_uncapped = growing_degree_days(
        df["temp_min_c"],
        df["temp_max_c"],
        "maize",
        start="2020-05-01",
        end="2020-08-28",
        provenance=series.input_provenance,
        simulated=series.simulated,
    )
    assert gdd_uncapped.gdd_accumulated == pytest.approx(
        oracle["independent_values"]["gdd_simple_tbase10_no_cap"], abs=1e-6
    )
    assert gdd_uncapped.pct_cycle == pytest.approx(100.0)
    assert gdd_uncapped.stage == "maturity"
    assert gdd_uncapped.simulated is False
    assert gdd_uncapped.input_provenance == prov

    gdd_capped = growing_degree_days(
        df["temp_min_c"],
        df["temp_max_c"],
        "maize",
        start="2020-05-01",
        end="2020-08-28",
        t_upper=30.0,
        provenance=series.input_provenance,
        simulated=series.simulated,
    )
    assert gdd_capped.gdd_accumulated == pytest.approx(
        oracle["independent_values"]["gdd_capped_tbase10_tupper30"], abs=1e-6
    )

    # 2. Onset & Cessation on Abomey 2020 (30 complete calendar years -> reliable=True).
    on_res = onset(
        df["precip_mm"],
        abomey,
        year=2020,
        provenance=series.input_provenance,
        simulated=series.simulated,
    )
    assert on_res.onset_1 == date.fromisoformat(v122["onset"]["onset_1"])
    assert on_res.onset_2 is None
    assert on_res.algorithm == "sivakumar"
    assert on_res.zone == "north"
    assert on_res.regime == "unimodal"
    assert on_res.years_count == 30
    assert on_res.reliable is True

    cess_res = cessation(
        df["precip_mm"],
        abomey,
        year=2020,
        onset_result=on_res,
        provenance=series.input_provenance,
        simulated=series.simulated,
    )
    assert cess_res.cessation_1 == date.fromisoformat(v122["cessation"]["cessation_1"])
    assert cess_res.cessation_2 is None
    assert cess_res.duration_days_1 == v122["cessation"]["duration_days"]
    assert cess_res.total_rainfall_mm == pytest.approx(
        v122["cessation"]["total_rainfall"], abs=1e-6
    )
    assert cess_res.years_count == 30
    assert cess_res.reliable is True
    assert cess_res.simulated is False
    assert cess_res.input_provenance == prov


@pytest.mark.requirement("FR-WE-31")
@pytest.mark.requirement("FR-WE-34")
@pytest.mark.requirement("CC-05")
def test_uc2_bimodal_series_pipeline_propagates_simulated_flag_virally() -> None:
    """WeatherSeries with simulated=True propagates simulated=True through onset, cessation, and GDD."""
    cotonou = Location(lat=6.3654, lon=2.4183, name="Cotonou")
    idx = pd.date_range("2025-01-01", "2025-12-31", freq="D")
    precip = [0.0] * len(idx)
    for i, ts in enumerate(idx):
        if ts.month in (3, 4, 5, 6):
            precip[i] = 4.0
        elif ts.month in (9, 10):
            precip[i] = 4.0

    raw = pd.DataFrame(
        {
            "date": idx,
            "precip_mm": precip,
            "temp_min_c": [23.0] * len(idx),
            "temp_max_c": [31.0] * len(idx),
        }
    )
    prov = (
        ProvenanceEntry(
            source="kadi-synthetic-weather",
            simulated=True,
            fetched_at_utc=datetime(2026, 1, 1, tzinfo=UTC),
        ),
    )
    series = build_daily_series(
        raw,
        cotonou,
        start=date(2025, 1, 1),
        end=date(2025, 12, 31),
        source="kadi-synthetic-weather",
        provenance=prov,
        simulated=True,
    )
    df = series.to_dataframe()

    on_res = onset(
        df["precip_mm"], cotonou, year=2025, provenance=series.input_provenance
    )
    cess_res = cessation(
        df["precip_mm"],
        cotonou,
        year=2025,
        onset_result=on_res,
        provenance=series.input_provenance,
    )
    gdd_res = growing_degree_days(
        df["temp_min_c"],
        df["temp_max_c"],
        "maize",
        start="2025-04-01",
        end="2025-07-15",
        provenance=series.input_provenance,
    )
    assert on_res.onset_1 is not None and on_res.onset_2 is not None
    assert cess_res.cessation_1 is not None and cess_res.cessation_2 is not None
    assert on_res.simulated is True
    assert cess_res.simulated is True
    assert gdd_res.simulated is True
