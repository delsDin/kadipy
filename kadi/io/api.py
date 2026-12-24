"""Stateless HTTPS JSON API reader and writer for KadiPy 2.0.0.

Provides functional API ingestion (``read_api``) and JSON record publishing
(``write_api``) decoupled from ``kadi._http`` via locally defined structural
protocols (``HttpResponseLike`` and ``HttpRequester``) per ``ADR-0007``,
``FR-IO-40`` through ``FR-IO-43``, ``CC-08``, ``CC-09``, ``CC-10``, and
``CC-15``.
"""

from __future__ import annotations

import json
import logging
import math
from collections.abc import Mapping, Sequence
from typing import Any, Protocol
from urllib.parse import urlsplit

import pandas as pd

from kadi.errors import (
    ConfigurationError,
    DataError,
    SourceUnavailableError,
    ValidationError,
)
from kadi.io.json import (
    _flatten_record,
    _records_to_dataframe,
    _serialize_dataframe,
)

__all__ = [
    "HttpRequester",
    "HttpResponseLike",
    "read_api",
    "write_api",
]

type _JsonValue = (
    Mapping[str, _JsonValue] | Sequence[_JsonValue] | bool | float | int | str | None
)

logger = logging.getLogger("kadi.io.api")

_CONTAINER_KEYS: tuple[str, ...] = (
    "data",
    "results",
    "items",
    "records",
    "features",
)


class HttpResponseLike(Protocol):
    """Minimal structural protocol for HTTP responses consumed by ``kadi.io.api``."""

    @property
    def status_code(self) -> int:
        """HTTP response status code."""
        ...

    @property
    def url(self) -> str:
        """Final response URL."""
        ...

    @property
    def headers(self) -> Mapping[str, str]:
        """Response headers mapping."""
        ...

    @property
    def content_type(self) -> str | None:
        """Value of the response ``Content-Type`` header, if present."""
        ...

    def json(self) -> object:
        """Decode and return the response body as a JSON Python structure."""
        ...


class HttpRequester(Protocol):
    """Minimal structural protocol for HTTP clients injected into ``kadi.io``.

    Structurally satisfied by ``kadi._http.HttpClient`` without any cross-layer
    import from ``kadi.io`` into ``kadi._http`` (``ADR-0007``).
    """

    def get(
        self,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = None,
    ) -> HttpResponseLike:
        """Execute an HTTPS GET request and return a response."""
        ...

    def post(
        self,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        json_body: _JsonValue = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = None,
    ) -> HttpResponseLike:
        """Execute an HTTPS POST request with a JSON payload and return a response."""
        ...


def _safe_host(url: str) -> str:
    """Extract ``host`` or ``host:port`` without embedded credentials or query strings."""
    try:
        parsed = urlsplit(url)
    except ValueError:
        return "<unknown-host>"
    hostname = parsed.hostname
    if not hostname:
        return "<unknown-host>"
    host_display = f"[{hostname}]" if ":" in hostname else hostname
    try:
        port = parsed.port
    except ValueError:
        return host_display
    return f"{host_display}:{port}" if port is not None else host_display


def _validate_https_url(url: object) -> str:
    """Validate that ``url`` is a non-empty HTTPS URL with a valid host (CC-08)."""
    if not isinstance(url, str) or not url.strip():
        raise ValidationError(
            "url must be a non-empty string",
            argument="url",
        )
    cleaned = url.strip()
    try:
        parsed = urlsplit(cleaned)
    except ValueError as exc:
        raise ValidationError(
            "url is malformed",
            argument="url",
        ) from exc
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise ConfigurationError(
            f"Only HTTPS URLs with a valid host are allowed "
            f"(got scheme '{parsed.scheme or 'none'}').",
            key="url",
        )
    try:
        _ = parsed.port
    except ValueError as exc:
        raise ValidationError(
            "url contains an invalid port",
            argument="url",
        ) from exc
    return cleaned


