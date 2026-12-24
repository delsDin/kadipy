"""Property-based tests for ``kadi.io`` generic dispatch (FR-IO-50, FR-IO-51, FR-IO-52)."""

from __future__ import annotations

import dataclasses
import tempfile
from pathlib import Path

import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from kadi.io import info, ping, write

_LOCAL_EXTENSIONS: tuple[str, ...] = (".csv", ".xlsx", ".json", ".nc", ".netcdf")

_SAFE_COL_TEXT = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyz0123456789_",
    min_size=1,
    max_size=10,
)


@pytest.mark.property
@pytest.mark.requirement("FR-IO-50")
@settings(max_examples=15, deadline=None)
@given(
    ext=st.sampled_from(_LOCAL_EXTENSIONS),
    values=st.lists(
        st.integers(min_value=-1000, max_value=1000), min_size=1, max_size=8
    ),
)
def test_write_dispatch_is_deterministic_and_does_not_mutate_dataframe(
    ext: str,
    values: list[int],
) -> None:
    """Write dispatches every supported local extension without mutating input DataFrame."""
    df = pd.DataFrame({"qty": values})
    snapshot = df.copy(deep=True)

    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / f"dataset{ext}"
        out = write(df, target)
        assert isinstance(out, Path)
        assert out == target.resolve()
        assert out.exists()

    pd.testing.assert_frame_equal(df, snapshot)


@pytest.mark.property
@pytest.mark.requirement("FR-IO-51")
@settings(max_examples=20, deadline=None)
@given(
    n_rows=st.integers(min_value=1, max_value=15),
    ext=st.sampled_from((".csv", ".json")),
)
def test_io_info_invariants_hold_for_generated_csv_and_json_files(
    n_rows: int,
    ext: str,
) -> None:
    """IOInfo maintains immutability, non-negative counts, and n_cols == len(columns)."""
    df = pd.DataFrame({"a": list(range(n_rows)), "b": [f"v{i}" for i in range(n_rows)]})

    with tempfile.TemporaryDirectory() as tmp:
        out = write(df, Path(tmp) / f"sample{ext}")
        assert isinstance(out, Path)
        meta = info(out)

        assert meta.n_rows == n_rows
        assert meta.columns is not None
        assert meta.n_cols == len(meta.columns) == 2
        assert meta.size_bytes is not None and meta.size_bytes > 0
        assert meta.path == str(out.resolve())
        with pytest.raises(dataclasses.FrozenInstanceError):
            meta.n_cols = 0  # type: ignore[misc]


@pytest.mark.property
@pytest.mark.requirement("FR-IO-52")
@settings(max_examples=25, deadline=None)
@given(name=_SAFE_COL_TEXT)
def test_ping_never_raises_for_arbitrary_missing_local_paths(name: str) -> None:
    """Ping returns False without raising for arbitrary missing local filenames."""
    with tempfile.TemporaryDirectory() as tmp:
        missing = Path(tmp) / f"missing_{name}.csv"
        assert ping(missing) is False
