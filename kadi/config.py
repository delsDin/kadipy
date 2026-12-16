"""Immutable runtime configuration and explicit loader for KadiPy 2.0.0.

Importing this module performs no filesystem, environment, or network I/O (CC-07).
Call :func:`load` explicitly to resolve and validate a :class:`Settings` instance.
"""

from __future__ import annotations

import importlib
import math
import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast

# Transitional re-exports from kadi._legacy.config for unmigrated v1.2.2 modules
# (weather, market, _sources). Remove completely before v2.0.0 release (ADR-0004).
import kadi._legacy.config as _legacy_config_mod
from kadi.errors import ConfigurationError

_legacy_config_mod = importlib.reload(_legacy_config_mod)
CACHE_DB = _legacy_config_mod.CACHE_DB
CACHE_DB_BACKUP = _legacy_config_mod.CACHE_DB_BACKUP
CACHE_DIR = _legacy_config_mod.CACHE_DIR
CHIRPS_BASE_URL = _legacy_config_mod.CHIRPS_BASE_URL
CONFIG = _legacy_config_mod.CONFIG
EXCHANGE_RATES = _legacy_config_mod.EXCHANGE_RATES
FRANKFURTER_API_URL = _legacy_config_mod.FRANKFURTER_API_URL
HAPI_API_URL = _legacy_config_mod.HAPI_API_URL
HAPI_APP_IDENTIFIER = _legacy_config_mod.HAPI_APP_IDENTIFIER
LOG_DIR = _legacy_config_mod.LOG_DIR
LOG_FILE = _legacy_config_mod.LOG_FILE
MODELS_DIR = _legacy_config_mod.MODELS_DIR
OPENMETEO_API_URL = _legacy_config_mod.OPENMETEO_API_URL
WFP_VAM_API_URL = _legacy_config_mod.WFP_VAM_API_URL

__all__ = [
    "CACHE_DB",
    "CACHE_DB_BACKUP",
    "CACHE_DIR",
    "CHIRPS_BASE_URL",
    "CONFIG",
    "EXCHANGE_RATES",
    "FRANKFURTER_API_URL",
    "HAPI_API_URL",
    "HAPI_APP_IDENTIFIER",
    "LOG_DIR",
    "LOG_FILE",
    "MODELS_DIR",
    "OPENMETEO_API_URL",
    "WFP_VAM_API_URL",
    "LogLevel",
    "Settings",
    "load",
]

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]

