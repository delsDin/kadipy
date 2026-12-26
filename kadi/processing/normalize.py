"""Pure in-memory tabular data normalization functions for KadiPy 2.0.0.

Implements ``snake_case_columns``, ``convert_units``, ``convert_currency``,
``to_crop_code``, ``to_market``, and ``add_geometry`` conforming to
``FR-DA-30`` through ``FR-DA-36``, ``CC-02``, ``CC-03``, ``CC-07``, ``CC-11``,
``CC-13``, ``CC-15``, ``ADR-0003``, ``ADR-0004``, ``ADR-0006``, ``ADR-0009``,
``docs/specifications/contracts/processing-contracts.md`` (§3.3),
``docs/specifications/contracts/dataframe-contracts.md``, and
``docs/specifications/contracts/units-and-currencies.md``.

Every public function treats its input ``pd.DataFrame`` as immutable, performs
zero file/network/environment access, keeps ``shapely`` strictly lazy-imported,
and depends internally only on ``kadi.errors``. Built-in crop and market
reference datasets remain gated by ``G4`` / ``DE-3``.
"""

from __future__ import annotations

import copy
import logging
import math
import re
import unicodedata
from collections.abc import Mapping, Sequence
from typing import Any, Literal

import numpy as np
import pandas as pd

from kadi.errors import ConfigurationError, ValidationError

__all__ = [
    "add_geometry",
    "convert_currency",
    "convert_units",
    "snake_case_columns",
    "to_crop_code",
    "to_market",
]

type _CurrencyCode = Literal["XOF", "EUR", "USD"]

logger = logging.getLogger("kadi.processing.normalize")

_NON_ALNUM_RE = re.compile(r"[^A-Za-z0-9]+")

_MASS_FACTORS_TO_KG: dict[str, float] = {
    "kg": 1.0,
    "g": 0.001,
    "t": 1000.0,
    "quintal": 100.0,
    "lb": 0.45359237,
    "sac_50kg": 50.0,
    "sac_80kg": 80.0,
    "sac_100kg": 100.0,
}

_MASS_UNIT_ALIASES: dict[str, str] = {
    "kg": "kg",
    "kilogram": "kg",
    "kilograms": "kg",
    "kilogramme": "kg",
    "kilogrammes": "kg",
    "g": "g",
    "gram": "g",
    "grams": "g",
    "gramme": "g",
    "grammes": "g",
    "t": "t",
    "tonne": "t",
    "tonnes": "t",
    "metric_ton": "t",
    "metric_tons": "t",
    "mt": "t",
    "quintal": "quintal",
    "q": "quintal",
    "quintaux": "quintal",
    "lb": "lb",
    "pound": "lb",
    "pounds": "lb",
    "livre": "lb",
    "livres": "lb",
    "sac_50kg": "sac_50kg",
    "bag_50kg": "sac_50kg",
    "sac50": "sac_50kg",
    "sac_50": "sac_50kg",
    "sac_80kg": "sac_80kg",
    "bag_80kg": "sac_80kg",
    "sac80": "sac_80kg",
    "sac_80": "sac_80kg",
    "sac_100kg": "sac_100kg",
    "bag_100kg": "sac_100kg",
    "sac100": "sac_100kg",
    "sac_100": "sac_100kg",
}

_ACCEPTED_CANONICAL_UNITS: tuple[str, ...] = tuple(sorted(_MASS_FACTORS_TO_KG))
_SUPPORTED_CURRENCIES: frozenset[str] = frozenset({"XOF", "EUR", "USD"})

_WGS84_LAT_MIN = -90.0
_WGS84_LAT_MAX = 90.0
_WGS84_LON_MIN = -180.0
_WGS84_LON_MAX = 180.0

_MARKET_LAT_COL = "market_lat"
_MARKET_LON_COL = "market_lon"

_IMMUTABLE_OBJECT_TYPES: tuple[type, ...] = (
    str,
    bytes,
    int,
    float,
    bool,
    type(None),
)


def _validate_dataframe(df: object) -> pd.DataFrame:
    """Validate that ``df`` is a ``pandas.DataFrame``."""
    if not isinstance(df, pd.DataFrame):
        raise ValidationError(
            "df must be a pandas.DataFrame",
            argument="df",
        )
    return df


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


