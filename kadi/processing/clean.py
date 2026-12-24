"""Pure tabular data cleaning functions for KadiPy 2.0.0.

Implements ``drop_duplicates``, ``impute``, ``drop_outliers``, ``parse_dates``,
``normalize_text``, ``strip_chars``, and ``clean`` along with immutable result
models (``CleaningReport`` and ``OutlierResult``) conforming to ``FR-DA-01``
through ``FR-DA-11``, ``CC-02``, ``CC-03``, ``CC-12``, ``ADR-0003``,
``docs/specifications/contracts/processing-contracts.md`` (§3.1), and
``docs/specifications/contracts/dataframe-contracts.md``.

Every public function treats its input ``pd.DataFrame`` as immutable and
depends internally only on ``kadi.errors``.
"""

from __future__ import annotations

import copy
import logging
import math
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
import pandas as pd

from kadi.errors import ValidationError

__all__ = [
    "CleaningReport",
    "OutlierResult",
    "clean",
    "drop_duplicates",
    "drop_outliers",
    "impute",
    "normalize_text",
    "parse_dates",
    "strip_chars",
]

type _ImputeStrategy = Literal["mean", "median", "ffill", "drop"]
type _OutlierMethod = Literal["iqr", "zscore", "mad"]
type _TextCase = Literal["lower", "upper", "title"]

logger = logging.getLogger("kadi.processing.clean")

_VALID_IMPUTE_STRATEGIES: frozenset[str] = frozenset(
    {"mean", "median", "ffill", "drop"}
)
_VALID_OUTLIER_METHODS: frozenset[str] = frozenset({"iqr", "zscore", "mad"})
_VALID_TEXT_CASES: frozenset[str] = frozenset({"lower", "upper", "title"})
_OUTLIER_DEFAULT_THRESHOLDS: dict[_OutlierMethod, float] = {
    "iqr": 1.5,
    "zscore": 3.0,
    "mad": 3.5,
}
_MAD_CONSISTENCY_CONSTANT = 1.4826
_IMMUTABLE_OBJECT_TYPES: tuple[type, ...] = (
    str,
    bytes,
    int,
    float,
    bool,
    type(None),
)


@dataclass(frozen=True, slots=True)
class CleaningReport:
    """Immutable summary of cleaning operations applied to a DataFrame.

    Attributes:
        input_rows: Row count before cleaning.
        output_rows: Row count after cleaning.
        duplicates_removed: Number of rows removed by ``drop_duplicates``.
        values_imputed: Number of missing cells filled by ``mean``, ``median``,
            or ``ffill`` imputation.
        outliers_removed: Number of rows excluded by ``drop_outliers``.
        dates_parsed: Number of non-missing source entries converted to valid
            UTC timestamps across ``date_columns``.
        text_columns_normalized: Column names normalized by ``normalize_text``.
        steps_applied: Enabled step names executed in fixed contractual order.
        rows_dropped_by_imputation: Number of rows removed by
            ``impute(strategy="drop")``.
    """

    input_rows: int
    output_rows: int
    duplicates_removed: int
    values_imputed: int
    outliers_removed: int
    dates_parsed: int
    text_columns_normalized: tuple[str, ...]
    steps_applied: tuple[str, ...]
    rows_dropped_by_imputation: int = 0

    def to_dict(self) -> dict[str, object]:
        """Return a fresh JSON-serializable dictionary representation."""
        return {
            "input_rows": self.input_rows,
            "output_rows": self.output_rows,
            "duplicates_removed": self.duplicates_removed,
            "values_imputed": self.values_imputed,
            "rows_dropped_by_imputation": self.rows_dropped_by_imputation,
            "outliers_removed": self.outliers_removed,
            "dates_parsed": self.dates_parsed,
            "text_columns_normalized": list(self.text_columns_normalized),
            "steps_applied": list(self.steps_applied),
        }


@dataclass(frozen=True, slots=True)
class OutlierResult:
    """Lossless partition of a DataFrame into kept and excluded rows (FR-DA-06).

    Attributes:
        cleaned: DataFrame containing all non-outlier rows (preserving index).
        excluded: DataFrame containing all flagged outlier rows (preserving index).
        method: Outlier detection method applied (``"iqr"``, ``"zscore"``, or ``"mad"``).
        threshold: Effective positive finite threshold applied.
    """

    cleaned: pd.DataFrame
    excluded: pd.DataFrame
    method: _OutlierMethod
    threshold: float


def _validate_dataframe(df: object) -> pd.DataFrame:
    """Validate that ``df`` is a ``pandas.DataFrame``."""
    if not isinstance(df, pd.DataFrame):
        raise ValidationError(
            "df must be a pandas.DataFrame",
            argument="df",
        )
    return df


def _ensure_unique_df_columns(df: pd.DataFrame, target_cols: Sequence[object]) -> None:
    """Reject DataFrames containing duplicate labels among targeted columns."""
    if not df.columns.has_duplicates:
        return
    counts = df.columns.value_counts()
    duplicated = [col for col in target_cols if int(counts.get(col, 0)) > 1]
    if duplicated:
        raise ValidationError(
            f"df contains duplicate column labels for targeted columns: {duplicated}",
            argument="df",
        )


