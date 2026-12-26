"""Offline v2.0.0 end-to-end validation suite for UC-1 (price survey preparation).

Covers the main CSV flow, multi-sheet Excel with independent header detection
and merged-cell propagation (A1, A2), negative validation with actor-controlled
export (A3), error paths UC-E1-a through UC-E1-e, and read-only verification
against the frozen UC-1 reference dataset and independent oracle.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

import kadi
from kadi.errors import SourceUnavailableError, ValidationError
from kadi.io import list_sheets, read_csv, read_excel, write, write_excel
from kadi.processing import (
    clean,
    convert_currency,
    convert_units,
    snake_case_columns,
    to_crop_code,
    to_market,
    validate,
)

_REPO_ROOT = Path(__file__).resolve().parents[4]
_FROZEN_UC1_CSV = (
    _REPO_ROOT / "tests/reference/datasets/v1.0.0/uc1/price_survey_dirty.csv"
)
_FROZEN_UC1_ORACLE = (
    _REPO_ROOT / "tests/reference/oracles/uc1/price_survey_invariants_oracle.json"
)

# Explicit test-only mappings (never official KadiPy tables; G4/DE-3 and QU-5 stay open).
_TEST_CROP_FIXTURE = {"maize": "0112", "rice": "0113", "sorghum": "0114"}
_TEST_MARKET_FIXTURE = {
    "cotonou": {"name": "Cotonou", "lat": 6.3654, "lon": 2.4183},
    "parakou": {"name": "Parakou", "lat": 9.3372, "lon": 2.6303},
    "bohicon": {"name": "Bohicon", "lat": 7.1783, "lon": 2.0667},
    "natitingou": {"name": "Natitingou", "lat": 10.3042, "lon": 1.3796},
}


def _sha256(path: Path) -> str:
    """Compute SHA-256 hex digest of a file without modifying it."""
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


@pytest.mark.use_case("UC-1")
@pytest.mark.requirement("FR-IO-01")
@pytest.mark.requirement("FR-IO-02")
@pytest.mark.requirement("FR-IO-03")
@pytest.mark.requirement("FR-IO-08")
@pytest.mark.requirement("FR-IO-50")
@pytest.mark.requirement("FR-DA-01")
@pytest.mark.requirement("FR-DA-03")
@pytest.mark.requirement("FR-DA-05")
@pytest.mark.requirement("FR-DA-08")
@pytest.mark.requirement("FR-DA-09")
@pytest.mark.requirement("FR-DA-11")
@pytest.mark.requirement("FR-DA-20")
@pytest.mark.requirement("FR-DA-21")
@pytest.mark.requirement("FR-DA-23")
@pytest.mark.requirement("FR-DA-26")
@pytest.mark.requirement("FR-DA-30")
@pytest.mark.requirement("FR-DA-31")
@pytest.mark.requirement("FR-DA-33")
@pytest.mark.requirement("FR-DA-34")
@pytest.mark.requirement("FR-DA-35")
@pytest.mark.requirement("FR-X-03")
@pytest.mark.requirement("CC-03")
@pytest.mark.requirement("CC-11")
@pytest.mark.requirement("CC-13")
@pytest.mark.requirement("CC-14")
def test_uc1_csv_end_to_end_clean_normalize_validate_and_export(
    tmp_path: Path,
) -> None:
    """UC-1 main scenario: CSV auto-detect -> clean -> normalize -> validate -> export."""
    src_csv = tmp_path / "price_survey_raw.csv"
    src_csv.write_text(
        "Crop Name;Market Name;Survey Date;Mass (sac_50kg);Price EUR\n"
        "  Maize ;Cotonou;2026-01-10;2;10.0\n"
        "  Maize ;Cotonou;2026-01-10;2;10.0\n"
        "Rice;Parakou;2026-01-11;1;12.0\n"
        "Sorghum;Bohicon;2026-01-12;3;11.0\n"
        "Maize;Natitingou;2026-01-13;2;14.0\n"
        "Rice;Cotonou;2026-01-14;1;9999.0\n",
        encoding="utf-8",
    )

    raw_df = read_csv(src_csv)
    raw_snapshot = raw_df.copy(deep=True)
    assert len(raw_df) == 6

    # 1. Clean: deduplicate, drop IQR outlier, parse UTC dates, normalize text columns.
    #    (Median imputation on numeric NaNs is exercised explicitly in the Excel UC-1 test,
    #    as CSV preserves empty strings under io-contracts keep_default_na=False.)
    cleaned_df, clean_report = clean(
        raw_df,
        deduplicate=True,
        impute_strategy="median",
        impute_columns=["Price EUR"],
        outlier_method="iqr",
        outlier_columns=["Price EUR"],
        outlier_threshold=1.5,
        date_columns=["Survey Date"],
        text_columns=["Crop Name", "Market Name"],
        text_case="lower",
    )
    assert clean_report.input_rows == 6
    assert clean_report.duplicates_removed == 1
    assert clean_report.values_imputed == 0
    assert clean_report.outliers_removed == 1
    assert clean_report.output_rows == 4
    assert len(cleaned_df) == 4
    assert cleaned_df["Price EUR"].isna().sum() == 0
    assert str(cleaned_df["Survey Date"].dtype) == "datetime64[us, UTC]" or (
        getattr(cleaned_df["Survey Date"].dt.tz, "key", None) == "UTC"
        or str(cleaned_df["Survey Date"].dt.tz) == "UTC"
    )

    # 2. Normalize headers, mass units, currency (explicit rate), crop codes, markets.
    step = snake_case_columns(cleaned_df)
    assert list(step.columns) == [
        "crop_name",
        "market_name",
        "survey_date",
        "mass_sac_50kg",
        "price_eur",
    ]
    step = convert_units(
        step,
        column="mass_sac_50kg",
        from_unit="sac_50kg",
        to_unit="kg",
        output_column="mass_kg",
    )
    step = convert_currency(
        step,
        column="price_eur",
        from_currency="EUR",
        to_currency="XOF",
        rate=655.957,
        output_column="price_xof",
    )
    step = to_crop_code(
        step,
        column="crop_name",
        output_column="crop_code",
        mapping=_TEST_CROP_FIXTURE,
    )
    step = to_market(
        step,
        column="market_name",
        output_column="market",
        reference=_TEST_MARKET_FIXTURE,
    )

    assert step["mass_kg"].tolist() == [100.0, 50.0, 150.0, 100.0]
    assert step["price_xof"].iloc[0] == pytest.approx(6559.57)
    assert step["crop_code"].tolist() == ["0112", "0113", "0114", "0112"]
    assert step["market"].tolist() == ["Cotonou", "Parakou", "Bohicon", "Natitingou"]

    # 3. Validate final normalized DataFrame including composite business key.
    ok, validation_report = validate(
        step,
        schema={
            "crop_code": "str",
            "market": "str",
            "survey_date": "datetime",
            "mass_kg": "float",
            "price_xof": "float",
            "market_lat": "float",
            "market_lon": "float",
        },
        ranges={"mass_kg": (0.0, None), "price_xof": (0.0, None)},
        coordinates=("market_lat", "market_lon"),
        unique_subset=["market", "crop_code", "survey_date"],
        references={"crop_code": set(_TEST_CROP_FIXTURE.values())},
        compute_score=True,
    )
    assert ok is True
    assert validation_report.ok is True
    assert validation_report.quality_score is not None
    assert validation_report.quality_score.overall == pytest.approx(1.0)

    # 4. Export via kadi.io.write and verify reload + idempotence (CC-14).
    out_csv = tmp_path / "price_survey_clean.csv"
    written_1 = write(step, out_csv)
    assert written_1 == out_csv
    bytes_1 = out_csv.read_bytes()
    written_2 = write(step, out_csv)
    assert written_2 == out_csv
    assert out_csv.read_bytes() == bytes_1

    reloaded = kadi.read_csv(out_csv)
    assert len(reloaded) == 4
    assert reloaded["crop_code"].astype(str).str.zfill(4).tolist() == [
        "0112",
        "0113",
        "0114",
        "0112",
    ]
    assert reloaded["mass_kg"].tolist() == [100.0, 50.0, 150.0, 100.0]

    # 5. Raw DataFrame must never be mutated (CC-13) and legacy package stays absent.
    pd.testing.assert_frame_equal(raw_df, raw_snapshot)
    assert "kadi.kidas" not in sys.modules


@pytest.mark.use_case("UC-1")
@pytest.mark.requirement("FR-IO-10")
@pytest.mark.requirement("FR-IO-11")
@pytest.mark.requirement("FR-IO-12")
@pytest.mark.requirement("FR-IO-13")
@pytest.mark.requirement("FR-IO-14")
@pytest.mark.requirement("FR-IO-15")
@pytest.mark.requirement("FR-DA-11")
@pytest.mark.requirement("FR-DA-26")
@pytest.mark.requirement("FR-DA-30")
@pytest.mark.requirement("FR-DA-31")
@pytest.mark.requirement("FR-X-03")
@pytest.mark.requirement("CC-13")
def test_uc1_excel_multisheet_auto_header_merged_cells_and_export(
    tmp_path: Path,
) -> None:
    """UC-1 alternatives A1 & A2: multi-sheet Excel, per-sheet header, merged cells, export."""
    xlsx_path = tmp_path / "survey_multisheet.xlsx"
    wb = openpyxl.Workbook()

    meta_ws = wb.active
    assert meta_ws is not None
    meta_ws.title = "Notes"
    meta_ws.append(["Key", "Value"])
    meta_ws.append(["Source", "Field Survey"])

    prices_ws = wb.create_sheet("Prices")
    # Preamble rows above the true header (tests FR-IO-13 independent header detection).
    prices_ws.append(["Quarterly Market Survey"])
    prices_ws.append(["Region: Benin"])
    prices_ws.append(["Market", "Crop", "Date", "Quantity (sac_100kg)", "Price XOF"])
    prices_ws.append(["Cotonou", "Maize", "2026-02-01", 2, 240.0])
    prices_ws.append([None, "Rice", "2026-02-01", 1, 410.0])
    prices_ws.append(["Parakou", "Maize", "2026-02-02", 3, None])
    # Merge only the Market cell across rows 4-5 (tests FR-IO-14 targeted fill).
    prices_ws.merge_cells("A4:A5")
    wb.save(xlsx_path)

    assert list_sheets(xlsx_path) == ("Notes", "Prices")

    by_name = read_excel(
        xlsx_path,
        sheet="Prices",
        header="auto",
        fill_merged_cols=["Market"],
    )
    by_index = read_excel(
        xlsx_path,
        sheet=1,
        header="auto",
        fill_merged_cols=["Market"],
    )
    pd.testing.assert_frame_equal(by_name, by_index)
    raw_snapshot = by_name.copy(deep=True)

    # Merged Market cell propagated; unrelated missing Price XOF preserved as NaN.
    assert by_name["Market"].tolist() == ["Cotonou", "Cotonou", "Parakou"]
    assert pd.isna(by_name["Price XOF"].iloc[2])

    cleaned, rep = clean(
        by_name,
        deduplicate=True,
        impute_strategy="median",
        impute_columns=["Price XOF"],
        date_columns=["Date"],
        text_columns=["Crop"],
    )
    assert rep.values_imputed == 1
    normalized = snake_case_columns(cleaned)
    normalized = convert_units(
        normalized,
        column="quantity_sac_100kg",
        from_unit="sac_100kg",
        to_unit="kg",
        output_column="mass_kg",
    )
    normalized = to_crop_code(
        normalized,
        column="crop",
        output_column="crop_code",
        mapping=_TEST_CROP_FIXTURE,
    )

    ok, vrep = validate(
        normalized,
        schema={
            "market": "str",
            "crop_code": "str",
            "date": "datetime",
            "mass_kg": "float",
            "price_xof": "float",
        },
        ranges={"mass_kg": (0.0, None), "price_xof": (0.0, None)},
        unique_subset=["market", "crop_code", "date"],
    )
    assert ok is True
    assert vrep.ok is True

    # Export to named Excel sheet (FR-IO-15) and reload (naive date for Excel storage).
    export_df = normalized.copy()
    export_df["date"] = export_df["date"].dt.strftime("%Y-%m-%d")
    out_xlsx = tmp_path / "survey_clean.xlsx"
    written = write_excel(export_df, out_xlsx, sheet="CleanPrices")
    assert written == out_xlsx
    assert list_sheets(out_xlsx) == ("CleanPrices",)
    reloaded = read_excel(out_xlsx, sheet="CleanPrices")
    assert reloaded["mass_kg"].tolist() == [200.0, 100.0, 300.0]
    pd.testing.assert_frame_equal(by_name, raw_snapshot)


@pytest.mark.use_case("UC-1")
@pytest.mark.requirement("FR-DA-20")
@pytest.mark.requirement("FR-DA-21")
@pytest.mark.requirement("FR-DA-23")
@pytest.mark.requirement("FR-DA-26")
@pytest.mark.requirement("FR-IO-50")
@pytest.mark.requirement("CC-03")
def test_uc1_negative_validation_reports_failures_without_blocking_export(
    tmp_path: Path,
) -> None:
    """UC-1 alternative A3: ok=False produces an explicit report while export stays actor-driven."""
    df = pd.DataFrame(
        {
            "market": ["Cotonou", "Cotonou"],
            "crop": ["maize", "maize"],
            "date": ["2026-01-10", "2026-01-10"],
            "price_xof": [250.0, -50.0],
        }
    )
    snapshot = df.copy(deep=True)

    ok, report = validate(
        df,
        schema={"market": "str", "crop": "str", "date": "str", "price_xof": "float"},
        ranges={"price_xof": (0.0, 5000.0)},
        unique_subset=["market", "crop", "date"],
        compute_score=True,
    )
    assert ok is False
    assert report.ok is False
    by_name = {chk.name: chk for chk in report.checks}
    assert by_name["ranges"].passed is False
    assert by_name["ranges"].failing_rows == (1,)
    assert by_name["unique"].passed is False
    assert by_name["unique"].failing_rows == (0, 1)
    assert report.quality_score is not None
    assert report.quality_score.overall < 1.0

    # Actor decides to export anyway despite ok=False (UC-1 A3).
    out_path = write(df, tmp_path / "flagged_export.csv")
    assert isinstance(out_path, Path)
    assert out_path.exists()
    pd.testing.assert_frame_equal(df, snapshot)


@pytest.mark.use_case("UC-1")
@pytest.mark.requirement("FR-IO-05")
@pytest.mark.requirement("FR-IO-06")
@pytest.mark.requirement("FR-DA-20")
@pytest.mark.requirement("FR-DA-32")
@pytest.mark.requirement("FR-DA-34")
@pytest.mark.requirement("CC-03")
def test_uc1_error_paths_cover_uc_e1_a_through_e(tmp_path: Path) -> None:
    """UC-1 error paths: UC-E1-a (missing file), b (encoding), c (schema), d (unit), e (crop)."""
    # UC-E1-a: missing CSV raises SourceUnavailableError naming path.
    missing = tmp_path / "missing_survey.csv"
    with pytest.raises(SourceUnavailableError, match="missing_survey.csv"):
        read_csv(missing)

    # UC-E1-b: invalid encoding raises ValidationError naming encoding argument.
    sample_csv = tmp_path / "sample.csv"
    sample_csv.write_text("crop,price\nmaize,250\n", encoding="utf-8")
    with pytest.raises(ValidationError) as exc_enc:
        read_csv(sample_csv, encoding="definitely_unknown_encoding_xyz")
    assert exc_enc.value.argument == "encoding"

    # UC-E1-c: missing mandatory business column fails schema validation explicitly.
    df = pd.DataFrame({"crop": ["maize"], "price": [250.0]})
    ok, report = validate(
        df,
        schema={"crop": "str", "market": "str", "date": "str", "price": "float"},
    )
    assert ok is False
    schema_check = report.checks[0]
    assert schema_check.passed is False
    assert any("market" in msg for msg in schema_check.messages)

    # UC-E1-d: unknown mass unit raises ValidationError listing accepted units.
    df_units = pd.DataFrame({"qty": [2.0]})
    with pytest.raises(ValidationError) as exc_unit:
        convert_units(df_units, column="qty", from_unit="unknown_crate", to_unit="kg")
    assert "kg" in str(exc_unit.value)

    # UC-E1-e: unknown crop raises ValidationError without silent conversion (CC-15 redaction).
    df_crop = pd.DataFrame({"crop": ["maize", "mystery_grain"]})
    with pytest.raises(ValidationError, match="Unknown crop value"):
        to_crop_code(df_crop, column="crop", mapping=_TEST_CROP_FIXTURE)


@pytest.mark.use_case("UC-1")
@pytest.mark.requirement("FR-IO-01")
@pytest.mark.requirement("FR-DA-01")
@pytest.mark.requirement("FR-DA-03")
@pytest.mark.requirement("FR-DA-05")
@pytest.mark.requirement("FR-DA-11")
@pytest.mark.requirement("FR-DA-20")
@pytest.mark.requirement("FR-DA-21")
@pytest.mark.requirement("FR-DA-23")
@pytest.mark.requirement("FR-DA-26")
@pytest.mark.requirement("FR-DA-30")
@pytest.mark.requirement("FR-X-03")
@pytest.mark.requirement("FR-X-06")
@pytest.mark.requirement("CC-13")
def test_uc1_frozen_reference_dataset_matches_independent_oracle_readonly() -> None:
    """Verify v2 UC-1 pipeline against frozen price_survey_dirty.csv and independent oracle."""
    assert _FROZEN_UC1_CSV.is_file()
    assert _FROZEN_UC1_ORACLE.is_file()

    csv_sha_before = _sha256(_FROZEN_UC1_CSV)
    oracle_sha_before = _sha256(_FROZEN_UC1_ORACLE)
    oracle = json.loads(_FROZEN_UC1_ORACLE.read_text(encoding="utf-8"))
    expected = oracle["independent_values"]

    raw_df = read_csv(_FROZEN_UC1_CSV)
    raw_snapshot = raw_df.copy(deep=True)
    assert raw_df.shape == (expected["raw_rows"], 172)

    cleaned_df, clean_report = clean(
        raw_df,
        deduplicate=True,
        impute_strategy="median",
        impute_columns=["c_maize"],
        outlier_method="iqr",
        outlier_columns=["c_maize"],
        outlier_threshold=1.5,
    )

    # Exact verification against independent oracle invariants.
    assert clean_report.input_rows == expected["raw_rows"]
    assert clean_report.duplicates_removed == expected["duplicates_removed"]
    assert clean_report.outliers_removed == expected["outliers_removed"]
    assert clean_report.output_rows == expected["rows_after_cleaning"]
    assert len(cleaned_df) == expected["rows_after_cleaning"]
    assert (
        int(cleaned_df["c_maize"].isna().sum())
        == expected["c_maize_nulls_after_cleaning"]
    )
    iqr_bounds = expected["iqr_bounds_c_maize"]
    assert float(cleaned_df["c_maize"].min()) >= iqr_bounds["low"]
    assert float(cleaned_df["c_maize"].max()) <= iqr_bounds["high"]

    normalized_df = snake_case_columns(cleaned_df)
    assert all(col == col.lower() and " " not in col for col in normalized_df.columns)

    ok, validation_report = validate(
        normalized_df,
        schema={
            "iso3": "str",
            "mkt_name": "str",
            "price_date": "str",
            "c_maize": "float",
        },
        ranges={"c_maize": (0.0, None)},
        unique_subset=["mkt_name", "price_date"],
        compute_score=True,
    )
    by_name = {chk.name: chk for chk in validation_report.checks}
    assert by_name["schema"].passed is True
    assert by_name["ranges"].passed is True
    assert by_name["unique"].passed is False
    assert (
        len(by_name["unique"].failing_rows) == expected["duplicate_key_rows_mkt_date"]
    )
    assert ok is False

    # Reproducibility check (FR-X-06): identical rerun yields identical frame.
    cleaned_rerun, report_rerun = clean(
        raw_df,
        deduplicate=True,
        impute_strategy="median",
        impute_columns=["c_maize"],
        outlier_method="iqr",
        outlier_columns=["c_maize"],
        outlier_threshold=1.5,
    )
    assert report_rerun == clean_report
    pd.testing.assert_frame_equal(cleaned_df, cleaned_rerun)

    # Non-mutation of loaded DataFrame and strict immutability of frozen reference files.
    pd.testing.assert_frame_equal(raw_df, raw_snapshot)
    assert _sha256(_FROZEN_UC1_CSV) == csv_sha_before
    assert _sha256(_FROZEN_UC1_ORACLE) == oracle_sha_before
