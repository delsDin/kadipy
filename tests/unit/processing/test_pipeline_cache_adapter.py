"""Unit tests for ``kadi.cache.CacheStorePipelineAdapter`` (ADR-0008, T10-C3, CC-02, CC-05)."""

from __future__ import annotations

import ast
import contextlib
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

from kadi.cache import CacheStore, CacheStorePipelineAdapter
from kadi.errors import SourceUnavailableError, ValidationError
from kadi.processing import PipelineCachePort


@pytest.mark.unit
@pytest.mark.requirement("CC-05")
def test_cache_store_pipeline_adapter_roundtrip_ttl_and_schema_version(
    tmp_path: Path,
) -> None:
    """Adapter stores DataFrame + metadata coherently with TTL and schema invalidation."""
    now = [datetime(2026, 6, 1, 12, 0, tzinfo=UTC)]
    db_path = tmp_path / "cache.db"
    df = pd.DataFrame({"crop": ["maize", "rice"], "price_xof": [250.0, 400.0]})
    metadata: dict[str, object] = {
        "pipeline_version": "2.0.0",
        "input_rows": 2,
        "output_rows": 2,
        "steps": [{"name": "clean.drop_duplicates", "status": "succeeded"}],
    }

    with CacheStore(db_path, clock=lambda: now[0]) as store:
        adapter = CacheStorePipelineAdapter(store)
        assert adapter.store is store
        # Structural Protocol compatibility
        port: PipelineCachePort = adapter
        port.set_dataframe(
            "processing.pipeline",
            "fp-1",
            df,
            metadata,
            schema_version="2.0.0",
            source="prices.csv",
            simulated=False,
            fetched_at_utc=now[0],
            ttl_s=60.0,
        )

        # Single SQLite store holds both data: and meta: entries in same namespace
        assert store.stats().total_entries == 2

        hit = port.get_dataframe(
            "processing.pipeline",
            "fp-1",
            expected_schema_version="2.0.0",
        )
        assert hit is not None
        hit_df, hit_meta = hit
        pd.testing.assert_frame_equal(hit_df, df)
        assert hit_meta == metadata

        # Schema version mismatch invalidates both entries cleanly
        assert (
            port.get_dataframe(
                "processing.pipeline",
                "fp-1",
                expected_schema_version="2.1.0",
            )
            is None
        )
        assert store.stats().total_entries == 0

        # Re-insert and verify TTL expiry
        port.set_dataframe(
            "processing.pipeline",
            "fp-2",
            df,
            metadata,
            schema_version="2.0.0",
            source="prices.csv",
            simulated=False,
            fetched_at_utc=now[0],
            ttl_s=30.0,
        )
        now[0] = now[0] + timedelta(seconds=31)
        assert (
            port.get_dataframe(
                "processing.pipeline",
                "fp-2",
                expected_schema_version="2.0.0",
            )
            is None
        )
        assert store.stats().total_entries == 0


@pytest.mark.unit
@pytest.mark.requirement("CC-05")
def test_cache_store_pipeline_adapter_orphan_cleanup_and_namespace_invalidation(
    tmp_path: Path,
) -> None:
    """Deleting one half of a pair or corrupting a payload yields clean miss and purges orphan."""
    ts = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    db_path = tmp_path / "cache.db"
    df = pd.DataFrame({"a": [1, 2]})

    with CacheStore(db_path, clock=lambda: ts) as store:
        adapter = CacheStorePipelineAdapter(store)
        adapter.set_dataframe(
            "processing.pipeline",
            "k-orphan",
            df,
            {"input_rows": 2},
            schema_version="2.0.0",
            source="data.csv",
            simulated=False,
            fetched_at_utc=ts,
            ttl_s=None,
        )
        # Remove only metadata entry -> get_dataframe returns None and cleans up data: orphan
        assert store.delete("processing.pipeline", "meta:k-orphan") is True
        assert (
            adapter.get_dataframe(
                "processing.pipeline",
                "k-orphan",
                expected_schema_version="2.0.0",
            )
            is None
        )
        assert store.stats().total_entries == 0

        # Corrupt data blob directly in SQLite -> clean recovery as miss + cleanup
        adapter.set_dataframe(
            "processing.pipeline",
            "k-corrupt",
            df,
            {"input_rows": 2},
            schema_version="2.0.0",
            source="data.csv",
            simulated=False,
            fetched_at_utc=ts,
            ttl_s=None,
        )
        with contextlib.closing(sqlite3.connect(db_path)) as raw_conn:
            with raw_conn:
                raw_conn.execute(
                    "UPDATE kadi_cache_entries SET payload_blob = ? WHERE cache_key = ?",
                    (sqlite3.Binary(b"\xff\xfeinvalid"), "data:k-corrupt"),
                )
        assert (
            adapter.get_dataframe(
                "processing.pipeline",
                "k-corrupt",
                expected_schema_version="2.0.0",
            )
            is None
        )
        assert store.stats().total_entries == 0

        # invalidate_namespace clears both data: and meta: entries in one call
        adapter.set_dataframe(
            "processing.pipeline",
            "k-ns",
            df,
            {"input_rows": 2},
            schema_version="2.0.0",
            source="data.csv",
            simulated=False,
            fetched_at_utc=ts,
            ttl_s=None,
        )
        assert store.invalidate_namespace("processing.pipeline") == 2
        assert store.stats().total_entries == 0


