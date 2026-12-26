"""NetCDF reader and writer for KadiPy 2.0.0.

Provides purely functional NetCDF reading (with explicit variable selection,
ascending/descending spatial slicing, and UTC temporal slicing) and atomic
NetCDF writing via lazily imported ``xarray`` and ``netCDF4``, conforming to
``FR-IO-30`` through ``FR-IO-33``, ``CC-07``, ``CC-12``, ``CC-14``,
``ADR-0009``, and ``docs/specifications/contracts/io-contracts.md``.
"""

from __future__ import annotations

import importlib
import logging
import math
import os
import tempfile
from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd

from kadi.errors import (
    ConfigurationError,
    DataError,
    SourceUnavailableError,
    ValidationError,
)

__all__ = [
    "read_netcdf",
    "write_netcdf",
]

type PathInput = str | os.PathLike[str]
type DateInput = str | date | datetime

logger = logging.getLogger("kadi.io.netcdf")

_NETCDF_EXTENSIONS: frozenset[str] = frozenset({".nc", ".netcdf"})
_NETCDF_EXTRA = "geospatial"
_NETCDF_ENGINE = "netcdf4"
_LAT_ALIASES: frozenset[str] = frozenset({"lat", "latitude"})
_LON_ALIASES: frozenset[str] = frozenset({"lon", "longitude"})
_TIME_ALIASES: frozenset[str] = frozenset({"time"})
_DEFAULT_ROW_DIM = "row"

type _PreparedColumn = tuple[
    np.ndarray[Any, Any], object | None
]  # (values, fill_value)
type _SliceSpec = tuple[str, np.ndarray[Any, Any]]


def _raise_missing_netcdf_module(
    module_name: str,
    exc: ModuleNotFoundError,
) -> None:
    """Translate a missing optional NetCDF backend import into ``ConfigurationError``."""
    missing_root = exc.name.split(".")[0] if exc.name else None
    if missing_root == module_name:
        raise ConfigurationError(
            f"'{module_name}' is required for NetCDF operations. "
            f"Install it with: pip install 'kadipy[{_NETCDF_EXTRA}]'",
            key=module_name,
            extra=_NETCDF_EXTRA,
        ) from exc


def _import_netcdf_engines() -> Any:
    """Lazily import ``xarray`` and verify ``netCDF4`` availability."""
    try:
        xr = importlib.import_module("xarray")
    except ModuleNotFoundError as exc:
        _raise_missing_netcdf_module("xarray", exc)
        raise
    try:
        importlib.import_module("netCDF4")
    except ModuleNotFoundError as exc:
        _raise_missing_netcdf_module("netCDF4", exc)
        raise
    return xr


def _validate_netcdf_path(path: PathInput) -> Path:
    """Validate a caller-supplied ``.nc`` / ``.netcdf`` path."""
    if not isinstance(path, (str, os.PathLike)):
        raise ValidationError(
            "path must be a string or os.PathLike[str]",
            argument="path",
        )
    raw = os.fspath(path)
    if not isinstance(raw, str) or not raw.strip():
        raise ValidationError(
            "path must be a non-empty string path",
            argument="path",
        )
    file_path = Path(raw)
    if file_path.suffix.lower() not in _NETCDF_EXTENSIONS:
        raise ValidationError(
            f"Unsupported NetCDF file extension '{file_path.suffix or '(none)'}'. "
            "Expected '.nc' or '.netcdf'.",
            argument="path",
        )
    return file_path


def _validate_variable_arg(variable: object) -> str | None:
    """Validate optional ``variable`` selector."""
    if variable is None:
        return None
    if not isinstance(variable, str) or not variable.strip():
        raise ValidationError(
            "variable must be None or a non-empty string",
            argument="variable",
        )
    return variable


def _validate_numeric_bounds(
    bounds: object,
    *,
    argument: str,
) -> tuple[float, float] | None:
    """Validate a 2-element ordered pair of finite non-boolean numbers."""
    if bounds is None:
        return None
    if isinstance(bounds, (str, bytes)) or not isinstance(bounds, Sequence):
        raise ValidationError(
            f"{argument} must be a (min, max) pair of finite numbers",
            argument=argument,
        )
    if len(bounds) != 2:
        raise ValidationError(
            f"{argument} must contain exactly two values (min, max)",
            argument=argument,
        )
    low_raw, high_raw = bounds[0], bounds[1]
    for item in (low_raw, high_raw):
        if isinstance(item, bool) or not isinstance(item, (int, float, np.number)):
            raise ValidationError(
                f"{argument} entries must be finite numeric values",
                argument=argument,
            )
    low = float(low_raw)
    high = float(high_raw)
    if not (math.isfinite(low) and math.isfinite(high)):
        raise ValidationError(
            f"{argument} entries must be finite numeric values",
            argument=argument,
        )
    if low > high:
        raise ValidationError(
            f"{argument} lower bound ({low}) must be <= upper bound ({high})",
            argument=argument,
        )
    return (low, high)