_VALID_LOG_LEVELS: frozenset[str] = frozenset(
    {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
)

_ENV_MAP: dict[str, str] = {
    "cache_dir": "KADI_CACHE_DIR",
    "cache_db_path": "KADI_CACHE_DB_PATH",
    "http_timeout_s": "KADI_HTTP_TIMEOUT_S",
    "http_max_retries": "KADI_HTTP_MAX_RETRIES",
    "http_backoff_base_s": "KADI_HTTP_BACKOFF_BASE_S",
    "http_rate_limit_per_s": "KADI_HTTP_RATE_LIMIT_PER_S",
    "log_level": "KADI_LOG_LEVEL",
    "hapi_app_identifier": "HAPI_APP_IDENTIFIER",
    "fuel_price_xof_l": "KADI_FUEL_PRICE_XOF_L",
}

_ALLOWED_KEYS: frozenset[str] = frozenset(_ENV_MAP.keys())


def _parse_positive_float(raw: object, *, key: str, allow_zero: bool = False) -> float:
    """Parse and validate a finite float setting."""
    if isinstance(raw, bool):
        raise ConfigurationError(
            f"Setting '{key}' must be a number, not bool.", key=key
        )
    try:
        value = (
            float(str(raw).strip()) if isinstance(raw, str) else float(cast(float, raw))
        )
    except (TypeError, ValueError) as exc:
        raise ConfigurationError(
            f"Setting '{key}' must be a valid number.", key=key
        ) from exc

    if not math.isfinite(value):
        raise ConfigurationError(f"Setting '{key}' must be finite.", key=key)
    if allow_zero:
        if value < 0.0:
            raise ConfigurationError(f"Setting '{key}' must be >= 0.", key=key)
    elif value <= 0.0:
        raise ConfigurationError(f"Setting '{key}' must be > 0.", key=key)
    return value


def _parse_int_range(raw: object, *, key: str, min_val: int, max_val: int) -> int:
    """Parse and validate an integer setting within ``[min_val, max_val]``."""
    if isinstance(raw, bool):
        raise ConfigurationError(
            f"Setting '{key}' must be an integer, not bool.", key=key
        )
    if isinstance(raw, str):
        stripped = raw.strip()
        if not stripped:
            raise ConfigurationError(f"Setting '{key}' cannot be empty.", key=key)
        try:
            value = int(stripped)
        except ValueError as exc:
            raise ConfigurationError(
                f"Setting '{key}' must be an integer.", key=key
            ) from exc
    elif isinstance(raw, int):
        value = raw
    else:
        raise ConfigurationError(f"Setting '{key}' must be an integer.", key=key)

    if not (min_val <= value <= max_val):
        raise ConfigurationError(
            f"Setting '{key}' must be between {min_val} and {max_val}.", key=key
        )
    return value


def _parse_non_empty_str(raw: object, *, key: str) -> str:
    """Parse and validate a non-empty string setting."""
    if not isinstance(raw, str) or not raw.strip():
        raise ConfigurationError(
            f"Setting '{key}' must be a non-empty string.", key=key
        )
    return raw.strip()


def _parse_path(raw: object, *, key: str) -> Path:
    """Parse and validate a non-empty filesystem path setting."""
    if isinstance(raw, Path):
        if not str(raw).strip():
            raise ConfigurationError(f"Setting '{key}' cannot be empty.", key=key)
        return raw
    if isinstance(raw, str):
        cleaned = raw.strip()
        if not cleaned:
            raise ConfigurationError(f"Setting '{key}' cannot be empty.", key=key)
        return Path(cleaned)
    raise ConfigurationError(f"Setting '{key}' must be a Path or string.", key=key)


@dataclass(frozen=True, slots=True)
class Settings:
    """Immutable runtime settings for KadiPy core components.

    Example:
        >>> s = load(env={})
        >>> s.http_timeout_s
        30.0
    """

    cache_dir: Path
    cache_db_path: Path
    http_timeout_s: float = 30.0
    http_max_retries: int = 3
    http_backoff_base_s: float = 1.0
    http_rate_limit_per_s: float | None = None
    log_level: LogLevel = "WARNING"
    hapi_app_identifier: str | None = None
    fuel_price_xof_l: float | None = None

    def __post_init__(self) -> None:
        """Validate all setting invariants on construction."""
        _parse_path(self.cache_dir, key="cache_dir")
        _parse_path(self.cache_db_path, key="cache_db_path")
        _parse_positive_float(self.http_timeout_s, key="http_timeout_s")
        _parse_int_range(
            self.http_max_retries, key="http_max_retries", min_val=0, max_val=10
        )
        _parse_positive_float(
            self.http_backoff_base_s, key="http_backoff_base_s", allow_zero=True
        )
        if self.http_rate_limit_per_s is not None:
            _parse_positive_float(
                self.http_rate_limit_per_s, key="http_rate_limit_per_s"
            )
        if self.log_level not in _VALID_LOG_LEVELS:
            raise ConfigurationError(
                f"Setting 'log_level' must be one of {sorted(_VALID_LOG_LEVELS)}.",
                key="log_level",
            )
        if self.hapi_app_identifier is not None:
            _parse_non_empty_str(self.hapi_app_identifier, key="hapi_app_identifier")
        if self.fuel_price_xof_l is not None:
            _parse_positive_float(self.fuel_price_xof_l, key="fuel_price_xof_l")

    def __repr__(self) -> str:
        """Return a safe representation with sensitive values redacted (CC-15)."""
        masked_hapi = "'***'" if self.hapi_app_identifier is not None else "None"
        return (
            f"Settings("
            f"cache_dir={self.cache_dir!r}, "
            f"cache_db_path={self.cache_db_path!r}, "
            f"http_timeout_s={self.http_timeout_s!r}, "
            f"http_max_retries={self.http_max_retries!r}, "
            f"http_backoff_base_s={self.http_backoff_base_s!r}, "
            f"http_rate_limit_per_s={self.http_rate_limit_per_s!r}, "
            f"log_level={self.log_level!r}, "
            f"hapi_app_identifier={masked_hapi}, "
            f"fuel_price_xof_l={self.fuel_price_xof_l!r})"
        )


def _read_toml_config(config_file: Path | str) -> dict[str, object]:
    """Read and validate keys from an optional local TOML configuration file."""
    path = Path(config_file)
    if not path.is_file():
        raise ConfigurationError(
            f"Configuration file not found: {path}", key="config_file"
        )
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ConfigurationError(
            f"Failed to parse TOML configuration file '{path}': {exc}",
            key="config_file",
        ) from exc

    section = data.get("kadi", data)
    if not isinstance(section, dict):
        raise ConfigurationError(
            "Configuration file must contain a top-level table or [kadi] table.",
            key="config_file",
        )
    unknown = set(section.keys()) - _ALLOWED_KEYS
    if unknown:
        raise ConfigurationError(
            f"Unknown configuration key(s) in config file: {sorted(unknown)}",
            key="config_file",
        )
    return dict(section)


def load(
    *,
    env: Mapping[str, str] | None = None,
    config_file: Path | str | None = None,
    overrides: Mapping[str, object] | None = None,
) -> Settings:
    """Explicitly load and validate KadiPy settings without import-time side effects.

    Precedence (highest to lowest, per D-CFG-01):
    ``overrides > env (or os.environ) > config_file (TOML) > defaults``.

    Args:
        env: Optional environment mapping (defaults to ``os.environ``).
        config_file: Optional local TOML file path.
        overrides: Optional explicit keyword overrides mapping.

    Returns:
        Validated immutable :class:`Settings` instance.

    Raises:
        ConfigurationError: If any provided value is empty, malformed, out of
            range, or references an unknown key.
    """
    merged: dict[str, object] = {}

    if config_file is not None:
        merged.update(_read_toml_config(config_file))

    env_source: Mapping[str, str] = os.environ if env is None else env
    for field_name, env_var in _ENV_MAP.items():
        if env_var in env_source:
            raw_env = env_source[env_var]
            if not raw_env.strip():
                raise ConfigurationError(
                    f"Environment variable '{env_var}' is set but empty.",
                    key=env_var,
                )
            merged[field_name] = raw_env

    if overrides is not None:
        unknown_overrides = set(overrides.keys()) - _ALLOWED_KEYS
        if unknown_overrides:
            raise ConfigurationError(
                f"Unknown setting override(s): {sorted(unknown_overrides)}",
                key=sorted(unknown_overrides)[0],
            )
        merged.update(overrides)

    cache_dir = (
        _parse_path(merged["cache_dir"], key="cache_dir")
        if "cache_dir" in merged
        else Path.home() / ".kadi"
    )
    cache_db_path = (
        _parse_path(merged["cache_db_path"], key="cache_db_path")
        if "cache_db_path" in merged
        else cache_dir / "cache.db"
    )
    http_timeout_s = (
        _parse_positive_float(merged["http_timeout_s"], key="http_timeout_s")
        if "http_timeout_s" in merged
        else 30.0
    )
    http_max_retries = (
        _parse_int_range(
            merged["http_max_retries"], key="http_max_retries", min_val=0, max_val=10
        )
        if "http_max_retries" in merged
        else 3
    )
    http_backoff_base_s = (
        _parse_positive_float(
            merged["http_backoff_base_s"],
            key="http_backoff_base_s",
            allow_zero=True,
        )
        if "http_backoff_base_s" in merged
        else 1.0
    )

    http_rate_limit_per_s: float | None = None
    if merged.get("http_rate_limit_per_s") is not None:
        http_rate_limit_per_s = _parse_positive_float(
            merged["http_rate_limit_per_s"], key="http_rate_limit_per_s"
        )

    log_level_raw = merged.get("log_level", "WARNING")
    if not isinstance(log_level_raw, str):
        raise ConfigurationError(
            "Setting 'log_level' must be a string.", key="log_level"
        )
    log_level_upper = log_level_raw.strip().upper()
    if log_level_upper not in _VALID_LOG_LEVELS:
        raise ConfigurationError(
            f"Setting 'log_level' must be one of {sorted(_VALID_LOG_LEVELS)}.",
            key="log_level",
        )
    log_level = cast(LogLevel, log_level_upper)

    hapi_app_identifier: str | None = None
    if merged.get("hapi_app_identifier") is not None:
        hapi_app_identifier = _parse_non_empty_str(
            merged["hapi_app_identifier"], key="hapi_app_identifier"
        )

    fuel_price_xof_l: float | None = None
    if merged.get("fuel_price_xof_l") is not None:
        fuel_price_xof_l = _parse_positive_float(
            merged["fuel_price_xof_l"], key="fuel_price_xof_l"
        )

    return Settings(
        cache_dir=cache_dir,
        cache_db_path=cache_db_path,
        http_timeout_s=http_timeout_s,
        http_max_retries=http_max_retries,
        http_backoff_base_s=http_backoff_base_s,
        http_rate_limit_per_s=http_rate_limit_per_s,
        log_level=log_level,
        hapi_app_identifier=hapi_app_identifier,
        fuel_price_xof_l=fuel_price_xof_l,
    )
