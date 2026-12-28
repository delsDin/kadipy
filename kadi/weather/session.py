"""Weather facade for KadiPy 2.0.0.

Provides the :class:`Weather` entrypoint with zero-I/O initialization
(``FR-WE-70``, ``CC-07``) and explicit dependency injection for settings, cache,
HTTP client, weather/forecast/soil providers, and clock. Operational domain
methods remain transitional until their scheduled Phase 4 migration lots
(T3 to T8) and lazily load legacy components only when invoked.
"""

from __future__ import annotations

import warnings
from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING, Optional, Union

from kadi.weather.location import Location
from kadi.weather.providers import (
    ForecastProvider,
    SoilProvider,
    WeatherProvider,
    WeatherSourceName,
)

if TYPE_CHECKING:
    import pandas as pd

    from kadi._http import HttpClient
    from kadi.cache import CacheStore
    from kadi.config import Settings
    from kadi.weather.data import WeatherLoader
    from kadi.weather.hydrology import Hydrology
    from kadi.weather.phenology import Phenology
    from kadi.weather.risk import Risk

__all__ = ["Weather"]

_DEFAULT_SOURCE: WeatherSourceName = "open-meteo"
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

        # Transitional lazy state for unmigrated Phase 4 lots (T3 to T8).
        # Never instantiated during __init__ (FR-WE-70).
        self._loader: WeatherLoader | None = None
        self.phenology: Phenology | None = None
        self.hydrology: Hydrology | None = None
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
        """
        S'assure que les données nécessaires sont chargées en mémoire.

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
        """
        Ancien nom de ``_load_data``. Déprécié depuis v1.2.0.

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
        """
        S'assure que le composant demandé est initialisé.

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

        elif component == "hydrology" and self.hydrology is None:
            from kadi.weather.hydrology import Hydrology

            self._load_data(historical=True)
            hist = self.loader.historical
            self.hydrology = Hydrology(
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
        """
        Ancien nom de ``_init_component``. Déprécié depuis v1.2.0.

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
        """
        Récupère la prévision météorologique court-terme.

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
        months_back: Optional[int] = None,
    ) -> pd.DataFrame:
        """
        Retourne les séries historiques météorologiques.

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
        self.hydrology = None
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
        start: Union[str, pd.Timestamp],
        end: Union[str, pd.Timestamp] = None,
    ) -> dict:
        """
        Calcule l'accumulation des degrés-jours de croissance (GDD).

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
        """
        Ancienne méthode publique. Dépréciée depuis v1.2.0.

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
        """
        Détecte la date de démarrage de la saison agricole.

        Returns:
            dict: Résultat de l'onset.
        """
        self._init_component("phenology")
        return self.phenology.onset()

    def cessation(self) -> dict:
        """
        Détermine la date de fin des pluies utiles.

        Returns:
            dict: Résultat de la cessation.
        """
        self._init_component("phenology")
        return self.phenology.cessation()

    def drought(
        self,
        method: str = "spi",
        window: int = 3,
        window_months: Optional[int] = None,
    ) -> dict:
        """
        Calcule l'indice de sécheresse.

        Args:
            method (str): 'spi', 'markov', 'hurst', 'combined'. Par défaut 'spi'.
            window (int): Fenêtre temporelle en mois. Par défaut 3.
            window_months (int, optionnel): Ancien nom du paramètre window.

        Returns:
            dict: Indicateurs de sécheresse.
        """
        self._init_component("risk")
        return self.risk.drought(method=method, window=window, window_months=window_months)

    def drought_index(self, method: str = "spi", window_months: int = 3) -> dict:
        """
        Ancienne méthode publique. Dépréciée depuis v1.2.0.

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
        days_ahead: Optional[int] = None,
        min_rainfall_mm: Optional[float] = None,
    ) -> dict:
        """
        Prévoit la probabilité de pluie.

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

    def rain_probability(self, days_ahead: int = 1, min_rainfall_mm: float = 1.0) -> dict:
        """
        Ancienne méthode publique. Dépréciée depuis v1.2.0.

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

    def water_balance(
        self,
        crop: str = "maize",
        soil_type: Optional[str] = None,
    ) -> pd.DataFrame:
        """
        Simule le bilan hydrique quotidien (FAO-56).

        Args:
            crop (str): Type de culture.
            soil_type (str, optional): Sol explicite. Par défaut, utilise le
                sol détecté à l’initialisation.

        Returns:
            pd.DataFrame: DataFrame avec le bilan hydrique.
        """
        self._init_component("hydrology")
        # Mise à jour des paramètres de culture et de sol avant le calcul
        self.hydrology.crop = crop
        if soil_type is None:
            return self.hydrology.water_balance()

        # Le choix explicite ne remplace pas le sol détecté des appels suivants.
        original_type = self.hydrology.soil_type
        original_soil = self.hydrology.soil
        soil = self.hydrology.soil_params(soil_type)
        self.hydrology.soil_type = soil_type
        self.hydrology.soil = soil
        try:
            return self.hydrology.water_balance()
        finally:
            self.hydrology.soil_type = original_type
            self.hydrology.soil = original_soil

    def et0_hargreaves(
        self,
        tmin: float,
        tmax: float,
        day_of_year: int,
    ) -> float:
        """
        Calcule l'ETo par Hargreaves-Samani.

        Args:
            tmin (float): Température minimale (degC).
            tmax (float): Température maximale (degC).
            day_of_year (int): Jour de l'année (1 à 365).

        Returns:
            float: ETo en mm/jour.
        """
        self._init_component("hydrology")
        return self.hydrology.et0_hargreaves(tmin, tmax, day_of_year)

    def _setup(self) -> None:
        """
        Initialise toutes les classes composantes de la façade météo.
        """
        self._init_component("phenology")
        self._init_component("hydrology")
        self._init_component("risk")

    def _init_all_components(self) -> None:
        """
        Ancien nom de ``_setup``. Déprécié depuis v1.2.0.
        """
        warnings.warn(
            "Weather._init_all_components est obsolète et sera supprimé dans "
            "KadiPy v2.0. Utilisez Weather._setup à la place.",
            category=DeprecationWarning,
            stacklevel=2,
        )
        self._setup()


# WeatherSession alias removed in Phase 4 T2 per ADR-0004.
