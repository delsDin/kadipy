"""Weather and soil provider protocols and adapters for ``kadi.weather``.

Defines the injectable provider contracts (:class:`WeatherProvider`,
:class:`ForecastProvider`, :class:`SoilProvider`) and implements:

- :class:`OpenMeteoProvider`: default historical (ERA5 archive) and short-term
  forecast provider over :class:`kadi._http.HttpClient` and
  :class:`kadi.cache.CacheStore`.
- :class:`ChirpsProvider`: explicit optional CHIRPS v3.0 daily precipitation
  provider behind the ``geo`` optional extra (``ADR-0010``, ``FR-WE-12``,
  ``FR-WE-13``).
- :class:`SoilGridsProvider`: base-install ISRIC SoilGrids v2.0 WRB soil
  classification provider strictly separated from the ``geo`` extra
  (``ADR-0010``, ``FR-WE-53``).
- :func:`fetch_merged_history`: explicit multi-source daily precipitation
  fusion orchestrating a primary and secondary :class:`WeatherProvider`
  (``FR-WE-23``).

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
    - CHIRPS v3.0 daily ``rnl`` products (CHC/UCSB, public domain / CC BY 4.0)
      combine pentadal CHIRPS totals with ERA5 daily temporal disaggregation;
      official Final monthly files are published in the third week of the
      following month.
    - ISRIC SoilGrids v2.0 classification data is licensed under CC BY 4.0.
"""

from __future__ import annotations

import importlib
import logging
import math
from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime, timedelta
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Literal, Protocol, Self, cast, runtime_checkable
from urllib.parse import urlsplit

import numpy as np
import pandas as pd

from kadi._types import DateInput, ProvenanceEntry
from kadi.errors import (
    ConfigurationError,
    KadiError,
    SourceUnavailableError,
    ValidationError,
)
from kadi.weather.location import Location
from kadi.weather.series import (
    _BENIN_TZ,
    BENIN_TIMEZONE,
    WeatherSeries,
    _parse_calendar_date,
    build_daily_series,
    merge_precipitation_series,
)

if TYPE_CHECKING:
    from kadi._http import HttpClient
    from kadi.cache import CacheStore, JsonValue
    from kadi.config import Settings

__all__ = [
    "CHIRPS_DEFAULT_AVAILABILITY_LAG_DAYS",
    "CHIRPS_DEFAULT_MAX_DAYS_PER_REQUEST",
    "CHIRPS_DEFAULT_MAX_RESPONSE_BYTES",
    "CHIRPS_V3_DAILY_RNL_URL",
    "DEFAULT_FORECAST_TTL_S",
    "DEFAULT_HISTORY_TTL_S",
    "MAX_FORECAST_DAYS",
    "MIN_FORECAST_DAYS",
    "OPEN_METEO_ARCHIVE_URL",
    "OPEN_METEO_FORECAST_URL",
    "SOILGRIDS_CLASSIFICATION_URL",
    "WRB_TO_SOIL_CLASS",
    "ChirpsProvider",
    "ForecastProvider",
    "OpenMeteoProvider",
    "SoilClass",
    "SoilGridsProvider",
    "SoilProvider",
    "WeatherProvider",
    "WeatherSourceName",
    "fetch_merged_history",
]

logger = logging.getLogger("kadi.weather")

type WeatherSourceName = Literal["open-meteo", "chirps", "merged"]
type SoilClass = Literal["ferruginous", "ferrallitic", "sandy", "loamy"]

OPEN_METEO_FORECAST_URL: str = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_ARCHIVE_URL: str = "https://archive-api.open-meteo.com/v1/archive"
CHIRPS_V3_DAILY_RNL_URL: str = (
    "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/daily/final/rnl"
)
SOILGRIDS_CLASSIFICATION_URL: str = (
    "https://rest.isric.org/soilgrids/v2.0/classification/query"
)

DEFAULT_FORECAST_TTL_S: float = 86_400.0
DEFAULT_HISTORY_TTL_S: float = 31_536_000.0
MIN_FORECAST_DAYS: int = 1
MAX_FORECAST_DAYS: int = 16
CHIRPS_DEFAULT_AVAILABILITY_LAG_DAYS: int = 21
CHIRPS_DEFAULT_MAX_DAYS_PER_REQUEST: int = 92
CHIRPS_DEFAULT_MAX_RESPONSE_BYTES: int = 64 * 1024 * 1024

_OPEN_METEO_SOURCE: str = "open-meteo"
_OPEN_METEO_SCHEMA_VERSION: str = "weather.open_meteo.v1"
_FORECAST_CACHE_NAMESPACE: str = "weather.open_meteo.forecast"
_HISTORY_CACHE_NAMESPACE: str = "weather.open_meteo.history"

