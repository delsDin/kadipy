"""Unified SQLite key-value cache for KadiPy 2.0.0.

Provides per-call TTL expiration, provenance tracking, schema versioning, and
safe serialization without ``pickle`` (Arrow IPC when ``pyarrow`` is installed,
falling back to canonical JSON ``orient="table"`` per D-CACHE-01).
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import math
import sqlite3
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal, cast

import pandas as pd

from kadi._types import ProvenanceEntry
from kadi.errors import ConfigurationError, SourceUnavailableError, ValidationError

__all__ = [
    "CacheEntry",
    "CachePayload",
    "CacheStats",
    "CacheStore",
    "CacheStorePipelineAdapter",
    "JsonScalar",
    "JsonValue",
    "PayloadKind",
    "build_cache_key",
]

logger = logging.getLogger("kadi")

PayloadKind = Literal["dataframe", "json"]
type JsonScalar = str | int | float | bool | None
type JsonValue = JsonScalar | list[JsonValue] | dict[str, JsonValue]
type CachePayload = pd.DataFrame | JsonValue

_BUSY_TIMEOUT_MS = 5000


@dataclass(frozen=True, slots=True)
class CacheEntry:
    """Metadata and deserialized payload returned by a cache lookup."""

    key: str
    payload: CachePayload
    payload_kind: PayloadKind
    schema_version: str
    provenance: ProvenanceEntry
    created_at_utc: datetime
    expires_at_utc: datetime | None


@dataclass(frozen=True, slots=True)
class CacheStats:
    """Read-only diagnostic summary of a cache store."""

    db_path: Path
    total_entries: int
    expired_entries: int
    size_bytes: int


def _validate_non_empty(value: str, *, argument: str) -> str:
    """Validate and strip a non-empty string argument."""
    if not isinstance(value, str) or not value.strip():
        raise ValidationError("must be a non-empty string", argument=argument)
    return value.strip()


def build_cache_key(
    namespace: str,
    parts: dict[str, str | int | float | bool | None],
) -> str:
    """Build a deterministic SHA-256 key from normalized parameters.

    Args:
        namespace: Non-empty logical namespace (for example ``"weather.open_meteo"``).
        parts: Dictionary of scalar key components.

    Returns:
        Lowercase hexadecimal SHA-256 digest.

    Raises:
        ValidationError: If ``namespace`` is blank.

    Example:
        >>> k1 = build_cache_key("weather", {"lat": 9.3, "lon": 2.6})
        >>> k2 = build_cache_key("weather", {"lon": 2.6, "lat": 9.3})
        >>> k1 == k2
        True
    """
    clean_ns = _validate_non_empty(namespace, argument="namespace")
    canonical = json.dumps(
        {"namespace": clean_ns, "parts": parts},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _serialize_payload(payload: CachePayload) -> tuple[PayloadKind, str, bytes]:
    """Encode ``payload`` without ``pickle`` (D-CACHE-01: Arrow IPC or JSON)."""
    if isinstance(payload, pd.DataFrame):
        try:
            import pyarrow as pa
            import pyarrow.ipc as pa_ipc

            table = pa.Table.from_pandas(payload, preserve_index=True)
            sink = io.BytesIO()
            with pa_ipc.new_stream(sink, table.schema) as writer:
                writer.write_table(table)
            return ("dataframe", "arrow_ipc", sink.getvalue())
        except ImportError:
            encoded = payload.to_json(orient="table", date_format="iso").encode("utf-8")
            return ("dataframe", "json_table", encoded)

    try:
        encoded_json = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValidationError(
            "payload must be a pandas DataFrame or JSON-serializable value",
            argument="payload",
        ) from exc
    return ("json", "json", encoded_json)


def _deserialize_payload(
    payload_kind: str, serialization_format: str, raw: bytes
) -> CachePayload:
    """Decode stored bytes according to ``serialization_format``."""
    if payload_kind == "dataframe":
        if serialization_format == "arrow_ipc":
            import pyarrow.ipc as pa_ipc

            with pa_ipc.open_stream(io.BytesIO(raw)) as reader:
                table = reader.read_all()
            return cast(CachePayload, table.to_pandas())
        if serialization_format == "json_table":
            return cast(
                CachePayload,
                pd.read_json(io.StringIO(raw.decode("utf-8")), orient="table"),
            )
        raise ValueError(f"Unsupported dataframe format: {serialization_format!r}")

    if payload_kind == "json" and serialization_format == "json":
        return cast(JsonValue, json.loads(raw.decode("utf-8")))

    raise ValueError(
        f"Unsupported payload kind/format: {payload_kind!r}/{serialization_format!r}"
    )


class CacheStore:
    """SQLite-backed key-value cache with TTL, provenance, and schema versioning.

    Creates neither directories nor database files at import or ``__init__``
    time (CC-07). Initialization occurs lazily on the first operational call.

    Args:
        db_path: Path to the SQLite database file.
        clock: Optional callable returning a timezone-aware UTC ``datetime``
            (defaults to ``lambda: datetime.now(UTC)``).
    """

    def __init__(
        self,
        db_path: Path | str,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        """Initialize the cache store handle without touching the filesystem."""
        path_str = str(db_path).strip()
        if not path_str:
            raise ValidationError("must be a non-empty path", argument="db_path")
        self._db_path = Path(path_str)
        self._clock: Callable[[], datetime] = (
            (lambda: datetime.now(UTC)) if clock is None else clock
        )
        self._conn: sqlite3.Connection | None = None

    def _now_utc(self) -> datetime:
        now = self._clock()
        if now.tzinfo is None:
            return now.replace(tzinfo=UTC)
        return now.astimezone(UTC)

    def _ensure_connection(self) -> sqlite3.Connection:
        """Lazily open the SQLite connection and initialize the schema."""
        if self._conn is not None:
            return self._conn
        try:
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self._db_path, timeout=_BUSY_TIMEOUT_MS / 1000.0)
            conn.row_factory = sqlite3.Row
            conn.execute(f"PRAGMA busy_timeout = {_BUSY_TIMEOUT_MS};")
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS kadi_cache_entries (
                    namespace TEXT NOT NULL,
                    cache_key TEXT NOT NULL,
                    payload_kind TEXT NOT NULL,
                    serialization_format TEXT NOT NULL,
                    payload_blob BLOB NOT NULL,
                    schema_version TEXT NOT NULL,
                    provenance_source TEXT NOT NULL,
                    provenance_simulated INTEGER NOT NULL,
                    provenance_fetched_at_utc TEXT NOT NULL,
                    created_at_utc TEXT NOT NULL,
                    expires_at_utc TEXT,
                    PRIMARY KEY (namespace, cache_key)
                );
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_kadi_cache_expires "
                "ON kadi_cache_entries (expires_at_utc);"
            )
            conn.commit()
            self._conn = conn
            return conn
        except (OSError, sqlite3.Error) as exc:
            raise SourceUnavailableError(
                f"Unable to open or initialize cache database at '{self._db_path}'.",
                source=str(self._db_path),
            ) from exc

    def get(
        self,
        namespace: str,
        key: str,
        *,
        expected_schema_version: str,
    ) -> CacheEntry | None:
        """Retrieve a valid, non-expired cache entry matching ``expected_schema_version``."""
        clean_ns = _validate_non_empty(namespace, argument="namespace")
        clean_key = _validate_non_empty(key, argument="key")
        clean_schema = _validate_non_empty(
            expected_schema_version, argument="expected_schema_version"
        )

        conn = self._ensure_connection()
        try:
            row = conn.execute(
                """
                SELECT * FROM kadi_cache_entries
                WHERE namespace = ? AND cache_key = ?
                """,
                (clean_ns, clean_key),
            ).fetchone()
        except sqlite3.Error as exc:
            raise SourceUnavailableError(
                f"Failed to read cache database '{self._db_path}'.",
                source=str(self._db_path),
            ) from exc

        if row is None:
            return None

        now = self._now_utc()
        try:
            expires_raw: str | None = row["expires_at_utc"]
            expires_at = (
                datetime.fromisoformat(expires_raw) if expires_raw is not None else None
            )
            if expires_at is not None and expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=UTC)
            if expires_at is not None and now >= expires_at:
                self.delete(clean_ns, clean_key)
                return None

            if row["schema_version"] != clean_schema:
                self.delete(clean_ns, clean_key)
                return None

            payload = _deserialize_payload(
                row["payload_kind"],
                row["serialization_format"],
                bytes(row["payload_blob"]),
            )
            provenance = ProvenanceEntry(
                source=str(row["provenance_source"]),
                simulated=bool(row["provenance_simulated"]),
                fetched_at_utc=datetime.fromisoformat(
                    str(row["provenance_fetched_at_utc"])
                ),
            )
            created_at = datetime.fromisoformat(str(row["created_at_utc"]))
        except ImportError as exc:
            # Missing optional dependency (e.g. pyarrow for an Arrow IPC entry)
            # is NOT data corruption: keep the entry intact and raise explicitly.
            raise ConfigurationError(
                "Unable to deserialize Arrow IPC cache entry because 'pyarrow' "
                "is not installed.",
                key="pyarrow",
                extra="cache",
            ) from exc
        except Exception as exc:
            # D-CACHE-02: corrupted entry (payload or metadata) -> warn, remove, return None.
            logger.warning(
                "Corrupted cache entry (%s/%s) removed: %s",
                clean_ns,
                clean_key,
                type(exc).__name__,
            )
            self.delete(clean_ns, clean_key)
            return None

        kind = cast(PayloadKind, str(row["payload_kind"]))
        return CacheEntry(
            key=clean_key,
            payload=payload,
            payload_kind=kind,
            schema_version=str(row["schema_version"]),
            provenance=provenance,
            created_at_utc=created_at,
            expires_at_utc=expires_at,
        )

    def set(
        self,
        namespace: str,
        key: str,
        payload: CachePayload,
        *,
        schema_version: str,
        provenance: ProvenanceEntry,
        ttl_s: float | None,
    ) -> CacheEntry:
        """Store a payload with explicit schema version, provenance, and per-call TTL."""
        clean_ns = _validate_non_empty(namespace, argument="namespace")
        clean_key = _validate_non_empty(key, argument="key")
        clean_schema = _validate_non_empty(schema_version, argument="schema_version")

        if ttl_s is not None and (
            isinstance(ttl_s, bool) or not math.isfinite(ttl_s) or ttl_s <= 0.0
        ):
            raise ValidationError(
                "must be None or a finite number > 0", argument="ttl_s"
            )

        payload_kind, ser_format, raw_blob = _serialize_payload(payload)
        created_at = self._now_utc()
        expires_at = (
            created_at + timedelta(seconds=ttl_s) if ttl_s is not None else None
        )

        conn = self._ensure_connection()
        try:
            with conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO kadi_cache_entries (
                        namespace,
                        cache_key,
                        payload_kind,
                        serialization_format,
                        payload_blob,
                        schema_version,
                        provenance_source,
                        provenance_simulated,
                        provenance_fetched_at_utc,
                        created_at_utc,
                        expires_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        clean_ns,
                        clean_key,
                        payload_kind,
                        ser_format,
                        sqlite3.Binary(raw_blob),
                        clean_schema,
                        provenance.source,
                        int(provenance.simulated),
                        provenance.fetched_at_utc.isoformat(),
                        created_at.isoformat(),
                        expires_at.isoformat() if expires_at is not None else None,
                    ),
                )
        except sqlite3.Error as exc:
            raise SourceUnavailableError(
                f"Failed to write to cache database '{self._db_path}'.",
                source=str(self._db_path),
            ) from exc

        return CacheEntry(
            key=clean_key,
            payload=payload,
            payload_kind=payload_kind,
            schema_version=clean_schema,
            provenance=provenance,
            created_at_utc=created_at,
            expires_at_utc=expires_at,
        )

    def _set_many(
        self,
        namespace: str,
        entries: Sequence[tuple[str, CachePayload]],
        *,
        schema_version: str,
        provenance: ProvenanceEntry,
        ttl_s: float | None,
    ) -> None:
        """Atomically persist multiple entries in a single SQLite transaction."""
        clean_ns = _validate_non_empty(namespace, argument="namespace")
        clean_schema = _validate_non_empty(schema_version, argument="schema_version")
        if ttl_s is not None and (
            isinstance(ttl_s, bool) or not math.isfinite(ttl_s) or ttl_s <= 0.0
        ):
            raise ValidationError(
                "must be None or a finite number > 0", argument="ttl_s"
            )

        prepared: list[tuple[str, PayloadKind, str, bytes]] = []
        for raw_key, payload in entries:
            clean_key = _validate_non_empty(raw_key, argument="key")
            payload_kind, ser_format, raw_blob = _serialize_payload(payload)
            prepared.append((clean_key, payload_kind, ser_format, raw_blob))

        created_at = self._now_utc()
        expires_at = (
            created_at + timedelta(seconds=ttl_s) if ttl_s is not None else None
        )
        created_iso = created_at.isoformat()
        expires_iso = expires_at.isoformat() if expires_at is not None else None

        conn = self._ensure_connection()
        try:
            with conn:
                conn.executemany(
                    """
                    INSERT OR REPLACE INTO kadi_cache_entries (
                        namespace,
                        cache_key,
                        payload_kind,
                        serialization_format,
                        payload_blob,
                        schema_version,
                        provenance_source,
                        provenance_simulated,
                        provenance_fetched_at_utc,
                        created_at_utc,
                        expires_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            clean_ns,
                            clean_key,
                            payload_kind,
                            ser_format,
                            sqlite3.Binary(raw_blob),
                            clean_schema,
                            provenance.source,
                            int(provenance.simulated),
                            provenance.fetched_at_utc.isoformat(),
                            created_iso,
                            expires_iso,
                        )
                        for clean_key, payload_kind, ser_format, raw_blob in prepared
                    ],
                )
        except sqlite3.Error as exc:
            raise SourceUnavailableError(
                f"Failed to write to cache database '{self._db_path}'.",
                source=str(self._db_path),
            ) from exc

    def delete(self, namespace: str, key: str) -> bool:
        """Delete a single entry; return ``True`` if a row was removed."""
        clean_ns = _validate_non_empty(namespace, argument="namespace")
        clean_key = _validate_non_empty(key, argument="key")
        conn = self._ensure_connection()
        try:
            with conn:
                cur = conn.execute(
                    "DELETE FROM kadi_cache_entries WHERE namespace = ? AND cache_key = ?",
                    (clean_ns, clean_key),
                )
                return cur.rowcount > 0
        except sqlite3.Error as exc:
            raise SourceUnavailableError(
                f"Failed to delete entry from cache database '{self._db_path}'.",
                source=str(self._db_path),
            ) from exc

    def invalidate_namespace(self, namespace: str) -> int:
        """Delete all entries in ``namespace`` and return the number removed."""
        clean_ns = _validate_non_empty(namespace, argument="namespace")
        conn = self._ensure_connection()
        try:
            with conn:
                cur = conn.execute(
                    "DELETE FROM kadi_cache_entries WHERE namespace = ?",
                    (clean_ns,),
                )
                return cur.rowcount
        except sqlite3.Error as exc:
            raise SourceUnavailableError(
                f"Failed to invalidate namespace in cache database '{self._db_path}'.",
                source=str(self._db_path),
            ) from exc

    def purge_expired(self) -> int:
        """Delete all expired entries and return the number removed."""
        now_iso = self._now_utc().isoformat()
        conn = self._ensure_connection()
        try:
            with conn:
                cur = conn.execute(
                    """
                    DELETE FROM kadi_cache_entries
                    WHERE expires_at_utc IS NOT NULL AND expires_at_utc <= ?
                    """,
                    (now_iso,),
                )
                return cur.rowcount
        except sqlite3.Error as exc:
            raise SourceUnavailableError(
                f"Failed to purge expired entries from '{self._db_path}'.",
                source=str(self._db_path),
            ) from exc

    def stats(self) -> CacheStats:
        """Return entry counts and file size for the cache store."""
        now_iso = self._now_utc().isoformat()
        conn = self._ensure_connection()
        try:
            total = int(
                conn.execute("SELECT COUNT(*) FROM kadi_cache_entries").fetchone()[0]
            )
            expired = int(
                conn.execute(
                    """
                    SELECT COUNT(*) FROM kadi_cache_entries
                    WHERE expires_at_utc IS NOT NULL AND expires_at_utc <= ?
                    """,
                    (now_iso,),
                ).fetchone()[0]
            )
        except sqlite3.Error as exc:
            raise SourceUnavailableError(
                f"Failed to compute cache stats for '{self._db_path}'.",
                source=str(self._db_path),
            ) from exc
        size_bytes = self._db_path.stat().st_size if self._db_path.exists() else 0
        return CacheStats(
            db_path=self._db_path,
            total_entries=total,
            expired_entries=expired,
            size_bytes=size_bytes,
        )

    def close(self) -> None:
        """Close the underlying SQLite connection if open."""
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def __enter__(self) -> CacheStore:
        """Enter context manager."""
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        """Exit context manager and close the SQLite connection."""
        self.close()