@pytest.mark.unit
@pytest.mark.requirement("CC-02")
def test_cache_store_pipeline_adapter_validates_inputs_and_rolls_back_on_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Adapter rejects invalid arguments and rolls back metadata if DataFrame write fails."""
    ts = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    with pytest.raises(ValidationError) as exc_store:
        CacheStorePipelineAdapter("not-a-store")  # type: ignore[arg-type]
    assert exc_store.value.argument == "store"

    with CacheStore(tmp_path / "cache.db", clock=lambda: ts) as store:
        adapter = CacheStorePipelineAdapter(store)
        df = pd.DataFrame({"a": [1]})

        with pytest.raises(ValidationError) as exc_df:
            adapter.set_dataframe(
                "processing.pipeline",
                "k",
                "not-a-df",  # type: ignore[arg-type]
                {},
                schema_version="2.0.0",
                source="s",
                simulated=False,
                fetched_at_utc=ts,
                ttl_s=None,
            )
        assert exc_df.value.argument == "df"

        with pytest.raises(ValidationError) as exc_meta_nan:
            adapter.set_dataframe(
                "processing.pipeline",
                "k",
                df,
                {"bad": float("nan")},
                schema_version="2.0.0",
                source="s",
                simulated=False,
                fetched_at_utc=ts,
                ttl_s=None,
            )
        assert exc_meta_nan.value.argument == "metadata"

        with pytest.raises(ValidationError) as exc_sim:
            adapter.set_dataframe(
                "processing.pipeline",
                "k",
                df,
                {},
                schema_version="2.0.0",
                source="s",
                simulated="no",  # type: ignore[arg-type]
                fetched_at_utc=ts,
                ttl_s=None,
            )
        assert exc_sim.value.argument == "simulated"

        with pytest.raises(ValidationError) as exc_dt:
            adapter.set_dataframe(
                "processing.pipeline",
                "k",
                df,
                {},
                schema_version="2.0.0",
                source="s",
                simulated=False,
                fetched_at_utc="2026-06-01",  # type: ignore[arg-type]
                ttl_s=None,
            )
        assert exc_dt.value.argument == "fetched_at_utc"

        with pytest.raises(ValidationError) as exc_meta_type:
            adapter.set_dataframe(
                "processing.pipeline",
                "k",
                df,
                "not-a-dict",  # type: ignore[arg-type]
                schema_version="2.0.0",
                source="s",
                simulated=False,
                fetched_at_utc=ts,
                ttl_s=None,
            )
        assert exc_meta_type.value.argument == "metadata"

        with pytest.raises(ValidationError) as exc_meta_key:
            adapter.set_dataframe(
                "processing.pipeline",
                "k",
                df,
                {1: "bad"},  # type: ignore[dict-item]
                schema_version="2.0.0",
                source="s",
                simulated=False,
                fetched_at_utc=ts,
                ttl_s=None,
            )
        assert exc_meta_key.value.argument == "metadata"

        with pytest.raises(ValidationError) as exc_meta_obj:
            adapter.set_dataframe(
                "processing.pipeline",
                "k",
                df,
                {"bad": object()},
                schema_version="2.0.0",
                source="s",
                simulated=False,
                fetched_at_utc=ts,
                ttl_s=None,
            )
        assert exc_meta_obj.value.argument == "metadata"

        # Mismatched payload types in store (e.g. JSON under data:) -> cleaned up as miss
        from kadi._types import ProvenanceEntry

        prov = ProvenanceEntry(source="s", simulated=False, fetched_at_utc=ts)
        store.set(
            "processing.pipeline",
            "data:wrong-kind",
            {"not": "a-dataframe"},
            schema_version="2.0.0",
            provenance=prov,
            ttl_s=None,
        )
        store.set(
            "processing.pipeline",
            "meta:wrong-kind",
            {"ok": True},
            schema_version="2.0.0",
            provenance=prov,
            ttl_s=None,
        )
        assert (
            adapter.get_dataframe(
                "processing.pipeline",
                "wrong-kind",
                expected_schema_version="2.0.0",
            )
            is None
        )
        assert store.stats().total_entries == 0

        # Atomic write failure (e.g. SQLite error) leaves zero partial entries in DB
        def _fail_set_many(*args: object, **kwargs: object) -> None:
            raise SourceUnavailableError("disk full", source=str(tmp_path))

        monkeypatch.setattr(store, "_set_many", _fail_set_many)
        with pytest.raises(SourceUnavailableError):
            adapter.set_dataframe(
                "processing.pipeline",
                "k-rollback",
                df,
                {"input_rows": 1},
                schema_version="2.0.0",
                source="s",
                simulated=False,
                fetched_at_utc=ts,
                ttl_s=None,
            )
        assert store.stats().total_entries == 0

        # Invalid ttl_s rejected atomically before writing any entry
        monkeypatch.undo()
        with pytest.raises(ValidationError) as exc_ttl:
            adapter.set_dataframe(
                "processing.pipeline",
                "k-bad-ttl",
                df,
                {"input_rows": 1},
                schema_version="2.0.0",
                source="s",
                simulated=False,
                fetched_at_utc=ts,
                ttl_s=-5.0,
            )
        assert exc_ttl.value.argument == "ttl_s"
        assert store.stats().total_entries == 0


@pytest.mark.unit
def test_kadi_cache_module_never_imports_kadi_processing() -> None:
    """ADR-0008: kadi/cache.py must not import kadi.processing directly or lazily."""
    cache_path = Path("kadi/cache.py")
    tree = ast.parse(cache_path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith("kadi.processing")
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            assert not node.module.startswith("kadi.processing")
