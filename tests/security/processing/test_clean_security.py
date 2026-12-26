"""Security and architectural isolation tests for ``kadi.processing.clean``."""

from __future__ import annotations

import ast
import logging
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from kadi.errors import ValidationError
from kadi.processing import clean, drop_outliers, impute, normalize_text

_REPO_ROOT = Path(__file__).resolve().parents[3]
_PROCESSING_DIR = _REPO_ROOT / "kadi" / "processing"


@pytest.mark.security
@pytest.mark.requirement("CC-07")
def test_importing_kadi_processing_clean_has_zero_side_effects_or_forbidden_imports() -> (
    None
):
    """Subprocess import loads zero I/O, transport, config, cache, or domain modules."""
    script = (
        "import os, sys\n"
        "orig_env = dict(os.environ)\n"
        "import kadi.processing\n"
        "import kadi.processing.clean\n"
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
def test_processing_ast_forbids_unsafe_calls_shims_and_disallowed_imports() -> None:
    """AST scan confirms zero forbidden internal imports, pickle/eval/exec, or __getattr__ shims."""
    forbidden_modules = {
        "pickle",
        "marshal",
        "requests",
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
    for py_file in sorted(_PROCESSING_DIR.glob("*.py")):
        # ADR-0003: only pipeline.py may import public kadi.io readers.
        file_forbidden = (
            forbidden_modules - {"kadi.io"}
            if py_file.name == "pipeline.py"
            else forbidden_modules
        )
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name not in file_forbidden, f"{py_file}: {alias.name}"
                    assert alias.name.split(".")[0] not in {
                        "pickle",
                        "marshal",
                        "requests",
                    }
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module not in file_forbidden, f"{py_file}: {node.module}"
                assert node.module.split(".")[0] not in {
                    "pickle",
                    "marshal",
                    "requests",
                }
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in {"eval", "exec"}, (
                    f"{py_file}: {node.func.id}"
                )
            elif isinstance(node, ast.FunctionDef):
                assert node.name != "__getattr__", (
                    f"{py_file}: legacy __getattr__ shim forbidden"
                )


@pytest.mark.security
@pytest.mark.requirement("CC-15")
def test_clean_logs_reports_and_errors_never_leak_cell_values(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Sensitive cell contents never appear in DEBUG logs, CleaningReport, or ValidationError."""
    sentinel = "-".join(("private", "farmer", "record", "000"))
    df = pd.DataFrame(
        {
            "owner": [sentinel, sentinel, "public"],
            "amount": [100.0, None, 50000.0],
        }
    )

    with caplog.at_level(logging.DEBUG, logger="kadi"):
        cleaned, report = clean(
            df,
            deduplicate=True,
            impute_strategy="median",
            outlier_method="iqr",
            text_columns=["owner"],
        )
        assert len(cleaned) >= 1
        assert sentinel not in str(report)
        assert sentinel not in str(report.to_dict())

        # Trigger ValidationError on column containing sentinel value.
        bad_df = pd.DataFrame({"mixed": [sentinel, 42]})
        with pytest.raises(ValidationError) as exc_text:
            normalize_text(bad_df, columns=["mixed"])
        assert sentinel not in str(exc_text.value)

        with pytest.raises(ValidationError) as exc_imp:
            impute(df, strategy="mean", columns=["owner"])
        assert sentinel not in str(exc_imp.value)

        with pytest.raises(ValidationError) as exc_out:
            drop_outliers(df, columns=["owner"])
        assert sentinel not in str(exc_out.value)

    for record in caplog.records:
        assert sentinel not in record.getMessage()