_CHIRPS_SOURCE: str = "chirps"
_CHIRPS_SCHEMA_VERSION: str = "weather.chirps.v1"
_CHIRPS_CACHE_NAMESPACE: str = "weather.chirps.history"
_GEO_EXTRA: str = "geo"

_SOILGRIDS_SOURCE: str = "soilgrids"
_SOILGRIDS_SCHEMA_VERSION: str = "weather.soilgrids.v1"
_SOILGRIDS_CACHE_NAMESPACE: str = "weather.soilgrids"
_VALID_SOIL_CLASSES: frozenset[str] = frozenset(
    {"ferruginous", "ferrallitic", "sandy", "loamy"}
)

# Explicit mapping from FAO/IUSS WRB Reference Soil Groups (2015/2022) to
# canonical KadiPy soil classes for Benin agroclimatology (PARAM-WE-05,
# ORSTOM/IRD Benin pedology and ISRIC SoilGrids v2.0). Unknown classes raise
# SourceUnavailableError rather than falling back silently.
_WRB_TO_SOIL_CLASS_DATA: dict[str, SoilClass] = {
    "Ferralsol": "ferrallitic",
    "Plinthosol": "ferrallitic",
    "Nitisol": "ferrallitic",
    "Umbrisol": "ferrallitic",
    "Andosol": "ferrallitic",
    "Lixisol": "ferruginous",
    "Acrisol": "ferruginous",
    "Alisol": "ferruginous",
    "Calcisol": "ferruginous",
    "Durisol": "ferruginous",
    "Gypsisol": "ferruginous",
    "Leptosol": "ferruginous",
    "Kastanozem": "ferruginous",
    "Technosol": "ferruginous",
    "Cryosol": "ferruginous",
    "Luvisol": "loamy",
    "Cambisol": "loamy",
    "Vertisol": "loamy",
    "Gleysol": "loamy",
    "Fluvisol": "loamy",
    "Stagnosol": "loamy",
    "Planosol": "loamy",
    "Histosol": "loamy",
    "Phaeozem": "loamy",
    "Chernozem": "loamy",
    "Solonetz": "loamy",
    "Solonchak": "loamy",
    "Albeluvisol": "loamy",
    "Retisol": "loamy",
    "Arenosol": "sandy",
    "Regosol": "sandy",
    "Psammosol": "sandy",
}
WRB_TO_SOIL_CLASS: Mapping[str, SoilClass] = MappingProxyType(_WRB_TO_SOIL_CLASS_DATA)
_WRB_LOWER_LOOKUP: Mapping[str, SoilClass] = MappingProxyType(
    {key.lower(): value for key, value in _WRB_TO_SOIL_CLASS_DATA.items()}
)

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


