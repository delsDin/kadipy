"""Weather provider protocols and Open-Meteo adapter for ``kadi.weather``.

Defines the injectable provider contracts (:class:`WeatherProvider`,
:class:`ForecastProvider`, :class:`SoilProvider`) and implements
:class:`OpenMeteoProvider` for daily historical (ERA5 archive) and short-term
forecast data over :class:`kadi._http.HttpClient` and
:class:`kadi.cache.CacheStore`.

Notes on licensing and variables:
    - ERA5 reanalysis data served via the Open-Meteo Archive API is licensed
      under CC BY 4.0 (Copernicus Climate Change Service / ECMWF).
    - The hosted free Open-Meteo API tier is restricted to non-commercial use.
      Commercial deployments require an official Open-Meteo commercial API plan
      or a compliant AGPLv3 self-hosted deployment.
    - Open-Meteo ``precipitation_probability_max`` (mapped to
      ``precip_prob_pct``) is the daily maximum of hourly precipitation
      probabilities (> 0.1 mm/h), not a daily accumulation exceedance
      probability.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING, Literal, Protocol, cast, runtime_checkable
from urllib.parse import urlsplit

import pandas as pd

from kadi._types import DateInput, ProvenanceEntry
from kadi.errors import ConfigurationError, SourceUnavailableError, ValidationError
from kadi.weather.location import Location
from kadi.weather.series import (
    BENIN_TIMEZONE,
    WeatherSeries,
    _parse_calendar_date,
    build_daily_series,
)

if TYPE_CHECKING:
    from kadi._http import HttpClient
    from kadi.cache import CacheStore, JsonValue
    from kadi.config import Settings

__all__ = [
    "DEFAULT_FORECAST_TTL_S",
    "DEFAULT_HISTORY_TTL_S",
    "MAX_FORECAST_DAYS",
    "MIN_FORECAST_DAYS",
    "OPEN_METEO_ARCHIVE_URL",
    "OPEN_METEO_FORECAST_URL",
    "ForecastProvider",
    "OpenMeteoProvider",
    "SoilClass",
    "SoilProvider",
    "WeatherProvider",
    "WeatherSourceName",
]

logger = logging.getLogger("kadi.weather")

type WeatherSourceName = Literal["open-meteo", "chirps", "merged"]
type SoilClass = Literal["ferruginous", "ferrallitic", "sandy", "loamy"]

OPEN_METEO_FORECAST_URL: str = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_ARCHIVE_URL: str = "https://archive-api.open-meteo.com/v1/archive"
DEFAULT_FORECAST_TTL_S: float = 86_400.0
DEFAULT_HISTORY_TTL_S: float = 31_536_000.0
MIN_FORECAST_DAYS: int = 1
MAX_FORECAST_DAYS: int = 16

_OPEN_METEO_SOURCE: str = "open-meteo"
_OPEN_METEO_SCHEMA_VERSION: str = "weather.open_meteo.v1"
_FORECAST_CACHE_NAMESPACE: str = "weather.open_meteo.forecast"
_HISTORY_CACHE_NAMESPACE: str = "weather.open_meteo.history"

# FAO-56 Eq. 47 wind-speed height adjustment factor from 10 m to 2 m:
# u2 = u10 * 4.87 / ln(67.8 * 10 - 5.42)  (Allen et al., 1998).
_FAO56_WIND_10M_TO_2M_FACTOR: float = 4.87 / math.log(67.8 * 10.0 - 5.42)
_KMH_TO_MS: float = 1.0 / 3.6

_FORECAST_FIELD_MAP: tuple[tuple[str, str], ...] = (
    ("temperature_2m_min", "temp_min_c"),
    ("temperature_2m_max", "temp_max_c"),
    ("precipitation_sum", "precip_mm"),
    ("precipitation_probability_max", "precip_prob_pct"),
)
_HISTORY_BASE_FIELD_MAP: tuple[tuple[str, str], ...] = (
    ("temperature_2m_min", "temp_min_c"),
    ("temperature_2m_max", "temp_max_c"),
    ("precipitation_sum", "precip_mm"),
)
_HISTORY_PENMAN_FIELD_MAP: tuple[tuple[str, str], ...] = (
    ("shortwave_radiation_sum", "solar_radiation_mj_m2"),
    ("wind_speed_10m_mean", "wind_speed_m_s"),
    ("relative_humidity_2m_mean", "relative_humidity_pct"),
)


@runtime_checkable
class WeatherProvider(Protocol):
    """Protocol for historical daily weather providers."""

    source_name: str

    def fetch_history(
        self,
        location: Location,
        *,
        start: date,
        end: date,
        ttl_s: float = DEFAULT_HISTORY_TTL_S,
    ) -> WeatherSeries:
        """Fetch historical daily weather observations for a locality."""
        ...  # pragma: no cover


@runtime_checkable
class ForecastProvider(Protocol):
    """Protocol for short-term daily weather forecast providers."""

    source_name: str

    def fetch_forecast(
        self,
        location: Location,
        *,
        days: int = 7,
        ttl_s: float = DEFAULT_FORECAST_TTL_S,
    ) -> WeatherSeries:
        """Fetch short-term daily weather forecasts for a locality."""
        ...  # pragma: no cover


@runtime_checkable
class SoilProvider(Protocol):
    """Protocol for locality soil classification providers."""

    source_name: str

    def fetch_soil_class(
        self,
        location: Location,
        *,
        ttl_s: float = DEFAULT_HISTORY_TTL_S,
    ) -> tuple[SoilClass, ProvenanceEntry]:
        """Fetch the canonical English soil class and provenance for a locality."""
        ...  # pragma: no cover


def _validate_location(location: object) -> Location:
    """Validate that ``location`` is a :class:`Location` instance."""
    if not isinstance(location, Location):
        raise ValidationError("must be a Location instance", argument="location")
    return location


def _validate_forecast_days(days: object) -> int:
    """Validate Open-Meteo forecast horizon in ``[1, 16]`` days (FR-WE-11)."""
    if isinstance(days, bool) or not isinstance(days, int):
        raise ValidationError("must be an integer in [1, 16]", argument="days")
    if days < MIN_FORECAST_DAYS or days > MAX_FORECAST_DAYS:
        raise ValidationError(
            f"must be between {MIN_FORECAST_DAYS} and {MAX_FORECAST_DAYS} inclusive",
            argument="days",
        )
    return days


def _validate_ttl_s(ttl_s: object) -> float:
    """Validate a positive finite TTL in seconds (rejecting ``bool``)."""
    if isinstance(ttl_s, bool) or not isinstance(ttl_s, (int, float)):
        raise ValidationError("must be a finite number > 0", argument="ttl_s")
    ttl_float = float(ttl_s)
    if not math.isfinite(ttl_float) or ttl_float <= 0.0:
        raise ValidationError("must be a finite number > 0", argument="ttl_s")
    return ttl_float


def _validate_non_empty_str(value: object, *, argument: str) -> str:
    """Validate and strip a non-empty string configuration value."""
    if not isinstance(value, str) or not value.strip():
        raise ValidationError("must be a non-empty string", argument=argument)
    return value.strip()


def _ensure_https_endpoint(url: str) -> None:
    """Reject non-HTTPS endpoint URLs before cache or transport access (CC-08)."""
    parsed = urlsplit(url)
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise ConfigurationError(
            f"Only HTTPS URLs with a valid host are allowed (got scheme '{parsed.scheme or 'none'}').",
            key="url",
        )


def _parse_iso_dates_array(raw_times: object) -> list[str]:
    """Validate the ``daily.time`` ISO date array from an Open-Meteo payload."""
    if not isinstance(raw_times, list) or not raw_times:
        raise SourceUnavailableError(
            "Open-Meteo response 'daily.time' must be a non-empty list.",
            source=_OPEN_METEO_SOURCE,
        )
    normalized: list[str] = []
    seen: set[str] = set()
    for item in raw_times:
        if not isinstance(item, str) or not item.strip():
            raise SourceUnavailableError(
                "Open-Meteo response 'daily.time' contains an invalid date entry.",
                source=_OPEN_METEO_SOURCE,
            )
        try:
            parsed = date.fromisoformat(item.strip())
        except ValueError as exc:
            raise SourceUnavailableError(
                "Open-Meteo response 'daily.time' contains a non-ISO date entry.",
                source=_OPEN_METEO_SOURCE,
            ) from exc
        iso_day = parsed.isoformat()
        if iso_day in seen:
            raise SourceUnavailableError(
                "Open-Meteo response 'daily.time' contains duplicate dates.",
                source=_OPEN_METEO_SOURCE,
            )
        seen.add(iso_day)
        normalized.append(iso_day)
    return normalized


def _parse_numeric_array(
    raw_values: object,
    *,
    api_field: str,
    expected_len: int,
    scale: float = 1.0,
) -> list[float | None]:
    """Validate and scale a single Open-Meteo daily numeric array."""
    if not isinstance(raw_values, list):
        raise SourceUnavailableError(
            f"Open-Meteo response 'daily.{api_field}' must be a list.",
            source=_OPEN_METEO_SOURCE,
        )
    if len(raw_values) != expected_len:
        raise SourceUnavailableError(
            f"Open-Meteo response 'daily.{api_field}' length ({len(raw_values)}) "
            f"does not match 'daily.time' length ({expected_len}).",
            source=_OPEN_METEO_SOURCE,
        )
    converted: list[float | None] = []
    for val in raw_values:
        if val is None:
            converted.append(None)
            continue
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            raise SourceUnavailableError(
                f"Open-Meteo response 'daily.{api_field}' contains a non-numeric value.",
                source=_OPEN_METEO_SOURCE,
            )
        num = float(val)
        if not math.isfinite(num):
            raise SourceUnavailableError(
                f"Open-Meteo response 'daily.{api_field}' contains a non-finite value.",
                source=_OPEN_METEO_SOURCE,
            )
        converted.append(num * scale)
    return converted


def _resolve_wind_scale_factor(payload: Mapping[str, object]) -> float:
    """Resolve conversion factor from Open-Meteo 10 m wind speed to 2 m m/s (FAO-56 Eq. 47)."""
    raw_units = payload.get("daily_units")
    unit = "km/h"
    if isinstance(raw_units, Mapping):
        reported = raw_units.get("wind_speed_10m_mean")
        if reported is not None:
            if not isinstance(reported, str):
                raise SourceUnavailableError(
                    "Open-Meteo response 'daily_units.wind_speed_10m_mean' must be a string.",
                    source=_OPEN_METEO_SOURCE,
                )
            unit = reported.strip().lower()

    if unit == "km/h":
        return _KMH_TO_MS * _FAO56_WIND_10M_TO_2M_FACTOR
    if unit == "m/s":
        return _FAO56_WIND_10M_TO_2M_FACTOR
    raise SourceUnavailableError(
        f"Unsupported Open-Meteo wind speed unit '{unit}'.",
        source=_OPEN_METEO_SOURCE,
    )


def _extract_canonical_payload(
    payload: object,
    *,
    field_map: tuple[tuple[str, str], ...],
    expected_days: int | None = None,
) -> tuple[list[str], dict[str, list[float | None]]]:
    """Validate an Open-Meteo JSON payload and convert fields to canonical columns (FR-WE-16)."""
    if not isinstance(payload, Mapping):
        raise SourceUnavailableError(
            "Open-Meteo response must be a JSON object.",
            source=_OPEN_METEO_SOURCE,
        )
    if payload.get("error") is True:
        raise SourceUnavailableError(
            "Open-Meteo API reported an error response.",
            source=_OPEN_METEO_SOURCE,
        )
    daily = payload.get("daily")
    if not isinstance(daily, Mapping):
        raise SourceUnavailableError(
            "Open-Meteo response is missing the 'daily' object.",
            source=_OPEN_METEO_SOURCE,
        )

    dates_iso = _parse_iso_dates_array(daily.get("time"))
    if expected_days is not None and len(dates_iso) != expected_days:
        raise SourceUnavailableError(
            f"Open-Meteo forecast returned {len(dates_iso)} day(s), expected {expected_days}.",
            source=_OPEN_METEO_SOURCE,
        )

    columns: dict[str, list[float | None]] = {}
    for api_field, canonical_col in field_map:
        if api_field not in daily:
            raise SourceUnavailableError(
                f"Open-Meteo response is missing required field 'daily.{api_field}'.",
                source=_OPEN_METEO_SOURCE,
            )
        scale = (
            _resolve_wind_scale_factor(payload)
            if api_field == "wind_speed_10m_mean"
            else 1.0
        )
        columns[canonical_col] = _parse_numeric_array(
            daily[api_field],
            api_field=api_field,
            expected_len=len(dates_iso),
            scale=scale,
        )
    return dates_iso, columns


def _build_dataframe_from_columns(
    dates_iso: list[str],
    columns: Mapping[str, list[float | None]],
) -> pd.DataFrame:
    """Build a raw daily DataFrame from validated ISO dates and canonical columns."""
    frame_data: dict[str, object] = {"date": dates_iso}
    for col, values in columns.items():
        frame_data[col] = values
    return pd.DataFrame(frame_data)


def _decode_cached_record(
    payload: object,
    *,
    expected_columns: tuple[str, ...],
) -> tuple[date, date, list[str], dict[str, list[float | None]]] | None:
    """Validate and unpack a JSON record loaded from :class:`CacheStore`."""
    if not isinstance(payload, dict):
        return None
    start_raw = payload.get("start_date")
    end_raw = payload.get("end_date")
    dates_raw = payload.get("dates")
    cols_raw = payload.get("columns")
    if (
        not isinstance(start_raw, str)
        or not isinstance(end_raw, str)
        or not isinstance(dates_raw, list)
        or not isinstance(cols_raw, dict)
    ):
        return None
    try:
        start_d = date.fromisoformat(start_raw)
        end_d = date.fromisoformat(end_raw)
    except ValueError:
        return None
    if not dates_raw or not all(isinstance(d, str) for d in dates_raw):
        return None

    decoded_cols: dict[str, list[float | None]] = {}
    for col in expected_columns:
        vals = cols_raw.get(col)
        if not isinstance(vals, list) or len(vals) != len(dates_raw):
            return None
        parsed_vals: list[float | None] = []
        for item in vals:
            if item is None:
                parsed_vals.append(None)
            elif isinstance(item, bool) or not isinstance(item, (int, float)):
                return None
            else:
                parsed_vals.append(float(item))
        decoded_cols[col] = parsed_vals

    return start_d, end_d, list(dates_raw), decoded_cols


class OpenMeteoProvider:
    """Open-Meteo weather provider implementing :class:`WeatherProvider` and :class:`ForecastProvider`.

    Uses :class:`kadi._http.HttpClient` exclusively for HTTPS communication
    (``CC-08`` to ``CC-10``) and :class:`kadi.cache.CacheStore` for SQLite JSON
    caching without ``pickle`` (``FR-WE-14``, ``FR-WE-15``, ``ADR-0008``).
    Instantiating :class:`OpenMeteoProvider` performs strictly zero disk,
    SQLite, environment, or network I/O (``CC-07``, ``FR-WE-70``).

    Args:
        http_client: Optional injected :class:`kadi._http.HttpClient`.
        cache: Optional injected :class:`kadi.cache.CacheStore`.
        settings: Optional immutable :class:`kadi.config.Settings` used when
            creating a lazy internal HTTP client or cache store.
        clock: Optional callable returning timezone-aware UTC ``datetime``
            values for deterministic provenance timestamps and cache TTLs.
        forecast_url: HTTPS endpoint URL for Open-Meteo Forecast API.
        archive_url: HTTPS endpoint URL for Open-Meteo Archive (ERA5) API.
        timezone: IANA timezone requested from Open-Meteo (default
            ``"Africa/Porto-Novo"``).

    Example:
        >>> provider = OpenMeteoProvider()
        >>> provider.source_name
        'open-meteo'
    """

    source_name: str = _OPEN_METEO_SOURCE

    def __init__(
        self,
        *,
        http_client: HttpClient | None = None,
        cache: CacheStore | None = None,
        settings: Settings | None = None,
        clock: Callable[[], datetime] | None = None,
        forecast_url: str = OPEN_METEO_FORECAST_URL,
        archive_url: str = OPEN_METEO_ARCHIVE_URL,
        timezone: str = BENIN_TIMEZONE,
    ) -> None:
        """Initialize the Open-Meteo provider without performing any I/O."""
        self._http_client: HttpClient | None = http_client
        self._owns_http_client: bool = False
        self._cache: CacheStore | None = cache
        self._owns_cache: bool = False
        self._settings: Settings | None = settings
        self._clock: Callable[[], datetime] = (
            (lambda: datetime.now(UTC)) if clock is None else clock
        )
        self._forecast_url: str = _validate_non_empty_str(
            forecast_url, argument="forecast_url"
        )
        self._archive_url: str = _validate_non_empty_str(
            archive_url, argument="archive_url"
        )
        self._timezone: str = _validate_non_empty_str(timezone, argument="timezone")

    def _now_utc(self) -> datetime:
        """Return the current timestamp normalized to UTC."""
        now = self._clock()
        if now.tzinfo is None:
            return now.replace(tzinfo=UTC)
        return now.astimezone(UTC)

    def _resolve_settings(self) -> Settings:
        """Return injected settings or load defaults lazily on operational use."""
        if self._settings is None:
            from kadi.config import load as load_settings

            self._settings = load_settings()
        return self._settings

    def _resolve_http_client(self) -> HttpClient:
        """Return injected HTTP client or instantiate an owned one lazily."""
        if self._http_client is None:
            from kadi._http import HttpClient

            self._http_client = HttpClient(self._resolve_settings())
            self._owns_http_client = True
        return self._http_client

    def _resolve_cache(self) -> CacheStore:
        """Return injected cache store or instantiate an owned one lazily."""
        if self._cache is None:
            from kadi.cache import CacheStore

            self._cache = CacheStore(
                self._resolve_settings().cache_db_path,
                clock=self._clock,
            )
            self._owns_cache = True
        return self._cache

    def _get_json(self, url: str, *, params: Mapping[str, str]) -> object:
        """Execute an HTTPS GET via ``kadi._http`` and normalize errors to ``open-meteo``."""
        client = self._resolve_http_client()
        try:
            response = client.get(
                url,
                params=params,
                expected_content_type="application/json",
            )
            return response.json()
        except SourceUnavailableError as exc:
            raise SourceUnavailableError(
                str(exc),
                source=_OPEN_METEO_SOURCE,
                status_code=exc.status_code,
            ) from exc

    def _try_cache_hit(
        self,
        *,
        namespace: str,
        cache_key: str,
        location: Location,
        expected_columns: tuple[str, ...],
    ) -> WeatherSeries | None:
        """Return a reconstructed :class:`WeatherSeries` on a valid cache hit, else ``None``."""
        store = self._resolve_cache()
        entry = store.get(
            namespace,
            cache_key,
            expected_schema_version=_OPEN_METEO_SCHEMA_VERSION,
        )
        if entry is None:
            return None

        decoded = _decode_cached_record(
            entry.payload, expected_columns=expected_columns
        )
        if decoded is None:
            logger.warning(
                "Invalid cached Open-Meteo entry removed from namespace '%s'.",
                namespace,
            )
            store.delete(namespace, cache_key)
            return None

        start_d, end_d, dates_iso, columns = decoded
        df = _build_dataframe_from_columns(dates_iso, columns)
        logger.debug(
            "Open-Meteo cache hit (namespace=%s, lat=%s, lon=%s, start=%s, end=%s)",
            namespace,
            location.lat,
            location.lon,
            start_d.isoformat(),
            end_d.isoformat(),
        )
        return build_daily_series(
            df,
            location,
            start=start_d,
            end=end_d,
            source=_OPEN_METEO_SOURCE,
            provenance=(entry.provenance,),
            simulated=entry.provenance.simulated,
        )

    def _store_cache_record(
        self,
        *,
        namespace: str,
        cache_key: str,
        start_d: date,
        end_d: date,
        dates_iso: list[str],
        columns: Mapping[str, list[float | None]],
        provenance: ProvenanceEntry,
        ttl_s: float,
    ) -> None:
        """Persist a validated canonical Open-Meteo payload in :class:`CacheStore`."""
        record: dict[str, JsonValue] = {
            "start_date": start_d.isoformat(),
            "end_date": end_d.isoformat(),
            "dates": cast("list[JsonValue]", list(dates_iso)),
            "columns": cast(
                "dict[str, JsonValue]",
                {col: list(vals) for col, vals in columns.items()},
            ),
        }
        self._resolve_cache().set(
            namespace,
            cache_key,
            record,
            schema_version=_OPEN_METEO_SCHEMA_VERSION,
            provenance=provenance,
            ttl_s=ttl_s,
        )

    def fetch_forecast(
        self,
        location: Location,
        *,
        days: int = 7,
        ttl_s: float = DEFAULT_FORECAST_TTL_S,
    ) -> WeatherSeries:
        """Fetch short-term daily weather forecasts from Open-Meteo (``FR-WE-10``, ``FR-WE-11``).

        Args:
            location: Validated Benin :class:`Location`.
            days: Forecast horizon in days, strictly in ``[1, 16]``.
            ttl_s: Cache time-to-live in seconds (default 24 hours).

        Returns:
            Immutable :class:`WeatherSeries` with canonical daily columns
            (``precip_mm``, ``temp_min_c``, ``temp_max_c``, ``temp_mean_c``,
            ``precip_prob_pct``, ``source``) and UTC provenance.

        Raises:
            ValidationError: If ``location``, ``days``, ``ttl_s``, or returned
                physical values are invalid.
            SourceUnavailableError: If the HTTP request fails or the JSON
                payload violates the expected Open-Meteo schema (``FR-WE-16``).
            ConfigurationError: If ``forecast_url`` is not a valid HTTPS URL.
        """
        loc = _validate_location(location)
        horizon = _validate_forecast_days(days)
        valid_ttl = _validate_ttl_s(ttl_s)
        _ensure_https_endpoint(self._forecast_url)

        from kadi.cache import build_cache_key

        api_vars = ",".join(api_name for api_name, _ in _FORECAST_FIELD_MAP)
        expected_cols = tuple(col for _, col in _FORECAST_FIELD_MAP)
        cache_key = build_cache_key(
            _FORECAST_CACHE_NAMESPACE,
            {
                "endpoint": self._forecast_url,
                "lat": loc.lat,
                "lon": loc.lon,
                "days": horizon,
                "variables": api_vars,
                "timezone": self._timezone,
            },
        )

        cached = self._try_cache_hit(
            namespace=_FORECAST_CACHE_NAMESPACE,
            cache_key=cache_key,
            location=loc,
            expected_columns=expected_cols,
        )
        if cached is not None:
            return cached

        params = {
            "latitude": str(loc.lat),
            "longitude": str(loc.lon),
            "daily": api_vars,
            "forecast_days": str(horizon),
            "timezone": self._timezone,
        }
        logger.debug(
            "Open-Meteo forecast fetch (lat=%s, lon=%s, days=%d, timezone=%s)",
            loc.lat,
            loc.lon,
            horizon,
            self._timezone,
        )
        raw_payload = self._get_json(self._forecast_url, params=params)
        dates_iso, columns = _extract_canonical_payload(
            raw_payload,
            field_map=_FORECAST_FIELD_MAP,
            expected_days=horizon,
        )
        parsed_dates = [date.fromisoformat(d) for d in dates_iso]
        start_d = min(parsed_dates)
        end_d = max(parsed_dates)
        if (end_d - start_d).days + 1 != horizon:
            raise SourceUnavailableError(
                "Open-Meteo forecast dates must form a contiguous daily horizon.",
                source=_OPEN_METEO_SOURCE,
            )
        provenance = ProvenanceEntry(
            source=_OPEN_METEO_SOURCE,
            simulated=False,
            fetched_at_utc=self._now_utc(),
        )
        df = _build_dataframe_from_columns(dates_iso, columns)
        series = build_daily_series(
            df,
            loc,
            start=start_d,
            end=end_d,
            source=_OPEN_METEO_SOURCE,
            provenance=(provenance,),
            simulated=False,
        )
        self._store_cache_record(
            namespace=_FORECAST_CACHE_NAMESPACE,
            cache_key=cache_key,
            start_d=start_d,
            end_d=end_d,
            dates_iso=dates_iso,
            columns=columns,
            provenance=provenance,
            ttl_s=valid_ttl,
        )
        return series

    def fetch_history(
        self,
        location: Location,
        *,
        start: DateInput,
        end: DateInput,
        ttl_s: float = DEFAULT_HISTORY_TTL_S,
        include_penman_vars: bool = False,
    ) -> WeatherSeries:
        """Fetch historical daily weather observations from Open-Meteo Archive (``FR-WE-10``).

        Args:
            location: Validated Benin :class:`Location`.
            start: Inclusive start date (ISO string, ``date``, or ``datetime``).
            end: Inclusive end date (ISO string, ``date``, or ``datetime``).
            ttl_s: Cache time-to-live in seconds (default 365 days).
            include_penman_vars: When ``True``, additionally requests
                ``shortwave_radiation_sum``, ``wind_speed_10m_mean`` (converted
                to 2 m ``m/s`` via FAO-56 Eq. 47), and
                ``relative_humidity_2m_mean``.

        Returns:
            Immutable :class:`WeatherSeries` spanning ``[start, end]`` with
            canonical columns, bounded temperature gap interpolation, preserved
            ``NaN`` precipitation gaps (``CR-0003`` / ``DC-WE-05``), and UTC
            provenance.

        Raises:
            ValidationError: If arguments, dates, ``ttl_s``, or returned
                physical values are invalid.
            SourceUnavailableError: If the HTTP request fails or the JSON
                payload violates the expected Open-Meteo schema (``FR-WE-16``).
            ConfigurationError: If ``archive_url`` is not a valid HTTPS URL.
        """
        loc = _validate_location(location)
        start_d = _parse_calendar_date(start, argument="start")
        end_d = _parse_calendar_date(end, argument="end")
        if start_d > end_d:
            raise ValidationError("start must be <= end", argument="start")
        valid_ttl = _validate_ttl_s(ttl_s)
        if not isinstance(include_penman_vars, bool):
            raise ValidationError("must be a boolean", argument="include_penman_vars")
        _ensure_https_endpoint(self._archive_url)

        from kadi.cache import build_cache_key

        field_map = (
            _HISTORY_BASE_FIELD_MAP + _HISTORY_PENMAN_FIELD_MAP
            if include_penman_vars
            else _HISTORY_BASE_FIELD_MAP
        )
        api_vars = ",".join(api_name for api_name, _ in field_map)
        expected_cols = tuple(col for _, col in field_map)
        cache_key = build_cache_key(
            _HISTORY_CACHE_NAMESPACE,
            {
                "endpoint": self._archive_url,
                "lat": loc.lat,
                "lon": loc.lon,
                "start": start_d.isoformat(),
                "end": end_d.isoformat(),
                "variables": api_vars,
                "timezone": self._timezone,
            },
        )

        cached = self._try_cache_hit(
            namespace=_HISTORY_CACHE_NAMESPACE,
            cache_key=cache_key,
            location=loc,
            expected_columns=expected_cols,
        )
        if cached is not None:
            return cached

        params = {
            "latitude": str(loc.lat),
            "longitude": str(loc.lon),
            "start_date": start_d.isoformat(),
            "end_date": end_d.isoformat(),
            "daily": api_vars,
            "timezone": self._timezone,
        }
        logger.debug(
            "Open-Meteo archive fetch (lat=%s, lon=%s, start=%s, end=%s, penman=%s)",
            loc.lat,
            loc.lon,
            start_d.isoformat(),
            end_d.isoformat(),
            include_penman_vars,
        )
        raw_payload = self._get_json(self._archive_url, params=params)
        dates_iso, columns = _extract_canonical_payload(
            raw_payload,
            field_map=field_map,
            expected_days=None,
        )
        provenance = ProvenanceEntry(
            source=_OPEN_METEO_SOURCE,
            simulated=False,
            fetched_at_utc=self._now_utc(),
        )
        df = _build_dataframe_from_columns(dates_iso, columns)
        series = build_daily_series(
            df,
            loc,
            start=start_d,
            end=end_d,
            source=_OPEN_METEO_SOURCE,
            provenance=(provenance,),
            simulated=False,
        )
        self._store_cache_record(
            namespace=_HISTORY_CACHE_NAMESPACE,
            cache_key=cache_key,
            start_d=start_d,
            end_d=end_d,
            dates_iso=dates_iso,
            columns=columns,
            provenance=provenance,
            ttl_s=valid_ttl,
        )
        return series

    def close(self) -> None:
        """Close only HTTP and cache resources owned internally by this provider."""
        if self._owns_http_client and self._http_client is not None:
            self._http_client.close()
            self._http_client = None
            self._owns_http_client = False
        if self._owns_cache and self._cache is not None:
            self._cache.close()
            self._cache = None
            self._owns_cache = False

    def __enter__(self) -> OpenMeteoProvider:
        """Enter context manager."""
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        """Exit context manager and release owned resources."""
        self.close()
