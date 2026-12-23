"""Tests for the top-level ``kadi`` package exports and progressive ``kadi.io`` facade.

Verifies that root non-I/O exports (Weather, Market, legacy KIDAS classes and
their transitional deprecated aliases) remain intact during Phase 3 while I/O
root exports track the v2 functions delivered so far (``read_csv``,
``write_csv`` in T2; generic ``write``/``info``/``ping`` scheduled for T6).
"""

from __future__ import annotations

import pandas as pd
import pytest

import kadi
import kadi.io


def test_root_exports_new_names() -> None:
    """Verify non-I/O top-level exports remain available from ``kadi``."""
    assert kadi.Weather is not None
    assert kadi.Market is not None
    assert kadi.Cleaner is not None
    assert kadi.Validator is not None
    assert kadi.Normalizer is not None
    assert kadi.Pipeline is not None
    assert kadi.Cache is not None


def test_io_module_progressive_exports() -> None:
    """Verify ``kadi.io`` exposes only delivered v2 CSV functions and no v1 sources."""
    assert kadi.io.__all__ == ["read_csv", "write_csv"]
    assert callable(kadi.io.read_csv)
    assert callable(kadi.io.write_csv)

    for removed_v1_symbol in (
        "Source",
        "CSVSource",
        "ExcelSource",
        "JSONSource",
        "NetCDFSource",
        "APISource",
    ):
        assert not hasattr(kadi.io, removed_v1_symbol)
        assert not hasattr(kadi, removed_v1_symbol)


def test_root_io_functions_match_delivered_v2_surface(tmp_path) -> None:
    """Verify delivered v2 CSV helpers are re-exported at root and work end-to-end."""
    assert kadi.read_csv is kadi.io.read_csv
    assert kadi.write_csv is kadi.io.write_csv

    data = pd.DataFrame({"crop": ["maize", "rice"], "yield_t_ha": [2.5, 3.8]})
    csv_file = tmp_path / "root_roundtrip.csv"

    written = kadi.write_csv(data, csv_file)
    assert written == csv_file.resolve()

    reloaded = kadi.read_csv(written)
    assert list(reloaded.columns) == ["crop", "yield_t_ha"]
    assert len(reloaded) == 2


def test_removed_io_deprecated_aliases_raise_attribute_error() -> None:
    """Legacy v1 I/O aliases are removed per ADR-0004."""
    for removed_alias in (
        "DataSource",
        "CSVDataSource",
        "ExcelDataSource",
        "JSONDataSource",
        "NetCDFDataSource",
        "APIDataSource",
    ):
        with pytest.raises(AttributeError):
            getattr(kadi, removed_alias)


def test_deprecated_aliases_warning() -> None:
    """Non-I/O transitional deprecated aliases still emit DeprecationWarning."""
    deprecated_mapping = [
        ("DataCleaner", kadi.Cleaner),
        ("DataValidator", kadi.Validator),
        ("DataNormalizer", kadi.Normalizer),
        ("WeatherSession", kadi.Weather),
        ("MarketSession", kadi.Market),
    ]

    for old_name, expected_cls in deprecated_mapping:
        with pytest.deprecated_call():
            cls = getattr(kadi, old_name)
            assert cls is expected_cls


def test_invalid_attribute_error() -> None:
    """Unknown top-level attribute raises AttributeError."""
    with pytest.raises(AttributeError):
        _ = kadi.AttributInexistant
