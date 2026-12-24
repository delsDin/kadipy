"""Property-based tests for ``kadi.io.netcdf`` (Hypothesis, deterministic)."""

from __future__ import annotations

import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from kadi.io import read_netcdf, write_netcdf


@pytest.mark.property
@pytest.mark.requirement("FR-IO-32")
@settings(max_examples=20, derandomize=True, deadline=None)
@given(
    lats=st.lists(
        st.floats(
            min_value=-80.0,
            max_value=80.0,
            allow_nan=False,
            allow_infinity=False,
            width=32,
        ),
        min_size=2,
        max_size=6,
        unique=True,
    ).map(sorted),
    low_idx=st.integers(min_value=0, max_value=5),
    high_idx=st.integers(min_value=0, max_value=5),
)
def test_spatial_slicing_matches_between_ascending_and_reversed_axes(
    lats: list[float],
    low_idx: int,
    high_idx: int,
) -> None:
    """Reversing a strictly monotonic axis selects the exact same logical subset."""
    import xarray as xr

    i0 = min(low_idx, len(lats) - 1)
    i1 = min(high_idx, len(lats) - 1)
    low, high = (lats[i0], lats[i1]) if i0 <= i1 else (lats[i1], lats[i0])

    values = np.arange(len(lats), dtype=np.float64) * 2.5
    with tempfile.TemporaryDirectory() as tmp:
        asc_path = Path(tmp) / "asc.nc"
        desc_path = Path(tmp) / "desc.nc"

        ds_asc = xr.Dataset({"v": (("lat",), values)}, coords={"lat": lats})
        ds_asc.to_netcdf(asc_path, engine="netcdf4")
        ds_asc.close()

        ds_desc = xr.Dataset(
            {"v": (("lat",), values[::-1])},
            coords={"lat": lats[::-1]},
        )
        ds_desc.to_netcdf(desc_path, engine="netcdf4")
        ds_desc.close()

        df_asc = read_netcdf(asc_path, lat_bounds=(low, high))
        df_desc = read_netcdf(desc_path, lat_bounds=(low, high))

        assert all(low <= float(x) <= high for x in df_asc["lat"])
        assert all(low <= float(x) <= high for x in df_desc["lat"])
        pd.testing.assert_frame_equal(
            df_asc.sort_values("lat").reset_index(drop=True),
            df_desc.sort_values("lat").reset_index(drop=True),
        )


@pytest.mark.property
@pytest.mark.requirement("CC-14")
@settings(max_examples=15, derandomize=True, deadline=None)
@given(
    vals=st.lists(
        st.floats(
            min_value=-1_000.0,
            max_value=1_000.0,
            allow_nan=False,
            allow_infinity=False,
            width=32,
        ),
        min_size=1,
        max_size=10,
    ),
    flags=st.lists(st.booleans(), min_size=1, max_size=10),
)
def test_write_and_read_netcdf_semantic_roundtrip_and_non_mutation(
    vals: list[float],
    flags: list[bool],
) -> None:
    """write_netcdf/read_netcdf preserves values semantically without mutating input."""
    n = min(len(vals), len(flags))
    df = pd.DataFrame({"rain_mm": vals[:n], "wet": flags[:n]})
    snapshot = df.copy(deep=True)

    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "roundtrip.nc"
        written = write_netcdf(df, target)
        pd.testing.assert_frame_equal(df, snapshot)

        reloaded = read_netcdf(written)
        assert list(reloaded.columns) == ["row", "rain_mm", "wet"]
        np.testing.assert_allclose(
            reloaded["rain_mm"].to_numpy(), df["rain_mm"].to_numpy()
        )
        assert reloaded["wet"].tolist() == df["wet"].tolist()
