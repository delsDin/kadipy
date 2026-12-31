"""Agroclimatic weather facade for KadiPy 2.0.0.

Provides the :class:`Weather` entrypoint with zero-I/O initialization
(``FR-WE-70``, ``CC-07``), explicit dependency injection for settings, cache,
HTTP client, weather/forecast/soil providers, and clock, in-memory session
history reuse (``FR-WE-72``), structural :class:`kadi._types.RainForecast`
conformance (``FR-MA-39``), and pure v2 delegation across ``location``,
``providers``, ``series``, ``season``, ``growth``, ``water``, ``drought``,
and ``report`` (zero legacy imports, zero v1.x shims per ``ADR-0004``).

Production :class:`Weather` exposes no ``simulated`` argument; isolated
offline simulation lives exclusively in :mod:`kadi.weather.simulation`
(``CR-0006`` / ``DC-WE-04``, ``QU-4-B``).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, date, datetime, timedelta, timezone
from typing import TYPE_CHECKING

import pandas as pd

from kadi._types import DateInput, ProvenanceEntry
from kadi.errors import DataError, SourceUnavailableError, ValidationError
from kadi.weather.drought import (
    DroughtMethod,
    DroughtResult,
    RainProbResult,
    _validate_forecast_weights,
    hurst_exponent,
    markov_transitions,
)
from kadi.weather.drought import rain_probability as _compute_rain_probability
from kadi.weather.drought import spi as _compute_spi
from kadi.weather.growth import (
    GDDResult,
    _resolve_crop_params,
    _validate_t_upper,
)
from kadi.weather.growth import growing_degree_days as _compute_gdd
from kadi.weather.location import Location
from kadi.weather.providers import (
    DEFAULT_FORECAST_TTL_S,
    DEFAULT_HISTORY_TTL_S,
    MAX_FORECAST_DAYS,
    MIN_FORECAST_DAYS,
    ForecastProvider,
    OpenMeteoProvider,
    SoilClass,
    SoilProvider,
    WeatherProvider,
    WeatherSourceName,
    fetch_merged_history,
)
from kadi.weather.report import (
    LocalityReport,
    _deduplicate_provenance,
    _validate_crops,
)
from kadi.weather.report import locality_report as _build_locality_report
from kadi.weather.season import CessationResult, OnsetResult
from kadi.weather.season import cessation as _compute_cessation
from kadi.weather.season import onset as _compute_onset
from kadi.weather.series import WeatherSeries, build_daily_series
from kadi.weather.water import (
    CropStage,
    SoilParameters,
    WaterBalanceReport,
    WaterBalanceResult,
    _extract_contiguous_prior_precip,
    _parse_date_input,
    _resolve_soil,
    _validate_crop_sequence,
    _validate_depletion_fraction,
    _validate_finite_float,
    _validate_prior_precip_mm,
    crop_coefficient,
)
from kadi.weather.water import water_balance as _compute_water_balance
from kadi.weather.water import water_balance_report as _compute_water_balance_report

if TYPE_CHECKING:
    from kadi._http import HttpClient
    from kadi.cache import CacheStore
    from kadi.config import Settings

__all__ = ["Weather"]

_DEFAULT_SOURCE: WeatherSourceName = "open-meteo"
_VALID_SOURCES: tuple[WeatherSourceName, ...] = ("open-meteo", "chirps", "merged")
_VALID_DROUGHT_METHODS: tuple[DroughtMethod, ...] = ("spi", "markov", "hurst")
_BENIN_TZ = timezone(timedelta(hours=1))
_DEFAULT_HISTORY_YEARS = 30
_MIN_RAIN_PROB_DAYS = 1
_MAX_RAIN_PROB_DAYS = 7
_MIN_SPI_WINDOW_MONTHS = 1
_MAX_SPI_WINDOW_MONTHS = 24


def _validate_positive_float(value: float, *, argument: str) -> float:
    """Validate that ``value`` is a finite strictly positive float."""
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
        or float(value) <= 0.0
    ):
        raise ValidationError(
            f"{argument} must be a finite positive number, got {value!r}",
            argument=argument,
        )
    return float(value)


def _validate_int_range(
    value: int,
    *,
    minimum: int,
    maximum: int | None,
    argument: str,
) -> int:
    """Validate strict integer bounds (rejecting booleans)."""
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        bound_msg = (
            f"between {minimum} and {maximum}"
            if maximum is not None
            else f">= {minimum}"
        )
        raise ValidationError(
            f"{argument} must be an integer {bound_msg}, got {value!r}",
            argument=argument,
        )
    if maximum is not None and value > maximum:
        raise ValidationError(
            f"{argument} must be an integer between {minimum} and {maximum}, "
            f"got {value!r}",
            argument=argument,
        )
    return value


def _slice_weather_series(
    series: WeatherSeries,
    *,
    start_date: date,
    end_date: date,
) -> WeatherSeries:
    """Slice a cached :class:`WeatherSeries` onto ``[start_date, end_date]``."""
    if series.start_date == start_date and series.end_date == end_date:
        return series
    frame = series.to_dataframe()
    mask = (frame.index >= pd.Timestamp(start_date)) & (
        frame.index <= pd.Timestamp(end_date)
    )
    sliced = frame.loc[mask].copy(deep=True)
    unpublished = tuple(
        d for d in series.unpublished_dates if start_date <= d <= end_date
    )
    return build_daily_series(
        sliced,
        series.location,
        start=start_date,
        end=end_date,
        source=series.source,
        provenance=series.input_provenance,
        simulated=series.simulated,
        unpublished_dates=unpublished,
    )


def _default_window_start(end_date: date, years: int) -> date:
    """Compute start date guaranteeing ``years`` complete calendar years up to ``end_date``."""
    is_year_end = end_date.month == 12 and end_date.day == 31
    start_year = end_date.year - years + (1 if is_year_end else 0)
    return date(max(1, start_year), 1, 1)


class Weather:
    """Agroclimatic weather facade for a validated Benin locality.

    Constructing :class:`Weather` validates ``(lat, lon)`` against the Benin
    national ADM0 boundary via :class:`Location` and stores injected
    dependencies without performing any filesystem, SQLite, environment, or
    network I/O (``FR-WE-70``, ``CC-07``). No simulation flag is exposed on
    the production constructor (``CR-0006`` / ``QU-4-B``); use
    :func:`kadi.weather.simulation.simulated_weather` for offline workshops and
    demonstrations.

    Example:
        >>> from kadi.weather import Weather
        >>> w = Weather(lat=9.3372, lon=2.6303, name="Parakou")
        >>> (w.location.zone, w.location.regime, w.default_source)
        ('north', 'unimodal', 'open-meteo')
    """

    def __init__(
        self,
        lat: float,
        lon: float,
        name: str | None = None,
        *,
        settings: Settings | None = None,
        cache: CacheStore | None = None,
        http_client: HttpClient | None = None,
        history_provider: WeatherProvider | None = None,
        forecast_provider: ForecastProvider | None = None,
        soil_provider: SoilProvider | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        """Initialize the weather facade without any I/O side effects.

        Args:
            lat: Locality latitude in WGS84 decimal degrees.
            lon: Locality longitude in WGS84 decimal degrees.
            name: Optional human-readable locality label.
            settings: Optional immutable :class:`kadi.config.Settings` instance.
                When ``None``, settings are resolved lazily on the first
                operational call that requires them.
            cache: Optional :class:`kadi.cache.CacheStore` instance.
            http_client: Optional :class:`kadi._http.HttpClient` instance.
            history_provider: Optional historical weather provider.
            forecast_provider: Optional short-term forecast provider.
            soil_provider: Optional soil classification provider.
            clock: Optional UTC clock callable for deterministic TTL handling.
        """
        self._location = Location(lat=lat, lon=lon, name=name)
        self._settings: Settings | None = settings
        self._cache: CacheStore | None = cache
        self._http_client: HttpClient | None = http_client
        self._history_provider: WeatherProvider | None = history_provider
        self._forecast_provider: ForecastProvider | None = forecast_provider
        self._chirps_provider: WeatherProvider | None = None
        self._soil_provider: SoilProvider | None = soil_provider
        self._clock: Callable[[], datetime] | None = clock
        self._default_source: WeatherSourceName = _DEFAULT_SOURCE
        self._history_cache: dict[
            tuple[WeatherSourceName, date, date, bool], WeatherSeries
        ] = {}
        self._detected_soil: tuple[SoilClass, ProvenanceEntry] | None = None

    @property
    def location(self) -> Location:
        """Return the validated immutable locality for this weather facade."""
        return self._location

    @property
    def cache(self) -> CacheStore | None:
        """Return the injected cache store without triggering initialization."""
        return self._cache

    @property
    def default_source(self) -> WeatherSourceName:
        """Return the default weather data source (``"open-meteo"``, ADR-0010)."""
        return self._default_source

    def _resolve_settings(self) -> Settings:
        """Return injected settings or load defaults lazily on operational use."""
        if self._settings is None:
            from kadi.config import load as load_settings

            self._settings = load_settings()
        return self._settings

    def _resolve_cache(self) -> CacheStore:
        """Return injected cache store or instantiate one lazily on operational use."""
        if self._cache is None:
            from kadi.cache import CacheStore

            self._cache = CacheStore(
                self._resolve_settings().cache_db_path,
                clock=self._clock,
            )
        return self._cache

    def _resolve_http_client(self) -> HttpClient:
        """Return injected HTTP client or instantiate one lazily on operational use."""
        if self._http_client is None:
            from kadi._http import HttpClient

            self._http_client = HttpClient(self._resolve_settings())
        return self._http_client

    def _resolve_history_provider(self) -> WeatherProvider:
        """Return injected historical provider or lazily build ``OpenMeteoProvider``."""
        if self._history_provider is None:
            self._history_provider = OpenMeteoProvider(
                http_client=self._resolve_http_client(),
                cache=self._resolve_cache(),
                settings=self._resolve_settings(),
                clock=self._clock,
            )
        return self._history_provider

    def _resolve_forecast_provider(self) -> ForecastProvider:
        """Return injected forecast provider or lazily build ``OpenMeteoProvider``."""
        if self._forecast_provider is None:
            if isinstance(self._history_provider, ForecastProvider):
                self._forecast_provider = self._history_provider
            else:
                self._forecast_provider = OpenMeteoProvider(
                    http_client=self._resolve_http_client(),
                    cache=self._resolve_cache(),
                    settings=self._resolve_settings(),
                    clock=self._clock,
                )
        return self._forecast_provider

    def _resolve_chirps_provider(self) -> WeatherProvider:
        """Lazily build ``ChirpsProvider`` on explicit CHIRPS/merged requests only."""
        if self._chirps_provider is None:
            from kadi.weather.providers import ChirpsProvider

            self._chirps_provider = ChirpsProvider(
                http_client=self._resolve_http_client(),
                cache=self._resolve_cache(),
                settings=self._resolve_settings(),
                clock=self._clock,
            )
        return self._chirps_provider

    def _resolve_soil_provider(self) -> SoilProvider:
        """Return injected soil provider or lazily build ``SoilGridsProvider``."""
        if self._soil_provider is None:
            from kadi.weather.providers import SoilGridsProvider

            self._soil_provider = SoilGridsProvider(
                http_client=self._resolve_http_client(),
                cache=self._resolve_cache(),
                settings=self._resolve_settings(),
                clock=self._clock,
            )
        return self._soil_provider

    def _validate_source(self, source: WeatherSourceName) -> WeatherSourceName:
        """Validate that ``source`` is an accepted ``WeatherSourceName``."""
        if not isinstance(source, str) or source not in _VALID_SOURCES:
            accepted = ", ".join(_VALID_SOURCES)
            raise ValidationError(
                f"Unsupported weather source {source!r}. Accepted sources: {accepted}.",
                argument="source",
            )
        return source

    def _current_benin_date(self) -> date:
        """Return the current civil date in Benin (``Africa/Porto-Novo``, UTC+1)."""
        now = self._clock() if self._clock is not None else datetime.now(UTC)
        if now.tzinfo is None:
            now = now.replace(tzinfo=UTC)
        return now.astimezone(_BENIN_TZ).date()

    def _resolve_water_date_range(
        self,
        start: DateInput | None,
        end: DateInput | None,
    ) -> tuple[date, date]:
        """Resolve inclusive ``(start_date, end_date)`` for water balance queries."""
        end_date = (
            self._current_benin_date() - timedelta(days=1)
            if end is None
            else _parse_date_input(end, argument="end")
        )
        start_date = (
            end_date - timedelta(days=364)
            if start is None
            else _parse_date_input(start, argument="start")
        )
        if start_date > end_date:
            raise ValidationError(
                f"start ({start_date}) must be <= end ({end_date}).",
                argument="start",
            )
        return start_date, end_date

    def _lookup_cached_history(
        self,
        source: WeatherSourceName,
        start_date: date,
        end_date: date,
        *,
        include_penman_vars: bool,
    ) -> WeatherSeries | None:
        """Return an in-memory cached series covering ``[start_date, end_date]``."""
        exact = self._history_cache.get(
            (source, start_date, end_date, include_penman_vars)
        )
        if exact is not None:
            return exact
        if not include_penman_vars:
            superset = self._history_cache.get((source, start_date, end_date, True))
            if superset is not None:
                return superset
        for (c_source, c_start, c_end, c_penman), series in self._history_cache.items():
            if (
                c_source == source
                and c_start <= start_date
                and c_end >= end_date
                and (not include_penman_vars or c_penman)
            ):
                return series
        return None

    def _lookup_any_cached_history(
        self,
        source: WeatherSourceName,
        *,
        target_year: int | None = None,
    ) -> WeatherSeries | None:
        """Return widest cached session series for ``source`` (optionally covering ``target_year``)."""
        candidates: list[WeatherSeries] = []
        for (
            c_source,
            c_start,
            c_end,
            _c_penman,
        ), series in self._history_cache.items():
            if c_source != source:
                continue
            if target_year is not None and not (
                c_start.year <= target_year <= c_end.year
            ):
                continue
            candidates.append(series)
        if not candidates:
            return None
        return max(
            candidates,
            key=lambda s: ((s.end_date - s.start_date).days, s.end_date),
        )

    def _fetch_provider_history(
        self,
        *,
        start_date: date,
        end_date: date,
        source: WeatherSourceName,
        include_penman_vars: bool,
        ttl_s: float,
    ) -> WeatherSeries:
        """Dispatch historical retrieval to the configured provider for ``source``."""
        if source == "open-meteo":
            provider = self._resolve_history_provider()
            if include_penman_vars and isinstance(provider, OpenMeteoProvider):
                return provider.fetch_history(
                    self._location,
                    start=start_date,
                    end=end_date,
                    ttl_s=ttl_s,
                    include_penman_vars=True,
                )
            return provider.fetch_history(
                self._location,
                start=start_date,
                end=end_date,
                ttl_s=ttl_s,
            )
        if source == "chirps":
            return self._resolve_chirps_provider().fetch_history(
                self._location,
                start=start_date,
                end=end_date,
                ttl_s=ttl_s,
            )
        return fetch_merged_history(
            self._location,
            start=start_date,
            end=end_date,
            primary_provider=self._resolve_chirps_provider(),
            secondary_provider=self._resolve_history_provider(),
            ttl_s=ttl_s,
        )

    def _get_v2_history(
        self,
        *,
        start_date: date,
        end_date: date,
        source: WeatherSourceName,
        include_penman_vars: bool,
        ttl_s: float = DEFAULT_HISTORY_TTL_S,
    ) -> WeatherSeries:
        """Fetch or reuse an in-memory v2 :class:`WeatherSeries` (``FR-WE-72``)."""
        cached = self._lookup_cached_history(
            source,
            start_date,
            end_date,
            include_penman_vars=include_penman_vars,
        )
        if cached is not None:
            return cached

        series = self._fetch_provider_history(
            start_date=start_date,
            end_date=end_date,
            source=source,
            include_penman_vars=include_penman_vars,
            ttl_s=ttl_s,
        )
        self._history_cache[(source, start_date, end_date, include_penman_vars)] = (
            series
        )
        return series

    def _get_default_history(
        self,
        *,
        source: WeatherSourceName,
        target_year: int | None = None,
    ) -> WeatherSeries:
        """Reuse loaded session history or fetch a 30-year climatological window."""
        cached = self._lookup_any_cached_history(source, target_year=target_year)
        if cached is not None:
            return cached

        yesterday = self._current_benin_date() - timedelta(days=1)
        if target_year is None:
            end_date = yesterday
        else:
            year_end = date(target_year, 12, 31)
            end_date = (
                min(year_end, yesterday) if target_year <= yesterday.year else year_end
            )
        start_date = _default_window_start(end_date, _DEFAULT_HISTORY_YEARS)
        return self._get_v2_history(
            start_date=start_date,
            end_date=end_date,
            source=source,
            include_penman_vars=False,
        )

    def _resolve_soil_for_water(
        self,
        soil: SoilClass | SoilParameters | None,
    ) -> tuple[SoilParameters, tuple[ProvenanceEntry, ...]]:
        """Resolve explicit soil parameters or lazily detect soil without overwriting cache."""
        if soil is not None:
            return _resolve_soil(soil), ()
        if self._detected_soil is None:
            self._detected_soil = self._resolve_soil_provider().fetch_soil_class(
                self._location
            )
        detected_class, soil_prov = self._detected_soil
        return _resolve_soil(detected_class), (soil_prov,)

    def forecast(
        self,
        days: int = 7,
        *,
        ttl_s: float = DEFAULT_FORECAST_TTL_S,
    ) -> WeatherSeries:
        """Fetch short-term daily weather forecasts as an immutable :class:`WeatherSeries`.

        Args:
            days: Forecast horizon in days, strictly within ``[1, 16]``
                (``FR-WE-11``). Defaults to ``7``.
            ttl_s: Cache time-to-live in seconds (default 24 hours).

        Returns:
            Immutable :class:`WeatherSeries` with canonical daily columns and
            UTC provenance.

        Raises:
            ValidationError: If ``days`` is outside ``[1, 16]`` or ``ttl_s`` is
                invalid.
            SourceUnavailableError: If the forecast provider fails or returns a
                malformed response (``CC-01``, ``FR-WE-16``).
        """
        horizon = _validate_int_range(
            days,
            minimum=MIN_FORECAST_DAYS,
            maximum=MAX_FORECAST_DAYS,
            argument="days",
        )
        validated_ttl = _validate_positive_float(ttl_s, argument="ttl_s")
        return self._resolve_forecast_provider().fetch_forecast(
            self._location,
            days=horizon,
            ttl_s=validated_ttl,
        )

    def history(
        self,
        *,
        start: DateInput | None = None,
        end: DateInput | None = None,
        years: int = _DEFAULT_HISTORY_YEARS,
        source: WeatherSourceName = "open-meteo",
        ttl_s: float = DEFAULT_HISTORY_TTL_S,
    ) -> WeatherSeries:
        """Fetch or reuse daily historical weather data for this locality (``FR-WE-72``).

        Args:
            start: Optional inclusive start date. Defaults to a window covering
                ``years`` complete calendar years ending at ``end``.
            end: Optional inclusive end date. Defaults to yesterday in Benin
                local time (``Africa/Porto-Novo``).
            years: Number of complete calendar years when ``start is None``.
                Defaults to ``30``.
            source: Historical weather source (``"open-meteo"``, ``"chirps"``,
                or ``"merged"``). Defaults to ``"open-meteo"``.
            ttl_s: Cache time-to-live in seconds (default 365 days).

        Returns:
            Immutable :class:`WeatherSeries` covering ``[start, end]`` inclusive.

        Raises:
            ValidationError: If ``source``, ``years``, ``ttl_s``, or date
                bounds are invalid.
            ConfigurationError: If ``source`` requires the missing ``geo`` extra.
            SourceUnavailableError: If the underlying weather source fails.
        """
        validated_source = self._validate_source(source)
        validated_years = _validate_int_range(
            years, minimum=1, maximum=None, argument="years"
        )
        validated_ttl = _validate_positive_float(ttl_s, argument="ttl_s")

        end_date = (
            self._current_benin_date() - timedelta(days=1)
            if end is None
            else _parse_date_input(end, argument="end")
        )
        start_date = (
            _default_window_start(end_date, validated_years)
            if start is None
            else _parse_date_input(start, argument="start")
        )
        if start_date > end_date:
            raise ValidationError(
                f"start ({start_date.isoformat()}) must be <= end ({end_date.isoformat()}).",
                argument="start",
            )

        series = self._get_v2_history(
            start_date=start_date,
            end_date=end_date,
            source=validated_source,
            include_penman_vars=False,
            ttl_s=validated_ttl,
        )
        return _slice_weather_series(series, start_date=start_date, end_date=end_date)

    def onset(
        self,
        *,
        year: int | None = None,
        source: WeatherSourceName = "open-meteo",
    ) -> OnsetResult:
        """Detect seasonal rainy-season onset for this locality (``FR-WE-30``..``36``).

        Reuses already-loaded session history without extra provider calls
        (``FR-WE-72``).

        Args:
            year: Optional target calendar year (defaults to the latest year
                present in the session history).
            source: Historical weather source (``"open-meteo"``, ``"chirps"``,
                or ``"merged"``).

        Returns:
            Immutable :class:`OnsetResult` with algorithm, zone, regime,
            climatological reliability, and provenance.
        """
        validated_source = self._validate_source(source)
        target_year = (
            None
            if year is None
            else _validate_int_range(year, minimum=1, maximum=9999, argument="year")
        )
        series = self._get_default_history(
            source=validated_source, target_year=target_year
        )
        frame = series.to_dataframe()
        return _compute_onset(
            frame["precip_mm"],
            self._location,
            year=target_year,
            provenance=series.input_provenance,
            simulated=series.simulated,
        )

    def cessation(
        self,
        *,
        year: int | None = None,
        source: WeatherSourceName = "open-meteo",
    ) -> CessationResult:
        """Detect seasonal rainy-season cessation for this locality (``FR-WE-34``..``36``).

        Reuses already-loaded session history without extra provider calls
        (``FR-WE-72``).

        Args:
            year: Optional target calendar year (defaults to the latest year
                present in the session history).
            source: Historical weather source (``"open-meteo"``, ``"chirps"``,
                or ``"merged"``).

        Returns:
            Immutable :class:`CessationResult` enforcing ``cessation >= onset``.
        """
        validated_source = self._validate_source(source)
        target_year = (
            None
            if year is None
            else _validate_int_range(year, minimum=1, maximum=9999, argument="year")
        )
        series = self._get_default_history(
            source=validated_source, target_year=target_year
        )
        frame = series.to_dataframe()
        return _compute_cessation(
            frame["precip_mm"],
            self._location,
            year=target_year,
            provenance=series.input_provenance,
            simulated=series.simulated,
        )

    def growing_degree_days(
        self,
        crop: str,
        *,
        start: DateInput,
        end: DateInput,
        t_upper: float | None = None,
        source: WeatherSourceName = "open-meteo",
    ) -> GDDResult:
        """Compute cumulative growing degree days (GDD) for a crop (``FR-WE-40``..``44``).

        Reuses in-memory session history covering ``[start, end]`` whenever
        available (``FR-WE-72``).

        Args:
            crop: Canonical English crop name from :data:`kadi.weather.CROP_PARAMS`.
            start: Inclusive start date (for example sowing date).
            end: Inclusive end date.
            t_upper: Optional upper temperature threshold in degrees Celsius.
            source: Historical weather source (``"open-meteo"``, ``"chirps"``,
                or ``"merged"``).

        Returns:
            Immutable :class:`GDDResult` with accumulated degree-days, cycle
            completion percentage, growth stage, and provenance.
        """
        validated_source = self._validate_source(source)
        params = _resolve_crop_params(crop)
        start_date = _parse_date_input(start, argument="start")
        end_date = _parse_date_input(end, argument="end")
        if start_date > end_date:
            raise ValidationError(
                f"start ({start_date.isoformat()}) must be <= end ({end_date.isoformat()}).",
                argument="start",
            )
        _ = _validate_t_upper(
            t_upper if t_upper is not None else params.t_upper_c,
            t_base_c=params.t_base_c,
        )

        series = self._get_v2_history(
            start_date=start_date,
            end_date=end_date,
            source=validated_source,
            include_penman_vars=False,
        )
        frame = series.to_dataframe()
        return _compute_gdd(
            frame["temp_min_c"],
            frame["temp_max_c"],
            crop,
            start=start_date,
            end=end_date,
            t_upper=t_upper,
            provenance=series.input_provenance,
            simulated=series.simulated,
        )

    def drought(
        self,
        *,
        method: DroughtMethod = "spi",
        window_months: int = 3,
        min_mm: float = 1.0,
        source: WeatherSourceName = "open-meteo",
    ) -> DroughtResult:
        """Compute a historical meteorological drought diagnostic (``FR-WE-60``..``65``).

        Never invokes the forecast provider; reuses in-memory historical
        series whenever available (``FR-WE-72``).

        Args:
            method: Diagnostic method: ``"spi"``, ``"markov"``, or ``"hurst"``.
            window_months: SPI aggregation timescale in months (``1..24``).
            min_mm: Wet-day precipitation threshold (``mm``) for ``"markov"``.
            source: Historical weather source (``"open-meteo"``, ``"chirps"``,
                or ``"merged"``).

        Returns:
            Immutable :class:`DroughtResult` with the requested component populated.

        Raises:
            ValidationError: If ``method``, ``window_months``, ``min_mm``, or
                ``source`` is invalid.
            DataError: If historical data is insufficient for the chosen metric.
        """
        validated_source = self._validate_source(source)
        if not isinstance(method, str) or method not in _VALID_DROUGHT_METHODS:
            accepted = ", ".join(_VALID_DROUGHT_METHODS)
            raise ValidationError(
                f"Unsupported drought method {method!r}. Accepted methods: {accepted}.",
                argument="method",
            )
        win = _validate_int_range(
            window_months,
            minimum=_MIN_SPI_WINDOW_MONTHS,
            maximum=_MAX_SPI_WINDOW_MONTHS,
            argument="window_months",
        )
        threshold = _validate_positive_float(min_mm, argument="min_mm")

        series = self._get_default_history(source=validated_source)
        precip = series.to_dataframe()["precip_mm"]

        if method == "spi":
            spi_res = _compute_spi(
                precip,
                window_months=win,
                provenance=series.input_provenance,
                simulated=series.simulated,
            )
            return DroughtResult(
                method="spi",
                spi=spi_res,
                markov=None,
                hurst=None,
                simulated=spi_res.simulated,
                input_provenance=spi_res.input_provenance,
            )
        if method == "markov":
            mk_res = markov_transitions(
                precip,
                min_mm=threshold,
                provenance=series.input_provenance,
                simulated=series.simulated,
            )
            return DroughtResult(
                method="markov",
                spi=None,
                markov=mk_res,
                hurst=None,
                simulated=mk_res.simulated,
                input_provenance=mk_res.input_provenance,
            )
        hurst_res = hurst_exponent(
            precip,
            provenance=series.input_provenance,
            simulated=series.simulated,
        )
        return DroughtResult(
            method="hurst",
            spi=None,
            markov=None,
            hurst=hurst_res,
            simulated=hurst_res.simulated,
            input_provenance=hurst_res.input_provenance,
        )

    def rain_probability(
        self,
        days: int = 1,
        *,
        min_mm: float = 1.0,
        forecast_weights: Mapping[int, float] | None = None,
        source: WeatherSourceName = "open-meteo",
    ) -> RainProbResult:
        """Compute experimental ``J+1..J+days`` rain-risk scores (``DE-6-A``, ``FR-MA-39``).

        Satisfies the :class:`kadi._types.RainForecast` protocol structurally
        (``isinstance(weather, RainForecast) is True``) without importing
        ``kadi.market``. Validates strictly its four exposed parameters and
        always returns ``event_aligned=False``, ``experimental=True``, and
        ``calibrated=False``.

        Args:
            days: Number of future horizons ``J+1..J+days`` (``1..7``).
            min_mm: Positive daily precipitation threshold (``mm``) for Markov
                wet-day states. Defaults to ``1.0``.
            forecast_weights: Optional per-horizon weights in ``[0.0, 1.0]``
                covering ``1..days``.
            source: Historical weather source (``"open-meteo"``, ``"chirps"``,
                or ``"merged"``) used to fit Markov transitions.

        Returns:
            Immutable :class:`RainProbResult` subclassing
            :class:`kadi._types.RainProbabilityResult`.
        """
        n_days = _validate_int_range(
            days,
            minimum=_MIN_RAIN_PROB_DAYS,
            maximum=_MAX_RAIN_PROB_DAYS,
            argument="days",
        )
        threshold = _validate_positive_float(min_mm, argument="min_mm")
        validated_weights = _validate_forecast_weights(forecast_weights, days=n_days)
        validated_source = self._validate_source(source)

        # Fetch J+0..J+days (n_days + 1 calendar days) so J+1..J+days are covered.
        fc_series = self.forecast(days=n_days + 1)
        hist_series = self._get_default_history(source=validated_source)

        combined_prov = _deduplicate_provenance(
            hist_series.input_provenance, fc_series.input_provenance
        )
        combined_sim = hist_series.simulated or fc_series.simulated
        issued_at = (
            fc_series.input_provenance[0].fetched_at_utc
            if fc_series.input_provenance
            else None
        )
        return _compute_rain_probability(
            fc_series.to_dataframe(),
            hist_series.to_dataframe()["precip_mm"],
            days=n_days,
            min_mm=threshold,
            event_aligned=False,
            forecast_weights=validated_weights,
            issue_date=fc_series.start_date,
            issued_at_utc=issued_at,
            provenance=combined_prov,
            simulated=combined_sim,
        )

    def water_balance(
        self,
        *,
        crop: str,
        soil: SoilClass | SoilParameters | None = None,
        start: DateInput | None = None,
        end: DateInput | None = None,
        stage: CropStage = "mid",
        elevation_m: float | None = None,
        initial_deficit_mm: float = 0.0,
        stress_threshold: float = 0.5,
        depletion_fraction: float | None = None,
        prior_precip_mm: Sequence[float] | None = None,
        source: WeatherSourceName = "open-meteo",
    ) -> WaterBalanceResult:
        """Compute the daily FAO-56 Chapter 8 root-zone water balance for this locality.

        Reuses cached in-memory historical series for the requested source and
        date range (``FR-WE-72``). Calls :class:`SoilGridsProvider` lazily only
        when ``soil is None``, and never overwrites the detected soil when an
        explicit ``soil`` is passed.

        Applies FAO-56 Chapter 8 (``RAW``, post-infiltration realized ``Ks``,
        ``ETa == Ks * ETc``, ``unmet_etc_mm``, ``deep_percolation_mm``,
        ``stress_index = 1 - Ks``, and exact daily mass closure; ``CR-0004`` /
        ``DC-WE-06``). Missing daily precipitation or weather observations
        raise :class:`DataError` identifying affected ISO dates before any
        reservoir update (``FR-WE-58``).

        Args:
            crop: Canonical English crop name from :data:`kadi.weather.CROP_KC`.
            soil: Canonical English soil class name, explicit
                :class:`SoilParameters`, or ``None`` to detect via SoilGrids.
            start: Inclusive start date (defaults to 365-day window ending at ``end``).
            end: Inclusive end date (defaults to yesterday in Benin local time).
            stage: FAO-56 crop stage (``"initial"``, ``"mid"``, or ``"end"``).
            elevation_m: Optional station elevation in meters; when set, uses
                FAO-56 Penman-Monteith ``ET0`` instead of Hargreaves-Samani.
            initial_deficit_mm: Starting soil water depletion in ``[0.0, taw_mm]``.
                Defaults to ``0.0`` (field capacity, ``reserve_mm = taw_mm``).
            stress_threshold: Stress index threshold in ``[0.0, 1.0]``.
            depletion_fraction: Optional override for the baseline FAO-56 Table
                22 depletion fraction strictly within ``(0.0, 1.0)``.
            prior_precip_mm: Optional sequence of up to 5 chronological daily
                precipitation totals (``>= 0.0 mm``) immediately preceding
                ``start`` for SCS-CN 5-day AMC seeding.
            source: Historical weather source (``"open-meteo"``, ``"chirps"``,
                or ``"merged"``).

        Returns:
            WaterBalanceResult: Immutable water balance result with provenance
                and deep-copy daily table access via ``.to_dataframe()``.
        """
        validated_source = self._validate_source(source)
        _ = crop_coefficient(crop, stage)
        _ = _validate_finite_float(
            stress_threshold,
            argument="stress_threshold",
            min_value=0.0,
            max_value=1.0,
        )
        if depletion_fraction is not None:
            _ = _validate_depletion_fraction(depletion_fraction)
        explicit_prior = (
            None
            if prior_precip_mm is None
            else _validate_prior_precip_mm(prior_precip_mm)
        )
        if elevation_m is not None:
            _ = _validate_finite_float(
                elevation_m,
                argument="elevation_m",
                min_value=-500.0,
                max_value=9000.0,
            )
        start_date, end_date = self._resolve_water_date_range(start, end)
        soil_params, soil_prov = self._resolve_soil_for_water(soil)
        _ = _validate_finite_float(
            initial_deficit_mm,
            argument="initial_deficit_mm",
            min_value=0.0,
            max_value=soil_params.taw_mm,
        )

        series = self._get_v2_history(
            start_date=start_date,
            end_date=end_date,
            source=validated_source,
            include_penman_vars=elevation_m is not None,
        )
        frame = series.to_dataframe()
        effective_prior = (
            _extract_contiguous_prior_precip(frame, start_date=start_date)
            if explicit_prior is None
            else explicit_prior
        )
        sliced = frame.loc[
            (frame.index >= pd.Timestamp(start_date))
            & (frame.index <= pd.Timestamp(end_date))
        ]
        combined_prov = _deduplicate_provenance(series.input_provenance, soil_prov)
        combined_sim = series.simulated or any(p.simulated for p in soil_prov)
        return _compute_water_balance(
            sliced,
            self._location,
            crop=crop,
            soil=soil_params,
            stage=stage,
            elevation_m=elevation_m,
            initial_deficit_mm=initial_deficit_mm,
            stress_threshold=stress_threshold,
            depletion_fraction=depletion_fraction,
            prior_precip_mm=effective_prior,
            provenance=combined_prov,
            simulated=combined_sim,
        )

    def water_balance_report(
        self,
        *,
        crops: Sequence[str],
        soil: SoilClass | SoilParameters | None = None,
        start: DateInput,
        end: DateInput,
        stage: CropStage = "mid",
        elevation_m: float | None = None,
        initial_deficit_mm: float = 0.0,
        stress_threshold: float = 0.5,
        depletion_fraction: float | None = None,
        prior_precip_mm: Sequence[float] | None = None,
        source: WeatherSourceName = "open-meteo",
    ) -> WaterBalanceReport:
        """Compute a multi-crop FAO-56 Chapter 8 water balance report (``FR-X-02``).

        Fetches historical weather at most once across all requested crops
        (``FR-WE-72``) and calls :class:`SoilGridsProvider` only if ``soil is None``.

        Args:
            crops: Non-empty sequence of unique canonical English crop names.
            soil: Canonical English soil class name, explicit
                :class:`SoilParameters`, or ``None`` to detect via SoilGrids.
            start: Inclusive start date of the reporting period.
            end: Inclusive end date of the reporting period.
            stage: FAO-56 crop stage (``"initial"``, ``"mid"``, or ``"end"``).
            elevation_m: Optional station elevation in meters for Penman-Monteith.
            initial_deficit_mm: Starting soil water depletion in ``[0.0, taw_mm]``.
                Defaults to ``0.0`` (field capacity, ``reserve_mm = taw_mm``).
            stress_threshold: Stress index threshold in ``[0.0, 1.0]``.
            depletion_fraction: Optional override for the baseline FAO-56 Table
                22 depletion fraction strictly within ``(0.0, 1.0)``.
            prior_precip_mm: Optional sequence of up to 5 chronological daily
                precipitation totals (``>= 0.0 mm``) immediately preceding
                ``start`` for SCS-CN 5-day AMC seeding.
            source: Historical weather source (``"open-meteo"``, ``"chirps"``,
                or ``"merged"``).

        Returns:
            WaterBalanceReport: Immutable multi-crop report with stress days and
                per-crop :class:`WaterBalanceResult` mappings.
        """
        validated_source = self._validate_source(source)
        _ = _validate_crop_sequence(crops, stage)
        _ = _validate_finite_float(
            stress_threshold,
            argument="stress_threshold",
            min_value=0.0,
            max_value=1.0,
        )
        if depletion_fraction is not None:
            _ = _validate_depletion_fraction(depletion_fraction)
        explicit_prior = (
            None
            if prior_precip_mm is None
            else _validate_prior_precip_mm(prior_precip_mm)
        )
        if elevation_m is not None:
            _ = _validate_finite_float(
                elevation_m,
                argument="elevation_m",
                min_value=-500.0,
                max_value=9000.0,
            )
        start_date = _parse_date_input(start, argument="start")
        end_date = _parse_date_input(end, argument="end")
        if start_date > end_date:
            raise ValidationError(
                f"start ({start_date}) must be <= end ({end_date}).",
                argument="start",
            )
        soil_params, soil_prov = self._resolve_soil_for_water(soil)
        _ = _validate_finite_float(
            initial_deficit_mm,
            argument="initial_deficit_mm",
            min_value=0.0,
            max_value=soil_params.taw_mm,
        )

        series = self._get_v2_history(
            start_date=start_date,
            end_date=end_date,
            source=validated_source,
            include_penman_vars=elevation_m is not None,
        )
        combined_prov = _deduplicate_provenance(series.input_provenance, soil_prov)
        combined_sim = series.simulated or any(p.simulated for p in soil_prov)
        return _compute_water_balance_report(
            series.to_dataframe(),
            self._location,
            crops=crops,
            soil=soil_params,
            start=start_date,
            end=end_date,
            stage=stage,
            elevation_m=elevation_m,
            initial_deficit_mm=initial_deficit_mm,
            stress_threshold=stress_threshold,
            depletion_fraction=depletion_fraction,
            prior_precip_mm=explicit_prior,
            provenance=combined_prov,
            simulated=combined_sim,
        )

    def locality_report(
        self,
        *,
        crops: Sequence[str] = ("maize",),
        sowing_date: DateInput | None = None,
        reference_date: DateInput | None = None,
        spi_window_months: int = 3,
        forecast_days: int = 7,
        source: WeatherSourceName = "open-meteo",
    ) -> LocalityReport:
        """Build an aggregated agroclimatic :class:`LocalityReport` (``UC-6``, ``FR-X-01``).

        Reuses already-loaded session history (``FR-WE-72``). If the forecast
        provider fails while historical data is available, ``rain_probability``
        is set to ``None`` and explicitly recorded in
        ``report.unavailable_indicators`` without silent fallback numbers
        (``UC-E6-a``, ``CC-01``).

        Args:
            crops: Non-empty sequence of unique canonical English crop names.
            sowing_date: Optional sowing date for GDD calculation (defaults to
                detected ``onset_1`` when omitted).
            reference_date: Optional evaluation date for GDD and target season
                year (defaults to the end of the session history).
            spi_window_months: SPI timescale in months (``1..24``, default ``3``).
            forecast_days: Rain-probability horizon in days (``1..7``, default ``7``).
            source: Historical weather source (``"open-meteo"``, ``"chirps"``,
                or ``"merged"``).

        Returns:
            Immutable :class:`LocalityReport` exportable to CSV or JSON via
            :func:`kadi.weather.export_locality_report`.
        """
        validated_source = self._validate_source(source)
        validated_crops = _validate_crops(crops)
        spi_win = _validate_int_range(
            spi_window_months,
            minimum=_MIN_SPI_WINDOW_MONTHS,
            maximum=_MAX_SPI_WINDOW_MONTHS,
            argument="spi_window_months",
        )
        fc_days = _validate_int_range(
            forecast_days,
            minimum=_MIN_RAIN_PROB_DAYS,
            maximum=_MAX_RAIN_PROB_DAYS,
            argument="forecast_days",
        )
        parsed_sowing = (
            None
            if sowing_date is None
            else _parse_date_input(sowing_date, argument="sowing_date")
        )
        parsed_ref = (
            None
            if reference_date is None
            else _parse_date_input(reference_date, argument="reference_date")
        )

        hist_series = self._get_default_history(
            source=validated_source,
            target_year=None if parsed_ref is None else parsed_ref.year,
        )

        unavailable: dict[str, str] = {}
        fc_series: WeatherSeries | None
        try:
            fc_series = self.forecast(days=fc_days + 1)
        except (SourceUnavailableError, DataError) as exc:
            fc_series = None
            unavailable["rain_probability"] = f"{type(exc).__name__}: {exc}"

        return _build_locality_report(
            self._location,
            history=hist_series,
            forecast=fc_series,
            crops=validated_crops,
            sowing_date=parsed_sowing,
            reference_date=parsed_ref,
            spi_window_months=spi_win,
            forecast_days=fc_days,
            unavailable_indicators=unavailable,
            clock=self._clock,
        )
