"""Unit tests for ``kadi.io.api`` (FR-IO-40 to FR-IO-43, CC-03, CC-08, CC-09, CC-15)."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

import numpy as np
import pandas as pd
import pytest

import kadi.io.api as io_api
from kadi.errors import (
    ConfigurationError,
    DataError,
    SourceUnavailableError,
    ValidationError,
)
from kadi.io.api import read_api, write_api


@dataclass
class _StubResponse:
    status_code: int = 200
    url: str = "https://api.example.org/v1/data"
    headers: Mapping[str, str] = field(
        default_factory=lambda: {"Content-Type": "application/json"}
    )
    content_type: str | None = "application/json"
    payload: Any = field(default_factory=lambda: [{"crop": "maize", "price": 250}])
    json_error: Exception | None = None

    def json(self) -> object:
        if self.json_error is not None:
            raise self.json_error
        return self.payload


class _RecordingClient:
    def __init__(
        self,
        response: _StubResponse | None = None,
        *,
        error: Exception | None = None,
    ) -> None:
        self.response = response or _StubResponse()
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
    ) -> _StubResponse:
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
        return self.response

    def post(
        self,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        json_body: Any = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = None,
    ) -> _StubResponse:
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
        return self.response


@pytest.mark.unit
@pytest.mark.requirement("CC-11")
def test_api_module_exports_exact_contract_symbols() -> None:
    """kadi.io.api.__all__ exposes only the four contractual symbols."""
    assert io_api.__all__ == [
        "HttpRequester",
        "HttpResponseLike",
        "read_api",
        "write_api",
    ]


@pytest.mark.unit
@pytest.mark.requirement("CC-03")
@pytest.mark.parametrize(
    "bad_url",
    ["", "   ", 123, None, "https://api.example.org:999999/v1", "https://["],
)
def test_read_and_write_api_reject_malformed_or_blank_urls(bad_url: Any) -> None:
    """Blank, non-string, or invalid-port URLs raise ValidationError(argument='url')."""
    client = _RecordingClient()
    with pytest.raises(ValidationError) as exc_get:
        read_api(bad_url, client=client)
    assert exc_get.value.argument == "url"

    with pytest.raises(ValidationError) as exc_post:
        write_api(pd.DataFrame({"a": [1]}), bad_url, client=client)
    assert exc_post.value.argument == "url"
    assert not client.get_calls and not client.post_calls


@pytest.mark.unit
@pytest.mark.requirement("CC-08")
@pytest.mark.parametrize(
    "non_https_url",
    [
        "http://api.example.org/v1/data",
        "ftp://api.example.org/v1/data",
        "https:///missing-host",
        "/local/relative/path",
    ],
)
def test_read_and_write_api_enforce_https_before_transport_call(
    non_https_url: str,
) -> None:
    """Non-HTTPS or hostless URLs raise ConfigurationError(key='url') with zero calls."""
    client = _RecordingClient()
    with pytest.raises(ConfigurationError) as exc_get:
        read_api(non_https_url, client=client)
    assert exc_get.value.key == "url"

    with pytest.raises(ConfigurationError) as exc_post:
        write_api(pd.DataFrame({"a": [1]}), non_https_url, client=client)
    assert exc_post.value.key == "url"
    assert not client.get_calls and not client.post_calls


@pytest.mark.unit
@pytest.mark.requirement("CC-03")
@pytest.mark.parametrize("bad_client", [None, object(), "not-a-client"])
def test_read_and_write_api_validate_client(bad_client: Any) -> None:
    """Missing or incompatible client raises ValidationError(argument='client')."""
    with pytest.raises(ValidationError) as exc_get:
        read_api("https://api.example.org/v1", client=bad_client)
    assert exc_get.value.argument == "client"

    with pytest.raises(ValidationError) as exc_post:
        write_api(
            pd.DataFrame({"a": [1]}), "https://api.example.org/v1", client=bad_client
        )
    assert exc_post.value.argument == "client"


@pytest.mark.unit
@pytest.mark.requirement("CC-03")
@pytest.mark.parametrize(
    "bad_params",
    [["a", "b"], {1: "a"}, {"a": 1}, {"a": None}, "a=1"],
)
def test_read_api_rejects_invalid_params(bad_params: Any) -> None:
    """Params must be None or a Mapping[str, str]."""
    client = _RecordingClient()
    with pytest.raises(ValidationError) as exc_info:
        read_api("https://api.example.org/v1", client=client, params=bad_params)
    assert exc_info.value.argument == "params"
    assert not client.get_calls


@pytest.mark.unit
@pytest.mark.requirement("CC-03")
@pytest.mark.requirement("FR-IO-43")
@pytest.mark.parametrize("bad_token", ["", "   ", 123, True])
def test_read_and_write_api_reject_invalid_token(bad_token: Any) -> None:
    """Blank or non-string token raises ValidationError(argument='token')."""
    client = _RecordingClient()
    with pytest.raises(ValidationError) as exc_get:
        read_api("https://api.example.org/v1", client=client, token=bad_token)
    assert exc_get.value.argument == "token"

    with pytest.raises(ValidationError) as exc_post:
        write_api(
            pd.DataFrame({"a": [1]}),
            "https://api.example.org/v1",
            client=client,
            token=bad_token,
        )
    assert exc_post.value.argument == "token"
    assert not client.get_calls and not client.post_calls


@pytest.mark.unit
@pytest.mark.requirement("CC-03")
@pytest.mark.requirement("CC-09")
@pytest.mark.parametrize(
    "bad_timeout", [True, False, 0, -5.0, float("nan"), float("inf"), "5"]
)
def test_read_and_write_api_reject_invalid_timeout(bad_timeout: Any) -> None:
    """Non-finite, non-positive, boolean, or non-numeric timeout_s is rejected."""
    client = _RecordingClient()
    with pytest.raises(ValidationError) as exc_get:
        read_api("https://api.example.org/v1", client=client, timeout_s=bad_timeout)
    assert exc_get.value.argument == "timeout_s"

    with pytest.raises(ValidationError) as exc_post:
        write_api(
            pd.DataFrame({"a": [1]}),
            "https://api.example.org/v1",
            client=client,
            timeout_s=bad_timeout,
        )
    assert exc_post.value.argument == "timeout_s"


@pytest.mark.unit
@pytest.mark.requirement("CC-03")
@pytest.mark.parametrize("bad_flatten", [1, 0, "true", None])
def test_read_api_rejects_non_bool_flatten(bad_flatten: Any) -> None:
    """Flatten must be a strict bool."""
    client = _RecordingClient()
    with pytest.raises(ValidationError) as exc_info:
        read_api("https://api.example.org/v1", client=client, flatten=bad_flatten)
    assert exc_info.value.argument == "flatten"
    assert not client.get_calls


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-40")
@pytest.mark.requirement("FR-IO-43")
@pytest.mark.requirement("CC-09")
def test_read_api_forwards_url_params_auth_header_timeout_and_expected_content_type() -> (
    None
):
    """read_api preserves URL path/query, passes params unmodified, and puts token only in header."""
    client = _RecordingClient(_StubResponse(payload=[{"crop": "maize", "price": 250}]))
    params = {"region": "borgou", "limit": "10"}
    original_params = dict(params)
    url = "https://api.example.org/v1/prices?lang=en"

    df = read_api(
        url,
        client=client,
        params=params,
        token="secret-tok-42",
        timeout_s=12.5,
    )

    assert list(df.columns) == ["crop", "price"]
    assert len(df) == 1
    assert params == original_params
    assert len(client.get_calls) == 1
    call = client.get_calls[0]
    assert call["url"] == url
    assert call["params"] == original_params
    assert call["headers"] == {"Authorization": "Bearer secret-tok-42"}
    assert "secret-tok-42" not in call["url"]
    assert "secret-tok-42" not in str(call["params"])
    assert call["timeout_s"] == 12.5
    assert call["expected_content_type"] == "application/json"


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-40")
@pytest.mark.requirement("FR-IO-41")
@pytest.mark.parametrize(
    "container_key", ["data", "results", "items", "records", "features"]
)
def test_read_api_recognizes_all_five_container_keys(container_key: str) -> None:
    """read_api extracts records from each contractual container key."""
    payload = {
        "meta": {"total": 2},
        container_key: [
            {"id": 1, "crop": "maize"},
            {"id": 2, "crop": "rice"},
        ],
    }
    client = _RecordingClient(_StubResponse(payload=payload))
    df = read_api("https://api.example.org/v1/data", client=client)
    assert list(df.columns) == ["id", "crop"]
    assert df["crop"].tolist() == ["maize", "rice"]
    assert isinstance(df.index, pd.RangeIndex)


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-41")
def test_read_api_applies_strict_container_priority_order() -> None:
    """When multiple container keys coexist, data > results > items > records > features."""
    ordered = ("data", "results", "items", "records", "features")
    for idx, winner in enumerate(ordered):
        payload: dict[str, Any] = {}
        # Place larger lists in lower-priority keys to prove order is not size-based.
        for later in ordered[idx + 1 :]:
            payload[later] = [{"source": later, "n": i} for i in range(5)]
        payload[winner] = [{"source": winner}]
        client = _RecordingClient(_StubResponse(payload=payload))
        df = read_api("https://api.example.org/v1/data", client=client)
        assert df["source"].tolist() == [winner]


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-40")
@pytest.mark.requirement("FR-IO-41")
def test_read_api_handles_plain_object_single_dict_container_and_empty_list() -> None:
    """Plain dict becomes 1-row DataFrame; dict container becomes 1 row; [] becomes empty DataFrame."""
    client_plain = _RecordingClient(
        _StubResponse(payload={"station": "parakou", "temp_c": 31.2})
    )
    df_plain = read_api("https://api.example.org/v1/one", client=client_plain)
    assert len(df_plain) == 1
    assert df_plain.loc[0, "station"] == "parakou"

    client_dict_container = _RecordingClient(
        _StubResponse(payload={"data": {"station": "kandi", "temp_c": 34.0}})
    )
    df_single = read_api("https://api.example.org/v1/one", client=client_dict_container)
    assert len(df_single) == 1
    assert df_single.loc[0, "station"] == "kandi"

    client_empty = _RecordingClient(_StubResponse(payload={"results": []}))
    df_empty = read_api("https://api.example.org/v1/empty", client=client_empty)
    assert len(df_empty) == 0
    assert isinstance(df_empty.index, pd.RangeIndex)


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-40")
def test_read_api_flatten_true_false_and_collision() -> None:
    """flatten=True flattens nested dicts preserving lists and {}; collisions raise DataError."""
    payload = [
        {
            "crop": "maize",
            "location": {"lat": 9.3, "lon": 2.6},
            "tags": ["a", "b"],
            "empty_meta": {},
        }
    ]
    df_flat = read_api(
        "https://api.example.org/v1/items",
        client=_RecordingClient(_StubResponse(payload=payload)),
        flatten=True,
    )
    assert list(df_flat.columns) == [
        "crop",
        "location.lat",
        "location.lon",
        "tags",
        "empty_meta",
    ]
    assert df_flat.loc[0, "tags"] == ["a", "b"]
    assert df_flat.loc[0, "empty_meta"] == {}

    df_nested = read_api(
        "https://api.example.org/v1/items",
        client=_RecordingClient(_StubResponse(payload=payload)),
        flatten=False,
    )
    assert list(df_nested.columns) == ["crop", "location", "tags", "empty_meta"]
    assert df_nested.loc[0, "location"] == {"lat": 9.3, "lon": 2.6}

    collision_payload = [{"a.b": 1, "a": {"b": 2}}]
    with pytest.raises(DataError):
        read_api(
            "https://api.example.org/v1/collision",
            client=_RecordingClient(_StubResponse(payload=collision_payload)),
            flatten=True,
        )


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-40")
@pytest.mark.requirement("FR-IO-41")
@pytest.mark.parametrize(
    "non_tabular",
    [
        42,
        "scalar-string",
        True,
        None,
        [1, 2, 3],
        [{"a": 1}, "not-a-dict"],
        {"data": 123},
        {"results": "not-tabular"},
        {"items": [1, 2]},
        {"records": None},
    ],
)
def test_read_api_rejects_non_tabular_json_payloads_with_data_error(
    non_tabular: Any,
) -> None:
    """Valid JSON that cannot form tabular records raises DataError."""
    client = _RecordingClient(_StubResponse(payload=non_tabular))
    with pytest.raises(DataError):
        read_api("https://api.example.org/v1/bad", client=client)


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-42")
@pytest.mark.parametrize(
    "valid_ct",
    [
        "application/json",
        "application/json; charset=utf-8",
        "APPLICATION/JSON;charset=UTF-8",
        "application/vnd.api+json",
        "application/problem+json; charset=utf-8",
    ],
)
def test_read_api_accepts_json_and_plus_json_content_types(valid_ct: str) -> None:
    """application/json and application/*+json Content-Types are accepted."""
    client = _RecordingClient(
        _StubResponse(content_type=valid_ct, payload=[{"ok": True}])
    )
    df = read_api("https://api.example.org/v1/ct", client=client)
    assert len(df) == 1


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-42")
@pytest.mark.parametrize(
    "bad_ct",
    [
        None,
        "",
        "text/html",
        "text/html; charset=utf-8",
        "text/plain",
        "application/+json",
    ],
)
def test_read_api_rejects_non_json_content_type_with_source_unavailable_error(
    bad_ct: str | None,
) -> None:
    """Missing or non-JSON Content-Type raises SourceUnavailableError mentioning received type."""
    client = _RecordingClient(_StubResponse(content_type=bad_ct, payload=[{"a": 1}]))
    with pytest.raises(SourceUnavailableError) as exc_info:
        read_api("https://api.example.org/v1/html", client=client)
    assert str(bad_ct) in str(exc_info.value)
    assert exc_info.value.source == "api.example.org"


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-42")
@pytest.mark.parametrize(
    "json_exc",
    [
        json.JSONDecodeError("Expecting value", "<html>", 0),
        ValueError("invalid json"),
        UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid"),
        SourceUnavailableError(
            "Malformed JSON", source="api.example.org", status_code=200
        ),
    ],
)
def test_read_api_translates_invalid_json_body_to_source_unavailable_error(
    json_exc: Exception,
) -> None:
    """JSON decode failures raise SourceUnavailableError with received Content-Type."""
    client = _RecordingClient(
        _StubResponse(content_type="application/json", json_error=json_exc)
    )
    with pytest.raises(SourceUnavailableError) as exc_info:
        read_api("https://api.example.org/v1/broken", client=client)
    assert "application/json" in str(exc_info.value)
    assert exc_info.value.__cause__ is json_exc


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-40")
@pytest.mark.parametrize("status_code", [302, 400, 401, 404, 500, 503])
def test_read_and_write_api_raise_source_unavailable_on_non_2xx(
    status_code: int,
) -> None:
    """Non-2xx HTTP status codes raise SourceUnavailableError with status_code."""
    client = _RecordingClient(_StubResponse(status_code=status_code))
    with pytest.raises(SourceUnavailableError) as exc_get:
        read_api("https://api.example.org/v1/err", client=client)
    assert exc_get.value.status_code == status_code

    with pytest.raises(SourceUnavailableError) as exc_post:
        write_api(
            pd.DataFrame({"a": [1]}), "https://api.example.org/v1/err", client=client
        )
    assert exc_post.value.status_code == status_code


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-40")
@pytest.mark.parametrize(
    "transport_err",
    [TimeoutError("timed out"), ConnectionError("reset"), OSError("network down")],
)
def test_read_and_write_api_translate_network_errors_to_source_unavailable(
    transport_err: Exception,
) -> None:
    """Transport network exceptions are translated to SourceUnavailableError."""
    client = _RecordingClient(error=transport_err)
    with pytest.raises(SourceUnavailableError) as exc_get:
        read_api("https://api.example.org/v1/net", client=client)
    assert exc_get.value.source == "api.example.org"

    with pytest.raises(SourceUnavailableError) as exc_post:
        write_api(
            pd.DataFrame({"a": [1]}), "https://api.example.org/v1/net", client=client
        )
    assert exc_post.value.source == "api.example.org"


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-40")
@pytest.mark.requirement("FR-IO-43")
def test_write_api_serializes_records_normalizes_types_and_does_not_mutate_df() -> None:
    """write_api posts strict JSON records with nulls/dates/NumPy scalars without mutating input."""
    df = pd.DataFrame(
        {
            "crop": ["maize", None],
            "price": [np.float64(250.5), np.nan],
            "qty": pd.Series([10, pd.NA], dtype="Int64"),
            "day": [date(2026, 6, 1), pd.NaT],
            "ts": [datetime(2026, 6, 1, 12, 0, tzinfo=UTC), pd.NaT],
        }
    )
    snapshot = df.copy(deep=True)
    client = _RecordingClient(_StubResponse(status_code=201))

    result = write_api(
        df,
        "https://api.example.org/v1/prices",
        client=client,
        token="post-tok-99",
        timeout_s=7.5,
    )

    assert result is True
    pd.testing.assert_frame_equal(df, snapshot)
    assert len(client.post_calls) == 1
    call = client.post_calls[0]
    assert call["headers"] == {"Authorization": "Bearer post-tok-99"}
    assert call["timeout_s"] == 7.5
    assert call["json_body"] == [
        {
            "crop": "maize",
            "price": 250.5,
            "qty": 10,
            "day": "2026-06-01",
            "ts": "2026-06-01T12:00:00+00:00",
        },
        {
            "crop": None,
            "price": None,
            "qty": None,
            "day": None,
            "ts": None,
        },
    ]


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-40")
def test_write_api_handles_empty_dataframe() -> None:
    """Empty DataFrame posts an empty JSON array and returns True on 2xx."""
    client = _RecordingClient(_StubResponse(status_code=200))
    assert (
        write_api(pd.DataFrame(), "https://api.example.org/v1/empty", client=client)
        is True
    )
    assert client.post_calls[0]["json_body"] == []


@pytest.mark.unit
@pytest.mark.requirement("CC-03")
def test_write_api_rejects_non_dataframe_data() -> None:
    """Non-DataFrame data raises ValidationError(argument='data') before HTTP call."""
    client = _RecordingClient()
    with pytest.raises(ValidationError) as exc_info:
        write_api([{"a": 1}], "https://api.example.org/v1/data", client=client)  # type: ignore[arg-type]
    assert exc_info.value.argument == "data"
    assert not client.post_calls


@pytest.mark.unit
@pytest.mark.requirement("FR-IO-40")
@pytest.mark.parametrize(
    "bad_df",
    [
        pd.DataFrame({"x": [math.inf]}),
        pd.DataFrame({"x": [-math.inf]}),
        pd.DataFrame({"x": [object()]}),
        pd.DataFrame([[1, 2]], columns=["dup", "dup"]),
        pd.DataFrame({"x": ["\ud800"]}),
    ],
)
def test_write_api_rejects_unserializable_dataframes_before_http_call(
    bad_df: pd.DataFrame,
) -> None:
    """Non-finite floats, arbitrary objects, duplicate columns, and surrogates raise DataError."""
    client = _RecordingClient()
    with pytest.raises(DataError):
        write_api(bad_df, "https://api.example.org/v1/data", client=client)
    assert not client.post_calls
