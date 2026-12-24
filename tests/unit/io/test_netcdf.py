"""Unit tests for ``kadi.io.netcdf`` (FR-IO-30 to FR-IO-33, CC-12, CC-14)."""

from __future__ import annotations

import inspect
import sys
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

import kadi.io
from kadi.errors import (
    ConfigurationError,
    DataError,
    SourceUnavailableError,
    ValidationError,
)
from kadi.io import read_netcdf, write_netcdf


class _CustomPath:
    """Minimal ``os.PathLike[str]`` wrapper for PathInput contract tests."""

    def __init__(self, target: Path) -> None:
        self._target = target

    def __fspath__(self) -> str:
        return str(self._target)


def _create_sample_nc(
    path: Path,
    *,
    lat_desc: bool = False,
    lon_desc: bool = False,
    lat_name: str = "lat",
    lon_name: str = "lon",
    include_second_var: bool = True,
) -> Path:
    """Create a synthetic 3D ``time x lat x lon`` NetCDF fixture via xarray."""
    import xarray as xr

    times = pd.date_range("2026-06-01", periods=3, freq="D")
    lats = np.array(
        [11.0, 9.0, 7.0] if lat_desc else [7.0, 9.0, 11.0], dtype=np.float64
    )
    lons = np.array([3.5, 2.0, 1.0] if lon_desc else [1.0, 2.0, 3.5], dtype=np.float64)

    rain = np.arange(3 * 3 * 3, dtype=np.float64).reshape(3, 3, 3)
    rain[0, 1, 1] = np.nan

    data_vars: dict[str, Any] = {
        "precip_mm": (("time", lat_name, lon_name), rain),
    }
    if include_second_var:
        temp = 25.0 + np.arange(3 * 3 * 3, dtype=np.float64).reshape(3, 3, 3) * 0.5
        data_vars["temp_c"] = (("time", lat_name, lon_name), temp)

    ds = xr.Dataset(
        data_vars,
        coords={"time": times, lat_name: lats, lon_name: lons},
    )
    ds.to_netcdf(path, engine="netcdf4")
    ds.close()
    return path


# ---------------------------------------------------------------------------
# Public API surface & signatures
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("CC-11")
def test_netcdf_public_exports_and_explicit_signatures() -> None:
    """kadi.io exports read_netcdf and write_netcdf with zero **kwargs."""
    for name in ("read_netcdf", "write_netcdf"):
        assert name in kadi.io.__all__
    assert not hasattr(kadi.io, "NetCDFSource")
    assert not hasattr(kadi.io, "NetCDFDataSource")
    assert not hasattr(kadi.io, "read_api")

    for fn in (read_netcdf, write_netcdf):
        sig = inspect.signature(fn)
        for param in sig.parameters.values():
            assert param.kind != inspect.Parameter.VAR_KEYWORD


# ---------------------------------------------------------------------------
# FR-IO-30 & ADR-0009: lazy dependency guards (xarray and netCDF4)
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-30")
@pytest.mark.requirement("CC-04")
@pytest.mark.use_case("UC-9")
@pytest.mark.parametrize("missing_pkg", ["xarray", "netCDF4"])
def test_missing_netcdf_dependency_raises_configuration_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    missing_pkg: str,
) -> None:
    """Missing xarray or netCDF4 raises ConfigurationError with key and extra."""
    target = tmp_path / "sample.nc"
    monkeypatch.setitem(sys.modules, missing_pkg, None)

    with pytest.raises(ConfigurationError) as err_read:
        read_netcdf(target)
    assert err_read.value.key == missing_pkg
    assert err_read.value.extra == "geospatial"

    with pytest.raises(ConfigurationError) as err_write:
        write_netcdf(pd.DataFrame({"rain_mm": [1.0]}), target)
    assert err_write.value.key == missing_pkg
    assert err_write.value.extra == "geospatial"


