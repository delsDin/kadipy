# -*- coding: utf-8 -*-
"""
Package principal de KadiPy.

KadiPy est le "pandas" de l'agriculture africaine, facilitant le traitement
et l'analyse des données météorologiques, de marché et de récoltes locales
avec une approche "offline-first".

Ce module expose l'API publique de premier niveau. Les utilisateurs peuvent
importer directement depuis kadi sans connaître la structure interne :

    >>> import kadi
    >>> ws = kadi.Weather(lat=9.3, lon=2.1, name="Parakou")
    >>> mk = kadi.Market(lat=9.3, lon=2.1, location="Parakou")
    >>> df = kadi.read_csv("recoltes_2024.csv")
    >>> kadi.write(df, "recoltes_export.csv")

Accès aux sous-modules :

    >>> from kadi.weather import Weather, Location
    >>> from kadi.market import Pricing, Forecasting, Logistics
    >>> from kadi.kidas import Cleaner, Validator, Normalizer, Pipeline, Cache
    >>> from kadi.io import CSVSource, ExcelSource
"""

import importlib
import logging
import warnings

# ------------------------------------------------------------------
# Version du package
# ------------------------------------------------------------------

__version__ = "2.0.0.dev0"

# ------------------------------------------------------------------
# Configuration du logger racine de KadiPy
#
# Tous les sous-modules utilisent logging.getLogger(__name__), ce qui
# crée des loggers de la forme "kadi.market.pricing", "kadi.weather.risk",
# etc. Ces loggers héritent automatiquement du niveau défini ici sur
# le logger racine "kadi". Il suffit donc de configurer ce seul logger
# pour contrôler l'ensemble de la bibliothèque.
# ------------------------------------------------------------------

# Logger racine du package (silence par défaut : WARNING)
_logger_kadi = logging.getLogger("kadi")
_logger_kadi.setLevel(logging.WARNING)

# Handler console minimal (affiché uniquement si aucun handler n'est
# configuré en amont dans l'application de l'utilisateur)
if not _logger_kadi.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(
        logging.Formatter("%(levelname)s - %(name)s - %(message)s")
    )
    _logger_kadi.addHandler(_handler)

# ------------------------------------------------------------------
# Lazy resolution (PEP 562) of top-level public exports
#
# No domain or legacy module is imported when loading ``kadi`` or
# when importing an independent technical submodule (CC-07).
# ------------------------------------------------------------------

_LAZY_EXPORTS: dict[str, tuple[str, str]] = {
    # Main weather facade
    "Weather": ("kadi.weather.session", "Weather"),
    # Main market facade
    "Market": ("kadi.market", "Market"),
    # Data processing classes (KIDAS)
    "Cleaner": ("kadi.kidas", "Cleaner"),
    "Validator": ("kadi.kidas", "Validator"),
    "Normalizer": ("kadi.kidas", "Normalizer"),
    "Cache": ("kadi.kidas", "Cache"),
    "Pipeline": ("kadi.kidas", "Pipeline"),
    # Ingestion source classes and I/O helpers (kadi.io)
    "Source": ("kadi.io", "Source"),
    "CSVSource": ("kadi.io", "CSVSource"),
    "ExcelSource": ("kadi.io", "ExcelSource"),
    "JSONSource": ("kadi.io", "JSONSource"),
    "NetCDFSource": ("kadi.io", "NetCDFSource"),
    "APISource": ("kadi.io", "APISource"),
    "read_csv": ("kadi.io", "read_csv"),
    "read_excel": ("kadi.io", "read_excel"),
    "read_json": ("kadi.io", "read_json"),
    "read_netcdf": ("kadi.io", "read_netcdf"),
    "read_api": ("kadi.io", "read_api"),
    "write_csv": ("kadi.io", "write_csv"),
    "write_excel": ("kadi.io", "write_excel"),
    "write_json": ("kadi.io", "write_json"),
    "write_netcdf": ("kadi.io", "write_netcdf"),
    "write_api": ("kadi.io", "write_api"),
    "write": ("kadi.io", "write"),
    "info": ("kadi.io", "info"),
    "ping": ("kadi.io", "ping"),
}

# ------------------------------------------------------------------
# API publique officielle
# ------------------------------------------------------------------

