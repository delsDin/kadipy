"""Security and isolation tests for ``kadi.weather`` T3 providers and series.

Covers ``CC-07``, ``CC-08``, ``CC-15``, ``FR-WE-70``, ``ADR-0008``, and
``ADR-0010``: zero import/construction I/O, zero ``geo`` dependency for
Open-Meteo, zero direct ``requests``/``pickle``/legacy imports in T3 modules,
and strict secret non-leakage across logs, exceptions, provenance, and cache.
"""

from __future__ import annotations

import ast
import logging
import os
import subprocess
import sys
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path

import pytest

from kadi._http import HttpClient, HttpResponse, JsonValue
from kadi.cache import CacheStore
from kadi.config import Settings
from kadi.errors import SourceUnavailableError
from kadi.weather.location import Location
from kadi.weather.providers import OpenMeteoProvider

_REPO_ROOT = Path(__file__).resolve().parents[3]


def _run_isolated(code: str, *, home_dir: Path) -> subprocess.CompletedProcess[str]:
    """Execute Python code in an isolated subprocess with a temporary HOME."""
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
@pytest.mark.requirement("FR-WE-70")
@pytest.mark.requirement("ADR-0010")
def test_cold_import_and_provider_construction_have_zero_io_or_forbidden_loads(
    tmp_path: Path,
) -> None:
    """Cold importing T3 modules and constructing OpenMeteoProvider trigger zero I/O or network."""
    script = """
import builtins
import importlib.resources
import os
import pathlib
import socket
import sqlite3
import sys

events = []
_orig_open = builtins.open
_orig_path_open = pathlib.Path.open
_orig_read_text = pathlib.Path.read_text
_orig_mkdir = pathlib.Path.mkdir
_orig_makedirs = os.makedirs
_orig_resources_files = importlib.resources.files

def _spy_open(file, *args, **kwargs):
    s = str(file)
    if ".kadi" in s or s.endswith(".db") or s.endswith(".geojson"):
        events.append(("open", s))
    return _orig_open(file, *args, **kwargs)

def _spy_path_open(self, *args, **kwargs):
    events.append(("Path.open", str(self)))
    return _orig_path_open(self, *args, **kwargs)

def _spy_read_text(self, *args, **kwargs):
    events.append(("Path.read_text", str(self)))
    return _orig_read_text(self, *args, **kwargs)

def _spy_mkdir(self, *args, **kwargs):
    events.append(("Path.mkdir", str(self)))
    return _orig_mkdir(self, *args, **kwargs)

def _spy_makedirs(name, *args, **kwargs):
    events.append(("os.makedirs", str(name)))
    return _orig_makedirs(name, *args, **kwargs)

def _forbid(label):
    def _blocked(*args, **kwargs):
        raise AssertionError(f"Forbidden call: {label}")
    return _blocked

builtins.open = _spy_open
pathlib.Path.open = _spy_path_open
pathlib.Path.read_text = _spy_read_text
pathlib.Path.mkdir = _spy_mkdir
os.makedirs = _spy_makedirs
sqlite3.connect = _forbid("sqlite3.connect")
socket.create_connection = _forbid("socket.create_connection")
importlib.resources.files = lambda *a, **k: (events.append(("resources.files", a)), _orig_resources_files(*a, **k))[1]

import kadi.weather
import kadi.weather.location
import kadi.weather.providers
import kadi.weather.series
import kadi.weather.session

loc = kadi.weather.Location(lat=6.3654, lon=2.4183, name="Cotonou")
provider = kadi.weather.OpenMeteoProvider()
weather = kadi.weather.Weather(lat=loc.lat, lon=loc.lon, name=loc.name)

assert not events, f"Unexpected side effects: {events}"
for mod in ("requests", "certifi", "shapely", "xarray", "netCDF4", "rasterio", "rioxarray"):
    assert mod not in sys.modules, f"Forbidden module loaded eagerly: {mod}"
for mod in list(sys.modules):
    assert not mod.startswith("kadi._legacy"), f"Legacy module loaded: {mod}"
    assert not mod.startswith("kadi._sources"), f"Legacy source module loaded: {mod}"
print("T3_ISOLATION_CLEAN")
"""
    proc = _run_isolated(script, home_dir=tmp_path)
    assert proc.returncode == 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"
    assert "T3_ISOLATION_CLEAN" in proc.stdout
    assert not (tmp_path / ".kadi").exists()


