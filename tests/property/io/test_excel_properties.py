"""Deterministic Hypothesis property-based tests for ``kadi.io.excel``."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from kadi.io import list_sheets, read_excel, write_excel

_EXCEL_SAFE_TEXT = st.text(
    alphabet=st.characters(
        blacklist_categories=("Cc", "Cs"),
        blacklist_characters="\x00\r\n",
    ),
    min_size=0,
    max_size=16,
)

_COL_NAMES = st.lists(
    st.text(
        alphabet="abcdefghijklmnopqrstuvwxyz_",
        min_size=1,
        max_size=10,
    ),
    min_size=2,
    max_size=4,
    unique=True,
)


@pytest.mark.property
@pytest.mark.requirement("FR-IO-10")
@pytest.mark.requirement("FR-IO-15")
@pytest.mark.requirement("CC-14")
@settings(max_examples=20, derandomize=True, deadline=None)
@given(
    cols=_COL_NAMES,
    rows=st.lists(
        st.tuples(
            _EXCEL_SAFE_TEXT,
            st.integers(min_value=-10_000, max_value=10_000),
            st.floats(
                min_value=-1e5,
                max_value=1e5,
                allow_nan=False,
                allow_infinity=False,
                width=32,
            ),
            _EXCEL_SAFE_TEXT,
        ),
        min_size=1,
        max_size=6,
    ),
)
def test_write_and_read_excel_roundtrip_and_non_mutation(
    cols: list[str],
    rows: list[tuple[str, int, float, str]],
) -> None:
    """write_excel + read_excel preserves columns, row count, order, and non-mutation."""
    trimmed_rows = [row[: len(cols)] for row in rows]
    df = pd.DataFrame(trimmed_rows, columns=cols)
    snapshot = df.copy(deep=True)

    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "prop.xlsx"
        out1 = write_excel(df, target, sheet="Data")
        pd.testing.assert_frame_equal(df, snapshot)
        assert list_sheets(out1) == ("Data",)

        reloaded1 = read_excel(out1, sheet="Data", header=0)
        assert list(reloaded1.columns) == cols
        assert len(reloaded1) == len(df)
        assert isinstance(reloaded1.index, pd.RangeIndex)

        # Second write produces logically identical reloaded DataFrame.
        out2 = write_excel(df, target, sheet="Data")
        reloaded2 = read_excel(out2, sheet="Data", header=0)
        pd.testing.assert_frame_equal(reloaded1, reloaded2)
