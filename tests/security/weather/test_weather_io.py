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
from kadi.weather.providers import (
    ChirpsProvider,
    OpenMeteoProvider,
    SoilGridsProvider,
)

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
import kadi.weather.drought
import kadi.weather.growth
import kadi.weather.location
import kadi.weather.providers
import kadi.weather.season
import kadi.weather.series
import kadi.weather.session
import kadi.weather.water

loc = kadi.weather.Location(lat=6.3654, lon=2.4183, name="Cotonou")
provider = kadi.weather.OpenMeteoProvider()
chirps = kadi.weather.ChirpsProvider()
soilgrids = kadi.weather.SoilGridsProvider()
weather = kadi.weather.Weather(lat=loc.lat, lon=loc.lon, name=loc.name)

assert not events, f"Unexpected side effects: {events}"
for mod in ("requests", "certifi", "scipy", "shapely", "xarray", "netCDF4", "rasterio", "rioxarray"):
    assert mod not in sys.modules, f"Forbidden module loaded eagerly: {mod}"
for mod in list(sys.modules):
    assert not mod.startswith("kadi._legacy"), f"Legacy module loaded: {mod}"
    assert not mod.startswith("kadi._sources"), f"Legacy source module loaded: {mod}"
print("T4_ISOLATION_CLEAN")
"""
    proc = _run_isolated(script, home_dir=tmp_path)
    assert proc.returncode == 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"
    assert "T4_ISOLATION_CLEAN" in proc.stdout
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
@pytest.mark.requirement("ADR-0010")
@pytest.mark.requirement("FR-WE-13")
@pytest.mark.requirement("FR-WE-53")
@pytest.mark.requirement("FR-IO-30")
@pytest.mark.requirement("FR-DA-36")
def test_soilgrids_succeeds_without_geo_while_geo_consumers_raise_configuration_error(
    tmp_path: Path,
) -> None:
    """With all geo packages blocked, SoilGrids works while CHIRPS, NetCDF, and add_geometry raise ConfigurationError(extra='geo')."""
    script = f"""
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
import pandas as pd

BLOCKED = frozenset({{"shapely", "xarray", "netCDF4", "rasterio", "rioxarray"}})

class _BlockGeoFinder:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".", 1)[0] in BLOCKED:
            raise ModuleNotFoundError(f"Blocked optional geo extra: {{fullname}}", name=fullname)
        return None

sys.meta_path.insert(0, _BlockGeoFinder())

from kadi._http import HttpClient, HttpResponse
from kadi.cache import CacheStore
from kadi.config import Settings
from kadi.errors import ConfigurationError
from kadi.io import read_netcdf
from kadi.processing.normalize import add_geometry
from kadi.weather import ChirpsProvider, Location, SoilGridsProvider

class _SoilTransport:
    def send(self, method, url, *, params=None, headers=None, json_body=None, timeout_s=30.0, allow_redirects=False):
        return HttpResponse(
            status_code=200,
            url=url,
            headers={{"Content-Type": "application/json"}},
            content=json.dumps({{"wrb_class_name": "Lixisols"}}).encode("utf-8"),
            content_type="application/json",
        )

db_path = Path({str(tmp_path / "soil_no_geo.db")!r})
settings = Settings(cache_dir=db_path.parent, cache_db_path=db_path)
clock = lambda: datetime(2026, 6, 1, tzinfo=UTC)
loc = Location(lat=9.3372, lon=2.6303, name="Parakou")

with HttpClient(settings, transport=_SoilTransport()) as http_client, CacheStore(db_path, clock=clock) as cache:
    sg = SoilGridsProvider(http_client=http_client, cache=cache, settings=settings, clock=clock)
    soil, prov = sg.fetch_soil_class(loc)
    assert soil == "ferruginous"
    assert prov.source == "soilgrids"

    chirps = ChirpsProvider(http_client=http_client, cache=cache, settings=settings, clock=clock)
    try:
        chirps.fetch_history(loc, start="2025-06-01", end="2025-06-02")
    except ConfigurationError as exc:
        assert exc.key == "rasterio" and exc.extra == "geo"
    else:
        raise AssertionError("Expected ConfigurationError from ChirpsProvider")

try:
    read_netcdf(Path({str(tmp_path / "missing.nc")!r}))
except ConfigurationError as exc:
    assert exc.key == "xarray" and exc.extra == "geo"
else:
    raise AssertionError("Expected ConfigurationError from read_netcdf")

try:
    add_geometry(pd.DataFrame({{"lat": [9.3], "lon": [2.6]}}), lat_col="lat", lon_col="lon")
except ConfigurationError as exc:
    assert exc.key == "shapely" and exc.extra == "geo"
else:
    raise AssertionError("Expected ConfigurationError from add_geometry")

for mod in BLOCKED:
    assert mod not in sys.modules
