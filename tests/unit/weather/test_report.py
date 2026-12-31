"""Unit tests for ``kadi.weather.report`` (``UC-6``, ``FR-X-01``, ``FR-X-05``, ``QU-1-A``)."""

from __future__ import annotations

import dataclasses
import json
from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd
import pytest

from kadi._types import ProvenanceEntry
from kadi.errors import SourceUnavailableError, ValidationError
from kadi.weather import (
    LocalityReport,
    Location,
    export_locality_report,
    locality_report,
)
from kadi.weather.simulation import simulated_weather


@pytest.mark.unit
@pytest.mark.requirement("FR-X-01")
@pytest.mark.requirement("FR-WE-74")
@pytest.mark.requirement("CC-05")
def test_locality_report_immutability_and_viral_simulated() -> None:
    """LocalityReport freezes mappings, normalizes UTC timestamp, and enforces viral simulated."""
    loc = Location(lat=9.3372, lon=2.6303, name="Parakou")
    naive_dt = datetime(2026, 6, 15, 12, 0)
    with pytest.raises(ValueError, match="timezone-aware"):
        LocalityReport(
            location=loc,
            generated_at_utc=naive_dt,
            reference_date=date(2026, 6, 15),
            period_start=None,
            period_end=None,
            onset=None,
            cessation=None,
            gdd={},
            spi=None,
            rain_probability=None,
            unavailable_indicators={},
            simulated=False,
            input_provenance=(),
        )

    sim_prov = (
        ProvenanceEntry(
            source="kadi-synthetic-weather",
            simulated=True,
            fetched_at_utc=datetime(2026, 6, 15, 12, 0, tzinfo=UTC),
        ),
    )
    report = LocalityReport(
        location=loc,
        generated_at_utc=datetime(2026, 6, 15, 12, 0, tzinfo=UTC),
        reference_date=date(2026, 6, 15),
        period_start=None,
        period_end=None,
        onset=None,
        cessation=None,
        gdd={},
        spi=None,
        rain_probability=None,
        unavailable_indicators={"spi": "DataError: short"},
        simulated=False,
        input_provenance=sim_prov,
    )
    assert report.simulated is True

    with pytest.raises(dataclasses.FrozenInstanceError):
        report.simulated = False  # type: ignore[misc]
    with pytest.raises(TypeError):
        report.gdd["maize"] = None  # type: ignore[index]
    with pytest.raises(TypeError):
        report.unavailable_indicators["onset"] = "x"  # type: ignore[index]


@pytest.mark.unit
@pytest.mark.requirement("FR-X-01")
@pytest.mark.requirement("CC-01")
@pytest.mark.requirement("CC-02")
def test_locality_report_full_and_partial_degradation_paths() -> None:
    """locality_report builds full reports and degrades missing pieces explicitly without fallback."""

    def clock():
        return datetime(2026, 10, 15, 9, 0, tzinfo=UTC)

    w = simulated_weather(9.3372, 2.6303, "Parakou", seed=42, clock=clock)

    # Full 30-year history + 8-day forecast (J+0..J+7).
    hist_30y = w.history(start="1996-01-01", end="2025-12-31")
    fc_8d = w.forecast(days=8)
    full = locality_report(
        w.location,
        history=hist_30y,
        forecast=fc_8d,
        crops=("maize", "rice"),
        sowing_date="2025-05-15",
        reference_date="2025-09-15",
        spi_window_months=3,
        forecast_days=7,
        clock=clock,
    )
    assert full.onset is not None
    assert full.cessation is not None
    assert set(full.gdd.keys()) == {"maize", "rice"}
    assert full.spi is not None
    assert full.rain_probability is not None
    assert full.rain_probability.days == 7
    assert full.unavailable_indicators == {}
    assert full.simulated is True

    # history=None records every indicator unavailable.
    no_hist = locality_report(w.location, history=None, forecast=None, clock=clock)
    assert no_hist.period_start is None
    assert no_hist.onset is None
    assert no_hist.gdd == {}
    assert {"onset", "cessation", "gdd", "spi", "rain_probability"}.issubset(
        no_hist.unavailable_indicators
    )

    # Short 1-year history + no forecast -> SPI and rain_probability unavailable, onset/GDD ok.
    short_hist = w.history(start="2025-01-01", end="2025-12-31")
    partial = locality_report(
        w.location,
        history=short_hist,
        forecast=None,
        crops=("maize",),
        sowing_date="2025-05-15",
        reference_date="2025-08-15",
        clock=clock,
    )
    assert partial.onset is not None
    assert "maize" in partial.gdd
    assert partial.spi is None
    assert "spi" in partial.unavailable_indicators
    assert partial.rain_probability is None
    assert "rain_probability" in partial.unavailable_indicators

    # sowing_date after reference_date records gdd unavailable without crashing.
    late_sow = locality_report(
        w.location,
        history=short_hist,
        forecast=None,
        sowing_date="2025-11-01",
        reference_date="2025-08-15",
        clock=clock,
    )
    assert late_sow.gdd == {}
    assert "gdd" in late_sow.unavailable_indicators


