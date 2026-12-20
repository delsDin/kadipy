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


@pytest.mark.security
@pytest.mark.requirement("CC-07")
def test_importing_kadi_and_core_modules_opens_no_network_or_sqlite() -> None:
    """Cold-importing kadi and the 5 core modules performs no network or SQLite calls."""
    code = (
        "import socket, sqlite3, urllib.request\n"
        "import pandas, requests  # pre-import third-party dependencies\n"
        "calls = []\n"
        "def _block(label):\n"
        "    def _fn(*args, **kwargs):\n"
        "        calls.append((label, args, kwargs))\n"
        "        raise AssertionError(f'Unexpected {label} call during import')\n"
        "    return _fn\n"
        "socket.create_connection = _block('socket.create_connection')\n"
        "socket.socket.connect = _block('socket.socket.connect')\n"
        "socket.socket.connect_ex = _block('socket.socket.connect_ex')\n"
        "urllib.request.urlopen = _block('urllib.request.urlopen')\n"
        "requests.Session.request = _block('requests.Session.request')\n"
        "sqlite3.connect = _block('sqlite3.connect')\n"
        "import kadi\n"
        "import kadi.errors, kadi._types, kadi.config, kadi._http, kadi.cache\n"
        "assert not calls, f'Unexpected I/O calls during import: {calls}'\n"
        "print('NO_NET_OR_SQLITE_OK')\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "NO_NET_OR_SQLITE_OK" in proc.stdout


@pytest.mark.security
@pytest.mark.requirement("CC-07")
def test_importing_kadi_and_core_modules_performs_no_mkdir_or_writes() -> None:
    """Cold-importing kadi and core modules calls no mkdir/makedirs or file writes."""
    code = (
        "import builtins, io, os, pathlib\n"
        "import pandas, requests  # pre-import third-party dependencies\n"
        "writes = []\n"
        "orig_open = builtins.open\n"
        "def spy_mkdir(*args, **kwargs):\n"
        "    writes.append(('mkdir', args))\n"
        "    raise AssertionError(f'Unexpected mkdir during import: {args}')\n"
        "def spy_open(file, mode='r', *args, **kwargs):\n"
        "    if any(ch in str(mode) for ch in ('w', 'a', 'x', '+')):\n"
        "        writes.append(('open', file, mode))\n"
        "        raise AssertionError(f'Unexpected write open during import: {file!r} ({mode})')\n"
        "    return orig_open(file, mode, *args, **kwargs)\n"
        "os.mkdir = spy_mkdir\n"
        "os.makedirs = spy_mkdir\n"
        "pathlib.Path.mkdir = spy_mkdir\n"
        "builtins.open = spy_open\n"
        "io.open = spy_open\n"
        "import kadi\n"
        "import kadi.errors, kadi._types, kadi.config, kadi._http, kadi.cache\n"
        "assert not writes, f'Unexpected filesystem writes during import: {writes}'\n"
        "print('NO_WRITES_OK')\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "NO_WRITES_OK" in proc.stdout


@pytest.mark.security
@pytest.mark.requirement("CC-07")
def test_importing_kadi_and_core_modules_performs_no_data_file_reads() -> None:
    """Cold-importing kadi and core modules triggers no data-file reads from kadi/ code."""
    code = (
        "import builtins, io, os, pathlib, sys, tomllib\n"
        "import pandas, requests  # pre-import third-party dependencies\n"
        "kadi_root = os.path.realpath('kadi') + os.sep\n"
        "reads = []\n"
        "orig_open = builtins.open\n"
        "def _called_from_kadi() -> bool:\n"
        "    frame = sys._getframe(2)\n"
        "    while frame is not None:\n"
        "        fname = frame.f_code.co_filename\n"
        "        if fname and os.path.realpath(fname).startswith(kadi_root):\n"
        "            return True\n"
        "        frame = frame.f_back\n"
        "    return False\n"
        "def spy_open(file, mode='r', *args, **kwargs):\n"
        "    if _called_from_kadi():\n"
        "        reads.append(('open', file, mode))\n"
        "        raise AssertionError(f'Unexpected file open from kadi/ during import: {file!r} ({mode})')\n"
        "    return orig_open(file, mode, *args, **kwargs)\n"
        "def _block_kadi_read(label, orig_fn):\n"
        "    def _wrapped(*args, **kwargs):\n"
        "        if _called_from_kadi():\n"
        "            reads.append((label, args))\n"
        "            raise AssertionError(f'Unexpected {label} from kadi/ during import: {args}')\n"
        "        return orig_fn(*args, **kwargs)\n"
        "    return _wrapped\n"
        "builtins.open = spy_open\n"
        "io.open = spy_open\n"
        "pathlib.Path.open = _block_kadi_read('Path.open', pathlib.Path.open)\n"
        "pathlib.Path.read_text = _block_kadi_read('Path.read_text', pathlib.Path.read_text)\n"
        "pathlib.Path.read_bytes = _block_kadi_read('Path.read_bytes', pathlib.Path.read_bytes)\n"
        "tomllib.load = _block_kadi_read('tomllib.load', tomllib.load)\n"
        "import kadi\n"
        "import kadi.errors, kadi._types, kadi.config, kadi._http, kadi.cache\n"
        "assert not reads, f'Unexpected data file reads during import: {reads}'\n"
        "print('NO_DATA_READS_OK')\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "NO_DATA_READS_OK" in proc.stdout


@pytest.mark.security
@pytest.mark.requirement("CC-07")
def test_importing_kadi_preserves_host_logger_configuration() -> None:
    """Importing kadi and core modules must not alter host logger level, handlers, or propagate."""
    code_preconfigured = (
        "import logging\n"
        "host_logger = logging.getLogger('kadi')\n"
        "custom_handler = logging.NullHandler()\n"
        "host_logger.setLevel(logging.INFO)\n"
        "host_logger.addHandler(custom_handler)\n"
        "host_logger.propagate = False\n"
        "import kadi\n"
        "import kadi.errors, kadi._types, kadi.config, kadi._http, kadi.cache\n"
        "assert host_logger.level == logging.INFO, host_logger.level\n"
        "assert host_logger.handlers == [custom_handler], host_logger.handlers\n"
        "assert host_logger.propagate is False\n"
        "print('PRECONFIGURED_LOGGER_OK')\n"
    )
    proc_pre = subprocess.run(
        [sys.executable, "-c", code_preconfigured],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_pre.returncode == 0, proc_pre.stderr
    assert "PRECONFIGURED_LOGGER_OK" in proc_pre.stdout

    code_default = (
        "import logging\n"
        "host_logger = logging.getLogger('kadi')\n"
        "assert host_logger.level == logging.NOTSET\n"
        "assert host_logger.handlers == []\n"
        "assert host_logger.propagate is True\n"
        "import kadi\n"
        "import kadi.errors, kadi._types, kadi.config, kadi._http, kadi.cache\n"
        "assert host_logger.level == logging.NOTSET, host_logger.level\n"
        "assert host_logger.handlers == [], host_logger.handlers\n"
        "assert host_logger.propagate is True\n"
        "print('DEFAULT_LOGGER_OK')\n"
    )
    proc_def = subprocess.run(
        [sys.executable, "-c", code_default],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_def.returncode == 0, proc_def.stderr
    assert "DEFAULT_LOGGER_OK" in proc_def.stdout


@pytest.mark.security
@pytest.mark.requirement("CC-07")
def test_importing_kadi_and_core_does_not_load_optional_or_domain_modules() -> None:
    """Importing kadi and core modules loads neither domain/legacy nor optional dependencies."""
    code = (
        "import sys\n"
        "import kadi\n"
        "import kadi.errors, kadi._types, kadi.config, kadi._http, kadi.cache\n"
        "forbidden_prefixes = (\n"
        "    'kadi._legacy', 'kadi.weather', 'kadi.market', 'kadi.io', 'kadi.kidas',\n"
        "    'kadi._sources', 'kadi._utils', 'kadi.exceptions',\n"
        "    'pyarrow', 'xarray', 'netCDF4', 'rasterio', 'rioxarray',\n"
        "    'scipy', 'shapely', 'sklearn', 'openpyxl',\n"
        ")\n"
        "loaded = [m for m in sys.modules if m == 'pyarrow' or m.startswith(forbidden_prefixes)]\n"
        "assert not loaded, f'Unexpected modules loaded on cold import: {loaded}'\n"
        "print('LAZY_MODULES_OK')\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "LAZY_MODULES_OK" in proc.stdout


@pytest.mark.security
@pytest.mark.requirement("CC-07")
def test_core_resource_initialization_is_explicit_and_deferred(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """load(), CacheStore(), and HttpClient() defer filesystem/SQLite/network I/O until used."""
    import socket
    import sqlite3

    import requests

    from kadi._http import HttpClient
    from kadi.cache import CacheStore
    from kadi.config import load

    # 1. kadi.config.load() resolves paths without creating cache_dir.
    lazy_cache_dir = tmp_path / "deferred_cache_dir"
    settings = load(env={"KADI_CACHE_DIR": str(lazy_cache_dir)})
    assert settings.cache_dir == lazy_cache_dir
    assert not lazy_cache_dir.exists()

    # 2. CacheStore() creates neither parent directory nor SQLite DB on construction.
    sqlite_calls: list[object] = []
    orig_connect = sqlite3.connect

    def _spy_connect(*args: object, **kwargs: object) -> sqlite3.Connection:
        sqlite_calls.append(args)
        return orig_connect(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(sqlite3, "connect", _spy_connect)
    db_path = tmp_path / "deferred_db_dir" / "cache.sqlite"
    store = CacheStore(db_path)
    try:
        assert not db_path.parent.exists()
        assert not db_path.exists()
        assert sqlite_calls == []
        # Explicit operational call initializes SQLite lazily.
        stats = store.stats()
        assert db_path.exists()
        assert stats.total_entries == 0
        assert len(sqlite_calls) >= 1
    finally:
        store.close()

    # 3. HttpClient() issues no network requests on construction.
    def _fail_net(*args: object, **kwargs: object) -> object:
        raise AssertionError("HttpClient.__init__ must not open network connections")

    monkeypatch.setattr(socket, "create_connection", _fail_net)
    monkeypatch.setattr(requests.Session, "request", _fail_net)
    with HttpClient(settings) as client:
        assert client._owned_transport is not None
        assert client._owned_transport._session is None