__all__ = [
    # Version
    "__version__",
    # Utilitaires
    "set_verbosity",
    # Façades principales
    "Weather",
    "Market",
    # Traitement de données
    "Cleaner",
    "Validator",
    "Normalizer",
    "Cache",
    "Pipeline",
    # Sources d'ingestion
    "Source",
    "CSVSource",
    "ExcelSource",
    "JSONSource",
    "NetCDFSource",
    "APISource",
    # Fonctions de lecture rapide
    "read_csv",
    "read_excel",
    "read_json",
    "read_netcdf",
    "read_api",
    # Fonctions d'écriture rapide
    "write_csv",
    "write_excel",
    "write_json",
    "write_netcdf",
    "write_api",
    # Fonctions génériques I/O
    "write",
    "info",
    "ping",
]


# ------------------------------------------------------------------
# Utilitaires
# ------------------------------------------------------------------

def set_verbosity(level: str = "WARNING") -> None:
    """
    Configure le niveau de log pour tous les sous-modules de KadiPy.

    Cette fonction est le point d'entrée unique pour contrôler la
    verbosité de la bibliothèque. Elle s'applique au logger racine
    "kadi", dont héritent automatiquement tous les sous-loggers
    (kadi.market, kadi.weather, kadi.kidas, etc.).

    Args:
        level (str): Niveau de log souhaité. Valeurs acceptées :
            - "DEBUG"   : logs détaillés (requêtes API, calculs internes).
            - "INFO"    : messages d'état du pipeline.
            - "WARNING" : uniquement les avertissements (defaut).
            - "ERROR"   : uniquement les erreurs critiques.

    Raises:
        ValueError: Si le niveau fourni n'est pas reconnu par le module
            standard logging.

    Exemple:
        >>> import kadi
        >>> kadi.set_verbosity("DEBUG")   # Active les logs détaillés
        >>> kadi.set_verbosity("WARNING") # Remet en mode silencieux (défaut)
    """
    # Conversion du niveau texte en constante numérique logging
    niveau_numerique = getattr(logging, level.upper(), None)

    # Vérification que le niveau est valide
    if not isinstance(niveau_numerique, int):
        niveaux_valides = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        raise ValueError(
            f"Niveau de log invalide : '{level}'. "
            f"Valeurs acceptées : {niveaux_valides}"
        )

    # Application du niveau sur le logger racine du package
    _logger_kadi.setLevel(niveau_numerique)

    # Journalisation du changement (visible uniquement si le niveau
    # sélectionné est DEBUG ou INFO)
    _logger_kadi.info(
        "kadi : niveau de verbosité défini à '%s'.", level.upper()
    )


# ------------------------------------------------------------------
# Rétrocompatibilité : anciens noms accessibles depuis kadi
# (uniquement ici, pas dans kadi.io ni kadi.kidas.sources)
# ------------------------------------------------------------------

# Mapping of legacy symbol names to their replacement name
_DEPRECATED: dict[str, str] = {
    "MarketSession": "Market",
    "WeatherSession": "Weather",
    "DataCleaner": "Cleaner",
    "DataValidator": "Validator",
    "DataNormalizer": "Normalizer",
    "DataCache": "Cache",
    "DataPipeline": "Pipeline",
    "DataSource": "Source",
    "CSVDataSource": "CSVSource",
    "ExcelDataSource": "ExcelSource",
    "JSONDataSource": "JSONSource",
    "NetCDFDataSource": "NetCDFSource",
    "APIDataSource": "APISource",
}


def __getattr__(name: str):
    """Lazily resolve top-level public exports and deprecated legacy aliases.

    Avoids eager imports of domain or legacy modules during ``import kadi``
    or ``import kadi.<submodule>`` (CC-07) while preserving legacy root
    symbols until their scheduled removal.

    Args:
        name: Attribute name requested on the ``kadi`` package.

    Returns:
        The resolved class, function, or object.

    Raises:
        AttributeError: If ``name`` is neither a public export nor a deprecated alias.
    """
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        if name == "NetCDFSource":
            try:
                module = importlib.import_module(module_path)
                value = getattr(module, attr_name)
            except (ImportError, AttributeError):
                value = None
        else:
            module = importlib.import_module(module_path)
            value = getattr(module, attr_name)
        globals()[name] = value
        return value

    if name in _DEPRECATED:
        new_name = _DEPRECATED[name]
        warnings.warn(
            f"kadi.{name} est obsolète et sera supprimé dans KadiPy v2.0. "
            f"Utilisez kadi.{new_name} à la place.",
            category=DeprecationWarning,
            stacklevel=2,
        )
        return globals()[new_name] if new_name in globals() else __getattr__(new_name)

    raise AttributeError(
        f"module 'kadi' has no attribute '{name}'"
    )


def __dir__() -> list[str]:
    """Return sorted top-level public attributes for interactive introspection."""
    return sorted(set(globals()) | set(__all__))
