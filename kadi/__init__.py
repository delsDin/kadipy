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

__version__ = "1.2.2"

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
# Résolution paresseuse (PEP 562) des exports publics de premier niveau
#
# Aucun module métier ou legacy n'est importé au chargement de ``kadi``
# ni lors de l'import d'un sous-module technique indépendant (CC-07).
# ------------------------------------------------------------------

_LAZY_EXPORTS: dict[str, tuple[str, str]] = {
    # Façade météo principale
    "Weather": ("kadi.weather.session", "Weather"),
    # Façade marché principale
    "Market": ("kadi.market", "Market"),
    # Classes de traitement de données (KIDAS)
    "Cleaner": ("kadi.kidas", "Cleaner"),
    "Validator": ("kadi.kidas", "Validator"),
    "Normalizer": ("kadi.kidas", "Normalizer"),
    "Cache": ("kadi.kidas", "Cache"),
    "Pipeline": ("kadi.kidas", "Pipeline"),
    # Classes sources d'ingestion et fonctions d'E/S (module kadi.io)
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

# Table des anciens symboles -> nouveau nom
_DEPRECATED: dict[str, str] = {
    # Module market (Phase 6)
    "MarketSession": "Market",
    # Module weather (Phase 5)
    "WeatherSession": "Weather",
    # Module kidas - classes de traitement (Phase 3)
    "DataCleaner": "Cleaner",
    "DataValidator": "Validator",
    "DataNormalizer": "Normalizer",
    "DataCache": "Cache",
    "DataPipeline": "Pipeline",
    # Module kidas - sources de données (Phase 2)
    "DataSource": "Source",
    "CSVDataSource": "CSVSource",
    "ExcelDataSource": "ExcelSource",
    "JSONDataSource": "JSONSource",
    "NetCDFDataSource": "NetCDFSource",
    "APIDataSource": "APISource",
}


def __getattr__(name: str):
    """
    Résout paresseusement les exports publics et les anciens noms dépréciés.

    Permet d'éviter tout import empressé des modules métier ou legacy lors de
    ``import kadi`` ou ``import kadi.<sous_module>`` (CC-07), tout en
    préservant la compatibilité des symboles historiques jusqu'à la fin de la
    migration.

    Args:
        name (str): Nom du symbole demandé dans ce package.

    Returns:
        object: La classe, fonction ou valeur correspondant au symbole.

    Raises:
        AttributeError: Si le nom n'existe ni dans l'API officielle ni dans _DEPRECATED.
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

    # Contrôle de la présence du symbole dans la table des déprécations
    if name in _DEPRECATED:
        new_name = _DEPRECATED[name]
        warnings.warn(
            f"kadi.{name} est obsolète et sera supprimé dans KadiPy v2.0. "
            f"Utilisez kadi.{new_name} à la place.",
            category=DeprecationWarning,
            stacklevel=2,
        )
        return globals()[new_name] if new_name in globals() else __getattr__(new_name)

    # Erreur standard si le symbole est inexistant
    raise AttributeError(
        f"Le module 'kadi' n'a pas d'attribut '{name}'."
    )


def __dir__() -> list[str]:
    """Retourne les attributs publics de premier niveau pour l'introspection."""
    return sorted(set(globals()) | set(__all__))