def _is_real_numeric_dtype(dtype: Any) -> bool:
    """Return ``True`` for real numeric dtypes excluding boolean and complex dtypes."""
    return bool(
        pd.api.types.is_numeric_dtype(dtype)
        and not pd.api.types.is_bool_dtype(dtype)
        and not pd.api.types.is_complex_dtype(dtype)
    )


def _is_scalar_missing(value: object) -> bool:
    """Return ``True`` if ``value`` is a KadiPy §2.4 scalar missing sentinel."""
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


def _is_arrow_string_dtype(dtype: Any) -> bool:
    """Return ``True`` if ``dtype`` is an Arrow string dtype."""
    if not isinstance(dtype, pd.ArrowDtype):
        return False
    dtype_str = str(dtype).lower()
    return dtype_str.startswith(("string", "large_string", "utf8", "large_utf8"))


def _validate_column_name(df: pd.DataFrame, column: object, *, argument: str) -> str:
    """Validate a required string column name against ``df.columns``."""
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


def _validate_real_numeric_column(
    df: pd.DataFrame,
    column: object,
    *,
    argument: str,
) -> str:
    """Validate that ``column`` exists and has a real numeric non-boolean dtype."""
    col_name = _validate_column_name(df, column, argument=argument)
    if not _is_real_numeric_dtype(df[col_name].dtype):
        raise ValidationError(
            f"Column '{col_name}' in {argument} must have a real numeric non-boolean dtype",
            argument=argument,
        )
    return col_name


def _validate_text_column(df: pd.DataFrame, column: object, *, argument: str) -> str:
    """Validate that ``column`` exists and contains only strings or missing values."""
    col_name = _validate_column_name(df, column, argument=argument)
    series = df[col_name]
    dtype = series.dtype
    if isinstance(dtype, pd.StringDtype) or _is_arrow_string_dtype(dtype):
        return col_name
    if pd.api.types.is_object_dtype(dtype) and all(
        _is_scalar_missing(val) or isinstance(val, str) for val in series.tolist()
    ):
        return col_name
    raise ValidationError(
        f"Column '{col_name}' in {argument} must contain string values only",
        argument=argument,
    )


def _validate_output_column(
    df: pd.DataFrame,
    source_col: str,
    output_column: object,
    *,
    argument: str = "output_column",
) -> str:
    """Validate ``output_column`` and reject accidental overwrite of another column (T9-C3)."""
    if output_column is None:
        return source_col
    if not isinstance(output_column, str) or not output_column.strip():
        raise ValidationError(
            f"{argument} must be None or a non-empty string column name",
            argument=argument,
        )
    if output_column != source_col and output_column in df.columns:
        raise ValidationError(
            f"{argument} '{output_column}' already exists in df",
            argument=argument,
        )
    return output_column


def _normalize_lookup_key(text: str) -> str:
    """Normalize a crop or market lookup key deterministically without fuzzy matching (T9-C2)."""
    decomposed = unicodedata.normalize("NFKD", text.strip())
    without_marks = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    recomposed = unicodedata.normalize("NFC", without_marks).casefold()
    return " ".join(recomposed.split())


def _build_string_series(
    values: list[str | None],
    *,
    index: pd.Index[Any],
    source_dtype: Any,
) -> pd.Series[Any]:
    """Build a string output Series preserving ``StringDtype`` / Arrow string or ``object``."""
    if isinstance(source_dtype, (pd.StringDtype, pd.ArrowDtype)):
        return pd.Series(values, index=index, dtype=source_dtype)
    return pd.Series(values, index=index, dtype="object")


def _resolve_mass_unit(unit: object, *, argument: str) -> str:
    """Resolve a mass unit or contractual alias to its canonical unit key."""
    if not isinstance(unit, str):
        raise ValidationError(
            f"{argument} must be a unit string. Accepted units: "
            f"{', '.join(_ACCEPTED_CANONICAL_UNITS)}",
            argument=argument,
        )
    normalized = unit.strip().lower()
    canonical = _MASS_UNIT_ALIASES.get(normalized)
    if canonical is None:
        raise ValidationError(
            f"Unknown mass unit in {argument}. Accepted units: "
            f"{', '.join(_ACCEPTED_CANONICAL_UNITS)}",
            argument=argument,
        )
    return canonical


def _validate_currency_code(code: object, *, argument: str) -> _CurrencyCode:
    """Validate an uppercase ISO 4217 currency code in ``{'XOF', 'EUR', 'USD'}``."""
    if not isinstance(code, str) or code not in _SUPPORTED_CURRENCIES:
        raise ValidationError(
            f"{argument} must be one of {sorted(_SUPPORTED_CURRENCIES)}",
            argument=argument,
        )
    return code  # type: ignore[return-value]


