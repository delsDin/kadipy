"""Offline v2.0.0 end-to-end validation suite for UC-7 (reproducible pipeline & cache).

Covers Pipeline.to_dict()/from_dict() round-trip equivalence, cold/warm/invalidated
SQLite cache via CacheStorePipelineAdapter (ADR-0008), deterministic clock TTL,
schema validation errors, simulated HTTPS source with real HttpClient (CC-08, CC-09,
CC-10, CC-15, FR-IO-43), error policies (UC-E7-a..d), multi-sheet Excel isolation,
and corrupted cache recovery without pickle.
"""

from __future__ import annotations

import contextlib
import json
import logging
import sqlite3
import sys
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

import kadi.io
from kadi._http import HttpClient, HttpResponse, JsonValue
from kadi.cache import CacheStore, CacheStorePipelineAdapter
from kadi.config import load as load_settings
from kadi.errors import ConfigurationError, SourceUnavailableError, ValidationError
from kadi.processing import Pipeline, PipelineStep


class _StubTransport:
    """Deterministic injectable HttpTransport for offline HTTPS pipeline tests."""

    def __init__(self, responses: list[HttpResponse | Exception]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, object]] = []

    def send(
        self,
        method: str,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        json_body: JsonValue = None,
        timeout_s: float,
        allow_redirects: bool = False,
    ) -> HttpResponse:
        self.calls.append(
            {
                "method": method,
                "url": url,
                "params": params,
                "headers": dict(headers) if headers is not None else None,
                "json_body": json_body,
                "timeout_s": timeout_s,
                "allow_redirects": allow_redirects,
            }
        )
        outcome = self._responses.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.mark.use_case("UC-7")
