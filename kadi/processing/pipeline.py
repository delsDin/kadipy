"""Declarative, reproducible, cache-aware data processing pipelines for KadiPy 2.0.0.

This module replaces legacy ``kadi.kidas.pipeline`` and ``kadi.kidas.cache``
with an immutable, statically allowlisted pipeline orchestrator that delegates
source loading to public ``kadi.io`` readers and caching to an injected
:class:`PipelineCachePort` without ``pickle`` or direct ``kadi.cache`` imports
(ADR-0003, ADR-0004, ADR-0008, FR-DA-40 to FR-DA-44).
"""

from __future__ import annotations

import copy
import hashlib
import json
import logging
import math
import os
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Literal, Protocol, cast
from urllib.parse import parse_qsl, urlsplit, urlunsplit

import numpy as np
import pandas as pd

from kadi.errors import (
    ConfigurationError,
    DataError,
    KadiError,
    SourceUnavailableError,
    ValidationError,
)
from kadi.processing.clean import (
    OutlierResult,
    clean,
    drop_duplicates,
    drop_outliers,
    impute,
    normalize_text,
    parse_dates,
    strip_chars,
)
from kadi.processing.normalize import (
    add_geometry,
    convert_currency,
    convert_units,
    snake_case_columns,
    to_crop_code,
    to_market,
)
from kadi.processing.validate import (
    CheckResult,
    QualityScore,
    ValidationReport,
    check_coordinates,
    check_ranges,
    check_reference,
    check_schema,
    check_unique,
    score,
    validate,
)

if TYPE_CHECKING:
    from kadi.io import HttpRequester, PathInput

__all__ = [
    "Pipeline",
    "PipelineCachePort",
    "PipelineReport",
    "PipelineResult",
    "PipelineStep",
    "StepReport",
]

type StepKind = Literal["clean", "validate", "normalize"]
type OnErrorPolicy = Literal["raise", "continue"]
type StepStatus = Literal["succeeded", "failed", "skipped"]
type _SourceKind = Literal["csv", "excel", "json", "netcdf", "api", "dataframe"]

logger = logging.getLogger("kadi.processing.pipeline")

_CACHE_NAMESPACE = "processing.pipeline"
_HASH_CHUNK_BYTES = 65_536
_URL_SCHEME_RE = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*)://")
_VALID_KINDS: frozenset[str] = frozenset({"clean", "validate", "normalize"})
_VALID_ON_ERROR: frozenset[str] = frozenset({"raise", "continue"})
_STEP_DICT_KEYS: frozenset[str] = frozenset({"kind", "operation", "params", "on_error"})
_PIPELINE_DICT_KEYS: frozenset[str] = frozenset({"schema_version", "name", "steps"})
_CAMEL_BOUNDARY_1_RE = re.compile(r"([A-Z]+)([A-Z][a-z])")
_CAMEL_BOUNDARY_2_RE = re.compile(r"([a-z0-9])([A-Z])")
_KEY_SPLIT_RE = re.compile(r"[^a-z0-9]+")
_SENSITIVE_KEY_TOKENS: frozenset[str] = frozenset(
    {
        "token",
        "secret",
        "password",
        "passwd",
        "pwd",
        "apikey",
        "authorization",
        "auth",
        "headers",
        "signature",
        "sig",
        "credential",
        "credentials",
        "cookie",
        "bearer",
    }
)
_SENSITIVE_KEY_SUBSTRINGS: tuple[str, ...] = (
    "token",
    "secret",
    "password",
    "passwd",
    "apikey",
    "signature",
    "credential",
    "bearer",
)
_SENSITIVE_KEY_PREFIXES: frozenset[str] = frozenset(
    {
        "api",
        "access",
        "client",
        "private",
        "secret",
        "auth",
        "subscription",
        "app",
        "function",
        "functions",
    }
)
_VALID_STEP_STATUSES: frozenset[str] = frozenset({"succeeded", "failed", "skipped"})
_EXTENSION_TO_SOURCE_KIND: dict[str, _SourceKind] = {
    ".csv": "csv",
    ".xlsx": "excel",
    ".xls": "excel",
    ".json": "json",
    ".nc": "netcdf",
    ".netcdf": "netcdf",
}
_READER_ALLOWED_PARAMS: dict[_SourceKind, frozenset[str]] = {
    "csv": frozenset({"encoding", "sep", "decimal", "nrows", "skip_rows"}),
    "excel": frozenset({"sheet", "header", "fill_merged_cols"}),
    "json": frozenset({"flatten", "sep"}),
    "netcdf": frozenset({"variable", "lat_bounds", "lon_bounds", "time_bounds"}),
    "api": frozenset({"params", "timeout_s", "flatten"}),
    "dataframe": frozenset(),
}


@dataclass(frozen=True, slots=True)
class _OperationSpec:
    """Static allowlist entry binding a step name to a public processing function."""

    kind: StepKind
    fn: Callable[..., object]
    allowed_params: frozenset[str]


_ALLOWLIST: dict[tuple[StepKind, str], _OperationSpec] = {
    ("clean", "drop_duplicates"): _OperationSpec(
        "clean",
        drop_duplicates,
        frozenset({"subset", "keep"}),
    ),
    ("clean", "impute"): _OperationSpec(
        "clean",
        impute,
        frozenset({"strategy", "columns"}),
    ),
    ("clean", "drop_outliers"): _OperationSpec(
        "clean",
        drop_outliers,
        frozenset({"columns", "method", "threshold"}),
    ),
    ("clean", "parse_dates"): _OperationSpec(
        "clean",
        parse_dates,
        frozenset({"columns", "date_format"}),
    ),
    ("clean", "normalize_text"): _OperationSpec(
        "clean",
        normalize_text,
        frozenset({"columns", "case", "strip_accents"}),
    ),
    ("clean", "strip_chars"): _OperationSpec(
        "clean",
        strip_chars,
        frozenset({"columns", "keep"}),
    ),
    ("clean", "clean"): _OperationSpec(
        "clean",
        clean,
        frozenset(
            {
                "deduplicate",
                "deduplicate_subset",
                "impute_strategy",
                "impute_columns",
                "outlier_method",
                "outlier_columns",
                "outlier_threshold",
                "date_columns",
                "text_columns",
                "text_case",
            }
        ),
    ),
    ("validate", "check_schema"): _OperationSpec(
        "validate",
        check_schema,
        frozenset({"schema", "allow_extra_columns"}),
    ),
    ("validate", "check_ranges"): _OperationSpec(
        "validate",
        check_ranges,
        frozenset({"bounds"}),
    ),
    ("validate", "check_coordinates"): _OperationSpec(
        "validate",
        check_coordinates,
        frozenset({"lat_col", "lon_col", "lat_bounds", "lon_bounds"}),
    ),
    ("validate", "check_unique"): _OperationSpec(
        "validate",
        check_unique,
        frozenset({"subset"}),
    ),
    ("validate", "check_reference"): _OperationSpec(
        "validate",
        check_reference,
        frozenset({"column", "allowed_values"}),
    ),
    ("validate", "score"): _OperationSpec(
        "validate",
        score,
        frozenset(),
    ),
    ("validate", "validate"): _OperationSpec(
        "validate",
        validate,
        frozenset(
            {
                "schema",
                "ranges",
                "coordinates",
                "unique_subset",
                "references",
                "compute_score",
            }
        ),
    ),
    ("normalize", "snake_case_columns"): _OperationSpec(
        "normalize",
        snake_case_columns,
        frozenset(),
    ),
    ("normalize", "convert_units"): _OperationSpec(
        "normalize",
        convert_units,
        frozenset({"column", "from_unit", "to_unit", "output_column"}),
    ),
    ("normalize", "convert_currency"): _OperationSpec(
        "normalize",
        convert_currency,
        frozenset({"column", "from_currency", "to_currency", "rate", "output_column"}),
    ),
    ("normalize", "to_crop_code"): _OperationSpec(
        "normalize",
        to_crop_code,
        frozenset({"column", "output_column", "mapping"}),
    ),
    ("normalize", "to_market"): _OperationSpec(
        "normalize",
        to_market,
        frozenset({"column", "output_column", "reference"}),
    ),
    ("normalize", "add_geometry"): _OperationSpec(
        "normalize",
        add_geometry,
        frozenset({"lat_col", "lon_col", "geometry_col"}),
    ),
}


