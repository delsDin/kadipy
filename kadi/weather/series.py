"""Daily weather time-series validation, construction, and merging for ``kadi.weather``.

Provides the immutable :class:`WeatherSeries` container, pure validation
(:func:`validate_weather_series`), daily calendar grid construction with
approved gap handling (:func:`build_daily_series`, ``FR-WE-20`` to ``FR-WE-24``,
``CR-0003`` / ``DC-WE-05``), and pure multi-source precipitation merging
(:func:`merge_precipitation_series`).

All functions in this module are pure, network-free, and never mutate caller-
supplied :class:`pandas.DataFrame` instances.
"""

from __future__ import annotations

from dataclasses import InitVar, dataclass, field
from datetime import date, datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from kadi._types import DateInput, ProvenanceEntry
from kadi.errors import ValidationError
from kadi.weather.location import Location

__all__ = [
    "BENIN_TIMEZONE",
    "WeatherSeries",
    "build_daily_series",
    "merge_precipitation_series",
    "validate_weather_series",
]

BENIN_TIMEZONE: str = "Africa/Porto-Novo"
_BENIN_TZ = ZoneInfo(BENIN_TIMEZONE)

_TEMP_MIN_BOUND_C: float = -5.0
_TEMP_MAX_BOUND_C: float = 55.0
_PCT_MIN_BOUND: float = 0.0
_PCT_MAX_BOUND: float = 100.0

_TEMPERATURE_COLUMNS: tuple[str, ...] = (
    "temp_min_c",
    "temp_max_c",
    "temp_mean_c",
)
_NON_NEGATIVE_COLUMNS: tuple[str, ...] = (
    "precip_mm",
    "wind_speed_m_s",
    "solar_radiation_mj_m2",
)
_PERCENTAGE_COLUMNS: tuple[str, ...] = (
    "precip_prob_pct",
    "daily_precip_prob_pct",
    "relative_humidity_pct",
)
_ALL_NUMERIC_WEATHER_COLUMNS: tuple[str, ...] = (
    "precip_mm",
    "temp_min_c",
    "temp_max_c",
    "temp_mean_c",
    "precip_prob_pct",
    "daily_precip_prob_pct",
    "relative_humidity_pct",
    "wind_speed_m_s",
    "solar_radiation_mj_m2",
)


def _is_strict_date(value: object) -> bool:
    """Return ``True`` if ``value`` is a ``datetime.date`` (excluding ``datetime``)."""
    return isinstance(value, date) and not isinstance(value, datetime)


def _parse_iso_date_string(raw: str, *, argument: str) -> date:
    """Parse an ISO-8601 date or datetime string into a Benin local calendar date."""
    cleaned = raw.strip()
    if not cleaned:
        raise ValidationError("must be a non-empty ISO-8601 date", argument=argument)
    try:
        return date.fromisoformat(cleaned)
    except ValueError:
        pass
    try:
        parsed_dt = datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValidationError(
            f"invalid ISO-8601 date string '{cleaned}'",
            argument=argument,
        ) from exc
    if parsed_dt.tzinfo is not None:
        return parsed_dt.astimezone(_BENIN_TZ).date()
    return parsed_dt.date()


def _parse_calendar_date(value: DateInput, *, argument: str) -> date:
    """Parse ``DateInput`` into a Benin local calendar ``datetime.date`` (CC-12)."""
    if isinstance(value, bool) or value is None:
        raise ValidationError(
            "must be an ISO-8601 date string, datetime.date, or datetime.datetime",
            argument=argument,
        )
    if isinstance(value, datetime):
        if pd.isna(value):
            raise ValidationError("must not be NaT", argument=argument)
        return (
            value.astimezone(_BENIN_TZ).date()
            if value.tzinfo is not None
            else value.date()
        )
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return _parse_iso_date_string(value, argument=argument)
    raise ValidationError(
        f"unsupported date type '{type(value).__name__}'",
        argument=argument,
    )


def _parse_date_sequence(values: object) -> pd.DatetimeIndex:
    """Parse a sequence of dates or ISO strings into a normalized ``DatetimeIndex``."""
    parsed: list[pd.Timestamp] = []
    for item in values:  # type: ignore[attr-defined]
        day = _parse_calendar_date(item, argument="date")
        parsed.append(pd.Timestamp(day))
    return pd.DatetimeIndex(parsed, name="date")


