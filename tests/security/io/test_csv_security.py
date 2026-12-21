"""Security, import-isolation, and secret-redaction tests for ``kadi.io.csv``."""

from __future__ import annotations

import ast
import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest

from kadi.errors import DataError
from kadi.io import read_csv

_FORBIDDEN_INTERNAL_MODULES = (
    "kadi._http",
    "kadi._legacy",
    "kadi._sources",
    "kadi._types",
    "kadi._utils",
    "kadi.cache",
    "kadi.config",
    "kadi.kidas",
    "kadi.market",
    "kadi.processing",
    "kadi.weather",
)

_FORBIDDEN_OPTIONAL_LIBS = ("xarray", "netCDF4", "xlrd", "shapely")


@pytest.mark.security
@pytest.mark.requirement("CC-07")
def test_importing_kadi_io_has_no_side_effects_or_forbidden_imports(
    tmp_path: Path,
) -> None:
    """Importing kadi.io and kadi.io.csv creates no files and loads only kadi.errors."""
    isolated_home = tmp_path / "isolated_home"
    isolated_home.mkdir()
    env = dict(os.environ)
    env["HOME"] = str(isolated_home)
    env["USERPROFILE"] = str(isolated_home)

    script = (
        "import sys\n"
        "import kadi.io\n"
        "import kadi.io.csv\n"
        "loaded_kadi = sorted(m for m in sys.modules if m == 'kadi' or m.startswith('kadi.'))\n"
        f"forbidden_internal = {_FORBIDDEN_INTERNAL_MODULES!r}\n"
        f"forbidden_optional = {_FORBIDDEN_OPTIONAL_LIBS!r}\n"
        "bad_int = [m for m in loaded_kadi if any(m == f or m.startswith(f + '.') for f in forbidden_internal)]\n"
        "bad_opt = [m for m in sys.modules if any(m == f or m.startswith(f + '.') for f in forbidden_optional)]\n"
        "assert not bad_int, f'Forbidden internal imports: {bad_int}'\n"
        "assert not bad_opt, f'Forbidden optional imports: {bad_opt}'\n"
        "print('OK')\n"
    )

    proc = subprocess.run(
        [sys.executable, "-c", script],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "OK"
    assert list(isolated_home.iterdir()) == []


@pytest.mark.security
@pytest.mark.requirement("CC-07")
def test_kadi_io_source_has_no_unsafe_deserialization_or_eval() -> None:
    """kadi/io/ never imports pickle, marshal, shelve, or calls eval/exec."""
    forbidden_modules = {"pickle", "marshal", "shelve"}
    forbidden_calls = {"eval", "exec"}

    for py_file in sorted(Path("kadi/io").rglob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".")[0] not in forbidden_modules
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] not in forbidden_modules
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in forbidden_calls


@pytest.mark.security
@pytest.mark.requirement("CC-15")
def test_csv_errors_and_logs_do_not_leak_file_contents(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Error messages and kadi logs never expose sensitive cell values from CSV files."""
    secret_marker = "TOP_SECRET_COOPERATIVE_TOKEN_987654"
    malformed = tmp_path / "sensitive.csv"
    malformed.write_text(
        f"col1,col2\nval1,{secret_marker}\nbad1,bad2,{secret_marker}\n",
        encoding="utf-8",
    )

    with caplog.at_level(logging.DEBUG, logger="kadi"):
        with pytest.raises(DataError) as exc_info:
            read_csv(malformed)

    assert secret_marker not in str(exc_info.value)
    for record in caplog.records:
        assert secret_marker not in record.getMessage()
