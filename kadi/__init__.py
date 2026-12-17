"""Top-level KadiPy package.

KadiPy is the "pandas" of African agriculture, providing offline-first tools
for meteorological, market, and local agricultural data analysis.

This module exposes the top-level public API with PEP 562 lazy resolution so
importing ``kadi`` or an independent technical submodule triggers no eager
domain imports or I/O (CC-07):

    >>> import kadi
    >>> kadi.set_verbosity("WARNING")

Submodule access:

    >>> from kadi.config import Settings, load
    >>> from kadi.errors import KadiError
    >>> from kadi.cache import CacheStore
"""

from __future__ import annotations

import importlib
import logging
import warnings

# ------------------------------------------------------------------
# Package version
# ------------------------------------------------------------------

__version__ = "2.0.0.dev0"

# ------------------------------------------------------------------
# Root package logger configuration
#
# Submodules use logging.getLogger(__name__) (for example
# "kadi.market.pricing", "kadi.weather.risk") and inherit the level
# configured on the root "kadi" logger.
# ------------------------------------------------------------------

_logger_kadi = logging.getLogger("kadi")
_logger_kadi.setLevel(logging.WARNING)

# Minimal console handler installed only if the host application has not
# configured any handler on the "kadi" logger.
if not _logger_kadi.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(levelname)s - %(name)s - %(message)s"))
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
# Official top-level public API
# ------------------------------------------------------------------

__all__ = [
    # Version
    "__version__",
    # Utilities
    "set_verbosity",
    # Main facades
    "Weather",
    "Market",
    # Data processing
    "Cleaner",
    "Validator",
    "Normalizer",
    "Cache",
    "Pipeline",
    # Ingestion sources
    "Source",
    "CSVSource",
    "ExcelSource",
    "JSONSource",
    "NetCDFSource",
    "APISource",
    # Read helpers
    "read_csv",
    "read_excel",
    "read_json",
    "read_netcdf",
    "read_api",
    # Write helpers
    "write_csv",
    "write_excel",
    "write_json",
    "write_netcdf",
    "write_api",
    # Generic I/O helpers
    "write",
    "info",
    "ping",
]


# ------------------------------------------------------------------
# Utilities
# ------------------------------------------------------------------


def set_verbosity(level: str = "WARNING") -> None:
    """Configure the log level for all KadiPy submodules.

    Applies the requested level to the root ``kadi`` logger, which all
    submodule loggers inherit from.

    Args:
        level: Target logging level name. Accepted values are ``"DEBUG"``,
            ``"INFO"``, ``"WARNING"`` (default), ``"ERROR"``, and ``"CRITICAL"``.

    Raises:
        ValueError: If ``level`` is not a recognized standard logging level.

    Example:
        >>> import kadi
        >>> kadi.set_verbosity("DEBUG")
        >>> kadi.set_verbosity("WARNING")
    """
    numeric_level = getattr(logging, level.upper(), None)

    if not isinstance(numeric_level, int):
        valid_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        raise ValueError(
            f"Invalid log level: '{level}'. Accepted values: {valid_levels}"
        )

    _logger_kadi.setLevel(numeric_level)
    _logger_kadi.info("kadi: verbosity level set to '%s'.", level.upper())


# ------------------------------------------------------------------
# Transitional deprecated root aliases (scheduled for removal in v2.0.0)
# ------------------------------------------------------------------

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


def __getattr__(name: str) -> object:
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
                value: object = getattr(module, attr_name)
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
            f"kadi.{name} is deprecated and will be removed in KadiPy v2.0. "
            f"Use kadi.{new_name} instead.",
            category=DeprecationWarning,
            stacklevel=2,
        )
        return globals()[new_name] if new_name in globals() else __getattr__(new_name)

    raise AttributeError(f"module 'kadi' has no attribute '{name}'")


def __dir__() -> list[str]:
    """Return sorted top-level public attributes for interactive introspection."""
    return sorted(set(globals()) | set(__all__))
