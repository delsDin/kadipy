"""Security and isolation tests for ``kadi.io.json`` (CC-07, CC-15)."""

from __future__ import annotations

import ast
import logging
import subprocess
import sys
from pathlib import Path

import pytest

from kadi.errors import DataError
from kadi.io import read_json

_REPO_ROOT = Path(__file__).resolve().parents[3]
_JSON_MODULE_PATH = _REPO_ROOT / "kadi" / "io" / "json.py"


@pytest.mark.security
@pytest.mark.requirement("CC-07")
def test_importing_kadi_io_json_has_no_side_effects_or_domain_imports() -> None:
    """Importing kadi.io.json loads zero domain, legacy, or optional modules."""
    script = (
        "import sys\n"
        "import kadi\n"
        "import kadi.io\n"
        "import kadi.io.json\n"
        "forbidden = [\n"
        "    'kadi.kidas', 'kadi.weather', 'kadi.market', 'kadi._sources',\n"
        "    'kadi._legacy', 'kadi._http', 'kadi.config', 'kadi.cache',\n"
        "    'xlrd', 'xarray', 'netCDF4', 'shapely', 'requests',\n"
        "]\n"
        "loaded = [m for m in forbidden if m in sys.modules]\n"
        "assert not loaded, f'Unexpected eager imports: {loaded}'\n"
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
@pytest.mark.requirement("CC-15")
def test_json_module_contains_no_unsafe_calls_or_lossy_decoding() -> None:
    """kadi/io/json.py must not use pickle, eval, exec, or errors='replace'."""
    source = _JSON_MODULE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name != "pickle"
        elif isinstance(node, ast.ImportFrom):
            assert node.module != "pickle"
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in {"eval", "exec"}
        elif isinstance(node, ast.Attribute):
            assert node.attr != "json_normalize"

    assert 'errors="replace"' not in source
    assert "errors='replace'" not in source


@pytest.mark.security
@pytest.mark.requirement("FR-IO-20")
def test_deeply_nested_json_is_handled_deterministically_without_raw_recursion_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Deep nesting flattens iteratively and parser RecursionError becomes DataError."""
    depth = 150
    payload = '{"a":' * depth + "1" + "}" * depth
    path = tmp_path / "deep.json"
    path.write_text(payload, encoding="utf-8")

    df = read_json(path)
    expected_col = ".".join(["a"] * depth)
    assert list(df.columns) == [expected_col]
    assert df.loc[0, expected_col] == 1

    def _raise_recursion(*args: object, **kwargs: object) -> object:
        raise RecursionError("maximum recursion depth exceeded")

    monkeypatch.setattr("kadi.io.json.json.loads", _raise_recursion)
    with pytest.raises(DataError) as exc_info:
        read_json(path)
    assert isinstance(exc_info.value.__cause__, RecursionError)


@pytest.mark.security
@pytest.mark.requirement("CC-15")
def test_json_errors_and_logs_do_not_leak_sensitive_document_values(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Malformed, duplicate-key, and colliding JSON errors never leak payload data."""
    secret_marker = "SECRET_JSON_TOKEN_987654321"

    malformed = tmp_path / "malformed.json"
    malformed.write_text(f'{{"token": "{secret_marker}"', encoding="utf-8")

    duplicate = tmp_path / "duplicate.json"
    duplicate.write_text(
        f'{{"{secret_marker}": 1, "{secret_marker}": 2}}',
        encoding="utf-8",
    )

    collision = tmp_path / "collision.json"
    collision.write_text(
        f'{{"a.{secret_marker}": 1, "a": {{"{secret_marker}": 2}}}}',
        encoding="utf-8",
    )

    with caplog.at_level(logging.DEBUG, logger="kadi"):
        for target in (malformed, duplicate, collision):
            with pytest.raises(DataError) as exc_info:
                read_json(target)
            assert secret_marker not in str(exc_info.value)

    for record in caplog.records:
        assert secret_marker not in record.getMessage()