@pytest.mark.unit
@pytest.mark.requirement("FR-X-01")
def test_locality_report_input_validation() -> None:
    """locality_report rejects invalid location, crops, horizons, series, and clock."""
    loc = Location(lat=9.3372, lon=2.6303, name="Parakou")
    other = Location(lat=6.3654, lon=2.4183, name="Cotonou")
    other_series = simulated_weather(other.lat, other.lon, other.name, seed=1).history(
        start="2025-01-01", end="2025-01-10"
    )

    with pytest.raises(ValidationError) as exc_l:
        locality_report("Parakou")  # type: ignore[arg-type]
    assert exc_l.value.argument == "location"

    for bad_crops in ("maize", (), ("manioc",), ("maize", "maize"), ("",)):
        with pytest.raises(ValidationError) as exc_c:
            locality_report(loc, crops=bad_crops)  # type: ignore[arg-type]
        assert exc_c.value.argument == "crops"

    with pytest.raises(ValidationError) as exc_spi:
        locality_report(loc, spi_window_months=0)
    assert exc_spi.value.argument == "spi_window_months"

    with pytest.raises(ValidationError) as exc_fc:
        locality_report(loc, forecast_days=8)
    assert exc_fc.value.argument == "forecast_days"

    with pytest.raises(ValidationError) as exc_h:
        locality_report(loc, history=other_series)
    assert exc_h.value.argument == "history"

    with pytest.raises(ValidationError) as exc_h2:
        locality_report(loc, history="bad")  # type: ignore[arg-type]
    assert exc_h2.value.argument == "history"

    with pytest.raises(ValidationError) as exc_clk:
        locality_report(loc, clock="not-callable")  # type: ignore[arg-type]
    assert exc_clk.value.argument == "clock"

    with pytest.raises(ValidationError) as exc_clk2:
        locality_report(loc, clock=lambda: "not-a-datetime")  # type: ignore[arg-type, return-value]
    assert exc_clk2.value.argument == "clock"


