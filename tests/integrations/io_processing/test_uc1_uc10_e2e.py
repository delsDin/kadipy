"""Offline end-to-end integration tests for UC-1 and UC-10 using pure v2 kadi.io + kadi.processing."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

import kadi
from kadi.processing import (
    clean,
    convert_currency,
    convert_units,
    snake_case_columns,
    to_crop_code,
    to_market,
    validate,
)


@pytest.mark.use_case("UC-1")
@pytest.mark.requirement("FR-IO-01")
@pytest.mark.requirement("FR-DA-01")
@pytest.mark.requirement("FR-DA-30")
@pytest.mark.requirement("FR-DA-31")
@pytest.mark.requirement("FR-DA-33")
def test_uc1_end_to_end_csv_clean_normalize_and_export(tmp_path: Path) -> None:
    """UC-1: ingest dirty CSV via kadi.io, clean + normalize via kadi.processing, and write CSV."""
    src_csv = tmp_path / "dirty_survey.csv"
    src_csv.write_text(
        "Crop Name;Market Name;Weight G;Price EUR\n"
        "  Maize ;Cotonou;1000;2.0\n"
        "  Maize ;Cotonou;1000;2.0\n"
        "Rice;Parakou;500;1.5\n",
        encoding="utf-8",
    )

    raw_df = kadi.read_csv(src_csv)
    assert len(raw_df) == 3

    renamed = snake_case_columns(raw_df)
    cleaned, clean_report = clean(
        renamed,
        deduplicate=True,
        text_columns=["crop_name", "market_name"],
        text_case="lower",
    )
    assert clean_report.duplicates_removed == 1
    assert len(cleaned) == 2

    normalized = convert_units(
        cleaned,
        column="weight_g",
        from_unit="g",
        to_unit="kg",
        output_column="weight_kg",
    )
    normalized = convert_currency(
        normalized,
        column="price_eur",
        from_currency="EUR",
        to_currency="XOF",
        rate=655.957,
        output_column="price_xof",
    )
    normalized = to_crop_code(
        normalized,
        column="crop_name",
        output_column="crop_code",
        mapping={"maize": "MZ", "rice": "RC"},
    )
    normalized = to_market(
        normalized,
        column="market_name",
        output_column="market_std",
        reference={
            "cotonou": {"name": "Cotonou", "lat": 6.3654, "lon": 2.4183},
            "parakou": {"name": "Parakou", "lat": 9.3372, "lon": 2.6303},
        },
    )

    out_csv = kadi.write(normalized, tmp_path / "clean_survey.csv")
    assert isinstance(out_csv, Path)
    assert out_csv.exists()
    reloaded = kadi.read_csv(out_csv)
    assert len(reloaded) == 2
    assert set(reloaded["crop_code"].tolist()) == {"MZ", "RC"}
    assert "market_lat" in reloaded.columns
    assert "market_lon" in reloaded.columns
    assert "kadi.kidas" not in sys.modules


@pytest.mark.use_case("UC-10")
@pytest.mark.requirement("FR-IO-51")
@pytest.mark.requirement("FR-IO-52")
@pytest.mark.requirement("FR-DA-20")
@pytest.mark.requirement("FR-DA-25")
@pytest.mark.requirement("FR-DA-26")
def test_uc10_end_to_end_info_ping_read_validate_and_quality_score(
    tmp_path: Path,
) -> None:
    """UC-10: inspect local file with ping/info, read with kadi.io, and validate with quality score."""
    survey_json = tmp_path / "survey.json"
    df = pd.DataFrame(
        {
            "crop": ["maize", "rice"],
            "price_xof": [250.0, 420.0],
            "lat": [9.33, 6.37],
            "lon": [2.63, 2.42],
        }
    )
    kadi.write_json(df, survey_json)

    assert kadi.ping(survey_json) is True
    meta = kadi.info(survey_json)
    assert meta.format == "json"
    assert meta.n_rows == 2
    assert meta.n_cols == 4

    loaded = kadi.read_json(survey_json)
    ok, report = validate(
        loaded,
        schema={
            "crop": "str",
            "price_xof": "float",
            "lat": "float",
            "lon": "float",
        },
        ranges={"price_xof": (0.0, 10000.0)},
        coordinates=("lat", "lon"),
        unique_subset=["crop"],
        references={"crop": ["maize", "rice"]},
        compute_score=True,
    )
    assert ok is True
    assert report.ok is True
    assert report.quality_score is not None
    assert report.quality_score.overall == pytest.approx(1.0)
    assert "kadi.kidas" not in sys.modules
