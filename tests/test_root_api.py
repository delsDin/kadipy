"""Tests for the top-level ``kadi`` package exports and final ``kadi.io`` v2 facade.

Verifies that ``kadi.io`` and the root facade expose the complete v2.0.0 I/O
surface, that legacy KIDAS classes and aliases are completely removed per
``ADR-0003`` and ``ADR-0004``, and that unmigrated Weather/Market facades and
their Phase 4/5 transitional aliases remain intact.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

import kadi
import kadi.io


class _RootApiResp:
    status_code = 200
    url = "https://api.example.org/v1/root"
    headers: Mapping[str, str] = {"Content-Type": "application/json"}
    content_type: str | None = "application/json"

    def json(self) -> object:
        return [{"crop": "maize", "yield_t_ha": 2.5}]


class _RootApiClient:
    def get(
        self,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = None,
    ) -> _RootApiResp:
        return _RootApiResp()

    def post(
        self,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        json_body: Any = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = None,
    ) -> _RootApiResp:
        return _RootApiResp()


def test_root_exports_new_names() -> None:
    """Verify retained domain facades are exposed and removed KIDAS symbols are absent."""
    assert kadi.Weather is not None
    assert kadi.Market is not None

    for removed_kidas_symbol in (
        "Cleaner",
        "Validator",
        "Normalizer",
        "Pipeline",
        "Cache",
        "DataCleaner",
        "DataValidator",
        "DataNormalizer",
        "DataPipeline",
        "DataCache",
        "load_clean",
        "load_and_clean",
    ):
        assert removed_kidas_symbol not in kadi.__all__
        assert not hasattr(kadi, removed_kidas_symbol)
        with pytest.raises(AttributeError):
            getattr(kadi, removed_kidas_symbol)


def test_io_module_final_exports() -> None:
    """Verify ``kadi.io.__all__`` matches the exact final v2.0.0 contract (19 symbols)."""
    assert kadi.io.__all__ == [
        "HttpRequester",
        "HttpResponseLike",
        "IOFormat",
        "IOInfo",
        "JsonOrient",
        "info",
        "list_sheets",
        "ping",
        "read_api",
        "read_csv",
        "read_excel",
        "read_json",
        "read_netcdf",
        "write",
        "write_api",
        "write_csv",
        "write_excel",
        "write_json",
        "write_netcdf",
    ]
    assert kadi.io.HttpRequester is not None
    assert kadi.io.HttpResponseLike is not None
    assert kadi.io.IOFormat is not None
    assert kadi.io.IOInfo is not None
    assert kadi.io.JsonOrient is not None
    for fn_name in (
        "info",
        "list_sheets",
        "ping",
        "read_api",
        "read_csv",
        "read_excel",
        "read_json",
        "read_netcdf",
        "write",
        "write_api",
        "write_csv",
        "write_excel",
        "write_json",
        "write_netcdf",
    ):
        assert callable(getattr(kadi.io, fn_name))

    # Protocol and metadata types belong to kadi.io, not kadi.__all__.
    for io_only_type in ("HttpRequester", "HttpResponseLike", "IOFormat", "IOInfo"):
        assert io_only_type not in kadi.__all__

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


def test_root_io_functions_match_delivered_v2_surface(tmp_path: Path) -> None:
    """Verify all v2 I/O functions are lazily re-exported from ``kadi``."""
    for fn_name in (
        "info",
        "list_sheets",
        "ping",
        "read_api",
        "read_csv",
        "read_excel",
        "read_json",
        "read_netcdf",
        "write",
        "write_api",
        "write_csv",
        "write_excel",
        "write_json",
        "write_netcdf",
    ):
        assert getattr(kadi, fn_name) is getattr(kadi.io, fn_name)

    data = pd.DataFrame({"crop": ["maize", "rice"], "yield_t_ha": [2.5, 3.8]})
    csv_file = tmp_path / "root_roundtrip.csv"
    written_csv = kadi.write(data, csv_file)
    assert written_csv == csv_file.resolve()
    assert kadi.ping(written_csv) is True
    csv_info = kadi.info(written_csv)
    assert csv_info.format == "csv"
    assert csv_info.n_rows == 2
    reloaded_csv = kadi.read_csv(written_csv)
    assert list(reloaded_csv.columns) == ["crop", "yield_t_ha"]

    xlsx_file = tmp_path / "root_roundtrip.xlsx"
    written_xlsx = kadi.write_excel(data, xlsx_file, sheet="Yields")
    assert written_xlsx == xlsx_file.resolve()
    assert kadi.list_sheets(written_xlsx) == ("Yields",)
    assert len(kadi.read_excel(written_xlsx, sheet="Yields")) == 2

    json_file = tmp_path / "root_roundtrip.json"
    written_json = kadi.write_json(data, json_file, orient="records")
    assert written_json == json_file.resolve()
    assert len(kadi.read_json(written_json)) == 2

    nc_file = tmp_path / "root_roundtrip.nc"
    written_nc = kadi.write_netcdf(data, nc_file)
    assert written_nc == nc_file.resolve()
    assert len(kadi.read_netcdf(written_nc)) == 2

    api_client = _RootApiClient()
    api_df = kadi.read_api("https://api.example.org/v1/root", client=api_client)
    assert list(api_df.columns) == ["crop", "yield_t_ha"]
    assert (
        kadi.write_api(data, "https://api.example.org/v1/root", client=api_client)
        is True
    )
    assert kadi.ping("https://api.example.org/v1/root", client=api_client) is True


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
    """Phase 4/5 transitional Weather/Market aliases still emit DeprecationWarning."""
    deprecated_mapping = [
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