def _parse_utc_timestamp(value: object, *, argument: str) -> pd.Timestamp:
    """Parse a ``DateInput`` scalar into a UTC-aware ``pd.Timestamp`` (CC-12)."""
    if isinstance(value, bool) or value is None:
        raise ValidationError(
            f"{argument} entries must be valid ISO 8601 strings, date, or datetime",
            argument=argument,
        )
    if isinstance(value, datetime):
        ts = pd.Timestamp(value)
        return ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
    if isinstance(value, date):
        return pd.Timestamp(value.year, value.month, value.day, tz="UTC")
    if isinstance(value, str):
        text = value.strip()
        if not text:
            raise ValidationError(
                f"{argument} date strings must not be empty",
                argument=argument,
            )
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValidationError(
                f"Invalid ISO 8601 date value in {argument}",
                argument=argument,
            ) from exc
        ts = pd.Timestamp(parsed)
        return ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
    raise ValidationError(
        f"{argument} entries must be ISO 8601 strings, date, or datetime",
        argument=argument,
    )


def _validate_time_bounds(
    time_bounds: object,
) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    """Validate a 2-element ordered ``time_bounds`` pair normalized to UTC."""
    if time_bounds is None:
        return None
    if isinstance(time_bounds, (str, bytes)) or not isinstance(time_bounds, Sequence):
        raise ValidationError(
            "time_bounds must be a (start, end) pair of DateInput values",
            argument="time_bounds",
        )
    if len(time_bounds) != 2:
        raise ValidationError(
            "time_bounds must contain exactly two values (start, end)",
            argument="time_bounds",
        )
    start = _parse_utc_timestamp(time_bounds[0], argument="time_bounds")
    end = _parse_utc_timestamp(time_bounds[1], argument="time_bounds")
    if start > end:
        raise ValidationError(
            "time_bounds start must be <= end",
            argument="time_bounds",
        )
    return (start, end)


def _validate_index_cols_arg(index_cols: object) -> tuple[str, ...] | None:
    """Validate ``index_cols`` type and uniqueness before inspecting data."""
    if index_cols is None:
        return None
    if isinstance(index_cols, (str, bytes)) or not isinstance(index_cols, Sequence):
        raise ValidationError(
            "index_cols must be None or a sequence of column names",
            argument="index_cols",
        )
    if len(index_cols) == 0:
        raise ValidationError(
            "index_cols must not be empty; pass None for default row dimension",
            argument="index_cols",
        )
    validated: list[str] = []
    seen: set[str] = set()
    for col in index_cols:
        if not isinstance(col, str) or not col.strip():
            raise ValidationError(
                "index_cols entries must be non-empty strings",
                argument="index_cols",
            )
        if col in seen:
            raise ValidationError(
                f"Duplicate column name '{col}' in index_cols",
                argument="index_cols",
            )
        seen.add(col)
        validated.append(col)
    return tuple(validated)


def _ensure_readable_file(file_path: Path) -> None:
    """Verify ``file_path`` exists and is not a directory."""
    if not file_path.exists():
        raise SourceUnavailableError(
            f"NetCDF file not found: '{file_path}'",
            source=str(file_path),
        )
    if file_path.is_dir():
        raise SourceUnavailableError(
            f"Expected a NetCDF file but got a directory: '{file_path}'",
            source=str(file_path),
        )


def _ensure_writable_parent(file_path: Path, *, create_parents: bool) -> None:
    """Ensure the target path is writable and its parent directory exists."""
    if file_path.exists() and file_path.is_dir():
        raise SourceUnavailableError(
            f"Cannot write NetCDF to directory path: '{file_path}'",
            source=str(file_path),
        )
    parent = file_path.parent
    if not parent.exists():
        if not create_parents:
            raise SourceUnavailableError(
                f"Parent directory does not exist: '{parent}'",
                source=str(file_path),
            )
        try:
            parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise SourceUnavailableError(
                f"Unable to create parent directory '{parent}'",
                source=str(file_path),
            ) from exc


def _find_coordinate_name(
    ds: Any,
    aliases: frozenset[str],
    *,
    label: str,
) -> str:
    """Locate a single unambiguous coordinate matching ``aliases``."""
    matches = [str(name) for name in ds.coords if str(name).lower() in aliases]
    if not matches:
        raise DataError(f"NetCDF dataset does not contain a '{label}' coordinate")
    if len(matches) > 1:
        raise DataError(
            f"Ambiguous '{label}' coordinates found in NetCDF dataset: {matches}"
        )
    return matches[0]


