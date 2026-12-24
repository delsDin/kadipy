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
    """Verify ``kadi.io`` exposes only delivered v2 CSV + Excel + JSON + NetCDF exports."""
    assert kadi.io.__all__ == [
        "JsonOrient",
        "list_sheets",
        "read_csv",
        "read_excel",
        "read_json",
        "read_netcdf",
        "write_csv",
        "write_excel",
        "write_json",
        "write_netcdf",
    ]
    assert kadi.io.JsonOrient is not None
    assert callable(kadi.io.list_sheets)
    assert callable(kadi.io.read_csv)
    assert callable(kadi.io.read_excel)
    assert callable(kadi.io.read_json)
    assert callable(kadi.io.read_netcdf)
    assert callable(kadi.io.write_csv)
    assert callable(kadi.io.write_excel)
    assert callable(kadi.io.write_json)
    assert callable(kadi.io.write_netcdf)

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
    """Verify delivered v2 CSV, Excel, JSON, and NetCDF helpers are re-exported at root."""
    assert kadi.list_sheets is kadi.io.list_sheets
    assert kadi.read_csv is kadi.io.read_csv
    assert kadi.read_excel is kadi.io.read_excel
    assert kadi.read_json is kadi.io.read_json
    assert kadi.read_netcdf is kadi.io.read_netcdf
    assert kadi.write_csv is kadi.io.write_csv
    assert kadi.write_excel is kadi.io.write_excel
    assert kadi.write_json is kadi.io.write_json
    assert kadi.write_netcdf is kadi.io.write_netcdf

    data = pd.DataFrame({"crop": ["maize", "rice"], "yield_t_ha": [2.5, 3.8]})
    csv_file = tmp_path / "root_roundtrip.csv"
    written_csv = kadi.write_csv(data, csv_file)
    assert written_csv == csv_file.resolve()
    reloaded_csv = kadi.read_csv(written_csv)
    assert list(reloaded_csv.columns) == ["crop", "yield_t_ha"]
    assert len(reloaded_csv) == 2

    xlsx_file = tmp_path / "root_roundtrip.xlsx"
    written_xlsx = kadi.write_excel(data, xlsx_file, sheet="Yields")
    assert written_xlsx == xlsx_file.resolve()
    assert kadi.list_sheets(written_xlsx) == ("Yields",)
    reloaded_xlsx = kadi.read_excel(written_xlsx, sheet="Yields")
    assert list(reloaded_xlsx.columns) == ["crop", "yield_t_ha"]
    assert len(reloaded_xlsx) == 2

    json_file = tmp_path / "root_roundtrip.json"
    written_json = kadi.write_json(data, json_file, orient="records")
    assert written_json == json_file.resolve()
    reloaded_json = kadi.read_json(written_json)
    assert list(reloaded_json.columns) == ["crop", "yield_t_ha"]
    assert len(reloaded_json) == 2

    nc_file = tmp_path / "root_roundtrip.nc"
    written_nc = kadi.write_netcdf(data, nc_file)
    assert written_nc == nc_file.resolve()
    reloaded_nc = kadi.read_netcdf(written_nc)
    assert list(reloaded_nc.columns) == ["row", "crop", "yield_t_ha"]
    assert len(reloaded_nc) == 2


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
