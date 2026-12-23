"""Deterministic Hypothesis property-based tests for ``kadi.io.csv``."""

from __future__ import annotations

import csv
import io
import tempfile
from pathlib import Path

import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from kadi.io import read_csv, write_csv

_SAFE_TEXT = st.text(
    alphabet=st.characters(
        blacklist_categories=("Cc", "Cs"),
        blacklist_characters="\r\n",
    ),
    min_size=1,
    max_size=16,
).filter(lambda s: s.strip() != "" and not s[0].isdigit() and s[0] not in "+-.")

_SAFE_COL_NAMES = st.lists(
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
@pytest.mark.requirement("FR-IO-01")
@pytest.mark.requirement("FR-IO-08")
@pytest.mark.requirement("CC-14")
@settings(max_examples=25, derandomize=True, deadline=None)
@given(
    cols=_SAFE_COL_NAMES,
    rows=st.lists(
        st.tuples(
            _SAFE_TEXT,
            st.integers(min_value=-10_000, max_value=10_000),
            st.floats(
                min_value=-1e5,
                max_value=1e5,
                allow_nan=False,
                allow_infinity=False,
                width=32,
            ),
            _SAFE_TEXT,
        ),
        min_size=1,
        max_size=8,
    ),
)
def test_write_and_read_csv_roundtrip_and_idempotency(
    cols: list[str],
    rows: list[tuple[str, int, float, str]],
) -> None:
    """write_csv + read_csv preserves column order, row count, non-mutation, and bytes."""
    trimmed_rows = [row[: len(cols)] for row in rows]
    df = pd.DataFrame(trimmed_rows, columns=cols)
    snapshot = df.copy(deep=True)

    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "prop.csv"
        out1 = write_csv(df, target)
        bytes1 = out1.read_bytes()
        out2 = write_csv(df, target)
        bytes2 = out2.read_bytes()

        assert bytes1 == bytes2
        pd.testing.assert_frame_equal(df, snapshot)

        reloaded = read_csv(out1)
        assert list(reloaded.columns) == cols
        assert len(reloaded) == len(df)
        assert isinstance(reloaded.index, pd.RangeIndex)


@pytest.mark.property
@pytest.mark.requirement("FR-IO-03")
@settings(max_examples=25, derandomize=True, deadline=None)
@given(
    delimiter=st.sampled_from([",", ";", "\t", "|"]),
    n_rows=st.integers(min_value=1, max_value=8),
    extra_token=st.text(alphabet="abcdefghij", min_size=1, max_size=6),
)
def test_separator_autodetection_resists_quoted_delimiters(
    delimiter: str,
    n_rows: int,
    extra_token: str,
) -> None:
    """Auto-detection recovers the true delimiter even when quoted cells contain it."""
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=delimiter, lineterminator="\n")
    writer.writerow(["crop", "market", "note"])
    for idx in range(n_rows):
        # Embed the active delimiter inside a quoted cell; csv.writer quotes it.
        writer.writerow([f"crop_{idx}", f"mkt_{idx}", f"{extra_token}{delimiter}end"])

    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "sep_prop.csv"
        target.write_text(buf.getvalue(), encoding="utf-8")
        df = read_csv(target, sep="auto")
        assert list(df.columns) == ["crop", "market", "note"]
        assert len(df) == n_rows
        assert df.loc[0, "note"] == f"{extra_token}{delimiter}end"


@pytest.mark.property
@pytest.mark.requirement("FR-IO-01")
@pytest.mark.requirement("FR-IO-08")
@settings(max_examples=20, derandomize=True, deadline=None)
@given(
    sentinel=st.sampled_from(["", "   ", "-999", "N/A", "unknown"]),
    n_rows=st.integers(min_value=1, max_value=5),
)
def test_sentinels_and_blanks_never_become_missing_on_roundtrip(
    sentinel: str,
    n_rows: int,
) -> None:
    """Empty strings, whitespace, and sentinel strings survive CSV round-trip."""
    df = pd.DataFrame({"label": [sentinel] * n_rows, "tag": ["ok"] * n_rows})

    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "sentinel_prop.csv"
        write_csv(df, target)
        reloaded = read_csv(target)
        assert not reloaded["label"].isna().any()
        expected = -999 if sentinel == "-999" else sentinel
        assert reloaded["label"].tolist() == [expected] * n_rows
