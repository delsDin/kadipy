"""Offline v2.0.0 end-to-end validation suite for UC-10 (pre-ingestion file quality).

Covers streaming CSV metadata inspection (FR-IO-51), accessibility check via ping
(FR-IO-52), weighted quality scoring (40/35/25, FR-DA-25), schema/coordinate/uniqueness/
reference validation with swapped-coordinate detection (A2), inaccessible source
short-circuit (A1), error paths UC-E10-a and UC-E10-b, empty DataFrame contract,
and handoff from UC-10 diagnostics to UC-1 / Pipeline execution.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import pytest

import kadi.io
from kadi.errors import DataError, ValidationError
from kadi.io import info, ping, read_csv, read_json
from kadi.processing import Pipeline, PipelineStep, drop_duplicates, score, validate


@pytest.mark.use_case("UC-10")
@pytest.mark.requirement("FR-IO-51")
@pytest.mark.requirement("FR-IO-52")
@pytest.mark.requirement("FR-DA-02")
@pytest.mark.requirement("FR-DA-20")
@pytest.mark.requirement("FR-DA-22")
@pytest.mark.requirement("FR-DA-23")
@pytest.mark.requirement("FR-DA-25")
@pytest.mark.requirement("FR-DA-26")
@pytest.mark.requirement("CC-02")
@pytest.mark.requirement("CC-03")
@pytest.mark.requirement("CC-13")
def test_uc10_streaming_info_ping_read_score_and_validate_anomalies(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """UC-10 main scenario & A2: streaming CSV info, ping, weighted score, swapped coords, dupes."""
    csv_path = tmp_path / "incoming_survey.csv"
    csv_path.write_text(
        "market,crop,date,price_xof,lat,lon\n"
        "Cotonou,maize,2026-01-10,250.0,6.37,2.43\n"
        "Cotonou,maize,2026-01-10,250.0,6.37,2.43\n"
        "Parakou,rice,2026-01-11,420.0,2.63,9.34\n"
        "Bohicon,unknown,2026-01-12,-10.0,7.18,2.07\n"
        "Natitingou,maize,2026-01-13,310.0,10.30,1.38\n",
        encoding="utf-8",
    )

    # 1. Verify FR-IO-51 streaming contract: info() must not load CSV via pandas.read_csv.
    def _forbid_pandas_read_csv(*args: object, **kwargs: object) -> pd.DataFrame:
        raise AssertionError("info() must stream CSV without calling pandas.read_csv")

    with monkeypatch.context() as ctx:
        ctx.setattr(pd, "read_csv", _forbid_pandas_read_csv)
        meta = info(csv_path)

    assert meta.format == "csv"
    assert meta.n_rows == 5
    assert meta.n_cols == 6
    assert meta.size_bytes is not None and meta.size_bytes > 0
    assert meta.columns == ("market", "crop", "date", "price_xof", "lat", "lon")

    # 2. Accessibility check before reading (FR-IO-52).
    assert ping(csv_path) is True
    df = read_csv(csv_path)
    snapshot = df.copy(deep=True)

    # 3. Duplicate count (FR-DA-02) and standalone weighted quality score (FR-DA-25: 40/35/25).
    _, dup_count = drop_duplicates(df)
    assert dup_count == 1

    standalone = score(df)
    expected_completeness = 1.0
    expected_consistency = 0.80
    expected_accuracy = 1.0
    assert standalone.completeness == pytest.approx(expected_completeness)
    assert standalone.consistency == pytest.approx(expected_consistency)
    assert standalone.accuracy == pytest.approx(expected_accuracy)
    assert standalone.overall == pytest.approx(
        0.40 * expected_completeness
        + 0.35 * expected_consistency
        + 0.25 * expected_accuracy
    )

    # 4. Aggregated validation with swapped coordinates (A2), composite uniqueness, ranges, refs.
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
    assert report.ok is False

    checks = {chk.name: chk for chk in report.checks}
    assert checks["schema"].passed is True
    assert checks["ranges"].failing_rows == (3,)
    assert checks["coordinates"].failing_rows == (2,)
    assert any("swapped" in msg.lower() for msg in checks["coordinates"].messages)
    assert checks["unique"].failing_rows == (0, 1)
    assert checks["reference"].failing_rows == (3,)

    assert report.quality_score is not None
    # consistency union = {0, 1, 3} -> 1 - 3/5 = 0.40
    # accuracy union = {2, 3} -> 1 - 2/5 = 0.60
    assert report.quality_score.completeness == pytest.approx(1.0)
    assert report.quality_score.consistency == pytest.approx(0.40)
    assert report.quality_score.accuracy == pytest.approx(0.60)
    assert report.quality_score.overall == pytest.approx(
        0.40 * 1.0 + 0.35 * 0.40 + 0.25 * 0.60
    )

    # 5. Also verify fractional completeness on JSON with native null values (FR-DA-25).
    json_path = tmp_path / "partial_nulls.json"
    json_path.write_text(
        json.dumps(
            [
                {
                    "market": "Cotonou",
                    "crop": "maize",
                    "price_xof": 250.0,
                    "lat": 6.37,
                    "lon": 2.43,
                },
                {
                    "market": "Natitingou",
                    "crop": "maize",
                    "price_xof": None,
                    "lat": 10.30,
                    "lon": 1.38,
                },
            ]
        ),
        encoding="utf-8",
    )
    json_df = read_json(json_path)
    json_score = score(json_df)
    # 2 rows x 5 cols = 10 cells, 1 null -> completeness = 9/10 = 0.90
    assert json_score.completeness == pytest.approx(0.90)
    assert json_score.overall == pytest.approx(0.40 * 0.90 + 0.35 * 1.0 + 0.25 * 1.0)

    # Report serializes cleanly to JSON for automated quality gating.
    serialized = report.to_dict()
    assert json.loads(json.dumps(serialized)) == serialized

    # Zero mutation of loaded DataFrame (CC-13) and no legacy kidas import.
    pd.testing.assert_frame_equal(df, snapshot)
    assert "kadi.kidas" not in sys.modules


@pytest.mark.use_case("UC-10")
@pytest.mark.requirement("FR-IO-52")
@pytest.mark.requirement("CC-03")
def test_uc10_inaccessible_source_returns_ping_false_and_skips_read(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """UC-10 alternative A1: ping returns False without raising and actor skips read."""
    missing = tmp_path / "unavailable_survey.csv"
    read_invocations = 0
    real_read_csv = kadi.io.read_csv

    def _spy_read_csv(*args: object, **kwargs: object) -> pd.DataFrame:
        nonlocal read_invocations
        read_invocations += 1
        return real_read_csv(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr("kadi.io.read_csv", _spy_read_csv)

    accessible = ping(missing)
    assert accessible is False
    if accessible:
        kadi.io.read_csv(missing)
    assert read_invocations == 0


@pytest.mark.use_case("UC-10")
@pytest.mark.requirement("FR-IO-23")
@pytest.mark.requirement("FR-IO-50")
@pytest.mark.requirement("FR-IO-51")
@pytest.mark.requirement("CC-03")
def test_uc10_error_paths_unknown_extension_and_non_tabular_json(
    tmp_path: Path,
) -> None:
    """UC-10 error paths: UC-E10-a (unknown extension for info) and UC-E10-b (non-tabular JSON)."""
    # UC-E10-a: info() on unsupported extension raises ValidationError.
    unknown_ext = tmp_path / "mystery.xyz"
    unknown_ext.write_text("col1,col2\n1,2\n", encoding="utf-8")
    with pytest.raises(ValidationError):
        info(unknown_ext)

    # UC-E10-b: JSON file whose root is neither list nor object raises ValidationError.
    scalar_json = tmp_path / "scalar.json"
    scalar_json.write_text('"not_a_table"', encoding="utf-8")
    with pytest.raises(ValidationError):
        read_json(scalar_json)


@pytest.mark.use_case("UC-10")
@pytest.mark.requirement("FR-DA-20")
@pytest.mark.requirement("FR-DA-25")
@pytest.mark.requirement("FR-DA-26")
@pytest.mark.requirement("CC-02")
def test_uc10_empty_dataframe_quality_score_and_validation_contract() -> None:
    """UC-10 edge case: empty DataFrame follows explicit contract without artificial failure."""
    empty_df = pd.DataFrame(
        {
            "market": pd.Series(dtype="object"),
            "crop": pd.Series(dtype="object"),
            "price_xof": pd.Series(dtype="float64"),
            "lat": pd.Series(dtype="float64"),
            "lon": pd.Series(dtype="float64"),
        }
    )
    with pytest.raises(DataError, match="empty DataFrame"):
        score(empty_df)

    ok, report = validate(
        empty_df,
        schema={
            "market": "str",
            "crop": "str",
            "price_xof": "float",
            "lat": "float",
            "lon": "float",
        },
        ranges={"price_xof": (0.0, 10000.0)},
        coordinates=("lat", "lon"),
        unique_subset=["market", "crop"],
        compute_score=True,
    )
    assert ok is True
    assert report.quality_score is None


@pytest.mark.use_case("UC-10")
@pytest.mark.requirement("FR-IO-51")
@pytest.mark.requirement("FR-IO-52")
@pytest.mark.requirement("FR-DA-20")
@pytest.mark.requirement("FR-DA-25")
@pytest.mark.requirement("FR-DA-26")
@pytest.mark.requirement("FR-DA-41")
def test_uc10_clean_source_passes_quality_gate_and_hands_off_to_pipeline(
    tmp_path: Path,
) -> None:
    """UC-10 -> UC-1/UC-7 handoff: conformant source scores 1.0 and runs cleanly in Pipeline."""
    csv_path = tmp_path / "conformant_survey.csv"
    csv_path.write_text(
        "market,crop,date,price_xof,lat,lon\n"
        "Cotonou,maize,2026-01-10,250.0,6.37,2.43\n"
        "Parakou,rice,2026-01-11,420.0,9.34,2.63\n",
        encoding="utf-8",
    )

    assert ping(csv_path) is True
    meta = info(csv_path)
    assert (meta.format, meta.n_rows, meta.n_cols) == ("csv", 2, 6)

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
        compute_score=True,
    )
    assert ok is True
    assert report.quality_score is not None
    assert report.quality_score.overall == pytest.approx(1.0)

    # Proceed to Pipeline execution and inspect PipelineReport (FR-DA-41).
    pipe = Pipeline(
        steps=[
            PipelineStep("clean", "parse_dates", {"columns": ["date"]}),
            PipelineStep("normalize", "snake_case_columns"),
        ],
        name="uc10_approved_ingest",
    )
    result = pipe.run(csv_path)
    assert result.report.input_rows == 2
    assert result.report.output_rows == 2
    assert result.report.pipeline_version == "2.0.0"
    assert len(result.report.steps) == 2
    assert all(step.status == "succeeded" for step in result.report.steps)
