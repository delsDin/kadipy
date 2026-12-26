"""Offline end-to-end integration tests for UC-7 (kadi.io + kadi.processing.Pipeline + CacheStore)."""

from __future__ import annotations

import contextlib
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

import kadi.io
from kadi.cache import CacheStore, CacheStorePipelineAdapter
from kadi.processing import Pipeline, PipelineStep


@pytest.mark.use_case("UC-7")
@pytest.mark.requirement("FR-DA-40")
@pytest.mark.requirement("FR-DA-41")
@pytest.mark.requirement("FR-DA-44")
@pytest.mark.requirement("CC-05")
def test_uc7_csv_pipeline_cache_hit_skips_recompute_and_invalidates_on_content_change(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """UC-7: CSV ingestion + cleaning + validation + normalization with SQLite cache hit & invalidation."""
    csv_path = tmp_path / "harvest.csv"
    csv_path.write_text(
        "Crop Name,Weight G,Price EUR\n"
        "  Maize ,1000,2.0\n"
        "  Maize ,1000,2.0\n"
        "Rice,500,1.5\n",
        encoding="utf-8",
    )

    pipe = Pipeline(
        steps=[
            PipelineStep("normalize", "snake_case_columns"),
            PipelineStep("clean", "normalize_text", {"columns": ["crop_name"]}),
            PipelineStep("clean", "drop_duplicates"),
            PipelineStep(
                "normalize",
                "convert_units",
                {
                    "column": "weight_g",
                    "from_unit": "g",
                    "to_unit": "kg",
                    "output_column": "weight_kg",
                },
            ),
            PipelineStep(
                "validate",
                "validate",
                {
                    "schema": {"crop_name": "str", "weight_kg": "float"},
                    "ranges": {"weight_kg": (0.1, 10.0)},
                    "unique_subset": ["crop_name"],
                    "compute_score": True,
                },
            ),
        ],
        name="uc7_harvest",
    )

    db_path = tmp_path / "uc7_cache.db"
    now = [datetime(2026, 6, 1, 9, 0, tzinfo=UTC)]
    read_calls = 0
    real_read_csv = kadi.io.read_csv

    def _counting_read_csv(*args: object, **kwargs: object) -> pd.DataFrame:
        nonlocal read_calls
        read_calls += 1
        return real_read_csv(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr("kadi.io.read_csv", _counting_read_csv)

    with CacheStore(db_path, clock=lambda: now[0]) as store:
        adapter = CacheStorePipelineAdapter(store)

        # 1. Cold run -> cache miss, reads CSV once
        res1 = pipe.run(csv_path, cache=adapter, cache_ttl_s=300.0)
        assert res1.report.cache_hit is False
        assert res1.report.validation_ok is True
        assert res1.report.input_rows == 3
        assert res1.report.output_rows == 2
        assert read_calls == 1
        assert list(res1.data["crop_name"]) == ["maize", "rice"]
        assert list(res1.data["weight_kg"]) == [1.0, 0.5]

        # 2. Warm run -> cache hit, kadi.io.read_csv is NOT invoked again
        res2 = pipe.run(csv_path, cache=adapter, cache_ttl_s=300.0)
        assert res2.report.cache_hit is True
        assert res2.report.fingerprint == res1.report.fingerprint
        assert res2.report.validation_ok is True
        assert len(res2.report.steps) == 5
        assert res2.report.steps[4].validation is not None
        assert res2.report.steps[4].validation.quality_score is not None
        assert read_calls == 1
        pd.testing.assert_frame_equal(res2.data, res1.data)

        # 3. Modify file content -> streaming SHA-256 changes -> cache miss & recompute
        csv_path.write_text(
            "Crop Name,Weight G,Price EUR\n  Maize ,2000,4.0\nRice,500,1.5\n",
            encoding="utf-8",
        )
        res3 = pipe.run(csv_path, cache=adapter, cache_ttl_s=300.0)
        assert res3.report.cache_hit is False
        assert res3.report.fingerprint != res1.report.fingerprint
        assert read_calls == 2
        assert list(res3.data["weight_kg"]) == [2.0, 0.5]

        # 4. TTL expiration -> cache miss & recompute
        now[0] = now[0] + timedelta(seconds=301)
        res4 = pipe.run(csv_path, cache=adapter, cache_ttl_s=300.0)
        assert res4.report.cache_hit is False
        assert read_calls == 3


@pytest.mark.use_case("UC-7")
@pytest.mark.requirement("FR-DA-44")
@pytest.mark.requirement("CC-05")
def test_uc7_multisheet_excel_does_not_collide_in_cache(tmp_path: Path) -> None:
    """UC-7: distinct Excel sheets in the same workbook produce distinct cache keys."""
    xlsx_path = tmp_path / "markets.xlsx"
    df_north = pd.DataFrame({"Market": ["Parakou"], "Price": [210.0]})
    df_south = pd.DataFrame({"Market": ["Cotonou"], "Price": [310.0]})

    with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
        df_north.to_excel(writer, sheet_name="North", index=False)
        df_south.to_excel(writer, sheet_name="South", index=False)

    pipe = Pipeline(steps=[PipelineStep("normalize", "snake_case_columns")])

    with CacheStore(tmp_path / "excel_cache.db") as store:
        adapter = CacheStorePipelineAdapter(store)

        res_north = pipe.run(xlsx_path, read_params={"sheet": "North"}, cache=adapter)
        res_south = pipe.run(xlsx_path, read_params={"sheet": "South"}, cache=adapter)
        res_north_hit = pipe.run(
            xlsx_path, read_params={"sheet": "North"}, cache=adapter
        )

        assert res_north.report.cache_hit is False
        assert res_south.report.cache_hit is False
        assert res_north_hit.report.cache_hit is True
        assert res_north.report.fingerprint != res_south.report.fingerprint
        assert res_north.data["market"].tolist() == ["Parakou"]
        assert res_south.data["market"].tolist() == ["Cotonou"]
        assert res_north_hit.data["market"].tolist() == ["Parakou"]


@pytest.mark.use_case("UC-7")
@pytest.mark.requirement("FR-DA-43")
@pytest.mark.requirement("FR-DA-44")
def test_uc7_corrupted_sqlite_cache_recovers_and_on_error_continue_preserves_state(
    tmp_path: Path,
) -> None:
    """UC-7: corrupted SQLite entry recovers cleanly as miss; on_error='continue' preserves DataFrame."""
    csv_path = tmp_path / "partial.csv"
    csv_path.write_text("crop,price\nmaize,250\nrice,-15\n", encoding="utf-8")

    pipe = Pipeline(
        steps=[
            PipelineStep(
                "validate",
                "check_ranges",
                {"bounds": {"price": (0.0, 500.0)}},
                on_error="continue",
            ),
            PipelineStep(
                "normalize",
                "convert_currency",
                {
                    "column": "price",
                    "from_currency": "EUR",
                    "to_currency": "XOF",
                    "rate": 655.957,
                    "output_column": "price_xof",
                },
            ),
        ]
    )

    db_path = tmp_path / "recover.db"
    with CacheStore(db_path) as store:
        adapter = CacheStorePipelineAdapter(store)

        res1 = pipe.run(csv_path, cache=adapter)
        assert res1.report.cache_hit is False
        assert res1.report.validation_ok is False
        assert res1.report.steps[0].status == "failed"
        assert res1.report.steps[1].status == "succeeded"
        assert "price_xof" in res1.data.columns

        # Corrupt SQLite payload blob directly
        with contextlib.closing(sqlite3.connect(db_path)) as conn:
            with conn:
                conn.execute(
                    "UPDATE kadi_cache_entries SET payload_blob = ? WHERE cache_key LIKE 'data:%'",
                    (sqlite3.Binary(b"\x00\xffcorrupt"),),
                )

        # Must recover cleanly as cache miss, recompute, and re-populate cache
        res2 = pipe.run(csv_path, cache=adapter)
        assert res2.report.cache_hit is False
        assert res2.report.validation_ok is False
        pd.testing.assert_frame_equal(res2.data, res1.data)

        # Next call hits the freshly repaired cache
        res3 = pipe.run(csv_path, cache=adapter)
        assert res3.report.cache_hit is True
        assert res3.report.validation_ok is False
        assert res3.report.steps[0].validation is not None
        assert res3.report.steps[0].validation.checks[0].failing_rows == (1,)