print("NO_GEO_GUARDS_OK")
"""
    proc = _run_isolated(script, home_dir=tmp_path)
    assert proc.returncode == 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"
    assert "NO_GEO_GUARDS_OK" in proc.stdout


@pytest.mark.security
@pytest.mark.requirement("ADR-0008")
@pytest.mark.requirement("CC-08")
@pytest.mark.requirement("ADR-0010")
def test_t3_modules_forbid_direct_requests_pickle_and_legacy_imports() -> None:
    """kadi/weather/providers.py and series.py never import requests, pickle, urllib.request, legacy modules, or top-level geo libs."""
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
    forbidden_top_level_geo = {
        "rasterio",
        "rioxarray",
        "scipy",
        "xarray",
        "netCDF4",
        "shapely",
    }
    for rel_path in (
        "kadi/weather/drought.py",
        "kadi/weather/providers.py",
        "kadi/weather/series.py",
        "kadi/weather/season.py",
        "kadi/weather/growth.py",
        "kadi/weather/water.py",
    ):
        source = (_REPO_ROOT / rel_path).read_text(encoding="utf-8")
        tree = ast.parse(source, filename=rel_path)
        for top_stmt in tree.body:
            if isinstance(top_stmt, ast.Import):
                for alias in top_stmt.names:
                    assert alias.name.split(".", 1)[0] not in forbidden_top_level_geo
            elif isinstance(top_stmt, ast.ImportFrom) and top_stmt.module:
                assert top_stmt.module.split(".", 1)[0] not in forbidden_top_level_geo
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


@pytest.mark.security
@pytest.mark.requirement("CC-15")
def test_soilgrids_and_chirps_never_leak_url_secrets_in_logs_errors_or_cache(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Sensitive query tokens on custom SoilGrids/CHIRPS URLs never leak in logs, errors, provenance, or SQLite."""
    secret = "SUPER_SECRET_T4_TOKEN_54321"
    loc = Location(lat=9.3372, lon=2.6303, name="Parakou")
    settings = Settings(
        cache_dir=tmp_path,
        cache_db_path=tmp_path / "t4_sec.db",
        http_max_retries=0,
    )
    clock = lambda: datetime(2026, 6, 10, 12, 0, tzinfo=UTC)  # noqa: E731

    class _StatusTransport:
        def __init__(self, status: int, body: bytes, ctype: str) -> None:
            self._status = status
            self._body = body
            self._ctype = ctype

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
            return HttpResponse(
                status_code=self._status,
                url=url,
                headers={"Content-Type": self._ctype},
                content=self._body,
                content_type=self._ctype,
            )

    sg_secret_url = (
        f"https://rest.isric.org/soilgrids/v2.0/classification/query?token={secret}"
    )
    with caplog.at_level(logging.DEBUG, logger="kadi"):
        with (
            HttpClient(
                settings,
                transport=_StatusTransport(401, b"{}", "application/json"),
            ) as err_client,
            CacheStore(tmp_path / "sg_err.db", clock=clock) as err_cache,
        ):
            sg_err = SoilGridsProvider(
                http_client=err_client,
                cache=err_cache,
                settings=settings,
                clock=clock,
                classification_url=sg_secret_url,
            )
            with pytest.raises(SourceUnavailableError) as exc_sg:
                sg_err.fetch_soil_class(loc)
            assert secret not in str(exc_sg.value)

        with (
            HttpClient(
                settings,
                transport=_StatusTransport(
                    200, b'{"wrb_class_name":"Lixisols"}', "application/json"
                ),
            ) as ok_client,
            CacheStore(tmp_path / "sg_ok.db", clock=clock) as ok_cache,
        ):
            sg_ok = SoilGridsProvider(
                http_client=ok_client,
                cache=ok_cache,
                settings=settings,
                clock=clock,
                classification_url=sg_secret_url,
            )
            soil, prov = sg_ok.fetch_soil_class(loc)
            assert soil == "ferruginous"
            assert secret not in repr(prov)

        chirps_secret_url = f"https://data.chc.ucsb.edu/products/CHIRPS/v3.0/daily/final/rnl?apikey={secret}"
        with (
            HttpClient(
                settings,
                transport=_StatusTransport(403, b"forbidden", "text/plain"),
            ) as ch_client,
            CacheStore(tmp_path / "ch_err.db", clock=clock) as ch_cache,
        ):
            ch_err = ChirpsProvider(
                http_client=ch_client,
                cache=ch_cache,
                settings=settings,
                clock=clock,
                base_url=chirps_secret_url,
            )
            # Only invoke HTTP if rasterio is installed in this environment.
            try:
                import rasterio  # noqa: F401
            except ImportError:
                pass
            else:
                with pytest.raises(SourceUnavailableError) as exc_ch:
                    ch_err.fetch_history(loc, start="2025-06-01", end="2025-06-01")
                assert secret not in str(exc_ch.value)

    assert secret not in caplog.text
    assert secret.encode("utf-8") not in (tmp_path / "sg_ok.db").read_bytes()