_PIPELINE_DATA_PREFIX = "data:"
_PIPELINE_META_PREFIX = "meta:"


def _validate_json_metadata(value: object, *, argument: str) -> dict[str, JsonValue]:
    """Validate that ``value`` is a strict JSON-serializable string-keyed dict."""
    if not isinstance(value, dict):
        raise ValidationError("must be a dictionary", argument=argument)
    normalized = _validate_json_node(value, argument=argument)
    if not isinstance(normalized, dict):  # pragma: no cover - guarded above
        raise ValidationError("must be a dictionary", argument=argument)
    return normalized


def _validate_json_node(value: object, *, argument: str) -> JsonValue:
    """Recursively validate a strict RFC 8259 JSON node without NaN/Infinity."""
    if value is None or isinstance(value, (bool, str, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValidationError(
                "metadata must not contain non-finite floats",
                argument=argument,
            )
        return value
    if isinstance(value, list):
        return [_validate_json_node(item, argument=argument) for item in value]
    if isinstance(value, dict):
        result: dict[str, JsonValue] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValidationError(
                    "metadata dictionary keys must be strings",
                    argument=argument,
                )
            result[key] = _validate_json_node(item, argument=argument)
        return result
    raise ValidationError(
        f"metadata contains unsupported type '{type(value).__name__}'",
        argument=argument,
    )


class CacheStorePipelineAdapter:
    """Structural adapter exposing ``CacheStore`` to ``kadi.processing.Pipeline`` (ADR-0008).

    Stores each cached pipeline result as a coherent pair of entries
    (``data:<key>`` for the DataFrame and ``meta:<key>`` for its JSON metadata)
    inside the same SQLite ``CacheStore`` and namespace, with zero ``pickle``
    usage and without importing ``kadi.processing``.

    Args:
        store: Underlying :class:`CacheStore` instance.

    Raises:
        ValidationError: If ``store`` is not a :class:`CacheStore`.

    Example:
        >>> import tempfile
        >>> from datetime import UTC, datetime
        >>> from pathlib import Path
        >>> import pandas as pd
        >>> with tempfile.TemporaryDirectory() as tmp:
        ...     with CacheStore(Path(tmp) / "cache.db") as store:
        ...         adapter = CacheStorePipelineAdapter(store)
        ...         adapter.set_dataframe(
        ...             "processing.pipeline",
        ...             "k1",
        ...             pd.DataFrame({"a": [1, 2]}),
        ...             {"input_rows": 2},
        ...             schema_version="2.0.0",
        ...             source="sample.csv",
        ...             simulated=False,
        ...             fetched_at_utc=datetime(2026, 6, 1, tzinfo=UTC),
        ...             ttl_s=60.0,
        ...         )
        ...         hit = adapter.get_dataframe(
        ...             "processing.pipeline",
        ...             "k1",
        ...             expected_schema_version="2.0.0",
        ...         )
        ...         hit is not None and hit[1]["input_rows"] == 2
        True
    """

    def __init__(self, store: CacheStore) -> None:
        """Bind the adapter to an existing :class:`CacheStore` instance."""
        if not isinstance(store, CacheStore):
            raise ValidationError(
                "store must be a CacheStore instance",
                argument="store",
            )
        self._store = store

    @property
    def store(self) -> CacheStore:
        """Return the underlying :class:`CacheStore` instance."""
        return self._store

    def get_dataframe(
        self,
        namespace: str,
        key: str,
        *,
        expected_schema_version: str,
    ) -> tuple[pd.DataFrame, dict[str, object]] | None:
        """Retrieve a cached ``(DataFrame, metadata)`` pair or return ``None``.

        A hit is returned only when both the DataFrame and metadata entries
        exist, match ``expected_schema_version``, and have valid runtime types.
        Any orphaned or mismatched entry is purged cleanly.
        """
        clean_ns = _validate_non_empty(namespace, argument="namespace")
        clean_key = _validate_non_empty(key, argument="key")
        clean_schema = _validate_non_empty(
            expected_schema_version,
            argument="expected_schema_version",
        )
        data_key = f"{_PIPELINE_DATA_PREFIX}{clean_key}"
        meta_key = f"{_PIPELINE_META_PREFIX}{clean_key}"

        data_entry = self._store.get(
            clean_ns,
            data_key,
            expected_schema_version=clean_schema,
        )
        meta_entry = self._store.get(
            clean_ns,
            meta_key,
            expected_schema_version=clean_schema,
        )

        if data_entry is None or meta_entry is None:
            self._cleanup_pair(clean_ns, data_key, meta_key, data_entry, meta_entry)
            return None

        if not isinstance(data_entry.payload, pd.DataFrame) or not isinstance(
            meta_entry.payload, dict
        ):
            logger.warning(
                "Invalid pipeline cache pair (%s/%s) removed.",
                clean_ns,
                clean_key,
            )
            self._store.delete(clean_ns, data_key)
            self._store.delete(clean_ns, meta_key)
            return None

        return (
            data_entry.payload,
            cast(dict[str, object], dict(meta_entry.payload)),
        )

    def set_dataframe(
        self,
        namespace: str,
        key: str,
        df: pd.DataFrame,
        metadata: dict[str, object],
        *,
        schema_version: str,
        source: str,
        simulated: bool,
        fetched_at_utc: datetime,
        ttl_s: float | None,
    ) -> None:
        """Store a ``(DataFrame, metadata)`` pair in the underlying ``CacheStore``."""
        clean_ns = _validate_non_empty(namespace, argument="namespace")
        clean_key = _validate_non_empty(key, argument="key")
        clean_schema = _validate_non_empty(schema_version, argument="schema_version")
        clean_source = _validate_non_empty(source, argument="source")
        if not isinstance(df, pd.DataFrame):
            raise ValidationError("df must be a pandas.DataFrame", argument="df")
        if not isinstance(simulated, bool):
            raise ValidationError("simulated must be a boolean", argument="simulated")
        if not isinstance(fetched_at_utc, datetime):
            raise ValidationError(
                "fetched_at_utc must be a datetime instance",
                argument="fetched_at_utc",
            )
        clean_meta = _validate_json_metadata(metadata, argument="metadata")
        provenance = ProvenanceEntry(
            source=clean_source,
            simulated=simulated,
            fetched_at_utc=fetched_at_utc,
        )

        data_key = f"{_PIPELINE_DATA_PREFIX}{clean_key}"
        meta_key = f"{_PIPELINE_META_PREFIX}{clean_key}"

        self._store._set_many(
            clean_ns,
            [(meta_key, clean_meta), (data_key, df)],
            schema_version=clean_schema,
            provenance=provenance,
            ttl_s=ttl_s,
        )

    def _cleanup_pair(
        self,
        namespace: str,
        data_key: str,
        meta_key: str,
        data_entry: CacheEntry | None,
        meta_entry: CacheEntry | None,
    ) -> None:
        """Delete whichever half of an incomplete cache pair still exists."""
        if data_entry is not None:
            self._store.delete(namespace, data_key)
        if meta_entry is not None:
            self._store.delete(namespace, meta_key)