def _verify_strictly_monotonic_1d(
    values: np.ndarray[Any, Any],
    *,
    coord_name: str,
) -> Literal["asc", "desc", "trivial"]:
    """Verify that a 1D coordinate array is strictly monotonic without missing values."""
    if values.ndim != 1:
        raise DataError(
            f"Coordinate '{coord_name}' must be 1-dimensional for range slicing"
        )
    if bool(pd.isna(values).any()):
        raise DataError(
            f"Coordinate '{coord_name}' contains missing values and cannot be sliced"
        )
    if len(values) <= 1:
        return "trivial"
    diffs_asc = bool(np.all(values[:-1] < values[1:]))
    if diffs_asc:
        return "asc"
    diffs_desc = bool(np.all(values[:-1] > values[1:]))
    if diffs_desc:
        return "desc"
    raise DataError(
        f"Coordinate '{coord_name}' must be strictly monotonic for range slicing"
    )


def _slice_numeric_axis(
    ds: Any,
    *,
    aliases: frozenset[str],
    label: str,
    low: float,
    high: float,
) -> tuple[Any, _SliceSpec]:
    """Apply inclusive range slicing on an ascending or descending 1D numeric axis."""
    coord_name = _find_coordinate_name(ds, aliases, label=label)
    coord = ds.coords[coord_name]
    if coord.ndim != 1:
        raise DataError(
            f"Coordinate '{coord_name}' must be 1-dimensional for spatial slicing"
        )
    raw_vals = np.asarray(coord.values)
    if not np.issubdtype(raw_vals.dtype, np.number):
        raise DataError(
            f"Coordinate '{coord_name}' must be numeric for spatial slicing"
        )
    vals = raw_vals.astype(np.float64, copy=False)
    _verify_strictly_monotonic_1d(vals, coord_name=coord_name)
    mask = (vals >= low) & (vals <= high)
    dim_name = str(coord.dims[0])
    return (ds.isel({dim_name: mask}), (dim_name, mask))


def _extract_utc_time_index(
    coord: Any,
    *,
    coord_name: str,
) -> pd.DatetimeIndex:
    """Convert a 1D NetCDF time coordinate to a UTC-aware ``DatetimeIndex``."""
    if coord.ndim != 1:
        raise DataError(
            f"Coordinate '{coord_name}' must be 1-dimensional for temporal slicing"
        )
    raw_vals = np.asarray(coord.values)
    if np.issubdtype(raw_vals.dtype, np.datetime64):
        idx = pd.DatetimeIndex(raw_vals)
        return idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")

    # Reject cftime / non-Gregorian or non-datetime coordinates without silent coercion.
    if raw_vals.dtype == object and raw_vals.size > 0:
        first_mod = type(raw_vals.flat[0]).__module__
        if first_mod.startswith("cftime"):
            raise DataError(
                f"Non-Gregorian cftime calendar on coordinate '{coord_name}' "
                "cannot be sliced in UTC"
            )
    raise DataError(
        f"Coordinate '{coord_name}' is not a UTC-compatible datetime64 axis"
    )


def _slice_time_axis(
    ds: Any,
    *,
    start_utc: pd.Timestamp,
    end_utc: pd.Timestamp,
) -> tuple[Any, _SliceSpec]:
    """Apply inclusive UTC temporal slicing preserving source axis order."""
    coord_name = _find_coordinate_name(ds, _TIME_ALIASES, label="time")
    coord = ds.coords[coord_name]
    ts_index = _extract_utc_time_index(coord, coord_name=coord_name)
    ns_vals = ts_index.asi8
    if bool(ts_index.isna().any()):
        raise DataError(
            f"Coordinate '{coord_name}' contains missing timestamps and cannot be sliced"
        )
    _verify_strictly_monotonic_1d(ns_vals, coord_name=coord_name)
    mask = (ts_index >= start_utc) & (ts_index <= end_utc)
    dim_name = str(coord.dims[0])
    return (ds.isel({dim_name: mask}), (dim_name, mask))


def _find_unscaled_int64_fill_vars(
    ds: Any,
    selected_vars: list[str],
) -> dict[str, tuple[np.dtype[Any], object]]:
    """Identify unscaled ``int64`` / ``uint64`` variables carrying ``_FillValue``."""
    targets: dict[str, tuple[np.dtype[Any], object]] = {}
    for name in selected_vars:
        enc = ds[name].encoding
        orig_dtype = enc.get("dtype")
        if orig_dtype not in (np.dtype("int64"), np.dtype("uint64")):
            continue
        if "_FillValue" not in enc:
            continue
        if "scale_factor" in enc or "add_offset" in enc:
            continue
        targets[name] = (orig_dtype, enc["_FillValue"])
    return targets


