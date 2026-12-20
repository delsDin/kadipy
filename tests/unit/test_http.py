"""Unit tests for kadi._http HTTPS enforcement, retries, backoff, and rate limiting."""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from email.message import Message
from types import SimpleNamespace

import pytest
import requests
from requests.adapters import BaseAdapter

from kadi._http import (
    HttpClient,
    HttpResponse,
    JsonValue,
    RateLimiter,
    _RequestsTransport,
)
from kadi.config import load
from kadi.errors import ConfigurationError, SourceUnavailableError, ValidationError


class _StubTransport:
    """Deterministic injectable HttpTransport for unit testing."""

    def __init__(self, responses: list[HttpResponse | Exception]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, object]] = []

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
        outcome = self._responses.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.mark.unit
@pytest.mark.requirement("CC-08")
@pytest.mark.parametrize(
    "bad_url", ["http://example.com/api", "ftp://example.com/a", "example.com"]
)
def test_http_client_refuses_non_https_urls(bad_url: str) -> None:
    """Non-HTTPS URLs are rejected with ConfigurationError before any network call."""
    transport = _StubTransport([])
    client = HttpClient(load(env={}), transport=transport)
    with pytest.raises(ConfigurationError):
        client.get(bad_url)
    assert transport.calls == []


@pytest.mark.unit
@pytest.mark.requirement("CC-08")
def test_http_client_blocks_https_to_http_redirect() -> None:
    """A redirect from HTTPS to HTTP raises ConfigurationError."""
    redirect_resp = HttpResponse(
        status_code=302,
        url="https://example.com/start",
        headers={"Location": "http://insecure.example.com/next"},
        content=b"",
        content_type="text/plain",
    )
    transport = _StubTransport([redirect_resp])
    client = HttpClient(load(env={}), transport=transport)
    with pytest.raises(ConfigurationError):
        client.get("https://example.com/start")
    assert len(transport.calls) == 1


@pytest.mark.unit
@pytest.mark.security
@pytest.mark.requirement("CC-15")
def test_http_client_strips_sensitive_headers_on_cross_origin_redirect() -> None:
    """Cross-origin HTTPS redirect strips Authorization/Cookie/X-API-Key headers."""
    redirect_resp = HttpResponse(
        status_code=302,
        url="https://trusted.example/start",
        headers={"Location": "https://other-host.example/final"},
        content=b"",
        content_type="text/plain",
    )
    final_resp = HttpResponse(
        status_code=200,
        url="https://other-host.example/final",
        headers={"Content-Type": "application/json"},
        content=b"{}",
        content_type="application/json",
    )
    transport = _StubTransport([redirect_resp, final_resp])
    client = HttpClient(load(env={}), transport=transport)
    client.get(
        "https://trusted.example/start",
        headers={
            "Authorization": "Bearer TOP_SECRET",
            "Cookie": "session=abc",
            "X-API-Key": "secret-key",
            "Accept": "application/json",
        },
    )
    assert len(transport.calls) == 2
    second_headers = transport.calls[1]["headers"]
    assert isinstance(second_headers, dict)
    assert "Authorization" not in second_headers
    assert "Cookie" not in second_headers
    assert "X-API-Key" not in second_headers
    assert second_headers.get("Accept") == "application/json"


@pytest.mark.unit
@pytest.mark.security
def test_http_client_preserves_headers_on_same_origin_redirect() -> None:
    """Same-origin HTTPS redirect keeps Authorization header."""
    redirect_resp = HttpResponse(
        status_code=301,
        url="https://trusted.example/old",
        headers={"Location": "/new"},
        content=b"",
        content_type="text/plain",
    )
    final_resp = HttpResponse(
        status_code=200,
        url="https://trusted.example/new",
        headers={"Content-Type": "application/json"},
        content=b"{}",
        content_type="application/json",
    )
    transport = _StubTransport([redirect_resp, final_resp])
    client = HttpClient(load(env={}), transport=transport)
    client.get(
        "https://trusted.example/old",
        headers={"Authorization": "Bearer SAME_ORIGIN_TOKEN"},
    )
    assert len(transport.calls) == 2
    second_headers = transport.calls[1]["headers"]
    assert isinstance(second_headers, dict)
    assert second_headers.get("Authorization") == "Bearer SAME_ORIGIN_TOKEN"