def _build_crop_lookup(mapping: object) -> dict[str, str]:
    """Validate and normalize an explicit crop alias-to-code mapping (T9-C4)."""
    if not isinstance(mapping, Mapping):
        raise ValidationError(
            "mapping must be a mapping of crop aliases to non-empty reference codes",
            argument="mapping",
        )
    lookup: dict[str, str] = {}
    for raw_key, raw_code in mapping.items():
        if not isinstance(raw_key, str):
            raise ValidationError(
                "mapping keys must be non-empty strings",
                argument="mapping",
            )
        norm_key = _normalize_lookup_key(raw_key)
        if not norm_key:
            raise ValidationError(
                "mapping keys must not be blank after normalization",
                argument="mapping",
            )
        if not isinstance(raw_code, str) or not raw_code.strip():
            raise ValidationError(
                "mapping values must be non-empty string codes",
                argument="mapping",
            )
        if norm_key in lookup:
            raise ValidationError(
                "mapping contains colliding keys after normalization",
                argument="mapping",
            )
        lookup[norm_key] = raw_code
    return lookup


def _parse_market_record(record: object) -> tuple[str, float, float]:
    """Validate one market reference entry (``name``, ``lat``, ``lon``) (T9-C5)."""
    if not isinstance(record, Mapping):
        raise ValidationError(
            "reference values must be mappings containing 'name', 'lat', and 'lon'",
            argument="reference",
        )
    name = record.get("name")
    lat = record.get("lat")
    lon = record.get("lon")
    if not isinstance(name, str) or not name.strip():
        raise ValidationError(
            "reference entry 'name' must be a non-empty string",
            argument="reference",
        )
    if not _is_finite_real(lat) or not (
        _WGS84_LAT_MIN <= float(lat) <= _WGS84_LAT_MAX  # type: ignore[arg-type]
    ):
        raise ValidationError(
            "reference entry 'lat' must be a finite number in [-90.0, 90.0]",
            argument="reference",
        )
    if not _is_finite_real(lon) or not (
        _WGS84_LON_MIN <= float(lon) <= _WGS84_LON_MAX  # type: ignore[arg-type]
    ):
        raise ValidationError(
            "reference entry 'lon' must be a finite number in [-180.0, 180.0]",
            argument="reference",
        )
    return (name, float(lat), float(lon))  # type: ignore[arg-type]


def _build_market_lookup(reference: object) -> dict[str, tuple[str, float, float]]:
    """Validate and normalize an explicit market reference mapping (T9-C5)."""
    if not isinstance(reference, Mapping):
        raise ValidationError(
            "reference must be a mapping of market aliases to market records",
            argument="reference",
        )
    lookup: dict[str, tuple[str, float, float]] = {}
    for raw_key, record in reference.items():
        if not isinstance(raw_key, str):
            raise ValidationError(
                "reference keys must be non-empty strings",
                argument="reference",
            )
        norm_key = _normalize_lookup_key(raw_key)
        if not norm_key:
            raise ValidationError(
                "reference keys must not be blank after normalization",
                argument="reference",
            )
        if norm_key in lookup:
            raise ValidationError(
                "reference contains colliding keys after normalization",
                argument="reference",
            )
        lookup[norm_key] = _parse_market_record(record)
    return lookup


def _import_shapely_point() -> Any:
    """Lazily import ``shapely.geometry.Point`` (ADR-0009, FR-DA-36)."""
    try:
        from shapely.geometry import Point
    except ImportError as exc:
        raise ConfigurationError(
            "add_geometry requires 'shapely'. Install with: "
            "pip install 'kadipy[geospatial]'",
            key="shapely",
            extra="geospatial",
        ) from exc
    return Point


def _validate_wgs84_array(
    arr: np.ndarray[Any, Any],
    *,
    argument: str,
    low: float,
    high: float,
) -> None:
    """Validate that all non-missing coordinates are finite and within WGS84 limits."""
    present = ~np.isnan(arr)
    if not present.any():
        return
    present_vals = arr[present]
    if not np.isfinite(present_vals).all():
        raise ValidationError(
            f"Column in {argument} contains non-finite coordinate values",
            argument=argument,
        )
    if ((present_vals < low) | (present_vals > high)).any():
        raise ValidationError(
            f"Column in {argument} contains coordinates outside [{low}, {high}]",
            argument=argument,
        )