def _restore_exact_int64_columns(
    df: pd.DataFrame,
    *,
    file_path: Path,
    xr: Any,
    slices: list[_SliceSpec],
    loaded_template: Any,
    int64_vars: dict[str, tuple[np.dtype[Any], object]],
) -> pd.DataFrame:
    """Restore lossless nullable ``Int64`` / ``UInt64`` columns from raw NetCDF4."""
    if not int64_vars:
        return df
    with xr.open_dataset(
        file_path,
        engine=_NETCDF_ENGINE,
        mask_and_scale=False,
        decode_times=False,
    ) as raw_ds:
        raw_sub = raw_ds
        for dim_name, mask in slices:
            if dim_name in raw_sub.dims:
                raw_sub = raw_sub.isel({dim_name: mask})
        target_dims = tuple(loaded_template.dims)
        for name, (orig_dtype, fill_val) in int64_vars.items():
            var_da = raw_sub[name].load()
            if tuple(var_da.dims) != target_dims:
                _, var_da = xr.broadcast(loaded_template, var_da)
                var_da = var_da.transpose(*target_dims)
            flat = np.asarray(var_da.values, dtype=orig_dtype).ravel().copy()
            na_mask = flat == np.asarray(fill_val, dtype=orig_dtype).item()
            df[name] = pd.arrays.IntegerArray(flat, mask=na_mask)
    return df


def _dataset_to_dataframe(
    ds: Any,
    *,
    variable: str | None,
    file_path: Path,
    xr: Any,
    slices: list[_SliceSpec],
) -> pd.DataFrame:
    """Materialize selected dataset variables into an independent tabular DataFrame."""
    all_vars = [str(name) for name in ds.data_vars]
    if not all_vars:
        raise DataError("NetCDF dataset contains no data variables")

    if variable is not None:
        if variable not in ds.data_vars:
            raise ValidationError(
                f"Unknown NetCDF variable '{variable}'",
                argument="variable",
            )
        selected = ds[[variable]]
        selected_vars = [variable]
    else:
        selected = ds
        selected_vars = all_vars

    dim_and_coord_names = {str(d) for d in selected.dims} | {
        str(c) for c in selected.coords
    }
    collisions = dim_and_coord_names & set(selected_vars)
    if collisions:
        raise DataError(
            f"Name collision between NetCDF coordinates and variables: {sorted(collisions)}"
        )

    int64_vars = _find_unscaled_int64_fill_vars(selected, selected_vars)
    loaded = selected.load()
    df: pd.DataFrame = loaded.to_dataframe().reset_index()
    coord_cols = [col for col in df.columns if col not in selected_vars]
    ordered_cols = coord_cols + [col for col in selected_vars if col in df.columns]
    result = df.loc[:, ordered_cols].reset_index(drop=True).copy(deep=True)
    return _restore_exact_int64_columns(
        result,
        file_path=file_path,
        xr=xr,
        slices=slices,
        loaded_template=loaded,
        int64_vars=int64_vars,
    )


def _pick_unused_str_fill(non_null_strings: list[str]) -> str:
    """Choose a collision-free printable ASCII string sentinel for NetCDF ``_FillValue``."""
    existing = set(non_null_strings)
    candidate = "__kadi_na__"
    suffix = 1
    while candidate in existing:
        candidate = f"__kadi_na_{suffix}__"
        suffix += 1
    return candidate


def _pick_unused_int_fill(
    non_null_values: np.ndarray[Any, Any],
    *,
    np_dtype: np.dtype[Any],
    col_name: str,
) -> Any:
    """Find an unused integer sentinel across the full domain or raise ``DataError``."""
    info = np.iinfo(np_dtype)
    unique_sorted = np.unique(non_null_values)
    if len(unique_sorted) == 0:
        return np_dtype.type(info.max if info.min == 0 else info.min)

    if info.min == 0:
        if int(unique_sorted[-1]) < info.max:
            return np_dtype.type(info.max)
        if int(unique_sorted[0]) > info.min:
            return np_dtype.type(info.min)
    else:
        if int(unique_sorted[0]) > info.min:
            return np_dtype.type(info.min)
        if int(unique_sorted[-1]) < info.max:
            return np_dtype.type(info.max)

    one = np_dtype.type(1)
    gaps = np.flatnonzero(unique_sorted[1:] > (unique_sorted[:-1] + one))
    if len(gaps) > 0:
        return np_dtype.type(int(unique_sorted[int(gaps[0])]) + 1)

    raise DataError(
        f"Column '{col_name}' ({np_dtype}) has no free integer sentinel "
        "for NetCDF _FillValue"
    )