@pytest.mark.requirement("FR-DA-40")
@pytest.mark.requirement("FR-DA-41")
@pytest.mark.requirement("FR-DA-42")
@pytest.mark.requirement("FR-DA-44")
@pytest.mark.requirement("FR-X-06")
@pytest.mark.requirement("CC-14")
def test_uc7_pipeline_roundtrip_serialization_cache_hit_invalidation_and_ttl(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """UC-7 main scenario & A1: to_dict/from_dict round-trip, cache hit, invalidation, TTL."""
    csv_path = tmp_path / "harvest_v2.csv"
    csv_path.write_text(
        "Crop Name,Weight G,Price EUR\n"
        "  Maize ,1000,2.0\n"
        "  Maize ,1000,2.0\n"
        "Rice,500,1.5\n",
        encoding="utf-8",
    )

    original_pipe = Pipeline(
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
        name="uc7_reproducible_harvest",
    )

    # 1. Serialize to versioned JSON config and reconstruct via Pipeline.from_dict().
    serialized_cfg = original_pipe.to_dict()
    assert set(serialized_cfg.keys()) == {"schema_version", "name", "steps"}
    assert serialized_cfg["schema_version"] == "2.0.0"
    assert serialized_cfg["name"] == "uc7_reproducible_harvest"

    cfg_file = tmp_path / "pipeline_config.json"
    cfg_file.write_text(json.dumps(serialized_cfg, sort_keys=True), encoding="utf-8")
    rebuilt_pipe = Pipeline.from_dict(json.loads(cfg_file.read_text(encoding="utf-8")))
    assert rebuilt_pipe == original_pipe
    assert rebuilt_pipe.to_dict() == serialized_cfg

    db_path = tmp_path / "shared_cache.db"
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

        # 2. Cold execution with original pipeline -> cache miss, reads CSV once.
        res_original = original_pipe.run(csv_path, cache=adapter, cache_ttl_s=300.0)
        assert res_original.report.cache_hit is False
        assert res_original.report.input_rows == 3
        assert res_original.report.output_rows == 2
        assert res_original.report.validation_ok is True
        assert read_calls == 1

        # 3. Reconstructed pipeline hits the exact same cache entry (no reread).
        res_rebuilt_hit = rebuilt_pipe.run(csv_path, cache=adapter, cache_ttl_s=300.0)
        assert res_rebuilt_hit.report.cache_hit is True
        assert res_rebuilt_hit.report.fingerprint == res_original.report.fingerprint
        assert res_rebuilt_hit.report.validation_ok is True
        assert len(res_rebuilt_hit.report.steps) == 5
        assert read_calls == 1
        pd.testing.assert_frame_equal(res_rebuilt_hit.data, res_original.data)

        # 4. Also verify uncached reconstructed execution yields identical data & fingerprint.
        res_rebuilt_uncached = rebuilt_pipe.run(csv_path)
        assert res_rebuilt_uncached.report.cache_hit is False
        assert (
            res_rebuilt_uncached.report.fingerprint == res_original.report.fingerprint
        )
        assert res_rebuilt_uncached.report.validation_ok is True
        assert read_calls == 2
        pd.testing.assert_frame_equal(res_rebuilt_uncached.data, res_original.data)

        # 5. Modify source file content -> SHA-256 digest changes -> cache miss & recompute.
        csv_path.write_text(
            "Crop Name,Weight G,Price EUR\n  Maize ,2000,4.0\nRice,500,1.5\n",
            encoding="utf-8",
        )
        res_modified = rebuilt_pipe.run(csv_path, cache=adapter, cache_ttl_s=300.0)
        assert res_modified.report.cache_hit is False
        assert res_modified.report.fingerprint != res_original.report.fingerprint
        assert res_modified.data["weight_kg"].tolist() == [2.0, 0.5]
        assert read_calls == 3

        # 6. Deterministic clock past TTL -> cache miss & recompute.
        now[0] = now[0] + timedelta(seconds=301)
        res_expired = rebuilt_pipe.run(csv_path, cache=adapter, cache_ttl_s=300.0)
        assert res_expired.report.cache_hit is False
        assert read_calls == 4

    assert "kadi.kidas" not in sys.modules


@pytest.mark.use_case("UC-7")
@pytest.mark.requirement("FR-DA-42")
@pytest.mark.requirement("CC-03")
@pytest.mark.requirement("CC-15")
def test_uc7_config_rejects_bad_schema_unknown_keys_non_json_and_secret_params() -> (
    None
):
    """UC-7 security & schema validation: reject unknown keys, bad versions, non-JSON, secrets."""
    with pytest.raises(ValidationError, match="Unknown Pipeline config keys"):
        Pipeline.from_dict(
            {
                "schema_version": "2.0.0",
                "name": "bad",
                "steps": [],
                "extra_untrusted": True,
            }
        )

    with pytest.raises(ValidationError, match="schema_version"):
        Pipeline.from_dict({"schema_version": "1.0.0", "name": "old", "steps": []})

    with pytest.raises(ValidationError):
        PipelineStep("clean", "drop_duplicates", {"subset": object()})

    with pytest.raises(ValidationError):
        PipelineStep("normalize", "convert_currency", {"token": "leaked-secret"})


@pytest.mark.use_case("UC-7")
@pytest.mark.requirement("FR-IO-40")
@pytest.mark.requirement("FR-IO-43")
@pytest.mark.requirement("FR-DA-44")
@pytest.mark.requirement("CC-08")
@pytest.mark.requirement("CC-09")
@pytest.mark.requirement("CC-10")
@pytest.mark.requirement("CC-15")
def test_uc7_https_source_auth_header_retries_and_zero_secret_leakage(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """UC-7 alternatives A3/A4 & errors UC-E7-c/d: HTTPS only, Bearer header, retries, redaction."""
    secret_token = "t12-super-secret-bearer-token-98765"
    pipe = Pipeline(
        steps=[
            PipelineStep("normalize", "snake_case_columns"),
            PipelineStep("clean", "drop_duplicates"),
        ],
        name="uc7_https_survey",
    )

    # 1. UC-E7-c (CC-08): plain HTTP source is refused before any transport send.
    blocked_transport = _StubTransport([])
    blocked_client = HttpClient(
        load_settings(env={}),
        transport=blocked_transport,
        sleep=lambda _: None,
    )
    with pytest.raises(ConfigurationError, match="HTTPS"):
        pipe.run(
            "http://api.example.org/v1/prices",
            client=blocked_client,
            token=secret_token,
        )
    assert blocked_transport.calls == []

    # 2. A3/A4: HTTPS source succeeds with Bearer header, explicit timeout, and shared cache.
    payload_bytes = json.dumps(
        {
            "data": [
                {"Crop": "maize", "Price": 250.0},
                {"Crop": "maize", "Price": 250.0},
                {"Crop": "rice", "Price": 410.0},
            ]
        }
    ).encode("utf-8")
    ok_resp = HttpResponse(
        status_code=200,
        url="https://api.example.org/v1/prices",
        headers={"Content-Type": "application/json"},
        content=payload_bytes,
        content_type="application/json",
    )
    ok_transport = _StubTransport([ok_resp])
    settings = load_settings(env={})
    ok_client = HttpClient(settings, transport=ok_transport, sleep=lambda _: None)

    db_path = tmp_path / "https_cache.db"
    caplog.set_level(logging.DEBUG, logger="kadi")

    with CacheStore(db_path) as store:
        adapter = CacheStorePipelineAdapter(store)
        res1 = pipe.run(
            "https://api.example.org/v1/prices",
            client=ok_client,
            token=secret_token,
            source_digest="release-2026-06",
            cache=adapter,
        )
        assert res1.report.cache_hit is False
        assert res1.report.output_rows == 2
        assert len(ok_transport.calls) == 1
        sent_headers = ok_transport.calls[0]["headers"]
        assert isinstance(sent_headers, dict)
        assert sent_headers.get("Authorization") == f"Bearer {secret_token}"
        assert isinstance(ok_transport.calls[0]["timeout_s"], float)
        assert ok_transport.calls[0]["timeout_s"] > 0

        # Warm hit avoids any second HTTP request.
        res2 = pipe.run(
            "https://api.example.org/v1/prices",
            client=ok_client,
            token=secret_token,
            source_digest="release-2026-06",
            cache=adapter,
        )
        assert res2.report.cache_hit is True
        assert len(ok_transport.calls) == 1
        pd.testing.assert_frame_equal(res2.data, res1.data)

    # CC-15: secret token must never appear in config, report, repr, logs, or SQLite DB.
    assert secret_token not in json.dumps(pipe.to_dict())
    assert secret_token not in json.dumps(res1.report.to_dict())
    assert secret_token not in res1.report.fingerprint
    assert secret_token not in repr(pipe)
    assert secret_token not in caplog.text
    with contextlib.closing(sqlite3.connect(db_path)) as conn:
        rows = conn.execute("SELECT * FROM kadi_cache_entries").fetchall()
    assert len(rows) > 0
    for row in rows:
        for cell in row:
            if isinstance(cell, (bytes, bytearray, memoryview)):
                assert secret_token.encode("utf-8") not in bytes(cell)
            else:
                assert secret_token not in str(cell)

    # 3. UC-E7-d (CC-10): bounded retries on HTTP 503 end in SourceUnavailableError without token leak.
    retry_responses = [
        HttpResponse(
            status_code=503,
            url="https://api.example.org/v1/prices",
            headers={"Content-Type": "application/json"},
            content=b'{"error": "unavailable"}',
            content_type="application/json",
        )
        for _ in range(10)
    ]
    retry_transport = _StubTransport(retry_responses)
    retry_client = HttpClient(settings, transport=retry_transport, sleep=lambda _: None)

    with pytest.raises(SourceUnavailableError) as exc_info:
        pipe.run(
            "https://api.example.org/v1/prices",
            client=retry_client,
            token=secret_token,
        )
    assert len(retry_transport.calls) == 1 + settings.http_max_retries
    assert secret_token not in str(exc_info.value)
    assert secret_token not in caplog.text


@pytest.mark.use_case("UC-7")
@pytest.mark.requirement("FR-DA-43")
@pytest.mark.requirement("FR-IO-50")
@pytest.mark.requirement("CC-03")
def test_uc7_error_policies_stop_vs_continue_and_unknown_extension(
    tmp_path: Path,
) -> None:
    """UC-7 errors UC-E7-a (stop on error), UC-E7-b (unknown extension), and A2 (continue)."""
    csv_path = tmp_path / "prices.csv"
    csv_path.write_text("crop,price\nmaize,250\nrice,-15\n", encoding="utf-8")

    # UC-E7-a: default on_error='raise' stops the pipeline with typed error.
    stop_pipe = Pipeline(
        steps=[
            PipelineStep(
                "normalize",
                "convert_units",
                {"column": "price", "from_unit": "unknown_unit", "to_unit": "kg"},
            ),
            PipelineStep("clean", "drop_duplicates"),
        ]
    )
    with pytest.raises(ValidationError):
        stop_pipe.run(csv_path)

    # A2: on_error='continue' logs step failure in StepReport and proceeds.
    tolerant_pipe = Pipeline(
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
    res = tolerant_pipe.run(csv_path)
    assert res.report.validation_ok is False
    assert res.report.steps[0].status == "failed"
    assert res.report.steps[1].status == "succeeded"
    assert "price_xof" in res.data.columns

    # UC-E7-b: unknown file extension raises ValidationError.
    bad_file = tmp_path / "prices.parquet"
    bad_file.write_bytes(b"PAR1")
    with pytest.raises(ValidationError):
        tolerant_pipe.run(bad_file)


@pytest.mark.use_case("UC-7")
@pytest.mark.requirement("FR-DA-44")
@pytest.mark.requirement("CC-05")
@pytest.mark.requirement("CC-13")
def test_uc7_multisheet_excel_isolation_corrupted_cache_and_non_mutation(
    tmp_path: Path,
) -> None:
    """UC-7: distinct Excel sheets never collide; corrupted cache recovers; DataFrame unmutated."""
    xlsx_path = tmp_path / "regional_markets.xlsx"
    with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
        pd.DataFrame({"Market": ["Parakou"], "Price": [210.0]}).to_excel(
            writer, sheet_name="North", index=False
        )
        pd.DataFrame({"Market": ["Cotonou"], "Price": [310.0]}).to_excel(
            writer, sheet_name="South", index=False
        )

    pipe = Pipeline(steps=[PipelineStep("normalize", "snake_case_columns")])
    db_path = tmp_path / "excel_uc7.db"

    with CacheStore(db_path) as store:
        adapter = CacheStorePipelineAdapter(store)
        res_north = pipe.run(xlsx_path, read_params={"sheet": "North"}, cache=adapter)
        res_south = pipe.run(xlsx_path, read_params={"sheet": "South"}, cache=adapter)
        assert res_north.report.fingerprint != res_south.report.fingerprint
        assert res_north.data["market"].tolist() == ["Parakou"]
        assert res_south.data["market"].tolist() == ["Cotonou"]

        # Corrupt stored payload blob and verify clean recovery as cache miss (no pickle).
        with contextlib.closing(sqlite3.connect(db_path)) as conn:
            with conn:
                conn.execute(
                    "UPDATE kadi_cache_entries SET payload_blob = ? WHERE cache_key LIKE 'data:%'",
                    (sqlite3.Binary(b"\x80\x04\x95corrupt-not-pickle"),),
                )

        res_recovered = pipe.run(
            xlsx_path, read_params={"sheet": "North"}, cache=adapter
        )
        assert res_recovered.report.cache_hit is False
        pd.testing.assert_frame_equal(res_recovered.data, res_north.data)

    # In-memory DataFrame input must not be mutated (CC-13).
    df_in = pd.DataFrame({"Market Name": ["Cotonou"], "Price": [250.0]})
    df_snapshot = df_in.copy(deep=True)
    res_mem = pipe.run(df_in)
    assert list(res_mem.data.columns) == ["market_name", "price"]
    pd.testing.assert_frame_equal(df_in, df_snapshot)