def _to_benin_midnight_index(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Project a non-NaT ``DatetimeIndex`` onto Benin civil midnight without mutating input."""
    if index.tz is not None:
        return index.tz_convert(_BENIN_TZ).tz_localize(None).normalize()
    return index.normalize()


def _normalize_datetime_index(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Normalize an existing ``DatetimeIndex`` to Benin civil midnight timestamps."""
    if index.isna().any():
        raise ValidationError(
            "date index contains missing (NaT) values", argument="date"
        )
    normalized = _to_benin_midnight_index(index)
    normalized.name = "date"
    return normalized


def _extract_sorted_daily_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Copy ``df``, normalize its daily ``date`` index, reject duplicates, and sort."""
    work = df.copy(deep=True)
    if isinstance(work.index, pd.DatetimeIndex):
        date_index = _normalize_datetime_index(work.index)
    elif "date" in work.columns:
        raw_dates = work["date"]
        if isinstance(
            raw_dates.dtype, pd.DatetimeTZDtype
        ) or pd.api.types.is_datetime64_any_dtype(raw_dates):
            date_index = _normalize_datetime_index(pd.DatetimeIndex(raw_dates))
        else:
            date_index = _parse_date_sequence(raw_dates.tolist())
        work = work.drop(columns=["date"])
    elif len(work) == 0 and isinstance(work.index, pd.RangeIndex):
        date_index = pd.DatetimeIndex([], name="date")
    elif pd.api.types.is_numeric_dtype(work.index) or pd.api.types.is_bool_dtype(
        work.index
    ):
        raise ValidationError(
            "DataFrame must have a DatetimeIndex or a 'date' column",
            argument="date",
        )
    else:
        date_index = _parse_date_sequence(work.index.tolist())

    if date_index.has_duplicates:
        raise ValidationError(
            "duplicate calendar dates are not allowed",
            argument="date",
        )

    work.index = date_index
    return work.sort_index()


def _coerce_float64_column(series: pd.Series, *, column: str) -> pd.Series:
    """Validate and coerce a weather numeric column to finite-or-NaN ``float64``."""
    if pd.api.types.is_bool_dtype(series.dtype):
        raise ValidationError(
            f"column '{column}' must contain numeric values, not booleans",
            argument=column,
        )
    if series.dtype == object:
        for val in series:
            if isinstance(val, bool):
                raise ValidationError(
                    f"column '{column}' must contain numeric values, not booleans",
                    argument=column,
                )
    try:
        numeric = pd.to_numeric(series, errors="raise").astype("float64")
    except (TypeError, ValueError) as exc:
        raise ValidationError(
            f"column '{column}' contains non-numeric values",
            argument=column,
        ) from exc

    arr = numeric.to_numpy(dtype=np.float64, copy=False)
    if np.isinf(arr).any():
        raise ValidationError(
            f"column '{column}' contains non-finite (+/-inf) values",
            argument=column,
        )
    return numeric


def _validate_range_columns(
    df: pd.DataFrame,
    columns: tuple[str, ...],
    *,
    min_bound: float,
    max_bound: float | None,
    unit: str,
) -> None:
    """Validate finite numeric bounds for a group of optional weather columns."""
    for col in columns:
        if col not in df.columns:
            continue
        arr = df[col].to_numpy(dtype=np.float64, copy=False)
        finite = arr[~np.isnan(arr)]
        if not finite.size:
            continue
        if max_bound is None:
            if (finite < min_bound).any():
                raise ValidationError(
                    f"column '{col}' must be >= {min_bound}", argument=col
                )
        elif (finite < min_bound).any() or (finite > max_bound).any():
            raise ValidationError(
                f"column '{col}' values must lie in [{min_bound}, {max_bound}] {unit}",
                argument=col,
            )


def _validate_column_bounds(df: pd.DataFrame) -> None:
    """Validate physical domains of all present canonical weather columns (FR-WE-22)."""
    _validate_range_columns(
        df,
        _TEMPERATURE_COLUMNS,
        min_bound=_TEMP_MIN_BOUND_C,
        max_bound=_TEMP_MAX_BOUND_C,
        unit="degC",
    )
    _validate_range_columns(
        df,
        _NON_NEGATIVE_COLUMNS,
        min_bound=0.0,
        max_bound=None,
        unit="",
    )
    _validate_range_columns(
        df,
        _PERCENTAGE_COLUMNS,
        min_bound=_PCT_MIN_BOUND,
        max_bound=_PCT_MAX_BOUND,
        unit="%",
    )
    if "temp_min_c" in df.columns and "temp_max_c" in df.columns:
        tmin = df["temp_min_c"].to_numpy(dtype=np.float64, copy=False)
        tmax = df["temp_max_c"].to_numpy(dtype=np.float64, copy=False)
        both_finite = (~np.isnan(tmin)) & (~np.isnan(tmax))
        if both_finite.any() and (tmin[both_finite] > tmax[both_finite]).any():
            raise ValidationError(
                "temp_min_c must be <= temp_max_c wherever both are finite",
                argument="temp_min_c",
            )


def _validate_source_column(df: pd.DataFrame) -> None:
    """Validate that every row of an existing ``source`` column is a non-empty string."""
    if "source" not in df.columns:
        return
    for val in df["source"]:
        if not isinstance(val, str) or not val.strip():
            raise ValidationError(
                "column 'source' must contain non-empty string identifiers",
                argument="source",
            )


def _interpolate_bounded_interior_gaps(
    values: np.ndarray,
    *,
    max_gap_days: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Linearly interpolate only interior NaN runs of length ``1..max_gap_days``.

    Runs longer than ``max_gap_days`` and leading/trailing edge gaps remain
    completely untouched as ``NaN`` (``FR-WE-21``).
    """
    result = values.astype(np.float64, copy=True)
    n = result.size
    filled_mask = np.zeros(n, dtype=bool)
    if max_gap_days <= 0 or n < 3:
        return result, filled_mask

    isna = np.isnan(result)
    if not isna.any():
        return result, filled_mask

    padded = np.empty(n + 2, dtype=bool)
    padded[0] = False
    padded[1:-1] = isna
    padded[-1] = False
    transitions = np.diff(padded.astype(np.int8))
    starts = np.flatnonzero(transitions == 1)
    ends = np.flatnonzero(transitions == -1)

    for gap_start, gap_end in zip(starts, ends, strict=True):
        gap_len = int(gap_end - gap_start)
        if gap_start == 0 or gap_end == n or gap_len > max_gap_days:
            continue
        left_val = float(result[gap_start - 1])
        right_val = float(result[gap_end])
        weights = np.arange(1, gap_len + 1, dtype=np.float64) / float(gap_len + 1)
        result[gap_start:gap_end] = left_val + (right_val - left_val) * weights
        filled_mask[gap_start:gap_end] = True

    return result, filled_mask


def _validate_non_empty_label(value: object, *, argument: str) -> str:
    """Validate and strip a non-empty string label."""
    if not isinstance(value, str) or not value.strip():
        raise ValidationError("must be a non-empty string", argument=argument)
    return value.strip()


def _validate_non_negative_int(value: object, *, argument: str) -> int:
    """Validate that ``value`` is a non-negative integer (rejecting ``bool``)."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValidationError("must be an integer >= 0", argument=argument)
    return value


def _validate_provenance_tuple(
    provenance: object,
) -> tuple[ProvenanceEntry, ...]:
    """Validate that ``provenance`` is a tuple of :class:`ProvenanceEntry`."""
    if not isinstance(provenance, tuple) or not all(
        isinstance(entry, ProvenanceEntry) for entry in provenance
    ):
        raise ValidationError(
            "must be a tuple of ProvenanceEntry instances",
            argument="input_provenance",
        )
    return provenance


def _validate_unpublished_dates(value: object) -> tuple[date, ...]:
    """Validate that ``unpublished_dates`` is a tuple of ``datetime.date`` objects."""
    if not isinstance(value, tuple) or not all(_is_strict_date(d) for d in value):
        raise ValidationError(
            "must be a tuple of datetime.date instances",
            argument="unpublished_dates",
        )
    return value


@dataclass(frozen=True, slots=True)
class WeatherSeries:
    """Immutable daily weather series with defensive tabular isolation.

    The underlying :class:`pandas.DataFrame` is accepted through the ``data``
    initialization parameter, deep-copied into a private slot, and exposed
    exclusively as fresh deep copies via :meth:`to_dataframe`. Instances do not
    expose a mutable public ``.data`` attribute.

    Args:
        data: Daily weather :class:`pandas.DataFrame` indexed by ``date``.
        location: Validated Benin :class:`Location`.
        start_date: Inclusive first calendar date of the series.
        end_date: Inclusive last calendar date of the series.
        source: Canonical source identifier (for example ``"open-meteo"`` or
            ``"merged"``).
        unpublished_dates: Tuple of requested calendar dates excluded because
            they were not yet published by the upstream source.
        filled_temp_gap_days: Number of distinct calendar days on which at least
            one temperature column (``temp_min_c`` or ``temp_max_c``) was
            linearly interpolated.
        missing_precip_days: Number of calendar days in the series where
            ``precip_mm`` is missing (``NaN``).
        simulated: Whether any contributing observation was synthetically
            generated (``CC-05``).
        input_provenance: Tuple of UTC :class:`ProvenanceEntry` records
            documenting every contributing retrieval.

    Raises:
        ValidationError: If metadata fields or data consistency checks fail.

    Example:
        >>> from datetime import UTC, date, datetime
        >>> import pandas as pd
        >>> from kadi._types import ProvenanceEntry
        >>> from kadi.weather.location import Location
        >>> loc = Location(lat=6.3654, lon=2.4183, name="Cotonou")
        >>> df = pd.DataFrame(
        ...     {
        ...         "temp_min_c": [25.0, 25.5],
        ...         "temp_max_c": [32.0, 32.5],
        ...         "temp_mean_c": [28.5, 29.0],
        ...         "precip_mm": [0.0, 4.2],
        ...         "source": ["open-meteo", "open-meteo"],
        ...     },
        ...     index=pd.date_range("2026-06-01", periods=2, freq="D", name="date"),
        ... )
        >>> prov = (ProvenanceEntry("open-meteo", False, datetime(2026, 6, 3, tzinfo=UTC)),)
        >>> series = WeatherSeries(
        ...     data=df,
        ...     location=loc,
        ...     start_date=date(2026, 6, 1),
        ...     end_date=date(2026, 6, 2),
        ...     source="open-meteo",
        ...     unpublished_dates=(),
        ...     filled_temp_gap_days=0,
        ...     missing_precip_days=0,
        ...     simulated=False,
        ...     input_provenance=prov,
        ... )
        >>> hasattr(series, "data")
        False
        >>> len(series.to_dataframe())
        2
    """

    data: InitVar[pd.DataFrame]
    location: Location
    start_date: date
    end_date: date
    source: str
    unpublished_dates: tuple[date, ...]
    filled_temp_gap_days: int
    missing_precip_days: int
    simulated: bool
    input_provenance: tuple[ProvenanceEntry, ...]
    _data: pd.DataFrame = field(init=False, repr=False, compare=False)
    _filled_temp_gap_dates: frozenset[date] | None = field(
        init=False, repr=False, compare=False
    )

    def __post_init__(self, data: pd.DataFrame) -> None:
        """Validate metadata/data invariants and store a deep defensive copy."""
        if not isinstance(data, pd.DataFrame):
            raise ValidationError("must be a pandas.DataFrame", argument="data")
        if not isinstance(self.location, Location):
            raise ValidationError("must be a Location instance", argument="location")
        if not _is_strict_date(self.start_date):
            raise ValidationError("must be a datetime.date", argument="start_date")
        if not _is_strict_date(self.end_date):
            raise ValidationError("must be a datetime.date", argument="end_date")
        if self.start_date > self.end_date:
            raise ValidationError(
                "start_date must be <= end_date", argument="start_date"
            )
        clean_source = _validate_non_empty_label(self.source, argument="source")
        object.__setattr__(self, "source", clean_source)
        _validate_unpublished_dates(self.unpublished_dates)
        _validate_non_negative_int(
            self.filled_temp_gap_days, argument="filled_temp_gap_days"
        )
        _validate_non_negative_int(
            self.missing_precip_days, argument="missing_precip_days"
        )
        if not isinstance(self.simulated, bool):
            raise ValidationError("must be a boolean", argument="simulated")
        _validate_provenance_tuple(self.input_provenance)
        if (
            any(entry.simulated for entry in self.input_provenance)
            and not self.simulated
        ):
            raise ValidationError(
                "simulated must be True when any input_provenance entry is simulated",
                argument="simulated",
            )

        self._validate_dataframe_coherence(data)
        object.__setattr__(
            self,
            "_filled_temp_gap_dates",
            frozenset() if self.filled_temp_gap_days == 0 else None,
        )
        object.__setattr__(self, "_data", data.copy(deep=True))

    def _validate_daily_index(self, data: pd.DataFrame) -> None:
        """Validate strict daily DatetimeIndex invariants without mutating ``data``."""
        if not isinstance(data.index, pd.DatetimeIndex):
            raise ValidationError(
                "data must be indexed by a DatetimeIndex", argument="data"
            )
        if data.index.isna().any():
            raise ValidationError(
                "data index must not contain NaT values", argument="data"
            )
        if data.index.has_duplicates:
            raise ValidationError(
                "data index must not contain duplicate dates", argument="data"
            )
        if not data.index.is_monotonic_increasing:
            raise ValidationError(
                "data index must be strictly increasing", argument="data"
            )
        normalized = _to_benin_midnight_index(data.index)
        if normalized.has_duplicates:
            raise ValidationError(
                "data index must not contain duplicate calendar dates",
                argument="data",
            )
        first_day = normalized[0].date()
        last_day = normalized[-1].date()
        if first_day < self.start_date or last_day > self.end_date:
            raise ValidationError(
                "data dates must lie within [start_date, end_date]",
                argument="data",
            )
        expected_days = (last_day - first_day).days + 1
        if len(normalized) != expected_days:
            raise ValidationError(
                "data index must be continuous daily between first and last observations",
                argument="data",
            )

    def _validate_dataframe_coherence(self, data: pd.DataFrame) -> None:
        """Verify that stored tabular contents agree with summary metadata."""
        if len(data) == 0:
            if self.filled_temp_gap_days != 0:
                raise ValidationError(
                    "filled_temp_gap_days must be 0 for an empty DataFrame",
                    argument="filled_temp_gap_days",
                )
            if self.missing_precip_days != 0:
                raise ValidationError(
                    "missing_precip_days must be 0 for an empty DataFrame",
                    argument="missing_precip_days",
                )
            return

        self._validate_daily_index(data)
        if self.filled_temp_gap_days > len(data):
            raise ValidationError(
                "filled_temp_gap_days cannot exceed the number of rows in data",
                argument="filled_temp_gap_days",
            )
        if "precip_mm" in data.columns:
            actual_missing = int(data["precip_mm"].isna().sum())
            if actual_missing != self.missing_precip_days:
                raise ValidationError(
                    f"missing_precip_days ({self.missing_precip_days}) does not match "
                    f"NaN count in precip_mm ({actual_missing})",
                    argument="missing_precip_days",
                )

    def to_dataframe(self) -> pd.DataFrame:
        """Return a fresh deep copy of the underlying daily weather DataFrame."""
        return self._data.copy(deep=True)

    def __eq__(self, other: object) -> bool:
        """Compare all public metadata fields and tabular values by content."""
        if not isinstance(other, WeatherSeries):
            return NotImplemented
        return (
            self.location == other.location
            and self.start_date == other.start_date
            and self.end_date == other.end_date
            and self.source == other.source
            and self.unpublished_dates == other.unpublished_dates
            and self.filled_temp_gap_days == other.filled_temp_gap_days
            and self.missing_precip_days == other.missing_precip_days
            and self.simulated == other.simulated
            and self.input_provenance == other.input_provenance
            and self._data.equals(other._data)
        )


def validate_weather_series(
    df: pd.DataFrame,
    *,
    require_temperature: bool = True,
    require_precipitation: bool = True,
) -> pd.DataFrame:
    """Validate a weather DataFrame without mutating the caller's input.

    Normalizes the daily ``DatetimeIndex`` named ``"date"`` in ascending order
    (converting timezone-aware timestamps to ``Africa/Porto-Novo`` civil dates),
    rejects duplicate dates and ``NaT`` entries, validates canonical column
    types and physical domains (``FR-WE-22``), and preserves legitimate ``NaN``
    observations.

    Args:
        df: Input weather :class:`pandas.DataFrame` indexed by dates or
            containing a ``"date"`` column.
        require_temperature: Whether ``temp_min_c`` and ``temp_max_c`` must be
            present.
        require_precipitation: Whether ``precip_mm`` must be present.

    Returns:
        A validated, sorted deep copy of ``df`` with canonical ``float64``
        weather columns and a normalized daily ``DatetimeIndex`` named ``"date"``.

    Raises:
        ValidationError: If ``df`` is not a DataFrame, dates are invalid or
            duplicated, required columns are missing, or any physical domain
            invariant (``FR-WE-22``) is violated.

    Example:
        >>> import pandas as pd
        >>> raw = pd.DataFrame(
        ...     {
        ...         "date": ["2026-06-02", "2026-06-01"],
        ...         "temp_min_c": [24.0, 23.0],
        ...         "temp_max_c": [32.0, 31.0],
        ...         "precip_mm": [5.0, 0.0],
        ...     }
        ... )
        >>> clean = validate_weather_series(raw)
        >>> list(clean.index.strftime("%Y-%m-%d"))
        ['2026-06-01', '2026-06-02']
    """
    if not isinstance(df, pd.DataFrame):
        raise ValidationError("must be a pandas.DataFrame", argument="df")
    if not isinstance(require_temperature, bool):
        raise ValidationError("must be a boolean", argument="require_temperature")
    if not isinstance(require_precipitation, bool):
        raise ValidationError("must be a boolean", argument="require_precipitation")

    work = _extract_sorted_daily_frame(df)

    if require_temperature:
        for req_col in ("temp_min_c", "temp_max_c"):
            if req_col not in work.columns:
                raise ValidationError(
                    f"missing required column '{req_col}'", argument=req_col
                )
    if require_precipitation and "precip_mm" not in work.columns:
        raise ValidationError(
            "missing required column 'precip_mm'", argument="precip_mm"
        )

    for col in _ALL_NUMERIC_WEATHER_COLUMNS:
        if col in work.columns:
            work[col] = _coerce_float64_column(work[col], column=col)

    _validate_column_bounds(work)
    _validate_source_column(work)
    return work


def build_daily_series(
    df: pd.DataFrame,
    location: Location,
    *,
    start: DateInput,
    end: DateInput,
    source: str,
    provenance: tuple[ProvenanceEntry, ...],
    max_gap_days: int = 3,
    unpublished_dates: tuple[date, ...] = (),
    simulated: bool = False,
) -> WeatherSeries:
    """Build a continuous daily :class:`WeatherSeries` over ``[start, end]``.

    Applies ``FR-WE-20`` to ``FR-WE-24`` and ``CR-0003`` (``DC-WE-05``):

    - Reindexes validated observations onto a complete inclusive daily calendar
      grid (preserving leap years natively).
    - Linearly interpolates interior gaps of ``1..max_gap_days`` consecutive
      days independently on ``temp_min_c`` and ``temp_max_c``; runs longer than
      ``max_gap_days`` and leading/trailing edge gaps remain ``NaN``.
    - Counts distinct calendar days with at least one interpolated temperature
      value in ``WeatherSeries.filled_temp_gap_days``.
    - Never fills missing ``precip_mm`` with ``0.0`` (regardless of gap length)
      and counts missing precipitation days in ``WeatherSeries.missing_precip_days``.
    - Computes ``temp_mean_c = (temp_min_c + temp_max_c) / 2.0`` after gap
      handling without premature rounding.

    Args:
        df: Raw or validated weather :class:`pandas.DataFrame` (never mutated).
        location: Validated Benin :class:`Location`.
        start: Inclusive start date (ISO string, ``date``, or ``datetime``).
        end: Inclusive end date (ISO string, ``date``, or ``datetime``).
        source: Canonical source identifier (for example ``"open-meteo"``).
        provenance: Tuple of UTC :class:`ProvenanceEntry` records.
        max_gap_days: Maximum consecutive interior gap length (days) eligible
            for linear temperature interpolation (default ``3``).
        unpublished_dates: Optional tuple of calendar dates not yet published
            upstream (reserved for sources with publication lag such as CHIRPS).
        simulated: Whether the series is synthetically generated; automatically
            promoted to ``True`` if any ``provenance`` entry is simulated.

    Returns:
        Immutable :class:`WeatherSeries` spanning ``[start, end]``.

    Raises:
        ValidationError: If any argument, date bound, or observation fails
            validation.

    Example:
        >>> from datetime import UTC, datetime
        >>> import pandas as pd
        >>> from kadi._types import ProvenanceEntry
        >>> from kadi.weather.location import Location
        >>> loc = Location(lat=9.3372, lon=2.6303, name="Parakou")
        >>> raw = pd.DataFrame(
        ...     {
        ...         "date": ["2026-06-01", "2026-06-03"],
        ...         "temp_min_c": [22.0, 24.0],
        ...         "temp_max_c": [32.0, 34.0],
        ...         "precip_mm": [0.0, 12.5],
        ...     }
        ... )
        >>> prov = (ProvenanceEntry("open-meteo", False, datetime(2026, 6, 4, tzinfo=UTC)),)
        >>> series = build_daily_series(
        ...     raw,
        ...     loc,
        ...     start="2026-06-01",
        ...     end="2026-06-03",
        ...     source="open-meteo",
        ...     provenance=prov,
        ... )
        >>> (series.filled_temp_gap_days, series.missing_precip_days)
        (1, 1)
    """
    if not isinstance(location, Location):
        raise ValidationError("must be a Location instance", argument="location")
    start_date = _parse_calendar_date(start, argument="start")
    end_date = _parse_calendar_date(end, argument="end")
    if start_date > end_date:
        raise ValidationError("start must be <= end", argument="start")

    clean_source = _validate_non_empty_label(source, argument="source")
    clean_provenance = _validate_provenance_tuple(provenance)
    clean_max_gap = _validate_non_negative_int(max_gap_days, argument="max_gap_days")
    clean_unpublished = _validate_unpublished_dates(unpublished_dates)
    if not isinstance(simulated, bool):
        raise ValidationError("must be a boolean", argument="simulated")

    validated = validate_weather_series(
        df, require_temperature=True, require_precipitation=True
    )

    full_grid = pd.date_range(start=start_date, end=end_date, freq="D", name="date")
    aligned = validated.reindex(full_grid)

    tmin_interp, tmin_filled = _interpolate_bounded_interior_gaps(
        aligned["temp_min_c"].to_numpy(dtype=np.float64, copy=False),
        max_gap_days=clean_max_gap,
    )
    tmax_interp, tmax_filled = _interpolate_bounded_interior_gaps(
        aligned["temp_max_c"].to_numpy(dtype=np.float64, copy=False),
        max_gap_days=clean_max_gap,
    )

    aligned["temp_min_c"] = tmin_interp
    aligned["temp_max_c"] = tmax_interp
    aligned["temp_mean_c"] = (tmin_interp + tmax_interp) / 2.0

    if "source" in aligned.columns:
        aligned["source"] = aligned["source"].fillna(clean_source).astype(object)
    else:
        aligned["source"] = pd.Series(
            [clean_source] * len(aligned), index=aligned.index, dtype=object
        )

    ordered_cols = _canonical_column_order(aligned.columns.tolist())
    aligned = aligned[ordered_cols]

    filled_day_mask = tmin_filled | tmax_filled
    filled_dates = frozenset(ts.date() for ts in aligned.index[filled_day_mask])
    filled_temp_gap_days = len(filled_dates)
    missing_precip_days = int(aligned["precip_mm"].isna().sum())
    effective_simulated = simulated or any(
        entry.simulated for entry in clean_provenance
    )

    series = WeatherSeries(
        data=aligned,
        location=location,
        start_date=start_date,
        end_date=end_date,
        source=clean_source,
        unpublished_dates=clean_unpublished,
        filled_temp_gap_days=filled_temp_gap_days,
        missing_precip_days=missing_precip_days,
        simulated=effective_simulated,
        input_provenance=clean_provenance,
    )
    return _attach_filled_temp_gap_dates(series, filled_dates)


def _attach_filled_temp_gap_dates(
    series: WeatherSeries,
    filled_dates: frozenset[date],
) -> WeatherSeries:
    """Attach exact interpolated calendar dates internally to a ``WeatherSeries``."""
    object.__setattr__(series, "_filled_temp_gap_dates", filled_dates)
    return series


def _resolve_merged_filled_temp_gap_dates(
    primary: WeatherSeries,
    secondary: WeatherSeries,
) -> tuple[int, frozenset[date] | None]:
    """Compute exact distinct interpolated calendar days across two merged series."""
    p_dates = primary._filled_temp_gap_dates
    s_dates = secondary._filled_temp_gap_dates
    if p_dates is not None and s_dates is not None:
        merged_dates = p_dates | s_dates
        return len(merged_dates), merged_dates
    if primary.filled_temp_gap_days == 0:
        return secondary.filled_temp_gap_days, s_dates
    if secondary.filled_temp_gap_days == 0:
        return primary.filled_temp_gap_days, p_dates
    missing_arg = "primary" if p_dates is None else "secondary"
    raise ValidationError(
        "cannot determine distinct filled_temp_gap_days when merging manually "
        "constructed series with unknown interpolated dates; construct inputs "
        "via build_daily_series()",
        argument=missing_arg,
    )


def _canonical_column_order(columns: list[str]) -> list[str]:
    """Order canonical weather columns deterministically while preserving extras."""
    preferred = [
        "precip_mm",
        "temp_min_c",
        "temp_max_c",
        "temp_mean_c",
        "precip_prob_pct",
        "daily_precip_prob_pct",
        "relative_humidity_pct",
        "wind_speed_m_s",
        "solar_radiation_mj_m2",
        "source",
    ]
    present_preferred = [col for col in preferred if col in columns]
    extras = [col for col in columns if col not in present_preferred]
    return [*present_preferred, *extras]


def merge_precipitation_series(
    primary: WeatherSeries,
    secondary: WeatherSeries,
    *,
    primary_label: str = "chirps",
    secondary_label: str = "open-meteo",
) -> WeatherSeries:
    """Merge precipitation from ``primary`` with fallback to ``secondary`` day by day.

    Pure series-level fusion contract (``FR-WE-23``, ``CC-05``, ``CC-06``):
    keeps ``primary`` precipitation wherever non-missing, fills remaining days
    from ``secondary`` where available (leaving mutually missing days as ``NaN``
    without zero-filling per ``CR-0003`` / ``DC-WE-05``), records the winning
    per-day source label in column ``"source"``, preserves ``unpublished_dates``,
    propagates ``simulated`` virally, and concatenates both provenance tuples
    without deduplicating distinct retrieval timestamps.

    Args:
        primary: Higher-priority precipitation :class:`WeatherSeries`.
        secondary: Secondary / complementary :class:`WeatherSeries`.
        primary_label: Non-empty label recorded on days sourced from ``primary``.
        secondary_label: Non-empty label recorded on days sourced from
            ``secondary``.

    Returns:
        Merged immutable :class:`WeatherSeries` with ``source="merged"``.

    Raises:
        ValidationError: If inputs are not :class:`WeatherSeries` instances,
            labels are blank, or the two series refer to different locations.

    Example:
        >>> from datetime import UTC, datetime
        >>> import numpy as np
        >>> import pandas as pd
        >>> from kadi._types import ProvenanceEntry
        >>> from kadi.weather.location import Location
        >>> loc = Location(lat=9.3372, lon=2.6303, name="Parakou")
        >>> ts = datetime(2026, 6, 5, tzinfo=UTC)
        >>> s1 = build_daily_series(
        ...     pd.DataFrame(
        ...         {
        ...             "date": ["2026-06-01", "2026-06-02"],
        ...             "temp_min_c": [np.nan, np.nan],
        ...             "temp_max_c": [np.nan, np.nan],
        ...             "precip_mm": [15.0, np.nan],
        ...         }
        ...     ),
        ...     loc,
        ...     start="2026-06-01",
        ...     end="2026-06-02",
        ...     source="chirps",
        ...     provenance=(ProvenanceEntry("chirps", False, ts),),
        ... )
        >>> s2 = build_daily_series(
        ...     pd.DataFrame(
        ...         {
        ...             "date": ["2026-06-01", "2026-06-02"],
        ...             "temp_min_c": [23.0, 24.0],
        ...             "temp_max_c": [33.0, 34.0],
        ...             "precip_mm": [10.0, 6.0],
        ...         }
        ...     ),
        ...     loc,
        ...     start="2026-06-01",
        ...     end="2026-06-02",
        ...     source="open-meteo",
        ...     provenance=(ProvenanceEntry("open-meteo", False, ts),),
        ... )
        >>> merged = merge_precipitation_series(s1, s2)
        >>> merged.to_dataframe()["source"].tolist()
        ['chirps', 'open-meteo']
    """
    if not isinstance(primary, WeatherSeries):
        raise ValidationError("must be a WeatherSeries instance", argument="primary")
    if not isinstance(secondary, WeatherSeries):
        raise ValidationError("must be a WeatherSeries instance", argument="secondary")
    clean_primary = _validate_non_empty_label(primary_label, argument="primary_label")
    clean_secondary = _validate_non_empty_label(
        secondary_label, argument="secondary_label"
    )
    if primary.location != secondary.location:
        raise ValidationError(
            "primary and secondary series must refer to the same Location",
            argument="secondary",
        )

    start_date = min(primary.start_date, secondary.start_date)
    end_date = max(primary.end_date, secondary.end_date)
    full_grid = pd.date_range(start=start_date, end=end_date, freq="D", name="date")

    df_p = primary.to_dataframe().reindex(full_grid)
    df_s = secondary.to_dataframe().reindex(full_grid)

    p_precip = (
        df_p["precip_mm"]
        if "precip_mm" in df_p.columns
        else pd.Series(np.nan, index=full_grid, dtype="float64")
    )
    s_precip = (
        df_s["precip_mm"]
        if "precip_mm" in df_s.columns
        else pd.Series(np.nan, index=full_grid, dtype="float64")
    )
    use_primary = p_precip.notna()

    merged = pd.DataFrame(index=full_grid)
    merged["precip_mm"] = np.where(use_primary, p_precip, s_precip).astype("float64")

    other_cols = [
        col
        for col in dict.fromkeys([*df_s.columns, *df_p.columns])
        if col not in ("precip_mm", "temp_mean_c", "source")
    ]
    for col in other_cols:
        if col in df_p.columns and col in df_s.columns:
            merged[col] = df_p[col].combine_first(df_s[col])
        elif col in df_s.columns:
            merged[col] = df_s[col]
        else:
            merged[col] = df_p[col]

    if "temp_min_c" in merged.columns and "temp_max_c" in merged.columns:
        merged["temp_mean_c"] = (merged["temp_min_c"] + merged["temp_max_c"]) / 2.0

    merged["source"] = pd.Series(
        np.where(use_primary, clean_primary, clean_secondary),
        index=full_grid,
        dtype=object,
    )
    merged = merged[_canonical_column_order(merged.columns.tolist())]

    combined_provenance = primary.input_provenance + secondary.input_provenance
    combined_unpublished = tuple(
        sorted(set(primary.unpublished_dates) | set(secondary.unpublished_dates))
    )
    effective_simulated = (
        primary.simulated
        or secondary.simulated
        or any(entry.simulated for entry in combined_provenance)
    )
    filled_days, merged_filled_dates = _resolve_merged_filled_temp_gap_dates(
        primary, secondary
    )
    missing_precip = int(merged["precip_mm"].isna().sum())

    result = WeatherSeries(
        data=merged,
        location=primary.location,
        start_date=start_date,
        end_date=end_date,
        source="merged",
        unpublished_dates=combined_unpublished,
        filled_temp_gap_days=filled_days,
        missing_precip_days=missing_precip,
        simulated=effective_simulated,
        input_provenance=combined_provenance,
    )
    if merged_filled_dates is not None:
        return _attach_filled_temp_gap_dates(result, merged_filled_dates)
    return result