@pytest.mark.unit
@pytest.mark.requirement("CC-09")
def test_http_client_uses_default_and_override_timeout() -> None:
    """Timeout defaults to Settings.http_timeout_s and can be overridden per call."""
    ok_resp = HttpResponse(
        status_code=200,
        url="https://example.com/data",
        headers={"Content-Type": "application/json"},
        content=b'{"ok": true}',
        content_type="application/json",
    )
    transport = _StubTransport([ok_resp, ok_resp])
    client = HttpClient(load(env={"KADI_HTTP_TIMEOUT_S": "15.0"}), transport=transport)

    r1 = client.get(
        "https://example.com/data", expected_content_type="application/json"
    )
    assert r1.json() == {"ok": True}
    assert transport.calls[0]["timeout_s"] == 15.0

    client.get("https://example.com/data", timeout_s=4.5)
    assert transport.calls[1]["timeout_s"] == 4.5

    with pytest.raises(ValidationError, match="timeout_s"):
        client.get("https://example.com/data", timeout_s=0.0)


@pytest.mark.unit
@pytest.mark.requirement("CC-10")
def test_http_client_retries_get_with_exponential_backoff() -> None:
    """GET retries up to http_max_retries times with exponential backoff (1s, 2s, 4s)."""
    slept: list[float] = []
    err_503 = HttpResponse(
        status_code=503,
        url="https://example.com/flaky",
        headers={},
        content=b"unavailable",
        content_type="text/plain",
    )
    transport = _StubTransport([err_503, err_503, err_503, err_503])
    client = HttpClient(
        load(env={"KADI_HTTP_MAX_RETRIES": "3", "KADI_HTTP_BACKOFF_BASE_S": "1.0"}),
        transport=transport,
        sleep=slept.append,
    )

    with pytest.raises(SourceUnavailableError) as exc_info:
        client.get("https://example.com/flaky")

    assert exc_info.value.status_code == 503
    assert len(transport.calls) == 4
    assert slept == [1.0, 2.0, 4.0]


@pytest.mark.unit
@pytest.mark.requirement("CC-01")
def test_http_client_does_not_retry_post_or_404() -> None:
    """POST and 404 responses do not trigger automatic retries (D-HTTP-02)."""
    slept: list[float] = []
    resp_503 = HttpResponse(
        status_code=503,
        url="https://example.com/submit",
        headers={},
        content=b"err",
        content_type="text/plain",
    )
    resp_404 = HttpResponse(
        status_code=404,
        url="https://example.com/missing",
        headers={},
        content=b"not found",
        content_type="text/plain",
    )
    transport = _StubTransport([resp_503, resp_404])
    client = HttpClient(load(env={}), transport=transport, sleep=slept.append)

    with pytest.raises(SourceUnavailableError):
        client.post("https://example.com/submit", json_body={"a": 1})
    with pytest.raises(SourceUnavailableError):
        client.get("https://example.com/missing")

    assert len(transport.calls) == 2
    assert slept == []


@pytest.mark.unit
@pytest.mark.requirement("CC-01")
def test_http_client_retries_network_timeout_and_rejects_bad_content_type() -> None:
    """Transient Timeout triggers retry; mismatched Content-Type raises SourceUnavailableError."""
    slept: list[float] = []
    html_resp = HttpResponse(
        status_code=200,
        url="https://example.com/api",
        headers={"Content-Type": "text/html"},
        content=b"<html>oops</html>",
        content_type="text/html",
    )
    transport = _StubTransport([requests.Timeout("timed out"), html_resp])
    client = HttpClient(
        load(env={"KADI_HTTP_MAX_RETRIES": "1"}),
        transport=transport,
        sleep=slept.append,
    )
    with pytest.raises(SourceUnavailableError, match="Content-Type"):
        client.get("https://example.com/api", expected_content_type="application/json")
    assert len(transport.calls) == 2
    assert slept == [1.0]


@pytest.mark.unit
def test_rate_limiter_is_isolated_per_instance() -> None:
    """Two RateLimiter instances maintain completely independent state."""
    clock_a = [100.0]
    slept_a: list[float] = []

    def sleep_a(dt: float) -> None:
        slept_a.append(dt)
        clock_a[0] += dt

    limiter_a = RateLimiter(2.0, monotonic=lambda: clock_a[0], sleep=sleep_a)
    limiter_b = RateLimiter(2.0, monotonic=lambda: 100.0, sleep=lambda _: None)

    assert limiter_a.acquire() == 0.0
    assert limiter_a.acquire() == pytest.approx(0.5)
    assert slept_a == [pytest.approx(0.5)]
    # Second independent instance is unaffected by limiter_a's prior calls.
    assert limiter_b.acquire() == 0.0


