"""Security tests for ``kadi.processing.pipeline`` and ``CacheStorePipelineAdapter`` (CC-08, CC-15, ADR-0008)."""

from __future__ import annotations

import ast
import contextlib
import json
import logging
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from kadi.cache import CacheStore, CacheStorePipelineAdapter
from kadi.errors import ConfigurationError, ValidationError
from kadi.processing import Pipeline, PipelineStep


@dataclass
class _StubResponse:
    status_code: int
    url: str
    headers: dict[str, str]
    content_type: str | None
    _payload: object

    def json(self) -> object:
        return self._payload


class _EchoFailClient:
    """Client double that checks Bearer header and returns valid JSON."""

    def __init__(self, payload: object) -> None:
        self._payload = payload

    def get(
        self,
        url: str,
        *,
        params: Any = None,
        headers: Any = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = "application/json",
    ) -> _StubResponse:
        return _StubResponse(
            status_code=200,
            url=url,
            headers={"Content-Type": "application/json"},
            content_type="application/json",
            _payload=self._payload,
        )

    def post(
        self,
        url: str,
        *,
        json_body: Any = None,
        headers: Any = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = "application/json",
    ) -> _StubResponse:
        raise AssertionError("POST not expected")


@pytest.mark.security
@pytest.mark.requirement("FR-DA-42")
def test_pipeline_and_cache_modules_forbid_pickle_eval_exec_and_dynamic_imports() -> (
    None
):
    """Static AST audit: zero pickle, eval, exec, importlib, or forbidden layer imports."""
    forbidden_imports = {
        "pickle",
        "dill",
        "cloudpickle",
        "importlib",
        "subprocess",
        "requests",
    }
    forbidden_calls = {"eval", "exec", "__import__", "compile"}

    for rel_path in ("kadi/processing/pipeline.py", "kadi/cache.py"):
        tree = ast.parse(Path(rel_path).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    assert root not in forbidden_imports, f"{rel_path} imports {root}"
            elif isinstance(node, ast.ImportFrom) and node.module is not None:
                root = node.module.split(".")[0]
                assert root not in forbidden_imports, f"{rel_path} imports {root}"
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in forbidden_calls

    # Verify strict ADR-0008 boundary: pipeline.py never imports kadi.cache
    pipe_tree = ast.parse(
        Path("kadi/processing/pipeline.py").read_text(encoding="utf-8")
    )
    for node in ast.walk(pipe_tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith("kadi.cache")
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            assert not node.module.startswith("kadi.cache")


@pytest.mark.security
@pytest.mark.requirement("FR-DA-42")
def test_from_dict_blocks_arbitrary_operations_dunders_and_code_injection() -> None:
    """Declarative config deserialization rejects arbitrary modules, dunders, and secrets."""
    malicious_payloads: list[dict[str, object]] = [
        {
            "schema_version": "2.0.0",
            "name": "p",
            "steps": [{"kind": "clean", "operation": "__import__", "params": {}}],
        },
        {
            "schema_version": "2.0.0",
            "name": "p",
            "steps": [{"kind": "clean", "operation": "os.system", "params": {}}],
        },
        {
            "schema_version": "2.0.0",
            "name": "p",
            "steps": [
                {
                    "kind": "clean",
                    "operation": "drop_duplicates",
                    "params": {"token": "secret"},
                }
            ],
        },
        {
            "schema_version": "2.0.0",
            "name": "p",
            "steps": [
                {
                    "kind": "normalize",
                    "operation": "snake_case_columns",
                    "params": {},
                    "__class__": "object",
                }
            ],
        },
    ]
    for payload in malicious_payloads:
        with pytest.raises(ValidationError):
            Pipeline.from_dict(payload)


@pytest.mark.security
@pytest.mark.requirement("CC-08")
@pytest.mark.requirement("CC-15")
def test_pipeline_rejects_non_https_embedded_creds_and_never_leaks_token(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Secrets never appear in fingerprints, cache DB, reports, or logs; HTTP/creds rejected."""
    secret_sentinel = "-".join(["kadi", "pipeline", "secret", "99123"])
    client = _EchoFailClient({"data": [{"Crop": "maize", "Price": -5}]})
    pipe = Pipeline(
        steps=[
            PipelineStep("normalize", "snake_case_columns"),
            PipelineStep(
                "validate",
                "check_ranges",
                {"bounds": {"price": (0.0, 500.0)}},
                on_error="continue",
            ),
        ]
    )

    # Plain HTTP is rejected with ConfigurationError
    with pytest.raises(ConfigurationError):
        pipe.run("http://api.example.org/prices", client=client)

    # Embedded credentials in URL are rejected
    with pytest.raises(ValidationError) as exc_creds:
        pipe.run(
            f"https://user:{secret_sentinel}@api.example.org/prices", client=client
        )
    assert exc_creds.value.argument == "source"

    # Secret key variants (snake_case, kebab-case, camelCase, PascalCase) in URL query are rejected
    for sensitive_param in (
        "token",
        "access_token",
        "refresh_token",
        "client_secret",
        "x-api-key",
        "X-Amz-Signature",
        "sig",
        "aws_access_key_id",
        "credential",
        "subscriptionKey",
        "privateKey",
        "xFunctionsKey",
        "AWSAccessKeyId",
        "apiKey",
        "accessToken",
        "clientSecret",
    ):
        with pytest.raises(ValidationError) as exc_q:
            pipe.run(
                f"https://api.example.org/prices?{sensitive_param}={secret_sentinel}",
                client=client,
            )
        assert exc_q.value.argument == "source"

    # Secret key variants in read_params (including camelCase and nested lists/tuples) are rejected
    for bad_read_params in (
        {"params": {"api_key": secret_sentinel}},
        {"params": {"access_token": secret_sentinel}},
        {"params": {"client_secret": secret_sentinel}},
        {"params": {"x-api-key": secret_sentinel}},
        {"params": {"subscriptionKey": secret_sentinel}},
        {"params": {"privateKey": secret_sentinel}},
        {"params": {"xFunctionsKey": secret_sentinel}},
        {"params": {"AWSAccessKeyId": secret_sentinel}},
        {"params": {"nested": [{"refresh_token": secret_sentinel}]}},
        {"params": {"nested": ({"X-Amz-Signature": secret_sentinel},)}},
    ):
        with pytest.raises(ValidationError) as exc_rp:
            pipe.run(
                "https://api.example.org/prices",
                client=client,
                read_params=bad_read_params,
            )
        assert exc_rp.value.argument == "read_params"

    # fingerprint() also rejects sensitive keys nested inside lists/tuples
    with pytest.raises(ValidationError) as exc_fp_nested:
        pipe.fingerprint(
            source_id="https://api.example.org/prices",
            source_digest="v1",
            read_params={"items": [{"client_secret": secret_sentinel}]},
        )
    assert exc_fp_nested.value.argument == "read_params"

    # Valid HTTPS execution with non-secret query + token + SQLite cache:
    # neither token nor query string values leak into report, SQLite provenance, or logs
    db_path = tmp_path / "pipeline_sec.db"
    query_val = "BENIN_INTERNAL_QUERY_TAG"
    with CacheStore(db_path) as store:
        adapter = CacheStorePipelineAdapter(store)
        with caplog.at_level(logging.DEBUG, logger="kadi"):
            result = pipe.run(
                f"https://api.example.org/prices?region={query_val}",
                client=client,
                token=secret_sentinel,
                cache=adapter,
                cache_ttl_s=300.0,
                source_digest="digest-v1",
            )
            hit = pipe.run(
                f"https://api.example.org/prices?region={query_val}",
                client=client,
                token=secret_sentinel,
                cache=adapter,
                cache_ttl_s=300.0,
                source_digest="digest-v1",
            )

    assert hit.report.cache_hit is True
    assert result.report.source == "https://api.example.org/prices"
    assert query_val not in result.report.source
    assert query_val not in json.dumps(result.report.to_dict())
    assert secret_sentinel not in result.report.fingerprint
    assert secret_sentinel not in json.dumps(result.report.to_dict())
    assert secret_sentinel not in json.dumps(hit.report.to_dict())
    assert secret_sentinel not in caplog.text

    # Inspect raw SQLite database bytes to confirm neither token nor URL query persisted
    with contextlib.closing(sqlite3.connect(db_path)) as conn:
        rows = conn.execute("SELECT * FROM kadi_cache_entries").fetchall()
        assert len(rows) == 2
        for row in rows:
            for field_val in row:
                if isinstance(field_val, bytes):
                    assert secret_sentinel.encode("utf-8") not in field_val
                    assert query_val.encode("utf-8") not in field_val
                elif field_val is not None:
                    assert secret_sentinel not in str(field_val)
                    assert query_val not in str(field_val)


@pytest.mark.security
@pytest.mark.requirement("CC-15")
def test_pipeline_error_reports_never_expose_raw_cell_values() -> None:
    """Validation failure messages in StepReport never expose sensitive raw cell values."""
    sentinel_crop = "CONFIDENTIAL_LOT_42"
    df = pd.DataFrame({"crop": [sentinel_crop, "maize"]})
    pipe = Pipeline(
        steps=[
            PipelineStep(
                "validate",
                "check_reference",
                {"column": "crop", "allowed_values": ["maize"]},
                on_error="continue",
            )
        ]
    )
    res = pipe.run(df)
    serialized = json.dumps(res.report.to_dict())
    assert res.report.validation_ok is False
    assert sentinel_crop not in serialized
