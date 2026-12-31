"""Security and architectural isolation tests for T8 facade, report, and simulation.

Covers ``CC-01``, ``CC-07``, ``FR-WE-70``, ``FR-WE-73``, ``ADR-0004``,
``ADR-0010``, and ``CR-0006`` (``DC-WE-04``, ``QU-4-B``, ``5A``).
"""

from __future__ import annotations

import ast
import os
import subprocess
import sys
from pathlib import Path

import pytest

from kadi._http import HttpClient, HttpResponse
from kadi.config import Settings
from kadi.errors import SourceUnavailableError
from kadi.weather import Weather

_REPO_ROOT = Path(__file__).resolve().parents[3]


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
        timeout=25,
        check=False,
    )


def _collect_imports(file_path: Path) -> set[str]:
    """Extract all imported module names from a Python source file via AST."""
    tree = ast.parse(file_path.read_text(encoding="utf-8"), filename=str(file_path))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            imported.add(node.module)
    return imported


@pytest.mark.security
@pytest.mark.requirement("CC-07")
@pytest.mark.requirement("FR-WE-73")
@pytest.mark.requirement("ADR-0004")
def test_t8_modules_contain_zero_legacy_market_or_unsafe_imports() -> None:
    """session.py, report.py, and simulation.py have zero legacy, market, or unsafe imports."""
    forbidden_common = (
        "kadi._legacy",
        "kadi._sources",
        "kadi._utils",
        "kadi.exceptions",
        "kadi.market",
        "kadi.weather.data",
        "kadi.weather.phenology",
        "kadi.weather.hydrology",
        "kadi.weather.risk",
        "pickle",
        "requests",
        "urllib.request",
    )
    for rel in (
        "kadi/weather/session.py",
        "kadi/weather/report.py",
        "kadi/weather/simulation.py",
    ):
        imports = _collect_imports(_REPO_ROOT / rel)
        for prefix in forbidden_common:
            bad = [m for m in imports if m == prefix or m.startswith(f"{prefix}.")]
            assert not bad, f"Forbidden import(s) {bad} in {rel}"

    # simulation.py must never import HTTP or cache layers.
    sim_imports = _collect_imports(_REPO_ROOT / "kadi/weather/simulation.py")
    for prefix in ("kadi._http", "kadi.cache", "sqlite3", "socket"):
        bad = [m for m in sim_imports if m == prefix or m.startswith(f"{prefix}.")]
        assert not bad, f"Forbidden network/cache import {bad} in simulation.py"

    # Production session.py and __init__.py must never import kadi.weather.simulation.
    for rel in ("kadi/weather/session.py", "kadi/weather/__init__.py"):
        imports = _collect_imports(_REPO_ROOT / rel)
        assert not any(
            m == "kadi.weather.simulation" or m.startswith("kadi.weather.simulation.")
            for m in imports
        ), f"Production module {rel} must not import kadi.weather.simulation"


@pytest.mark.security
@pytest.mark.requirement("CC-07")
@pytest.mark.requirement("FR-WE-70")
@pytest.mark.requirement("ADR-0010")
def test_cold_import_all_t8_modules_triggers_zero_io_scipy_kadi_io_or_geo(
    tmp_path: Path,
) -> None:
    """Cold importing kadi.weather + session/report/simulation performs zero I/O or eager heavy loads."""
    script = """
import os
import pathlib
import socket
import sqlite3
import sys

def _forbid(label):
    def _blocked(*args, **kwargs):
        raise AssertionError(f"Forbidden call at import: {label}")
    return _blocked

sqlite3.connect = _forbid("sqlite3.connect")
socket.create_connection = _forbid("socket.create_connection")
os.makedirs = _forbid("os.makedirs")
pathlib.Path.mkdir = _forbid("Path.mkdir")

import kadi.weather
import kadi.weather.report
import kadi.weather.session
import kadi.weather.simulation

forbidden_loaded = [
    m for m in (
        "kadi._legacy",
        "kadi._sources",
        "kadi.market",
        "kadi.io",
        "scipy",
        "shapely",
        "xarray",
        "netCDF4",
        "rasterio",
        "rioxarray",
    )
    if m in sys.modules
]
assert not forbidden_loaded, f"Unexpected modules eagerly loaded: {forbidden_loaded}"
assert "simulated_weather" not in kadi.weather.__all__
assert "SyntheticWeatherProvider" not in kadi.weather.__all__
print("T8_IMPORT_CLEAN")
"""
    proc = _run_isolated(script, home_dir=tmp_path)
    assert proc.returncode == 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"
    assert "T8_IMPORT_CLEAN" in proc.stdout
    assert not (tmp_path / ".kadi").exists()