@pytest.mark.unit
@pytest.mark.requirement("FR-X-05")
@pytest.mark.requirement("FR-X-06")
@pytest.mark.requirement("CC-05")
@pytest.mark.requirement("CC-06")
@pytest.mark.requirement("CC-14")
def test_export_locality_report_csv_json_reproducibility_and_errors(
    tmp_path: Path,
) -> None:
    """export_locality_report writes lossless JSON & flat CSV via kadi.io.write and enforces QU-1-A."""

    def clock_a():
        return datetime(2026, 10, 15, 9, 0, tzinfo=UTC)

    def clock_b():
        return datetime(2026, 10, 15, 10, 30, tzinfo=UTC)

    w_a = simulated_weather(9.3372, 2.6303, "Parakou", seed=11, clock=clock_a)
    w_b = simulated_weather(9.3372, 2.6303, "Parakou", seed=11, clock=clock_a)
    rep_a = w_a.locality_report(
        crops=("maize",),
        sowing_date="2025-05-15",
        reference_date="2025-09-15",
        forecast_days=5,
    )
    rep_b = w_b.locality_report(
        crops=("maize",),
        sowing_date="2025-05-15",
        reference_date="2025-09-15",
        forecast_days=5,
    )

    json_a = export_locality_report(rep_a, tmp_path / "rep_a.json")
    json_b = export_locality_report(rep_b, tmp_path / "rep_b.json", format="json")
    assert json_a.read_bytes() == json_b.read_bytes()

    payload = json.loads(json_a.read_text(encoding="utf-8"))
    assert isinstance(payload, list) and len(payload) == 1
    rec = payload[0]
    assert rec["simulated"] is True
    assert rec["location"]["name"] == "Parakou"
    assert rec["input_provenance"][0]["source"] == "kadi-synthetic-weather"
    assert len(rec["rain_probability"]["horizons"]) == 5
    assert "maize" in rec["gdd"]

    csv_a = export_locality_report(rep_a, tmp_path / "rep_a.csv")
    csv_b = export_locality_report(rep_b, tmp_path / "rep_b.csv", format="csv")
    assert csv_a.read_bytes() == csv_b.read_bytes()
    csv_df = pd.read_csv(csv_a)
    assert len(csv_df) == 1
    assert bool(csv_df.loc[0, "simulated"]) is True
    assert "kadi-synthetic-weather" in str(csv_df.loc[0, "input_provenance"])

    # Different generation timestamp still yields identical payload excluding timestamps.
    rep_later = locality_report(
        w_a.location,
        history=w_a.history(start="2025-01-01", end="2025-12-31"),
        sowing_date="2025-05-15",
        reference_date="2025-09-15",
        clock=clock_b,
    )
    rep_earlier = locality_report(
        w_a.location,
        history=w_a.history(start="2025-01-01", end="2025-12-31"),
        sowing_date="2025-05-15",
        reference_date="2025-09-15",
        clock=clock_a,
    )
    d1 = rep_earlier.to_dict()
    d2 = rep_later.to_dict()
    d1.pop("generated_at_utc")
    d2.pop("generated_at_utc")
    assert d1 == d2

    # QU-1-A: reject non-CSV/JSON formats and URLs with ValidationError.
    for bad_path in (
        tmp_path / "rep.pdf",
        tmp_path / "rep.html",
        tmp_path / "rep.xlsx",
        "https://example.com/rep.json",
        "",
    ):
        with pytest.raises(ValidationError):
            export_locality_report(rep_a, bad_path)

    with pytest.raises(ValidationError) as exc_fmt:
        export_locality_report(rep_a, tmp_path / "rep.json", format="pdf")  # type: ignore[arg-type]
    assert exc_fmt.value.argument == "format"

    with pytest.raises(ValidationError) as exc_conflict:
        export_locality_report(rep_a, tmp_path / "rep.json", format="csv")
    assert exc_conflict.value.argument == "format"

    with pytest.raises(ValidationError) as exc_rep:
        export_locality_report("not-a-report", tmp_path / "x.json")  # type: ignore[arg-type]
    assert exc_rep.value.argument == "report"

    with pytest.raises(ValidationError) as exc_cp:
        export_locality_report(rep_a, tmp_path / "x.json", create_parents="yes")  # type: ignore[arg-type]
    assert exc_cp.value.argument == "create_parents"

    # UC-E6-c: missing parent dir raises SourceUnavailableError by default; create_parents=True creates it.
    missing_target = tmp_path / "nonexistent_dir" / "sub" / "rep.json"
    with pytest.raises(SourceUnavailableError) as exc_missing:
        export_locality_report(rep_a, missing_target)
    assert "nonexistent_dir" in str(exc_missing.value)

    created = export_locality_report(rep_a, missing_target, create_parents=True)
    assert created.exists()

    # Exporting onto an existing directory raises SourceUnavailableError.
    dir_target = tmp_path / "dir_as_file.json"
    dir_target.mkdir()
    with pytest.raises(SourceUnavailableError):
        export_locality_report(rep_a, dir_target)

    with pytest.raises(ValidationError) as exc_bad_path:
        export_locality_report(rep_a, 123)  # type: ignore[arg-type]
    assert exc_bad_path.value.argument == "path"


@pytest.mark.unit
@pytest.mark.requirement("FR-X-01")
@pytest.mark.requirement("CC-02")
def test_locality_report_degraded_serialization_and_edge_cases() -> None:
    """Degraded reports serialize None sections cleanly and record onset/GDD/forecast DataErrors."""
    loc = Location(lat=9.3372, lon=2.6303, name="Parakou")
    empty_rep = locality_report(loc)
    empty_dict = empty_rep.to_dict()
    assert empty_dict["onset"] is None
    assert empty_dict["cessation"] is None
    assert empty_dict["spi"] is None
    assert empty_dict["rain_probability"] is None
    assert len(empty_rep.to_dataframe()) == 1

    # History in 2025 with reference_date in 2020 and 2-day forecast requesting 7 days:
    # onset, cessation, gdd (no onset_1 & no sowing), and rain_probability all degrade cleanly.
    w = simulated_weather(
        loc.lat,
        loc.lon,
        loc.name,
        seed=9,
        clock=lambda: datetime(2026, 6, 1, 8, 0),
    )
    hist_2025 = w.history(start="2025-01-01", end="2025-06-30")
    fc_short = w.forecast(days=2)
    degraded = locality_report(
        loc,
        history=hist_2025,
        forecast=fc_short,
        reference_date="2020-06-15",
        forecast_days=7,
    )
    assert degraded.onset is None and "onset" in degraded.unavailable_indicators
    assert degraded.cessation is None and "cessation" in degraded.unavailable_indicators
    assert degraded.gdd == {} and "gdd" in degraded.unavailable_indicators
    assert (
        degraded.rain_probability is None
        and "rain_probability" in degraded.unavailable_indicators
    )

    # Explicit sowing_date outside available history degrades gdd:maize cleanly.
    degraded_gdd = locality_report(
        loc,
        history=hist_2025,
        sowing_date="2025-01-01",
        reference_date="2025-12-31",
    )
    assert "gdd:maize" in degraded_gdd.unavailable_indicators