def _validate_client(client: object, *, method: str) -> Any:
    """Validate that an injected ``HttpRequester`` provides ``method``."""
    if client is None or not callable(getattr(client, method, None)):
        raise ValidationError(
            f"client must implement a callable '{method}' method",
            argument="client",
        )
    return client


def _validate_params(params: object) -> Mapping[str, str] | None:
    """Validate optional query parameters mapping without mutating caller input."""
    if params is None:
        return None
    if not isinstance(params, Mapping):
        raise ValidationError(
            "params must be None or a mapping of string keys to string values",
            argument="params",
        )
    for key, value in params.items():
        if not isinstance(key, str) or not isinstance(value, str):
            raise ValidationError(
                "params keys and values must all be strings",
                argument="params",
            )
    return params


def _validate_token(token: object) -> str | None:
    """Validate optional Bearer token without echoing its value."""
    if token is None:
        return None
    if not isinstance(token, str) or not token.strip():
        raise ValidationError(
            "token must be None or a non-blank string",
            argument="token",
        )
    return token


def _validate_timeout_s(timeout_s: object) -> float | None:
    """Validate optional positive finite timeout in seconds (CC-09)."""
    if timeout_s is None:
        return None
    if (
        isinstance(timeout_s, bool)
        or not isinstance(timeout_s, (int, float))
        or not math.isfinite(timeout_s)
        or timeout_s <= 0.0
    ):
        raise ValidationError(
            "timeout_s must be None or a finite number > 0",
            argument="timeout_s",
        )
    return float(timeout_s)


def _build_auth_headers(token: str | None) -> dict[str, str] | None:
    """Build Authorization header mapping exclusively when ``token`` is supplied."""
    if token is None:
        return None
    return {"Authorization": f"Bearer {token}"}


def _is_json_content_type(content_type: str | None) -> bool:
    """Return ``True`` for ``application/json`` or ``application/*+json`` media types."""
    if not isinstance(content_type, str) or not content_type.strip():
        return False
    media_type = content_type.split(";", 1)[0].strip().lower()
    if media_type == "application/json":
        return True
    return (
        media_type.startswith("application/")
        and media_type.endswith("+json")
        and len(media_type) > len("application/+json")
    )


def _is_2xx_status(status_code: object) -> bool:
    """Return ``True`` if ``status_code`` is a non-boolean integer in ``[200, 300)``."""
    return (
        isinstance(status_code, int)
        and not isinstance(status_code, bool)
        and 200 <= status_code < 300
    )


def _ensure_2xx_status(response: HttpResponseLike, *, host: str) -> None:
    """Raise ``SourceUnavailableError`` when an HTTP response is not 2xx."""
    status = response.status_code
    if _is_2xx_status(status):
        return
    safe_status = (
        status if isinstance(status, int) and not isinstance(status, bool) else None
    )
    raise SourceUnavailableError(
        f"HTTP {status} response from '{host}'.",
        source=host,
        status_code=safe_status,
    )


def _validate_record_list(items: list[Any], *, context: str) -> list[dict[str, Any]]:
    """Verify every item in ``items`` is a JSON object (``dict``)."""
    for item in items:
        if not isinstance(item, dict):
            raise DataError(f"{context} must contain only JSON objects (records)")
    return items


def _extract_api_records(payload: object) -> list[dict[str, Any]]:
    """Extract tabular records from a decoded API JSON payload (FR-IO-41)."""
    if isinstance(payload, list):
        return _validate_record_list(payload, context="API JSON array")
    if isinstance(payload, dict):
        for key in _CONTAINER_KEYS:
            if key in payload:
                container = payload[key]
                if isinstance(container, dict):
                    return [container]
                if isinstance(container, list):
                    return _validate_record_list(
                        container,
                        context=f"API container '{key}'",
                    )
                raise DataError(
                    f"API container '{key}' must be a JSON object or array of objects"
                )
        return [payload]
    raise DataError("API JSON payload must be a JSON object or array of objects")


