"""Unit tests for kadi.cache CacheStore, TTL, provenance, schema version, and codec."""

from __future__ import annotations

import builtins
import logging
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

from kadi._types import ProvenanceEntry
from kadi.cache import CacheStore, build_cache_key
from kadi.errors import ConfigurationError, SourceUnavailableError, ValidationError


@pytest.mark.unit
def test_build_cache_key_is_deterministic_and_order_independent() -> None:
    """build_cache_key produces identical SHA-256 digests regardless of dict order."""
    k1 = build_cache_key("weather.open_meteo", {"lat": 9.3, "lon": 2.6, "days": 7})
    k2 = build_cache_key("weather.open_meteo", {"days": 7, "lon": 2.6, "lat": 9.3})
    k3 = build_cache_key("market.wfp", {"lat": 9.3, "lon": 2.6, "days": 7})
    assert k1 == k2
    assert k1 != k3
    assert len(k1) == 64


@pytest.mark.unit
@pytest.mark.requirement("CC-07")
def test_cache_store_does_not_create_db_on_init(tmp_path: Path) -> None:
    """Instantiating CacheStore does not touch the filesystem until first operation."""
    db_path = tmp_path / "nested" / "cache.db"
    store = CacheStore(db_path)
    assert not db_path.exists()
    assert not db_path.parent.exists()
    store.close()


@pytest.mark.unit
@pytest.mark.requirement("CC-05")
def test_cache_store_json_and_dataframe_roundtrip_with_ttl(tmp_path: Path) -> None:
    """CacheStore stores and restores JSON and DataFrames with TTL and provenance."""
    now = [datetime(2026, 6, 1, 10, 0, tzinfo=UTC)]
    db_path = tmp_path / "cache.db"
    prov = ProvenanceEntry(source="open-meteo", simulated=False, fetched_at_utc=now[0])

    with CacheStore(db_path, clock=lambda: now[0]) as store:
        store.set(
            "weather",
            "k_json",
            {"temp_c": [28.5, 29.1], "ok": True},
            schema_version="v1",
            provenance=prov,
            ttl_s=60.0,
        )
        df = pd.DataFrame({"crop": ["maize", "rice"], "price_xof_kg": [217.5, 450.0]})
        store.set(
            "market",
            "k_df",
            df,
            schema_version="v1",
            provenance=ProvenanceEntry(
                source="wfp-hapi", simulated=True, fetched_at_utc=now[0]
            ),
            ttl_s=None,
        )

        hit_json = store.get("weather", "k_json", expected_schema_version="v1")
        assert hit_json is not None
        assert hit_json.payload == {"temp_c": [28.5, 29.1], "ok": True}
        assert hit_json.provenance == prov

        hit_df = store.get("market", "k_df", expected_schema_version="v1")
        assert hit_df is not None
        assert isinstance(hit_df.payload, pd.DataFrame)
        assert hit_df.provenance.simulated is True
        pd.testing.assert_frame_equal(hit_df.payload, df)

        # Advance clock past TTL -> JSON entry expires, persistent DF remains valid.
        now[0] = now[0] + timedelta(seconds=61)
        assert store.get("weather", "k_json", expected_schema_version="v1") is None
        assert store.get("market", "k_df", expected_schema_version="v1") is not None


@pytest.mark.unit
def test_cache_store_schema_mismatch_and_invalidation(tmp_path: Path) -> None:
    """Schema version mismatch returns None and invalidates stale entry."""
    ts = datetime(2026, 6, 1, 10, 0, tzinfo=UTC)
    prov = ProvenanceEntry(source="test", simulated=False, fetched_at_utc=ts)
    with CacheStore(tmp_path / "cache.db", clock=lambda: ts) as store:
        store.set("ns", "k1", {"a": 1}, schema_version="v1", provenance=prov, ttl_s=300)
        assert store.get("ns", "k1", expected_schema_version="v2") is None
        assert store.get("ns", "k1", expected_schema_version="v1") is None

        store.set("ns", "k2", {"a": 2}, schema_version="v2", provenance=prov, ttl_s=300)
        store.set("ns", "k3", {"a": 3}, schema_version="v2", provenance=prov, ttl_s=300)
        assert store.stats().total_entries == 2
        assert store.invalidate_namespace("ns") == 2
        assert store.stats().total_entries == 0