def _prepare_object_column(
    values: list[Any],
    *,
    col_name: str,
    needs_missing_fill: bool,
    is_string_dtype: bool = False,
) -> _PreparedColumn:
    """Validate and convert a Python ``object`` or ``StringDtype`` column."""
    non_null = [v for v in values if not _is_scalar_na(v)]
    has_missing = len(non_null) < len(values) or needs_missing_fill
    if not non_null:
        if is_string_dtype:
            fill_str = "__kadi_na__"
            return (np.full(len(values), fill_str, dtype=object), fill_str)
        return (np.full(len(values), np.nan, dtype=np.float64), None)

    if all(isinstance(v, str) for v in non_null):
        if has_missing:
            fill_str = _pick_unused_str_fill(non_null)
            arr = np.array(
                [fill_str if _is_scalar_na(v) else v for v in values],
                dtype=object,
            )
            return (arr, fill_str)
        return (np.array(values, dtype=object), None)
    if all(isinstance(v, bool) for v in non_null):
        if not has_missing:
            return (np.array(values, dtype=bool), None)
        return (
            np.array(
                [np.nan if _is_scalar_na(v) else float(v) for v in values],
                dtype=np.float64,
            ),
            None,
        )
    if all(
        isinstance(v, (date, datetime)) and not isinstance(v, bool) for v in non_null
    ):
        converted = [
            pd.NaT
            if _is_scalar_na(v)
            else _parse_utc_timestamp(v, argument="data").tz_localize(None)
            for v in values
        ]
        return (np.asarray(pd.to_datetime(converted).to_numpy(copy=True)), None)
    raise DataError(
        f"Column '{col_name}' contains unsupported Python object values "
        "for NetCDF serialization"
    )


def _is_scalar_na(value: object) -> bool:
    """Return True if ``value`` is a scalar missing value (never raises on containers)."""
    if value is None or value is pd.NA or value is pd.NaT:
        return True
    if isinstance(value, (float, np.floating)):
        return math.isnan(float(value))
    return False


def _prepare_integer_column(
    series: pd.Series[Any],
    *,
    col_name: str,
    needs_missing_fill: bool,
) -> _PreparedColumn:
    """Convert an integer Series losslessly, preserving NA via native integer ``_FillValue``."""
    np_dtype = (
        np.dtype(series.dtype.numpy_dtype)
        if hasattr(series.dtype, "numpy_dtype")
        else np.dtype(series.dtype)
    )
    na_mask = np.asarray(series.isna().to_numpy(dtype=bool, copy=True))
    has_missing = bool(na_mask.any()) or needs_missing_fill
    if not has_missing:
        return (np.asarray(series.to_numpy(dtype=np_dtype, copy=True)), None)

    non_null_vals = np.asarray(series[~na_mask].to_numpy(dtype=np_dtype, copy=True))
    fill_val = _pick_unused_int_fill(
        non_null_vals,
        np_dtype=np_dtype,
        col_name=col_name,
    )
    arr = np.full(len(series), fill_val, dtype=np_dtype)
    arr[~na_mask] = non_null_vals
    return (arr, fill_val)


def _prepare_column_array(
    series: pd.Series[Any],
    *,
    col_name: str,
    needs_missing_fill: bool = False,
) -> _PreparedColumn:
    """Convert one pandas ``Series`` into ``(numpy_array, optional_fill_value)``."""
    dtype = series.dtype
    if isinstance(dtype, pd.DatetimeTZDtype):
        return (
            np.asarray(
                series.dt.tz_convert("UTC").dt.tz_localize(None).to_numpy(copy=True)
            ),
            None,
        )
    if pd.api.types.is_datetime64_any_dtype(dtype):
        return (np.asarray(series.to_numpy(copy=True)), None)
    if pd.api.types.is_bool_dtype(dtype):
        if bool(series.isna().any()) or needs_missing_fill:
            return (np.asarray(series.astype("float64").to_numpy(copy=True)), None)
        return (np.asarray(series.to_numpy(dtype=bool, copy=True)), None)
    if pd.api.types.is_integer_dtype(dtype):
        return _prepare_integer_column(
            series,
            col_name=col_name,
            needs_missing_fill=needs_missing_fill,
        )
    if pd.api.types.is_float_dtype(dtype):
        return (np.asarray(series.to_numpy(dtype=np.float64, copy=True)), None)
    if isinstance(dtype, pd.StringDtype):
        return _prepare_object_column(
            series.tolist(),
            col_name=col_name,
            needs_missing_fill=needs_missing_fill,
            is_string_dtype=True,
        )
    if pd.api.types.is_object_dtype(dtype):
        return _prepare_object_column(
            series.tolist(),
            col_name=col_name,
            needs_missing_fill=needs_missing_fill,
        )
    raise DataError(
        f"Unsupported dtype '{dtype}' on column '{col_name}' for NetCDF serialization"
    )


