"""Security, lazy-import, and AST-hygiene tests for ``kadi.io.excel``."""

from __future__ import annotations

import ast
import logging
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from kadi.errors import DataError
from kadi.io import read_excel, write_excel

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


@pytest.mark.security
@pytest.mark.requirement("CC-07")
def test_importing_kadi_io_excel_has_no_side_effects_or_eager_engines(
    tmp_path: Path,
) -> None:
    """Importing kadi.io and kadi.io.excel creates no files and loads no Excel engines."""
    isolated_home = tmp_path / "isolated_home"
    isolated_home.mkdir()
    env = dict(os.environ)
    env["HOME"] = str(isolated_home)
    env["USERPROFILE"] = str(isolated_home)

    script = (
        "import sys\n"
        "import kadi.io\n"
        "import kadi.io.excel\n"
        "loaded_kadi = sorted(m for m in sys.modules if m == 'kadi' or m.startswith('kadi.'))\n"
        f"forbidden = {_FORBIDDEN_INTERNAL_MODULES!r}\n"
        "bad_int = [m for m in loaded_kadi if any(m == f or m.startswith(f + '.') for f in forbidden)]\n"
        "assert not bad_int, f'Forbidden internal imports: {bad_int}'\n"
        "assert 'xlrd' not in sys.modules, 'xlrd must not load at import time'\n"
        "assert 'openpyxl' not in sys.modules, 'openpyxl must not load at import time'\n"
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
@pytest.mark.requirement("FR-IO-10")
@pytest.mark.requirement("CC-07")
def test_xlsx_read_and_write_never_import_xlrd(tmp_path: Path) -> None:
    """Full .xlsx write, list_sheets, and read_excel never import optional xlrd."""
    target = tmp_path / "sample.xlsx"
    write_excel(pd.DataFrame({"crop": ["maize"], "price": [350]}), target)

    script = (
        "import sys\n"
        "from kadi.io import list_sheets, read_excel\n"
        f"p = {str(target)!r}\n"
        "assert list_sheets(p) == ('Sheet1',)\n"
        "df = read_excel(p)\n"
        "assert len(df) == 1\n"
        "assert 'xlrd' not in sys.modules, 'xlrd must not be imported for .xlsx'\n"
        "print('OK')\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "OK"


@pytest.mark.security
@pytest.mark.requirement("FR-IO-14")
def test_excel_module_contains_no_unsafe_calls_or_global_ffill() -> None:
    """kadi/io/excel.py never imports pickle/eval/exec or calls DataFrame.ffill()."""
    source_path = Path("kadi/io/excel.py")
    tree = ast.parse(source_path.read_text(encoding="utf-8"), filename=str(source_path))
    forbidden_modules = {"pickle", "marshal", "shelve"}
    forbidden_calls = {"eval", "exec"}

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name.split(".")[0] not in forbidden_modules
        elif isinstance(node, ast.ImportFrom) and node.module:
            assert node.module.split(".")[0] not in forbidden_modules
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                assert node.func.id not in forbidden_calls
            elif isinstance(node.func, ast.Attribute):
                assert node.func.attr not in {"ffill", "bfill"}


@pytest.mark.security
@pytest.mark.requirement("CC-15")
def test_excel_errors_and_logs_do_not_leak_workbook_contents(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Corrupted workbook errors and logs never leak raw file bytes or secrets."""
    secret_marker = "SECRET_COOP_LEDGER_TOKEN_445566"
    corrupt = tmp_path / "sensitive.xlsx"
    corrupt.write_text(f"corrupt_header_{secret_marker}", encoding="utf-8")

    with caplog.at_level(logging.DEBUG, logger="kadi"):
        with pytest.raises(DataError) as exc_info:
            read_excel(corrupt)

    assert secret_marker not in str(exc_info.value)
    for record in caplog.records:
        assert secret_marker not in record.getMessage()
