"""Security tests for ``kadi.io`` dispatch functions ``write``, ``info``, and ``ping``."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from kadi.errors import ConfigurationError, ValidationError
from kadi.io import info, ping, write


class _SpyClient:
    def __init__(self) -> None:
        self.called = False

    def get(
        self,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = None,
    ) -> Any:
        self.called = True
        raise AssertionError("Network call must not happen for forbidden schemes")

    def post(
        self,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        json_body: Any = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = None,
    ) -> Any:
        self.called = True
        raise AssertionError("Network call must not happen for non-HTTPS targets")


@pytest.mark.security
@pytest.mark.requirement("CC-08")
@pytest.mark.requirement("FR-IO-52")
@pytest.mark.parametrize(
    "blocked_url",
    [
        "http://api.example.org/health",
        "http://localhost:8080/health",
        "ftp://files.example.org/pub/data.csv",
        "file:///etc/passwd",
    ],
)
def test_ping_non_https_urls_never_invoke_client(blocked_url: str) -> None:
    """Ping rejects every non-HTTPS URL scheme as False without touching the client."""
    spy = _SpyClient()
    assert ping(blocked_url, client=spy, token="secret-not-sent") is False
    assert spy.called is False


@pytest.mark.security
@pytest.mark.requirement("CC-08")
@pytest.mark.requirement("FR-IO-50")
def test_write_non_https_api_never_invokes_client() -> None:
    """Write refuses non-HTTPS API targets with ConfigurationError before calling post()."""
    spy = _SpyClient()
    with pytest.raises(ConfigurationError) as exc_info:
        write(
            pd.DataFrame({"a": [1]}),
            "http://insecure.example.org/v1/upload",
            client=spy,
            token="secret-not-sent",
        )
    assert exc_info.value.key == "url"
    assert spy.called is False


@pytest.mark.security
@pytest.mark.requirement("FR-IO-51")
@pytest.mark.requirement("CC-15")
def test_info_rejects_remote_urls_without_network_and_does_not_leak_token(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Info never accepts remote URLs and never logs sensitive URL query strings."""
    secret_url = "https://api.example.org/v1/data?token=SECRET_INFO_TOKEN_555"
    with caplog.at_level(logging.DEBUG, logger="kadi"):
        with pytest.raises(ValidationError) as exc_info:
            info(secret_url)
        assert exc_info.value.argument == "path"
        assert "SECRET_INFO_TOKEN_555" not in str(exc_info.value)

    for record in caplog.records:
        assert "SECRET_INFO_TOKEN_555" not in record.getMessage()

    # Local CSV info returns resolved path without leaking unrelated values.
    local = tmp_path / "safe.csv"
    local.write_text("col\nval\n", encoding="utf-8")
    meta = info(local)
    assert meta.path == str(local.resolve())