def _allocate_grid_array(
    values_1d: np.ndarray[Any, Any],
    *,
    fill_value: object | None,
    shape: tuple[int, ...],
    positions: tuple[np.ndarray[Any, Any], ...],
) -> np.ndarray[Any, Any]:
    """Scatter 1D column values into a rectilinear N-D grid with exact fill semantics."""
    if fill_value is not None:
        grid = np.full(shape, fill_value, dtype=values_1d.dtype)
    elif np.issubdtype(values_1d.dtype, np.datetime64):
        grid = np.full(shape, np.datetime64("NaT"), dtype=values_1d.dtype)
    elif np.issubdtype(values_1d.dtype, np.floating):
        grid = np.full(shape, np.nan, dtype=values_1d.dtype)
    else:
        grid = np.empty(shape, dtype=values_1d.dtype)
    if len(values_1d) > 0:
        grid[positions] = values_1d
    return grid


def _build_indexed_dataset(
    data: pd.DataFrame,
    *,
    col_names: list[str],
    index_cols: tuple[str, ...],
    xr: Any,
) -> Any:
    """Build a rectilinear NetCDF Dataset from explicit ``index_cols`` without dtype loss."""
    coords: dict[str, np.ndarray[Any, Any]] = {}
    pos_list: list[np.ndarray[Any, Any]] = []
    for col in index_cols:
        coord_arr, _ = _prepare_column_array(data[col], col_name=col)
        unique_sorted = pd.Index(coord_arr).unique().sort_values()
        coords[col] = np.asarray(unique_sorted.to_numpy(copy=True))
        pos_list.append(np.asarray(unique_sorted.get_indexer(coord_arr)))

    shape = tuple(len(coords[col]) for col in index_cols)
    is_sparse = len(data) < math.prod(shape)
    positions = tuple(pos_list)

    data_vars: dict[str, Any] = {}
    fill_encodings: dict[str, object] = {}
    for col in col_names:
        if col in index_cols:
            continue
        vals_1d, fill_val = _prepare_column_array(
            data[col],
            col_name=col,
            needs_missing_fill=is_sparse,
        )
        grid = _allocate_grid_array(
            vals_1d,
            fill_value=fill_val,
            shape=shape,
            positions=positions,
        )
        data_vars[col] = (index_cols, grid)
        if fill_val is not None:
            fill_encodings[col] = fill_val

    ds = xr.Dataset(data_vars, coords=coords)
    for col, fill_val in fill_encodings.items():
        ds[col].encoding["_FillValue"] = fill_val
    return ds


def _validate_dataframe_columns(data: pd.DataFrame) -> list[str]:
    """Validate that ``data`` has at least one unique non-empty string column."""
    if len(data.columns) == 0:
        raise DataError("Cannot write a DataFrame with no columns to NetCDF")

    col_names: list[str] = []
    seen_cols: set[str] = set()
    for raw_col in data.columns:
        if not isinstance(raw_col, str) or not raw_col.strip():
            raise DataError("NetCDF column names must be non-empty strings")
        if raw_col in seen_cols:
            raise DataError(
                f"Duplicate column name '{raw_col}' is not allowed in NetCDF"
            )
        seen_cols.add(raw_col)
        col_names.append(raw_col)
    return col_names


def _build_output_dataset(
    data: pd.DataFrame,
    *,
    index_cols: tuple[str, ...] | None,
    xr: Any,
) -> Any:
    """Validate DataFrame schema and construct an ``xarray.Dataset`` without mutation."""
    col_names = _validate_dataframe_columns(data)
    seen_cols = set(col_names)

    if index_cols is None:
        if _DEFAULT_ROW_DIM in seen_cols:
            raise DataError(
                f"Column name '{_DEFAULT_ROW_DIM}' collides with default row dimension; "
                "pass index_cols explicitly"
            )
        data_vars: dict[str, Any] = {}
        fill_encodings: dict[str, object] = {}
        for col in col_names:
            arr, fill_val = _prepare_column_array(data[col], col_name=col)
            data_vars[col] = (_DEFAULT_ROW_DIM, arr)
            if fill_val is not None:
                fill_encodings[col] = fill_val
        ds = xr.Dataset(
            data_vars,
            coords={_DEFAULT_ROW_DIM: np.arange(len(data), dtype=np.int64)},
        )
        for col, fill_val in fill_encodings.items():
            ds[col].encoding["_FillValue"] = fill_val
        return ds

    missing_idx = [col for col in index_cols if col not in seen_cols]
    if missing_idx:
        raise ValidationError(
            f"Unknown column(s) in index_cols: {missing_idx}",
            argument="index_cols",
        )
    if len(index_cols) >= len(col_names):
        raise ValidationError(
            "index_cols must leave at least one data variable column",
            argument="index_cols",
        )

    idx_frame = data.loc[:, list(index_cols)]
    if bool(idx_frame.isna().any().any()):
        raise DataError("Missing values in index_cols coordinates are not supported")
    if bool(idx_frame.duplicated().any()):
        raise DataError(
            "Duplicate coordinate tuples in index_cols cannot be represented in NetCDF"
        )

    return _build_indexed_dataset(
        data,
        col_names=col_names,
        index_cols=index_cols,
        xr=xr,
    )


