"""Unit tests for kadi.errors exception hierarchy and guarantees."""

from __future__ import annotations

import sqlite3
import tomllib
from pathlib import Path

import pytest

from kadi._http import HttpClient
from kadi.cache import CacheStore
from kadi.config import load
from kadi.errors import (
    ConfigurationError,
    DataError,
    KadiError,
    SourceUnavailableError,
    ValidationError,
)


@pytest.mark.unit
def test_exception_hierarchy_matches_contract() -> None:
    """All core exceptions inherit directly from KadiError."""
    assert issubclass(SourceUnavailableError, KadiError)
    assert issubclass(DataError, KadiError)
    assert issubclass(ValidationError, KadiError)
    assert issubclass(ConfigurationError, KadiError)
    assert not issubclass(DataError, ValidationError)


@pytest.mark.unit
@pytest.mark.requirement("CC-01")
def test_source_unavailable_error_attributes_and_cause() -> None:
    """SourceUnavailableError stores source/status_code and preserves __cause__."""
    root = TimeoutError("socket timed out")
    err = SourceUnavailableError(
        "Request failed", source="api.open-meteo.com", status_code=503
    )
    err.__cause__ = root
    assert err.source == "api.open-meteo.com"
    assert err.status_code == 503
    assert err.__cause__ is root


@pytest.mark.unit
@pytest.mark.requirement("CC-02")
def test_data_error_computes_and_exposes_missing_count() -> None:
    """DataError derives missing_count and guarantees it appears in str(error)."""
    err = DataError("Insufficient history", required_count=30, available_count=12)
    assert err.missing_count == 18
    assert err.required_count == 30
    assert err.available_count == 12
    assert "18" in str(err)


@pytest.mark.unit
@pytest.mark.requirement("CC-02")
def test_data_error_does_not_duplicate_missing_count_when_already_in_message() -> None:
    """DataError keeps original message when missing_count is already stated."""
    err = DataError("Missing 5 observations for SPI-3", missing_count=5)
    assert str(err) == "Missing 5 observations for SPI-3"


@pytest.mark.unit
@pytest.mark.requirement("CC-03")
def test_validation_error_includes_argument_name_and_rejects_blank() -> None:
    """ValidationError guarantees argument name in message and rejects blank names."""
    err = ValidationError("must be strictly positive", argument="ttl_s")
    assert err.argument == "ttl_s"
    assert "ttl_s" in str(err)

    with pytest.raises(ValueError, match="non-empty"):
        ValidationError("bad", argument="   ")


@pytest.mark.unit
@pytest.mark.requirement("CC-04")
def test_configuration_error_tracks_key_and_extra() -> None:
    """ConfigurationError records key and optional extra without secret values."""
    err = ConfigurationError("Missing optional extra", key="netcdf", extra="geo")
    assert err.key == "netcdf"
    assert err.extra == "geo"
    assert "geo" in err.extra


@pytest.mark.unit
@pytest.mark.requirement("CC-01")
def test_source_unavailable_error_defaults_and_preserves_real_cause(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SourceUnavailableError defaults optional attributes to None and chains real causes."""
    plain = SourceUnavailableError("Upstream unreachable")
    assert plain.source is None
    assert plain.status_code is None

    def _fail_connect(*args: object, **kwargs: object) -> object:
        raise sqlite3.OperationalError("database is locked: secret_token=TOP_SECRET_99")

    monkeypatch.setattr(sqlite3, "connect", _fail_connect)
    db_path = tmp_path / "locked.db"
    store = CacheStore(db_path)
    try:
        with pytest.raises(SourceUnavailableError) as exc_info:
            store.stats()
    finally:
        store.close()

    assert exc_info.value.source == str(db_path)
    assert exc_info.value.status_code is None
    assert isinstance(exc_info.value.__cause__, sqlite3.OperationalError)
    assert "TOP_SECRET_99" not in str(exc_info.value)


@pytest.mark.unit
@pytest.mark.requirement("CC-01")
@pytest.mark.requirement("CC-15")
def test_http_source_unavailable_error_chains_timeout_without_leaking_secret() -> None:
    """HttpClient timeout chains original cause while keeping str(error) free of secrets."""

    class _TimeoutTransport:
        def send(self, *args: object, **kwargs: object) -> object:
            raise TimeoutError("timed out with Bearer SUPER_SECRET_TOKEN")

    client = HttpClient(
        load(env={}, overrides={"http_max_retries": 0}),
        transport=_TimeoutTransport(),  # type: ignore[arg-type]
    )
    with pytest.raises(SourceUnavailableError) as exc_info:
        client.get("https://user:URL_SECRET@api.example.com/v1?api_key=QUERY_SECRET")

    assert exc_info.value.source == "api.example.com"
    assert isinstance(exc_info.value.__cause__, TimeoutError)
    rendered = str(exc_info.value)
    assert "SUPER_SECRET_TOKEN" not in rendered
    assert "URL_SECRET" not in rendered
    assert "QUERY_SECRET" not in rendered


@pytest.mark.unit
@pytest.mark.requirement("CC-02")
def test_data_error_explicit_derived_and_absent_missing_count() -> None:
    """DataError handles explicit, derived, and absent missing_count consistently."""
    explicit = DataError("Too few points", missing_count=7)
    assert explicit.missing_count == 7
    assert explicit.required_count is None
    assert explicit.available_count is None
    assert "7" in str(explicit)

    derived = DataError("Too few points", required_count=10, available_count=12)
    assert derived.missing_count == 0
    assert "0" in str(derived)

    absent = DataError("Series has invalid shape")
    assert absent.missing_count is None
    assert str(absent) == "Series has invalid shape"


@pytest.mark.unit
@pytest.mark.requirement("CC-03")
@pytest.mark.parametrize("bad_arg", ["", "   ", "\t\n"])
def test_validation_error_rejects_empty_or_whitespace_argument(bad_arg: str) -> None:
    """ValidationError rejects empty or whitespace-only argument names."""
    with pytest.raises(ValueError, match="non-empty"):
        ValidationError("invalid", argument=bad_arg)


@pytest.mark.unit
@pytest.mark.requirement("CC-03")
@pytest.mark.requirement("CC-15")
def test_validation_error_does_not_store_or_expose_raw_offending_value() -> None:
    """ValidationError exposes only argument name and message, never a raw value field."""
    err = ValidationError("must be strictly positive", argument="api_limit")
    assert err.argument == "api_limit"
    assert not hasattr(err, "value")
    assert "api_limit" in str(err)


@pytest.mark.unit
@pytest.mark.requirement("CC-04")
def test_configuration_error_without_key_and_with_real_toml_cause(
    tmp_path: Path,
) -> None:
    """ConfigurationError supports omitted key/extra and preserves real TOML causes."""
    generic = ConfigurationError("Invalid runtime configuration")
    assert generic.key is None
    assert generic.extra is None

    bad_toml = tmp_path / "broken.toml"
    bad_toml.write_text("[kadi\nhttp_timeout_s = 10\n", encoding="utf-8")
    with pytest.raises(ConfigurationError) as exc_info:
        load(env={}, config_file=bad_toml)

    assert exc_info.value.key == "config_file"
    assert exc_info.value.extra is None
    assert isinstance(exc_info.value.__cause__, tomllib.TOMLDecodeError)
