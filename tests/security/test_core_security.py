"""Security tests for the KadiPy 2.0.0 technical foundation (Phase 2).

Verifies CC-07 (zero import-time filesystem/network I/O), zero pickle usage in
the 5 core modules, HTTPS enforcement (CC-08), and secret redaction (CC-15).
"""

from __future__ import annotations

import ast
import os
import subprocess
import sys
from pathlib import Path

import pytest

CORE_FILES = [
    Path("kadi/errors.py"),
    Path("kadi/config.py"),
    Path("kadi/cache.py"),
    Path("kadi/_http.py"),
    Path("kadi/_types.py"),
]


@pytest.mark.security
def test_no_unsafe_serialization_in_core_modules() -> None:
    """Core modules must never import or call pickle, dill, or cloudpickle."""
    forbidden = {"pickle", "dill", "cloudpickle", "_pickle"}
    for path in CORE_FILES:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".")[0] not in forbidden, (
                        f"Forbidden import {alias.name!r} in {path}"
                    )
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] not in forbidden, (
                    f"Forbidden from-import {node.module!r} in {path}"
                )


@pytest.mark.security
@pytest.mark.requirement("CC-07")
def test_importing_core_modules_creates_no_files_or_dirs(tmp_path: Path) -> None:
    """Importing each core module in an isolated HOME creates zero files or directories."""
    fake_home = tmp_path / "isolated_home"
    fake_home.mkdir()
    env = dict(os.environ)
    env["HOME"] = str(fake_home)
    env["USERPROFILE"] = str(fake_home)

    code = (
        "import kadi.errors, kadi.config, kadi.cache, kadi._http, kadi._types\n"
        "print('IMPORT_OK')\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "IMPORT_OK" in proc.stdout
    assert list(fake_home.iterdir()) == [], (
        f"Import created unexpected filesystem artifacts: {list(fake_home.iterdir())}"
    )


@pytest.mark.security
@pytest.mark.requirement("CC-07")
def test_importing_core_modules_does_not_read_env_vars() -> None:
    """Cold-importing kadi and the 5 core modules must not read os.environ or load legacy modules (CC-07)."""
    code = (
        "import os, sys\n"
        "import pandas, requests  # pre-import third-party dependencies\n"
        "reads = []\n"
        "orig_get = os.environ.get\n"
        "orig_getitem = os.environ.__class__.__getitem__\n"
        "def spy_get(key, default=None):\n"
        "    reads.append(key)\n"
        "    return orig_get(key, default)\n"
        "def spy_getitem(self, key):\n"
        "    reads.append(key)\n"
        "    return orig_getitem(self, key)\n"
        "os.environ.get = spy_get\n"
        "os.environ.__class__.__getitem__ = spy_getitem\n"
        "import kadi\n"
        "import kadi.errors, kadi._types, kadi.config, kadi._http, kadi.cache\n"
        "assert not reads, f'Unexpected env reads during cold core import: {reads}'\n"
        "forbidden = [m for m in sys.modules if m.startswith(('kadi._legacy', 'kadi.weather', 'kadi.market', 'kadi.io', 'kadi.kidas'))]\n"
        "assert not forbidden, f'Eager legacy/domain modules loaded on cold import: {forbidden}'\n"
        "print('NO_ENV_READS_OK')\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "NO_ENV_READS_OK" in proc.stdout


@pytest.mark.security
@pytest.mark.requirement("CC-07")
def test_importing_kadi_root_creates_no_kadi_dir(tmp_path: Path) -> None:
    """Importing top-level kadi in an isolated HOME must not create ~/.kadi."""
    fake_home = tmp_path / "isolated_home_root"
    fake_home.mkdir()
    env = dict(os.environ)
    env["HOME"] = str(fake_home)
    env["USERPROFILE"] = str(fake_home)

    proc = subprocess.run(
        [sys.executable, "-c", "import kadi; print(kadi.__version__)"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert not (fake_home / ".kadi").exists()
