"""Security and isolation tests for ``kadi.io.api`` (ADR-0002, ADR-0007, CC-07, CC-15, FR-IO-43)."""

from __future__ import annotations

import ast
import json
import logging
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from kadi.errors import SourceUnavailableError
from kadi.io import ping, read_api, write_api

_REPO_ROOT = Path(__file__).resolve().parents[3]
_IO_DIR = _REPO_ROOT / "kadi" / "io"


class _LeakProbeResp:
    def __init__(
        self,
        *,
        status_code: int = 200,
        content_type: str | None = "application/json",
        payload: Any = None,
        json_error: Exception | None = None,
    ) -> None:
        self.status_code = status_code
        self.url = "https://api.example.org/v1/secret"
        self.headers: Mapping[str, str] = (
            {"Content-Type": content_type} if content_type else {}
        )
        self.content_type = content_type
        self._payload = payload
        self._json_error = json_error

    def json(self) -> object:
        if self._json_error is not None:
            raise self._json_error
        return self._payload


class _LeakProbeClient:
    def __init__(
        self,
        response: _LeakProbeResp | None = None,
        *,
        error: Exception | None = None,
    ) -> None:
        self.response = response or _LeakProbeResp(payload=[{"a": 1}])
        self.error = error
        self.last_url: str | None = None
        self.last_params: Mapping[str, str] | None = None
        self.last_headers: Mapping[str, str] | None = None
        self.last_body: Any = None

    def get(
        self,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = None,
    ) -> _LeakProbeResp:
        self.last_url = url
        self.last_params = params
        self.last_headers = headers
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
    ) -> _LeakProbeResp:
        self.last_url = url
        self.last_params = params
        self.last_headers = headers
        self.last_body = json_body
        if self.error is not None:
            raise self.error
        return self.response


@pytest.mark.security
@pytest.mark.requirement("CC-07")
@pytest.mark.requirement("ADR-0002")
@pytest.mark.requirement("ADR-0007")
def test_importing_kadi_io_api_triggers_no_transport_config_or_domain_imports() -> None:
    """Subprocess import of kadi, kadi.io, and kadi.io.api loads zero forbidden modules."""
    script = (
        "import os, sys\n"
        "orig_environ = dict(os.environ)\n"
        "import kadi\n"
        "import kadi.io\n"
        "import kadi.io.api\n"
        "forbidden = [\n"
        "    'requests', 'kadi._http', 'kadi.config', 'kadi.cache', 'kadi._types',\n"
        "    'kadi.kidas', 'kadi.weather', 'kadi.market', 'kadi._sources', 'kadi._legacy',\n"
        "    'xarray', 'netCDF4', 'xlrd', 'shapely',\n"
        "]\n"
        "loaded = [m for m in forbidden if m in sys.modules]\n"
        "assert not loaded, f'Unexpected eager imports: {loaded}'\n"
        "assert dict(os.environ) == orig_environ\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(_REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout


@pytest.mark.security
@pytest.mark.requirement("ADR-0002")
@pytest.mark.requirement("ADR-0007")
@pytest.mark.requirement("CC-07")
def test_kadi_io_ast_forbids_internal_transport_requests_and_unsafe_calls() -> None:
    """AST scan confirms no file in kadi/io imports forbidden modules or calls eval/exec."""
    forbidden_exact = {
        "requests",
        "pickle",
        "kadi._http",
        "kadi.config",
        "kadi.cache",
        "kadi._types",
        "kadi._sources",
        "kadi._legacy",
        "kadi.kidas",
        "kadi.weather",
        "kadi.market",
    }
    for py_file in sorted(_IO_DIR.glob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name not in forbidden_exact, f"{py_file}: {alias.name}"
                    assert alias.name.split(".")[0] not in {"requests", "pickle"}
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module not in forbidden_exact, f"{py_file}: {node.module}"
                assert node.module.split(".")[0] not in {"requests", "pickle"}
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in {"eval", "exec"}, (
                    f"{py_file}: {node.func.id}"
                )


@pytest.mark.security
@pytest.mark.requirement("FR-IO-43")
@pytest.mark.requirement("FR-IO-42")
@pytest.mark.requirement("CC-15")
def test_bearer_token_and_sensitive_payload_never_leak_in_logs_or_errors(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Sentinel Bearer token and DataFrame secrets never appear in logs, exceptions, URLs, or body."""
    sentinel_token = "-".join(("dummy", "bearer", "sentinel"))
    sentinel_cell = "-".join(("dummy", "cell", "sentinel"))
    url = "https://api.example.org/v1/private?tenant=coop1"

    with caplog.at_level(logging.DEBUG, logger="kadi"):
        # 1. Successful GET and POST.
        ok_client = _LeakProbeClient(
            _LeakProbeResp(status_code=200, payload=[{"ok": 1}])
        )
        read_api(url, client=ok_client, params={"k": "v"}, token=sentinel_token)
        assert ok_client.last_headers == {"Authorization": f"Bearer {sentinel_token}"}
        assert sentinel_token not in (ok_client.last_url or "")
        assert sentinel_token not in str(ok_client.last_params)

        post_client = _LeakProbeClient(_LeakProbeResp(status_code=201))
        write_api(
            pd.DataFrame({"secret_col": [sentinel_cell]}),
            url,
            client=post_client,
            token=sentinel_token,
        )
        assert sentinel_token not in str(post_client.last_body)
        assert sentinel_token not in (post_client.last_url or "")

        # 2. HTTP 500, wrong Content-Type, broken JSON, and network failure carrying token in exc.
        failure_clients = [
            _LeakProbeClient(_LeakProbeResp(status_code=500)),
            _LeakProbeClient(_LeakProbeResp(status_code=200, content_type="text/html")),
            _LeakProbeClient(
                _LeakProbeResp(
                    status_code=200,
                    content_type="application/json",
                    json_error=json.JSONDecodeError(sentinel_token, "bad", 0),
                )
            ),
            _LeakProbeClient(error=ConnectionError(f"failed with {sentinel_token}")),
        ]
        for bad_client in failure_clients:
            with pytest.raises(SourceUnavailableError) as exc_info:
                read_api(url, client=bad_client, token=sentinel_token)
            assert sentinel_token not in str(exc_info.value)
            assert sentinel_token not in repr(exc_info.value)
            assert "tenant=coop1" not in str(exc_info.value)

        # 3. POST failure with token in underlying OSError message.
        fail_post_client = _LeakProbeClient(
            error=OSError(f"socket error leaking {sentinel_token}")
        )
        with pytest.raises(SourceUnavailableError) as exc_post:
            write_api(
                pd.DataFrame({"secret_col": [sentinel_cell]}),
                url,
                client=fail_post_client,
                token=sentinel_token,
            )
        assert sentinel_token not in str(exc_post.value)
        assert sentinel_cell not in str(exc_post.value)

        # 4. ping failure with token.
        assert ping(url, client=fail_post_client, token=sentinel_token) is False

    for record in caplog.records:
        msg = record.getMessage()
        assert sentinel_token not in msg
        assert sentinel_cell not in msg
        assert "tenant=coop1" not in msg
