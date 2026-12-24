"""Property-based tests for ``kadi.io.api`` (FR-IO-40, FR-IO-41, CC-15)."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from kadi.io import read_api, write_api

_CONTAINER_PRIORITY: tuple[str, ...] = (
    "data",
    "results",
    "items",
    "records",
    "features",
)


class _PropertyResp:
    def __init__(self, payload: Any, *, status_code: int = 200) -> None:
        self.status_code = status_code
        self.url = "https://api.example.org/v1/prop"
        self.headers: Mapping[str, str] = {"Content-Type": "application/json"}
        self.content_type: str | None = "application/json"
        self._payload = payload

    def json(self) -> object:
        return self._payload


class _PropertyClient:
    def __init__(self, payload: Any = None) -> None:
        self._payload = payload
        self.posted: Any = None

    def get(
        self,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = None,
    ) -> _PropertyResp:
        return _PropertyResp(self._payload)

    def post(
        self,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        json_body: Any = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = None,
    ) -> _PropertyResp:
        self.posted = json_body
        return _PropertyResp({"ok": True}, status_code=201)


_SAFE_FLOAT_OR_NA = st.one_of(
    st.none(),
    st.just(float("nan")),
    st.floats(
        min_value=-1e6,
        max_value=1e6,
        allow_nan=False,
        allow_infinity=False,
    ),
)

_SAFE_TEXT_OR_NA = st.one_of(
    st.none(),
    st.text(
        alphabet=st.characters(
            min_codepoint=32,
            max_codepoint=126,
            blacklist_categories=("Cs",),
        ),
        min_size=0,
        max_size=12,
    ),
)


@pytest.mark.property
@pytest.mark.requirement("FR-IO-40")
@settings(max_examples=25, deadline=None)
@given(
    rows=st.lists(
        st.tuples(_SAFE_TEXT_OR_NA, _SAFE_FLOAT_OR_NA),
        min_size=0,
        max_size=12,
    )
)
def test_write_api_normalizes_missing_to_none_and_never_mutates_dataframe(
    rows: list[tuple[str | None, float | None]],
) -> None:
    """write_api maps NaN/None to JSON null and leaves caller DataFrame untouched."""
    df = pd.DataFrame(rows, columns=["label", "value"])
    snapshot = df.copy(deep=True)
    client = _PropertyClient()

    assert write_api(df, "https://api.example.org/v1/prop", client=client) is True
    pd.testing.assert_frame_equal(df, snapshot)
    assert isinstance(client.posted, list)
    assert len(client.posted) == len(rows)

    for rec, (expected_label, expected_val) in zip(client.posted, rows, strict=True):
        assert rec["label"] == expected_label
        if expected_val is None or (
            isinstance(expected_val, float) and math.isnan(expected_val)
        ):
            assert rec["value"] is None
        else:
            assert rec["value"] == expected_val


@pytest.mark.property
@pytest.mark.requirement("FR-IO-41")
@settings(max_examples=25, deadline=None)
@given(
    present_keys=st.lists(
        st.sampled_from(_CONTAINER_PRIORITY),
        min_size=1,
        max_size=5,
        unique=True,
    )
)
def test_read_api_container_priority_is_deterministic_for_any_subset(
    present_keys: list[str],
) -> None:
    """For any non-empty subset of container keys, the highest-priority key always wins."""
    payload = {key: [{"winner": key}] for key in present_keys}
    expected_winner = next(k for k in _CONTAINER_PRIORITY if k in present_keys)

    df = read_api(
        "https://api.example.org/v1/priority",
        client=_PropertyClient(payload),
    )
    assert df["winner"].tolist() == [expected_winner]
