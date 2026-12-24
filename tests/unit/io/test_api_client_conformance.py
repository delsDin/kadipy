"""Static and runtime conformance tests between ``kadi._http.HttpClient`` and ``HttpRequester``."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from kadi._http import HttpClient, HttpResponse, JsonValue
from kadi.config import Settings
from kadi.errors import SourceUnavailableError
from kadi.io import HttpRequester, ping, read_api, write_api


class _InMemoryTransport:
    """Deterministic in-memory ``HttpTransport`` for zero-network conformance tests."""

    def __init__(self, responses: list[HttpResponse | Exception]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def send(
        self,
        method: str,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        json_body: JsonValue = None,
        timeout_s: float,
        allow_redirects: bool = False,
    ) -> HttpResponse:
        self.calls.append(
            {
                "method": method,
                "url": url,
                "params": params,
                "headers": headers,
                "json_body": json_body,
                "timeout_s": timeout_s,
                "allow_redirects": allow_redirects,
            }
        )
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _accept_requester(client: HttpRequester) -> HttpRequester:
    """Static type-checking witness proving ``HttpClient`` satisfies ``HttpRequester``."""
    return client


def _make_settings(*, max_retries: int = 2) -> Settings:
    cache_dir = Path("/tmp/kadi-conformance-cache")
    return Settings(
        cache_dir=cache_dir,
        cache_db_path=cache_dir / "cache.db",
        http_timeout_s=8.0,
        http_max_retries=max_retries,
        http_backoff_base_s=0.1,
    )


@pytest.mark.unit
@pytest.mark.requirement("ADR-0007")
@pytest.mark.requirement("FR-IO-40")
@pytest.mark.requirement("CC-09")
@pytest.mark.requirement("CC-10")
def test_http_client_satisfies_http_requester_for_read_api_with_retry() -> None:
    """Real HttpClient passes structural typing, retries GET via kadi._http, and feeds read_api."""
    sleeps: list[float] = []
    body = json.dumps(
        {"data": [{"crop": "maize", "loc": {"lat": 9.3, "lon": 2.6}}]}
    ).encode("utf-8")
    transport = _InMemoryTransport(
        [
            HttpResponse(
                status_code=503,
                url="https://api.example.org/v1/prices",
                headers={"Content-Type": "application/json"},
                content=b"{}",
                content_type="application/json",
            ),
            HttpResponse(
                status_code=200,
                url="https://api.example.org/v1/prices",
                headers={"Content-Type": "application/json; charset=utf-8"},
                content=body,
                content_type="application/json; charset=utf-8",
            ),
        ]
    )
    client = HttpClient(
        _make_settings(max_retries=2),
        transport=transport,
        sleep=sleeps.append,
    )
    requester: HttpRequester = _accept_requester(client)

    df = read_api(
        "https://api.example.org/v1/prices",
        client=requester,
        params={"crop": "maize"},
        token="conformance-token",
        timeout_s=4.5,
    )

    assert list(df.columns) == ["crop", "loc.lat", "loc.lon"]
    assert df.loc[0, "crop"] == "maize"
    assert len(transport.calls) == 2
    assert len(sleeps) == 1
    assert transport.calls[0]["timeout_s"] == 4.5
    assert transport.calls[0]["headers"] == {
        "Authorization": "Bearer conformance-token"
    }


@pytest.mark.unit
@pytest.mark.requirement("ADR-0007")
@pytest.mark.requirement("FR-IO-42")
def test_http_client_html_response_surfaces_source_unavailable_with_content_type() -> (
    None
):
    """HttpClient enforces expected_content_type='application/json' for read_api."""
    transport = _InMemoryTransport(
        [
            HttpResponse(
                status_code=200,
                url="https://api.example.org/v1/prices",
                headers={"Content-Type": "text/html"},
                content=b"<html><body>Maintenance</body></html>",
                content_type="text/html",
            )
        ]
    )
    client = HttpClient(_make_settings(max_retries=0), transport=transport)

    with pytest.raises(SourceUnavailableError) as exc_info:
        read_api("https://api.example.org/v1/prices", client=client)
    assert "text/html" in str(exc_info.value)


@pytest.mark.unit
@pytest.mark.requirement("ADR-0007")
@pytest.mark.requirement("FR-IO-42")
def test_http_client_invalid_json_body_preserves_content_type_and_cause() -> None:
    """Malformed JSON decoded via real HttpClient includes received Content-Type and cause."""
    transport = _InMemoryTransport(
        [
            HttpResponse(
                status_code=200,
                url="https://api.example.org/v1/prices",
                headers={"Content-Type": "application/json; charset=utf-8"},
                content=b"{not-valid-json",
                content_type="application/json; charset=utf-8",
            )
        ]
    )
    client = HttpClient(_make_settings(max_retries=0), transport=transport)

    with pytest.raises(SourceUnavailableError) as exc_info:
        read_api("https://api.example.org/v1/prices", client=client)
    assert "application/json; charset=utf-8" in str(exc_info.value)
    assert exc_info.value.status_code == 200
    assert isinstance(exc_info.value.__cause__, SourceUnavailableError)


@pytest.mark.unit
@pytest.mark.requirement("ADR-0007")
@pytest.mark.requirement("FR-IO-40")
@pytest.mark.requirement("CC-10")
def test_http_client_satisfies_http_requester_for_write_api_without_post_retry() -> (
    None
):
    """Real HttpClient executes POST via write_api and never auto-retries failed POST."""
    ok_transport = _InMemoryTransport(
        [
            HttpResponse(
                status_code=201,
                url="https://api.example.org/v1/prices",
                headers={"Content-Type": "application/json"},
                content=b'{"created": 1}',
                content_type="application/json",
            )
        ]
    )
    ok_client = HttpClient(_make_settings(max_retries=2), transport=ok_transport)
    df = pd.DataFrame({"crop": ["sorghum"], "price": [320]})

    assert (
        write_api(
            df,
            "https://api.example.org/v1/prices",
            client=ok_client,
            token="post-secret",
            timeout_s=6.0,
        )
        is True
    )
    assert len(ok_transport.calls) == 1
    assert ok_transport.calls[0]["method"] == "POST"
    assert ok_transport.calls[0]["json_body"] == [{"crop": "sorghum", "price": 320}]
    assert ok_transport.calls[0]["timeout_s"] == 6.0
    assert ok_transport.calls[0]["headers"] == {"Authorization": "Bearer post-secret"}

    fail_transport = _InMemoryTransport(
        [
            HttpResponse(
                status_code=503,
                url="https://api.example.org/v1/prices",
                headers={},
                content=b"",
                content_type=None,
            )
        ]
    )
    fail_client = HttpClient(_make_settings(max_retries=3), transport=fail_transport)
    with pytest.raises(SourceUnavailableError) as exc_info:
        write_api(df, "https://api.example.org/v1/prices", client=fail_client)
    assert exc_info.value.status_code == 503
    assert len(fail_transport.calls) == 1


@pytest.mark.unit
@pytest.mark.requirement("ADR-0007")
@pytest.mark.requirement("FR-IO-52")
def test_http_client_works_with_ping_for_reachable_unreachable_and_http_urls() -> None:
    """Ping uses HttpClient GET without Content-Type restriction and returns bool safely."""
    transport = _InMemoryTransport(
        [
            HttpResponse(
                status_code=200,
                url="https://api.example.org/health",
                headers={"Content-Type": "text/plain"},
                content=b"ok",
                content_type="text/plain",
            ),
            HttpResponse(
                status_code=503,
                url="https://api.example.org/health",
                headers={},
                content=b"down",
                content_type="text/plain",
            ),
        ]
    )
    client = HttpClient(_make_settings(max_retries=0), transport=transport)

    assert ping("https://api.example.org/health", client=client, timeout_s=2.0) is True
    assert ping("https://api.example.org/health", client=client, timeout_s=2.0) is False
    assert ping("http://api.example.org/health", client=client) is False
    assert len(transport.calls) == 2