def _write_dataset_atomic(ds: Any, file_path: Path) -> None:
    """Write ``ds`` to a temporary ``.nc`` file and atomically replace ``file_path``."""
    tmp_path: Path | None = None
    replaced = False
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=file_path.parent,
            prefix=f".{file_path.name}.",
            suffix=".nc",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)

        try:
            ds.to_netcdf(tmp_path, engine=_NETCDF_ENGINE)
        except OSError as exc:
            raise SourceUnavailableError(
                f"Unable to write NetCDF file '{file_path}'",
                source=str(file_path),
            ) from exc
        except (ValueError, TypeError, RuntimeError) as exc:
            raise DataError(
                f"Failed to serialize DataFrame to NetCDF file '{file_path}'"
            ) from exc

        try:
            os.replace(tmp_path, file_path)
            replaced = True
        except OSError as exc:
            raise SourceUnavailableError(
                f"Unable to write NetCDF file '{file_path}'",
                source=str(file_path),
            ) from exc
    except OSError as exc:
        raise SourceUnavailableError(
            f"Unable to write NetCDF file '{file_path}'",
            source=str(file_path),
        ) from exc
    finally:
        ds.close()
        if not replaced and tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass


def read_netcdf(
    path: PathInput,
    *,
    variable: str | None = None,
    lat_bounds: tuple[float, float] | None = None,
    lon_bounds: tuple[float, float] | None = None,
    time_bounds: tuple[DateInput, DateInput] | None = None,
) -> pd.DataFrame:
    """Read a NetCDF file into a flat tabular ``pandas.DataFrame``.

    Lazily imports ``xarray`` and ``netCDF4`` (ADR-0009), applies optional
    inclusive spatial and UTC temporal slicing, materializes dimensions and
    selected data variables as columns with a fresh ``RangeIndex``, and closes
    the dataset before returning.

    Args:
        path: Local path to a ``.nc`` or ``.netcdf`` file.
        variable: Optional data variable name to select. When ``None``
            (default), all data variables are preserved.
        lat_bounds: Optional inclusive ``(min_lat, max_lat)`` bounds supporting
            strictly ascending or descending ``lat`` / ``latitude`` axes.
        lon_bounds: Optional inclusive ``(min_lon, max_lon)`` bounds supporting
            strictly ascending or descending ``lon`` / ``longitude`` axes.
        time_bounds: Optional inclusive ``(start, end)`` ``DateInput`` bounds
            normalized to UTC (``CC-12``).

    Returns:
        An independent ``pandas.DataFrame`` with a fresh ``RangeIndex``.

    Raises:
        ValidationError: If ``path``, ``variable``, ``lat_bounds``,
            ``lon_bounds``, or ``time_bounds`` is invalid, or if ``variable``
            does not exist in the dataset.
        ConfigurationError: If ``xarray`` or ``netCDF4`` is not installed
            (``extra="geospatial"``).
        SourceUnavailableError: If ``path`` does not exist, is a directory, or
            cannot be opened for reading.
        DataError: If the NetCDF file is corrupted, contains no data variables,
            has missing/ambiguous/non-monotonic/non-1D coordinates for a
            requested slice, or uses a non-Gregorian calendar with
            ``time_bounds``.

    Example:
        >>> import tempfile
        >>> from pathlib import Path
        >>> import pandas as pd
        >>> with tempfile.TemporaryDirectory() as tmp:
        ...     target = Path(tmp) / "sample.nc"
        ...     _ = write_netcdf(pd.DataFrame({"temp_c": [28.5, 30.1]}), target)
        ...     list(read_netcdf(target).columns)
        ['row', 'temp_c']
    """
    file_path = _validate_netcdf_path(path)
    validated_var = _validate_variable_arg(variable)
    validated_lat = _validate_numeric_bounds(lat_bounds, argument="lat_bounds")
    validated_lon = _validate_numeric_bounds(lon_bounds, argument="lon_bounds")
    validated_time = _validate_time_bounds(time_bounds)

    xr = _import_netcdf_engines()
    _ensure_readable_file(file_path)

    try:
        with xr.open_dataset(file_path, engine=_NETCDF_ENGINE) as ds:
            subset = ds
            slices: list[_SliceSpec] = []
            if validated_lat is not None:
                subset, lat_slice = _slice_numeric_axis(
                    subset,
                    aliases=_LAT_ALIASES,
                    label="latitude",
                    low=validated_lat[0],
                    high=validated_lat[1],
                )
                slices.append(lat_slice)
            if validated_lon is not None:
                subset, lon_slice = _slice_numeric_axis(
                    subset,
                    aliases=_LON_ALIASES,
                    label="longitude",
                    low=validated_lon[0],
                    high=validated_lon[1],
                )
                slices.append(lon_slice)
            if validated_time is not None:
                subset, time_slice = _slice_time_axis(
                    subset,
                    start_utc=validated_time[0],
                    end_utc=validated_time[1],
                )
                slices.append(time_slice)
            df = _dataset_to_dataframe(
                subset,
                variable=validated_var,
                file_path=file_path,
                xr=xr,
                slices=slices,
            )
    except (ValidationError, DataError, SourceUnavailableError):
        raise
    except PermissionError as exc:
        raise SourceUnavailableError(
            f"Unable to read NetCDF file '{file_path}'",
            source=str(file_path),
        ) from exc
    except (OSError, ValueError, TypeError, RuntimeError, KeyError) as exc:
        raise DataError(f"Failed to read NetCDF file '{file_path}'") from exc

    logger.debug(
        "Read NetCDF '%s' (%d rows, %d columns)",
        file_path.name,
        len(df),
        len(df.columns),
    )
    return df