def _serialize_api_records(data: pd.DataFrame) -> _JsonValue:
    """Serialize a DataFrame into a strict RFC 8259 JSON ``records`` list."""
    payload: _JsonValue = _serialize_dataframe(data, orient="records")
    try:
        json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, RecursionError, UnicodeEncodeError) as exc:
        raise DataError("Failed to serialize DataFrame for API JSON payload") from exc
    return payload


def read_api(
    url: str,
    *,
    client: HttpRequester,
    params: Mapping[str, str] | None = None,
    token: str | None = None,
    timeout_s: float | None = None,
    flatten: bool = True,
) -> pd.DataFrame:
    """Fetch a JSON response from an HTTPS API and convert it into a DataFrame.

    Args:
        url: Target HTTPS endpoint URL.
        client: Injected HTTP client satisfying :class:`HttpRequester`
            (for example, ``kadi._http.HttpClient``).
        params: Optional mapping of string query parameters passed to ``client.get``.
        token: Optional Bearer token transmitted exclusively via the
            ``Authorization`` header (never logged or placed in URLs/params).
        timeout_s: Optional per-call timeout in seconds (``None`` delegates to
            the client's default timeout).
        flatten: If ``True`` (default), recursively flatten nested dictionaries
            with ``"."`` without exploding lists. If ``False``, preserve nested
            dictionaries as cell values.

    Returns:
        A ``pandas.DataFrame`` with a fresh ``RangeIndex``.

    Raises:
        ValidationError: If ``url``, ``client``, ``params``, ``token``,
            ``timeout_s``, or ``flatten`` fails argument validation.
        ConfigurationError: If ``url`` is not a valid HTTPS URL with a host.
        SourceUnavailableError: If the remote endpoint is unreachable, returns a
            non-2xx status, returns a non-JSON ``Content-Type``, or yields an
            invalid JSON body.
        DataError: If valid JSON cannot be normalized into tabular records or
            has key collisions during flattening.

    Example:
        >>> class _FakeResp:
        ...     status_code = 200
        ...     url = "https://api.example.org/v1/prices"
        ...     headers = {"Content-Type": "application/json"}
        ...     content_type = "application/json"
        ...     def json(self) -> object:
        ...         return {"data": [{"crop": "maize", "price": 250}]}
        >>> class _FakeClient:
        ...     def get(self, url, *, params=None, headers=None, timeout_s=None, expected_content_type=None):
        ...         return _FakeResp()
        ...     def post(self, url, *, params=None, headers=None, json_body=None, timeout_s=None, expected_content_type=None):
        ...         return _FakeResp()
        >>> df = read_api("https://api.example.org/v1/prices", client=_FakeClient())
        >>> list(df.columns)
        ['crop', 'price']
    """
    validated_url = _validate_https_url(url)
    validated_client: HttpRequester = _validate_client(client, method="get")
    validated_params = _validate_params(params)
    validated_token = _validate_token(token)
    validated_timeout = _validate_timeout_s(timeout_s)
    if not isinstance(flatten, bool):
        raise ValidationError("flatten must be a boolean", argument="flatten")

    host = _safe_host(validated_url)
    headers = _build_auth_headers(validated_token)

    try:
        response = validated_client.get(
            validated_url,
            params=validated_params,
            headers=headers,
            timeout_s=validated_timeout,
            expected_content_type="application/json",
        )
    except (ConfigurationError, ValidationError, SourceUnavailableError):
        raise
    except (TimeoutError, ConnectionError, OSError) as exc:
        raise SourceUnavailableError(
            f"Network failure reaching '{host}'.",
            source=host,
        ) from exc

    _ensure_2xx_status(response, host=host)

    if not _is_json_content_type(response.content_type):
        raise SourceUnavailableError(
            f"Unexpected Content-Type '{response.content_type}' from '{host}' "
            "(expected 'application/json').",
            source=host,
            status_code=response.status_code,
        )

    try:
        payload = response.json()
    except (
        SourceUnavailableError,
        json.JSONDecodeError,
        UnicodeDecodeError,
        ValueError,
    ) as exc:
        raise SourceUnavailableError(
            f"Invalid JSON response from '{host}' "
            f"(Content-Type: '{response.content_type}').",
            source=host,
            status_code=response.status_code,
        ) from exc

    records = _extract_api_records(payload)
    rows = (
        [_flatten_record(rec, sep=".") for rec in records]
        if flatten
        else [dict(rec) for rec in records]
    )
    df = _records_to_dataframe(rows)

    logger.debug(
        "Read API host '%s' (%d rows, %d columns)",
        host,
        len(df),
        len(df.columns),
    )
    return df