@pytest.mark.unit
def test_cache_store_corrupted_entry_recovers_as_miss(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A corrupted payload blob logs WARNING, removes the row, and returns None (D-CACHE-02)."""
    ts = datetime(2026, 6, 1, 10, 0, tzinfo=UTC)
    db_path = tmp_path / "cache.db"
    prov = ProvenanceEntry(source="test", simulated=False, fetched_at_utc=ts)

    with CacheStore(db_path, clock=lambda: ts) as store:
        store.set(
            "ns", "corrupt", {"ok": 1}, schema_version="v1", provenance=prov, ttl_s=300
        )
        with sqlite3.connect(db_path) as raw_conn:
            raw_conn.execute(
                "UPDATE kadi_cache_entries SET payload_blob = ? WHERE cache_key = 'corrupt'",
                (sqlite3.Binary(b"\xff\xfenot-valid-json"),),
            )
            raw_conn.commit()

        with caplog.at_level(logging.WARNING, logger="kadi"):
            result = store.get("ns", "corrupt", expected_schema_version="v1")
        assert result is None
        assert any(
            "Corrupted cache entry" in rec.getMessage() for rec in caplog.records
        )
        assert store.stats().total_entries == 0


@pytest.mark.unit
def test_cache_store_corrupted_expires_at_recovers_as_miss(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A corrupted expires_at_utc timestamp logs WARNING, removes row, and returns None."""
    ts = datetime(2026, 6, 1, 10, 0, tzinfo=UTC)
    db_path = tmp_path / "cache.db"
    prov = ProvenanceEntry(source="test", simulated=False, fetched_at_utc=ts)

    with CacheStore(db_path, clock=lambda: ts) as store:
        store.set(
            "ns", "bad_exp", {"ok": 1}, schema_version="v1", provenance=prov, ttl_s=300
        )
        with sqlite3.connect(db_path) as raw_conn:
            raw_conn.execute(
                "UPDATE kadi_cache_entries SET expires_at_utc = 'not-an-iso-date' "
                "WHERE cache_key = 'bad_exp'"
            )
            raw_conn.commit()

        with caplog.at_level(logging.WARNING, logger="kadi"):
            result = store.get("ns", "bad_exp", expected_schema_version="v1")
        assert result is None
        assert any(
            "Corrupted cache entry" in rec.getMessage() for rec in caplog.records
        )
        assert store.stats().total_entries == 0


@pytest.mark.unit
def test_cache_store_arrow_ipc_without_pyarrow_preserves_entry_and_raises_config_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reading an arrow_ipc entry without pyarrow raises ConfigurationError without deleting it."""
    ts = datetime(2026, 6, 1, 10, 0, tzinfo=UTC)
    db_path = tmp_path / "cache.db"
    prov = ProvenanceEntry(source="test", simulated=False, fetched_at_utc=ts)

    with CacheStore(db_path, clock=lambda: ts) as store:
        store.set(
            "ns",
            "arrow_entry",
            pd.DataFrame({"a": [1, 2]}),
            schema_version="v1",
            provenance=prov,
            ttl_s=300,
        )
        with sqlite3.connect(db_path) as raw_conn:
            raw_conn.execute(
                "UPDATE kadi_cache_entries SET serialization_format = 'arrow_ipc' "
                "WHERE cache_key = 'arrow_entry'"
            )
            raw_conn.commit()

        real_import = builtins.__import__

        def block_pyarrow(name: str, *args: object, **kwargs: object) -> object:
            if name == "pyarrow" or name.startswith("pyarrow."):
                raise ImportError("No module named 'pyarrow'")
            return real_import(name, *args, **kwargs)

        monkeypatch.setattr(builtins, "__import__", block_pyarrow)

        with pytest.raises(ConfigurationError) as exc_info:
            store.get("ns", "arrow_entry", expected_schema_version="v1")
        assert exc_info.value.key == "pyarrow"
        assert exc_info.value.extra == "cache"
        assert store.stats().total_entries == 1


@pytest.mark.unit
@pytest.mark.requirement("CC-03")
def test_cache_store_rejects_invalid_ttl_and_blank_keys(tmp_path: Path) -> None:
    """Non-positive TTL or blank namespace/key raises ValidationError."""
    ts = datetime(2026, 6, 1, 10, 0, tzinfo=UTC)
    prov = ProvenanceEntry(source="test", simulated=False, fetched_at_utc=ts)
    with CacheStore(tmp_path / "cache.db", clock=lambda: ts) as store:
        with pytest.raises(ValidationError, match="ttl_s"):
            store.set(
                "ns", "k", {"a": 1}, schema_version="v1", provenance=prov, ttl_s=0
            )
        with pytest.raises(ValidationError, match="namespace"):
            store.get("  ", "k", expected_schema_version="v1")


@pytest.mark.unit
@pytest.mark.requirement("CC-03")
@pytest.mark.parametrize(
    "bad_ttl",
    [0, 0.0, -1, -0.01, float("nan"), float("inf"), float("-inf"), True, False],
)
def test_cache_store_rejects_all_invalid_ttl_values(
    tmp_path: Path, bad_ttl: float | bool
) -> None:
    """Zero, negative, non-finite, and boolean TTL values raise ValidationError(ttl_s)."""
    ts = datetime(2026, 6, 1, 10, 0, tzinfo=UTC)
    prov = ProvenanceEntry(source="test", simulated=False, fetched_at_utc=ts)
    with CacheStore(tmp_path / "cache.db", clock=lambda: ts) as store:
        with pytest.raises(ValidationError) as exc_info:
            store.set(
                "ns", "k", {"a": 1}, schema_version="v1", provenance=prov, ttl_s=bad_ttl
            )
        assert exc_info.value.argument == "ttl_s"


@pytest.mark.unit
@pytest.mark.requirement("CC-03")
def test_cache_store_rejects_blank_db_path_key_and_schema_versions(
    tmp_path: Path,
) -> None:
    """Blank db_path, key, schema_version, and expected_schema_version raise ValidationError."""
    with pytest.raises(ValidationError) as db_exc:
        CacheStore("   ")
    assert db_exc.value.argument == "db_path"

    ts = datetime(2026, 6, 1, 10, 0, tzinfo=UTC)
    prov = ProvenanceEntry(source="test", simulated=False, fetched_at_utc=ts)
    with CacheStore(tmp_path / "cache.db", clock=lambda: ts) as store:
        with pytest.raises(ValidationError) as key_exc:
            store.set(
                "ns", "  ", {"a": 1}, schema_version="v1", provenance=prov, ttl_s=10
            )
        assert key_exc.value.argument == "key"

        with pytest.raises(ValidationError) as schema_exc:
            store.set(
                "ns", "k", {"a": 1}, schema_version=" ", provenance=prov, ttl_s=10
            )
        assert schema_exc.value.argument == "schema_version"

        with pytest.raises(ValidationError) as expected_exc:
            store.get("ns", "k", expected_schema_version="  ")
        assert expected_exc.value.argument == "expected_schema_version"

        with pytest.raises(ValidationError) as del_exc:
            store.delete("ns", "")
        assert del_exc.value.argument == "key"

        with pytest.raises(ValidationError) as inv_exc:
            store.invalidate_namespace("")
        assert inv_exc.value.argument == "namespace"


@pytest.mark.unit
@pytest.mark.requirement("CC-01")
def test_cache_store_sqlite_init_failure_raises_source_unavailable_with_cause(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A SQLite connection error during initialization raises SourceUnavailableError."""
    db_path = tmp_path / "unopenable.db"

    def _fail_connect(*args: object, **kwargs: object) -> object:
        raise sqlite3.OperationalError("unable to open database file")

    monkeypatch.setattr(sqlite3, "connect", _fail_connect)
    store = CacheStore(db_path)
    try:
        with pytest.raises(SourceUnavailableError) as exc_info:
            store.get("ns", "k", expected_schema_version="v1")
        assert exc_info.value.source == str(db_path)
        assert isinstance(exc_info.value.__cause__, sqlite3.OperationalError)
    finally:
        store.close()


@pytest.mark.unit
@pytest.mark.requirement("CC-01")
def test_cache_store_sqlite_read_and_write_errors_raise_source_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SQLite operational errors on read/write raise SourceUnavailableError, not cache miss."""
    ts = datetime(2026, 6, 1, 10, 0, tzinfo=UTC)
    prov = ProvenanceEntry(source="test", simulated=False, fetched_at_utc=ts)
    db_path = tmp_path / "broken_ops.db"

    class _FailingConn:
        def execute(self, *args: object, **kwargs: object) -> object:
            raise sqlite3.OperationalError("disk I/O error")

        def __enter__(self) -> _FailingConn:
            return self

        def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
            return None

        def close(self) -> None:
            return None

    store = CacheStore(db_path, clock=lambda: ts)
    monkeypatch.setattr(store, "_ensure_connection", lambda: _FailingConn())

    with pytest.raises(SourceUnavailableError) as read_exc:
        store.get("ns", "k", expected_schema_version="v1")
    assert read_exc.value.source == str(db_path)
    assert isinstance(read_exc.value.__cause__, sqlite3.OperationalError)

    with pytest.raises(SourceUnavailableError) as write_exc:
        store.set("ns", "k", {"a": 1}, schema_version="v1", provenance=prov, ttl_s=60)
    assert write_exc.value.source == str(db_path)
    assert isinstance(write_exc.value.__cause__, sqlite3.OperationalError)


@pytest.mark.unit
def test_cache_store_repeated_close_is_idempotent(tmp_path: Path) -> None:
    """Calling close() multiple times succeeds both before and after DB initialization."""
    store = CacheStore(tmp_path / "idempotent.db")
    store.close()
    store.close()
    assert store.stats().total_entries == 0
    store.close()
    store.close()
