"""Weather facade for KadiPy 2.0.0.

Provides the :class:`Weather` entrypoint with zero-I/O initialization
(``FR-WE-70``, ``CC-07``) and explicit dependency injection for settings, cache,
HTTP client, weather/forecast/soil providers, and clock. Operational domain
methods remain transitional until their scheduled Phase 4 migration lots
(T3 to T8) and lazily load legacy components only when invoked.
"""

from __future__ import annotations

import warnings
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, timedelta, timezone
from typing import TYPE_CHECKING

from kadi._types import DateInput, ProvenanceEntry
from kadi.errors import ValidationError
from kadi.weather.location import Location
from kadi.weather.providers import (
    ForecastProvider,
    OpenMeteoProvider,
    SoilClass,
    SoilProvider,
    WeatherProvider,
    WeatherSourceName,
    fetch_merged_history,
)
from kadi.weather.series import WeatherSeries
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
    import pandas as pd

    from kadi._http import HttpClient
    from kadi.cache import CacheStore
    from kadi.config import Settings
    from kadi.weather.data import WeatherLoader
    from kadi.weather.phenology import Phenology
    from kadi.weather.risk import Risk

__all__ = ["Weather"]

_DEFAULT_SOURCE: WeatherSourceName = "open-meteo"
_VALID_SOURCES: tuple[WeatherSourceName, ...] = ("open-meteo", "chirps", "merged")
_BENIN_TZ = timezone(timedelta(hours=1))
_DEFAULT_FORECAST_DAYS = 7
_MAX_FORECAST_DAYS = 16