def snake_case_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize DataFrame column names to lowercase ASCII ``snake_case`` (FR-DA-30).

    Applies NFKD decomposition and ASCII encoding (dropping combining marks),
    replaces non-alphanumeric runs with ``_``, strips leading/trailing ``_``,
    and lowercases. Rejects non-string labels, duplicate input labels, empty
    normalized names, and post-normalization collisions.

    Args:
        df: Input DataFrame (never mutated).

    Returns:
        Copied DataFrame with normalized ASCII ``snake_case`` column names,
        preserving index, row order, and cell values.

    Raises:
        ValidationError: If ``df`` is not a DataFrame, contains non-string or
            duplicate column labels, produces an empty column name, or causes a
            column name collision.

    Example:
        >>> import pandas as pd
        >>> df = pd.DataFrame({"Prix (XOF/kg)": [250.0], "Marché Principal": ["Cotonou"]})
        >>> list(snake_case_columns(df).columns)
        ['prix_xof_kg', 'marche_principal']
    """
    frame = _validate_dataframe(df)
    if frame.columns.has_duplicates:
        raise ValidationError(
            "df contains duplicate column labels",
            argument="df",
        )

    normalized_cols: list[str] = []
    seen: set[str] = set()
    for raw_col in frame.columns:
        if not isinstance(raw_col, str):
            raise ValidationError(
                "df column labels must be strings",
                argument="df",
            )
        ascii_text = (
            unicodedata.normalize("NFKD", raw_col)
            .encode("ascii", "ignore")
            .decode("ascii")
        )
        slug = _NON_ALNUM_RE.sub("_", ascii_text).strip("_").lower()
        if not slug:
            raise ValidationError(
                "Normalized column name cannot be empty",
                argument="df",
            )
        if slug in seen:
            raise ValidationError(
                f"Column normalization collision on '{slug}'",
                argument="df",
            )
        seen.add(slug)
        normalized_cols.append(slug)

    result = _copy_dataframe(frame)
    result.columns = pd.Index(normalized_cols)
    logger.debug("snake_case_columns normalized %d column(s)", len(normalized_cols))
    return result


def convert_units(
    df: pd.DataFrame,
    *,
    column: str,
    from_unit: str,
    to_unit: str = "kg",
    output_column: str | None = None,
) -> pd.DataFrame:
    """Convert mass values between contractual units via exact kg factors (FR-DA-31, FR-DA-32).

    Uses the exact factor table in ``units-and-currencies.md`` §2 without
    implicit rounding. Missing values remain missing.

    Args:
        df: Input DataFrame (never mutated).
        column: Name of the real numeric column to convert.
        from_unit: Source mass unit or accepted alias (stripped, case-insensitive).
        to_unit: Target mass unit or accepted alias. Defaults to ``"kg"``.
        output_column: Optional destination column name. When ``None`` or equal
            to ``column``, replaces ``column`` in the returned copy.

    Returns:
        Copied DataFrame with converted ``float64`` values and preserved index.

    Raises:
        ValidationError: If ``df`` is not a DataFrame, ``column`` is missing or
            non-numeric/boolean/complex, ``from_unit`` or ``to_unit`` is unknown,
            or ``output_column`` is invalid or collides with another column.

    Example:
        >>> import pandas as pd
        >>> df = pd.DataFrame({"mass": [2.0, None]})
        >>> out = convert_units(df, column="mass", from_unit="sac_50kg", to_unit="kg", output_column="mass_kg")
        >>> float(out.loc[0, "mass_kg"])
        100.0
    """
    frame = _validate_dataframe(df)
    col_name = _validate_real_numeric_column(frame, column, argument="column")
    src_key = _resolve_mass_unit(from_unit, argument="from_unit")
    dst_key = _resolve_mass_unit(to_unit, argument="to_unit")
    target_col = _validate_output_column(frame, col_name, output_column)

    raw_values = frame[col_name].to_numpy(dtype="float64", na_value=np.nan)
    if src_key == dst_key:
        converted = raw_values.copy()
    else:
        factor = _MASS_FACTORS_TO_KG[src_key] / _MASS_FACTORS_TO_KG[dst_key]
        converted = raw_values * factor

    result = _copy_dataframe(frame)
    result[target_col] = pd.Series(converted, index=result.index, dtype="float64")
    logger.debug(
        "convert_units converted '%s' from %s to %s", col_name, src_key, dst_key
    )
    return result


def convert_currency(
    df: pd.DataFrame,
    *,
    column: str,
    from_currency: _CurrencyCode,
    to_currency: _CurrencyCode,
    rate: float,
    output_column: str | None = None,
) -> pd.DataFrame:
    """Convert monetary values between XOF, EUR, and USD using an explicit rate (FR-DA-33).

    ``rate`` always represents ``1 from_currency = rate to_currency``. Performs
    zero network calls and uses zero hardcoded exchange rates.

    Args:
        df: Input DataFrame (never mutated).
        column: Name of the real numeric column to convert.
        from_currency: Source ISO 4217 code (``"XOF"``, ``"EUR"``, or ``"USD"``).
        to_currency: Target ISO 4217 code (``"XOF"``, ``"EUR"``, or ``"USD"``).
        rate: Mandatory finite strictly positive conversion rate (must equal
            ``1.0`` when ``from_currency == to_currency``).
        output_column: Optional destination column name. When ``None`` or equal
            to ``column``, replaces ``column`` in the returned copy.

    Returns:
        Copied DataFrame with converted ``float64`` monetary values.

    Raises:
        ValidationError: If ``df``, ``column``, currencies, ``rate``, or
            ``output_column`` is invalid.

    Example:
        >>> import pandas as pd
        >>> df = pd.DataFrame({"price_eur": [2.0, None]})
        >>> out = convert_currency(
        ...     df,
        ...     column="price_eur",
        ...     from_currency="EUR",
        ...     to_currency="XOF",
        ...     rate=655.957,
        ...     output_column="price_xof",
        ... )
        >>> round(float(out.loc[0, "price_xof"]), 3)
        1311.914
    """
    frame = _validate_dataframe(df)
    col_name = _validate_real_numeric_column(frame, column, argument="column")
    src_curr = _validate_currency_code(from_currency, argument="from_currency")
    dst_curr = _validate_currency_code(to_currency, argument="to_currency")
    if not _is_finite_real(rate) or float(rate) <= 0.0:
        raise ValidationError(
            "rate must be a finite strictly positive number",
            argument="rate",
        )
    rate_f = float(rate)
    if src_curr == dst_curr and rate_f != 1.0:
        raise ValidationError(
            "rate must equal 1.0 when from_currency equals to_currency",
            argument="rate",
        )
    target_col = _validate_output_column(frame, col_name, output_column)

    raw_values = frame[col_name].to_numpy(dtype="float64", na_value=np.nan)
    converted = raw_values.copy() if src_curr == dst_curr else raw_values * rate_f

    result = _copy_dataframe(frame)
    result[target_col] = pd.Series(converted, index=result.index, dtype="float64")
    logger.debug(
        "convert_currency converted '%s' from %s to %s",
        col_name,
        src_curr,
        dst_curr,
    )
    return result


def to_crop_code(
    df: pd.DataFrame,
    *,
    column: str,
    output_column: str | None = None,
    mapping: Mapping[str, str] | None = None,
) -> pd.DataFrame:
    """Map crop names to canonical reference codes using an explicit mapping (FR-DA-34).

    Uses deterministic key normalization (``strip``, NFKD accent removal,
    ``casefold``, internal whitespace compression) with zero fuzzy matching.
    Built-in crop tables remain gated by ``G4`` / ``DE-3``: passing
    ``mapping=None`` raises ``ConfigurationError``.

    Args:
        df: Input DataFrame (never mutated).
        column: Name of the string column containing crop names.
        output_column: Optional destination column name. When ``None`` or equal
            to ``column``, replaces ``column`` in the returned copy.
        mapping: Explicit alias-to-code mapping. Required while ``G4`` / ``DE-3``
            is open.

    Returns:
        Copied DataFrame with mapped crop reference codes and preserved missing
        values.

    Raises:
        ValidationError: If ``df``, ``column``, ``output_column``, or ``mapping``
            is invalid, or if any non-missing crop name is absent from ``mapping``.
        ConfigurationError: If ``mapping is None`` while the built-in crop
            reference table is gated by ``G4`` / ``DE-3``.

    Example:
        >>> import pandas as pd
        >>> df = pd.DataFrame({"crop": ["Maïs", None]})
        >>> out = to_crop_code(df, column="crop", output_column="crop_code", mapping={"mais": "0112"})
        >>> out.loc[0, "crop_code"]
        '0112'
    """
    frame = _validate_dataframe(df)
    col_name = _validate_text_column(frame, column, argument="column")
    target_col = _validate_output_column(frame, col_name, output_column)

    if mapping is None:
        raise ConfigurationError(
            "Built-in crop reference table is unavailable until governance gate "
            "G4/DE-3 is approved; pass an explicit 'mapping'.",
            key="crops_reference",
        )
    lookup = _build_crop_lookup(mapping)

    mapped: list[str | None] = []
    for val in frame[col_name].tolist():
        if _is_scalar_missing(val):
            mapped.append(None)
            continue
        norm_val = _normalize_lookup_key(str(val))
        code = lookup.get(norm_val)
        if code is None:
            raise ValidationError(
                f"Unknown crop value in column '{col_name}'",
                argument="column",
            )
        mapped.append(code)

    result = _copy_dataframe(frame)
    result[target_col] = _build_string_series(
        mapped,
        index=result.index,
        source_dtype=frame[col_name].dtype,
    )
    logger.debug("to_crop_code mapped column '%s' into '%s'", col_name, target_col)
    return result


def to_market(
    df: pd.DataFrame,
    *,
    column: str,
    output_column: str | None = None,
    reference: Mapping[str, Mapping[str, object]] | None = None,
) -> pd.DataFrame:
    """Normalize market names and attach ``market_lat`` / ``market_lon`` columns (FR-DA-35).

    Uses deterministic key normalization without fuzzy matching. Unknown
    non-missing markets populate missing values in the output name and
    coordinate columns and emit a ``WARNING`` on logger
    ``kadi.processing.normalize`` without leaking raw cell values. Missing
    inputs are preserved silently. Built-in market tables remain gated by
    ``G4`` / ``DE-3``: passing ``reference=None`` raises ``ConfigurationError``.

    Args:
        df: Input DataFrame (never mutated).
        column: Name of the string column containing market names.
        output_column: Optional destination column for normalized market names.
            When ``None`` or equal to ``column``, replaces ``column`` in the
            returned copy.
        reference: Explicit mapping from market alias to a record containing
            ``"name"`` (non-empty ``str``), ``"lat"`` (WGS84 latitude), and
            ``"lon"`` (WGS84 longitude). Required while ``G4`` / ``DE-3`` is open.

    Returns:
        Copied DataFrame with normalized market names plus ``float64`` columns
        ``market_lat`` and ``market_lon``.

    Raises:
        ValidationError: If ``df``, ``column``, ``output_column``, or
            ``reference`` is invalid, or if ``market_lat`` / ``market_lon``
            already exist in ``df.columns``.
        ConfigurationError: If ``reference is None`` while the built-in market
            reference table is gated by ``G4`` / ``DE-3``.

    Example:
        >>> import pandas as pd
        >>> ref = {"cotonou": {"name": "Cotonou", "lat": 6.37, "lon": 2.43}}
        >>> df = pd.DataFrame({"market": ["  COTONOU "]})
        >>> out = to_market(df, column="market", reference=ref)
        >>> (out.loc[0, "market"], float(out.loc[0, "market_lat"]))
        ('Cotonou', 6.37)
    """
    frame = _validate_dataframe(df)
    col_name = _validate_text_column(frame, column, argument="column")
    target_col = _validate_output_column(frame, col_name, output_column)

    if _MARKET_LAT_COL in frame.columns or _MARKET_LON_COL in frame.columns:
        raise ValidationError(
            f"df already contains '{_MARKET_LAT_COL}' or '{_MARKET_LON_COL}'",
            argument="df",
        )
    if target_col in {_MARKET_LAT_COL, _MARKET_LON_COL}:
        raise ValidationError(
            f"output_column cannot collide with '{_MARKET_LAT_COL}' or '{_MARKET_LON_COL}'",
            argument="output_column",
        )
    if reference is None:
        raise ConfigurationError(
            "Built-in market reference table is unavailable until governance gate "
            "G4/DE-3 is approved; pass an explicit 'reference'.",
            key="markets_reference",
        )
    lookup = _build_market_lookup(reference)

    names: list[str | None] = []
    lats: list[float] = []
    lons: list[float] = []
    unknown_count = 0

    for val in frame[col_name].tolist():
        if _is_scalar_missing(val):
            names.append(None)
            lats.append(float("nan"))
            lons.append(float("nan"))
            continue
        entry = lookup.get(_normalize_lookup_key(str(val)))
        if entry is None:
            unknown_count += 1
            names.append(None)
            lats.append(float("nan"))
            lons.append(float("nan"))
        else:
            canon_name, lat_val, lon_val = entry
            names.append(canon_name)
            lats.append(lat_val)
            lons.append(lon_val)

    if unknown_count > 0:
        logger.warning(
            "to_market encountered %d unknown market value(s) in column '%s'; "
            "populated missing values.",
            unknown_count,
            col_name,
        )

    result = _copy_dataframe(frame)
    result[target_col] = _build_string_series(
        names,
        index=result.index,
        source_dtype=frame[col_name].dtype,
    )
    result[_MARKET_LAT_COL] = pd.Series(lats, index=result.index, dtype="float64")
    result[_MARKET_LON_COL] = pd.Series(lons, index=result.index, dtype="float64")
    return result


def add_geometry(
    df: pd.DataFrame,
    *,
    lat_col: str,
    lon_col: str,
    geometry_col: str = "geometry",
) -> pd.DataFrame:
    """Create a WGS84 ``shapely.geometry.Point(lon, lat)`` column lazily (FR-DA-36, ADR-0009).

    Rows where either ``lat_col`` or ``lon_col`` is missing receive ``None``.
    Non-missing coordinates must be finite and within legal WGS84 bounds.
    ``shapely`` is imported strictly inside this function at call time.

    Args:
        df: Input DataFrame (never mutated).
        lat_col: Name of the real numeric latitude column (decimal degrees).
        lon_col: Name of the real numeric longitude column (decimal degrees).
        geometry_col: Destination geometry column name. Defaults to ``"geometry"``.

    Returns:
        Copied DataFrame with an ``object`` column containing ``Point(lon, lat)``
        or ``None`` entries.

    Raises:
        ValidationError: If ``df``, ``lat_col``, ``lon_col``, or ``geometry_col``
            is invalid, if ``lat_col == lon_col``, if ``geometry_col`` already
            exists in ``df.columns``, or if any non-missing coordinate is
            non-finite or outside WGS84 limits.
        ConfigurationError: If ``shapely`` is not installed (``key="shapely"``,
            ``extra="geospatial"``).

    Example:
        >>> import pandas as pd
        >>> df = pd.DataFrame({"lat": [6.37, None], "lon": [2.43, 2.0]})
        >>> out = add_geometry(df, lat_col="lat", lon_col="lon")
        >>> (out.loc[0, "geometry"].x, out.loc[0, "geometry"].y, out.loc[1, "geometry"])
        (2.43, 6.37, None)
    """
    frame = _validate_dataframe(df)
    lat_name = _validate_real_numeric_column(frame, lat_col, argument="lat_col")
    lon_name = _validate_real_numeric_column(frame, lon_col, argument="lon_col")
    if lat_name == lon_name:
        raise ValidationError(
            "lat_col and lon_col must refer to distinct columns",
            argument="lon_col",
        )
    if not isinstance(geometry_col, str) or not geometry_col.strip():
        raise ValidationError(
            "geometry_col must be a non-empty string column name",
            argument="geometry_col",
        )
    if geometry_col in frame.columns:
        raise ValidationError(
            f"geometry_col '{geometry_col}' already exists in df",
            argument="geometry_col",
        )

    lat_arr = frame[lat_name].to_numpy(dtype="float64", na_value=np.nan)
    lon_arr = frame[lon_name].to_numpy(dtype="float64", na_value=np.nan)
    _validate_wgs84_array(
        lat_arr,
        argument="lat_col",
        low=_WGS84_LAT_MIN,
        high=_WGS84_LAT_MAX,
    )
    _validate_wgs84_array(
        lon_arr,
        argument="lon_col",
        low=_WGS84_LON_MIN,
        high=_WGS84_LON_MAX,
    )

    point_cls = _import_shapely_point()
    geometries: list[object] = [
        None
        if (np.isnan(lat_val) or np.isnan(lon_val))
        else point_cls(float(lon_val), float(lat_val))
        for lat_val, lon_val in zip(lat_arr, lon_arr, strict=True)
    ]

    result = _copy_dataframe(frame)
    result[geometry_col] = pd.Series(geometries, index=result.index, dtype="object")
    logger.debug("add_geometry created '%s' for %d row(s)", geometry_col, len(result))
    return result
