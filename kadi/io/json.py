"""JSON reader and writer for KadiPy 2.0.0.

Provides purely functional JSON file reading (with optional recursive dictionary
flattening) and writing across the four contractual orientations (``records``,
``index``, ``columns``, ``values``) conforming to ``FR-IO-20`` through
``FR-IO-23`` and ``docs/specifications/contracts/io-contracts.md``.
"""

from __future__ import annotations

import json
import logging
import math
import os
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal

import pandas as pd

from kadi.errors import DataError, SourceUnavailableError, ValidationError

__all__ = [
    "JsonOrient",
    "read_json",
    "write_json",
]

type PathInput = str | os.PathLike[str]
type JsonOrient = Literal["records", "index", "columns", "values"]

logger = logging.getLogger("kadi.io.json")

_VALID_ORIENTS: frozenset[str] = frozenset({"records", "index", "columns", "values"})


def _validate_json_path(path: PathInput) -> Path:
    """Validate a caller-supplied ``.json`` path before filesystem access."""
    if not isinstance(path, (str, os.PathLike)):
        raise ValidationError(
            "path must be a string or os.PathLike[str]",
            argument="path",
        )
    raw = os.fspath(path)
    if not isinstance(raw, str) or not raw.strip():
        raise ValidationError(
            "path must be a non-empty string path",
            argument="path",
        )
    file_path = Path(raw)
    if file_path.suffix.lower() != ".json":
        raise ValidationError(
            f"Unsupported JSON file extension '{file_path.suffix or '(none)'}'. "
            "Expected '.json'.",
            argument="path",
        )
    return file_path


def _validate_read_args(flatten: object, sep: object) -> tuple[bool, str]:
    """Validate ``flatten`` and ``sep`` arguments for ``read_json``."""
    if not isinstance(flatten, bool):
        raise ValidationError("flatten must be a boolean", argument="flatten")
    if not isinstance(sep, str) or sep == "":
        raise ValidationError("sep must be a non-empty string", argument="sep")
    return (flatten, sep)


def _validate_write_args(
    data: object,
    orient: object,
    indent: object,
    create_parents: object,
) -> tuple[pd.DataFrame, JsonOrient, int | None, bool]:
    """Validate all non-path arguments for ``write_json``."""
    if not isinstance(data, pd.DataFrame):
        raise ValidationError("data must be a pandas.DataFrame", argument="data")
    if not isinstance(orient, str) or orient not in _VALID_ORIENTS:
        raise ValidationError(
            f"orient must be one of {sorted(_VALID_ORIENTS)}",
            argument="orient",
        )
    if indent is not None and (
        isinstance(indent, bool) or not isinstance(indent, int) or indent < 0
    ):
        raise ValidationError(
            "indent must be None or a non-negative integer",
            argument="indent",
        )
    if not isinstance(create_parents, bool):
        raise ValidationError(
            "create_parents must be a boolean",
            argument="create_parents",
        )
    validated_orient: JsonOrient = orient  # type: ignore[assignment]
    return (data, validated_orient, indent, create_parents)


def _ensure_readable_file(file_path: Path) -> None:
    """Verify ``file_path`` exists and is not a directory."""
    if not file_path.exists():
        raise SourceUnavailableError(
            f"JSON file not found: '{file_path}'",
            source=str(file_path),
        )
    if file_path.is_dir():
        raise SourceUnavailableError(
            f"Expected a JSON file but got a directory: '{file_path}'",
            source=str(file_path),
        )


def _ensure_writable_parent(file_path: Path, *, create_parents: bool) -> None:
    """Ensure the target path is writable and its parent exists."""
    if file_path.exists() and file_path.is_dir():
        raise SourceUnavailableError(
            f"Cannot write JSON to directory path: '{file_path}'",
            source=str(file_path),
        )
    parent = file_path.parent
    if not parent.exists():
        if not create_parents:
            raise SourceUnavailableError(
                f"Parent directory does not exist: '{parent}'",
                source=str(file_path),
            )
        try:
            parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise SourceUnavailableError(
                f"Unable to create parent directory '{parent}'",
                source=str(file_path),
            ) from exc