def write_api(
    data: pd.DataFrame,
    url: str,
    *,
    client: HttpRequester,
    token: str | None = None,
    timeout_s: float | None = None,
) -> bool:
    """Send a DataFrame as a JSON ``records`` array to an HTTPS API via POST.

    Does not mutate ``data`` and never logs DataFrame contents, full URLs, or
    authentication tokens.

    Args:
        data: Tabular ``pandas.DataFrame`` to send.
        url: Target HTTPS endpoint URL.
        client: Injected HTTP client satisfying :class:`HttpRequester`.
        token: Optional Bearer token transmitted exclusively via the
            ``Authorization`` header.
        timeout_s: Optional per-call timeout in seconds.

    Returns:
        ``True`` when the API responds with an HTTP ``2xx`` status code.

    Raises:
        ValidationError: If ``data`` is not a ``DataFrame``, or if ``url``,
            ``client``, ``token``, or ``timeout_s`` is invalid.
        ConfigurationError: If ``url`` is not a valid HTTPS URL with a host.
        DataError: If ``data`` has duplicate column names, non-finite floats,
            or values that cannot be serialized to strict RFC 8259 JSON.
        SourceUnavailableError: If the remote endpoint is unreachable or
            returns a non-2xx HTTP status code.

    Example:
        >>> class _FakePostResp:
        ...     status_code = 201
        ...     url = "https://api.example.org/v1/prices"
        ...     headers = {}
        ...     content_type = "application/json"
        ...     def json(self) -> object:
        ...         return {"ok": True}
        >>> class _FakePostClient:
        ...     def get(self, url, *, params=None, headers=None, timeout_s=None, expected_content_type=None):
        ...         return _FakePostResp()
        ...     def post(self, url, *, params=None, headers=None, json_body=None, timeout_s=None, expected_content_type=None):
        ...         return _FakePostResp()
        >>> write_api(pd.DataFrame({"crop": ["maize"]}), "https://api.example.org/v1/prices", client=_FakePostClient())
        True
    """
    if not isinstance(data, pd.DataFrame):
        raise ValidationError(
            "data must be a pandas.DataFrame",
            argument="data",
        )
    validated_url = _validate_https_url(url)
    validated_client: HttpRequester = _validate_client(client, method="post")
    validated_token = _validate_token(token)
    validated_timeout = _validate_timeout_s(timeout_s)

    payload = _serialize_api_records(data)
    host = _safe_host(validated_url)
    headers = _build_auth_headers(validated_token)

    try:
        response = validated_client.post(
            validated_url,
            headers=headers,
            json_body=payload,
            timeout_s=validated_timeout,
        )
    except (ConfigurationError, ValidationError, SourceUnavailableError):
        raise
    except (TimeoutError, ConnectionError, OSError) as exc:
        raise SourceUnavailableError(
            f"Network failure posting to '{host}'.",
            source=host,
        ) from exc

    _ensure_2xx_status(response, host=host)

    logger.debug(
        "Posted %d records to API host '%s' (status=%d)",
        len(data),
        host,
        response.status_code,
    )
    return True