class _BaseHttpCachedProvider:
    """Shared lazy resource lifecycle for HTTP + ``CacheStore`` weather providers."""

    def __init__(
        self,
        *,
        http_client: HttpClient | None = None,
        cache: CacheStore | None = None,
        settings: Settings | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        """Store injected dependencies without triggering any I/O."""
        if clock is not None and not callable(clock):
            raise ValidationError("must be callable", argument="clock")
        self._http_client: HttpClient | None = http_client
        self._owns_http_client: bool = False
        self._cache: CacheStore | None = cache
        self._owns_cache: bool = False
        self._settings: Settings | None = settings
        self._clock: Callable[[], datetime] = (
            (lambda: datetime.now(UTC)) if clock is None else clock
        )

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

    def __enter__(self) -> Self:
        """Enter context manager."""
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        """Exit context manager and release owned resources."""
        self.close()


class OpenMeteoProvider(_BaseHttpCachedProvider):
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
        super().__init__(
            http_client=http_client,
            cache=cache,
            settings=settings,
            clock=clock,
        )
        self._forecast_url: str = _validate_non_empty_str(
            forecast_url, argument="forecast_url"
        )
        self._archive_url: str = _validate_non_empty_str(
            archive_url, argument="archive_url"
        )
        self._timezone: str = _validate_non_empty_str(timezone, argument="timezone")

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


def _validate_positive_int(
    value: object,
    *,
    argument: str,
    minimum: int = 1,
) -> int:
    """Validate an integer ``>= minimum`` (rejecting ``bool``)."""
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValidationError(f"must be an integer >= {minimum}", argument=argument)
    return value


def _import_rasterio() -> Any:
    """Lazily import ``rasterio`` from the optional ``geo`` extra (``FR-WE-13``, ``ADR-0010``)."""
    try:
        return importlib.import_module("rasterio")
    except ModuleNotFoundError as exc:
        missing_root = exc.name.split(".")[0] if exc.name else None
        if missing_root == "rasterio":
            raise ConfigurationError(
                "ChirpsProvider requires 'rasterio' from the optional 'geo' extra. "
                "Install it with: pip install 'kadipy[geo]'",
                key="rasterio",
                extra=_GEO_EXTRA,
            ) from exc
        raise


def _is_chirps_date_published(
    day: date,
    *,
    reference_day: date,
    lag_days: int,
) -> bool:
    """Return True if CHIRPS v3.0 Final for ``day`` has cleared the publication lag."""
    next_month_first = (
        date(day.year + 1, 1, 1)
        if day.month == 12
        else date(day.year, day.month + 1, 1)
    )
    available_on = next_month_first + timedelta(days=lag_days)
    return reference_day >= available_on


def _partition_chirps_dates(
    start_d: date,
    end_d: date,
    *,
    reference_day: date,
    lag_days: int,
) -> tuple[list[date], tuple[date, ...]]:
    """Split inclusive ``[start_d, end_d]`` into published and unpublished CHIRPS dates."""
    published: list[date] = []
    unpublished: list[date] = []
    cursor = start_d
    step = timedelta(days=1)
    while cursor <= end_d:
        if _is_chirps_date_published(
            cursor, reference_day=reference_day, lag_days=lag_days
        ):
            published.append(cursor)
        else:
            unpublished.append(cursor)
        cursor += step
    return published, tuple(unpublished)


def _normalize_chirps_pixel(raw_value: float, nodata: object) -> float:
    """Convert raw CHIRPS raster value to finite ``precip_mm >= 0.0`` or ``NaN``."""
    if math.isinf(raw_value):
        raise SourceUnavailableError(
            "CHIRPS raster contains a non-finite (+/-inf) pixel value.",
            source=_CHIRPS_SOURCE,
        )
    if math.isnan(raw_value):
        return math.nan
    if (
        nodata is not None
        and not isinstance(nodata, bool)
        and isinstance(nodata, (int, float))
    ):
        nodata_f = float(nodata)
        if math.isfinite(nodata_f) and math.isclose(
            raw_value, nodata_f, rel_tol=0.0, abs_tol=1e-6
        ):
            return math.nan
    if raw_value < 0.0:
        return math.nan
    return 0.0 if raw_value == 0.0 else raw_value


def _project_location_to_dataset_crs(
    crs: object,
    *,
    loc: Location,
) -> tuple[float, float]:
    """Validate raster CRS and map WGS84 ``(lon, lat)`` into the dataset CRS."""
    if crs is None:
        raise SourceUnavailableError(
            "CHIRPS raster is missing a coordinate reference system (CRS).",
            source=_CHIRPS_SOURCE,
        )
    from rasterio.crs import CRS
    from rasterio.warp import transform

    if not isinstance(crs, CRS) or not crs:
        raise SourceUnavailableError(
            "CHIRPS raster has an invalid or empty coordinate reference system.",
            source=_CHIRPS_SOURCE,
        )
    wgs84 = CRS.from_epsg(4326)
    try:
        if crs == wgs84 or crs.to_epsg() == 4326:
            return loc.lon, loc.lat
        xs, ys = transform(wgs84, crs, [loc.lon], [loc.lat])
    except Exception as exc:
        raise SourceUnavailableError(
            "Failed to transform WGS84 location coordinates into CHIRPS raster "
            f"CRS ({type(exc).__name__}).",
            source=_CHIRPS_SOURCE,
        ) from exc
    if len(xs) != 1 or len(ys) != 1:
        raise SourceUnavailableError(
            "CHIRPS CRS coordinate transformation returned an unexpected shape.",
            source=_CHIRPS_SOURCE,
        )
    x_coord = float(xs[0])
    y_coord = float(ys[0])
    if not (math.isfinite(x_coord) and math.isfinite(y_coord)):
        raise SourceUnavailableError(
            "CHIRPS CRS coordinate transformation produced non-finite coordinates.",
            source=_CHIRPS_SOURCE,
        )
    return x_coord, y_coord


def _read_chirps_dataset_pixel(dataset: Any, *, loc: Location) -> float:
    """Read a single point value from an opened CHIRPS raster dataset."""
    if getattr(dataset, "count", 0) < 1:
        raise SourceUnavailableError(
            "CHIRPS raster has no data bands.",
            source=_CHIRPS_SOURCE,
        )
    x_coord, y_coord = _project_location_to_dataset_crs(
        getattr(dataset, "crs", None),
        loc=loc,
    )
    bounds = dataset.bounds
    if not (
        bounds.left <= x_coord <= bounds.right
        and bounds.bottom <= y_coord <= bounds.top
    ):
        raise SourceUnavailableError(
            f"Location ({loc.lat}, {loc.lon}) lies outside CHIRPS raster bounds.",
            source=_CHIRPS_SOURCE,
        )
    row, col = dataset.index(x_coord, y_coord)
    row = min(max(int(row), 0), int(dataset.height) - 1)
    col = min(max(int(col), 0), int(dataset.width) - 1)
    from rasterio.windows import Window

    arr = dataset.read(1, window=Window(col, row, 1, 1))
    return _normalize_chirps_pixel(float(arr[0, 0]), dataset.nodata)


def _extract_chirps_pixel(
    rasterio_mod: Any,
    content: bytes,
    *,
    loc: Location,
) -> float:
    """Decode in-memory CHIRPS GeoTIFF bytes and extract ``precip_mm`` at ``loc``."""
    try:
        with (
            rasterio_mod.io.MemoryFile(content) as memfile,
            memfile.open() as dataset,
        ):
            return _read_chirps_dataset_pixel(dataset, loc=loc)
    except KadiError:
        raise
    except Exception as exc:
        raise SourceUnavailableError(
            f"Failed to decode CHIRPS GeoTIFF raster ({type(exc).__name__}).",
            source=_CHIRPS_SOURCE,
        ) from exc


def _decode_cached_chirps_day(
    payload: object,
    *,
    expected_iso: str,
) -> tuple[bool, float]:
    """Validate a cached single-day CHIRPS JSON record.

    Returns ``(is_valid, precip_mm_or_nan)``.
    """
    if not isinstance(payload, dict) or payload.get("date") != expected_iso:
        return False, math.nan
    raw = payload.get("precip_mm")
    if raw is None:
        return True, math.nan
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return False, math.nan
    val = float(raw)
    if not math.isfinite(val) or val < 0.0:
        return False, math.nan
    return True, 0.0 if val == 0.0 else val


def _dedupe_provenance(entries: list[ProvenanceEntry]) -> tuple[ProvenanceEntry, ...]:
    """Deduplicate identical provenance entries while preserving order."""
    seen: set[ProvenanceEntry] = set()
    ordered: list[ProvenanceEntry] = []
    for entry in entries:
        if entry not in seen:
            seen.add(entry)
            ordered.append(entry)
    return tuple(ordered)


class ChirpsProvider(_BaseHttpCachedProvider):
    """Explicit optional CHIRPS v3.0 daily precipitation provider behind ``extra="geo"``.

    Implements :class:`WeatherProvider` over CHC/UCSB CHIRPS v3.0 daily ``rnl``
    GeoTIFF files using :class:`kadi._http.HttpClient` exclusively (``CC-08``
    to ``CC-10``) and :class:`kadi.cache.CacheStore` for per-day extracted JSON
    caching without disk GeoTIFFs or ``pickle`` (``FR-WE-14``, ``ADR-0008``).

    Optional ``rasterio`` is imported strictly lazily when
    :meth:`fetch_history` is called (``FR-WE-13``, ``ADR-0010``). Constructing
    :class:`ChirpsProvider` performs zero I/O and imports no ``geo`` package.
    Unpublished dates within the Final publication lag are excluded and listed
    in :attr:`WeatherSeries.unpublished_dates` (``FR-WE-12``), raster NoData /
    negative fill values remain ``NaN`` (never ``0.0`` per ``CR-0003`` /
    ``DC-WE-05``), and dry days measured at ``0.0 mm`` are preserved.

    Args:
        http_client: Optional injected :class:`kadi._http.HttpClient`.
        cache: Optional injected :class:`kadi.cache.CacheStore`.
        settings: Optional immutable :class:`kadi.config.Settings`.
        clock: Optional callable returning UTC ``datetime`` values.
        base_url: HTTPS base URL of the CHIRPS v3.0 daily product directory.
        availability_lag_days: Publication lag in days after the end of a month
            before Final CHIRPS v3.0 files are considered available (default
            ``21`` per official CHIRPS v3.0 documentation).
        max_days_per_request: Guard limiting the number of published daily
            rasters requested in a single call (default ``92``).
        max_response_bytes: Maximum accepted byte size per GeoTIFF response
            (default ``64 MiB``).

    Example:
        >>> provider = ChirpsProvider()
        >>> provider.source_name
        'chirps'
    """

    source_name: str = _CHIRPS_SOURCE

    def __init__(
        self,
        *,
        http_client: HttpClient | None = None,
        cache: CacheStore | None = None,
        settings: Settings | None = None,
        clock: Callable[[], datetime] | None = None,
        base_url: str = CHIRPS_V3_DAILY_RNL_URL,
        availability_lag_days: int = CHIRPS_DEFAULT_AVAILABILITY_LAG_DAYS,
        max_days_per_request: int = CHIRPS_DEFAULT_MAX_DAYS_PER_REQUEST,
        max_response_bytes: int = CHIRPS_DEFAULT_MAX_RESPONSE_BYTES,
    ) -> None:
        """Initialize the CHIRPS v3.0 provider without performing any I/O."""
        super().__init__(
            http_client=http_client,
            cache=cache,
            settings=settings,
            clock=clock,
        )
        self._base_url: str = _validate_non_empty_str(
            base_url, argument="base_url"
        ).rstrip("/")
        self._availability_lag_days: int = _validate_positive_int(
            availability_lag_days, argument="availability_lag_days", minimum=0
        )
        self._max_days_per_request: int = _validate_positive_int(
            max_days_per_request, argument="max_days_per_request", minimum=1
        )
        self._max_response_bytes: int = _validate_positive_int(
            max_response_bytes, argument="max_response_bytes", minimum=1
        )

    def _build_day_url(self, day: date) -> str:
        """Build the CHIRPS v3.0 daily ``rnl`` GeoTIFF URL for ``day``."""
        filename = f"chirps-v3.0.{day.year:04d}.{day.month:02d}.{day.day:02d}.tif"
        return f"{self._base_url}/{day.year:04d}/{filename}"

    def _fetch_single_day(
        self,
        day: date,
        *,
        loc: Location,
        rasterio_mod: Any,
        ttl_s: float,
        fetch_ts: datetime,
    ) -> tuple[float, ProvenanceEntry]:
        """Fetch or retrieve from cache a single published CHIRPS daily observation."""
        from kadi.cache import build_cache_key

        day_iso = day.isoformat()
        cache_key = build_cache_key(
            _CHIRPS_CACHE_NAMESPACE,
            {
                "endpoint": self._base_url,
                "lat": loc.lat,
                "lon": loc.lon,
                "date": day_iso,
            },
        )
        store = self._resolve_cache()
        cached = store.get(
            _CHIRPS_CACHE_NAMESPACE,
            cache_key,
            expected_schema_version=_CHIRPS_SCHEMA_VERSION,
        )
        if cached is not None:
            ok, cached_val = _decode_cached_chirps_day(
                cached.payload, expected_iso=day_iso
            )
            if ok:
                return cached_val, cached.provenance
            logger.warning(
                "Invalid cached CHIRPS entry removed for date '%s'.", day_iso
            )
            store.delete(_CHIRPS_CACHE_NAMESPACE, cache_key)

        url = self._build_day_url(day)
        client = self._resolve_http_client()
        try:
            response = client.get(url)
        except SourceUnavailableError as exc:
            raise SourceUnavailableError(
                str(exc),
                source=_CHIRPS_SOURCE,
                status_code=exc.status_code,
            ) from exc

        size = len(response.content)
        if size == 0 or size > self._max_response_bytes:
            raise SourceUnavailableError(
                f"CHIRPS raster response size ({size} bytes) outside allowed limit "
                f"(1..{self._max_response_bytes} bytes).",
                source=_CHIRPS_SOURCE,
                status_code=response.status_code,
            )

        precip = _extract_chirps_pixel(rasterio_mod, response.content, loc=loc)
        provenance = ProvenanceEntry(
            source=_CHIRPS_SOURCE,
            simulated=False,
            fetched_at_utc=fetch_ts,
        )
        record: dict[str, JsonValue] = {
            "date": day_iso,
            "precip_mm": None if math.isnan(precip) else precip,
        }
        store.set(
            _CHIRPS_CACHE_NAMESPACE,
            cache_key,
            record,
            schema_version=_CHIRPS_SCHEMA_VERSION,
            provenance=provenance,
            ttl_s=ttl_s,
        )
        return precip, provenance

    def fetch_history(
        self,
        location: Location,
        *,
        start: DateInput,
        end: DateInput,
        ttl_s: float = DEFAULT_HISTORY_TTL_S,
    ) -> WeatherSeries:
        """Fetch historical daily precipitation from CHIRPS v3.0 (``FR-WE-12``, ``FR-WE-13``).

        Args:
            location: Validated Benin :class:`Location`.
            start: Inclusive start date (ISO string, ``date``, or ``datetime``).
            end: Inclusive end date (ISO string, ``date``, or ``datetime``).
            ttl_s: Cache time-to-live in seconds (default 365 days).

        Returns:
            Immutable :class:`WeatherSeries` containing ``precip_mm`` for
            published dates only (``temp_min_c``, ``temp_max_c``, and
            ``temp_mean_c`` set to ``NaN``), ``unpublished_dates`` listing all
            requested dates not yet published, and UTC provenance.

        Raises:
            ValidationError: If arguments, dates, ``ttl_s``, or the request
                span exceeds ``max_days_per_request``.
            ConfigurationError: If ``rasterio`` (``extra="geo"``) is missing
                or ``base_url`` is not a valid HTTPS URL.
            SourceUnavailableError: If CHIRPS HTTP retrieval, raster decoding,
                or spatial bounds validation fails (no silent fallback).
        """
        loc = _validate_location(location)
        start_d = _parse_calendar_date(start, argument="start")
        end_d = _parse_calendar_date(end, argument="end")
        if start_d > end_d:
            raise ValidationError("start must be <= end", argument="start")
        valid_ttl = _validate_ttl_s(ttl_s)
        _ensure_https_endpoint(self._base_url)
        rasterio_mod = _import_rasterio()

        now_utc = self._now_utc()
        reference_day = now_utc.astimezone(_BENIN_TZ).date()
        published_dates, unpublished_dates = _partition_chirps_dates(
            start_d,
            end_d,
            reference_day=reference_day,
            lag_days=self._availability_lag_days,
        )
        if len(published_dates) > self._max_days_per_request:
            raise ValidationError(
                f"requested {len(published_dates)} published CHIRPS day(s), "
                f"exceeding max_days_per_request ({self._max_days_per_request})",
                argument="end",
            )

        if not published_dates:
            empty_df = pd.DataFrame(
                {
                    "precip_mm": pd.Series([], dtype="float64"),
                    "temp_min_c": pd.Series([], dtype="float64"),
                    "temp_max_c": pd.Series([], dtype="float64"),
                    "temp_mean_c": pd.Series([], dtype="float64"),
                    "source": pd.Series([], dtype=object),
                },
                index=pd.DatetimeIndex([], name="date"),
            )
            return WeatherSeries(
                data=empty_df,
                location=loc,
                start_date=start_d,
                end_date=end_d,
                source=_CHIRPS_SOURCE,
                unpublished_dates=unpublished_dates,
                filled_temp_gap_days=0,
                missing_precip_days=0,
                simulated=False,
                input_provenance=(
                    ProvenanceEntry(
                        source=_CHIRPS_SOURCE,
                        simulated=False,
                        fetched_at_utc=now_utc,
                    ),
                ),
            )

        precip_values: list[float] = []
        provenance_entries: list[ProvenanceEntry] = []
        for day in published_dates:
            val, prov = self._fetch_single_day(
                day,
                loc=loc,
                rasterio_mod=rasterio_mod,
                ttl_s=valid_ttl,
                fetch_ts=now_utc,
            )
            precip_values.append(val)
            provenance_entries.append(prov)

        grid = pd.date_range(
            start=published_dates[0], end=published_dates[-1], freq="D", name="date"
        )
        n_days = len(grid)
        nan_col = np.full(n_days, np.nan, dtype=np.float64)
        df = pd.DataFrame(
            {
                "precip_mm": np.asarray(precip_values, dtype=np.float64),
                "temp_min_c": nan_col.copy(),
                "temp_max_c": nan_col.copy(),
                "temp_mean_c": nan_col.copy(),
                "source": pd.Series(
                    [_CHIRPS_SOURCE] * n_days, index=grid, dtype=object
                ),
            },
            index=grid,
        )
        missing_precip = int(df["precip_mm"].isna().sum())
        return WeatherSeries(
            data=df,
            location=loc,
            start_date=start_d,
            end_date=end_d,
            source=_CHIRPS_SOURCE,
            unpublished_dates=unpublished_dates,
            filled_temp_gap_days=0,
            missing_precip_days=missing_precip,
            simulated=False,
            input_provenance=_dedupe_provenance(provenance_entries),
        )


def _singularize_wrb_token(token: str) -> str:
    """Normalize a single WRB word token to lowercase singular form."""
    low = token.strip().lower()
    if low.endswith("s") and len(low) > 3 and low[:-1] in _WRB_LOWER_LOOKUP:
        return low[:-1]
    return low


def _map_wrb_to_soil_class(wrb_name: str) -> SoilClass:
    """Map an ISRIC WRB classification label to a canonical KadiPy :data:`SoilClass`.

    Supports exact names, plural ISRIC labels (for example ``"Lixisols"``), and
    qualified WRB names (for example ``"Haplic Lixisol"``). Never falls back
    silently on unknown or empty classes (``CC-01``, ``ADR-0010``).
    """
    cleaned = wrb_name.strip()
    if not cleaned:
        raise SourceUnavailableError(
            "SoilGrids returned an empty WRB soil classification.",
            source=_SOILGRIDS_SOURCE,
        )
    direct = _WRB_LOWER_LOOKUP.get(_singularize_wrb_token(cleaned))
    if direct is not None:
        return direct

    tokens = cleaned.split()
    for token in reversed(tokens):
        mapped = _WRB_LOWER_LOOKUP.get(_singularize_wrb_token(token))
        if mapped is not None:
            return mapped

    raise SourceUnavailableError(
        f"Unmapped ISRIC WRB soil class '{cleaned}' returned by SoilGrids.",
        source=_SOILGRIDS_SOURCE,
    )


def _extract_wrb_from_probabilities(raw_probs: object) -> str | None:
    """Extract the highest-probability WRB class name from ``wrb_class_probability``."""
    if not isinstance(raw_probs, list) or not raw_probs:
        return None
    best_name: str | None = None
    best_score = -math.inf
    for item in raw_probs:
        if not isinstance(item, list) or len(item) < 2:
            continue
        cls_name, raw_score = item[0], item[1]
        if (
            isinstance(cls_name, str)
            and cls_name.strip()
            and not isinstance(raw_score, bool)
            and isinstance(raw_score, (int, float))
            and math.isfinite(float(raw_score))
            and float(raw_score) > best_score
        ):
            best_score = float(raw_score)
            best_name = cls_name.strip()
    return best_name


def _extract_soilgrids_wrb_class(payload: object) -> str:
    """Extract a non-empty WRB class name from a SoilGrids v2.0 JSON payload."""
    if not isinstance(payload, Mapping):
        raise SourceUnavailableError(
            "SoilGrids response must be a JSON object.",
            source=_SOILGRIDS_SOURCE,
        )
    wrb_name = payload.get("wrb_class_name")
    if isinstance(wrb_name, str) and wrb_name.strip():
        return wrb_name.strip()

    from_probs = _extract_wrb_from_probabilities(payload.get("wrb_class_probability"))
    if from_probs is not None:
        return from_probs

    props = payload.get("properties")
    if isinstance(props, Mapping):
        nested = props.get("most_probable_wrb_class")
        if isinstance(nested, str) and nested.strip():
            return nested.strip()

    raise SourceUnavailableError(
        "SoilGrids response does not contain a valid WRB soil classification.",
        source=_SOILGRIDS_SOURCE,
    )


def _decode_cached_soil_class(payload: object) -> SoilClass | None:
    """Validate a cached SoilGrids JSON record from :class:`CacheStore`."""
    if not isinstance(payload, dict):
        return None
    raw_class = payload.get("soil_class")
    if isinstance(raw_class, str) and raw_class in _VALID_SOIL_CLASSES:
        return cast("SoilClass", raw_class)
    return None


class SoilGridsProvider(_BaseHttpCachedProvider):
    """Base-install ISRIC SoilGrids v2.0 soil classification provider (``ADR-0010``).

    Implements :class:`SoilProvider` over :class:`kadi._http.HttpClient` and
    :class:`kadi.cache.CacheStore` without any ``geo`` optional dependency
    (``ADR-0010``, ``FR-WE-53``). Never falls back silently to ``"ferruginous"``
    on network failures, schema errors, or unmapped WRB classes (``CC-01``).

    Args:
        http_client: Optional injected :class:`kadi._http.HttpClient`.
        cache: Optional injected :class:`kadi.cache.CacheStore`.
        settings: Optional immutable :class:`kadi.config.Settings`.
        clock: Optional callable returning UTC ``datetime`` values.
        classification_url: HTTPS endpoint URL for ISRIC SoilGrids v2.0
            ``/classification/query``.
        number_classes: Number of top WRB classes requested from SoilGrids
            (default ``3``).

    Example:
        >>> provider = SoilGridsProvider()
        >>> provider.source_name
        'soilgrids'
    """

    source_name: str = _SOILGRIDS_SOURCE

    def __init__(
        self,
        *,
        http_client: HttpClient | None = None,
        cache: CacheStore | None = None,
        settings: Settings | None = None,
        clock: Callable[[], datetime] | None = None,
        classification_url: str = SOILGRIDS_CLASSIFICATION_URL,
        number_classes: int = 3,
    ) -> None:
        """Initialize the SoilGrids provider without performing any I/O."""
        super().__init__(
            http_client=http_client,
            cache=cache,
            settings=settings,
            clock=clock,
        )
        self._classification_url: str = _validate_non_empty_str(
            classification_url, argument="classification_url"
        )
        self._number_classes: int = _validate_positive_int(
            number_classes, argument="number_classes", minimum=1
        )

    def fetch_soil_class(
        self,
        location: Location,
        *,
        ttl_s: float = DEFAULT_HISTORY_TTL_S,
    ) -> tuple[SoilClass, ProvenanceEntry]:
        """Fetch the canonical English :data:`SoilClass` and UTC provenance for ``location``.

        Args:
            location: Validated Benin :class:`Location`.
            ttl_s: Cache time-to-live in seconds (default 365 days).

        Returns:
            Tuple ``(soil_class, provenance)`` where ``soil_class`` is one of
            ``"ferruginous"``, ``"ferrallitic"``, ``"sandy"``, or ``"loamy"``
            and ``provenance`` records ``source="soilgrids"`` with a UTC
            timestamp.

        Raises:
            ValidationError: If ``location`` or ``ttl_s`` is invalid.
            ConfigurationError: If ``classification_url`` is not a valid HTTPS
                URL.
            SourceUnavailableError: If SoilGrids is unreachable, returns
                malformed JSON/schema, or returns an unmapped WRB class.
        """
        loc = _validate_location(location)
        valid_ttl = _validate_ttl_s(ttl_s)
        _ensure_https_endpoint(self._classification_url)

        from kadi.cache import build_cache_key

        cache_key = build_cache_key(
            _SOILGRIDS_CACHE_NAMESPACE,
            {
                "endpoint": self._classification_url,
                "lat": loc.lat,
                "lon": loc.lon,
                "number_classes": self._number_classes,
            },
        )
        store = self._resolve_cache()
        cached = store.get(
            _SOILGRIDS_CACHE_NAMESPACE,
            cache_key,
            expected_schema_version=_SOILGRIDS_SCHEMA_VERSION,
        )
        if cached is not None:
            cached_soil = _decode_cached_soil_class(cached.payload)
            if cached_soil is not None:
                logger.debug(
                    "SoilGrids cache hit (lat=%s, lon=%s, soil=%s)",
                    loc.lat,
                    loc.lon,
                    cached_soil,
                )
                return cached_soil, cached.provenance
            logger.warning("Invalid cached SoilGrids entry removed.")
            store.delete(_SOILGRIDS_CACHE_NAMESPACE, cache_key)

        params = {
            "lon": str(loc.lon),
            "lat": str(loc.lat),
            "number_classes": str(self._number_classes),
        }
        client = self._resolve_http_client()
        try:
            response = client.get(
                self._classification_url,
                params=params,
                expected_content_type="application/json",
            )
            raw_payload = response.json()
        except SourceUnavailableError as exc:
            raise SourceUnavailableError(
                str(exc),
                source=_SOILGRIDS_SOURCE,
                status_code=exc.status_code,
            ) from exc

        wrb_class = _extract_soilgrids_wrb_class(raw_payload)
        soil_class = _map_wrb_to_soil_class(wrb_class)
        provenance = ProvenanceEntry(
            source=_SOILGRIDS_SOURCE,
            simulated=False,
            fetched_at_utc=self._now_utc(),
        )
        record: dict[str, JsonValue] = {
            "wrb_class": wrb_class,
            "soil_class": soil_class,
        }
        store.set(
            _SOILGRIDS_CACHE_NAMESPACE,
            cache_key,
            record,
            schema_version=_SOILGRIDS_SCHEMA_VERSION,
            provenance=provenance,
            ttl_s=valid_ttl,
        )
        return soil_class, provenance


def fetch_merged_history(
    location: Location,
    *,
    start: DateInput,
    end: DateInput,
    primary_provider: WeatherProvider,
    secondary_provider: WeatherProvider,
    ttl_s: float = DEFAULT_HISTORY_TTL_S,
) -> WeatherSeries:
    """Explicitly fetch and merge daily history from two :class:`WeatherProvider` instances.

    Orchestrates multi-source daily precipitation fusion (``FR-WE-23``,
    ``CC-01``, ``CC-05``, ``CC-06``): fetches ``primary_provider`` (for example
    :class:`ChirpsProvider`) and ``secondary_provider`` (for example
    :class:`OpenMeteoProvider`) over ``[start, end]`` without silent fallback
    on provider errors, then delegates fusion to
    :func:`kadi.weather.series.merge_precipitation_series`.

    Args:
        location: Validated Benin :class:`Location`.
        start: Inclusive start date (ISO string, ``date``, or ``datetime``).
        end: Inclusive end date (ISO string, ``date``, or ``datetime``).
        primary_provider: Higher-priority precipitation provider (for example
            CHIRPS).
        secondary_provider: Complementary provider supplying temperatures and
            precipitation fallback for unpublished/missing primary days (for
            example Open-Meteo).
        ttl_s: Cache time-to-live in seconds forwarded to both providers.

    Returns:
        Merged immutable :class:`WeatherSeries` with ``source="merged"``,
        per-day source attribution in column ``"source"``, preserved
        ``unpublished_dates``, exact distinct ``filled_temp_gap_days``, and
        concatenated UTC ``input_provenance``.

    Raises:
        ValidationError: If arguments, dates, providers, or ``ttl_s`` are
            invalid.
        ConfigurationError: If either provider requires a missing optional
            dependency or invalid configuration.
        SourceUnavailableError: If either provider fails (no silent fallback).
    """
    loc = _validate_location(location)
    start_d = _parse_calendar_date(start, argument="start")
    end_d = _parse_calendar_date(end, argument="end")
    if start_d > end_d:
        raise ValidationError("start must be <= end", argument="start")
    valid_ttl = _validate_ttl_s(ttl_s)
    if not isinstance(primary_provider, WeatherProvider):
        raise ValidationError(
            "must satisfy WeatherProvider protocol", argument="primary_provider"
        )
    if not isinstance(secondary_provider, WeatherProvider):
        raise ValidationError(
            "must satisfy WeatherProvider protocol", argument="secondary_provider"
        )

    primary_series = primary_provider.fetch_history(
        loc, start=start_d, end=end_d, ttl_s=valid_ttl
    )
    secondary_series = secondary_provider.fetch_history(
        loc, start=start_d, end=end_d, ttl_s=valid_ttl
    )
    return merge_precipitation_series(
        primary_series,
        secondary_series,
        primary_label=primary_provider.source_name,
        secondary_label=secondary_provider.source_name,
    )
