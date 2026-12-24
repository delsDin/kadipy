"""Property-based tests for ``kadi.io.json`` (Hypothesis, deterministic)."""

from __future__ import annotations

import copy
import json
import tempfile
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from kadi.io.json import _flatten_record, read_json, write_json

_SAFE_KEY = st.text(
    alphabet=st.characters(min_codepoint=97, max_codepoint=122),
    min_size=1,
    max_size=6,
)

_LEAF_VALUE = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(min_value=-10_000, max_value=10_000),
    st.floats(allow_nan=False, allow_infinity=False, width=32),
    st.text(
        alphabet=st.characters(
            blacklist_categories=("Cs", "Cc"),
        ),
        max_size=16,
    ),
    st.lists(st.integers(min_value=-100, max_value=100), max_size=4),
)

_NESTED_DICT: st.SearchStrategy[dict[str, Any]] = st.recursive(
    st.dictionaries(_SAFE_KEY, _LEAF_VALUE, max_size=4),
    lambda children: st.dictionaries(
        _SAFE_KEY,
        st.one_of(_LEAF_VALUE, children),
        max_size=3,
    ),
    max_leaves=12,
)


@pytest.mark.property
@pytest.mark.requirement("FR-IO-21")
@settings(max_examples=40, derandomize=True, deadline=None)
@given(record=_NESTED_DICT)
def test_flatten_record_is_deterministic_non_mutating_and_preserves_lists(
    record: dict[str, Any],
) -> None:
    """Flattening never mutates input, is deterministic, and keeps lists atomic."""
    snapshot = copy.deepcopy(record)
    flat_a = _flatten_record(record, sep=".")
    flat_b = _flatten_record(record, sep=".")

    assert record == snapshot
    assert flat_a == flat_b
    for value in flat_a.values():
        if isinstance(value, dict):
            assert value == {}  # only empty nested dicts remain dicts


@pytest.mark.property
@pytest.mark.requirement("FR-IO-20")
@pytest.mark.requirement("FR-IO-22")
@pytest.mark.requirement("CC-14")
@settings(max_examples=25, derandomize=True, deadline=None)
@given(
    rows=st.lists(
        st.fixed_dictionaries(
            {
                "crop": st.text(
                    alphabet=st.characters(blacklist_categories=("Cs", "Cc")),
                    min_size=0,
                    max_size=12,
                ),
                "qty": st.integers(min_value=-1_000, max_value=1_000),
                "active": st.booleans(),
                "tags": st.lists(
                    st.integers(min_value=0, max_value=10),
                    max_size=3,
                ),
            }
        ),
        min_size=1,
        max_size=8,
    )
)
def test_write_and_read_json_records_roundtrip_and_reproducibility(
    rows: list[dict[str, Any]],
) -> None:
    """write_json/read_json round-trips records without mutating input DataFrame."""
    df = pd.DataFrame(rows)
    snapshot = df.copy(deep=True)

    with tempfile.TemporaryDirectory() as tmp:
        path_a = Path(tmp) / "a.json"
        path_b = Path(tmp) / "b.json"

        out_a = write_json(df, path_a, orient="records", indent=2)
        out_b = write_json(df, path_b, orient="records", indent=2)

        pd.testing.assert_frame_equal(df, snapshot)
        assert out_a.read_bytes() == out_b.read_bytes()
        assert json.loads(out_a.read_text(encoding="utf-8")) == rows

        reloaded = read_json(out_a)
        assert list(reloaded.columns) == list(df.columns)
        assert len(reloaded) == len(df)
        assert reloaded["crop"].tolist() == df["crop"].tolist()
        assert reloaded["qty"].tolist() == df["qty"].tolist()
        assert reloaded["active"].tolist() == df["active"].tolist()
        assert reloaded["tags"].tolist() == df["tags"].tolist()