@pytest.mark.security
@pytest.mark.requirement("ADR-0010")
@pytest.mark.requirement("FR-WE-10")
def test_open_meteo_operational_fetches_succeed_without_geo_extra(
    tmp_path: Path,
) -> None:
    """OpenMeteoProvider forecast and history fetches run cleanly when all geo packages are absent."""
    script = f"""
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

BLOCKED = frozenset({{"shapely", "xarray", "netCDF4", "rasterio", "rioxarray"}})

class _BlockGeoFinder:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".", 1)[0] in BLOCKED:
            raise ModuleNotFoundError(f"Blocked optional geo extra: {{fullname}}")
        return None

sys.meta_path.insert(0, _BlockGeoFinder())

from kadi._http import HttpClient, HttpResponse
from kadi.cache import CacheStore
from kadi.config import Settings
from kadi.weather import Location, OpenMeteoProvider

class _MockTransport:
    def send(self, method, url, *, params=None, headers=None, json_body=None, timeout_s=30.0, allow_redirects=False):
        if "archive" in url:
            body = {{
                "daily": {{
                    "time": ["2026-05-01", "2026-05-02"],
                    "temperature_2m_min": [23.0, 23.5],
                    "temperature_2m_max": [33.0, 33.5],
                    "precipitation_sum": [0.0, 5.0],
                }}
            }}
        else:
            body = {{
                "daily": {{
                    "time": ["2026-06-01", "2026-06-02"],
                    "temperature_2m_min": [24.0, 24.5],
                    "temperature_2m_max": [32.0, 32.5],
                    "precipitation_sum": [0.0, 1.0],
                    "precipitation_probability_max": [10, 35],
                }}
            }}
        return HttpResponse(
            status_code=200,
            url=url,
            headers={{"Content-Type": "application/json"}},
            content=json.dumps(body).encode("utf-8"),
            content_type="application/json",
        )

db_path = Path({str(tmp_path / "no_geo.db")!r})
settings = Settings(cache_dir=db_path.parent, cache_db_path=db_path)
clock = lambda: datetime(2026, 6, 1, tzinfo=UTC)
with HttpClient(settings, transport=_MockTransport()) as http_client, CacheStore(db_path, clock=clock) as cache:
    provider = OpenMeteoProvider(http_client=http_client, cache=cache, settings=settings, clock=clock)
    loc = Location(lat=6.3654, lon=2.4183, name="Cotonou")
    fc = provider.fetch_forecast(loc, days=2)
    hist = provider.fetch_history(loc, start="2026-05-01", end="2026-05-02")
    assert len(fc.to_dataframe()) == 2
    assert len(hist.to_dataframe()) == 2

for mod in BLOCKED:
    assert mod not in sys.modules
print("OPEN_METEO_NO_GEO_OK")
"""
    proc = _run_isolated(script, home_dir=tmp_path)
    assert proc.returncode == 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"
    assert "OPEN_METEO_NO_GEO_OK" in proc.stdout


@pytest.mark.security
@pytest.mark.requirement("ADR-0008")
@pytest.mark.requirement("CC-08")
def test_t3_modules_forbid_direct_requests_pickle_and_legacy_imports() -> None:
    """kadi/weather/providers.py and series.py never import requests, pickle, urllib.request, or legacy modules."""
    forbidden_roots = {
        "requests",
        "pickle",
        "_pickle",
        "urllib.request",
        "kadi._legacy",
        "kadi._sources",
        "kadi._utils",
        "kadi.exceptions",
        "kadi.market",
    }
    for rel_path in ("kadi/weather/providers.py", "kadi/weather/series.py"):
        source = (_REPO_ROOT / rel_path).read_text(encoding="utf-8")
        tree = ast.parse(source, filename=rel_path)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    for forbidden in forbidden_roots:
                        assert not (
                            alias.name == forbidden
                            or alias.name.startswith(f"{forbidden}.")
                        ), f"Forbidden import '{alias.name}' in {rel_path}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                for forbidden in forbidden_roots:
                    assert not (
                        node.module == forbidden
                        or node.module.startswith(f"{forbidden}.")
                    ), f"Forbidden import from '{node.module}' in {rel_path}"


@pytest.mark.security
@pytest.mark.requirement("CC-15")
def test_open_meteo_never_leaks_url_secrets_in_logs_errors_provenance_or_cache(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Sensitive query tokens on custom endpoints never appear in logs, errors, provenance, or SQLite."""
    secret = "SUPER_SECRET_OPEN_METEO_TOKEN_98765"
    secret_url = f"https://api.open-meteo.com/v1/forecast?apikey={secret}"
    loc = Location(lat=6.3654, lon=2.4183, name="Cotonou")

    class _StatusTransport:
        def __init__(self, status: int) -> None:
            self._status = status

        def send(
            self,
            method: str,
            url: str,
            *,
            params: Mapping[str, str] | None = None,
            headers: Mapping[str, str] | None = None,
            json_body: JsonValue = None,
            timeout_s: float = 30.0,
            allow_redirects: bool = False,
        ) -> HttpResponse:
            if self._status == 200:
                body = (
                    b'{"daily":{"time":["2026-06-01"],'
                    b'"temperature_2m_min":[24.0],"temperature_2m_max":[32.0],'
                    b'"precipitation_sum":[0.0],"precipitation_probability_max":[10]}}'
                )
            else:
                body = b'{"error": true}'
            return HttpResponse(
                status_code=self._status,
                url=url,
                headers={"Content-Type": "application/json"},
                content=body,
                content_type="application/json",
            )

    settings = Settings(
        cache_dir=tmp_path,
        cache_db_path=tmp_path / "secret_check.db",
        http_max_retries=0,
    )
    clock = lambda: datetime(2026, 6, 1, 12, 0, tzinfo=UTC)  # noqa: E731

    with caplog.at_level(logging.DEBUG, logger="kadi"):
        with (
            HttpClient(settings, transport=_StatusTransport(401)) as err_client,
            CacheStore(tmp_path / "err.db", clock=clock) as err_cache,
        ):
            err_provider = OpenMeteoProvider(
                http_client=err_client,
                cache=err_cache,
                settings=settings,
                clock=clock,
                forecast_url=secret_url,
            )
            with pytest.raises(SourceUnavailableError) as exc_info:
                err_provider.fetch_forecast(loc, days=1)
            assert secret not in str(exc_info.value)

        with (
            HttpClient(settings, transport=_StatusTransport(200)) as ok_client,
            CacheStore(tmp_path / "ok.db", clock=clock) as ok_cache,
        ):
            ok_provider = OpenMeteoProvider(
                http_client=ok_client,
                cache=ok_cache,
                settings=settings,
                clock=clock,
                forecast_url=secret_url,
            )
            series = ok_provider.fetch_forecast(loc, days=1)
            assert secret not in repr(series.input_provenance)
            assert secret not in series.source

    assert secret not in caplog.text
    raw_db_bytes = (tmp_path / "ok.db").read_bytes()
    assert secret.encode("utf-8") not in raw_db_bytes