def _copy_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Return an independent copy of ``df``, isolating nested mutable Python objects."""
    copied = df.copy(deep=True)
    for col_idx in range(len(copied.columns)):
        series = copied.iloc[:, col_idx]
        if not pd.api.types.is_object_dtype(series.dtype):
            continue
        values = series.tolist()
        if any(type(v) not in _IMMUTABLE_OBJECT_TYPES for v in values):
            isolated = [
                v if type(v) in _IMMUTABLE_OBJECT_TYPES else copy.deepcopy(v)
                for v in values
            ]
            copied.iloc[:, col_idx] = pd.Series(
                isolated,
                index=copied.index,
                dtype=object,
            )
    return copied


def _validate_column_sequence(
    df: pd.DataFrame,
    columns: object,
    *,
    argument: str,
    allow_none: bool,
    allow_empty: bool = True,
) -> tuple[str, ...] | None:
    """Validate a column selection argument against ``df.columns`` (D7)."""
    if columns is None:
        if allow_none:
            return None
        raise ValidationError(
            f"{argument} must be a non-empty sequence of column names",
            argument=argument,
        )
    if isinstance(columns, (str, bytes)) or not isinstance(columns, Sequence):
        raise ValidationError(
            f"{argument} must be a sequence of column names, not a bare string",
            argument=argument,
        )
    if not allow_empty and len(columns) == 0:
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


def _is_numeric_non_bool_dtype(dtype: Any) -> bool:
    """Return ``True`` for numeric dtypes excluding boolean dtypes."""
    return bool(
        pd.api.types.is_numeric_dtype(dtype) and not pd.api.types.is_bool_dtype(dtype)
    )


def _select_numeric_columns(df: pd.DataFrame) -> tuple[object, ...]:
    """Return all numeric (non-boolean) column labels verbatim in DataFrame order."""
    cols: list[object] = [
        df.columns[idx]
        for idx in range(len(df.columns))
        if _is_numeric_non_bool_dtype(df.iloc[:, idx].dtype)
    ]
    _ensure_unique_df_columns(df, cols)
    return tuple(cols)


def _validate_numeric_columns(
    df: pd.DataFrame,
    columns: Sequence[str],
    *,
    argument: str,
    operation: str,
) -> None:
    """Ensure every explicitly targeted column has a numeric (non-boolean) dtype."""
    for col in columns:
        if not _is_numeric_non_bool_dtype(df[col].dtype):
            raise ValidationError(
                f"Column '{col}' is not numeric and cannot be used with {operation}",
                argument=argument,
            )


def _is_scalar_missing(value: object) -> bool:
    """Return ``True`` for missing scalar values without raising on containers."""
    if value is None or value is pd.NA or value is pd.NaT:
        return True
    if isinstance(value, (float, np.floating)):
        return math.isnan(float(value))
    return False


def _validate_text_columns(
    df: pd.DataFrame,
    columns: tuple[str, ...],
    *,
    argument: str = "columns",
) -> None:
    """Ensure every targeted column contains only strings and missing values (D4)."""
    for col in columns:
        series = df[col]
        dtype = series.dtype
        if pd.api.types.is_string_dtype(dtype) and not pd.api.types.is_object_dtype(
            dtype
        ):
            continue
        if pd.api.types.is_object_dtype(dtype):
            for val in series.tolist():
                if _is_scalar_missing(val):
                    continue
                if not isinstance(val, str):
                    raise ValidationError(
                        f"Column '{col}' contains non-string values; "
                        "text operations do not coerce incompatible dtypes",
                        argument=argument,
                    )
            continue
        raise ValidationError(
            f"Column '{col}' has non-text dtype '{dtype}'",
            argument=argument,
        )


def _validate_impute_strategy(strategy: object) -> _ImputeStrategy:
    """Validate an imputation strategy literal."""
    if not isinstance(strategy, str) or strategy not in _VALID_IMPUTE_STRATEGIES:
        raise ValidationError(
            f"strategy must be one of {sorted(_VALID_IMPUTE_STRATEGIES)}",
            argument="strategy",
        )
    validated: _ImputeStrategy = strategy  # type: ignore[assignment]
    return validated


def _validate_outlier_method(method: object) -> _OutlierMethod:
    """Validate an outlier detection method literal."""
    if not isinstance(method, str) or method not in _VALID_OUTLIER_METHODS:
        raise ValidationError(
            f"method must be one of {sorted(_VALID_OUTLIER_METHODS)}",
            argument="method",
        )
    validated: _OutlierMethod = method  # type: ignore[assignment]
    return validated


def _validate_outlier_threshold(
    threshold: object,
    *,
    method: _OutlierMethod,
    argument: str = "threshold",
) -> float:
    """Validate optional positive finite outlier threshold or return method default."""
    if threshold is None:
        return _OUTLIER_DEFAULT_THRESHOLDS[method]
    if (
        isinstance(threshold, bool)
        or not isinstance(threshold, (int, float, np.number))
        or not math.isfinite(float(threshold))
        or float(threshold) <= 0.0
    ):
        raise ValidationError(
            f"{argument} must be None or a finite number > 0",
            argument=argument,
        )
    return float(threshold)


def _validate_text_case(case: object, *, argument: str = "case") -> _TextCase:
    """Validate target text case literal."""
    if not isinstance(case, str) or case not in _VALID_TEXT_CASES:
        raise ValidationError(
            f"{argument} must be one of {sorted(_VALID_TEXT_CASES)}",
            argument=argument,
        )
    validated: _TextCase = case  # type: ignore[assignment]
    return validated


def drop_duplicates(
    df: pd.DataFrame,
    *,
    subset: Sequence[str] | None = None,
    keep: Literal["first", "last", False] = "first",
) -> tuple[pd.DataFrame, int]:
    """Remove duplicate rows from a DataFrame without mutating the input.

    Preserves the original index labels and relative order of retained rows
    (``FR-DA-01``, ``FR-DA-02``).

    Args:
        df: Input ``pandas.DataFrame``.
        subset: Optional sequence of column names defining duplicate keys.
            ``None`` considers all columns.
        keep: Which duplicate occurrence to retain: ``"first"`` (default),
            ``"last"``, or ``False`` (drop every row belonging to a duplicate
            group).

    Returns:
        Tuple ``(cleaned_df, removed_count)``.

    Raises:
        ValidationError: If ``df`` is not a DataFrame, ``subset`` is invalid or
            references unknown columns, or ``keep`` is not one of ``"first"``,
            ``"last"``, or ``False``.

    Example:
        >>> frame = pd.DataFrame({"a": [1, 1, 2], "b": ["x", "x", "y"]})
        >>> deduped, removed = drop_duplicates(frame)
        >>> (len(deduped), removed)
        (2, 1)
    """
    validated_df = _validate_dataframe(df)
    validated_subset = _validate_column_sequence(
        validated_df,
        subset,
        argument="subset",
        allow_none=True,
        allow_empty=False,
    )
    if keep is not False and keep not in ("first", "last"):
        raise ValidationError(
            "keep must be 'first', 'last', or False",
            argument="keep",
        )

    if len(validated_df) == 0:
        return (_copy_dataframe(validated_df), 0)

    dup_mask = validated_df.duplicated(
        subset=list(validated_subset) if validated_subset is not None else None,
        keep=keep,
    )
    kept_positions = np.flatnonzero(~dup_mask.to_numpy(dtype=bool))
    cleaned = _copy_dataframe(validated_df.iloc[kept_positions])
    removed = len(validated_df) - len(cleaned)

    logger.debug("drop_duplicates removed %d of %d rows", removed, len(validated_df))
    return (cleaned, removed)


def _fill_numeric_stat_column(
    series: pd.Series[Any],
    *,
    strategy: Literal["mean", "median"],
) -> tuple[pd.Series[Any], int]:
    """Fill missing values in a numeric Series using mean or median."""
    na_before = series.isna()
    if not bool(na_before.any()):
        return (series, 0)

    stat_raw = series.mean() if strategy == "mean" else series.median()
    if _is_scalar_missing(stat_raw):
        return (series, 0)

    stat_val = float(stat_raw)
    if pd.api.types.is_integer_dtype(series.dtype):
        is_exact_int = math.isfinite(stat_val) and stat_val.is_integer()
        if not is_exact_int:
            target_dtype: Any = (
                "Float64"
                if isinstance(series.dtype, pd.api.extensions.ExtensionDtype)
                else "float64"
            )
            filled = series.astype(target_dtype).fillna(stat_val)
        else:
            filled = series.fillna(int(stat_val))
    else:
        filled = series.fillna(stat_val)

    filled_count = int((na_before & ~filled.isna()).sum())
    return (filled, filled_count)


def impute(
    df: pd.DataFrame,
    *,
    strategy: _ImputeStrategy = "median",
    columns: Sequence[str] | None = None,
) -> tuple[pd.DataFrame, int]:
    """Handle missing values using ``mean``, ``median``, ``ffill``, or ``drop``.

    Never mutates ``df`` and never applies implicit backward-fill for ``ffill``
    (``FR-DA-03``, ``FR-DA-04``).

    Args:
        df: Input ``pandas.DataFrame``.
        strategy: Imputation strategy: ``"median"`` (default), ``"mean"``,
            ``"ffill"`` (forward-fill in current row order), or ``"drop"``
            (remove rows with missing values in target columns).
        columns: Optional sequence of columns to target. When ``None``,
            ``mean`` and ``median`` target numeric (non-boolean) columns while
            ``ffill`` and ``drop`` target all columns.

    Returns:
        Tuple ``(result_df, count)`` where ``count`` is the number of missing
        cells filled for ``mean``/``median``/``ffill`` or the number of rows
        dropped for ``drop``.

    Raises:
        ValidationError: If ``df`` is not a DataFrame, ``strategy`` is unknown,
            ``columns`` is invalid, or a non-numeric column is explicitly
            requested with ``mean`` or ``median``.

    Example:
        >>> frame = pd.DataFrame({"price": [100.0, None, 200.0]})
        >>> out, n_filled = impute(frame, strategy="mean")
        >>> (float(out.loc[1, "price"]), n_filled)
        (150.0, 1)
    """
    validated_df = _validate_dataframe(df)
    validated_strategy = _validate_impute_strategy(strategy)
    explicit_cols = _validate_column_sequence(
        validated_df,
        columns,
        argument="columns",
        allow_none=True,
        allow_empty=False,
    )

    target_cols: tuple[object, ...]
    if validated_strategy in ("mean", "median"):
        if explicit_cols is not None:
            _validate_numeric_columns(
                validated_df,
                explicit_cols,
                argument="columns",
                operation=f"strategy '{validated_strategy}'",
            )
            target_cols = explicit_cols
        else:
            target_cols = _select_numeric_columns(validated_df)
    else:
        if explicit_cols is not None:
            target_cols = explicit_cols
        else:
            all_cols: list[object] = list(validated_df.columns)
            _ensure_unique_df_columns(validated_df, all_cols)
            target_cols = tuple(all_cols)

    if len(validated_df) == 0 or not target_cols:
        return (_copy_dataframe(validated_df), 0)

    if validated_strategy == "drop":
        keep_mask = validated_df.loc[:, list(target_cols)].notna().all(axis=1)
        kept_positions = np.flatnonzero(keep_mask.to_numpy(dtype=bool))
        kept = _copy_dataframe(validated_df.iloc[kept_positions])
        dropped = len(validated_df) - len(kept)
        logger.debug("impute(drop) removed %d of %d rows", dropped, len(validated_df))
        return (kept, dropped)

    result = _copy_dataframe(validated_df)
    filled_total = 0
    for col in target_cols:
        if validated_strategy == "ffill":
            na_before = result[col].isna()
            filled_series = result[col].ffill()
            filled_total += int((na_before & ~filled_series.isna()).sum())
            result[col] = filled_series
        else:
            filled_series, filled_count = _fill_numeric_stat_column(
                result[col],
                strategy=validated_strategy,
            )
            result[col] = filled_series
            filled_total += filled_count

    logger.debug(
        "impute(%s) filled %d cells across %d columns",
        validated_strategy,
        filled_total,
        len(target_cols),
    )
    return (result, filled_total)


def _compute_finite_outlier_flags(
    finite_vals: np.ndarray[Any, Any],
    *,
    method: _OutlierMethod,
    threshold: float,
) -> np.ndarray[Any, Any]:
    """Compute boolean outlier flags on a non-empty array of finite float values."""
    if method == "iqr":
        q1, q3 = np.percentile(finite_vals, [25.0, 75.0])
        iqr = float(q3 - q1)
        low = float(q1) - threshold * iqr
        high = float(q3) + threshold * iqr
        return np.asarray((finite_vals < low) | (finite_vals > high), dtype=bool)

    if method == "zscore":
        mean = float(np.mean(finite_vals))
        std = float(np.std(finite_vals, ddof=0))
        if std == 0.0:
            return np.zeros(len(finite_vals), dtype=bool)
        return np.asarray((np.abs(finite_vals - mean) / std) > threshold, dtype=bool)

    median = float(np.median(finite_vals))
    mad = float(np.median(np.abs(finite_vals - median)))
    if mad == 0.0:
        return np.zeros(len(finite_vals), dtype=bool)
    return np.asarray(
        (np.abs(finite_vals - median) / (_MAD_CONSISTENCY_CONSTANT * mad)) > threshold,
        dtype=bool,
    )


def _flag_column_outliers(
    series: pd.Series[Any],
    *,
    method: _OutlierMethod,
    threshold: float,
) -> np.ndarray[Any, Any]:
    """Compute row-wise outlier mask for one validated numeric column."""
    arr = np.asarray(
        series.to_numpy(dtype=np.float64, na_value=np.nan), dtype=np.float64
    )
    is_na = np.isnan(arr)
    is_inf = np.isinf(arr)
    is_finite = (~is_na) & (~is_inf)
    finite_vals = arr[is_finite]

    if len(finite_vals) == 0:
        return np.zeros(len(arr), dtype=bool)

    flags = is_inf.copy()
    flags[is_finite] = _compute_finite_outlier_flags(
        finite_vals,
        method=method,
        threshold=threshold,
    )
    flags[is_na] = False
    return flags


def drop_outliers(
    df: pd.DataFrame,
    *,
    columns: Sequence[str] | None = None,
    method: _OutlierMethod = "iqr",
    threshold: float | None = None,
) -> OutlierResult:
    """Partition rows into non-outliers and outliers without data loss.

    Missing values are never classified as outliers (``FR-DA-05`` to
    ``FR-DA-07``). Original index labels and row order are preserved in both
    partitions.

    Args:
        df: Input ``pandas.DataFrame``.
        columns: Optional sequence of numeric columns to inspect. ``None``
            inspects all numeric (non-boolean) columns.
        method: Detection method: ``"iqr"`` (default, threshold ``1.5``),
            ``"zscore"`` (population std ``ddof=0``, threshold ``3.0``), or
            ``"mad"`` (scaled by ``1.4826``, threshold ``3.5``).
        threshold: Optional finite strictly positive threshold overriding the
            method default.

    Returns:
        An immutable :class:`OutlierResult` satisfying
        ``len(res.cleaned) + len(res.excluded) == len(df)``.

    Raises:
        ValidationError: If ``df``, ``columns``, ``method``, or ``threshold``
            is invalid, or if an explicit column is non-numeric.

    Example:
        >>> frame = pd.DataFrame({"x": [10.0, 11.0, 10.5, 10.2, 500.0]})
        >>> res = drop_outliers(frame, method="iqr")
        >>> (len(res.cleaned), len(res.excluded))
        (4, 1)
    """
    validated_df = _validate_dataframe(df)
    validated_method = _validate_outlier_method(method)
    effective_threshold = _validate_outlier_threshold(
        threshold,
        method=validated_method,
    )
    explicit_cols = _validate_column_sequence(
        validated_df,
        columns,
        argument="columns",
        allow_none=True,
        allow_empty=False,
    )

    target_cols: tuple[object, ...]
    if explicit_cols is not None:
        _validate_numeric_columns(
            validated_df,
            explicit_cols,
            argument="columns",
            operation="drop_outliers",
        )
        target_cols = explicit_cols
    else:
        target_cols = _select_numeric_columns(validated_df)

    if len(validated_df) == 0 or not target_cols:
        empty_excluded = _copy_dataframe(validated_df.iloc[0:0])
        return OutlierResult(
            cleaned=_copy_dataframe(validated_df),
            excluded=empty_excluded,
            method=validated_method,
            threshold=effective_threshold,
        )

    row_is_outlier = np.zeros(len(validated_df), dtype=bool)
    for col in target_cols:
        row_is_outlier |= _flag_column_outliers(
            validated_df[col],
            method=validated_method,
            threshold=effective_threshold,
        )

    cleaned = _copy_dataframe(validated_df.iloc[np.flatnonzero(~row_is_outlier)])
    excluded = _copy_dataframe(validated_df.iloc[np.flatnonzero(row_is_outlier)])

    logger.debug(
        "drop_outliers(%s, threshold=%.3f) excluded %d of %d rows",
        validated_method,
        effective_threshold,
        len(excluded),
        len(validated_df),
    )
    return OutlierResult(
        cleaned=cleaned,
        excluded=excluded,
        method=validated_method,
        threshold=effective_threshold,
    )


def _parse_single_date_series(
    series: pd.Series[Any],
    *,
    date_format: str | None,
) -> pd.Series[Any]:
    """Convert one Series to timezone-aware UTC datetimes with invalid values as NaT."""
    if len(series) == 0:
        return pd.Series(
            pd.DatetimeIndex([], tz="UTC"),
            index=series.index,
            name=series.name,
        )
    if date_format is None:
        if isinstance(series.dtype, pd.DatetimeTZDtype):
            return series.dt.tz_convert("UTC")
        if pd.api.types.is_datetime64_any_dtype(series.dtype):
            return series.dt.tz_localize("UTC")
        return pd.to_datetime(series, format="mixed", errors="coerce", utc=True)

    return pd.to_datetime(series, format=date_format, errors="coerce", utc=True)


def parse_dates(
    df: pd.DataFrame,
    *,
    columns: Sequence[str],
    date_format: str | None = None,
) -> pd.DataFrame:
    """Parse specified columns into timezone-aware UTC datetimes (FR-DA-08, CC-12).

    Unparseable values become ``pd.NaT`` without raising. Naive datetimes are
    interpreted as UTC and timezone-aware datetimes are converted to UTC.

    Args:
        df: Input ``pandas.DataFrame`` (never mutated).
        columns: Non-empty sequence of column names to parse.
        date_format: Optional explicit ``strftime`` format string. When
            ``None``, mixed ISO 8601 and standard date representations are
            parsed to UTC.

    Returns:
        New ``pandas.DataFrame`` with parsed UTC datetime columns and original
        index preserved.

    Raises:
        ValidationError: If ``df`` is not a DataFrame, ``columns`` is invalid
            or empty, or ``date_format`` is not ``None`` or a non-blank string.

    Example:
        >>> frame = pd.DataFrame({"d": ["2026-06-01", "invalid"]})
        >>> parsed = parse_dates(frame, columns=["d"])
        >>> (str(parsed["d"].dt.tz), bool(pd.isna(parsed.loc[1, "d"])))
        ('UTC', True)
    """
    validated_df = _validate_dataframe(df)
    target_cols = _validate_column_sequence(
        validated_df,
        columns,
        argument="columns",
        allow_none=False,
        allow_empty=False,
    )
    assert target_cols is not None

    if date_format is not None and (
        not isinstance(date_format, str) or not date_format.strip()
    ):
        raise ValidationError(
            "date_format must be None or a non-blank format string",
            argument="date_format",
        )

    result = _copy_dataframe(validated_df)
    for col in target_cols:
        result[col] = _parse_single_date_series(
            result[col],
            date_format=date_format,
        )

    logger.debug("parse_dates processed %d columns", len(target_cols))
    return result


def _transform_text_series(
    series: pd.Series[Any],
    transform: Callable[[str], str],
) -> pd.Series[Any]:
    """Apply a pure string transformation while preserving nulls and dtype."""
    values = [
        val if _is_scalar_missing(val) else transform(str(val))
        for val in series.tolist()
    ]
    return pd.Series(values, index=series.index, name=series.name, dtype=series.dtype)


def _strip_combining_accents(text: str) -> str:
    """Remove Unicode combining diacritical marks while preserving base letters."""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return unicodedata.normalize("NFC", stripped)


def _unicode_title(text: str) -> str:
    """Apply idempotent Unicode title casing without splitting on combining marks."""
    chars: list[str] = []
    in_word = False
    for ch in text:
        if unicodedata.category(ch) == "Mn":
            chars.append(ch)
            continue
        if ch.lower() != ch.upper():
            chars.append(ch.lower() if in_word else ch.title())
            in_word = True
        else:
            chars.append(ch)
            in_word = False
    return "".join(chars)


def normalize_text(
    df: pd.DataFrame,
    *,
    columns: Sequence[str],
    case: _TextCase = "lower",
    strip_accents: bool = True,
) -> pd.DataFrame:
    """Trim whitespace, strip Unicode accents, and normalize casing (FR-DA-09).

    Preserves missing values without converting them to strings and preserves
    non-Latin scripts when ``strip_accents=True``.

    Args:
        df: Input ``pandas.DataFrame`` (never mutated).
        columns: Non-empty sequence of string column names to normalize.
        case: Target casing: ``"lower"`` (default), ``"upper"``, or ``"title"``.
        strip_accents: If ``True`` (default), strip Unicode combining
            diacritical marks.

    Returns:
        New ``pandas.DataFrame`` with normalized text columns.

    Raises:
        ValidationError: If ``df``, ``columns``, ``case``, or
            ``strip_accents`` is invalid, or if any targeted column contains
            non-string values.

    Example:
        >>> frame = pd.DataFrame({"city": ["  Bénin  ", None]})
        >>> out = normalize_text(frame, columns=["city"], case="title")
        >>> out.loc[0, "city"]
        'Benin'
    """
    validated_df = _validate_dataframe(df)
    target_cols = _validate_column_sequence(
        validated_df,
        columns,
        argument="columns",
        allow_none=False,
        allow_empty=False,
    )
    assert target_cols is not None
    validated_case = _validate_text_case(case)
    if not isinstance(strip_accents, bool):
        raise ValidationError(
            "strip_accents must be a boolean",
            argument="strip_accents",
        )
    _validate_text_columns(validated_df, target_cols)

    def _normalize_value(text: str) -> str:
        cleaned = text.strip()
        if strip_accents:
            cleaned = _strip_combining_accents(cleaned).strip()
        if validated_case == "lower":
            return cleaned.lower()
        if validated_case == "upper":
            return cleaned.upper()
        return _unicode_title(cleaned)

    result = _copy_dataframe(validated_df)
    for col in target_cols:
        result[col] = _transform_text_series(result[col], _normalize_value)

    logger.debug("normalize_text processed %d columns", len(target_cols))
    return result


def strip_chars(
    df: pd.DataFrame,
    *,
    columns: Sequence[str],
    keep: str = "",
) -> pd.DataFrame:
    """Remove non-alphanumeric characters except those listed in ``keep`` (FR-DA-10).

    Retains all Unicode alphanumeric characters (``str.isalnum()``) plus any
    character present in ``keep``. Spaces are removed unless ``" "`` is
    included in ``keep``. Preserves missing values verbatim.

    Args:
        df: Input ``pandas.DataFrame`` (never mutated).
        columns: Non-empty sequence of string column names to clean.
        keep: String of additional characters to preserve (default ``""``).

    Returns:
        New ``pandas.DataFrame`` with stripped text columns.

    Raises:
        ValidationError: If ``df``, ``columns``, or ``keep`` is invalid, or if
            any targeted column contains non-string values.

    Example:
        >>> frame = pd.DataFrame({"code": ["AB-12/3!", None]})
        >>> out = strip_chars(frame, columns=["code"], keep="-")
        >>> out.loc[0, "code"]
        'AB-123'
    """
    validated_df = _validate_dataframe(df)
    target_cols = _validate_column_sequence(
        validated_df,
        columns,
        argument="columns",
        allow_none=False,
        allow_empty=False,
    )
    assert target_cols is not None
    if not isinstance(keep, str):
        raise ValidationError("keep must be a string", argument="keep")
    _validate_text_columns(validated_df, target_cols)

    keep_set = frozenset(keep)

    def _strip_value(text: str) -> str:
        return "".join(ch for ch in text if ch.isalnum() or ch in keep_set)

    result = _copy_dataframe(validated_df)
    for col in target_cols:
        result[col] = _transform_text_series(result[col], _strip_value)

    logger.debug("strip_chars processed %d columns", len(target_cols))
    return result


def _reject_date_numeric_overlap(
    date_cols: tuple[str, ...] | None,
    numeric_cols: tuple[str, ...],
    *,
    argument: str,
    operation: str,
) -> None:
    """Reject columns converted to UTC datetime by ``parse_dates`` before a numeric step."""
    if not date_cols:
        return
    date_set = set(date_cols)
    overlap = [col for col in numeric_cols if col in date_set]
    if overlap:
        raise ValidationError(
            f"Columns {overlap} are parsed as dates and cannot be used with {operation}",
            argument=argument,
        )


def _validate_clean_column_types(
    df: pd.DataFrame,
    *,
    date_cols: tuple[str, ...] | None,
    impute_strategy: _ImputeStrategy | None,
    impute_cols: tuple[str, ...] | None,
    outlier_method: _OutlierMethod | None,
    outlier_cols: tuple[str, ...] | None,
    text_cols: tuple[str, ...] | None,
) -> None:
    """Validate upfront column dtype compatibility for all enabled ``clean()`` steps."""
    if text_cols is not None:
        _validate_text_columns(df, text_cols, argument="text_columns")
    if impute_strategy in ("mean", "median") and impute_cols is not None:
        _reject_date_numeric_overlap(
            date_cols,
            impute_cols,
            argument="impute_columns",
            operation=f"strategy '{impute_strategy}'",
        )
        _validate_numeric_columns(
            df,
            impute_cols,
            argument="impute_columns",
            operation=f"strategy '{impute_strategy}'",
        )
    if outlier_method is not None and outlier_cols is not None:
        _reject_date_numeric_overlap(
            date_cols,
            outlier_cols,
            argument="outlier_columns",
            operation=f"method '{outlier_method}'",
        )
        _validate_numeric_columns(
            df,
            outlier_cols,
            argument="outlier_columns",
            operation=f"method '{outlier_method}'",
        )


def _validate_clean_options(
    df: pd.DataFrame,
    *,
    deduplicate: object,
    deduplicate_subset: object,
    impute_strategy: object,
    impute_columns: object,
    outlier_method: object,
    outlier_columns: object,
    outlier_threshold: object,
    date_columns: object,
    text_columns: object,
    text_case: object,
) -> tuple[
    bool,
    tuple[str, ...] | None,
    _ImputeStrategy | None,
    tuple[str, ...] | None,
    _OutlierMethod | None,
    tuple[str, ...] | None,
    float | None,
    tuple[str, ...] | None,
    tuple[str, ...] | None,
    _TextCase,
]:
    """Validate all ``clean()`` arguments before mutating or executing steps."""
    if not isinstance(deduplicate, bool):
        raise ValidationError("deduplicate must be a boolean", argument="deduplicate")
    validated_dedup_subset = _validate_column_sequence(
        df,
        deduplicate_subset,
        argument="deduplicate_subset",
        allow_none=True,
        allow_empty=False,
    )
    validated_impute_strategy = (
        None if impute_strategy is None else _validate_impute_strategy(impute_strategy)
    )
    validated_impute_cols = _validate_column_sequence(
        df,
        impute_columns,
        argument="impute_columns",
        allow_none=True,
        allow_empty=False,
    )
    validated_outlier_method = (
        None if outlier_method is None else _validate_outlier_method(outlier_method)
    )
    validated_outlier_cols = _validate_column_sequence(
        df,
        outlier_columns,
        argument="outlier_columns",
        allow_none=True,
        allow_empty=False,
    )
    validated_outlier_threshold: float | None = None
    if outlier_threshold is not None:
        ref_method: _OutlierMethod = (
            validated_outlier_method if validated_outlier_method is not None else "iqr"
        )
        validated_outlier_threshold = _validate_outlier_threshold(
            outlier_threshold,
            method=ref_method,
            argument="outlier_threshold",
        )
    validated_date_cols = _validate_column_sequence(
        df,
        date_columns,
        argument="date_columns",
        allow_none=True,
        allow_empty=False,
    )
    validated_text_cols = _validate_column_sequence(
        df,
        text_columns,
        argument="text_columns",
        allow_none=True,
        allow_empty=False,
    )
    validated_text_case = _validate_text_case(text_case, argument="text_case")
    _validate_clean_column_types(
        df,
        date_cols=validated_date_cols,
        impute_strategy=validated_impute_strategy,
        impute_cols=validated_impute_cols,
        outlier_method=validated_outlier_method,
        outlier_cols=validated_outlier_cols,
        text_cols=validated_text_cols,
    )

    return (
        deduplicate,
        validated_dedup_subset,
        validated_impute_strategy,
        validated_impute_cols,
        validated_outlier_method,
        validated_outlier_cols,
        validated_outlier_threshold,
        validated_date_cols,
        validated_text_cols,
        validated_text_case,
    )


def clean(
    df: pd.DataFrame,
    *,
    deduplicate: bool = True,
    deduplicate_subset: Sequence[str] | None = None,
    impute_strategy: _ImputeStrategy | None = None,
    impute_columns: Sequence[str] | None = None,
    outlier_method: _OutlierMethod | None = None,
    outlier_columns: Sequence[str] | None = None,
    outlier_threshold: float | None = None,
    date_columns: Sequence[str] | None = None,
    text_columns: Sequence[str] | None = None,
    text_case: _TextCase = "lower",
) -> tuple[pd.DataFrame, CleaningReport]:
    """Run enabled cleaning steps in fixed contractual order and return a report.

    Execution order (``FR-DA-11``):
    1. ``normalize_text`` (when ``text_columns`` is provided)
    2. ``parse_dates`` (when ``date_columns`` is provided)
    3. ``drop_duplicates`` (when ``deduplicate=True``)
    4. ``impute`` (when ``impute_strategy`` is provided)
    5. ``drop_outliers`` (when ``outlier_method`` is provided)

    Args:
        df: Input ``pandas.DataFrame`` (never mutated).
        deduplicate: Whether to drop duplicate rows (default ``True``).
        deduplicate_subset: Optional columns used for duplicate detection.
        impute_strategy: Optional imputation strategy (``None`` disables step).
        impute_columns: Optional columns targeted by imputation.
        outlier_method: Optional outlier detection method (``None`` disables step).
        outlier_columns: Optional numeric columns targeted by outlier removal.
        outlier_threshold: Optional positive finite threshold for outlier removal.
        date_columns: Optional columns parsed to UTC datetimes.
        text_columns: Optional string columns normalized for whitespace/accents/case.
        text_case: Target casing for ``normalize_text`` (default ``"lower"``).

    Returns:
        Tuple ``(cleaned_df, CleaningReport)``.

    Raises:
        ValidationError: If any argument or targeted column is invalid.

    Example:
        >>> frame = pd.DataFrame({"city": [" Bénin ", " Bénin "], "price": [100.0, 100.0]})
        >>> cleaned, report = clean(frame, text_columns=["city"])
        >>> (len(cleaned), report.duplicates_removed, report.steps_applied)
        (1, 1, ('normalize_text', 'drop_duplicates'))
    """
    validated_df = _validate_dataframe(df)
    (
        do_dedup,
        dedup_subset,
        imp_strategy,
        imp_cols,
        out_method,
        out_cols,
        out_thresh,
        date_cols,
        text_cols,
        validated_case,
    ) = _validate_clean_options(
        validated_df,
        deduplicate=deduplicate,
        deduplicate_subset=deduplicate_subset,
        impute_strategy=impute_strategy,
        impute_columns=impute_columns,
        outlier_method=outlier_method,
        outlier_columns=outlier_columns,
        outlier_threshold=outlier_threshold,
        date_columns=date_columns,
        text_columns=text_columns,
        text_case=text_case,
    )

    input_rows = len(validated_df)
    current = _copy_dataframe(validated_df)
    steps_applied: list[str] = []
    text_normalized: tuple[str, ...] = ()
    dates_parsed = 0
    duplicates_removed = 0
    values_imputed = 0
    rows_dropped_by_imputation = 0
    outliers_removed = 0

    if text_cols is not None:
        current = normalize_text(current, columns=text_cols, case=validated_case)
        text_normalized = text_cols
        steps_applied.append("normalize_text")

    if date_cols is not None:
        non_missing_before = {col: current[col].notna() for col in date_cols}
        current = parse_dates(current, columns=date_cols)
        dates_parsed = sum(
            int((non_missing_before[col] & current[col].notna()).sum())
            for col in date_cols
        )
        steps_applied.append("parse_dates")

    if do_dedup:
        current, duplicates_removed = drop_duplicates(current, subset=dedup_subset)
        steps_applied.append("drop_duplicates")

    if imp_strategy is not None:
        current, imp_count = impute(current, strategy=imp_strategy, columns=imp_cols)
        if imp_strategy == "drop":
            rows_dropped_by_imputation = imp_count
        else:
            values_imputed = imp_count
        steps_applied.append("impute")

    if out_method is not None:
        outlier_res = drop_outliers(
            current,
            columns=out_cols,
            method=out_method,
            threshold=out_thresh,
        )
        current = outlier_res.cleaned
        outliers_removed = len(outlier_res.excluded)
        steps_applied.append("drop_outliers")

    report = CleaningReport(
        input_rows=input_rows,
        output_rows=len(current),
        duplicates_removed=duplicates_removed,
        values_imputed=values_imputed,
        outliers_removed=outliers_removed,
        dates_parsed=dates_parsed,
        text_columns_normalized=text_normalized,
        steps_applied=tuple(steps_applied),
        rows_dropped_by_imputation=rows_dropped_by_imputation,
    )
    return (current, report)