# ---------------------------------------------------------------------------
# FR-IO-31: basic tabular reading, multi-variable policy, resource closure
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-31")
def test_read_netcdf_multi_variable_single_variable_and_global_extent(
    tmp_path: Path,
) -> None:
    """Preserve all variables when variable=None, no Benin default bbox, RangeIndex."""
    nc_path = _create_sample_nc(tmp_path / "weather.nc")

    df_all = read_netcdf(_CustomPath(nc_path))
    assert list(df_all.columns) == ["time", "lat", "lon", "precip_mm", "temp_c"]
    assert isinstance(df_all.index, pd.RangeIndex)
    assert len(df_all) == 27
    assert int(df_all["precip_mm"].isna().sum()) == 1

    df_single = read_netcdf(nc_path, variable="temp_c")
    assert list(df_single.columns) == ["time", "lat", "lon", "temp_c"]
    assert "precip_mm" not in df_single.columns
    assert len(df_single) == 27

    # File can be deleted immediately after read_netcdf (materialized & closed).
    nc_path.unlink()
    assert df_all["temp_c"].mean() > 25.0

    # Global coordinates outside Benin are preserved when bounds are None.
    import xarray as xr

    global_nc = tmp_path / "global.netcdf"
    ds_global = xr.Dataset(
        {"Temp_K": (("lat", "lon"), np.array([[290.0, 295.0]]))},
        coords={"lat": [45.0], "lon": [-75.0, 120.0]},
    )
    ds_global.to_netcdf(global_nc, engine="netcdf4")
    ds_global.close()

    df_global = read_netcdf(global_nc)
    # Source column name preserved verbatim (no automatic snake_case).
    assert list(df_global.columns) == ["lat", "lon", "Temp_K"]
    assert df_global["lon"].tolist() == [-75.0, 120.0]


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-31")
def test_read_netcdf_dataset_errors_and_guaranteed_close(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Handle unknown variable, zero-variable datasets, and guarantee dataset close."""
    import xarray as xr

    nc_path = _create_sample_nc(tmp_path / "multi.nc")
    with pytest.raises(ValidationError) as err_var:
        read_netcdf(nc_path, variable="unknown_var")
    assert err_var.value.argument == "variable"

    empty_vars_nc = tmp_path / "no_vars.nc"
    ds_empty = xr.Dataset(coords={"lat": [7.0, 9.0]})
    ds_empty.to_netcdf(empty_vars_nc, engine="netcdf4")
    ds_empty.close()
    with pytest.raises(DataError):
        read_netcdf(empty_vars_nc)

    # Verify close() is invoked even when an error occurs inside the context.
    closed_calls: list[bool] = []
    orig_close = xr.Dataset.close

    def _tracked_close(self: Any) -> None:
        closed_calls.append(True)
        orig_close(self)

    monkeypatch.setattr(xr.Dataset, "close", _tracked_close)
    with pytest.raises(ValidationError):
        read_netcdf(nc_path, variable="does_not_exist")
    assert closed_calls == [True]


# ---------------------------------------------------------------------------
# FR-IO-32: spatial slicing (ascending, descending, aliases, edge errors)
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-32")
@pytest.mark.parametrize(
    ("lat_desc", "lon_desc", "lat_name", "lon_name"),
    [
        (False, False, "lat", "lon"),
        (True, False, "lat", "lon"),
        (False, True, "latitude", "longitude"),
        (True, True, "Latitude", "Longitude"),
    ],
)
def test_read_netcdf_spatial_slicing_ascending_and_descending(
    tmp_path: Path,
    lat_desc: bool,
    lon_desc: bool,
    lat_name: str,
    lon_name: str,
) -> None:
    """Spatial slicing is inclusive and preserves order on ascending and descending axes."""
    nc_path = _create_sample_nc(
        tmp_path / f"grid_{lat_desc}_{lon_desc}.nc",
        lat_desc=lat_desc,
        lon_desc=lon_desc,
        lat_name=lat_name,
        lon_name=lon_name,
    )

    df = read_netcdf(
        nc_path,
        variable="precip_mm",
        lat_bounds=(7.0, 9.0),
        lon_bounds=(2.0, 3.5),
    )
    assert set(df[lat_name].unique()) == {7.0, 9.0}
    assert set(df[lon_name].unique()) == {2.0, 3.5}
    expected_lat_order = [9.0, 7.0] if lat_desc else [7.0, 9.0]
    first_time = df[df["time"] == df["time"].iloc[0]]
    assert list(dict.fromkeys(first_time[lat_name].tolist())) == expected_lat_order

    # Out-of-range spatial bounds return an empty DataFrame with expected columns.
    df_empty = read_netcdf(nc_path, variable="precip_mm", lat_bounds=(50.0, 60.0))
    assert len(df_empty) == 0
    assert list(df_empty.columns) == ["time", lat_name, lon_name, "precip_mm"]
    assert isinstance(df_empty.index, pd.RangeIndex)


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-32")
def test_read_netcdf_spatial_coordinate_edge_errors(tmp_path: Path) -> None:
    """Reject missing/projected/ambiguous/2D/non-monotonic coords when slicing."""
    import xarray as xr

    # Projected x/y coordinates are NOT inferred as WGS84 lat/lon.
    proj_nc = tmp_path / "projected.nc"
    ds_proj = xr.Dataset(
        {"val": (("y", "x"), np.ones((2, 2)))},
        coords={"y": [100.0, 200.0], "x": [300.0, 400.0]},
    )
    ds_proj.to_netcdf(proj_nc, engine="netcdf4")
    ds_proj.close()
    assert len(read_netcdf(proj_nc)) == 4
    with pytest.raises(DataError):
        read_netcdf(proj_nc, lat_bounds=(0.0, 250.0))
    with pytest.raises(DataError):
        read_netcdf(proj_nc, lon_bounds=(0.0, 500.0))

    # Ambiguous lat + latitude coordinates.
    amb_nc = tmp_path / "ambiguous.nc"
    ds_amb = xr.Dataset(
        {"val": (("lat",), [1.0, 2.0])},
        coords={"lat": [7.0, 9.0], "latitude": ("lat", [7.0, 9.0])},
    )
    ds_amb.to_netcdf(amb_nc, engine="netcdf4")
    ds_amb.close()
    with pytest.raises(DataError):
        read_netcdf(amb_nc, lat_bounds=(6.0, 10.0))

    # Multidimensional 2D latitude coordinate.
    curv_nc = tmp_path / "curvilinear.nc"
    ds_curv = xr.Dataset(
        {"val": (("y", "x"), np.ones((2, 2)))},
        coords={"lat": (("y", "x"), [[7.0, 7.1], [9.0, 9.1]])},
    )
    ds_curv.to_netcdf(curv_nc, engine="netcdf4")
    ds_curv.close()
    with pytest.raises(DataError):
        read_netcdf(curv_nc, lat_bounds=(6.0, 10.0))

    # Non-monotonic and duplicated latitude coordinates.
    for name, bad_lats in (
        ("non_mono.nc", [7.0, 11.0, 9.0]),
        ("dup_lat.nc", [7.0, 9.0, 9.0]),
    ):
        p = tmp_path / name
        ds_bad = xr.Dataset(
            {"val": (("lat",), [1.0, 2.0, 3.0])},
            coords={"lat": bad_lats},
        )
        ds_bad.to_netcdf(p, engine="netcdf4")
        ds_bad.close()
        with pytest.raises(DataError):
            read_netcdf(p, lat_bounds=(7.0, 10.0))


# ---------------------------------------------------------------------------
# FR-IO-33 & CC-12: temporal UTC slicing and calendar validation
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-33")
@pytest.mark.requirement("CC-12")
def test_read_netcdf_time_bounds_utc_and_calendar_errors(tmp_path: Path) -> None:
    """Slice time inclusively across ISO, date, naive UTC, and tz-aware inputs."""
    nc_path = _create_sample_nc(tmp_path / "time_grid.nc")

    # ISO string bounds.
    df_iso = read_netcdf(
        nc_path,
        variable="precip_mm",
        time_bounds=("2026-06-01", "2026-06-02"),
    )
    assert len(df_iso["time"].unique()) == 2

    # date + naive datetime interpreted as UTC.
    df_dt = read_netcdf(
        nc_path,
        variable="precip_mm",
        time_bounds=(date(2026, 6, 2), datetime(2026, 6, 3, 0, 0)),
    )
    assert len(df_dt["time"].unique()) == 2

    # Non-UTC offset: 2026-06-02T02:00:00+02:00 == 2026-06-02T00:00:00Z.
    tz_plus2 = timezone(timedelta(hours=2))
    df_tz = read_netcdf(
        nc_path,
        variable="precip_mm",
        time_bounds=(
            datetime(2026, 6, 2, 2, 0, tzinfo=tz_plus2),
            datetime(2026, 6, 2, 0, 0, tzinfo=UTC),
        ),
    )
    assert len(df_tz["time"].unique()) == 1
    assert pd.Timestamp(df_tz["time"].iloc[0]) == pd.Timestamp("2026-06-02")

    # Out-of-range time returns empty DataFrame with expected columns.
    df_out = read_netcdf(
        nc_path,
        variable="precip_mm",
        time_bounds=("2025-01-01", "2025-01-31"),
    )
    assert len(df_out) == 0
    assert list(df_out.columns) == ["time", "lat", "lon", "precip_mm"]

    # Missing time coordinate raises DataError when time_bounds is provided.
    import xarray as xr

    no_time = tmp_path / "no_time.nc"
    ds_nt = xr.Dataset({"v": (("lat",), [1.0, 2.0])}, coords={"lat": [7.0, 9.0]})
    ds_nt.to_netcdf(no_time, engine="netcdf4")
    ds_nt.close()
    with pytest.raises(DataError):
        read_netcdf(no_time, time_bounds=("2026-01-01", "2026-12-31"))

    # Non-datetime64 time coordinate (e.g., integer day index) raises DataError.
    int_time = tmp_path / "int_time.nc"
    ds_it = xr.Dataset({"v": (("time",), [1.0, 2.0])}, coords={"time": [1, 2]})
    ds_it.to_netcdf(int_time, engine="netcdf4")
    ds_it.close()
    with pytest.raises(DataError):
        read_netcdf(int_time, time_bounds=("2026-01-01", "2026-12-31"))


# ---------------------------------------------------------------------------
# CC-14: write_netcdf (index_cols, dtypes, atomicity, non-mutation)
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-30")
@pytest.mark.requirement("CC-14")
def test_write_netcdf_default_row_dim_and_explicit_index_cols(
    tmp_path: Path,
) -> None:
    """Write with index_cols=None and explicit index_cols, preserving dtypes & non-mutation."""
    df_plain = pd.DataFrame(
        {
            "station": ["Cotonou", "Parakou"],
            "rain_mm": [12.5, np.nan],
            "count": pd.Series([3, pd.NA], dtype="Int64"),
            "wet": [True, False],
            "flag_na": pd.Series([True, pd.NA], dtype="boolean"),
            "py_date": pd.Series([date(2026, 6, 1), None], dtype=object),
            "observed_at": pd.to_datetime(
                ["2026-06-01T00:00:00Z", "2026-06-02T00:00:00Z"]
            ),
        },
        index=pd.Index(["a", "b"], name="ignored_idx"),
    )
    snapshot = df_plain.copy(deep=True)

    out_plain = write_netcdf(df_plain, tmp_path / "sub" / "plain.nc")
    assert out_plain == (tmp_path / "sub" / "plain.nc").resolve()
    pd.testing.assert_frame_equal(df_plain, snapshot)

    reloaded_plain = read_netcdf(out_plain)
    assert list(reloaded_plain.columns) == [
        "row",
        "station",
        "rain_mm",
        "count",
        "wet",
        "flag_na",
        "py_date",
        "observed_at",
    ]
    assert reloaded_plain["row"].tolist() == [0, 1]
    assert reloaded_plain["station"].tolist() == ["Cotonou", "Parakou"]
    assert reloaded_plain.loc[0, "rain_mm"] == pytest.approx(12.5)
    assert pd.isna(reloaded_plain.loc[1, "rain_mm"])
    assert pd.isna(reloaded_plain.loc[1, "count"])
    assert reloaded_plain["wet"].tolist() == [True, False]

    # Explicit multi-column index_cols -> dimensions/coordinates + data variable.
    df_grid = pd.DataFrame(
        {
            "time": pd.to_datetime(
                ["2026-06-01", "2026-06-01", "2026-06-02", "2026-06-02"]
            ),
            "lat": [7.0, 9.0, 7.0, 9.0],
            "precip_mm": [5.0, 10.0, 0.0, 2.5],
        }
    )
    out_grid = write_netcdf(
        df_grid,
        tmp_path / "grid.netcdf",
        index_cols=("time", "lat"),
    )
    assert out_grid.suffix == ".netcdf"
    reloaded_grid = read_netcdf(
        out_grid,
        lat_bounds=(7.0, 7.0),
        time_bounds=("2026-06-01", "2026-06-01"),
    )
    assert len(reloaded_grid) == 1
    assert reloaded_grid.loc[0, "precip_mm"] == pytest.approx(5.0)

    # Zero-row typed DataFrame writes a valid 0-length NetCDF dataset.
    df_zero = pd.DataFrame({"rain_mm": pd.Series([], dtype="float64")})
    out_zero = write_netcdf(df_zero, tmp_path / "zero.nc")
    reloaded_zero = read_netcdf(out_zero)
    assert len(reloaded_zero) == 0
    assert list(reloaded_zero.columns) == ["row", "rain_mm"]


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-30")
@pytest.mark.requirement("CC-01")
@pytest.mark.requirement("CC-03")
def test_netcdf_validation_data_and_atomic_os_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Validate arguments before side effects, reject bad schemas, preserve target on failure."""
    good_nc = _create_sample_nc(tmp_path / "good.nc")
    df_ok = pd.DataFrame({"v": [1.0, 2.0]})

    # Bad paths and extensions.
    for bad_path in ("", "   ", 123, tmp_path / "file.csv", tmp_path / "noext"):
        with pytest.raises(ValidationError) as err_r:
            read_netcdf(bad_path)  # type: ignore[arg-type]
        assert err_r.value.argument == "path"
        with pytest.raises(ValidationError) as err_w:
            write_netcdf(df_ok, bad_path)  # type: ignore[arg-type]
        assert err_w.value.argument == "path"

    # Bad read_netcdf arguments.
    for bad_var in ("", "   ", 123):
        with pytest.raises(ValidationError) as err_v:
            read_netcdf(good_nc, variable=bad_var)  # type: ignore[arg-type]
        assert err_v.value.argument == "variable"

    for bad_bounds in (
        (10.0, 5.0),
        (1.0,),
        (True, 2.0),
        (float("nan"), 2.0),
        (0.0, float("inf")),
        "1,2",
    ):
        with pytest.raises(ValidationError) as err_lat:
            read_netcdf(good_nc, lat_bounds=bad_bounds)  # type: ignore[arg-type]
        assert err_lat.value.argument == "lat_bounds"

    for bad_t in (
        ("2026-06-05", "2026-06-01"),
        ("not-a-date", "2026-06-01"),
        ("", "2026-06-01"),
        (True, "2026-06-01"),
        ("2026-06-01",),
    ):
        with pytest.raises(ValidationError) as err_t:
            read_netcdf(good_nc, time_bounds=bad_t)  # type: ignore[arg-type]
        assert err_t.value.argument == "time_bounds"

    # Missing file, directory, and corrupted file.
    missing = tmp_path / "absent.nc"
    with pytest.raises(SourceUnavailableError) as err_miss:
        read_netcdf(missing)
    assert err_miss.value.source == str(missing)

    dir_nc = tmp_path / "dir.nc"
    dir_nc.mkdir()
    with pytest.raises(SourceUnavailableError):
        read_netcdf(dir_nc)
    with pytest.raises(SourceUnavailableError):
        write_netcdf(df_ok, dir_nc)

    corrupt = tmp_path / "corrupt.nc"
    corrupt.write_bytes(b"not a valid netcdf binary payload")
    with pytest.raises(DataError):
        read_netcdf(corrupt)

    # write_netcdf validation & schema errors.
    with pytest.raises(ValidationError) as err_data:
        write_netcdf({"v": [1.0]}, tmp_path / "out.nc")  # type: ignore[arg-type]
    assert err_data.value.argument == "data"

    with pytest.raises(ValidationError) as err_cp:
        write_netcdf(df_ok, tmp_path / "out.nc", create_parents="yes")  # type: ignore[arg-type]
    assert err_cp.value.argument == "create_parents"

    for bad_ic in ("v", [], ["v", "v"], ["missing"], ["v"]):
        with pytest.raises(ValidationError) as err_ic:
            write_netcdf(df_ok, tmp_path / "out.nc", index_cols=bad_ic)  # type: ignore[arg-type]
        assert err_ic.value.argument == "index_cols"

    for bad_df, ic in (
        (pd.DataFrame(), None),
        (pd.DataFrame({"row": [1, 2]}), None),
        (pd.DataFrame([[1, 2]], columns=["a", "a"]), None),
        (pd.DataFrame({"obj": [{"k": 1}, {"k": 2}]}), None),
        (pd.DataFrame({"lat": [7.0, 7.0], "v": [1.0, 2.0]}), ("lat",)),
        (pd.DataFrame({"lat": [7.0, np.nan], "v": [1.0, 2.0]}), ("lat",)),
    ):
        with pytest.raises(DataError):
            write_netcdf(bad_df, tmp_path / "bad_schema.nc", index_cols=ic)

    # create_parents=False with absent parent raises SourceUnavailableError.
    no_parent = tmp_path / "absent_parent" / "out.nc"
    with pytest.raises(SourceUnavailableError):
        write_netcdf(df_ok, no_parent, create_parents=False)
    assert not no_parent.parent.exists()

    # Atomic replace failure preserves existing file and cleans up temp file.
    existing = tmp_path / "existing.nc"
    write_netcdf(pd.DataFrame({"v": [99.0]}), existing)

    def _fail_replace(src: object, dst: object) -> None:
        raise PermissionError("replace denied")

    monkeypatch.setattr("kadi.io.netcdf.os.replace", _fail_replace)
    with pytest.raises(SourceUnavailableError) as err_rep:
        write_netcdf(df_ok, existing)
    assert isinstance(err_rep.value.__cause__, PermissionError)
    assert read_netcdf(existing)["v"].tolist() == [99.0]
    tmp_leftovers = [
        p for p in tmp_path.iterdir() if p.name.startswith(".existing.nc.")
    ]
    assert tmp_leftovers == []


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-30")
@pytest.mark.requirement("CC-14")
def test_write_and_read_netcdf_preserves_missing_strings_distinct_from_empty(
    tmp_path: Path,
) -> None:
    """Missing strings (None / pd.NA) stay missing and never collapse into ''."""
    df = pd.DataFrame(
        {
            "str_dtype": pd.Series(
                ["", pd.NA, "Cotonou", "__kadi_na__"], dtype="string"
            ),
            "obj_dtype": pd.Series(["", None, pd.NA, "Parakou"], dtype=object),
        }
    )
    out = write_netcdf(df, tmp_path / "strings_na.nc")
    reloaded = read_netcdf(out)

    assert reloaded.loc[0, "str_dtype"] == ""
    assert pd.isna(reloaded.loc[1, "str_dtype"])
    assert reloaded.loc[2, "str_dtype"] == "Cotonou"
    assert reloaded.loc[3, "str_dtype"] == "__kadi_na__"

    assert reloaded.loc[0, "obj_dtype"] == ""
    assert pd.isna(reloaded.loc[1, "obj_dtype"])
    assert pd.isna(reloaded.loc[2, "obj_dtype"])
    assert reloaded.loc[3, "obj_dtype"] == "Parakou"

    # Explicit all-NA StringDtype column stays a NetCDF4 string variable (not float64).
    import netCDF4

    all_na_str_df = pd.DataFrame(
        {"all_na_str": pd.Series([pd.NA, pd.NA], dtype="string")}
    )
    out_all_na = write_netcdf(all_na_str_df, tmp_path / "all_na_str.nc")
    with netCDF4.Dataset(out_all_na) as nc_handle:
        assert nc_handle.variables["all_na_str"].dtype is str
    reloaded_all_na = read_netcdf(out_all_na)
    assert bool(reloaded_all_na["all_na_str"].isna().all())


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-30")
@pytest.mark.requirement("CC-14")
def test_write_and_read_netcdf_preserves_nullable_int64_and_uint64_above_2_53(
    tmp_path: Path,
) -> None:
    """Int64 and UInt64 values > 2**53 with pd.NA round-trip with exact precision."""
    big_int = 9007199254740993  # 2**53 + 1 (not exactly representable in float64)
    max_i64 = (1 << 63) - 1
    big_uint = (1 << 64) - 2

    df = pd.DataFrame(
        {
            "signed_big": pd.Series([big_int, pd.NA, max_i64], dtype="Int64"),
            "unsigned_big": pd.Series([big_int, pd.NA, big_uint], dtype="UInt64"),
        }
    )
    out = write_netcdf(df, tmp_path / "big_ints.nc")
    reloaded = read_netcdf(out)

    assert reloaded["signed_big"].dtype == pd.Int64Dtype()
    assert reloaded.loc[0, "signed_big"] == big_int
    assert pd.isna(reloaded.loc[1, "signed_big"])
    assert reloaded.loc[2, "signed_big"] == max_i64

    assert reloaded["unsigned_big"].dtype == pd.UInt64Dtype()
    assert reloaded.loc[0, "unsigned_big"] == big_int
    assert pd.isna(reloaded.loc[1, "unsigned_big"])
    assert reloaded.loc[2, "unsigned_big"] == big_uint

    # Exhausted Int8 domain (all 256 values + pd.NA) has no free sentinel -> DataError.
    full_i8 = pd.DataFrame(
        {"tiny": pd.Series([*range(-128, 128), pd.NA], dtype="Int8")}
    )
    with pytest.raises(DataError):
        write_netcdf(full_i8, tmp_path / "exhausted_i8.nc")

    # Exact gap search finds a free sentinel even when > 1024 values occupy both ends.
    occupied_edges = [*range(-32768, -32768 + 1500), *range(32767 - 1500, 32768), pd.NA]
    wide_i16 = pd.DataFrame({"edge_heavy": pd.Series(occupied_edges, dtype="Int16")})
    out_i16 = write_netcdf(wide_i16, tmp_path / "edge_heavy_i16.nc")
    reloaded_i16 = read_netcdf(out_i16)
    assert int(reloaded_i16["edge_heavy"].isna().sum()) == 1
    assert int(reloaded_i16["edge_heavy"].iloc[0]) == -32768
    assert int(reloaded_i16["edge_heavy"].iloc[-2]) == 32767


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-31")
@pytest.mark.requirement("CC-14")
def test_write_and_read_netcdf_sparse_multi_index_grid_fills_missing_cells(
    tmp_path: Path,
) -> None:
    """Sparse multi-column index_cols builds sorted Cartesian grid with exact NA fill."""
    big_val_a = 9007199254740993
    big_val_b = 9007199254740995

    df_sparse = pd.DataFrame(
        {
            "lat": [9.0, 7.0],  # intentionally unsorted input
            "lon": [3.0, 1.0],
            "rain_mm": [10.0, 5.0],
            "big_id": pd.Series([big_val_b, big_val_a], dtype="Int64"),
            "note": pd.Series(["Parakou", ""], dtype="string"),
        }
    )
    out = write_netcdf(
        df_sparse, tmp_path / "sparse_grid.nc", index_cols=("lat", "lon")
    )
    reloaded = read_netcdf(out)

    assert len(reloaded) == 4
    assert list(reloaded.columns) == ["lat", "lon", "rain_mm", "big_id", "note"]
    assert reloaded["lat"].tolist() == [7.0, 7.0, 9.0, 9.0]
    assert reloaded["lon"].tolist() == [1.0, 3.0, 1.0, 3.0]

    # Populated cells preserve exact values (including "" and Int64 > 2**53).
    assert reloaded.loc[0, "rain_mm"] == pytest.approx(5.0)
    assert reloaded.loc[0, "big_id"] == big_val_a
    assert reloaded.loc[0, "note"] == ""

    assert reloaded.loc[3, "rain_mm"] == pytest.approx(10.0)
    assert reloaded.loc[3, "big_id"] == big_val_b
    assert reloaded.loc[3, "note"] == "Parakou"

    # Absent grid cells (7, 3) and (9, 1) are missing across all columns.
    for missing_row in (1, 2):
        assert pd.isna(reloaded.loc[missing_row, "rain_mm"])
        assert pd.isna(reloaded.loc[missing_row, "big_id"])
        assert pd.isna(reloaded.loc[missing_row, "note"])
