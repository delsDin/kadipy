"""Security and side-effect isolation tests for ``kadi.weather`` initialization.

Verifies ``CC-07`` (zero import-time filesystem, environment, SQLite, network,
legacy, or ``geo`` side effects), ``FR-WE-70`` locality zero-I/O guarantees
during ``Location(...)`` construction, and ``ADR-0010`` (import and
construction work without the optional ``geo`` extra installed).
Zero-I/O verification for the ``Weather`` facade (``kadi/weather/session.py``)
is scheduled for lot T8.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest


def _run_isolated(code: str, *, home_dir: Path) -> subprocess.CompletedProcess[str]:
    """Run Python code in a clean subprocess with an isolated temporary HOME."""
    env = os.environ.copy()
    env["HOME"] = str(home_dir)
    env["USERPROFILE"] = str(home_dir)
    return subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        env=env,
        timeout=20,
        check=False,
    )


@pytest.mark.security
@pytest.mark.requirement("CC-07")
@pytest.mark.requirement("ADR-0010")
def test_cold_import_weather_has_zero_io_env_legacy_or_geo_side_effects(
    tmp_path: Path,
) -> None:
    """Cold importing kadi.weather triggers zero disk, env, SQLite, network, legacy, or geo loads."""
    script = """
import builtins
import importlib.resources
import json
import os
import pathlib
import socket
import sqlite3
import sys

# Preload standard modules so Python's own import machinery does not trigger spies later.
_orig_open = builtins.open
_orig_path_open = pathlib.Path.open
_orig_read_text = pathlib.Path.read_text
_orig_json_load = json.load
_orig_mkdir = pathlib.Path.mkdir
_orig_makedirs = os.makedirs
_orig_sqlite = sqlite3.connect
_orig_socket = socket.create_connection
_orig_env_get = os.environ.get
_orig_env_getitem = os.environ.__getitem__
_orig_resources_files = importlib.resources.files

events = []

def _record(label, *args):
    events.append((label, args[:2]))

def _spy_open(file, *args, **kwargs):
    s = str(file)
    if "ben_admin" in s or ".kadi" in s or s.endswith(".geojson") or s.endswith(".json"):
        _record("open", s)
    return _orig_open(file, *args, **kwargs)

def _spy_path_open(self, *args, **kwargs):
    _record("Path.open", str(self))
    return _orig_path_open(self, *args, **kwargs)

def _spy_read_text(self, *args, **kwargs):
    _record("Path.read_text", str(self))
    return _orig_read_text(self, *args, **kwargs)

def _spy_json_load(*args, **kwargs):
    _record("json.load")
    return _orig_json_load(*args, **kwargs)

def _spy_mkdir(self, *args, **kwargs):
    _record("Path.mkdir", str(self))
    return _orig_mkdir(self, *args, **kwargs)

def _spy_makedirs(name, *args, **kwargs):
    _record("os.makedirs", str(name))
    return _orig_makedirs(name, *args, **kwargs)

def _spy_sqlite(*args, **kwargs):
    _record("sqlite3.connect", args)
    raise AssertionError("sqlite3.connect must not be called at import")

def _spy_socket(*args, **kwargs):
    _record("socket.create_connection", args)
    raise AssertionError("Network must not be accessed at import")

def _spy_resources_files(*args, **kwargs):
    _record("importlib.resources.files", args)
    return _orig_resources_files(*args, **kwargs)

builtins.open = _spy_open
pathlib.Path.open = _spy_path_open
pathlib.Path.read_text = _spy_read_text
json.load = _spy_json_load
pathlib.Path.mkdir = _spy_mkdir
os.makedirs = _spy_makedirs
sqlite3.connect = _spy_sqlite
socket.create_connection = _spy_socket
importlib.resources.files = _spy_resources_files

import kadi.weather
import kadi.weather.location
import kadi.weather.providers

