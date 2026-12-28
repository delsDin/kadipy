"""Security and lazy-import isolation tests for ``kadi.io.netcdf`` (CC-07, FR-IO-30)."""

from __future__ import annotations

import ast
import logging
import subprocess
import sys
from pathlib import Path

import pytest

from kadi.errors import DataError
from kadi.io import read_netcdf

_REPO_ROOT = Path(__file__).resolve().parents[3]
_NETCDF_MODULE_PATH = _REPO_ROOT / "kadi" / "io" / "netcdf.py"


@pytest.mark.security
@pytest.mark.requirement("CC-07")
@pytest.mark.requirement("FR-IO-30")
def test_importing_kadi_io_netcdf_never_eagerly_imports_heavy_backends() -> None:
    """Importing kadi, kadi.io, and kadi.io.netcdf loads zero NetCDF or domain modules."""
    script = (
        "import sys\n"
        "import kadi\n"
        "import kadi.io\n"
        "import kadi.io.netcdf\n"
        "forbidden = [\n"
        "    'xarray', 'netCDF4', 'rioxarray', 'rasterio', 'shapely', 'dask',\n"
        "    'xlrd', 'kadi.kidas', 'kadi.weather', 'kadi.market', 'kadi._sources',\n"
        "    'kadi._legacy', 'kadi._http', 'kadi.config', 'kadi.cache',\n"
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
@pytest.mark.requirement("FR-IO-30")
@pytest.mark.use_case("UC-9")
@pytest.mark.parametrize("blocked_pkg", ["xarray", "netCDF4"])
def test_isolated_subprocess_import_blocker_raises_configuration_error(
    blocked_pkg: str,
) -> None:
    """Even in a fresh Python process without xarray/netCDF4, import succeeds and call raises ConfigurationError."""
    if blocked_pkg == "netCDF4":
        pytest.importorskip("xarray")
    script = (
        "import importlib.abc, sys\n"
        f"BLOCKED = {blocked_pkg!r}\n"
        "class _Blocker(importlib.abc.MetaPathFinder):\n"
        "    def find_spec(self, fullname, path, target=None):\n"
        "        if fullname == BLOCKED or fullname.startswith(BLOCKED + '.'):\n"
        "            raise ModuleNotFoundError(f'Blocked {fullname}', name=fullname)\n"
        "        return None\n"
        "sys.meta_path.insert(0, _Blocker())\n"
        "import kadi\n"
        "from kadi.errors import ConfigurationError\n"
        "from kadi.io import read_netcdf, write_netcdf\n"
        "import pandas as pd\n"
        "assert callable(kadi.read_netcdf)\n"
        "for fn, args in [(read_netcdf, ('dummy.nc',)), (write_netcdf, (pd.DataFrame({'a': [1]}), 'dummy.nc'))]:\n"
        "    try:\n"
        "        fn(*args)\n"
        "    except ConfigurationError as exc:\n"
        "        assert exc.key == BLOCKED, exc.key\n"
        "        assert exc.extra == 'geo', exc.extra\n"
        "    else:\n"
        "        raise AssertionError('Expected ConfigurationError')\n"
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
@pytest.mark.requirement("CC-07")
@pytest.mark.requirement("CC-15")
def test_netcdf_module_ast_has_no_unsafe_or_top_level_backend_imports() -> None:
    """kadi/io/netcdf.py contains no pickle/eval/exec and no top-level xarray/netCDF4."""
    source = _NETCDF_MODULE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)

    forbidden_top = {"xarray", "netCDF4", "rioxarray", "rasterio", "shapely", "dask"}
    for stmt in tree.body:
        if isinstance(stmt, ast.Import):
            for alias in stmt.names:
                assert alias.name.split(".")[0] not in forbidden_top
        elif isinstance(stmt, ast.ImportFrom) and stmt.module:
            assert stmt.module.split(".")[0] not in forbidden_top

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name != "pickle"
        elif isinstance(node, ast.ImportFrom):
            assert node.module != "pickle"
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in {"eval", "exec"}


@pytest.mark.security
@pytest.mark.requirement("CC-15")
def test_netcdf_errors_and_logs_do_not_leak_corrupt_payload(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Corrupted NetCDF files raise DataError without leaking file bytes."""
    pytest.importorskip("xarray")
    pytest.importorskip("netCDF4")
    secret_marker = "SECRET_NC_PAYLOAD_TOKEN_999111"
    bad = tmp_path / "corrupt_secret.nc"
    bad.write_bytes(f"CORRUPT_{secret_marker}_BYTES".encode())

    with caplog.at_level(logging.DEBUG, logger="kadi"):
        with pytest.raises(DataError) as exc_info:
            read_netcdf(bad)
        assert secret_marker not in str(exc_info.value)

    for record in caplog.records:
        assert secret_marker not in record.getMessage()
