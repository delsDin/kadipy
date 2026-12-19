"""Unit tests for kadi.config Settings and explicit load()."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

import kadi.config as kadi_config
from kadi.config import load
from kadi.errors import ConfigurationError


@pytest.mark.unit
@pytest.mark.requirement("CC-04")
def test_load_defaults_with_empty_env() -> None:
    """load(env={}) returns validated immutable Settings with approved defaults."""
    settings = kadi_config.load(env={})
    assert isinstance(settings, kadi_config.Settings)
    assert settings.http_timeout_s == 30.0
    assert settings.http_max_retries == 3
    assert settings.http_backoff_base_s == 1.0
    assert settings.http_rate_limit_per_s is None
    assert settings.log_level == "WARNING"
    assert settings.hapi_app_identifier is None
    assert settings.fuel_price_xof_l is None


@pytest.mark.unit
@pytest.mark.requirement("CC-04")
def test_settings_is_strictly_immutable() -> None:
    """Mutating any attribute of Settings raises FrozenInstanceError."""
    settings = load(env={})
    with pytest.raises(FrozenInstanceError):
        settings.http_timeout_s = 10.0  # type: ignore[misc]


@pytest.mark.unit
@pytest.mark.requirement("CC-04")
def test_load_precedence_overrides_over_env_over_toml(tmp_path: Path) -> None:
    """Precedence follows overrides > env > config_file > defaults (D-CFG-01)."""
    cfg_file = tmp_path / "kadi.toml"
    cfg_file.write_text(
        "[kadi]\nhttp_timeout_s = 12.0\nhttp_max_retries = 2\nlog_level = 'INFO'\n",
        encoding="utf-8",
    )
    env = {
        "KADI_HTTP_TIMEOUT_S": "20.0",
        "KADI_LOG_LEVEL": "debug",
        "KADI_FUEL_PRICE_XOF_L": "680.5",
    }
    settings = load(
        env=env,
        config_file=cfg_file,
        overrides={"http_timeout_s": 45.0},
    )
    assert settings.http_timeout_s == 45.0
    assert settings.http_max_retries == 2
    assert settings.log_level == "DEBUG"
    assert settings.fuel_price_xof_l == 680.5


@pytest.mark.unit
@pytest.mark.requirement("CC-04")
@pytest.mark.parametrize(
    "bad_env",
    [
        {"KADI_HTTP_TIMEOUT_S": ""},
        {"KADI_HTTP_TIMEOUT_S": "-5"},
        {"KADI_HTTP_TIMEOUT_S": "nan"},
        {"KADI_HTTP_MAX_RETRIES": "99"},
        {"KADI_HTTP_MAX_RETRIES": "abc"},
        {"KADI_HTTP_BACKOFF_BASE_S": "-1"},
        {"KADI_HTTP_RATE_LIMIT_PER_S": "0"},
        {"KADI_LOG_LEVEL": "VERBOSE"},
        {"HAPI_APP_IDENTIFIER": "   "},
        {"KADI_FUEL_PRICE_XOF_L": "0"},
    ],
)
def test_load_rejects_empty_or_invalid_env_values(bad_env: dict[str, str]) -> None:
    """Empty, malformed, or out-of-range env vars raise ConfigurationError."""
    with pytest.raises(ConfigurationError):
        load(env=bad_env)


@pytest.mark.unit
@pytest.mark.requirement("CC-04")
def test_load_rejects_unknown_keys_in_overrides_and_toml(tmp_path: Path) -> None:
    """Unknown keys in overrides or TOML config raise ConfigurationError."""
    with pytest.raises(ConfigurationError):
        load(env={}, overrides={"nonexistent_key": 123})

    cfg_file = tmp_path / "bad.toml"
    cfg_file.write_text("[kadi]\nunknown_option = true\n", encoding="utf-8")
    with pytest.raises(ConfigurationError):
        load(env={}, config_file=cfg_file)


@pytest.mark.unit
@pytest.mark.requirement("CC-15")
def test_settings_repr_redacts_hapi_app_identifier() -> None:
    """Settings.__repr__ never exposes the raw HAPI_APP_IDENTIFIER value."""
    secret_val = "super_secret_hapi_token_xyz"
    settings = load(env={"HAPI_APP_IDENTIFIER": secret_val})
    rendered = repr(settings)
    assert secret_val not in rendered
    assert "***" in rendered
