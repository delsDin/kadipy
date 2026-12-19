"""Internal HTTPS-only HTTP transport layer for KadiPy 2.0.0.

Enforces HTTPS (including across redirects, CC-08), explicit per-call timeouts
(CC-09), bounded exponential backoff retries on idempotent GET requests (CC-10,
D-HTTP-01, D-HTTP-02), per-instance rate limiting without global mutable state,
and strict secret redaction in logs and errors (CC-15).
"""

from __future__ import annotations

import json
import logging
import math
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from http.cookiejar import DefaultCookiePolicy
from typing import Protocol
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

import requests

from kadi.config import Settings
from kadi.errors import ConfigurationError, SourceUnavailableError, ValidationError

__all__ = [
    "REDACT_HEADERS",
    "HttpClient",
    "HttpResponse",
    "HttpTransport",
    "JsonValue",
    "RateLimiter",
    "get",
    "post",
]

type JsonValue = (
    Mapping[str, JsonValue] | Sequence[JsonValue] | bool | float | int | str | None
)

logger = logging.getLogger("kadi")

REDACT_HEADERS: frozenset[str] = frozenset(
    {
        "authorization",
        "x-api-key",
        "api-key",
        "cookie",
        "set-cookie",
        "proxy-authorization",
    }
)

_REDACT_QUERY_PARAMS: frozenset[str] = frozenset(
    {"app_identifier", "api_key", "apikey", "token", "key", "secret", "password"}
)

_BODY_HEADERS: frozenset[str] = frozenset(
    {
        "content-type",
        "content-length",
        "content-encoding",
        "transfer-encoding",
        "content-language",
        "content-location",
        "content-range",
        "content-md5",  # Obsolete (RFC 9110); kept for defensive cleanup.
        "content-digest",
        "repr-digest",
        "expect",
        "trailer",
    }
)
_POST_TO_GET_REDIRECT_CODES: frozenset[int] = frozenset({301, 302, 303})
_RETRYABLE_STATUS_CODES: frozenset[int] = frozenset({429, 500, 502, 503, 504})
_REDIRECT_STATUS_CODES: frozenset[int] = frozenset({301, 302, 303, 307, 308})
_MAX_REDIRECTS = 5
_MAX_RETRY_AFTER_S = 60.0


def _validate_https_url(url: str) -> str:
    """Validate that ``url`` is a non-empty HTTPS URL (CC-08)."""
    if not isinstance(url, str) or not url.strip():
        raise ValidationError("must be a non-empty URL string", argument="url")
    cleaned = url.strip()
    parsed = urlsplit(cleaned)
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise ConfigurationError(
            f"Only HTTPS URLs with a valid host are allowed (got scheme '{parsed.scheme or 'none'}').",
            key="url",
        )
    return cleaned


def _safe_host(url: str) -> str:
    """Return ``host`` or ``host:port`` without embedded URL credentials (CC-15)."""
    parsed = urlsplit(url)
    hostname = parsed.hostname
    if not hostname:
        return "<unknown-host>"
    host_display = f"[{hostname}]" if ":" in hostname else hostname
    try:
        port = parsed.port
    except ValueError:
        return host_display
    return f"{host_display}:{port}" if port is not None else host_display


def _sanitize_url_for_log(url: str) -> str:
    """Return ``url`` with embedded credentials removed and sensitive query params masked (CC-15)."""
    parsed = urlsplit(url)
    safe_netloc = _safe_host(url) if parsed.hostname else ""
    if parsed.query:
        pairs = parse_qsl(parsed.query, keep_blank_values=True)
        masked = [
            (k, "***" if k.lower() in _REDACT_QUERY_PARAMS else v) for k, v in pairs
        ]
        safe_query = urlencode(masked)
    else:
        safe_query = ""
    return urlunsplit((parsed.scheme, safe_netloc, parsed.path, safe_query, ""))


def _url_origin(url: str) -> tuple[str, str, int]:
    """Return normalized ``(scheme, hostname, port)`` for redirect origin checks."""
    parsed = urlsplit(url)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    port = (
        parsed.port if parsed.port is not None else (443 if scheme == "https" else 80)
    )
    return (scheme, host, port)


def _strip_sensitive_headers(
    headers: Mapping[str, str] | None,
) -> dict[str, str] | None:
    """Drop authentication and cookie headers before cross-origin redirects."""
    if headers is None:
        return None
    return {k: v for k, v in headers.items() if k.lower() not in REDACT_HEADERS}


def _strip_body_headers(
    headers: Mapping[str, str] | None,
) -> dict[str, str] | None:
    """Drop entity body headers when converting a POST redirect to GET."""
    if headers is None:
        return None
    return {k: v for k, v in headers.items() if k.lower() not in _BODY_HEADERS}


