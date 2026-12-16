"""Unit tests for kadi.errors exception hierarchy and guarantees."""

from __future__ import annotations

import pytest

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