def _empty_params() -> Mapping[str, object]:
    """Return an empty immutable mapping for default ``PipelineStep.params``."""
    return MappingProxyType({})


def _freeze_json_value(value: object, *, argument: str) -> object:
    """Validate and freeze a deterministic JSON-compatible parameter value."""
    if value is None or isinstance(value, (bool, str, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValidationError(
                f"{argument} must not contain non-finite floats",
                argument=argument,
            )
        return value
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_json_value(item, argument=argument) for item in value)
    if isinstance(value, Mapping):
        frozen: dict[str, object] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValidationError(
                    f"{argument} mapping keys must be strings",
                    argument=argument,
                )
            frozen[key] = _freeze_json_value(item, argument=argument)
        return MappingProxyType(frozen)
    raise ValidationError(
        f"{argument} contains non-serializable value of type '{type(value).__name__}'",
        argument=argument,
    )


def _thaw_for_json(value: object) -> object:
    """Convert a frozen parameter structure into fresh mutable JSON-native containers."""
    if isinstance(value, Mapping):
        return {str(k): _thaw_for_json(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [_thaw_for_json(item) for item in value]
    return value


def _thaw_for_call(value: object) -> object:
    """Convert frozen mappings to fresh dicts while preserving tuples for calls."""
    if isinstance(value, Mapping):
        return {str(k): _thaw_for_call(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return tuple(_thaw_for_call(item) for item in value)
    return value


def _validate_non_empty_str(value: object, *, argument: str) -> str:
    """Validate that ``value`` is a non-empty, non-blank string."""
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(
            f"{argument} must be a non-empty string",
            argument=argument,
        )
    return value.strip()


def _is_sensitive_key(key: str) -> bool:
    """Return ``True`` if ``key`` looks like a credential, token, or signature name."""
    camel_split = _CAMEL_BOUNDARY_2_RE.sub(
        r"\1_\2",
        _CAMEL_BOUNDARY_1_RE.sub(r"\1_\2", key),
    )
    lowered = camel_split.lower()
    if any(sub in lowered for sub in _SENSITIVE_KEY_SUBSTRINGS):
        return True
    tokens = tuple(tok for tok in _KEY_SPLIT_RE.split(lowered) if tok)
    if any(tok in _SENSITIVE_KEY_TOKENS for tok in tokens):
        return True
    return "key" in tokens and any(tok in _SENSITIVE_KEY_PREFIXES for tok in tokens)


def _reject_secret_keys(value: object, *, argument: str) -> None:
    """Reject sensitive key names recursively across nested mappings and sequences."""
    if isinstance(value, Mapping):
        for key, item in value.items():
            if isinstance(key, str) and _is_sensitive_key(key):
                raise ValidationError(
                    f"{argument} must not contain sensitive key '{key}'",
                    argument=argument,
                )
            _reject_secret_keys(item, argument=argument)
        return
    if isinstance(value, (list, tuple)):
        for item in value:
            _reject_secret_keys(item, argument=argument)


def _validate_step_params(
    spec: _OperationSpec,
    params: object,
) -> Mapping[str, object]:
    """Validate and freeze step parameters against ``spec.allowed_params``."""
    if not isinstance(params, Mapping):
        raise ValidationError("params must be a mapping", argument="params")
    frozen: dict[str, object] = {}
    for key, value in params.items():
        if not isinstance(key, str):
            raise ValidationError(
                "params keys must be strings",
                argument="params",
            )
        if key == "df" or key not in spec.allowed_params:
            raise ValidationError(
                f"Unsupported parameter '{key}' for {spec.kind}.{spec.fn.__name__}",
                argument="params",
            )
        frozen[key] = _freeze_json_value(value, argument="params")
    return MappingProxyType(frozen)


@dataclass(frozen=True, slots=True)
class PipelineStep:
    """Serializable declarative processing step definition (FR-DA-40, FR-DA-42).

    Attributes:
        kind: Processing family (``"clean"``, ``"validate"``, or ``"normalize"``).
        operation: Registered public function name in the corresponding
            ``kadi.processing`` submodule allowlist.
        params: Immutable mapping of JSON-compatible keyword arguments passed
            to the target operation (excluding ``df``).
        on_error: Error handling policy (``"raise"`` or ``"continue"``).

    Example:
        >>> step = PipelineStep(
        ...     kind="clean",
        ...     operation="drop_duplicates",
        ...     params={"keep": "first"},
        ... )
        >>> PipelineStep.from_dict(step.to_dict()) == step
        True
    """

    kind: StepKind
    operation: str
    params: Mapping[str, object] = field(default_factory=_empty_params)
    on_error: OnErrorPolicy = "raise"

    def __post_init__(self) -> None:
        """Validate step fields against the static allowlist and freeze ``params``."""
        if not isinstance(self.kind, str) or self.kind not in _VALID_KINDS:
            raise ValidationError(
                f"kind must be one of {sorted(_VALID_KINDS)}",
                argument="kind",
            )
        if not isinstance(self.operation, str) or not self.operation.strip():
            raise ValidationError(
                "operation must be a non-empty string",
                argument="operation",
            )
        if not isinstance(self.on_error, str) or self.on_error not in _VALID_ON_ERROR:
            raise ValidationError(
                f"on_error must be one of {sorted(_VALID_ON_ERROR)}",
                argument="on_error",
            )
        spec = _ALLOWLIST.get((self.kind, self.operation))
        if spec is None:
            raise ValidationError(
                f"Operation '{self.operation}' is not registered for kind '{self.kind}'",
                argument="operation",
            )
        frozen_params = _validate_step_params(spec, self.params)
        object.__setattr__(self, "params", frozen_params)

    def to_dict(self) -> dict[str, object]:
        """Serialize this step to a fresh JSON-compatible dictionary."""
        return {
            "kind": self.kind,
            "operation": self.operation,
            "params": cast(dict[str, object], _thaw_for_json(self.params)),
            "on_error": self.on_error,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> PipelineStep:
        """Deserialize and strictly validate a :class:`PipelineStep` from a mapping."""
        if not isinstance(data, Mapping):
            raise ValidationError("data must be a mapping", argument="data")
        unknown = set(data.keys()) - _STEP_DICT_KEYS
        if unknown:
            raise ValidationError(
                f"Unknown PipelineStep keys: {sorted(k for k in unknown)}",
                argument="data",
            )
        if "kind" not in data:
            raise ValidationError("Missing required key 'kind'", argument="data")
        if "operation" not in data:
            raise ValidationError("Missing required key 'operation'", argument="data")
        return cls(
            kind=cast(StepKind, data["kind"]),
            operation=cast(str, data["operation"]),
            params=cast(Mapping[str, object], data.get("params", {})),
            on_error=cast(OnErrorPolicy, data.get("on_error", "raise")),
        )


class PipelineCachePort(Protocol):
    """Local cache port satisfied by an adapter over ``kadi.cache.CacheStore`` (ADR-0008)."""

    def get_dataframe(
        self,
        namespace: str,
        key: str,
        *,
        expected_schema_version: str,
    ) -> tuple[pd.DataFrame, dict[str, object]] | None:
        """Retrieve a cached ``(DataFrame, metadata)`` pair or ``None``."""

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
        """Store a ``(DataFrame, metadata)`` pair with schema version and TTL."""


@dataclass(frozen=True, slots=True)
class StepReport:
    """Execution record for a single pipeline step (FR-DA-41, FR-DA-43).

    Attributes:
        name: Qualified step identifier (``"<kind>.<operation>"``).
        status: Step outcome (``"succeeded"``, ``"failed"``, or ``"skipped"``).
            KadiPy 2.0.0 emits ``"succeeded"`` or ``"failed"`` without silent skipping.
        rows_in: Number of rows entering the step.
        rows_out: Number of rows leaving the step.
        error_type: Exception class name if ``status == "failed"``, else ``None``.
        error_message: Safe error description without secrets or raw cell values.
        validation: Structured :class:`ValidationReport` for ``validate`` steps.
    """

    name: str
    status: StepStatus
    rows_in: int
    rows_out: int
    error_type: str | None = None
    error_message: str | None = None
    validation: ValidationReport | None = None

    def to_dict(self) -> dict[str, object]:
        """Return a fresh JSON-serializable representation of this step report."""
        return {
            "name": self.name,
            "status": self.status,
            "rows_in": self.rows_in,
            "rows_out": self.rows_out,
            "error_type": self.error_type,
            "error_message": self.error_message,
            "validation": (
                self.validation.to_dict() if self.validation is not None else None
            ),
        }


@dataclass(frozen=True, slots=True)
class PipelineReport:
    """Complete execution report returned by :meth:`Pipeline.run` (FR-DA-41).

    Attributes:
        pipeline_version: Pipeline schema version (``Pipeline.SCHEMA_VERSION``).
        source: Normalized source identifier (never contains credentials).
        fingerprint: Deterministic SHA-256 fingerprint of the execution.
        cache_hit: Whether the result was served from cache without recomputation.
        input_rows: Row count loaded from the source before executing steps.
        output_rows: Row count of the resulting DataFrame.
        steps: Ordered immutable tuple of :class:`StepReport` records.
        validation_ok: ``None`` if no validation step executed, ``True`` if all
            validation steps passed, ``False`` otherwise.
    """

    pipeline_version: str
    source: str
    fingerprint: str
    cache_hit: bool
    input_rows: int
    output_rows: int
    steps: tuple[StepReport, ...]
    validation_ok: bool | None = None

    def to_dict(self) -> dict[str, object]:
        """Return a fresh JSON-serializable representation of this pipeline report."""
        return {
            "pipeline_version": self.pipeline_version,
            "source": self.source,
            "fingerprint": self.fingerprint,
            "cache_hit": self.cache_hit,
            "input_rows": self.input_rows,
            "output_rows": self.output_rows,
            "steps": [step.to_dict() for step in self.steps],
            "validation_ok": self.validation_ok,
        }


@dataclass(frozen=True, slots=True)
class PipelineResult:
    """Output DataFrame paired with its immutable :class:`PipelineReport` (FR-DA-40, FR-DA-41)."""

    data: pd.DataFrame
    report: PipelineReport


# ---------------------------------------------------------------------------
# DataFrame isolation and deterministic fingerprinting helpers
# ---------------------------------------------------------------------------


def _copy_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Return an independent deep copy isolating nested mutable Python objects."""
    copied = df.copy(deep=True)
    for idx in range(len(copied.columns)):
        series = copied.iloc[:, idx]
        if series.dtype == object:
            cloned = [copy.deepcopy(v) for v in series.tolist()]
            arr = np.empty(len(cloned), dtype=object)
            arr[:] = cloned
            copied.iloc[:, idx] = pd.Series(arr, index=copied.index, dtype=object)
    return copied


def _is_missing_scalar(value: object) -> bool:
    """Return ``True`` if ``value`` is a KadiPy §2.4 scalar missing value."""
    if value is None or value is pd.NA or value is pd.NaT:
        return True
    if isinstance(value, (bool, np.bool_, str, bytes, bytearray)):
        return False
    if isinstance(value, (float, np.floating)):
        return math.isnan(float(value))
    if isinstance(value, (complex, np.complexfloating)):
        return math.isnan(value.real) or math.isnan(value.imag)
    if isinstance(value, (np.datetime64, np.timedelta64)):
        return bool(np.isnat(value))
    return False


def _update_length_prefixed(hasher: hashlib._Hash, tag: bytes, payload: bytes) -> None:
    """Feed a tagged, length-prefixed byte slice into ``hasher``."""
    hasher.update(tag)
    hasher.update(f":{len(payload)}:".encode("ascii"))
    hasher.update(payload)
    hasher.update(b";")


def _feed_scalar_value(hasher: hashlib._Hash, value: object) -> None:
    """Encode a scalar or primitive value deterministically into ``hasher``."""
    if _is_missing_scalar(value):
        hasher.update(b"NULL;")
        return
    if isinstance(value, (bool, np.bool_)):
        hasher.update(b"BOOL:1;" if bool(value) else b"BOOL:0;")
        return
    if isinstance(value, (int, np.integer)):
        _update_length_prefixed(hasher, b"INT", str(int(value)).encode("ascii"))
        return
    if isinstance(value, (float, np.floating)):
        fval = float(value)
        if fval == 0.0:
            fval = 0.0
        _update_length_prefixed(hasher, b"FLOAT", fval.hex().encode("ascii"))
        return
    if isinstance(value, str):
        _update_length_prefixed(hasher, b"STR", value.encode("utf-8"))
        return
    if isinstance(value, (bytes, bytearray)):
        _update_length_prefixed(hasher, b"BYTES", bytes(value))
        return
    _feed_complex_value(hasher, value)


def _canonical_value_bytes(value: object) -> bytes:
    """Return a deterministic canonical byte digest for sorting mapping keys."""
    sub_hasher = hashlib.sha256()
    _feed_scalar_value(sub_hasher, value)
    return sub_hasher.digest()


def _feed_complex_value(hasher: hashlib._Hash, value: object) -> None:
    """Encode temporal, array, container, or geometry values deterministically."""
    if isinstance(value, (complex, np.complexfloating)):
        cval = complex(value)
        payload = f"{cval.real.hex()},{cval.imag.hex()}".encode("ascii")
        _update_length_prefixed(hasher, b"COMPLEX", payload)
        return
    if isinstance(value, (pd.Timestamp, datetime, np.datetime64)):
        ts = pd.Timestamp(value)
        tz_name = str(ts.tz) if ts.tz is not None else "naive"
        _update_length_prefixed(hasher, b"DT", f"{ts.value}|{tz_name}".encode())
        return
    if isinstance(value, (pd.Timedelta, timedelta, np.timedelta64)):
        td = pd.Timedelta(value)
        _update_length_prefixed(hasher, b"TD", str(td.value).encode("ascii"))
        return
    if isinstance(value, np.ndarray):
        _feed_ndarray(hasher, value)
        return
    if isinstance(value, (list, tuple)):
        tag = b"LIST" if isinstance(value, list) else b"TUPLE"
        hasher.update(tag + f":{len(value)}[".encode("ascii"))
        for item in value:
            _feed_scalar_value(hasher, item)
        hasher.update(b"];")
        return
    if isinstance(value, Mapping):
        items = sorted(
            value.items(),
            key=lambda kv: _canonical_value_bytes(kv[0]),
        )
        hasher.update(f"MAP:{len(items)}{{".encode("ascii"))
        for k, v in items:
            _feed_scalar_value(hasher, k)
            _feed_scalar_value(hasher, v)
        hasher.update(b"};")
        return
    wkb = getattr(value, "wkb", None)
    if isinstance(wkb, (bytes, bytearray)):
        _update_length_prefixed(
            hasher,
            f"GEOM:{type(value).__qualname__}".encode(),
            bytes(wkb),
        )
        return
    raise ValidationError(
        f"Unsupported non-deterministic value of type '{type(value).__qualname__}' "
        "in DataFrame source",
        argument="source",
    )


def _feed_ndarray(hasher: hashlib._Hash, arr: np.ndarray) -> None:
    """Encode a NumPy array by shape, dtype, and element values."""
    header = f"NDARRAY:{arr.shape}:{arr.dtype}:".encode("ascii")
    hasher.update(header)
    for elem in arr.flat:
        _feed_scalar_value(hasher, elem)
    hasher.update(b";")


def _feed_dtype(hasher: hashlib._Hash, dtype: object) -> None:
    """Encode a pandas or NumPy dtype including full ``CategoricalDtype`` metadata."""
    if isinstance(dtype, pd.CategoricalDtype):
        hasher.update(b"CAT_DTYPE:")
        hasher.update(b"ORDERED:1;" if dtype.ordered else b"ORDERED:0;")
        _update_length_prefixed(
            hasher,
            b"CAT_ELEM_DTYPE",
            str(dtype.categories.dtype).encode("utf-8"),
        )
        cats = dtype.categories.tolist()
        hasher.update(f"CATS:{len(cats)}[".encode("ascii"))
        for cat in cats:
            _feed_scalar_value(hasher, cat)
        hasher.update(b"];")
        return
    _update_length_prefixed(hasher, b"DTYPE", str(dtype).encode("utf-8"))


def _feed_index(hasher: hashlib._Hash, prefix: bytes, index: pd.Index) -> None:
    """Encode an Index or MultiIndex (type, full dtypes, names, and labels)."""
    _update_length_prefixed(
        hasher, prefix + b"_TYPE", type(index).__qualname__.encode("utf-8")
    )
    if isinstance(index, pd.MultiIndex):
        hasher.update(prefix + f"_LEVELS:{len(index.dtypes)}[".encode("ascii"))
        for lvl_dtype in index.dtypes:
            _feed_dtype(hasher, lvl_dtype)
        hasher.update(b"];")
    else:
        hasher.update(prefix + b"_DTYPE:")
        _feed_dtype(hasher, index.dtype)
    _feed_scalar_value(hasher, index.names)
    for label in index.tolist():
        _feed_scalar_value(hasher, label)


def _digest_dataframe(df: pd.DataFrame) -> str:
    """Compute a deterministic SHA-256 hex digest of a DataFrame's axes, schema, and data."""
    hasher = hashlib.sha256()
    hasher.update(f"SHAPE:{len(df)}x{len(df.columns)};".encode("ascii"))
    _feed_index(hasher, b"COLS", df.columns)
    for idx in range(len(df.columns)):
        _feed_dtype(hasher, df.iloc[:, idx].dtype)
    _feed_index(hasher, b"IDX", df.index)
    for col_idx in range(len(df.columns)):
        hasher.update(f"COL:{col_idx}[".encode("ascii"))
        for cell in df.iloc[:, col_idx].tolist():
            _feed_scalar_value(hasher, cell)
        hasher.update(b"];")
    return hasher.hexdigest()


def _hash_file_streaming(file_path: Path) -> str:
    """Compute SHA-256 of a local file in fixed-size streaming chunks."""
    if not file_path.exists():
        raise SourceUnavailableError(
            f"Source file not found: '{file_path}'",
            source=str(file_path),
        )
    if file_path.is_dir():
        raise SourceUnavailableError(
            f"Source path is a directory: '{file_path}'",
            source=str(file_path),
        )
    hasher = hashlib.sha256()
    try:
        with file_path.open("rb") as handle:
            while chunk := handle.read(_HASH_CHUNK_BYTES):
                hasher.update(chunk)
    except OSError as exc:
        raise SourceUnavailableError(
            f"Unable to read source file '{file_path}'",
            source=str(file_path),
        ) from exc
    return hasher.hexdigest()


# ---------------------------------------------------------------------------
# Source resolution and kadi.io dispatch
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _ResolvedSource:
    """Normalized source descriptor computed before cache lookup."""

    kind: _SourceKind
    source_id: str
    source_digest: str
    raw_path: str | None
    dataframe: pd.DataFrame | None


def _extract_url_scheme(raw: str) -> str | None:
    """Return lowercase URI scheme if ``raw`` starts with ``scheme://``."""
    match = _URL_SCHEME_RE.match(raw.strip())
    return match.group(1).lower() if match is not None else None


def _normalize_https_url(
    raw_url: str,
) -> tuple[str, str, tuple[tuple[str, str], ...]]:
    """Validate and normalize an HTTPS URL, stripping query strings from persisted IDs.

    Returns ``(request_url, safe_source_id, sorted_query_pairs)`` where
    ``safe_source_id`` excludes credentials, query strings, and fragments (CC-15).
    """
    cleaned = raw_url.strip()
    try:
        parsed = urlsplit(cleaned)
        _ = parsed.port
    except ValueError as exc:
        raise ValidationError("Invalid API URL", argument="source") from exc
    if parsed.username is not None or parsed.password is not None:
        raise ValidationError(
            "API URL must not contain embedded credentials",
            argument="source",
        )
    if not parsed.hostname:
        raise ValidationError("API URL must include a hostname", argument="source")
    query_pairs = parse_qsl(parsed.query, keep_blank_values=True)
    for q_key, _ in query_pairs:
        if _is_sensitive_key(q_key):
            raise ValidationError(
                f"API URL query must not contain sensitive parameter '{q_key}'",
                argument="source",
            )
    netloc = parsed.hostname.lower()
    if parsed.port is not None:
        netloc = f"{netloc}:{parsed.port}"
    request_url = urlunsplit(("https", netloc, parsed.path, parsed.query, ""))
    safe_source_id = urlunsplit(("https", netloc, parsed.path, "", ""))
    return (request_url, safe_source_id, tuple(sorted(query_pairs)))


def _validate_read_params(
    source_kind: _SourceKind,
    read_params: Mapping[str, object] | None,
) -> Mapping[str, object]:
    """Validate ``read_params`` against the target reader's public parameter allowlist."""
    if read_params is None:
        return MappingProxyType({})
    if not isinstance(read_params, Mapping):
        raise ValidationError("read_params must be a mapping", argument="read_params")
    if source_kind == "dataframe":
        if len(read_params) > 0:
            raise ValidationError(
                "read_params is not applicable when source is a DataFrame",
                argument="read_params",
            )
        return MappingProxyType({})
    allowed = _READER_ALLOWED_PARAMS[source_kind]
    frozen: dict[str, object] = {}
    for key, value in read_params.items():
        if not isinstance(key, str):
            raise ValidationError(
                "read_params keys must be strings",
                argument="read_params",
            )
        if _is_sensitive_key(key):
            raise ValidationError(
                f"read_params must not contain sensitive key '{key}'",
                argument="read_params",
            )
        if key not in allowed:
            raise ValidationError(
                f"Unsupported read_params key '{key}' for source format '{source_kind}'",
                argument="read_params",
            )
        frozen[key] = _freeze_json_value(value, argument="read_params")
    _reject_secret_keys(frozen, argument="read_params")
    return MappingProxyType(frozen)


def _resolve_api_source(
    raw: str,
    scheme: str,
    *,
    cache: PipelineCachePort | None,
    client: HttpRequester | None,
    token: str | None,
    source_digest: str | None,
) -> _ResolvedSource:
    """Resolve and validate an HTTPS API source (T10-C2 Option 2A, CC-15)."""
    if scheme == "http":
        raise ConfigurationError(
            "Pipeline API sources must use HTTPS",
            key="url",
        )
    if scheme != "https":
        raise ValidationError(
            f"Unsupported URL scheme '{scheme}'",
            argument="source",
        )
    request_url, safe_source_id, query_pairs = _normalize_https_url(raw)
    if client is None:
        raise ValidationError(
            "client is required when source is an HTTPS URL",
            argument="client",
        )
    if token is not None and (not isinstance(token, str) or not token.strip()):
        raise ValidationError("token must be a non-empty string", argument="token")
    if source_digest is not None:
        base_digest = _validate_non_empty_str(source_digest, argument="source_digest")
    elif cache is not None:
        raise ValidationError(
            "source_digest is required when caching an HTTPS API source",
            argument="source_digest",
        )
    else:
        base_digest = hashlib.sha256(safe_source_id.encode("utf-8")).hexdigest()
    if query_pairs:
        query_payload = json.dumps(
            {"source_digest": base_digest, "query": list(query_pairs)},
            separators=(",", ":"),
            ensure_ascii=True,
        )
        clean_digest = hashlib.sha256(query_payload.encode("utf-8")).hexdigest()
    else:
        clean_digest = base_digest
    return _ResolvedSource(
        kind="api",
        source_id=safe_source_id,
        source_digest=clean_digest,
        raw_path=request_url,
        dataframe=None,
    )


def _resolve_local_source(
    raw: str,
    *,
    client: HttpRequester | None,
    token: str | None,
    source_digest: str | None,
) -> _ResolvedSource:
    """Resolve a local file source and compute its streaming SHA-256 digest."""
    if client is not None:
        raise ValidationError(
            "client is only valid for HTTPS API sources",
            argument="client",
        )
    if token is not None:
        raise ValidationError(
            "token is only valid for HTTPS API sources",
            argument="token",
        )
    if source_digest is not None:
        raise ValidationError(
            "source_digest is only valid for HTTPS API sources",
            argument="source_digest",
        )
    file_path = Path(raw)
    kind = _EXTENSION_TO_SOURCE_KIND.get(file_path.suffix.lower())
    if kind is None:
        raise ValidationError(
            f"Unsupported file extension '{file_path.suffix or '(none)'}'",
            argument="source",
        )
    digest = _hash_file_streaming(file_path)
    resolved_path = str(file_path.resolve())
    return _ResolvedSource(
        kind=kind,
        source_id=resolved_path,
        source_digest=digest,
        raw_path=resolved_path,
        dataframe=None,
    )


def _resolve_source(
    source: PathInput | pd.DataFrame,
    *,
    cache: PipelineCachePort | None,
    client: HttpRequester | None,
    token: str | None,
    source_digest: str | None,
) -> _ResolvedSource:
    """Validate and resolve a DataFrame, local path, or HTTPS URL source."""
    if isinstance(source, pd.DataFrame):
        if client is not None:
            raise ValidationError(
                "client is only valid for HTTPS API sources",
                argument="client",
            )
        if token is not None:
            raise ValidationError(
                "token is only valid for HTTPS API sources",
                argument="token",
            )
        if source_digest is not None:
            raise ValidationError(
                "source_digest is only valid for HTTPS API sources",
                argument="source_digest",
            )
        return _ResolvedSource(
            kind="dataframe",
            source_id="dataframe",
            source_digest=_digest_dataframe(source),
            raw_path=None,
            dataframe=source,
        )
    if not isinstance(source, (str, os.PathLike)):
        raise ValidationError(
            "source must be a pandas.DataFrame, local path, or HTTPS URL",
            argument="source",
        )
    raw = os.fspath(source)
    if not isinstance(raw, str) or not raw.strip():
        raise ValidationError(
            "source must be a non-empty path or URL",
            argument="source",
        )
    scheme = _extract_url_scheme(raw)
    if scheme is not None:
        return _resolve_api_source(
            raw,
            scheme,
            cache=cache,
            client=client,
            token=token,
            source_digest=source_digest,
        )
    return _resolve_local_source(
        raw,
        client=client,
        token=token,
        source_digest=source_digest,
    )


def _load_source_dataframe(
    resolved: _ResolvedSource,
    *,
    read_params: Mapping[str, object],
    client: HttpRequester | None,
    token: str | None,
) -> pd.DataFrame:
    """Load the input DataFrame via public ``kadi.io`` readers or copy an in-memory DataFrame."""
    if resolved.kind == "dataframe":
        assert resolved.dataframe is not None
        return _copy_dataframe(resolved.dataframe)
    import kadi.io as kadi_io

    assert resolved.raw_path is not None
    kwargs = cast(dict[str, object], _thaw_for_call(read_params))
    if resolved.kind == "csv":
        return kadi_io.read_csv(resolved.raw_path, **kwargs)  # type: ignore[arg-type]
    if resolved.kind == "excel":
        return kadi_io.read_excel(resolved.raw_path, **kwargs)  # type: ignore[arg-type]
    if resolved.kind == "json":
        return kadi_io.read_json(resolved.raw_path, **kwargs)  # type: ignore[arg-type]
    if resolved.kind == "netcdf":
        return kadi_io.read_netcdf(resolved.raw_path, **kwargs)  # type: ignore[arg-type]
    assert client is not None
    return kadi_io.read_api(
        resolved.raw_path,
        client=client,
        token=token,
        **kwargs,  # type: ignore[arg-type]
    )


# ---------------------------------------------------------------------------
# Step execution and cached report reconstruction
# ---------------------------------------------------------------------------


def _redact_message(message: str, *, token: str | None) -> str:
    """Ensure ``token`` never appears verbatim in a step error message (CC-15)."""
    if token and token in message:
        return message.replace(token, "[REDACTED]")
    return message


def _dispatch_step(
    step: PipelineStep,
    df: pd.DataFrame,
) -> tuple[pd.DataFrame, ValidationReport | None]:
    """Execute one allowlisted step and return ``(next_df, validation_report)``."""
    spec = _ALLOWLIST[(step.kind, step.operation)]
    kwargs = cast(dict[str, object], _thaw_for_call(step.params))
    raw_result = spec.fn(df, **kwargs)

    if step.kind == "clean":
        if isinstance(raw_result, OutlierResult):
            return (raw_result.cleaned, None)
        if isinstance(raw_result, tuple):
            return (cast(pd.DataFrame, raw_result[0]), None)
        return (cast(pd.DataFrame, raw_result), None)

    if step.kind == "normalize":
        return (cast(pd.DataFrame, raw_result), None)

    # kind == "validate"
    if isinstance(raw_result, CheckResult):
        report = ValidationReport(
            ok=raw_result.passed,
            checks=(raw_result,),
            quality_score=None,
        )
        return (df, report)
    if isinstance(raw_result, QualityScore):
        report = ValidationReport(ok=True, checks=(), quality_score=raw_result)
        return (df, report)
    _, val_report = cast(tuple[bool, ValidationReport], raw_result)
    return (df, val_report)


def _build_validation_failure_message(
    step_name: str,
    report: ValidationReport,
) -> str:
    """Build a safe, deterministic error message for a failed validation step."""
    failed_checks = [check.name for check in report.checks if not check.passed]
    if failed_checks:
        joined = ", ".join(failed_checks)
        return f"Validation step '{step_name}' failed checks: {joined}"
    return f"Validation step '{step_name}' failed"


def _execute_step(
    step: PipelineStep,
    current_df: pd.DataFrame,
    *,
    token: str | None,
) -> tuple[pd.DataFrame, StepReport, bool | None]:
    """Execute a single step applying ``step.on_error`` policy (T10-C1, T10-C4)."""
    step_name = f"{step.kind}.{step.operation}"
    rows_in = len(current_df)
    try:
        next_df, val_report = _dispatch_step(step, current_df)
    except KadiError as exc:
        if step.on_error == "raise":
            raise
        safe_msg = _redact_message(str(exc), token=token)
        failed_step = StepReport(
            name=step_name,
            status="failed",
            rows_in=rows_in,
            rows_out=rows_in,
            error_type=type(exc).__name__,
            error_message=safe_msg,
            validation=None,
        )
        val_flag = False if step.kind == "validate" else None
        return (current_df, failed_step, val_flag)

    if val_report is not None and not val_report.ok:
        failure_msg = _build_validation_failure_message(step_name, val_report)
        if step.on_error == "raise":
            raise DataError(failure_msg)
        failed_val = StepReport(
            name=step_name,
            status="failed",
            rows_in=rows_in,
            rows_out=rows_in,
            error_type="DataError",
            error_message=failure_msg,
            validation=val_report,
        )
        return (current_df, failed_val, False)

    succeeded = StepReport(
        name=step_name,
        status="succeeded",
        rows_in=rows_in,
        rows_out=len(next_df),
        validation=val_report,
    )
    val_flag = True if step.kind == "validate" else None
    return (next_df, succeeded, val_flag)


def _require_strict_bool(value: object) -> bool:
    """Validate that ``value`` is strictly a ``bool``."""
    if not isinstance(value, bool):
        raise ValueError("expected boolean metadata value")
    return value


def _require_non_negative_int(value: object) -> int:
    """Validate that ``value`` is strictly a non-boolean integer ``>= 0``."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError("expected non-negative integer metadata value")
    return value


def _require_finite_float(value: object) -> float:
    """Validate that ``value`` is a finite non-boolean number."""
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
    ):
        raise ValueError("expected finite numeric metadata value")
    return float(value)


def _require_non_empty_meta_str(value: object) -> str:
    """Validate that ``value`` is a non-empty string."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("expected non-empty string metadata value")
    return value


def _require_optional_meta_str(value: object) -> str | None:
    """Validate that ``value`` is ``None`` or a string."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("expected optional string metadata value")
    return value


def _parse_check_result_meta(item: object) -> CheckResult:
    """Strictly validate and reconstruct one :class:`CheckResult` from cache metadata."""
    if not isinstance(item, Mapping):
        raise ValueError("check entry must be a mapping")
    raw_rows = item["failing_rows"]
    raw_msgs = item["messages"]
    if not isinstance(raw_rows, list) or not isinstance(raw_msgs, list):
        raise ValueError("check lists must be lists")
    return CheckResult(
        name=_require_non_empty_meta_str(item["name"]),
        passed=_require_strict_bool(item["passed"]),
        failing_rows=tuple(_require_non_negative_int(r) for r in raw_rows),
        messages=tuple(_require_non_empty_meta_str(m) for m in raw_msgs),
    )


def _validation_report_from_dict(raw: object) -> ValidationReport | None:
    """Strictly reconstruct a :class:`ValidationReport` from cached JSON metadata."""
    if raw is None:
        return None
    if not isinstance(raw, Mapping):
        raise ValueError("validation metadata must be a mapping")
    raw_checks = raw["checks"]
    if not isinstance(raw_checks, list):
        raise ValueError("checks metadata must be a list")
    checks = tuple(_parse_check_result_meta(item) for item in raw_checks)
    raw_qs = raw.get("quality_score")
    qs: QualityScore | None = None
    if raw_qs is not None:
        if not isinstance(raw_qs, Mapping):
            raise ValueError("quality_score metadata must be a mapping")
        qs = QualityScore(
            completeness=_require_finite_float(raw_qs["completeness"]),
            consistency=_require_finite_float(raw_qs["consistency"]),
            accuracy=_require_finite_float(raw_qs["accuracy"]),
            overall=_require_finite_float(raw_qs["overall"]),
        )
    return ValidationReport(
        ok=_require_strict_bool(raw["ok"]),
        checks=checks,
        quality_score=qs,
    )


def _parse_step_report_meta(item: object) -> StepReport:
    """Strictly validate and reconstruct one :class:`StepReport` from cache metadata."""
    if not isinstance(item, Mapping):
        raise ValueError("step metadata must be a mapping")
    status = item["status"]
    if not isinstance(status, str) or status not in _VALID_STEP_STATUSES:
        raise ValueError("invalid step status metadata")
    return StepReport(
        name=_require_non_empty_meta_str(item["name"]),
        status=cast(StepStatus, status),
        rows_in=_require_non_negative_int(item["rows_in"]),
        rows_out=_require_non_negative_int(item["rows_out"]),
        error_type=_require_optional_meta_str(item.get("error_type")),
        error_message=_require_optional_meta_str(item.get("error_message")),
        validation=_validation_report_from_dict(item.get("validation")),
    )


def _report_from_cache_metadata(
    metadata: Mapping[str, object],
    *,
    expected_version: str,
    expected_source: str,
    expected_fingerprint: str,
) -> PipelineReport | None:
    """Strictly validate and reconstruct a cached :class:`PipelineReport` or return ``None``."""
    try:
        version = _require_non_empty_meta_str(metadata["pipeline_version"])
        source = _require_non_empty_meta_str(metadata["source"])
        fingerprint = _require_non_empty_meta_str(metadata["fingerprint"])
        if (
            version != expected_version
            or source != expected_source
            or fingerprint != expected_fingerprint
        ):
            raise ValueError("cached report identity does not match expected execution")

        raw_steps = metadata["steps"]
        if not isinstance(raw_steps, list):
            raise ValueError("steps metadata must be a list")
        steps = tuple(_parse_step_report_meta(item) for item in raw_steps)

        raw_val_ok = metadata.get("validation_ok")
        val_ok = None if raw_val_ok is None else _require_strict_bool(raw_val_ok)
        return PipelineReport(
            pipeline_version=version,
            source=source,
            fingerprint=fingerprint,
            cache_hit=True,
            input_rows=_require_non_negative_int(metadata["input_rows"]),
            output_rows=_require_non_negative_int(metadata["output_rows"]),
            steps=steps,
            validation_ok=val_ok,
        )
    except (KeyError, TypeError, ValueError):
        logger.warning(
            "Malformed or mismatched pipeline cache metadata for fingerprint '%s'; "
            "ignoring cache hit.",
            expected_fingerprint,
        )
        return None


def _validate_cache_options(
    cache: PipelineCachePort | None,
    cache_ttl_s: float | None,
) -> None:
    """Validate optional cache adapter and TTL arguments up front (CC-02)."""
    if cache is not None and (
        not callable(getattr(cache, "get_dataframe", None))
        or not callable(getattr(cache, "set_dataframe", None))
    ):
        raise ValidationError(
            "cache must implement PipelineCachePort (get_dataframe and set_dataframe)",
            argument="cache",
        )
    if cache_ttl_s is not None and (
        isinstance(cache_ttl_s, bool)
        or not isinstance(cache_ttl_s, (int, float))
        or not math.isfinite(float(cache_ttl_s))
        or float(cache_ttl_s) <= 0.0
    ):
        raise ValidationError(
            "cache_ttl_s must be None or a finite number > 0",
            argument="cache_ttl_s",
        )


class Pipeline:
    """Declarative, reproducible, cache-aware data processing pipeline (FR-DA-40 to FR-DA-44).

    Args:
        steps: Ordered sequence of :class:`PipelineStep` definitions.
        name: Human-readable non-empty pipeline name (default ``"pipeline"``).

    Raises:
        ValidationError: If ``name`` is blank or ``steps`` is not a sequence
            of :class:`PipelineStep` instances.

    Example:
        >>> import pandas as pd
        >>> pipe = Pipeline(
        ...     steps=[
        ...         PipelineStep("normalize", "snake_case_columns"),
        ...         PipelineStep("clean", "drop_duplicates"),
        ...     ],
        ...     name="harvest_cleanup",
        ... )
        >>> df = pd.DataFrame({"Crop Name": ["maize", "maize"], "Price": [250, 250]})
        >>> res = pipe.run(df)
        >>> (list(res.data.columns), len(res.data), res.report.cache_hit)
        (['crop_name', 'price'], 1, False)
    """

    SCHEMA_VERSION: str = "2.0.0"

    def __init__(
        self,
        steps: Sequence[PipelineStep],
        *,
        name: str = "pipeline",
    ) -> None:
        """Initialize an immutable pipeline from validated :class:`PipelineStep` objects."""
        self._name = _validate_non_empty_str(name, argument="name")
        if isinstance(steps, (str, bytes, bytearray)) or not isinstance(
            steps, Sequence
        ):
            raise ValidationError(
                "steps must be a sequence of PipelineStep instances",
                argument="steps",
            )
        validated_steps: list[PipelineStep] = []
        for item in steps:
            if not isinstance(item, PipelineStep):
                raise ValidationError(
                    "Each element of steps must be a PipelineStep instance",
                    argument="steps",
                )
            validated_steps.append(item)
        self._steps: tuple[PipelineStep, ...] = tuple(validated_steps)

    @property
    def name(self) -> str:
        """Return the pipeline name."""
        return self._name

    @property
    def steps(self) -> tuple[PipelineStep, ...]:
        """Return the immutable tuple of configured :class:`PipelineStep` objects."""
        return self._steps

    def __eq__(self, other: object) -> bool:
        """Compare pipelines by schema version, name, and ordered steps."""
        if not isinstance(other, Pipeline):
            return NotImplemented
        return (
            self.SCHEMA_VERSION == other.SCHEMA_VERSION
            and self._name == other._name
            and self._steps == other._steps
        )

    def __repr__(self) -> str:
        """Return a concise, secret-free representation of this pipeline."""
        return f"Pipeline(name={self._name!r}, steps={len(self._steps)})"

    def to_dict(self) -> dict[str, object]:
        """Serialize this pipeline into its canonical versioned dictionary (FR-DA-42)."""
        return {
            "schema_version": self.SCHEMA_VERSION,
            "name": self._name,
            "steps": [step.to_dict() for step in self._steps],
        }

    @classmethod
    def from_dict(cls, config: Mapping[str, object]) -> Pipeline:
        """Deserialize and strictly validate a :class:`Pipeline` from a dictionary (FR-DA-42).

        Raises:
            ValidationError: If ``config`` contains unknown keys, an unsupported
                ``schema_version``, invalid ``name``, or invalid step definitions.
        """
        if not isinstance(config, Mapping):
            raise ValidationError("config must be a mapping", argument="config")
        unknown = set(config.keys()) - _PIPELINE_DICT_KEYS
        if unknown:
            raise ValidationError(
                f"Unknown Pipeline config keys: {sorted(k for k in unknown)}",
                argument="config",
            )
        schema_version = config.get("schema_version")
        if schema_version != cls.SCHEMA_VERSION:
            raise ValidationError(
                f"Unsupported schema_version '{schema_version}'; expected '{cls.SCHEMA_VERSION}'",
                argument="config",
            )
        raw_steps = config.get("steps")
        if isinstance(raw_steps, (str, bytes, bytearray)) or not isinstance(
            raw_steps, Sequence
        ):
            raise ValidationError("steps must be a sequence", argument="config")
        parsed_steps = [
            PipelineStep.from_dict(cast(Mapping[str, object], entry))
            for entry in raw_steps
        ]
        name = config.get("name", "pipeline")
        return cls(steps=parsed_steps, name=cast(str, name))

    def fingerprint(
        self,
        *,
        source_id: str,
        source_digest: str,
        read_params: Mapping[str, object] | None = None,
    ) -> str:
        """Compute the deterministic SHA-256 fingerprint for a pipeline execution (FR-DA-44).

        Args:
            source_id: Normalized non-empty source identifier.
            source_digest: Deterministic digest of the source content.
            read_params: Optional JSON-compatible reader parameters (never secrets).

        Returns:
            64-character lowercase hexadecimal SHA-256 digest.
        """
        clean_source_id = _validate_non_empty_str(source_id, argument="source_id")
        clean_digest = _validate_non_empty_str(source_digest, argument="source_digest")
        normalized_read_params: dict[str, object] = {}
        if read_params is not None:
            if not isinstance(read_params, Mapping):
                raise ValidationError(
                    "read_params must be a mapping",
                    argument="read_params",
                )
            frozen_rp = _freeze_json_value(read_params, argument="read_params")
            assert isinstance(frozen_rp, Mapping)
            _reject_secret_keys(frozen_rp, argument="read_params")
            normalized_read_params = cast(dict[str, object], _thaw_for_json(frozen_rp))

        payload = {
            "schema_version": self.SCHEMA_VERSION,
            "source_id": clean_source_id,
            "source_digest": clean_digest,
            "read_params": normalized_read_params,
            "steps": [step.to_dict() for step in self._steps],
        }
        canonical = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
            allow_nan=False,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def run(
        self,
        source: PathInput | pd.DataFrame,
        *,
        read_params: Mapping[str, object] | None = None,
        cache: PipelineCachePort | None = None,
        cache_ttl_s: float | None = None,
        client: HttpRequester | None = None,
        token: str | None = None,
        source_digest: str | None = None,
    ) -> PipelineResult:
        """Execute the pipeline on a local file, HTTPS URL, or DataFrame (FR-DA-40 to FR-DA-44).

        Args:
            source: Local file path (``.csv``, ``.xlsx``, ``.xls``, ``.json``,
                ``.nc``, ``.netcdf``), HTTPS API URL, or in-memory ``pd.DataFrame``.
            read_params: Optional reader keyword arguments forwarded to the
                matching ``kadi.io`` reader (must not contain secrets).
            cache: Optional :class:`PipelineCachePort` (for example
                ``kadi.cache.CacheStorePipelineAdapter``).
            cache_ttl_s: Optional cache TTL in seconds (``None`` for no expiry).
            client: Injected :class:`HttpRequester` required for HTTPS API sources.
            token: Optional Bearer token for HTTPS API sources (strictly excluded
                from fingerprints, cache keys, reports, and logs).
            source_digest: Explicit content/version digest for HTTPS API sources
                (mandatory when ``cache`` is provided for an HTTPS URL).

        Returns:
            A :class:`PipelineResult` pairing the processed DataFrame with its
            immutable :class:`PipelineReport`.
        """
        _validate_cache_options(cache, cache_ttl_s)
        resolved = _resolve_source(
            source,
            cache=cache,
            client=client,
            token=token,
            source_digest=source_digest,
        )
        validated_read_params = _validate_read_params(resolved.kind, read_params)
        fp = self.fingerprint(
            source_id=resolved.source_id,
            source_digest=resolved.source_digest,
            read_params=validated_read_params,
        )

        if cache is not None:
            cached = cache.get_dataframe(
                _CACHE_NAMESPACE,
                fp,
                expected_schema_version=self.SCHEMA_VERSION,
            )
            if cached is not None:
                cached_df, cached_meta = cached
                cached_report = _report_from_cache_metadata(
                    cached_meta,
                    expected_version=self.SCHEMA_VERSION,
                    expected_source=resolved.source_id,
                    expected_fingerprint=fp,
                )
                if cached_report is not None:
                    return PipelineResult(
                        data=_copy_dataframe(cached_df),
                        report=cached_report,
                    )

        current_df = _load_source_dataframe(
            resolved,
            read_params=validated_read_params,
            client=client,
            token=token,
        )
        input_rows = len(current_df)
        step_reports: list[StepReport] = []
        validation_ok: bool | None = None

        for step in self._steps:
            current_df, step_report, val_flag = _execute_step(
                step,
                current_df,
                token=token,
            )
            step_reports.append(step_report)
            if val_flag is not None:
                validation_ok = (
                    val_flag if validation_ok is None else (validation_ok and val_flag)
                )

        report = PipelineReport(
            pipeline_version=self.SCHEMA_VERSION,
            source=resolved.source_id,
            fingerprint=fp,
            cache_hit=False,
            input_rows=input_rows,
            output_rows=len(current_df),
            steps=tuple(step_reports),
            validation_ok=validation_ok,
        )

        if cache is not None:
            cache.set_dataframe(
                _CACHE_NAMESPACE,
                fp,
                current_df,
                report.to_dict(),
                schema_version=self.SCHEMA_VERSION,
                source=resolved.source_id,
                simulated=False,
                fetched_at_utc=datetime.now(UTC),
                ttl_s=float(cache_ttl_s) if cache_ttl_s is not None else None,
            )

        return PipelineResult(data=current_df, report=report)
