"""Unit tests for ``kadi.io`` generic dispatch: ``write``, ``info``, ``ping``, ``IOInfo``."""

from __future__ import annotations

import dataclasses
import importlib
import tracemalloc
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import openpyxl
import pandas as pd
import pytest

from kadi.errors import (
    ConfigurationError,
    DataError,
    SourceUnavailableError,
    ValidationError,
)
from kadi.io import (
    IOInfo,
    info,
    ping,
    read_csv,
    read_excel,
    read_json,
    read_netcdf,
    write,
    write_csv,
    write_excel,
    write_json,
    write_netcdf,
)


class _SimpleResp:
    def __init__(
        self,
        status_code: int = 200,
        content_type: str | None = "application/json",
    ) -> None:
        self.status_code = status_code
        self.url = "https://api.example.org/v1/items"
        self.headers: Mapping[str, str] = (
            {"Content-Type": content_type} if content_type else {}
        )
        self.content_type = content_type

    def json(self) -> object:
        return {"ok": True}


class _SimpleClient:
    def __init__(
        self,
        *,
        status_code: int = 200,
        error: Exception | None = None,
    ) -> None:
        self.status_code = status_code
        self.error = error
        self.get_calls: list[dict[str, Any]] = []
        self.post_calls: list[dict[str, Any]] = []

    def get(
        self,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = None,
    ) -> _SimpleResp:
        self.get_calls.append(
            {
                "url": url,
                "params": params,
                "headers": headers,
                "timeout_s": timeout_s,
                "expected_content_type": expected_content_type,
            }
        )
        if self.error is not None:
            raise self.error
        return _SimpleResp(status_code=self.status_code, content_type="text/plain")

    def post(
        self,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        json_body: Any = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = None,
    ) -> _SimpleResp:
        self.post_calls.append(
            {
                "url": url,
                "params": params,
                "headers": headers,
                "json_body": json_body,
                "timeout_s": timeout_s,
                "expected_content_type": expected_content_type,
            }
        )
        if self.error is not None:
            raise self.error
        return _SimpleResp(status_code=self.status_code)


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-50")
def test_write_dispatches_all_local_extensions_and_https_api(tmp_path: Path) -> None:
    """Write dispatches .csv, .xlsx, .json, .nc, .netcdf, and HTTPS URLs cleanly."""
    df = pd.DataFrame({"crop": ["maize", "rice"], "price": [250, 420]})

    csv_path = write(df, tmp_path / "out.csv")
    assert isinstance(csv_path, Path) and csv_path == (tmp_path / "out.csv").resolve()
    assert len(read_csv(csv_path)) == 2

    xlsx_path = write(df, tmp_path / "out.xlsx")
    assert (
        isinstance(xlsx_path, Path) and xlsx_path == (tmp_path / "out.xlsx").resolve()
    )
    assert len(read_excel(xlsx_path)) == 2

    json_path = write(df, tmp_path / "out.json")
    assert (
        isinstance(json_path, Path) and json_path == (tmp_path / "out.json").resolve()
    )
    assert len(read_json(json_path)) == 2

    nc_path = write(df, tmp_path / "out.nc")
    assert isinstance(nc_path, Path) and nc_path == (tmp_path / "out.nc").resolve()
    assert len(read_netcdf(nc_path)) == 2

    netcdf_path = write(df, tmp_path / "out.netcdf")
    assert (
        isinstance(netcdf_path, Path)
        and netcdf_path == (tmp_path / "out.netcdf").resolve()
    )
    assert len(read_netcdf(netcdf_path)) == 2

    client = _SimpleClient(status_code=201)
    api_result = write(
        df,
        "https://api.example.org/v1/prices",
        client=client,
        token="tok-123",
        timeout_s=5.0,
    )
    assert api_result is True
    assert len(client.post_calls) == 1
    assert client.post_calls[0]["headers"] == {"Authorization": "Bearer tok-123"}
    assert client.post_calls[0]["timeout_s"] == 5.0


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-50")
def test_write_explicit_format_unknown_extension_and_conflicts(tmp_path: Path) -> None:
    """Write supports explicit format for unknown extensions and rejects contradictions."""
    df = pd.DataFrame({"a": [1, 2]})

    # Unknown extension with explicit format="csv" succeeds.
    dat_path = write(df, tmp_path / "export.dat", format="csv", index=True)
    assert isinstance(dat_path, Path)
    assert dat_path.exists()

    # Unknown extension without explicit format -> ValidationError(argument="target").
    with pytest.raises(ValidationError) as exc_unknown:
        write(df, tmp_path / "export.dat")
    assert exc_unknown.value.argument == "target"

    # Contradicting explicit format and known extension -> ValidationError(argument="format").
    with pytest.raises(ValidationError) as exc_conflict:
        write(df, tmp_path / "export.csv", format="json")
    assert exc_conflict.value.argument == "format"

    # Contradicting explicit format and URL -> ValidationError(argument="format").
    with pytest.raises(ValidationError) as exc_url_conflict:
        write(df, "https://api.example.org/v1/items", format="csv")
    assert exc_url_conflict.value.argument == "format"

    # Unsupported URL scheme without format -> ValidationError(argument="target").
    with pytest.raises(ValidationError) as exc_scheme:
        write(df, "ftp://files.example.org/data.csv")
    assert exc_scheme.value.argument == "target"

    # Unsupported URL scheme with format="csv" -> ValidationError(argument="format").
    with pytest.raises(ValidationError) as exc_scheme_fmt:
        write(df, "ftp://files.example.org/data.csv", format="csv")
    assert exc_scheme_fmt.value.argument == "format"

    # Unsupported URL scheme with format="api" delegates to write_api -> ConfigurationError.
    with pytest.raises(ConfigurationError) as exc_ftp_api:
        write(
            df,
            "ftp://files.example.org/data",
            format="api",
            client=_SimpleClient(),
        )
    assert exc_ftp_api.value.key == "url"


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-50")
@pytest.mark.requirement("CC-03")
def test_write_preserves_xls_read_only_error_and_validates_options(
    tmp_path: Path,
) -> None:
    """Write rejects .xls writing, invalid index=True, and misplaced API parameters."""
    df = pd.DataFrame({"a": [1]})

    with pytest.raises(ValidationError) as exc_xls:
        write(df, tmp_path / "legacy.xls")
    assert exc_xls.value.argument == "path"

    # index=True allowed on csv/excel, rejected on json/netcdf/api.
    assert isinstance(write(df, tmp_path / "idx.csv", index=True), Path)
    assert isinstance(write(df, tmp_path / "idx.xlsx", index=True), Path)
    for target, fmt, client in [
        (tmp_path / "idx.json", None, None),
        (tmp_path / "idx.nc", None, None),
        ("https://api.example.org/v1/idx", "api", _SimpleClient()),
    ]:
        with pytest.raises(ValidationError) as exc_idx:
            write(df, target, format=fmt, index=True, client=client)  # type: ignore[arg-type]
        assert exc_idx.value.argument == "index"

    # API parameters rejected on local targets.
    for kwarg, expected_arg in [
        ({"client": _SimpleClient()}, "client"),
        ({"token": "tok"}, "token"),
        ({"timeout_s": 5.0}, "timeout_s"),
    ]:
        with pytest.raises(ValidationError) as exc_api_opt:
            write(df, tmp_path / "local.csv", **kwarg)  # type: ignore[arg-type]
        assert exc_api_opt.value.argument == expected_arg

    # Missing client for API target -> ValidationError(argument="client").
    with pytest.raises(ValidationError) as exc_no_client:
        write(df, "https://api.example.org/v1/items")
    assert exc_no_client.value.argument == "client"

    # HTTP URL target -> ConfigurationError(key="url").
    with pytest.raises(ConfigurationError) as exc_http:
        write(df, "http://api.example.org/v1/items", client=_SimpleClient())
    assert exc_http.value.key == "url"

    # Invalid data / target / format / index types.
    with pytest.raises(ValidationError) as exc_data:
        write({"a": [1]}, tmp_path / "a.csv")  # type: ignore[arg-type]
    assert exc_data.value.argument == "data"

    with pytest.raises(ValidationError) as exc_target:
        write(df, "   ")
    assert exc_target.value.argument == "target"

    with pytest.raises(ValidationError) as exc_fmt:
        write(df, tmp_path / "a.csv", format="parquet")  # type: ignore[arg-type]
    assert exc_fmt.value.argument == "format"

    with pytest.raises(ValidationError) as exc_index_type:
        write(df, tmp_path / "a.csv", index="yes")  # type: ignore[arg-type]
    assert exc_index_type.value.argument == "index"


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-51")
def test_io_info_is_frozen_slotted_dataclass(tmp_path: Path) -> None:
    """IOInfo is immutable (frozen=True) and slotted (slots=True)."""
    target = write_csv(pd.DataFrame({"a": [1]}), tmp_path / "meta.csv")
    meta = info(target)
    assert isinstance(meta, IOInfo)
    assert not hasattr(meta, "__dict__")
    with pytest.raises(dataclasses.FrozenInstanceError):
        meta.n_rows = 999  # type: ignore[misc]


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-51")
def test_info_csv_handles_encodings_multiline_quotes_and_bounded_memory(
    tmp_path: Path,
) -> None:
    """Info inspects CSV encoding, logical multiline records, and streams with bounded memory."""
    cp_file = tmp_path / "quoted.csv"
    cp_file.write_bytes(
        'region;note;price\n"Bénin\nNord";"prix €";250\n"Sud";"ok";300\n'.encode(
            "cp1252"
        )
    )
    meta = info(cp_file)
    assert meta.format == "csv"
    assert meta.path == str(cp_file.resolve())
    assert meta.size_bytes == cp_file.stat().st_size
    assert meta.n_rows == 2
    assert meta.n_cols == 3
    assert meta.columns == ("region", "note", "price")
    assert meta.sheets is None
    assert meta.encoding == "cp1252"

    # Large CSV streaming memory verification (FR-IO-51).
    large_csv = tmp_path / "large.csv"
    with large_csv.open("w", encoding="utf-8", newline="") as handle:
        handle.write("id,crop,market,price_xof_kg,notes\n")
        for idx in range(20_000):
            handle.write(
                f"{idx},maize,parakou,{250 + (idx % 50)},survey_record_payload_{idx:06d}\n"
            )
    file_size = large_csv.stat().st_size
    assert file_size > 800_000

    tracemalloc.start()
    try:
        large_meta = info(large_csv)
        _, peak_bytes = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert large_meta.n_rows == 20_000
    assert large_meta.n_cols == 5
    assert large_meta.columns == ("id", "crop", "market", "price_xof_kg", "notes")
    assert large_meta.encoding == "utf-8"
    assert peak_bytes < file_size


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-51")
def test_info_csv_errors_on_empty_and_malformed_files(tmp_path: Path) -> None:
    """Empty or inconsistent CSV raises DataError in info()."""
    empty = tmp_path / "empty.csv"
    empty.write_bytes(b"")
    with pytest.raises(DataError):
        info(empty)

    bad = tmp_path / "bad.csv"
    bad.write_text("a,b\n1,2\n3,4,5\n", encoding="utf-8")
    with pytest.raises(DataError):
        info(bad)


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-51")
def test_info_excel_xlsx_sheets_shifted_header_and_xls_guard(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Info inspects .xlsx sheets and header auto-detection, and enforces lazy xlrd for .xls."""
    wb = openpyxl.Workbook()
    ws1 = wb.active
    assert ws1 is not None
    ws1.title = "Summary"
    ws1.append(["Title Banner"])
    ws1.append(["crop", "price", "unit"])
    ws1.append(["maize", 250, "kg"])
    ws1.append(["rice", 420, "kg"])
    ws1.append([None, None, None])

    ws2 = wb.create_sheet("Prices")
    ws2.append(["market", "xof"])
    ws2.append(["cotonou", 300])
    xlsx_file = tmp_path / "survey.xlsx"
    wb.save(xlsx_file)
    wb.close()

    meta0 = info(xlsx_file)
    assert meta0.format == "excel"
    assert meta0.sheets == ("Summary", "Prices")
    assert meta0.columns == ("crop", "price", "unit")
    assert meta0.n_rows == 2
    assert meta0.n_cols == 3
    assert meta0.encoding is None

    meta_named = info(xlsx_file, sheet="Prices")
    assert meta_named.columns == ("market", "xof")
    assert meta_named.n_rows == 1
    assert meta_named.n_cols == 2

    with pytest.raises(ValidationError) as exc_sheet:
        info(xlsx_file, sheet="NonExistent")
    assert exc_sheet.value.argument == "sheet"

    # Corrupted .xlsx -> DataError.
    corrupt_xlsx = tmp_path / "corrupt.xlsx"
    corrupt_xlsx.write_bytes(b"not a zip workbook")
    with pytest.raises(DataError):
        info(corrupt_xlsx)

    # .xls without xlrd -> ConfigurationError(key="xlrd", extra="xls").
    fake_xls = tmp_path / "legacy.xls"
    fake_xls.write_bytes(b"dummy xls")
    real_import = importlib.import_module

    def _block_xlrd(name: str, *args: Any, **kwargs: Any) -> Any:
        if name == "xlrd":
            raise ImportError("blocked xlrd")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(importlib, "import_module", _block_xlrd)
    with pytest.raises(ConfigurationError) as exc_xls:
        info(fake_xls)
    assert exc_xls.value.key == "xlrd"
    assert exc_xls.value.extra == "xls"


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-51")
def test_info_json_and_netcdf_without_materializing_netcdf_arrays(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Info returns accurate JSON and NetCDF metadata without calling Dataset.load()."""
    json_file = tmp_path / "nested.json"
    json_file.write_text(
        '[{"crop": "maize", "loc": {"lat": 9.3}}, {"crop": "rice", "loc": {"lat": 6.4}}]',
        encoding="utf-8",
    )
    jmeta = info(json_file)
    assert jmeta.format == "json"
    assert jmeta.n_rows == 2
    assert jmeta.n_cols == 2
    assert jmeta.columns == ("crop", "loc.lat")
    assert jmeta.encoding == "utf-8"
    assert jmeta.sheets is None

    nc_df = pd.DataFrame(
        {
            "lat": [6.5, 6.5, 9.5, 9.5],
            "lon": [2.0, 2.5, 2.0, 2.5],
            "rain_mm": [10.0, 12.0, 8.0, 15.0],
        }
    )
    nc_file = write_netcdf(nc_df, tmp_path / "grid.nc", index_cols=["lat", "lon"])

    import xarray as xr

    def _forbid_load(self: Any) -> Any:
        raise AssertionError("info() must not call Dataset.load() on NetCDF files")

    monkeypatch.setattr(xr.Dataset, "load", _forbid_load)
    nmeta = info(nc_file)
    assert nmeta.format == "netcdf"
    assert nmeta.n_rows == 4
    assert nmeta.n_cols == 3
    assert nmeta.columns == ("lat", "lon", "rain_mm")
    assert nmeta.sheets is None
    assert nmeta.encoding is None

    # Corrupted NetCDF -> DataError.
    corrupt_nc = tmp_path / "broken.nc"
    corrupt_nc.write_bytes(b"not a netcdf file")
    with pytest.raises(DataError):
        info(corrupt_nc)

    # Empty NetCDF dataset (0 data variables) -> DataError.
    empty_nc = tmp_path / "empty.nc"
    xr.Dataset(coords={"x": [1, 2]}).to_netcdf(empty_nc, engine="netcdf4")
    with pytest.raises(DataError):
        info(empty_nc)


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-51")
@pytest.mark.requirement("CC-03")
@pytest.mark.use_case("UC-10")
def test_info_rejects_urls_unknown_extensions_invalid_sheet_and_missing_files(
    tmp_path: Path,
) -> None:
    """Info enforces local-only paths, valid extensions, sheet rules, and file existence."""
    with pytest.raises(ValidationError) as exc_url:
        info("https://api.example.org/v1/prices")
    assert exc_url.value.argument == "path"

    with pytest.raises(ValidationError) as exc_type:
        info(123)  # type: ignore[arg-type]
    assert exc_type.value.argument == "path"

    unknown = tmp_path / "data.parquet"
    unknown.write_text("x", encoding="utf-8")
    with pytest.raises(ValidationError) as exc_ext:
        info(unknown)
    assert exc_ext.value.argument == "path"

    csv_file = write_csv(pd.DataFrame({"a": [1]}), tmp_path / "ok.csv")
    with pytest.raises(ValidationError) as exc_sheet_non_excel:
        info(csv_file, sheet=1)
    assert exc_sheet_non_excel.value.argument == "sheet"

    with pytest.raises(ValidationError) as exc_sheet_bool:
        info(csv_file, sheet=True)  # type: ignore[arg-type]
    assert exc_sheet_bool.value.argument == "sheet"

    with pytest.raises(SourceUnavailableError):
        info(tmp_path / "does_not_exist.csv")

    dir_csv = tmp_path / "folder.csv"
    dir_csv.mkdir()
    with pytest.raises(SourceUnavailableError):
        info(dir_csv)


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-52")
def test_ping_local_files_https_urls_and_non_https_schemes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ping returns bool without raising for missing/unreachable sources and validates args."""
    existing = tmp_path / "data.csv"
    existing.write_text("a\n1\n", encoding="utf-8")
    assert ping(existing) is True
    assert ping(tmp_path / "missing.csv") is False
    assert ping(tmp_path) is False

    # Unreadable file (OSError on open) -> False.
    real_open = Path.open

    def _fail_open(self: Path, *args: Any, **kwargs: Any) -> Any:
        if self == existing:
            raise PermissionError("denied")
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", _fail_open)
    assert ping(existing) is False
    monkeypatch.setattr(Path, "open", real_open)

    # HTTPS reachable -> True; expected_content_type=None; token in header; timeout forwarded.
    ok_client = _SimpleClient(status_code=204)
    assert (
        ping(
            "https://api.example.org/health",
            client=ok_client,
            token="ping-tok",
            timeout_s=3.5,
        )
        is True
    )
    assert len(ok_client.get_calls) == 1
    assert ok_client.get_calls[0]["expected_content_type"] is None
    assert ok_client.get_calls[0]["headers"] == {"Authorization": "Bearer ping-tok"}
    assert ok_client.get_calls[0]["timeout_s"] == 3.5

    # HTTPS non-2xx / SourceUnavailableError / TimeoutError / hostless -> False.
    assert (
        ping("https://api.example.org/down", client=_SimpleClient(status_code=503))
        is False
    )
    assert (
        ping(
            "https://api.example.org/down",
            client=_SimpleClient(
                error=SourceUnavailableError("down", source="api.example.org")
            ),
        )
        is False
    )
    assert (
        ping(
            "https://api.example.org/down",
            client=_SimpleClient(error=TimeoutError("timeout")),
        )
        is False
    )
    assert ping("https:///no-host", client=_SimpleClient()) is False
    assert (
        ping("https://api.example.org:99999/bad-port", client=_SimpleClient()) is False
    )

    malformed_spy = _SimpleClient(status_code=200)
    assert ping("https://[", client=malformed_spy) is False
    assert not malformed_spy.get_calls

    # Valid client passed with local path succeeds without network call; invalid client raises.
    local_spy = _SimpleClient(status_code=200)
    assert ping(existing, client=local_spy) is True
    assert not local_spy.get_calls

    with pytest.raises(ValidationError) as exc_local_client:
        ping(existing, client=object())  # type: ignore[arg-type]
    assert exc_local_client.value.argument == "client"

    with pytest.raises(ValidationError) as exc_http_client:
        ping("http://api.example.org/health", client=object())  # type: ignore[arg-type]
    assert exc_http_client.value.argument == "client"

    # Non-HTTPS URLs -> False with ZERO network calls.
    spy_client = _SimpleClient(status_code=200)
    for blocked in (
        "http://api.example.org/health",
        "ftp://example.org/f",
        "file:///etc/hosts",
    ):
        assert ping(blocked, client=spy_client) is False
    assert not spy_client.get_calls

    # Validation errors are not swallowed.
    with pytest.raises(ValidationError) as exc_no_client:
        ping("https://api.example.org/health")
    assert exc_no_client.value.argument == "client"

    with pytest.raises(ValidationError) as exc_blank:
        ping("   ")
    assert exc_blank.value.argument == "source"

    with pytest.raises(ValidationError) as exc_tok:
        ping("https://api.example.org/health", client=ok_client, token="  ")
    assert exc_tok.value.argument == "token"

    with pytest.raises(ValidationError) as exc_to:
        ping("https://api.example.org/health", client=ok_client, timeout_s=-1.0)
    assert exc_to.value.argument == "timeout_s"


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-50")
def test_write_helpers_work_with_write_json_and_write_excel(tmp_path: Path) -> None:
    """Sanity check that dispatch results match direct writer outputs."""
    df = pd.DataFrame({"k": ["x", "y"], "v": [1, 2]})
    direct_json = write_json(df, tmp_path / "direct.json")
    dispatch_json = write(df, tmp_path / "dispatch.json")
    assert isinstance(dispatch_json, Path)
    assert direct_json.read_bytes() == dispatch_json.read_bytes()

    direct_xlsx = write_excel(df, tmp_path / "direct.xlsx")
    dispatch_xlsx = write(df, tmp_path / "dispatch.xlsx")
    assert isinstance(dispatch_xlsx, Path)
    pd.testing.assert_frame_equal(read_excel(direct_xlsx), read_excel(dispatch_xlsx))


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-51")
@pytest.mark.requirement("CC-01")
def test_info_csv_blank_lines_malformed_quotes_and_oserror(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Info skips empty CSV rows, rejects malformed quotes, and surfaces OSError cleanly."""
    csv_with_blanks = tmp_path / "with_blanks.csv"
    csv_with_blanks.write_text(
        "crop,price\nmaize,250\n\nrice,420\n\n", encoding="utf-8"
    )
    meta = info(csv_with_blanks)
    assert meta.format == "csv"
    assert meta.n_rows == 2
    assert meta.n_cols == 2

    malformed = tmp_path / "malformed_quote.csv"
    malformed.write_text('crop,price\n"unclosed,250\n', encoding="utf-8")
    with pytest.raises(DataError):
        info(malformed)

    # Simulate OSError when opening the CSV for streaming after dialect detection.
    real_open = Path.open
    open_count = 0

    def _fail_third_open(self: Path, *args: Any, **kwargs: Any) -> Any:
        nonlocal open_count
        if self == csv_with_blanks:
            open_count += 1
            if open_count >= 3:
                raise OSError("disk read failure")
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", _fail_third_open)
    with pytest.raises(SourceUnavailableError):
        info(csv_with_blanks)


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-51")
@pytest.mark.requirement("CC-01")
def test_info_excel_streaming_beyond_header_scan_and_oserror(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Info streams large .xlsx sheets past header scan window, pads wider rows, and maps OSError."""
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Large"
    ws.append(["crop", "price"])
    for idx in range(60):
        if idx == 35:
            ws.append([None, None])
        else:
            ws.append([f"crop_{idx}", 100 + idx])
    # Add a trailing row wider than the header beyond the 50-row scan window.
    ws.append(["extra_crop", 999, "extra_col_value"])

    xlsx_path = tmp_path / "wide_stream.xlsx"
    wb.save(xlsx_path)
    wb.close()

    meta = info(xlsx_path)
    assert meta.format == "excel"
    assert meta.n_rows == 61
    assert meta.n_cols == 3
    assert meta.columns is not None and len(meta.columns) == 3

    def _fail_load_workbook(*args: Any, **kwargs: Any) -> Any:
        raise OSError("cannot open workbook")

    monkeypatch.setattr(openpyxl, "load_workbook", _fail_load_workbook)
    with pytest.raises(SourceUnavailableError):
        info(xlsx_path)


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-51")
@pytest.mark.requirement("CC-01")
def test_info_netcdf_permission_error_and_stat_oserror(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Info maps NetCDF PermissionError and Path.stat OSError to SourceUnavailableError."""
    import xarray as xr

    nc_path = write_netcdf(
        pd.DataFrame({"lat": [6.5, 9.5], "rain_mm": [10.0, 12.0]}),
        tmp_path / "perm.nc",
        index_cols=["lat"],
    )

    def _deny_dataset(*args: Any, **kwargs: Any) -> Any:
        raise PermissionError("permission denied")

    with monkeypatch.context() as ctx:
        ctx.setattr(xr, "open_dataset", _deny_dataset)
        with pytest.raises(SourceUnavailableError):
            info(nc_path)

    real_stat = Path.stat

    def _fail_stat(self: Path, *args: Any, **kwargs: Any) -> Any:
        if self == nc_path:
            raise OSError("stat failed")
        return real_stat(self, *args, **kwargs)

    with monkeypatch.context() as ctx:
        ctx.setattr(Path, "stat", _fail_stat)
        with pytest.raises(SourceUnavailableError):
            info(nc_path)
