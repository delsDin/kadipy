"""Security and architectural isolation tests for ``kadi.processing.normalize``."""

from __future__ import annotations

import ast
import logging
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from kadi.errors import ValidationError
from kadi.processing import snake_case_columns, to_crop_code, to_market

_REPO_ROOT = Path(__file__).resolve().parents[3]
_NORMALIZE_FILE = _REPO_ROOT / "kadi" / "processing" / "normalize.py"


@pytest.mark.security
@pytest.mark.requirement("CC-07")
def test_importing_kadi_processing_normalize_is_lazy_for_shapely_and_isolated() -> None:
    """Subprocess import loads zero shapely, I/O, transport, config, cache, or domain modules."""
    script = (
        "import os, sys\n"
        "orig_env = dict(os.environ)\n"
        "import kadi.processing\n"
        "import kadi.processing.normalize\n"
        "forbidden = [\n"
        "    'shapely', 'shapely.geometry', 'kadi.io', 'kadi.kidas', 'kadi.cache',\n"
        "    'kadi.config', 'kadi._http', 'kadi._types', 'kadi._sources', 'kadi._legacy',\n"
        "    'kadi.weather', 'kadi.market', 'requests', 'xarray', 'netCDF4', 'xlrd',\n"
        "    'scipy', 'sklearn',\n"
        "]\n"
        "loaded = [m for m in forbidden if m in sys.modules]\n"
        "assert not loaded, f'Unexpected eager imports: {loaded}'\n"
        "assert dict(os.environ) == orig_env\n"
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
def test_normalize_ast_forbids_eager_shapely_unsafe_calls_and_disallowed_modules() -> (
    None
):
    """AST scan confirms zero forbidden imports, zero top-level shapely, and zero eval/exec/open."""
    forbidden_modules = {
        "pickle",
        "marshal",
        "requests",
        "subprocess",
        "kadi.io",
        "kadi.kidas",
        "kadi.cache",
        "kadi.config",
        "kadi._http",
        "kadi._types",
        "kadi._sources",
        "kadi._legacy",
        "kadi.weather",
        "kadi.market",
        "kadi.exceptions",
        "kadi.processing.clean",
        "kadi.processing.validate",
    }
    tree = ast.parse(_NORMALIZE_FILE.read_text(encoding="utf-8"))

    # Top-level statements must never import shapely eagerly
    for stmt in tree.body:
        if isinstance(stmt, ast.Import):
            for alias in stmt.names:
                assert not alias.name.startswith("shapely")
        elif isinstance(stmt, ast.ImportFrom) and stmt.module:
            assert not stmt.module.startswith("shapely")

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name not in forbidden_modules
                assert alias.name.split(".")[0] not in {
                    "pickle",
                    "marshal",
                    "requests",
                    "subprocess",
                }
        elif isinstance(node, ast.ImportFrom) and node.module:
            assert node.module not in forbidden_modules
            assert node.module.split(".")[0] not in {
                "pickle",
                "marshal",
                "requests",
                "subprocess",
            }
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in {"eval", "exec", "open"}
        elif isinstance(node, ast.FunctionDef):
            assert node.name != "__getattr__"


@pytest.mark.security
@pytest.mark.requirement("CC-15")
def test_normalize_logs_and_errors_never_leak_sensitive_cell_values(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Sensitive cell contents never appear in WARNING/DEBUG logs or ValidationError messages."""
    sentinel = "-".join(("private", "trader", "entry", "777"))
    df = pd.DataFrame({"crop": [sentinel], "market": [sentinel]})

    with caplog.at_level(logging.DEBUG, logger="kadi"):
        with pytest.raises(ValidationError) as exc_crop:
            to_crop_code(df, column="crop", mapping={"maize": "0112"})
        assert sentinel not in str(exc_crop.value)

        _ = to_market(
            df,
            column="market",
            reference={"cotonou": {"name": "Cotonou", "lat": 6.37, "lon": 2.43}},
        )

    for record in caplog.records:
        assert sentinel not in record.getMessage()


@pytest.mark.security
@pytest.mark.requirement("CC-03")
def test_normalize_isolates_nested_mutable_objects_from_caller_dataframe() -> None:
    """Mutating nested objects in the returned DataFrame never mutates caller's DataFrame."""
    df = pd.DataFrame(
        {
            "Nom": ["Maïs"],
            "Meta": pd.Series([(["tag-a"], {"k": "v"})], dtype="object"),
        }
    )

    out = snake_case_columns(df)
    out.loc[0, "meta"][0].append("mutated")
    out.loc[0, "meta"][1]["k"] = "changed"

    assert df.loc[0, "Meta"] == (["tag-a"], {"k": "v"})