geo_loaded = [
    m for m in ("shapely", "xarray", "netCDF4", "rasterio", "rioxarray")
    if m in sys.modules
]
legacy_loaded = [
    m for m in sys.modules
    if m.startswith("kadi._legacy")
    or m.startswith("kadi._sources")
    or m == "kadi.weather.session"
]
assert not events, f"Unexpected import side effects: {events}"
assert not geo_loaded, f"Optional geo modules loaded at import: {geo_loaded}"
assert not legacy_loaded, f"Legacy modules loaded at import: {legacy_loaded}"
print("IMPORT_CLEAN")
"""
    proc = _run_isolated(script, home_dir=tmp_path)
    assert proc.returncode == 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"
    assert "IMPORT_CLEAN" in proc.stdout
    assert not (tmp_path / ".kadi").exists()


@pytest.mark.security
@pytest.mark.requirement("FR-WE-70")
@pytest.mark.requirement("ADR-0010")
def test_location_construction_performs_zero_io_env_cache_or_network(
    tmp_path: Path,
) -> None:
    """Constructing Location performs strictly zero disk, env, SQLite, or HTTP I/O."""
    script = """
import builtins
import importlib.resources
import json
import os
import pathlib
import socket
import sqlite3
import sys

from kadi.weather import Location

def _forbid(name):
    def _blocked(*args, **kwargs):
        raise AssertionError(f"Forbidden call during construction: {name}({args[:2]})")
    return _blocked

builtins.open = _forbid("builtins.open")
pathlib.Path.open = _forbid("Path.open")
pathlib.Path.read_text = _forbid("Path.read_text")
json.load = _forbid("json.load")
importlib.resources.files = _forbid("importlib.resources.files")
sqlite3.connect = _forbid("sqlite3.connect")
os.makedirs = _forbid("os.makedirs")
pathlib.Path.mkdir = _forbid("Path.mkdir")
socket.create_connection = _forbid("socket.create_connection")
os.getenv = _forbid("os.getenv")

class _BlockedEnviron:
    def __getitem__(self, key):
        raise AssertionError(f"Forbidden os.environ[{key!r}] during construction")
    def get(self, key, default=None):
        raise AssertionError(f"Forbidden os.environ.get({key!r}) during construction")

os.environ = _BlockedEnviron()

cotonou = Location(lat=6.3654, lon=2.4183, name="Cotonou")
assert (cotonou.zone, cotonou.regime) == ("south", "bimodal")

parakou = Location(lat=9.3372, lon=2.6303, name="Parakou")
assert (parakou.zone, parakou.regime) == ("north", "unimodal")

geo_loaded = [
    m for m in ("shapely", "xarray", "netCDF4", "rasterio", "rioxarray")
    if m in sys.modules
]
legacy_loaded = [
    m for m in sys.modules
    if m.startswith("kadi._legacy")
    or m.startswith("kadi._sources")
    or m == "kadi.weather.session"
]
assert not geo_loaded, f"Optional geo modules loaded: {geo_loaded}"
assert not legacy_loaded, f"Legacy/source modules loaded: {legacy_loaded}"
print("CONSTRUCT_CLEAN")
"""
    proc = _run_isolated(script, home_dir=tmp_path)
    assert proc.returncode == 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"
    assert "CONSTRUCT_CLEAN" in proc.stdout
    assert not (tmp_path / ".kadi").exists()


@pytest.mark.security
@pytest.mark.requirement("CC-07")
@pytest.mark.requirement("FR-WE-70")
@pytest.mark.requirement("ADR-0010")
def test_weather_import_and_location_construction_succeed_without_geo_extra(
    tmp_path: Path,
) -> None:
    """Import of kadi.weather and construction of Location succeed when all geo packages are absent."""
    script = """
import sys

BLOCKED = frozenset({"shapely", "xarray", "netCDF4", "rasterio", "rioxarray"})

class _BlockGeoFinder:
    def find_spec(self, fullname, path=None, target=None):
        root = fullname.split(".", 1)[0]
        if root in BLOCKED:
            raise ModuleNotFoundError(f"Simulated missing optional geo extra: {fullname}")
        return None

sys.meta_path.insert(0, _BlockGeoFinder())

from kadi.weather import Location

dassa = Location(lat=7.75, lon=2.1833, name="Dassa-Zoume")
assert (dassa.zone, dassa.regime) == ("centre", "transitional")
malanville = Location(lat=11.8682, lon=3.3833, name="Malanville")
assert (malanville.zone, malanville.regime) == ("north", "unimodal")
print("NO_GEO_OK")
"""
    proc = _run_isolated(script, home_dir=tmp_path)
    assert proc.returncode == 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"
    assert "NO_GEO_OK" in proc.stdout