def _no_duplicate_keys_hook(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject duplicate keys within a single JSON object."""
    obj: dict[str, Any] = {}
    for key, value in pairs:
        if key in obj:
            raise DataError("Duplicate key detected within a JSON object")
        obj[key] = value
    return obj


def _reject_non_standard_constant(token: str) -> Any:
    """Reject non-RFC 8259 JSON constants such as NaN and Infinity."""
    raise DataError(f"Non-standard JSON constant '{token}' is not allowed")


def _load_json_document(file_path: Path) -> Any:
    """Read UTF-8 bytes strictly and parse an RFC 8259 JSON document."""
    try:
        raw_bytes = file_path.read_bytes()
    except OSError as exc:
        raise SourceUnavailableError(
            f"Unable to read JSON file '{file_path}'",
            source=str(file_path),
        ) from exc

    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise DataError(f"Invalid UTF-8 encoding in JSON file '{file_path}'") from exc

    if not text.strip():
        raise DataError(f"JSON file '{file_path}' is empty")

    try:
        return json.loads(
            text,
            object_pairs_hook=_no_duplicate_keys_hook,
            parse_constant=_reject_non_standard_constant,
        )
    except DataError:
        raise
    except (json.JSONDecodeError, RecursionError) as exc:
        raise DataError(f"Malformed JSON document in '{file_path}'") from exc


def _extract_records(document: Any) -> list[dict[str, Any]]:
    """Validate JSON root structure and normalize to a list of record dicts."""
    if isinstance(document, dict):
        return [document]
    if isinstance(document, list):
        for item in document:
            if not isinstance(item, dict):
                raise DataError(
                    "JSON array root must contain only JSON objects (records)"
                )
        return document
    raise ValidationError(
        "JSON root must be an object or an array of objects",
        argument="path",
    )


def _flatten_record(record: dict[str, Any], *, sep: str) -> dict[str, Any]:
    """Flatten nested dictionaries iteratively without mutating ``record``.

    Lists (including lists of dictionaries) are preserved as atomic cell values.
    Empty nested dictionaries are preserved as ``{}``. Collisions between
    distinct paths producing the same flattened column name raise ``DataError``.
    """
    flattened: dict[str, Any] = {}
    stack: list[tuple[str, Any]] = list(reversed(list(record.items())))

    while stack:
        key_path, value = stack.pop()
        if isinstance(value, dict) and value:
            for sub_key, sub_val in reversed(list(value.items())):
                stack.append((f"{key_path}{sep}{sub_key}", sub_val))
            continue

        if key_path in flattened:
            raise DataError(
                "Flattening collision: multiple JSON paths map to the same column"
            )
        flattened[key_path] = {} if isinstance(value, dict) else value

    return flattened


def _records_to_dataframe(rows: list[dict[str, Any]]) -> pd.DataFrame:
    """Assemble flattened or unflattened record dicts into a ``DataFrame``."""
    if not rows:
        return pd.DataFrame()

    columns: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for col in row:
            if col not in seen:
                seen.add(col)
                columns.append(col)

    if not columns:
        return pd.DataFrame(index=pd.RangeIndex(len(rows)))

    column_data: dict[str, list[Any]] = {
        col: [row.get(col, None) for row in rows] for col in columns
    }
    return pd.DataFrame(column_data, columns=columns)


def _validate_unique_str_labels(
    labels: pd.Index[Any],
    *,
    kind: str,
    orient: JsonOrient,
) -> list[str]:
    """Convert index or column labels to unique JSON object string keys."""
    str_labels: list[str] = []
    seen: set[str] = set()
    for label in labels.tolist():
        key = str(label)
        if key in seen:
            raise DataError(
                f"Duplicate or colliding {kind} labels cannot be represented "
                f"in JSON orient '{orient}'"
            )
        seen.add(key)
        str_labels.append(key)
    return str_labels


def _to_json_scalar(value: object) -> Any:
    """Convert a scalar value (including NumPy/pandas types) to JSON-native form."""
    if value is None or value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if math.isnan(value):
            return None
        if not math.isfinite(value):
            raise DataError(
                "Non-finite float values cannot be serialized to strict JSON"
            )
        return value
    if isinstance(value, str):
        return value
    if isinstance(value, pd.Timestamp):
        return None if pd.isna(value) else value.isoformat()
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    raise DataError(
        f"Unsupported value type '{type(value).__name__}' for JSON serialization"
    )


def _to_json_value(value: object) -> Any:
    """Recursively convert a DataFrame cell value into a strict JSON structure."""
    if isinstance(value, list):
        return [_to_json_value(item) for item in value]
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for k, v in value.items():
            if not isinstance(k, str):
                raise DataError(
                    "Nested dictionaries must have string keys for JSON serialization"
                )
            result[k] = _to_json_value(v)
        return result

    item_fn = getattr(value, "item", None)
    if callable(item_fn):
        native = item_fn()
        if native is not value:
            return _to_json_value(native)

    return _to_json_scalar(value)


def _serialize_dataframe(data: pd.DataFrame, *, orient: JsonOrient) -> Any:
    """Build the JSON-serializable Python structure for ``orient``."""
    n_rows = len(data)
    n_cols = len(data.columns)
    col_values: list[list[Any]] = [
        [_to_json_value(v) for v in data.iloc[:, j].tolist()] for j in range(n_cols)
    ]

    if orient == "values":
        return [[col_values[j][i] for j in range(n_cols)] for i in range(n_rows)]

    col_keys = _validate_unique_str_labels(data.columns, kind="column", orient=orient)
    if orient == "records":
        return [
            {col_keys[j]: col_values[j][i] for j in range(n_cols)}
            for i in range(n_rows)
        ]

    idx_keys = _validate_unique_str_labels(data.index, kind="index", orient=orient)
    if orient == "index":
        return {
            idx_keys[i]: {col_keys[j]: col_values[j][i] for j in range(n_cols)}
            for i in range(n_rows)
        }

    return {
        col_keys[j]: {idx_keys[i]: col_values[j][i] for i in range(n_rows)}
        for j in range(n_cols)
    }


def _write_bytes_atomic(file_path: Path, content: bytes) -> None:
    """Write UTF-8 bytes atomically via a temporary file in ``file_path.parent``."""
    tmp_path: Path | None = None
    replaced = False
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=file_path.parent,
            prefix=f".{file_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            handle.write(content)
        os.replace(tmp_path, file_path)
        replaced = True
    except OSError as exc:
        raise SourceUnavailableError(
            f"Unable to write JSON file '{file_path}'",
            source=str(file_path),
        ) from exc
    finally:
        if not replaced and tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass


def read_json(
    path: PathInput,
    *,
    flatten: bool = True,
    sep: str = ".",
) -> pd.DataFrame:
    """Read a JSON file containing an object or list of objects into a DataFrame.

    Args:
        path: Local path to a ``.json`` file (``str`` or ``os.PathLike[str]``).
        flatten: If ``True`` (default), recursively flatten nested dictionaries
            into column names joined by ``sep``. Nested lists remain atomic cell
            values and empty nested dictionaries are preserved as ``{}``. If
            ``False``, nested dictionaries remain cell objects.
        sep: Non-empty separator string used when ``flatten=True``. Defaults to
            ``"."``.

    Returns:
        A ``pandas.DataFrame`` with a fresh ``RangeIndex`` and columns ordered
        by first appearance across records.

    Raises:
        ValidationError: If ``path`` is invalid or does not end in ``.json``,
            if ``flatten`` or ``sep`` has an invalid type/value, or if the JSON
            root is a scalar (``FR-IO-23``).
        SourceUnavailableError: If the file does not exist, is a directory, or
            cannot be opened for reading.
        DataError: If the file is empty, not valid UTF-8, syntactically
            malformed, contains duplicate JSON keys or non-RFC 8259 constants,
            contains non-object array elements, or has flattening key collisions.

    Example:
        >>> import tempfile
        >>> from pathlib import Path
        >>> with tempfile.TemporaryDirectory() as tmp:
        ...     target = Path(tmp) / "sample.json"
        ...     _ = target.write_text('{"crop": "maize", "loc": {"lat": 9.3}}', encoding="utf-8")
        ...     df = read_json(target)
        ...     list(df.columns)
        ['crop', 'loc.lat']
    """
    file_path = _validate_json_path(path)
    validated_flatten, validated_sep = _validate_read_args(flatten, sep)
    _ensure_readable_file(file_path)

    document = _load_json_document(file_path)
    records = _extract_records(document)

    if validated_flatten:
        rows = [_flatten_record(rec, sep=validated_sep) for rec in records]
    else:
        rows = [dict(rec) for rec in records]

    df = _records_to_dataframe(rows)
    logger.debug(
        "Read JSON '%s' (%d rows, %d columns, flatten=%s)",
        file_path.name,
        len(df),
        len(df.columns),
        validated_flatten,
    )
    return df


def write_json(
    data: pd.DataFrame,
    path: PathInput,
    *,
    orient: JsonOrient = "records",
    indent: int | None = 2,
    create_parents: bool = True,
) -> Path:
    """Serialize a DataFrame to a UTF-8 JSON file using the specified orientation.

    Args:
        data: Input ``pandas.DataFrame`` (never mutated).
        path: Destination ``.json`` path (``str`` or ``os.PathLike[str]``).
        orient: JSON layout orientation: ``"records"`` (default), ``"index"``,
            ``"columns"``, or ``"values"``.
        indent: Indentation level (non-negative integer) or ``None`` for compact
            output. Defaults to ``2``.
        create_parents: If ``True`` (default), create missing parent directories.
            If ``False`` and the parent does not exist, raise
            ``SourceUnavailableError``.

    Returns:
        The resolved ``Path`` of the written ``.json`` file.

    Raises:
        ValidationError: If ``data`` is not a ``DataFrame``, ``path`` is blank
            or does not end in ``.json``, ``orient`` is unknown, ``indent`` is
            invalid or boolean, or ``create_parents`` is not a boolean.
        SourceUnavailableError: If the parent directory is missing (when
            ``create_parents=False``), ``path`` is a directory, or an OS error
            prevents writing.
        DataError: If labels collide or are duplicated for the chosen
            orientation, or if ``data`` contains non-finite floats or values
            that cannot be serialized to strict RFC 8259 JSON.

    Example:
        >>> import tempfile
        >>> from pathlib import Path
        >>> import pandas as pd
        >>> with tempfile.TemporaryDirectory() as tmp:
        ...     out = write_json(pd.DataFrame({"a": [1, 2]}), Path(tmp) / "out.json")
        ...     out.suffix
        '.json'
    """
    file_path = _validate_json_path(path)
    df, validated_orient, validated_indent, validated_create_parents = (
        _validate_write_args(data, orient, indent, create_parents)
    )

    payload = _serialize_dataframe(df, orient=validated_orient)
    try:
        serialized_bytes = json.dumps(
            payload,
            ensure_ascii=False,
            indent=validated_indent,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, RecursionError, UnicodeEncodeError) as exc:
        raise DataError(
            f"Failed to serialize DataFrame to JSON file '{file_path}'"
        ) from exc

    _ensure_writable_parent(file_path, create_parents=validated_create_parents)
    _write_bytes_atomic(file_path, serialized_bytes)

    resolved = file_path.resolve()
    logger.debug(
        "Wrote JSON '%s' (%d rows, %d columns, orient=%s)",
        resolved.name,
        len(df),
        len(df.columns),
        validated_orient,
    )
    return resolved
