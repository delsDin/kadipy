"""Offline integration tests for UC-1 (price survey preparation workflow)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from kadi.io import read_csv
from kadi.processing import (
    add_geometry,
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
@pytest.mark.requirement("FR-DA-08")
@pytest.mark.requirement("FR-DA-11")
@pytest.mark.requirement("FR-DA-20")
@pytest.mark.requirement("FR-DA-21")
@pytest.mark.requirement("FR-DA-22")
@pytest.mark.requirement("FR-DA-23")
@pytest.mark.requirement("FR-DA-26")
@pytest.mark.requirement("FR-DA-30")
@pytest.mark.requirement("FR-DA-31")
@pytest.mark.requirement("FR-DA-33")
@pytest.mark.requirement("FR-DA-34")
@pytest.mark.requirement("FR-DA-35")
@pytest.mark.requirement("FR-DA-36")
@pytest.mark.requirement("CC-13")
def test_uc1_price_survey_clean_normalize_and_validate_offline(tmp_path: Path) -> None:
    """Compose io.read_csv + clean + normalize + validate offline with explicit fixtures."""
    csv_path = tmp_path / "enquete_prix.csv"
    csv_path.write_text(
        "Culture,Marché,Date,Prix (EUR),Quantité (sac_50kg)\n"
        "Maïs,Cotonou,2026-01-10,10.0,2\n"
        "Maïs,Cotonou,2026-01-10,10.0,2\n"
        "Riz,Parakou,2026-01-11,20.0,1\n",
        encoding="utf-8",
    )

    crop_fixture = {"mais": "0112", "riz": "0113"}
    market_fixture = {
        "cotonou": {"name": "Cotonou", "lat": 6.37, "lon": 2.43},
        "parakou": {"name": "Parakou", "lat": 9.34, "lon": 2.63},
    }

    raw_df = read_csv(csv_path)
    raw_snapshot = raw_df.copy(deep=True)

    # 1. Clean (deduplicate + parse UTC dates)
    cleaned_df, clean_report = clean(
        raw_df,
        deduplicate=True,
        date_columns=["Date"],
    )
    assert clean_report.duplicates_removed == 1
    assert len(cleaned_df) == 2

    # 2. Normalize headers, mass units, currency (explicit rate), crop codes, markets, geometry
    step = snake_case_columns(cleaned_df)
    assert list(step.columns) == [
        "culture",
        "marche",
        "date",
        "prix_eur",
        "quantite_sac_50kg",
    ]
    step = convert_units(
        step,
        column="quantite_sac_50kg",
        from_unit="sac_50kg",
        to_unit="kg",
        output_column="mass_kg",
    )
    step = convert_currency(
        step,
        column="prix_eur",
        from_currency="EUR",
        to_currency="XOF",
        rate=655.957,
        output_column="price_xof",
    )
    step = to_crop_code(
        step,
        column="culture",
        output_column="crop_code",
        mapping=crop_fixture,
    )
    step = to_market(
        step,
        column="marche",
        output_column="market",
        reference=market_fixture,
    )
    step = add_geometry(step, lat_col="market_lat", lon_col="market_lon")

    assert step["mass_kg"].tolist() == [100.0, 50.0]
    assert step["price_xof"].tolist() == pytest.approx([6559.57, 13119.14])
    assert step["crop_code"].tolist() == ["0112", "0113"]
    assert step["market"].tolist() == ["Cotonou", "Parakou"]
    assert step.iloc[0]["geometry"].x == pytest.approx(2.43)
    assert step.iloc[0]["geometry"].y == pytest.approx(6.37)

    # 3. Validate final normalized DataFrame
    ok, report = validate(
        step,
        schema={
            "crop_code": "str",
            "market": "str",
            "date": "datetime",
            "mass_kg": "float",
            "price_xof": "float",
            "market_lat": "float",
            "market_lon": "float",
        },
        ranges={"mass_kg": (0.0, None), "price_xof": (0.0, None)},
        coordinates=("market_lat", "market_lon"),
        unique_subset=["market", "crop_code", "date"],
        references={"crop_code": {"0112", "0113"}},
    )

    assert ok is True
    assert report.quality_score is not None
    assert report.quality_score.overall == 1.0
    pd.testing.assert_frame_equal(raw_df, raw_snapshot)
