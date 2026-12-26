"""Pure tabular data validation and quality scoring for KadiPy 2.0.0.

Implements ``check_schema``, ``check_ranges``, ``check_coordinates``,
``check_unique``, ``check_reference``, ``score``, and ``validate`` together
with immutable result models (``CheckResult``, ``QualityScore``, and
``ValidationReport``) conforming to ``FR-DA-20`` through ``FR-DA-26``,
``CC-02``, ``CC-03``, ``CC-11``, ``CC-15``, ``ADR-0003``,
``docs/specifications/contracts/processing-contracts.md`` (§3.2), and
``docs/specifications/contracts/dataframe-contracts.md`` (§§2.2 to 2.10).

Validation only observes and reports: every public function treats its input
``pd.DataFrame`` as immutable, performs zero implicit coercion or cleaning,
and depends internally only on ``kadi.errors``.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
import pandas as pd

from kadi.errors import DataError, ValidationError

__all__ = [
    "CheckResult",
    "LogicalType",
    "QualityScore",
    "ValidationReport",
    "check_coordinates",
    "check_ranges",
    "check_reference",
    "check_schema",
    "check_unique",
    "score",
    "validate",
]

type LogicalType = Literal["str", "int", "float", "datetime", "bool"]

logger = logging.getLogger("kadi.processing.validate")

_VALID_LOGICAL_TYPES: frozenset[str] = frozenset(
    {"str", "int", "float", "datetime", "bool"}
)
_WGS84_LAT_MIN = -90.0
_WGS84_LAT_MAX = 90.0
_WGS84_LON_MIN = -180.0
_WGS84_LON_MAX = 180.0
_DEFAULT_LAT_BOUNDS: tuple[float, float] = (6.0, 12.5)
_DEFAULT_LON_BOUNDS: tuple[float, float] = (0.7, 3.9)

_WEIGHT_COMPLETENESS = 0.40
_WEIGHT_CONSISTENCY = 0.35
_WEIGHT_ACCURACY = 0.25
_CONSISTENCY_CHECK_NAMES: frozenset[str] = frozenset({"unique", "reference"})
_ACCURACY_CHECK_NAMES: frozenset[str] = frozenset({"ranges", "coordinates"})
_NAN_AWARE_ARRAY_KINDS: frozenset[str] = frozenset({"i", "u", "f", "c", "M", "m"})
_MISSING_BUCKET_TAG: tuple[str] = ("na",)
_UNHASHABLE_BUCKET_TAG: tuple[str] = ("unhashable",)
_MAX_BUCKET_DEPTH = 8


@dataclass(frozen=True, slots=True)
class CheckResult:
    """Immutable outcome of a single validation rule (FR-DA-20 to FR-DA-24).

    Attributes:
        name: Canonical check identifier (for example ``"schema"`` or
            ``"coordinates"``).
        passed: ``True`` when no violation was detected.
        failing_rows: Sorted, deduplicated 0-based positional row indices that
            failed the check (never DataFrame index labels).
        messages: Stable English diagnostic messages without raw cell values.
    """

    name: str
    passed: bool
    failing_rows: tuple[int, ...]
    messages: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class QualityScore:
    """Immutable weighted data quality metrics in ``[0.0, 1.0]`` (FR-DA-25).

    Attributes:
        completeness: Fraction of non-missing cells across the DataFrame.
        consistency: Consistency score derived from schema/uniqueness/reference
            checks or row duplication.
        accuracy: Accuracy score derived from range/coordinate checks or finite
            numeric values.
        overall: Weighted composite score
            ``0.40 * completeness + 0.35 * consistency + 0.25 * accuracy``,
            clamped to ``[0.0, 1.0]``.
    """

    completeness: float
    consistency: float
    accuracy: float
    overall: float


@dataclass(frozen=True, slots=True)
class ValidationReport:
    """Immutable aggregated validation outcome returned by ``validate`` (FR-DA-26).

    Attributes:
        ok: ``True`` if and only if every executed check passed.
        checks: Ordered tuple of executed ``CheckResult`` instances.
        quality_score: Computed ``QualityScore``, or ``None`` when scoring is
            disabled or the input DataFrame is empty.
    """

    ok: bool
    checks: tuple[CheckResult, ...]
    quality_score: QualityScore | None = None

    def to_dict(self) -> dict[str, object]:
        """Return a fresh JSON-serializable dictionary representation.

        Returns:
            Dictionary with lists for all tuple fields and an optional nested
            dictionary for ``quality_score``.
        """
        score_payload: dict[str, float] | None = None
        if self.quality_score is not None:
            score_payload = {
                "completeness": self.quality_score.completeness,
                "consistency": self.quality_score.consistency,
                "accuracy": self.quality_score.accuracy,
                "overall": self.quality_score.overall,
            }
        return {
            "ok": self.ok,
            "checks": [
                {
                    "name": check.name,
                    "passed": check.passed,
                    "failing_rows": list(check.failing_rows),
                    "messages": list(check.messages),
                }
                for check in self.checks
            ],
            "quality_score": score_payload,
        }


def _validate_dataframe(df: object) -> pd.DataFrame:
    """Validate that ``df`` is a ``pandas.DataFrame``."""
    if not isinstance(df, pd.DataFrame):
        raise ValidationError(
            "df must be a pandas.DataFrame",
            argument="df",
        )
    return df


def _validate_bool_flag(value: object, *, argument: str) -> bool:
    """Validate that ``value`` is strictly a Python ``bool``."""
    if not isinstance(value, bool):
        raise ValidationError(
            f"{argument} must be a bool",
            argument=argument,
        )
    return value


def _ensure_unique_df_columns(df: pd.DataFrame, target_cols: Sequence[object]) -> None:
    """Reject DataFrames with duplicate labels among targeted columns."""
    if not df.columns.has_duplicates:
        return
    counts = df.columns.value_counts()
    duplicated = [col for col in target_cols if int(counts.get(col, 0)) > 1]
    if duplicated:
        raise ValidationError(
            f"df contains duplicate column labels for targeted columns: {duplicated}",
            argument="df",
        )


def _is_numeric_non_bool_dtype(dtype: Any) -> bool:
    """Return ``True`` for real numeric dtypes excluding boolean and complex dtypes."""
    return bool(
        pd.api.types.is_numeric_dtype(dtype)
        and not pd.api.types.is_bool_dtype(dtype)
        and not pd.api.types.is_complex_dtype(dtype)
    )


def _is_scalar_missing(value: object) -> bool:
    """Return ``True`` if ``value`` is a scalar missing sentinel without failing on containers."""
    if value is None or value is pd.NA or value is pd.NaT:
        return True
    if isinstance(value, (float, np.floating)):
        return math.isnan(float(value))
    if isinstance(value, (complex, np.complexfloating)):
        return math.isnan(value.real) or math.isnan(value.imag)
    if isinstance(value, (np.datetime64, np.timedelta64)):
        return bool(pd.isna(value))
    return False


def _is_finite_real(value: object) -> bool:
    """Return ``True`` for finite real numbers, rejecting booleans and complex values."""
    if isinstance(value, (bool, np.bool_, complex, np.complexfloating)):
        return False
    if not isinstance(value, (int, float, np.number)):
        return False
    return math.isfinite(float(value))


def _validate_column_name(df: pd.DataFrame, column: object, *, argument: str) -> str:
    """Validate a single required string column name against ``df.columns``."""
    if not isinstance(column, str):
        raise ValidationError(
            f"{argument} must be a string column name",
            argument=argument,
        )
    if column not in df.columns:
        raise ValidationError(
            f"Unknown column '{column}' in {argument}",
            argument=argument,
        )
    _ensure_unique_df_columns(df, (column,))
    return column


def _validate_column_sequence(
    df: pd.DataFrame,
    columns: object,
    *,
    argument: str,
) -> tuple[str, ...]:
    """Validate a non-empty sequence of unique string column names against ``df.columns``."""
    if isinstance(columns, (str, bytes)) or not isinstance(columns, Sequence):
        raise ValidationError(
            f"{argument} must be a sequence of column names, not a bare string",
            argument=argument,
        )
    if len(columns) == 0:
        raise ValidationError(
            f"{argument} must not be empty",
            argument=argument,
        )

    validated: list[str] = []
    seen: set[str] = set()
    available = set(df.columns)
    for item in columns:
        if not isinstance(item, str):
            raise ValidationError(
                f"{argument} entries must be string column names",
                argument=argument,
            )
        if item in seen:
            raise ValidationError(
                f"{argument} contains duplicate column name '{item}'",
                argument=argument,
            )
        if item not in available:
            raise ValidationError(
                f"Unknown column '{item}' in {argument}",
                argument=argument,
            )
        seen.add(item)
        validated.append(item)

    _ensure_unique_df_columns(df, validated)
    return tuple(validated)


def _validate_schema_arg(
    df: pd.DataFrame,
    schema: object,
    *,
    argument: str,
) -> tuple[tuple[str, LogicalType], ...]:
    """Validate ``schema`` mapping keys, logical types, and ambiguity in ``df``."""
    if not isinstance(schema, Mapping):
        raise ValidationError(
            f"{argument} must be a mapping of column names to logical types",
            argument=argument,
        )

    validated: list[tuple[str, LogicalType]] = []
    for col, logical_type in schema.items():
        if not isinstance(col, str):
            raise ValidationError(
                f"{argument} keys must be string column names",
                argument=argument,
            )
        if (
            not isinstance(logical_type, str)
            or logical_type not in _VALID_LOGICAL_TYPES
        ):
            raise ValidationError(
                f"{argument} logical type for column '{col}' must be one of "
                f"{sorted(_VALID_LOGICAL_TYPES)}",
                argument=argument,
            )
        validated.append((col, logical_type))  # type: ignore[arg-type]

    present_targets = [col for col, _ in validated if col in df.columns]
    _ensure_unique_df_columns(df, present_targets)
    return tuple(validated)


def _is_arrow_string_dtype(dtype: Any) -> bool:
    """Return ``True`` if ``dtype`` is a pandas ArrowDtype backed by an Arrow string type."""
    if not isinstance(dtype, pd.ArrowDtype):
        return False
    dtype_str = str(dtype).lower()
    return dtype_str.startswith(("string", "large_string", "utf8", "large_utf8"))


def _matches_logical_type(series: pd.Series[Any], expected: LogicalType) -> bool:
    """Check whether ``series`` strictly conforms to ``expected`` without coercion."""
    dtype = series.dtype
    if expected == "str":
        if isinstance(dtype, pd.StringDtype) or _is_arrow_string_dtype(dtype):
            return True
        if pd.api.types.is_object_dtype(dtype):
            return all(
                _is_scalar_missing(val) or isinstance(val, str)
                for val in series.tolist()
            )
        return False
    if expected == "int":
        return bool(
            pd.api.types.is_integer_dtype(dtype)
            and not pd.api.types.is_bool_dtype(dtype)
        )
    if expected == "float":
        return bool(pd.api.types.is_float_dtype(dtype))
    if expected == "datetime":
        return bool(
            isinstance(dtype, pd.DatetimeTZDtype)
            or pd.api.types.is_datetime64_any_dtype(dtype)
        )
    return bool(pd.api.types.is_bool_dtype(dtype))


def _validate_range_interval(
    col: str,
    interval: object,
    *,
    argument: str,
) -> tuple[float | None, float | None]:
    """Validate one ``(low, high)`` range interval."""
    if not isinstance(interval, tuple) or len(interval) != 2:
        raise ValidationError(
            f"{argument} entry for column '{col}' must be a 2-tuple (low, high)",
            argument=argument,
        )
    low, high = interval
    if low is not None and not _is_finite_real(low):
        raise ValidationError(
            f"{argument} lower bound for column '{col}' must be a finite number or None",
            argument=argument,
        )
    if high is not None and not _is_finite_real(high):
        raise ValidationError(
            f"{argument} upper bound for column '{col}' must be a finite number or None",
            argument=argument,
        )
    low_f = None if low is None else float(low)
    high_f = None if high is None else float(high)
    if low_f is not None and high_f is not None and low_f > high_f:
        raise ValidationError(
            f"{argument} lower bound cannot exceed upper bound for column '{col}'",
            argument=argument,
        )
    return (low_f, high_f)


def _validate_bounds_arg(
    df: pd.DataFrame,
    bounds: object,
    *,
    argument: str,
) -> tuple[tuple[str, tuple[float | None, float | None]], ...]:
    """Validate ``bounds`` mapping, target column dtypes, and finite intervals."""
    if not isinstance(bounds, Mapping):
        raise ValidationError(
            f"{argument} must be a mapping of column names to (low, high) tuples",
            argument=argument,
        )

    validated: list[tuple[str, tuple[float | None, float | None]]] = []
    for col, interval in bounds.items():
        col_name = _validate_column_name(df, col, argument=argument)
        if not _is_numeric_non_bool_dtype(df[col_name].dtype):
            raise ValidationError(
                f"Column '{col_name}' in {argument} must have a numeric non-boolean dtype",
                argument=argument,
            )
        parsed = _validate_range_interval(col_name, interval, argument=argument)
        validated.append((col_name, parsed))
    return tuple(validated)


def _validate_geo_bounds(
    bounds: object,
    *,
    argument: str,
    global_min: float,
    global_max: float,
) -> tuple[float, float]:
    """Validate a finite geographic ``(low, high)`` pair within WGS84 limits."""
    if not isinstance(bounds, tuple) or len(bounds) != 2:
        raise ValidationError(
            f"{argument} must be a 2-tuple of finite numbers (low, high)",
            argument=argument,
        )
    low, high = bounds
    if not _is_finite_real(low) or not _is_finite_real(high):
        raise ValidationError(
            f"{argument} bounds must be finite non-boolean numbers",
            argument=argument,
        )
    low_f = float(low)
    high_f = float(high)
    if low_f > high_f or low_f < global_min or high_f > global_max:
        raise ValidationError(
            f"{argument} must satisfy {global_min} <= low <= high <= {global_max}",
            argument=argument,
        )
    return (low_f, high_f)


def _validate_coordinate_columns(
    df: pd.DataFrame,
    lat_col: object,
    lon_col: object,
    *,
    lat_argument: str,
    lon_argument: str,
) -> tuple[str, str]:
    """Validate latitude and longitude column names, distinctness, and numeric dtypes."""
    lat_name = _validate_column_name(df, lat_col, argument=lat_argument)
    lon_name = _validate_column_name(df, lon_col, argument=lon_argument)
    if lat_name == lon_name:
        raise ValidationError(
            f"{lat_argument} and {lon_argument} must refer to distinct columns",
            argument=lon_argument,
        )
    if not _is_numeric_non_bool_dtype(df[lat_name].dtype):
        raise ValidationError(
            f"Column '{lat_name}' in {lat_argument} must have a numeric non-boolean dtype",
            argument=lat_argument,
        )
    if not _is_numeric_non_bool_dtype(df[lon_name].dtype):
        raise ValidationError(
            f"Column '{lon_name}' in {lon_argument} must have a numeric non-boolean dtype",
            argument=lon_argument,
        )
    return (lat_name, lon_name)


def _validate_allowed_collection(
    allowed_values: object,
    *,
    argument: str,
) -> Collection[object]:
    """Validate ``allowed_values`` as a Collection excluding bare strings/bytes."""
    if isinstance(allowed_values, (str, bytes, bytearray)) or not isinstance(
        allowed_values, Collection
    ):
        raise ValidationError(
            f"{argument} must be a collection of allowed values, not a bare string or bytes",
            argument=argument,
        )
    return allowed_values


def _partition_allowed_values(
    allowed_values: Collection[object],
) -> tuple[set[bool], set[object], list[object]]:
    """Split allowed values into booleans, hashable non-booleans, and unhashable items."""
    allowed_bools: set[bool] = set()
    allowed_hashable: set[object] = set()
    allowed_unhashable: list[object] = []
    for item in allowed_values:
        if _is_scalar_missing(item):
            continue
        if isinstance(item, (bool, np.bool_)):
            allowed_bools.add(bool(item))
            continue
        try:
            hash(item)
        except TypeError:
            allowed_unhashable.append(item)
        else:
            allowed_hashable.add(item)
    return (allowed_bools, allowed_hashable, allowed_unhashable)


def _arrays_equal(
    left: np.ndarray[Any, Any],
    right: np.ndarray[Any, Any],
) -> bool:
    """Compare two NumPy arrays safely with KadiPy missing-value equivalence."""
    if left.shape != right.shape:
        return False
    if left.dtype == object or right.dtype == object:
        return all(
            _values_equal(item_a, item_b)
            for item_a, item_b in zip(left.flat, right.flat, strict=True)
        )
    if (left.dtype.kind == "b") != (right.dtype.kind == "b"):
        return False
    use_equal_nan = (
        left.dtype.kind in _NAN_AWARE_ARRAY_KINDS
        and right.dtype.kind in _NAN_AWARE_ARRAY_KINDS
    )
    try:
        return np.array_equal(left, right, equal_nan=use_equal_nan)
    except (TypeError, ValueError):
        return False


def _values_equal(left: object, right: object) -> bool:
    """Safely compare two values with KadiPy missing-value and NumPy array rules."""
    miss_left = _is_scalar_missing(left)
    miss_right = _is_scalar_missing(right)
    if miss_left or miss_right:
        return miss_left and miss_right
    if isinstance(left, (bool, np.bool_)) != isinstance(right, (bool, np.bool_)):
        return False
    if isinstance(left, np.ndarray) or isinstance(right, np.ndarray):
        if not (isinstance(left, np.ndarray) and isinstance(right, np.ndarray)):
            return False
        return _arrays_equal(left, right)
    try:
        result = left == right
    except (TypeError, ValueError):
        return False
    if isinstance(result, (bool, np.bool_)):
        return result
    return False


def _is_value_allowed(
    value: object,
    allowed_bools: set[bool],
    allowed_hashable: set[object],
    allowed_unhashable: list[object],
) -> bool:
    """Return ``True`` if non-missing ``value`` matches the reference collection."""
    if isinstance(value, (bool, np.bool_)):
        return bool(value) in allowed_bools
    try:
        if value in allowed_hashable:
            return True
    except TypeError:
        pass
    return any(_values_equal(value, candidate) for candidate in allowed_unhashable)


def _validate_checks_arg(
    checks: object,
    *,
    row_count: int | None = None,
) -> tuple[CheckResult, ...] | None:
    """Validate ``checks`` sequence and optionally verify positional bounds."""
    if checks is None:
        return None
    if isinstance(checks, (str, bytes)) or not isinstance(checks, Sequence):
        raise ValidationError(
            "checks must be a sequence of CheckResult instances or None",
            argument="checks",
        )
    validated: list[CheckResult] = []
    for item in checks:
        if not isinstance(item, CheckResult):
            raise ValidationError(
                "checks entries must be CheckResult instances",
                argument="checks",
            )
        if row_count is not None:
            for pos in item.failing_rows:
                if isinstance(pos, bool) or not isinstance(pos, int):
                    raise ValidationError(
                        "checks failing_rows entries must be integer positions",
                        argument="checks",
                    )
                if pos < 0 or pos >= row_count:
                    raise ValidationError(
                        "checks failing_rows positions must lie in [0, len(df))",
                        argument="checks",
                    )
        validated.append(item)
    return tuple(validated)


def _rows_equal(row_a: tuple[object, ...], row_b: tuple[object, ...]) -> bool:
    """Compare two rows using KadiPy missing-value and array equivalence."""
    return all(
        _values_equal(val_a, val_b) for val_a, val_b in zip(row_a, row_b, strict=True)
    )


def _cell_bucket_key(value: object, *, _depth: int = 0) -> object:
    """Return a sound hashable bucket key compatible with ``_values_equal``."""
    if _is_scalar_missing(value):
        return _MISSING_BUCKET_TAG
    if isinstance(value, (bool, np.bool_)):
        return ("bool", bool(value))
    if isinstance(value, np.ndarray):
        if _depth >= _MAX_BUCKET_DEPTH:
            return ("ndarray", value.shape)
        return (
            "ndarray",
            value.shape,
            tuple(_cell_bucket_key(item, _depth=_depth + 1) for item in value.flat),
        )
    try:
        hash(value)
    except TypeError:
        return _UNHASHABLE_BUCKET_TAG
    return ("val", value)


def _has_ndarray_object_column(df: pd.DataFrame) -> bool:
    """Return ``True`` if any ``object`` column contains a ``numpy.ndarray``."""
    for col_idx in range(len(df.columns)):
        series = df.iloc[:, col_idx]
        if pd.api.types.is_object_dtype(series.dtype) and any(
            isinstance(val, np.ndarray) for val in series.tolist()
        ):
            return True
    return False


def _count_duplicated_rows_by_value(df: pd.DataFrame) -> int:
    """Count duplicated rows (``keep='first'``) via hash-bucketed value comparison."""
    col_count = len(df.columns)
    buckets: dict[tuple[object, ...], list[tuple[object, ...]]] = {}
    duplicates = 0
    for row_idx in range(len(df)):
        row = tuple(df.iloc[row_idx, col_idx] for col_idx in range(col_count))
        key = tuple(_cell_bucket_key(val) for val in row)
        bucket = buckets.setdefault(key, [])
        if any(_rows_equal(row, prev) for prev in bucket):
            duplicates += 1
        else:
            bucket.append(row)
    return duplicates


def _count_duplicated_rows(df: pd.DataFrame) -> int:
    """Count duplicated rows (``keep='first'``), handling duplicate labels and unhashables."""
    if _has_ndarray_object_column(df):
        return _count_duplicated_rows_by_value(df)
    target = (
        df.set_axis(range(len(df.columns)), axis="columns")
        if df.columns.has_duplicates
        else df
    )
    try:
        return int(target.duplicated().sum())
    except TypeError:
        return _count_duplicated_rows_by_value(df)


def _compute_standalone_accuracy(df: pd.DataFrame) -> float:
    """Compute standalone accuracy from finite vs infinite numeric cells."""
    row_count = len(df)
    total_numeric_cells = 0
    non_finite_cells = 0
    for col_idx in range(len(df.columns)):
        series = df.iloc[:, col_idx]
        if not _is_numeric_non_bool_dtype(series.dtype):
            continue
        total_numeric_cells += row_count
        arr = series.to_numpy(dtype="float64", na_value=np.nan)
        non_finite_cells += int(np.isinf(arr).sum())
    if total_numeric_cells == 0:
        return 1.0
    return 1.0 - (non_finite_cells / float(total_numeric_cells))


def _clamp_unit(value: float) -> float:
    """Clamp ``value`` into the closed interval ``[0.0, 1.0]``."""
    return min(1.0, max(0.0, value))


def check_schema(
    df: pd.DataFrame,
    schema: Mapping[str, LogicalType],
    *,
    allow_extra_columns: bool = True,
) -> CheckResult:
    """Validate DataFrame column presence and strict logical types (FR-DA-20).

    Performs zero coercion and zero mutation. Missing columns, incompatible
    dtypes, and disallowed extra columns are reported in the returned
    ``CheckResult`` rather than raised as exceptions.

    Args:
        df: Input DataFrame to inspect.
        schema: Mapping from required column name to expected logical type
            (``"str"``, ``"int"``, ``"float"``, ``"datetime"``, or ``"bool"``).
        allow_extra_columns: Whether columns absent from ``schema`` are
            permitted. Defaults to ``True``.

    Returns:
        ``CheckResult(name="schema", ...)`` with ``failing_rows=()``.

    Raises:
        ValidationError: If ``df`` is not a DataFrame, ``schema`` contains
            invalid keys or logical types, ``allow_extra_columns`` is not a
            ``bool``, or ``df`` has duplicate labels for a declared column.

    Example:
        >>> import pandas as pd
        >>> df = pd.DataFrame({"crop": ["maize"], "price_xof": [250.0]})
        >>> res = check_schema(df, {"crop": "str", "price_xof": "float"})
        >>> res.passed
        True
    """
    frame = _validate_dataframe(df)
    allow_extra = _validate_bool_flag(
        allow_extra_columns, argument="allow_extra_columns"
    )
    entries = _validate_schema_arg(frame, schema, argument="schema")

    available = set(frame.columns)
    messages: list[str] = []
    for col, expected_type in entries:
        if col not in available:
            messages.append(f"Missing required column '{col}'.")
            continue
        series = frame[col]
        if not _matches_logical_type(series, expected_type):
            messages.append(
                f"Column '{col}' does not match expected logical type "
                f"'{expected_type}' (found dtype '{series.dtype}')."
            )

    if not allow_extra:
        declared = {col for col, _ in entries}
        seen_extra: set[object] = set()
        for col_label in frame.columns:
            if col_label not in declared and col_label not in seen_extra:
                seen_extra.add(col_label)
                messages.append(f"Unexpected extra column '{col_label}'.")

    passed = len(messages) == 0
    logger.debug("check_schema completed: passed=%s, issues=%d", passed, len(messages))
    return CheckResult(
        name="schema",
        passed=passed,
        failing_rows=(),
        messages=tuple(messages),
    )


def _evaluate_ranges(
    frame: pd.DataFrame,
    validated_bounds: tuple[tuple[str, tuple[float | None, float | None]], ...],
) -> CheckResult:
    """Evaluate pre-validated numeric range bounds on ``frame``."""
    failing_set: set[int] = set()
    messages: list[str] = []

    for col_name, (low, high) in validated_bounds:
        series = frame[col_name]
        violation_mask = np.zeros(len(frame), dtype=bool)
        if low is not None:
            violation_mask |= (series < low).fillna(False).to_numpy(dtype=bool)
        if high is not None:
            violation_mask |= (series > high).fillna(False).to_numpy(dtype=bool)
        col_rows = [int(i) for i in np.flatnonzero(violation_mask)]
        if col_rows:
            failing_set.update(col_rows)
            low_label = "-inf" if low is None else str(low)
            high_label = "+inf" if high is None else str(high)
            messages.append(
                f"Column '{col_name}' has {len(col_rows)} value(s) outside "
                f"[{low_label}, {high_label}]."
            )

    failing_rows = tuple(sorted(failing_set))
    passed = len(failing_rows) == 0
    logger.debug(
        "check_ranges completed: passed=%s, failing_rows=%d",
        passed,
        len(failing_rows),
    )
    return CheckResult(
        name="ranges",
        passed=passed,
        failing_rows=failing_rows,
        messages=tuple(messages),
    )


def check_ranges(
    df: pd.DataFrame,
    bounds: Mapping[str, tuple[float | None, float | None]],
) -> CheckResult:
    """Validate closed numeric intervals ``[low, high]`` per column (FR-DA-21).

    Missing values are ignored. Values equal to a bound are valid. Positive or
    negative infinities are flagged whenever a finite bound excludes them.

    Args:
        df: Input DataFrame to inspect.
        bounds: Mapping from column name to ``(low, high)`` where each endpoint
            is a finite non-boolean number or ``None`` (unbounded on that side).

    Returns:
        ``CheckResult(name="ranges", ...)`` containing the sorted union of
        0-based failing row positions across all checked columns.

    Raises:
        ValidationError: If ``df`` is not a DataFrame, ``bounds`` is malformed,
            a column is missing or non-numeric/boolean, or an interval is
            inverted or non-finite.

    Example:
        >>> import pandas as pd
        >>> df = pd.DataFrame({"price_xof": [100.0, -5.0, None]})
        >>> res = check_ranges(df, {"price_xof": (0.0, 500.0)})
        >>> (res.passed, res.failing_rows)
        (False, (1,))
    """
    frame = _validate_dataframe(df)
    validated_bounds = _validate_bounds_arg(frame, bounds, argument="bounds")
    return _evaluate_ranges(frame, validated_bounds)


def _evaluate_coordinates(
    frame: pd.DataFrame,
    *,
    lat_name: str,
    lon_name: str,
    lat_lo: float,
    lat_hi: float,
    lon_lo: float,
    lon_hi: float,
) -> CheckResult:
    """Evaluate WGS84, study-area, non-finite, and likely swapped coordinates."""
    lat_arr = frame[lat_name].to_numpy(dtype="float64", na_value=np.nan)
    lon_arr = frame[lon_name].to_numpy(dtype="float64", na_value=np.nan)

    lat_na = np.isnan(lat_arr)
    lon_na = np.isnan(lon_arr)
    lat_finite = (~lat_na) & np.isfinite(lat_arr)
    lon_finite = (~lon_na) & np.isfinite(lon_arr)

    non_finite_mask = ((~lat_na) & (~lat_finite)) | ((~lon_na) & (~lon_finite))
    lat_wgs_bad = lat_finite & ((lat_arr < _WGS84_LAT_MIN) | (lat_arr > _WGS84_LAT_MAX))
    lon_wgs_bad = lon_finite & ((lon_arr < _WGS84_LON_MIN) | (lon_arr > _WGS84_LON_MAX))
    wgs_bad_mask = (~non_finite_mask) & (lat_wgs_bad | lon_wgs_bad)

    both_finite = lat_finite & lon_finite
    in_study_lat = (lat_arr >= lat_lo) & (lat_arr <= lat_hi)
    in_study_lon = (lon_arr >= lon_lo) & (lon_arr <= lon_hi)
    in_study_pair = both_finite & in_study_lat & in_study_lon

    swapped_mask = (
        both_finite
        & (~in_study_pair)
        & (lon_arr >= lat_lo)
        & (lon_arr <= lat_hi)
        & (lat_arr >= lon_lo)
        & (lat_arr <= lon_hi)
    )

    lat_study_bad = lat_finite & (~lat_wgs_bad) & (~in_study_lat)
    lon_study_bad = lon_finite & (~lon_wgs_bad) & (~in_study_lon)
    study_only_mask = (
        (~non_finite_mask)
        & (~wgs_bad_mask)
        & (~swapped_mask)
        & (lat_study_bad | lon_study_bad)
    )

    messages: list[str] = []
    if non_finite_mask.any():
        messages.append(
            f"Found {int(non_finite_mask.sum())} row(s) with non-finite coordinates."
        )
    if wgs_bad_mask.any():
        messages.append(
            f"Found {int(wgs_bad_mask.sum())} row(s) outside WGS84 bounds "
            f"(lat [{_WGS84_LAT_MIN}, {_WGS84_LAT_MAX}], "
            f"lon [{_WGS84_LON_MIN}, {_WGS84_LON_MAX}])."
        )
    if swapped_mask.any():
        messages.append(
            f"Found {int(swapped_mask.sum())} row(s) with likely swapped "
            "latitude/longitude coordinates."
        )
    if study_only_mask.any():
        messages.append(
            f"Found {int(study_only_mask.sum())} row(s) outside study-area bounds "
            f"(lat [{lat_lo}, {lat_hi}], lon [{lon_lo}, {lon_hi}])."
        )

    failing_mask = non_finite_mask | wgs_bad_mask | swapped_mask | study_only_mask
    failing_rows = tuple(int(i) for i in np.flatnonzero(failing_mask))
    passed = len(failing_rows) == 0
    logger.debug(
        "check_coordinates completed: passed=%s, failing_rows=%d",
        passed,
        len(failing_rows),
    )
    return CheckResult(
        name="coordinates",
        passed=passed,
        failing_rows=failing_rows,
        messages=tuple(messages),
    )


def check_coordinates(
    df: pd.DataFrame,
    *,
    lat_col: str,
    lon_col: str,
    lat_bounds: tuple[float, float] = _DEFAULT_LAT_BOUNDS,
    lon_bounds: tuple[float, float] = _DEFAULT_LON_BOUNDS,
) -> CheckResult:
    """Validate WGS84 coordinates, study-area bounds, and likely swaps (FR-DA-22).

    Default study-area bounds correspond to Benin (``6.0..12.5 N``,
    ``0.7..3.9 E``) and remain parameterized pending decision ``DE-1``.
    Missing coordinates are ignored; non-finite values are flagged.

    Args:
        df: Input DataFrame to inspect.
        lat_col: Name of the numeric latitude column in decimal degrees.
        lon_col: Name of the numeric longitude column in decimal degrees.
        lat_bounds: Inclusive ``(min_lat, max_lat)`` study-area latitude bounds
            within ``[-90.0, 90.0]``. Defaults to ``(6.0, 12.5)``.
        lon_bounds: Inclusive ``(min_lon, max_lon)`` study-area longitude bounds
            within ``[-180.0, 180.0]``. Defaults to ``(0.7, 3.9)``.

    Returns:
        ``CheckResult(name="coordinates", ...)`` with explicit diagnostic
        messages including likely ``(lat, lon)`` swaps.

    Raises:
        ValidationError: If ``df`` is not a DataFrame, columns are missing,
            identical, duplicated in ``df``, or non-numeric/boolean, or bounds
            are invalid or outside WGS84 limits.

    Example:
        >>> import pandas as pd
        >>> df = pd.DataFrame({"lat": [6.37, 2.43], "lon": [2.43, 6.37]})
        >>> res = check_coordinates(df, lat_col="lat", lon_col="lon")
        >>> (res.passed, res.failing_rows)
        (False, (1,))
    """
    frame = _validate_dataframe(df)
    lat_name, lon_name = _validate_coordinate_columns(
        frame,
        lat_col,
        lon_col,
        lat_argument="lat_col",
        lon_argument="lon_col",
    )
    lat_lo, lat_hi = _validate_geo_bounds(
        lat_bounds,
        argument="lat_bounds",
        global_min=_WGS84_LAT_MIN,
        global_max=_WGS84_LAT_MAX,
    )
    lon_lo, lon_hi = _validate_geo_bounds(
        lon_bounds,
        argument="lon_bounds",
        global_min=_WGS84_LON_MIN,
        global_max=_WGS84_LON_MAX,
    )
    return _evaluate_coordinates(
        frame,
        lat_name=lat_name,
        lon_name=lon_name,
        lat_lo=lat_lo,
        lat_hi=lat_hi,
        lon_lo=lon_lo,
        lon_hi=lon_hi,
    )


def _ensure_hashable_subset_values(
    frame: pd.DataFrame,
    subset: tuple[str, ...],
    *,
    argument: str,
) -> None:
    """Reject unhashable values in ``object`` columns of ``subset`` across pandas versions."""
    for col in subset:
        series = frame[col]
        if not pd.api.types.is_object_dtype(series.dtype):
            continue
        for value in series.tolist():
            if _is_scalar_missing(value):
                continue
            try:
                hash(value)
            except TypeError as exc:
                raise ValidationError(
                    f"Column '{col}' in {argument} contains unhashable values",
                    argument=argument,
                ) from exc


def _evaluate_unique(
    frame: pd.DataFrame,
    validated_subset: tuple[str, ...],
    *,
    argument: str,
) -> CheckResult:
    """Evaluate duplicate groups on a pre-validated non-empty key subset."""
    if len(frame) == 0:
        return CheckResult(
            name="unique",
            passed=True,
            failing_rows=(),
            messages=(),
        )
    _ensure_hashable_subset_values(frame, validated_subset, argument=argument)
    dup_mask = frame.duplicated(subset=list(validated_subset), keep=False)

    failing_rows = tuple(int(i) for i in np.flatnonzero(dup_mask.to_numpy(dtype=bool)))
    passed = len(failing_rows) == 0
    messages = (
        ()
        if passed
        else (
            f"Found {len(failing_rows)} row(s) in duplicate group(s) on "
            f"columns {list(validated_subset)}.",
        )
    )
    logger.debug(
        "check_unique completed: passed=%s, failing_rows=%d",
        passed,
        len(failing_rows),
    )
    return CheckResult(
        name="unique",
        passed=passed,
        failing_rows=failing_rows,
        messages=messages,
    )


def check_unique(
    df: pd.DataFrame,
    *,
    subset: Sequence[str],
) -> CheckResult:
    """Flag all rows belonging to any duplicate group on ``subset`` (FR-DA-23).

    Follows ``pandas.DataFrame.duplicated(subset=..., keep=False)`` semantics,
    including missing-value grouping, and reports every occurrence in each
    duplicate group as 0-based positional indices.

    Args:
        df: Input DataFrame to inspect.
        subset: Non-empty sequence of distinct column names forming the key.

    Returns:
        ``CheckResult(name="unique", ...)``.

    Raises:
        ValidationError: If ``df`` is not a DataFrame, ``subset`` is empty,
            malformed, contains unknown/duplicate column names, targets
            ambiguous duplicate labels in ``df``, or contains unhashable values.

    Example:
        >>> import pandas as pd
        >>> df = pd.DataFrame({"market": ["A", "A", "B"], "crop": ["m", "m", "m"]})
        >>> res = check_unique(df, subset=["market", "crop"])
        >>> (res.passed, res.failing_rows)
        (False, (0, 1))
    """
    frame = _validate_dataframe(df)
    validated_subset = _validate_column_sequence(frame, subset, argument="subset")
    return _evaluate_unique(frame, validated_subset, argument="subset")


def _evaluate_reference(
    frame: pd.DataFrame,
    col_name: str,
    allowed_values: Collection[object],
) -> CheckResult:
    """Evaluate reference membership on a pre-validated column and collection."""
    allowed_bools, allowed_hashable, allowed_unhashable = _partition_allowed_values(
        allowed_values
    )
    failing: list[int] = []
    for pos, value in enumerate(frame[col_name].tolist()):
        if _is_scalar_missing(value):
            continue
        if not _is_value_allowed(
            value, allowed_bools, allowed_hashable, allowed_unhashable
        ):
            failing.append(pos)

    failing_rows = tuple(failing)
    passed = len(failing_rows) == 0
    messages = (
        ()
        if passed
        else (
            f"Column '{col_name}' has {len(failing_rows)} value(s) absent from "
            "the allowed reference set.",
        )
    )
    logger.debug(
        "check_reference completed: column=%s, passed=%s, failing_rows=%d",
        col_name,
        passed,
        len(failing_rows),
    )
    return CheckResult(
        name="reference",
        passed=passed,
        failing_rows=failing_rows,
        messages=messages,
    )


def check_reference(
    df: pd.DataFrame,
    *,
    column: str,
    allowed_values: Collection[object],
) -> CheckResult:
    """Flag non-null values in ``column`` absent from ``allowed_values`` (FR-DA-24).

    Performs zero implicit normalization or type coercion and keeps booleans
    strictly distinct from numeric values. Missing values are ignored. An empty
    ``allowed_values`` collection flags every non-null row.

    Args:
        df: Input DataFrame to inspect.
        column: Name of the column to check.
        allowed_values: Explicit collection of permitted values (not a bare
            ``str`` or ``bytes``).

    Returns:
        ``CheckResult(name="reference", ...)``.

    Raises:
        ValidationError: If ``df`` is not a DataFrame, ``column`` is missing or
            ambiguous, or ``allowed_values`` is not a valid collection.

    Example:
        >>> import pandas as pd
        >>> df = pd.DataFrame({"crop": ["maize", "unknown", None]})
        >>> res = check_reference(df, column="crop", allowed_values={"maize", "rice"})
        >>> (res.passed, res.failing_rows)
        (False, (1,))
    """
    frame = _validate_dataframe(df)
    col_name = _validate_column_name(frame, column, argument="column")
    allowed = _validate_allowed_collection(allowed_values, argument="allowed_values")
    return _evaluate_reference(frame, col_name, allowed)


def _compute_checked_scores(
    validated_checks: tuple[CheckResult, ...],
    row_count: int,
) -> tuple[float, float]:
    """Compute ``(consistency, accuracy)`` from explicit ``CheckResult`` entries."""
    schema_failed = any(
        check.name == "schema" and not check.passed for check in validated_checks
    )
    if schema_failed:
        consistency = 0.0
    else:
        consistency_rows: set[int] = set()
        for check in validated_checks:
            if check.name in _CONSISTENCY_CHECK_NAMES:
                consistency_rows.update(check.failing_rows)
        consistency = 1.0 - (len(consistency_rows) / float(row_count))

    accuracy_rows: set[int] = set()
    for check in validated_checks:
        if check.name in _ACCURACY_CHECK_NAMES:
            accuracy_rows.update(check.failing_rows)
    accuracy = 1.0 - (len(accuracy_rows) / float(row_count))
    return (consistency, accuracy)


def score(
    df: pd.DataFrame,
    *,
    checks: Sequence[CheckResult] | None = None,
) -> QualityScore:
    """Compute weighted data quality metrics in ``[0.0, 1.0]`` (FR-DA-25, CC-02).

    Follows the deterministic formulas in ``dataframe-contracts.md`` §2.10:
    ``overall = 0.40 * completeness + 0.35 * consistency + 0.25 * accuracy``,
    clamped to ``[0.0, 1.0]``.

    Args:
        df: Non-empty input DataFrame to score.
        checks: Optional sequence of ``CheckResult`` instances used to compute
            ``consistency`` and ``accuracy``. When ``None``, computes standalone
            duplication and numeric finiteness scores.

    Returns:
        Immutable ``QualityScore`` with all components in ``[0.0, 1.0]``.

    Raises:
        ValidationError: If ``df`` is not a DataFrame or ``checks`` contains
            invalid entries or out-of-range row positions.
        DataError: If ``df`` has zero rows or zero columns (``CC-02``).

    Example:
        >>> import pandas as pd
        >>> df = pd.DataFrame({"a": [1.0, 2.0], "b": ["x", "y"]})
        >>> qs = score(df)
        >>> (qs.completeness, qs.consistency, qs.accuracy, qs.overall)
        (1.0, 1.0, 1.0, 1.0)
    """
    frame = _validate_dataframe(df)
    _validate_checks_arg(checks, row_count=None)

    row_count = len(frame)
    col_count = len(frame.columns)
    if row_count == 0 or col_count == 0:
        raise DataError(
            "Cannot compute quality score for an empty DataFrame",
            required_count=1,
            available_count=0,
        )

    validated_checks = _validate_checks_arg(checks, row_count=row_count)

    non_null_cells = int(frame.notna().to_numpy().sum())
    completeness = _clamp_unit(non_null_cells / float(row_count * col_count))

    if validated_checks is None:
        dup_count = _count_duplicated_rows(frame)
        consistency = _clamp_unit(1.0 - (dup_count / float(row_count)))
        accuracy = _clamp_unit(_compute_standalone_accuracy(frame))
    else:
        raw_consistency, raw_accuracy = _compute_checked_scores(
            validated_checks, row_count
        )
        consistency = _clamp_unit(raw_consistency)
        accuracy = _clamp_unit(raw_accuracy)

    overall = _clamp_unit(
        _WEIGHT_COMPLETENESS * completeness
        + _WEIGHT_CONSISTENCY * consistency
        + _WEIGHT_ACCURACY * accuracy
    )
    logger.debug(
        "score completed: completeness=%.4f, consistency=%.4f, accuracy=%.4f, overall=%.4f",
        completeness,
        consistency,
        accuracy,
        overall,
    )
    return QualityScore(
        completeness=completeness,
        consistency=consistency,
        accuracy=accuracy,
        overall=overall,
    )


def _validate_coordinates_tuple(
    frame: pd.DataFrame,
    coordinates: object,
) -> tuple[str, str]:
    """Validate ``coordinates=(lat_col, lon_col)`` argument for ``validate``."""
    if not isinstance(coordinates, tuple) or len(coordinates) != 2:
        raise ValidationError(
            "coordinates must be a 2-tuple (lat_col, lon_col)",
            argument="coordinates",
        )
    return _validate_coordinate_columns(
        frame,
        coordinates[0],
        coordinates[1],
        lat_argument="coordinates",
        lon_argument="coordinates",
    )


def _validate_references_arg(
    frame: pd.DataFrame,
    references: object,
) -> tuple[tuple[str, Collection[object]], ...]:
    """Validate ``references`` mapping for ``validate``."""
    if not isinstance(references, Mapping):
        raise ValidationError(
            "references must be a mapping of column names to allowed collections",
            argument="references",
        )
    validated: list[tuple[str, Collection[object]]] = []
    for col, allowed in references.items():
        col_name = _validate_column_name(frame, col, argument="references")
        allowed_coll = _validate_allowed_collection(allowed, argument="references")
        validated.append((col_name, allowed_coll))
    return tuple(validated)


def validate(
    df: pd.DataFrame,
    *,
    schema: Mapping[str, LogicalType] | None = None,
    ranges: Mapping[str, tuple[float | None, float | None]] | None = None,
    coordinates: tuple[str, str] | None = None,
    unique_subset: Sequence[str] | None = None,
    references: Mapping[str, Collection[object]] | None = None,
    compute_score: bool = True,
) -> tuple[bool, ValidationReport]:
    """Run selected validation checks in fixed order and aggregate results (FR-DA-26).

    Enabled checks always execute in deterministic order:
    ``schema`` -> ``ranges`` -> ``coordinates`` -> ``unique`` -> ``reference``
    (in insertion order of ``references``). On an empty DataFrame, enabled
    checks still execute while ``quality_score`` is set to ``None`` rather than
    raising ``DataError`` (``CC-02``).

    Args:
        df: Input DataFrame to validate.
        schema: Optional schema passed to ``check_schema``.
        ranges: Optional numeric bounds mapping passed to ``check_ranges``.
        coordinates: Optional ``(lat_col, lon_col)`` pair passed to
            ``check_coordinates`` with default study-area bounds.
        unique_subset: Optional key column sequence passed to ``check_unique``.
        references: Optional mapping of ``column -> allowed_values`` checked via
            ``check_reference`` in insertion order.
        compute_score: Whether to compute ``QualityScore`` on non-empty inputs.
            Defaults to ``True``.

    Returns:
        Tuple ``(report.ok, report)`` where ``report.ok`` is ``True`` if every
        executed check passed (vacuously ``True`` when no check is enabled).

    Raises:
        ValidationError: If any argument or targeted column configuration is
            invalid (validated up front before running checks).

    Example:
        >>> import pandas as pd
        >>> df = pd.DataFrame({"crop": ["maize"], "price_xof": [250.0]})
        >>> ok, report = validate(
        ...     df,
        ...     schema={"crop": "str", "price_xof": "float"},
        ...     ranges={"price_xof": (0.0, 1000.0)},
        ... )
        >>> (ok, len(report.checks), report.quality_score.overall)
        (True, 2, 1.0)
    """
    frame = _validate_dataframe(df)
    should_score = _validate_bool_flag(compute_score, argument="compute_score")

    validated_schema = (
        None
        if schema is None
        else _validate_schema_arg(frame, schema, argument="schema")
    )
    validated_ranges = (
        None
        if ranges is None
        else _validate_bounds_arg(frame, ranges, argument="ranges")
    )
    validated_coords = (
        None if coordinates is None else _validate_coordinates_tuple(frame, coordinates)
    )
    validated_unique = (
        None
        if unique_subset is None
        else _validate_column_sequence(frame, unique_subset, argument="unique_subset")
    )
    validated_refs = (
        None if references is None else _validate_references_arg(frame, references)
    )

    results: list[CheckResult] = []
    if validated_schema is not None:
        results.append(check_schema(frame, dict(validated_schema)))
    if validated_ranges is not None:
        results.append(_evaluate_ranges(frame, validated_ranges))
    if validated_coords is not None:
        lat_name, lon_name = validated_coords
        results.append(
            _evaluate_coordinates(
                frame,
                lat_name=lat_name,
                lon_name=lon_name,
                lat_lo=_DEFAULT_LAT_BOUNDS[0],
                lat_hi=_DEFAULT_LAT_BOUNDS[1],
                lon_lo=_DEFAULT_LON_BOUNDS[0],
                lon_hi=_DEFAULT_LON_BOUNDS[1],
            )
        )
    if validated_unique is not None:
        results.append(
            _evaluate_unique(frame, validated_unique, argument="unique_subset")
        )
    if validated_refs is not None:
        for col_name, allowed in validated_refs:
            results.append(_evaluate_reference(frame, col_name, allowed))

    checks_tuple = tuple(results)
    ok = all(check.passed for check in checks_tuple)

    quality: QualityScore | None = None
    if should_score and len(frame) > 0 and len(frame.columns) > 0:
        quality = score(frame, checks=checks_tuple if checks_tuple else None)

    report = ValidationReport(ok=ok, checks=checks_tuple, quality_score=quality)
    logger.debug(
        "validate completed: ok=%s, checks=%d, scored=%s",
        ok,
        len(checks_tuple),
        quality is not None,
    )
    return (report.ok, report)
