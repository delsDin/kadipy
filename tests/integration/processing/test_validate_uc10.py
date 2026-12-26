"""Offline integration tests for UC-10 (pre-ingestion quality diagnostics)."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from kadi.io import info, ping, read_csv, read_json
from kadi.processing import score, validate


@pytest.mark.use_case("UC-10")
@pytest.mark.requirement("FR-IO-51")
@pytest.mark.requirement("FR-IO-52")
@pytest.mark.requirement("FR-DA-20")
@pytest.mark.requirement("FR-DA-21")
@pytest.mark.requirement("FR-DA-22")
@pytest.mark.requirement("FR-DA-23")
@pytest.mark.requirement("FR-DA-24")
@pytest.mark.requirement("FR-DA-25")
@pytest.mark.requirement("FR-DA-26")
def test_uc10_pre_ingestion_quality_audit_on_local_csv(tmp_path: Path) -> None:
    """Execute full UC-10 workflow offline on a local CSV file with known anomalies."""
    csv_path = tmp_path / "survey_sample.csv"
    csv_path.write_text(
        "market,crop,date,price_xof,lat,lon\n"
        "Cotonou,maize,2026-01-10,250.0,6.37,2.43\n"
        "Cotonou,maize,2026-01-10,250.0,6.37,2.43\n"
        "Parakou,rice,2026-01-11,420.0,2.63,9.34\n"
        "Bohicon,unknown,2026-01-12,-10.0,7.18,2.07\n"
        "Natitingou,maize,2026-01-13,310.0,10.30,1.38\n",
        encoding="utf-8",
    )

    # 1. Inspect metadata and accessibility without reading full payload
    file_info = info(csv_path)
    assert file_info.format == "csv"
    assert file_info.n_rows == 5
    assert file_info.n_cols == 6
    assert file_info.size_bytes > 0

    assert ping(csv_path) is True
    assert ping(tmp_path / "does_not_exist.csv") is False

    # 2. Read CSV and keep an unmodified snapshot
    df = read_csv(csv_path)
    snapshot = df.copy(deep=True)

    # 3. Compute standalone quality score
    standalone = score(df)
    assert standalone.completeness == 1.0
    # 1 duplicate row (row 1 matches row 0) -> 1 - 1/5 = 0.80
    assert standalone.consistency == pytest.approx(0.80)
    assert standalone.accuracy == 1.0
    assert standalone.overall == pytest.approx(0.40 * 1.0 + 0.35 * 0.80 + 0.25 * 1.0)

    # 4. Run full aggregated validation
    ok, report = validate(
        df,
        schema={
            "market": "str",
            "crop": "str",
            "date": "str",
            "price_xof": "float",
            "lat": "float",
            "lon": "float",
        },
        ranges={"price_xof": (0.0, 10000.0)},
        coordinates=("lat", "lon"),
        unique_subset=["market", "crop", "date"],
        references={"crop": {"maize", "rice"}},
        compute_score=True,
    )

    assert ok is False
    assert [c.name for c in report.checks] == [
        "schema",
        "ranges",
        "coordinates",
        "unique",
        "reference",
    ]
    assert report.checks[0].passed is True
    assert report.checks[1].failing_rows == (3,)
    assert report.checks[2].failing_rows == (2,)
    assert any("swapped" in msg.lower() for msg in report.checks[2].messages)
    assert report.checks[3].failing_rows == (0, 1)
    assert report.checks[4].failing_rows == (3,)

    assert report.quality_score is not None
    # consistency union = {0, 1, 3} -> 1 - 3/5 = 0.40
    # accuracy union = {2, 3} -> 1 - 2/5 = 0.60
    assert report.quality_score.completeness == 1.0
    assert report.quality_score.consistency == pytest.approx(0.40)
    assert report.quality_score.accuracy == pytest.approx(0.60)

    serialized = report.to_dict()
    assert json.loads(json.dumps(serialized)) == serialized

    # 5. Verify zero mutation of loaded DataFrame
    pd.testing.assert_frame_equal(df, snapshot)


@pytest.mark.use_case("UC-10")
@pytest.mark.requirement("FR-DA-25")
@pytest.mark.requirement("FR-DA-26")
def test_uc10_pre_ingestion_quality_audit_on_local_json_with_missing_values(
    tmp_path: Path,
) -> None:
    """UC-10 on local JSON with null values measures completeness accurately without mutation."""
    json_path = tmp_path / "survey_sample.json"
    records = [
        {
            "market": "Cotonou",
            "crop": "maize",
            "date": "2026-01-10",
            "price_xof": 250.0,
            "lat": 6.37,
            "lon": 2.43,
        },
        {
            "market": "Natitingou",
            "crop": "maize",
            "date": "2026-01-13",
            "price_xof": None,
            "lat": 10.30,
            "lon": 1.38,
        },
    ]
    json_path.write_text(json.dumps(records), encoding="utf-8")

    assert ping(json_path) is True
    df = read_json(json_path)
    snapshot = df.copy(deep=True)

    # 2 rows x 6 cols = 12 cells, 1 missing price_xof -> completeness = 11/12
    qs = score(df)
    assert qs.completeness == pytest.approx(11 / 12)
    assert qs.consistency == 1.0
    assert qs.accuracy == 1.0

    ok, report = validate(
        df,
        schema={"market": "str", "crop": "str", "price_xof": "float"},
        ranges={"price_xof": (0.0, 1000.0)},
        coordinates=("lat", "lon"),
        unique_subset=["market", "crop", "date"],
        references={"crop": {"maize", "rice"}},
    )
    assert ok is True
    assert report.quality_score is not None
    assert report.quality_score.completeness == pytest.approx(11 / 12)
    pd.testing.assert_frame_equal(df, snapshot)


@pytest.mark.use_case("UC-10")
@pytest.mark.requirement("FR-DA-25")
@pytest.mark.requirement("FR-DA-26")
def test_uc10_clean_file_passes_with_perfect_quality_score(tmp_path: Path) -> None:
    """A conformant local CSV passes all UC-10 checks with overall score 1.0."""
    csv_path = tmp_path / "clean_survey.csv"
    csv_path.write_text(
        "market,crop,date,price_xof,lat,lon\n"
        "Cotonou,maize,2026-01-10,250.0,6.37,2.43\n"
        "Parakou,rice,2026-01-11,420.0,9.34,2.63\n",
        encoding="utf-8",
    )

    df = read_csv(csv_path)
    ok, report = validate(
        df,
        schema={
            "market": "str",
            "crop": "str",
            "date": "str",
            "price_xof": "float",
            "lat": "float",
            "lon": "float",
        },
        ranges={"price_xof": (0.0, 10000.0)},
        coordinates=("lat", "lon"),
        unique_subset=["market", "crop", "date"],
        references={"crop": {"maize", "rice"}},
    )

    assert ok is True
    assert all(c.passed for c in report.checks)
    assert report.quality_score is not None
    assert report.quality_score.overall == 1.0