class Weather:
    """Agroclimatic weather facade for a validated Benin locality.

    Constructing :class:`Weather` validates ``(lat, lon)`` against the Benin
    national ADM0 boundary via :class:`Location` and stores injected
    dependencies without performing any filesystem, SQLite, environment, or
    network I/O (``FR-WE-70``, ``CC-07``). No simulation flag is exposed on
    the production constructor (``QU-4-B``).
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

        # Transitional lazy state for unmigrated Phase 4 lots (T7 to T8).
        # Never instantiated during __init__ (FR-WE-70).
        self._loader: WeatherLoader | None = None
        self.phenology: Phenology | None = None
        self.risk: Risk | None = None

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
            from kadi.weather.providers import OpenMeteoProvider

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
                from kadi.weather.providers import OpenMeteoProvider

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

    @property
    def loader(self) -> WeatherLoader:
        """Lazily initialize the legacy ``WeatherLoader`` for unmigrated methods."""
        if self._loader is None:
            from kadi.weather.data import WeatherLoader

            self._loader = WeatherLoader(self._location)
        return self._loader

    @loader.setter
    def loader(self, value: WeatherLoader) -> None:
        """Allow legacy tests to inject a transitional ``WeatherLoader``."""
        self._loader = value

    def _load_data(
        self,
        forecast: bool = False,
        historical: bool = False,
    ) -> None:
        """S'assure que les données nécessaires sont chargées en mémoire.

        Args:
            forecast (bool): Si True, charge les prévisions si absentes.
            historical (bool): Si True, charge l'historique si absent.
        """
        if forecast and self.loader.forecast is None:
            self.loader.get_forecast()

        if historical and self.loader.historical is None:
            self.loader.get_historical()

    def _ensure_data(
        self,
        require_forecast: bool = False,
        require_historical: bool = False,
    ) -> None:
        """Ancien nom de ``_load_data``. Déprécié depuis v1.2.0.

        Args:
            require_forecast (bool): Ancien nom de forecast.
            require_historical (bool): Ancien nom de historical.
        """
        warnings.warn(
            "Weather._ensure_data est obsolète et sera supprimé dans "
            "KadiPy v2.0. Utilisez Weather._load_data à la place.",
            category=DeprecationWarning,
            stacklevel=2,
        )
        self._load_data(forecast=require_forecast, historical=require_historical)

    def _init_component(self, component: str) -> None:
        """S'assure que le composant demandé est initialisé.

        Args:
            component (str): Identifiant du composant parmi 'phenology',
                'hydrology' ou 'risk'.
        """
        if component == "phenology" and self.phenology is None:
            from kadi.weather.phenology import Phenology

            self._load_data(historical=True)
            hist = self.loader.historical
            self.phenology = Phenology(
                self.location,
                hist["precipitation"],
                hist[["temperature_min", "temperature_max"]],
            )

        elif component == "risk" and self.risk is None:
            from kadi.weather.risk import Risk

            self._load_data(forecast=True, historical=True)
            self.risk = Risk(
                self.location,
                self.loader.historical["precipitation"],
                self.loader.forecast,
            )

    def _ensure_components(self, component: str) -> None:
        """Ancien nom de ``_init_component``. Déprécié depuis v1.2.0.

        Args:
            component (str): Identifiant du composant.
        """
        warnings.warn(
            "Weather._ensure_components est obsolète et sera supprimé dans "
            "KadiPy v2.0. Utilisez Weather._init_component à la place.",
            category=DeprecationWarning,
            stacklevel=2,
        )
        self._init_component(component)

    def forecast(self, days: int = None) -> dict:
        """Récupère la prévision météorologique court-terme.

        Args:
            days (int): Nombre de jours de prévision (défaut depuis CONFIG).

        Returns:
            dict: Dictionnaire des prévisions avec la localisation, les données
                brutes, la source et l'horodatage de mise à jour.
        """
        import pandas as pd

        if days is None:
            days = _DEFAULT_FORECAST_DAYS

        # Cap at the maximum horizon supported by Open-Meteo (FR-WE-11)
        if days > _MAX_FORECAST_DAYS:
            days = _MAX_FORECAST_DAYS

        df = self.loader.get_forecast(days=days)
        # Invalider le composant de risque pour relire les nouvelles prévisions
        self.risk = None

        return {
            "location": {
                "name": self.location.name,
                "lat": self.location.lat,
                "lon": self.location.lon,
            },
            "data": df.reset_index().to_dict(orient="records"),
            "source": self.loader.source,
            "last_updated": pd.Timestamp.now().isoformat(),
        }

    def historical(
        self,
        metric: str = "all",
        months: int = 120,
        source: str = None,
        months_back: int | None = None,
    ) -> pd.DataFrame:
        """Retourne les séries historiques météorologiques.

        Args:
            metric (str): Filtre de colonne : 'temperature', 'precipitation',
                'humidity' ou 'all' (défaut, toutes les colonnes).
            months (int): Nombre de mois d'historique à récupérer.
            source (str): Source des données de précipitation. Valeurs acceptées :
                'chirps', 'openmeteo', 'both'. Si None, utilise la valeur de CONFIG.
            months_back (int, optionnel): Ancien nom du paramètre ``months``.

        Returns:
            pd.DataFrame: DataFrame historique avec DatetimeIndex.
        """
        if months_back is not None:
            warnings.warn(
                "Le paramètre 'months_back' est obsolète et sera supprimé dans "
                "KadiPy v2.0. Utilisez 'months' à la place.",
                category=DeprecationWarning,
                stacklevel=2,
            )
            months = months_back

        df = self.loader.get_historical(months=months, source=source)
        # Invalider les composants dépendant de l'historique précédent
        self.phenology = None
        self.risk = None

        # Filtre optionnel sur les colonnes
        if metric != "all":
            cols = [c for c in df.columns if metric in c]
            if cols:
                return df[cols]

        return df

    def gdd(
        self,
        crop: str,
        start: str | pd.Timestamp,
        end: str | pd.Timestamp = None,
    ) -> dict:
        """Calcule l'accumulation des degrés-jours de croissance (GDD).

        Args:
            crop (str): Nom de la culture ('maize', 'rice', etc.).
            start (str ou pd.Timestamp): Date de semis (YYYY-MM-DD).
            end (str ou pd.Timestamp): Date de fin (optionnel).

        Returns:
            dict: Résultat du cumul GDD.
        """
        self._init_component("phenology")
        return self.phenology.gdd(crop, start, end)

    def growing_degree_days(
        self,
        crop: str,
        start_date: str,
        end_date: str = None,
    ) -> dict:
        """Ancienne méthode publique. Dépréciée depuis v1.2.0.

        Utilisez ``gdd(crop, start, end)`` à la place.

        Args:
            crop (str): Nom de la culture.
            start_date (str): Ancien nom de start.
            end_date (str): Ancien nom de end.

        Returns:
            dict: Résultat du cumul GDD.
        """
        warnings.warn(
            "Weather.growing_degree_days() est obsolète et sera supprimé dans "
            "KadiPy v2.0. Utilisez gdd() à la place.",
            category=DeprecationWarning,
            stacklevel=2,
        )
        return self.gdd(crop, start_date, end_date)

    def onset(self) -> dict:
        """Détecte la date de démarrage de la saison agricole.

        Returns:
            dict: Résultat de l'onset.
        """
        self._init_component("phenology")
        return self.phenology.onset()

    def cessation(self) -> dict:
        """Détermine la date de fin des pluies utiles.

        Returns:
            dict: Résultat de la cessation.
        """
        self._init_component("phenology")
        return self.phenology.cessation()

    def drought(
        self,
        method: str = "spi",
        window: int = 3,
        window_months: int | None = None,
    ) -> dict:
        """Calcule l'indice de sécheresse.

        Args:
            method (str): 'spi', 'markov', 'hurst', 'combined'. Par défaut 'spi'.
            window (int): Fenêtre temporelle en mois. Par défaut 3.
            window_months (int, optionnel): Ancien nom du paramètre window.

        Returns:
            dict: Indicateurs de sécheresse.
        """
        self._init_component("risk")
        return self.risk.drought(
            method=method, window=window, window_months=window_months
        )

    def drought_index(self, method: str = "spi", window_months: int = 3) -> dict:
        """Ancienne méthode publique. Dépréciée depuis v1.2.0.

        Utilisez ``drought(method, window)`` à la place.

        Args:
            method (str): Méthode de calcul.
            window_months (int): Ancien nom du paramètre window.

        Returns:
            dict: Indicateurs de sécheresse.
        """
        warnings.warn(
            "Weather.drought_index() est obsolète et sera supprimé dans "
            "KadiPy v2.0. Utilisez drought() à la place.",
            category=DeprecationWarning,
            stacklevel=2,
        )
        return self.drought(method=method, window=window_months)

    def rain_prob(
        self,
        days: int = 1,
        min_mm: float = 1.0,
        days_ahead: int | None = None,
        min_rainfall_mm: float | None = None,
    ) -> dict:
        """Prévoit la probabilité de pluie.

        Args:
            days (int): Nombre de jours futurs.
            min_mm (float): Seuil minimum en mm.
            days_ahead (int, optionnel): Ancien nom du paramètre days.
            min_rainfall_mm (float, optionnel): Ancien nom du paramètre min_mm.

        Returns:
            dict: Probabilité et recommandations agronomiques.
        """
        if days_ahead is not None:
            warnings.warn(
                "Le paramètre 'days_ahead' est obsolète et sera supprimé dans "
                "KadiPy v2.0. Utilisez 'days' à la place.",
                category=DeprecationWarning,
                stacklevel=2,
            )
            days = days_ahead

        if min_rainfall_mm is not None:
            warnings.warn(
                "Le paramètre 'min_rainfall_mm' est obsolète et sera supprimé dans "
                "KadiPy v2.0. Utilisez 'min_mm' à la place.",
                category=DeprecationWarning,
                stacklevel=2,
            )
            min_mm = min_rainfall_mm

        self._init_component("risk")
        return self.risk.rain_prob(days=days, min_mm=min_mm)

    def rain_probability(
        self, days_ahead: int = 1, min_rainfall_mm: float = 1.0
    ) -> dict:
        """Ancienne méthode publique. Dépréciée depuis v1.2.0.

        Utilisez ``rain_prob(days, min_mm)`` à la place.

        Args:
            days_ahead (int): Ancien nom de days.
            min_rainfall_mm (float): Ancien nom de min_mm.

        Returns:
            dict: Probabilité et recommandations agronomiques.
        """
        warnings.warn(
            "Weather.rain_probability() est obsolète et sera supprimé dans "
            "KadiPy v2.0. Utilisez rain_prob() à la place.",
            category=DeprecationWarning,
            stacklevel=2,
        )
        return self.rain_prob(days=days_ahead, min_mm=min_rainfall_mm)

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

    def _get_v2_history(
        self,
        *,
        start_date: date,
        end_date: date,
        source: WeatherSourceName,
        include_penman_vars: bool,
    ) -> WeatherSeries:
        """Fetch or reuse an in-memory v2 ``WeatherSeries`` (``FR-WE-72``)."""
        cached = self._lookup_cached_history(
            source,
            start_date,
            end_date,
            include_penman_vars=include_penman_vars,
        )
        if cached is not None:
            return cached

        if source == "open-meteo":
            provider = self._resolve_history_provider()
            if include_penman_vars and isinstance(provider, OpenMeteoProvider):
                series = provider.fetch_history(
                    self._location,
                    start=start_date,
                    end=end_date,
                    include_penman_vars=True,
                )
            else:
                series = provider.fetch_history(
                    self._location,
                    start=start_date,
                    end=end_date,
                )
        elif source == "chirps":
            series = self._resolve_chirps_provider().fetch_history(
                self._location,
                start=start_date,
                end=end_date,
            )
        else:
            series = fetch_merged_history(
                self._location,
                start=start_date,
                end=end_date,
                primary_provider=self._resolve_chirps_provider(),
                secondary_provider=self._resolve_history_provider(),
            )

        self._history_cache[(source, start_date, end_date, include_penman_vars)] = (
            series
        )
        return series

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
        ``DC-WE-06``). When ``prior_precip_mm is None``, automatically uses up
        to 5 contiguous finite precipitation days preceding ``start`` if already
        present in the cached session series to seed SCS-CN 5-day AMC (days with
        fewer than 5 known preceding days default to neutral AMC II). By
        default, ``initial_deficit_mm = 0.0`` assumes the root zone starts at
        field capacity (``reserve_mm = taw_mm``, 100 % available water). Missing
        daily precipitation or weather observations raise :class:`DataError`
        identifying affected ISO dates before any reservoir update
        (``FR-WE-58``).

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
                22 depletion fraction strictly within ``(0.0, 1.0)`` (before
                daily Footnote 2 climatic adjustment).
            prior_precip_mm: Optional sequence of up to 5 chronological daily
                precipitation totals (``>= 0.0 mm``) immediately preceding
                ``start`` for SCS-CN 5-day AMC seeding.
            source: Historical weather source (``"open-meteo"``, ``"chirps"``,
                or ``"merged"``).

        Returns:
            WaterBalanceResult: Immutable water balance result with provenance
                and deep-copy daily table access via ``.to_dataframe()``.

        Raises:
            ValidationError: If any argument is invalid.
            DataError: If meteorological data is incomplete or missing.
            SourceUnavailableError: If a required weather or soil provider fails.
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
        import pandas as pd

        sliced = frame.loc[
            (frame.index >= pd.Timestamp(start_date))
            & (frame.index <= pd.Timestamp(end_date))
        ]
        combined_prov = series.input_provenance + soil_prov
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
        Inherits :meth:`water_balance` FAO-56 Chapter 8 equations, SCS-CN
        antecedent rainfall seeding, atomic missing-data rejection
        (``FR-WE-58``), and initial field-capacity default
        (``initial_deficit_mm = 0.0``, ``reserve_mm = taw_mm``).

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
        combined_prov = series.input_provenance + soil_prov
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

    def _setup(self) -> None:
        """Initialise les classes composantes legacy restantes de la façade météo."""
        self._init_component("phenology")
        self._init_component("risk")

    def _init_all_components(self) -> None:
        """Ancien nom de ``_setup``. Déprécié depuis v1.2.0."""
        warnings.warn(
            "Weather._init_all_components est obsolète et sera supprimé dans "
            "KadiPy v2.0. Utilisez Weather._setup à la place.",
            category=DeprecationWarning,
            stacklevel=2,
        )
        self._setup()


# WeatherSession alias removed in Phase 4 T2 per ADR-0004.