@pytest.mark.security
@pytest.mark.requirement("FR-WE-73")
@pytest.mark.requirement("CC-01")
@pytest.mark.requirement("ADR-0010")
@pytest.mark.use_case("UC-8")
def test_simulated_weather_runs_with_network_cache_and_geo_hard_blocked(
    tmp_path: Path,
) -> None:
    """UC-8: simulated_weather executes full workflow with socket, SQLite, HttpClient, CacheStore, and geo blocked."""
    script = f"""
import socket
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

BLOCKED_GEO = frozenset({{"shapely", "xarray", "netCDF4", "rasterio", "rioxarray"}})

class _BlockGeoFinder:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".", 1)[0] in BLOCKED_GEO:
            raise ModuleNotFoundError(f"Blocked geo package: {{fullname}}")
        return None

sys.meta_path.insert(0, _BlockGeoFinder())

def _forbid(name):
    def _blocked(*args, **kwargs):
        raise AssertionError(f"Forbidden call in simulation mode: {{name}}")
    return _blocked

socket.create_connection = _forbid("socket.create_connection")
sqlite3.connect = _forbid("sqlite3.connect")

import kadi._http
import kadi.cache
kadi._http.HttpClient = _forbid("HttpClient")
kadi.cache.CacheStore = _forbid("CacheStore")

from kadi.weather import export_locality_report
from kadi.weather.simulation import simulated_weather

clock = lambda: datetime(2026, 10, 15, 10, 0, tzinfo=UTC)
w = simulated_weather(9.3372, 2.6303, "Parakou", seed=42, clock=clock)
_ = w.history(start="1996-01-01", end="2025-12-31")
_ = w.onset(year=2025)
_ = w.cessation(year=2025)
_ = w.growing_degree_days("maize", start="2025-05-15", end="2025-08-15")
_ = w.drought(method="spi", window_months=3)
_ = w.rain_probability(days=5)
_ = w.water_balance(crop="maize", start="2025-05-15", end="2025-06-15")
rep = w.locality_report(
    crops=("maize",),
    sowing_date="2025-05-15",
    reference_date="2025-09-15",
    forecast_days=5,
)
out_dir = Path({str(tmp_path)!r})
out_json = export_locality_report(rep, out_dir / "sim.json")
out_csv = export_locality_report(rep, out_dir / "sim.csv")
assert out_json.exists() and out_csv.exists()
assert rep.simulated is True
print("SIM_ISOLATION_OK")
"""
    proc = _run_isolated(script, home_dir=tmp_path)
    assert proc.returncode == 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"
    assert "SIM_ISOLATION_OK" in proc.stdout
    assert not (tmp_path / ".kadi").exists()


@pytest.mark.security
@pytest.mark.requirement("CC-01")
@pytest.mark.requirement("FR-WE-73")
@pytest.mark.use_case("UC-8")
def test_production_weather_never_falls_back_to_simulation_on_network_failure(
    tmp_path: Path,
) -> None:
    """UC-E8-a: Production Weather raises SourceUnavailableError and never switches to simulation."""

    class _FailingTransport:
        def send(
            self,
            method: str,
            url: str,
            *,
            params: object = None,
            headers: object = None,
            json_body: object = None,
            timeout_s: float = 30.0,
            allow_redirects: bool = False,
        ) -> HttpResponse:
            raise SourceUnavailableError("Network unreachable", source="open-meteo")

    settings = Settings(
        cache_dir=tmp_path,
        cache_db_path=tmp_path / "prod.db",
        http_max_retries=0,
    )
    client = HttpClient(settings, transport=_FailingTransport())
    weather = Weather(
        lat=9.3372,
        lon=2.6303,
        name="Parakou",
        settings=settings,
        http_client=client,
    )
    try:
        with pytest.raises(SourceUnavailableError):
            weather.forecast(days=3)
        with pytest.raises(SourceUnavailableError):
            weather.history(start="2025-05-01", end="2025-05-05")
        with pytest.raises(SourceUnavailableError):
            weather.onset(year=2025)
    finally:
        client.close()
        if weather.cache is not None:
            weather.cache.close()


@pytest.mark.security
@pytest.mark.requirement("ADR-0004")
@pytest.mark.requirement("CC-07")
def test_retired_legacy_weather_modules_and_shims_are_removed() -> None:
    """Retired legacy weather submodules and shims cannot be imported or resolved."""
    import importlib
    import importlib.util

    import kadi.weather

    retired_modules = (
        "kadi.weather.data",
        "kadi.weather.phenology",
        "kadi.weather.hydrology",
        "kadi.weather.risk",
    )
    for mod_name in retired_modules:
        assert importlib.util.find_spec(mod_name) is None, (
            f"Retired module {mod_name} must not exist on sys.path"
        )
        with pytest.raises(ModuleNotFoundError):
            importlib.import_module(mod_name)

    retired_attrs = (
        "WeatherLoader",
        "WeatherData",
        "Phenology",
        "Hydrology",
        "Risk",
        "RiskIndicators",
        "WeatherSession",
    )
    for attr in retired_attrs:
        assert not hasattr(kadi.weather, attr)
        with pytest.raises(AttributeError):
            getattr(kadi.weather, attr)

    assert not hasattr(kadi.weather, "__getattr__")
