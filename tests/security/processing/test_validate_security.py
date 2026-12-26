"""Security and architectural isolation tests for ``kadi.processing.validate``."""

from __future__ import annotations

import ast
import copy
import logging
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from kadi.errors import ValidationError
from kadi.processing import (
    check_coordinates,
    check_ranges,
    check_reference,
    check_schema,
    check_unique,
    score,
    validate,
)

_REPO_ROOT = Path(__file__).resolve().parents[3]
_VALIDATE_FILE = _REPO_ROOT / "kadi" / "processing" / "validate.py"


@pytest.mark.security
@pytest.mark.requirement("CC-07")
def test_importing_kadi_processing_validate_has_zero_side_effects_or_forbidden_imports() -> (
    None
):
    """Subprocess import loads zero I/O, transport, config, cache, or domain modules."""
    script = (
        "import os, sys\n"
        "orig_env = dict(os.environ)\n"
        "import kadi.processing\n"
        "import kadi.processing.validate\n"
        "forbidden = [\n"
        "    'kadi.io', 'kadi.kidas', 'kadi.cache', 'kadi.config', 'kadi._http',\n"
        "    'kadi._types', 'kadi._sources', 'kadi._legacy', 'kadi.weather', 'kadi.market',\n"
        "    'requests', 'xarray', 'netCDF4', 'xlrd', 'shapely', 'scipy', 'sklearn',\n"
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
def test_validate_ast_forbids_clean_import_unsafe_calls_and_disallowed_modules() -> (
    None
):
    """AST scan confirms validate.py never imports clean or forbidden modules or uses eval/exec."""
    forbidden_modules = {
        "pickle",
        "marshal",
        "requests",
        "subprocess",
        "kadi.processing.clean",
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
    }
    tree = ast.parse(_VALIDATE_FILE.read_text(encoding="utf-8"))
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
def test_validate_logs_reports_and_errors_never_leak_row_values(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Sensitive cell contents never appear in DEBUG logs, CheckResult, ValidationReport, or errors."""
    sentinel = "-".join(("private", "coop", "payload", "999"))
    df = pd.DataFrame(
        {
            "owner": [sentinel, sentinel, "public"],
            "price": [100.0, -50.0, 200.0],
            "lat": [6.37, 2.43, 99.0],
            "lon": [2.43, 6.37, 2.0],
        }
    )

    with caplog.at_level(logging.DEBUG, logger="kadi"):
        ok, report = validate(
            df,
            schema={"owner": "int", "price": "float"},
            ranges={"price": (0.0, 500.0)},
            coordinates=("lat", "lon"),
            unique_subset=["owner"],
            references={"owner": {"public"}},
        )
        assert ok is False
        assert sentinel not in str(report)
        assert sentinel not in str(report.to_dict())

        with pytest.raises(ValidationError) as exc_ranges:
            check_ranges(df, {"owner": (0.0, 10.0)})
        assert sentinel not in str(exc_ranges.value)

        with pytest.raises(ValidationError) as exc_coords:
            check_coordinates(df, lat_col="owner", lon_col="lon")
        assert sentinel not in str(exc_coords.value)

        bad_unique_df = pd.DataFrame({"meta": [[sentinel], [sentinel]]})
        with pytest.raises(ValidationError) as exc_unique:
            check_unique(bad_unique_df, subset=["meta"])
        assert sentinel not in str(exc_unique.value)

    for record in caplog.records:
        assert sentinel not in record.getMessage()


@pytest.mark.security
@pytest.mark.requirement("CC-03")
def test_validate_never_mutates_nested_python_objects_in_object_columns() -> None:
    """Validation functions leave nested mutable Python objects untouched."""
    nested_list = ["maize", "grade-a"]
    nested_dict = {"origin": "Parakou"}
    nested_tuple = (["nested"],)
    df = pd.DataFrame(
        {
            "meta": pd.Series([nested_list, nested_dict, nested_tuple], dtype="object"),
            "price": [100.0, 200.0, 300.0],
        }
    )
    expected_meta = copy.deepcopy(df["meta"].tolist())

    _ = check_schema(df, {"meta": "str", "price": "float"})
    _ = check_reference(df, column="meta", allowed_values=[["maize", "grade-a"]])
    _ = score(df)
    _ = validate(
        df,
        schema={"meta": "str", "price": "float"},
        ranges={"price": (0.0, 500.0)},
        references={"meta": [["maize", "grade-a"]]},
    )

    assert df["meta"].tolist() == expected_meta
    assert df["meta"].iloc[0] is nested_list
    assert df["meta"].iloc[1] is nested_dict
    assert df["meta"].iloc[2] is nested_tuple