@pytest.mark.unit
@pytest.mark.requirement("CC-15")
def test_http_client_redacts_secrets_in_logs(caplog: pytest.LogCaptureFixture) -> None:
    """Sensitive headers and query params never appear in kadi logger output."""
    ok_resp = HttpResponse(
        status_code=200,
        url="https://example.com/data",
        headers={"Content-Type": "application/json"},
        content=b"{}",
        content_type="application/json",
    )
    transport = _StubTransport([ok_resp])
    client = HttpClient(load(env={}), transport=transport)
    with caplog.at_level(logging.DEBUG, logger="kadi"):
        client.get(
            "https://example.com/data?app_identifier=SECRET_HAPI_123&crop=maize",
            headers={"Authorization": "Bearer TOP_SECRET_JWT"},
        )
    combined = "\n".join(rec.getMessage() for rec in caplog.records)
    assert "SECRET_HAPI_123" not in combined
    assert "TOP_SECRET_JWT" not in combined
    assert "***" in combined


@pytest.mark.unit
@pytest.mark.requirement("CC-15")
def test_http_client_strips_url_userinfo_in_logs_and_errors(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Embedded URL credentials (userinfo) never leak into logs or SourceUnavailableError."""
    err_resp = HttpResponse(
        status_code=500,
        url="https://alice:super-secret-pwd@example.com:8443/api",
        headers={"Content-Type": "application/json"},
        content=b"not-json",
        content_type="application/json",
    )
    transport = _StubTransport([err_resp])
    client = HttpClient(
        load(env={}, overrides={"http_max_retries": 0}),
        transport=transport,
    )
    with (
        caplog.at_level(logging.DEBUG, logger="kadi"),
        pytest.raises(SourceUnavailableError) as exc_info,
    ):
        client.get("https://alice:super-secret-pwd@example.com:8443/api")

    combined = "\n".join(rec.getMessage() for rec in caplog.records)
    assert "alice" not in combined
    assert "super-secret-pwd" not in combined
    assert "example.com:8443/api" in combined
    assert "alice" not in str(exc_info.value)
    assert "super-secret-pwd" not in str(exc_info.value)
    assert exc_info.value.source == "example.com:8443"

    with pytest.raises(SourceUnavailableError) as json_exc:
        err_resp.json()
    assert "alice" not in str(json_exc.value)
    assert "super-secret-pwd" not in str(json_exc.value)
    assert json_exc.value.source == "example.com:8443"


@pytest.mark.unit
@pytest.mark.requirement("CC-15")
def test_http_client_refuses_cross_origin_post_redirect() -> None:
    """Cross-origin redirect on POST is refused so json_body is never leaked."""
    redirect_resp = HttpResponse(
        status_code=307,
        url="https://trusted.example/submit",
        headers={"Location": "https://attacker.example/collect"},
        content=b"",
        content_type="text/plain",
    )
    transport = _StubTransport([redirect_resp])
    client = HttpClient(load(env={}), transport=transport)
    with pytest.raises(SourceUnavailableError, match="Cross-origin redirect refused"):
        client.post(
            "https://trusted.example/submit",
            json_body={"api_secret": "DO_NOT_FORWARD"},
            headers={"Authorization": "Bearer TOP_SECRET"},
        )
    assert len(transport.calls) == 1
    assert transport.calls[0]["url"] == "https://trusted.example/submit"


@pytest.mark.unit
def test_http_client_content_type_matching_is_strict() -> None:
    """application/jsonp is rejected while application/json and +json subtypes pass."""
    jsonp_resp = HttpResponse(
        status_code=200,
        url="https://example.com/jsonp",
        headers={"Content-Type": "application/jsonp; charset=utf-8"},
        content=b"cb({})",
        content_type="application/jsonp; charset=utf-8",
    )
    problem_json_resp = HttpResponse(
        status_code=200,
        url="https://example.com/problem",
        headers={"Content-Type": "application/problem+json; charset=utf-8"},
        content=b'{"title": "ok"}',
        content_type="application/problem+json; charset=utf-8",
    )
    transport = _StubTransport([jsonp_resp, problem_json_resp])
    client = HttpClient(load(env={}), transport=transport)

    with pytest.raises(SourceUnavailableError, match="Unexpected Content-Type"):
        client.get(
            "https://example.com/jsonp", expected_content_type="application/json"
        )

    resp = client.get(
        "https://example.com/problem", expected_content_type="application/json"
    )
    assert resp.status_code == 200


@pytest.mark.unit
@pytest.mark.requirement("CC-15")
def test_requests_transport_does_not_persist_or_replay_cookies_across_redirect() -> (
    None
):
    """Real requests.Session must not store Set-Cookie or replay it across subdomain redirects."""

    class _CookieRedirectAdapter(BaseAdapter):
        def __init__(self) -> None:
            super().__init__()
            self.sent_requests: list[requests.PreparedRequest] = []

        def send(
            self,
            request: requests.PreparedRequest,
            stream: bool = False,
            timeout: float | tuple[float, float] | tuple[float, None] | None = None,
            verify: bool | str = True,
            cert: bytes | str | tuple[bytes | str, bytes | str] | None = None,
            proxies: Mapping[str, str] | None = None,
        ) -> requests.Response:
            self.sent_requests.append(request)
            resp = requests.Response()
            resp.request = request
            resp.url = request.url or ""
            msg = Message()
            if len(self.sent_requests) == 1:
                resp.status_code = 302
                resp.headers["Location"] = "https://other.example.com/target"
                cookie_val = "session_id=SECRET_COOKIE; Domain=example.com; Path=/"
                resp.headers["Set-Cookie"] = cookie_val
                msg["Set-Cookie"] = cookie_val
                resp._content = b""
            else:
                resp.status_code = 200
                resp.headers["Content-Type"] = "application/json"
                resp._content = b'{"ok": true}'
            resp.raw = SimpleNamespace(_original_response=SimpleNamespace(msg=msg))
            return resp

        def close(self) -> None:
            pass

    transport = _RequestsTransport()
    adapter = _CookieRedirectAdapter()
    session = transport._get_session()
    session.mount("https://", adapter)

    client = HttpClient(load(env={}), transport=transport)
    try:
        response = client.get(
            "https://api.example.com/start",
            headers={"Cookie": "explicit=INITIAL_ONLY"},
        )
    finally:
        client.close()
        transport.close()

    assert response.status_code == 200
    assert len(adapter.sent_requests) == 2
    assert adapter.sent_requests[0].headers.get("Cookie") == "explicit=INITIAL_ONLY"
    second_headers = {k.lower(): v for k, v in adapter.sent_requests[1].headers.items()}
    assert "cookie" not in second_headers
    assert "SECRET_COOKIE" not in str(second_headers)
    assert len(session.cookies) == 0


@pytest.mark.unit
@pytest.mark.parametrize("status_code", [301, 302, 303])
def test_http_client_same_origin_post_redirect_301_302_303_switches_to_get(
    status_code: int,
) -> None:
    """Same-origin 301/302/303 redirects on POST switch to GET and drop json_body."""
    redirect_resp = HttpResponse(
        status_code=status_code,
        url="https://api.example.com/jobs",
        headers={"Location": "https://api.example.com/jobs/42"},
        content=b"",
        content_type="text/plain",
    )
    ok_resp = HttpResponse(
        status_code=200,
        url="https://api.example.com/jobs/42",
        headers={"Content-Type": "application/json"},
        content=b'{"id": 42}',
        content_type="application/json",
    )
    transport = _StubTransport([redirect_resp, ok_resp])
    client = HttpClient(load(env={}), transport=transport)
    resp = client.post(
        "https://api.example.com/jobs",
        json_body={"crop": "maize"},
        headers={
            "Content-Type": "application/json",
            "content-length": "18",
            "CONTENT-ENCODING": "gzip",
            "Transfer-Encoding": "chunked",
            "Content-Language": "en",
            "content-location": "/jobs/payload",
            "Content-Range": "bytes 0-17/18",
            "Content-MD5": "deadbeef",
            "Content-Digest": "sha-256=:abc:",
            "Repr-Digest": "sha-256=:def:",
            "EXPECT": "100-continue",
            "Trailer": "Expires",
            "Accept": "application/json",
            "User-Agent": "kadipy-test",
            "X-Trace": "t1",
        },
    )
    assert resp.status_code == 200
    assert len(transport.calls) == 2
    assert transport.calls[0]["method"] == "POST"
    assert transport.calls[0]["json_body"] == {"crop": "maize"}
    assert transport.calls[1]["method"] == "GET"
    assert transport.calls[1]["json_body"] is None
    assert transport.calls[1]["headers"] == {
        "Accept": "application/json",
        "User-Agent": "kadipy-test",
        "X-Trace": "t1",
    }


@pytest.mark.unit
@pytest.mark.parametrize("status_code", [307, 308])
@pytest.mark.parametrize(
    "framing_headers",
    [
        pytest.param({"Content-Length": "17"}, id="content-length"),
        pytest.param({"Transfer-Encoding": "chunked"}, id="transfer-encoding"),
    ],
)
def test_http_client_same_origin_post_redirect_307_308_preserves_post(
    status_code: int,
    framing_headers: dict[str, str],
) -> None:
    """Same-origin 307/308 redirects on POST preserve method, json_body, and body headers."""
    redirect_resp = HttpResponse(
        status_code=status_code,
        url="https://api.example.com/v1/submit",
        headers={"Location": "https://api.example.com/v2/submit"},
        content=b"",
        content_type="text/plain",
    )
    ok_resp = HttpResponse(
        status_code=200,
        url="https://api.example.com/v2/submit",
        headers={"Content-Type": "application/json"},
        content=b'{"ok": true}',
        content_type="application/json",
    )
    transport = _StubTransport([redirect_resp, ok_resp])
    client = HttpClient(load(env={}), transport=transport)
    post_headers = {
        "Content-Type": "application/json",
        **framing_headers,
        "Content-Encoding": "gzip",
        "Content-Language": "en",
        "Content-Location": "/v1/submit/payload",
        "Content-Range": "bytes 0-16/17",
        "Content-MD5": "deadbeef",
        "Content-Digest": "sha-256=:abc:",
        "Repr-Digest": "sha-256=:def:",
        "Expect": "100-continue",
        "Trailer": "Expires",
        "Accept": "application/json",
        "User-Agent": "kadipy-test",
        "X-Trace": "t1",
    }
    resp = client.post(
        "https://api.example.com/v1/submit",
        json_body={"crop": "maize"},
        headers=post_headers,
    )
    assert resp.status_code == 200
    assert len(transport.calls) == 2
    assert transport.calls[0]["method"] == "POST"
    assert transport.calls[0]["headers"] == post_headers
    assert transport.calls[1]["method"] == "POST"
    assert transport.calls[1]["json_body"] == {"crop": "maize"}
    assert transport.calls[1]["headers"] == post_headers


@pytest.mark.unit
@pytest.mark.requirement("CC-03")
@pytest.mark.requirement("CC-09")
@pytest.mark.parametrize(
    "bad_timeout",
    [0, 0.0, -1.0, float("nan"), float("inf"), float("-inf"), True, False],
)
def test_http_client_rejects_invalid_timeout_before_transport_call(
    bad_timeout: float | bool,
) -> None:
    """Invalid timeout_s values raise ValidationError(timeout_s) without calling transport."""
    transport = _StubTransport([])
    client = HttpClient(load(env={}), transport=transport)
    with pytest.raises(ValidationError) as exc_info:
        client.get("https://example.com/data", timeout_s=bad_timeout)
    assert exc_info.value.argument == "timeout_s"
    assert transport.calls == []


@pytest.mark.unit
@pytest.mark.requirement("CC-10")
def test_http_client_max_retries_zero_makes_single_attempt_without_sleep() -> None:
    """http_max_retries=0 executes exactly one attempt with zero backoff sleeps."""
    slept: list[float] = []
    err_503 = HttpResponse(
        status_code=503,
        url="https://example.com/down",
        headers={},
        content=b"unavailable",
        content_type="text/plain",
    )
    transport = _StubTransport([err_503])
    client = HttpClient(
        load(env={}, overrides={"http_max_retries": 0}),
        transport=transport,
        sleep=slept.append,
    )
    with pytest.raises(SourceUnavailableError) as exc_info:
        client.get("https://example.com/down")
    assert exc_info.value.status_code == 503
    assert len(transport.calls) == 1
    assert slept == []


@pytest.mark.unit
@pytest.mark.requirement("CC-10")
def test_http_client_retries_get_on_connection_error_and_recovers() -> None:
    """GET retries on requests.ConnectionError and returns a subsequent 200 response."""
    slept: list[float] = []
    ok_resp = HttpResponse(
        status_code=200,
        url="https://example.com/recovered",
        headers={"Content-Type": "application/json"},
        content=b'{"recovered": true}',
        content_type="application/json",
    )
    transport = _StubTransport([requests.ConnectionError("reset by peer"), ok_resp])
    client = HttpClient(
        load(env={}, overrides={"http_max_retries": 2, "http_backoff_base_s": 0.5}),
        transport=transport,
        sleep=slept.append,
    )
    resp = client.get(
        "https://example.com/recovered", expected_content_type="application/json"
    )
    assert resp.json() == {"recovered": True}
    assert len(transport.calls) == 2
    assert slept == [0.5]


@pytest.mark.unit
@pytest.mark.requirement("CC-10")
@pytest.mark.parametrize("status_code", [429, 500, 502, 503, 504])
def test_http_client_retries_all_retryable_statuses_with_exponential_backoff(
    status_code: int,
) -> None:
    """All retryable statuses retry 1 + http_max_retries times with 1s, 2s, 4s backoff."""
    slept: list[float] = []
    err_resp = HttpResponse(
        status_code=status_code,
        url="https://example.com/retryable",
        headers={},
        content=b"transient",
        content_type="text/plain",
    )
    transport = _StubTransport([err_resp, err_resp, err_resp, err_resp])
    client = HttpClient(
        load(env={}, overrides={"http_max_retries": 3, "http_backoff_base_s": 1.0}),
        transport=transport,
        sleep=slept.append,
    )
    with pytest.raises(SourceUnavailableError) as exc_info:
        client.get("https://example.com/retryable")
    assert exc_info.value.source == "example.com"
    assert exc_info.value.status_code == status_code
    assert len(transport.calls) == 4
    assert slept == [1.0, 2.0, 4.0]


@pytest.mark.unit
@pytest.mark.requirement("CC-01")
@pytest.mark.requirement("CC-10")
@pytest.mark.parametrize("status_code", [400, 401, 404])
def test_http_client_does_not_retry_non_retryable_client_errors(
    status_code: int,
) -> None:
    """Non-retryable 4xx statuses fail immediately on the first attempt with zero sleep."""
    slept: list[float] = []
    err_resp = HttpResponse(
        status_code=status_code,
        url="https://example.com/client-error",
        headers={},
        content=b"client error",
        content_type="text/plain",
    )
    transport = _StubTransport([err_resp])
    client = HttpClient(
        load(env={}, overrides={"http_max_retries": 3}),
        transport=transport,
        sleep=slept.append,
    )
    with pytest.raises(SourceUnavailableError) as exc_info:
        client.get("https://example.com/client-error")
    assert exc_info.value.status_code == status_code
    assert len(transport.calls) == 1
    assert slept == []


@pytest.mark.unit
@pytest.mark.requirement("CC-10")
@pytest.mark.parametrize("status_code", [429, 503])
def test_http_client_honors_numeric_retry_after_and_caps_at_60s(
    status_code: int,
) -> None:
    """Numeric Retry-After is honored on 429/503 and capped at 60 seconds."""
    slept: list[float] = []
    retry_5 = HttpResponse(
        status_code=status_code,
        url="https://example.com/limited",
        headers={"Retry-After": "5"},
        content=b"",
        content_type="text/plain",
    )
    retry_over_cap = HttpResponse(
        status_code=status_code,
        url="https://example.com/limited",
        headers={"Retry-After": "120"},
        content=b"",
        content_type="text/plain",
    )
    ok_resp = HttpResponse(
        status_code=200,
        url="https://example.com/limited",
        headers={"Content-Type": "application/json"},
        content=b'{"ok": true}',
        content_type="application/json",
    )
    transport = _StubTransport([retry_5, retry_over_cap, ok_resp])
    client = HttpClient(
        load(env={}, overrides={"http_max_retries": 2, "http_backoff_base_s": 1.0}),
        transport=transport,
        sleep=slept.append,
    )
    resp = client.get("https://example.com/limited")
    assert resp.status_code == 200
    assert len(transport.calls) == 3
    assert slept == [5.0, 60.0]


@pytest.mark.unit
@pytest.mark.requirement("CC-10")
@pytest.mark.parametrize("bad_retry_after", ["-5", "not-a-number", "nan", "inf"])
def test_http_client_invalid_retry_after_falls_back_to_exponential_backoff(
    bad_retry_after: str,
) -> None:
    """Negative, non-numeric, or non-finite Retry-After falls back to exponential backoff."""
    slept: list[float] = []
    retry_resp = HttpResponse(
        status_code=429,
        url="https://example.com/limited",
        headers={"Retry-After": bad_retry_after},
        content=b"",
        content_type="text/plain",
    )
    ok_resp = HttpResponse(
        status_code=200,
        url="https://example.com/limited",
        headers={"Content-Type": "application/json"},
        content=b"{}",
        content_type="application/json",
    )
    transport = _StubTransport([retry_resp, ok_resp])
    client = HttpClient(
        load(env={}, overrides={"http_max_retries": 1, "http_backoff_base_s": 1.5}),
        transport=transport,
        sleep=slept.append,
    )
    resp = client.get("https://example.com/limited")
    assert resp.status_code == 200
    assert slept == [1.5]


@pytest.mark.unit
@pytest.mark.requirement("CC-01")
@pytest.mark.requirement("CC-15")
def test_http_response_malformed_json_and_invalid_utf8_preserve_cause_and_hide_secrets() -> (
    None
):
    """Malformed JSON and invalid UTF-8 raise SourceUnavailableError with cause and no secrets."""
    secret_url = "https://alice:SECRET_PASS@api.example.com/v1?api_key=SECRET_KEY_42"
    bad_json_resp = HttpResponse(
        status_code=200,
        url=secret_url,
        headers={"Content-Type": "application/json"},
        content=b"{invalid json",
        content_type="application/json",
    )
    transport = _StubTransport([bad_json_resp])
    client = HttpClient(load(env={}), transport=transport)
    resp = client.get(secret_url, expected_content_type="application/json")
    assert resp.status_code == 200

    with pytest.raises(SourceUnavailableError) as json_exc:
        resp.json()
    assert json_exc.value.source == "api.example.com"
    assert json_exc.value.status_code == 200
    assert isinstance(json_exc.value.__cause__, json.JSONDecodeError)
    assert "SECRET_PASS" not in str(json_exc.value)
    assert "SECRET_KEY_42" not in str(json_exc.value)

    bad_utf8_resp = HttpResponse(
        status_code=200,
        url=secret_url,
        headers={"Content-Type": "application/json"},
        content=b"\xff\xfe\x80",
        content_type="application/json",
    )
    with pytest.raises(SourceUnavailableError) as utf8_exc:
        bad_utf8_resp.json()
    assert utf8_exc.value.source == "api.example.com"
    assert utf8_exc.value.status_code == 200
    assert isinstance(utf8_exc.value.__cause__, UnicodeDecodeError)
    assert "SECRET_PASS" not in str(utf8_exc.value)
    assert "SECRET_KEY_42" not in str(utf8_exc.value)


@pytest.mark.unit
@pytest.mark.requirement("CC-01")
@pytest.mark.requirement("CC-15")
def test_http_client_rejects_missing_content_type_when_expected() -> None:
    """Missing Content-Type header raises SourceUnavailableError without leaking URL secrets."""
    secret_url = "https://alice:SECRET_PASS@api.example.com/v1?token=SECRET_TOK_9"
    missing_ct_resp = HttpResponse(
        status_code=200,
        url=secret_url,
        headers={},
        content=b'{"ok": true}',
        content_type=None,
    )
    transport = _StubTransport([missing_ct_resp])
    client = HttpClient(load(env={}), transport=transport)
    with pytest.raises(
        SourceUnavailableError, match="Unexpected Content-Type"
    ) as exc_info:
        client.get(secret_url, expected_content_type="application/json")
    assert exc_info.value.source == "api.example.com"
    assert exc_info.value.status_code == 200
    assert "SECRET_PASS" not in str(exc_info.value)
    assert "SECRET_TOK_9" not in str(exc_info.value)