def write_netcdf(
    data: pd.DataFrame,
    path: PathInput,
    *,
    index_cols: Sequence[str] | None = None,
    create_parents: bool = True,
) -> Path:
    """Serialize a ``pandas.DataFrame`` atomically to a NetCDF file.

    Lazily imports ``xarray`` and ``netCDF4`` (ADR-0009), converts ``data`` to
    an ``xarray.Dataset`` without mutating the input, writes to a temporary
    ``.nc`` file in the destination directory via ``engine="netcdf4"``, and
    atomically replaces ``path``.

    Args:
        data: Input ``pandas.DataFrame`` (never mutated).
        path: Destination ``.nc`` or ``.netcdf`` path.
        index_cols: Optional sequence of column names to use as NetCDF
            dimensions/coordinates (must have unique non-null coordinate tuples
            and leave at least one data variable column). When ``None``
            (default), an explicit ``"row"`` dimension is created and all
            DataFrame columns are written as data variables.
        create_parents: If ``True`` (default), create missing parent
            directories. If ``False`` and the parent does not exist, raise
            ``SourceUnavailableError``.

    Returns:
        The resolved ``Path`` of the written NetCDF file.

    Raises:
        ValidationError: If ``data`` is not a ``DataFrame``, ``path`` is
            invalid or uses an unsupported suffix, ``index_cols`` is invalid or
            leaves no data column, or ``create_parents`` is not a boolean.
        ConfigurationError: If ``xarray`` or ``netCDF4`` is not installed
            (``extra="geospatial"``).
        SourceUnavailableError: If the parent directory does not exist (when
            ``create_parents=False``), ``path`` is a directory, or an OS error
            prevents writing.
        DataError: If ``data`` has no columns, duplicate/invalid column names,
            duplicate/missing coordinate tuples in ``index_cols``, a column
            colliding with ``"row"``, or unsupported Python object values.

    Example:
        >>> import tempfile
        >>> from pathlib import Path
        >>> import pandas as pd
        >>> with tempfile.TemporaryDirectory() as tmp:
        ...     out = write_netcdf(pd.DataFrame({"rain_mm": [0.0, 5.2]}), Path(tmp) / "out.nc")
        ...     out.suffix
        '.nc'
    """
    if not isinstance(data, pd.DataFrame):
        raise ValidationError("data must be a pandas.DataFrame", argument="data")
    file_path = _validate_netcdf_path(path)
    validated_index_cols = _validate_index_cols_arg(index_cols)
    if not isinstance(create_parents, bool):
        raise ValidationError(
            "create_parents must be a boolean",
            argument="create_parents",
        )

    xr = _import_netcdf_engines()
    ds = _build_output_dataset(data, index_cols=validated_index_cols, xr=xr)
    try:
        _ensure_writable_parent(file_path, create_parents=create_parents)
    except BaseException:
        ds.close()
        raise
    _write_dataset_atomic(ds, file_path)

    resolved = file_path.resolve()
    logger.debug(
        "Wrote NetCDF '%s' (%d rows, %d columns)",
        resolved.name,
        len(data),
        len(data.columns),
    )
    return resolved