def _matches_content_type(actual: str | None, expected: str) -> bool:
    """Return True if ``actual`` MIME media type matches ``expected`` strictly."""
    if not actual:
        return False
    actual_media = actual.split(";", 1)[0].strip().lower()
    expected_media = expected.split(";", 1)[0].strip().lower()
    if actual_media == expected_media:
        return True
    if expected_media == "application/json":
        return (
            actual_media.startswith("application/")
            and actual_media.endswith("+json")
            and len(actual_media) > len("application/+json")
        )
    return False


def _redact_headers(headers: Mapping[str, str] | None) -> dict[str, str]:
    """Return a copy of ``headers`` with sensitive values masked (CC-15)."""
    if not headers:
        return {}
    return {
        k: ("***" if k.lower() in REDACT_HEADERS else v) for k, v in headers.items()
    }


@dataclass(frozen=True, slots=True)
class HttpResponse:
    """Normalized HTTP response returned by ``kadi._http``."""

    status_code: int
    url: str
    headers: Mapping[str, str]
    content: bytes
    content_type: str | None

    def json(self) -> object:
        """Decode the response body as JSON.

        Raises:
            SourceUnavailableError: If the body is not valid JSON.
        """
        try:
            return json.loads(self.content.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            host = _safe_host(self.url)
            raise SourceUnavailableError(
                f"Malformed JSON response from '{host}'.",
                source=host,
                status_code=self.status_code,
            ) from exc

    def text(self, encoding: str = "utf-8") -> str:
        """Decode the response body as text."""
        return self.content.decode(encoding, errors="replace")


class HttpTransport(Protocol):
    """Low-level transport boundary injectable in tests."""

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
        """Execute a single low-level HTTP request."""
        ...


class _RequestsTransport:
    """Default ``requests.Session``-backed transport."""

    def __init__(self) -> None:
        self._session: requests.Session | None = None

    def _get_session(self) -> requests.Session:
        if self._session is None:
            session = requests.Session()
            # Disable automatic cookie storage/replay so Set-Cookie from one
            # origin can never leak across redirects or subsequent requests (CC-15).
            session.cookies.set_policy(DefaultCookiePolicy(allowed_domains=[]))
            self._session = session
        return self._session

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
        session = self._get_session()
        resp = session.request(
            method=method,
            url=url,
            params=dict(params) if params is not None else None,
            headers=dict(headers) if headers is not None else None,
            json=json_body,
            timeout=timeout_s,
            allow_redirects=allow_redirects,
        )
        content_type = resp.headers.get("Content-Type")
        return HttpResponse(
            status_code=resp.status_code,
            url=resp.url,
            headers=dict(resp.headers),
            content=resp.content,
            content_type=content_type,
        )

    def close(self) -> None:
        if self._session is not None:
            self._session.close()
            self._session = None


class RateLimiter:
    """Per-instance minimum-interval rate limiter without mutable global state.

    Args:
        max_requests_per_s: Maximum request rate (strictly positive).
        monotonic: Optional monotonic clock function for deterministic tests.
        sleep: Optional sleep function for deterministic tests.

    Raises:
        ValidationError: If ``max_requests_per_s`` is not finite and ``> 0``.
    """

    def __init__(
        self,
        max_requests_per_s: float,
        *,
        monotonic: Callable[[], float] | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        """Initialize an isolated per-instance rate limiter."""
        if (
            isinstance(max_requests_per_s, bool)
            or not math.isfinite(max_requests_per_s)
            or max_requests_per_s <= 0.0
        ):
            raise ValidationError(
                "must be a finite number > 0", argument="max_requests_per_s"
            )
        self._min_interval_s: float = 1.0 / max_requests_per_s
        self._monotonic: Callable[[], float] = (
            time.monotonic if monotonic is None else monotonic
        )
        self._sleep: Callable[[float], None] = time.sleep if sleep is None else sleep
        self._lock = threading.Lock()
        self._last_call: float | None = None

    def acquire(self) -> float:
        """Wait if required to honor the rate limit and return actual slept seconds."""
        with self._lock:
            now = self._monotonic()
            slept = 0.0
            if self._last_call is not None:
                elapsed = now - self._last_call
                remaining = self._min_interval_s - elapsed
                if remaining > 0.0:
                    self._sleep(remaining)
                    slept = remaining
                    now = self._monotonic()
            self._last_call = now
            return slept


class HttpClient:
    """Reusable HTTPS-only client with timeout, bounded retry, and rate limiting.

    Args:
        settings: Immutable :class:`~kadi.config.Settings` instance.
        rate_limiter: Optional per-instance :class:`RateLimiter`.
        transport: Optional injectable :class:`HttpTransport` boundary.
        sleep: Optional sleep function for deterministic backoff testing.
    """

    def __init__(
        self,
        settings: Settings,
        *,
        rate_limiter: RateLimiter | None = None,
        transport: HttpTransport | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        """Initialize the HTTPS client without issuing any network call."""
        self._settings = settings
        if rate_limiter is not None:
            self._rate_limiter: RateLimiter | None = rate_limiter
        elif settings.http_rate_limit_per_s is not None:
            self._rate_limiter = RateLimiter(settings.http_rate_limit_per_s)
        else:
            self._rate_limiter = None
        self._owned_transport: _RequestsTransport | None
        self._transport: HttpTransport
        if transport is None:
            self._owned_transport = _RequestsTransport()
            self._transport = self._owned_transport
        else:
            self._owned_transport = None
            self._transport = transport
        self._sleep: Callable[[float], None] = time.sleep if sleep is None else sleep

    def _compute_backoff(
        self, attempt: int, response: HttpResponse | None = None
    ) -> float:
        """Compute bounded exponential backoff delay in seconds (D-HTTP-01)."""
        if response is not None and response.status_code in {429, 503}:
            for header_name, header_val in response.headers.items():
                if header_name.lower() == "retry-after":
                    try:
                        parsed = float(header_val.strip())
                        if math.isfinite(parsed) and parsed >= 0.0:
                            return min(parsed, _MAX_RETRY_AFTER_S)
                    except ValueError:
                        pass
        return float(self._settings.http_backoff_base_s * (2 ** (attempt - 1)))

    def _send_with_redirects(
        self,
        method: str,
        url: str,
        *,
        params: Mapping[str, str] | None,
        headers: Mapping[str, str] | None,
        json_body: JsonValue,
        timeout_s: float,
    ) -> HttpResponse:
        """Send a request enforcing HTTPS, RFC 9110 redirect semantics, and secret stripping."""
        current_method = method
        current_url = _validate_https_url(url)
        current_origin = _url_origin(current_url)
        current_params = params
        current_headers = headers
        current_json_body = json_body
        for _hop in range(_MAX_REDIRECTS + 1):
            if self._rate_limiter is not None:
                self._rate_limiter.acquire()
            response = self._transport.send(
                current_method,
                current_url,
                params=current_params,
                headers=current_headers,
                json_body=current_json_body,
                timeout_s=timeout_s,
                allow_redirects=False,
            )
            if response.status_code not in _REDIRECT_STATUS_CODES:
                return response

            location = None
            for k, v in response.headers.items():
                if k.lower() == "location":
                    location = v
                    break
            if not location:
                return response

            next_url = _validate_https_url(urljoin(current_url, location))
            next_origin = _url_origin(next_url)
            if next_origin != current_origin:
                if current_method != "GET":
                    src_host = _safe_host(current_url)
                    dst_host = _safe_host(next_url)
                    raise SourceUnavailableError(
                        f"Cross-origin redirect refused for HTTP {current_method} request "
                        f"from '{src_host}' to '{dst_host}'.",
                        source=src_host,
                        status_code=response.status_code,
                    )
                current_headers = _strip_sensitive_headers(current_headers)
                current_origin = next_origin
            elif (
                current_method == "POST"
                and response.status_code in _POST_TO_GET_REDIRECT_CODES
            ):
                current_method = "GET"
                current_json_body = None
                current_headers = _strip_body_headers(current_headers)
            current_url = next_url
            current_params = None

        host = _safe_host(current_url)
        raise SourceUnavailableError(
            f"Too many redirects (>{_MAX_REDIRECTS}) from '{host}'.",
            source=host,
        )

    def _request(
        self,
        method: str,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        json_body: JsonValue = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = None,
    ) -> HttpResponse:
        """Execute an HTTPS request with timeout, retry, and error normalization."""
        validated_url = _validate_https_url(url)
        effective_timeout = (
            self._settings.http_timeout_s if timeout_s is None else timeout_s
        )
        if (
            isinstance(effective_timeout, bool)
            or not math.isfinite(effective_timeout)
            or effective_timeout <= 0.0
        ):
            raise ValidationError("must be a finite number > 0", argument="timeout_s")

        host = _safe_host(validated_url)
        safe_url = _sanitize_url_for_log(validated_url)
        safe_headers = _redact_headers(headers)
        max_retries = self._settings.http_max_retries if method == "GET" else 0
        total_attempts = 1 + max_retries

        last_exc: Exception | None = None
        last_status: int | None = None

        for attempt in range(1, total_attempts + 1):
            try:
                logger.debug(
                    "HTTP %s %s (attempt %d/%d, timeout=%.2fs, headers=%s)",
                    method,
                    safe_url,
                    attempt,
                    total_attempts,
                    effective_timeout,
                    safe_headers,
                )
                response = self._send_with_redirects(
                    method,
                    validated_url,
                    params=params,
                    headers=headers,
                    json_body=json_body,
                    timeout_s=effective_timeout,
                )
            except (ConfigurationError, ValidationError):
                raise
            except (
                requests.Timeout,
                requests.ConnectionError,
                TimeoutError,
                ConnectionError,
            ) as exc:
                last_exc = exc
                logger.warning(
                    "Transient network error on %s %s (attempt %d/%d): %s",
                    method,
                    safe_url,
                    attempt,
                    total_attempts,
                    type(exc).__name__,
                )
                if attempt < total_attempts:
                    self._sleep(self._compute_backoff(attempt))
                    continue
                raise SourceUnavailableError(
                    f"Network failure reaching '{host}' after {total_attempts} attempt(s).",
                    source=host,
                ) from exc
            except requests.RequestException as exc:
                raise SourceUnavailableError(
                    f"HTTP transport error reaching '{host}'.",
                    source=host,
                ) from exc

            if response.status_code in _RETRYABLE_STATUS_CODES:
                last_status = response.status_code
                if attempt < total_attempts:
                    delay = self._compute_backoff(attempt, response)
                    logger.warning(
                        "Retryable HTTP %d from %s (attempt %d/%d, backoff=%.2fs)",
                        response.status_code,
                        safe_url,
                        attempt,
                        total_attempts,
                        delay,
                    )
                    self._sleep(delay)
                    continue
                raise SourceUnavailableError(
                    f"HTTP {response.status_code} from '{host}' after {total_attempts} attempt(s).",
                    source=host,
                    status_code=response.status_code,
                )

            if response.status_code >= 400:
                raise SourceUnavailableError(
                    f"HTTP {response.status_code} from '{host}'.",
                    source=host,
                    status_code=response.status_code,
                )

            if expected_content_type is not None:
                if not _matches_content_type(
                    response.content_type, expected_content_type
                ):
                    raise SourceUnavailableError(
                        f"Unexpected Content-Type '{response.content_type}' from '{host}' "
                        f"(expected '{expected_content_type}').",
                        source=host,
                        status_code=response.status_code,
                    )

            return response

        raise SourceUnavailableError(
            f"Request to '{host}' failed after {total_attempts} attempt(s).",
            source=host,
            status_code=last_status,
        ) from last_exc

    def get(
        self,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = None,
    ) -> HttpResponse:
        """Execute an HTTPS GET request with bounded exponential retries."""
        return self._request(
            "GET",
            url,
            params=params,
            headers=headers,
            timeout_s=timeout_s,
            expected_content_type=expected_content_type,
        )

    def post(
        self,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        json_body: JsonValue = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = None,
    ) -> HttpResponse:
        """Execute an HTTPS POST request (no automatic retries, per D-HTTP-02)."""
        return self._request(
            "POST",
            url,
            params=params,
            headers=headers,
            json_body=json_body,
            timeout_s=timeout_s,
            expected_content_type=expected_content_type,
        )

    def close(self) -> None:
        """Release any owned underlying HTTP session."""
        if self._owned_transport is not None:
            self._owned_transport.close()

    def __enter__(self) -> HttpClient:
        """Enter context manager."""
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        """Exit context manager and close owned resources."""
        self.close()


def get(
    url: str,
    *,
    settings: Settings,
    params: Mapping[str, str] | None = None,
    headers: Mapping[str, str] | None = None,
    timeout_s: float | None = None,
    expected_content_type: str | None = None,
) -> HttpResponse:
    """Convenience one-shot HTTPS GET using an explicit :class:`Settings` instance."""
    with HttpClient(settings) as client:
        return client.get(
            url,
            params=params,
            headers=headers,
            timeout_s=timeout_s,
            expected_content_type=expected_content_type,
        )


def post(
    url: str,
    *,
    settings: Settings,
    params: Mapping[str, str] | None = None,
    headers: Mapping[str, str] | None = None,
    json_body: JsonValue = None,
    timeout_s: float | None = None,
    expected_content_type: str | None = None,
) -> HttpResponse:
    """Convenience one-shot HTTPS POST using an explicit :class:`Settings` instance."""
    with HttpClient(settings) as client:
        return client.post(
            url,
            params=params,
            headers=headers,
            json_body=json_body,
            timeout_s=timeout_s,
            expected_content_type=expected_content_type,
        )
