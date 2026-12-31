"""Unit tests for incremental CI quality scope detection.

Covers the 12 validation scenarios from
``docs/process/phase-1/05-ci-incremental-quality.md`` (Section 16).
"""

from __future__ import annotations

import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from scripts.ci_detect_quality_scope import (
    DEFAULT_REGISTRY_PATH,
    FileChange,
    Registry,
    ScopeDetectionError,
    compute_scope,
    get_git_changes,
    load_registry,
    parse_git_name_status,
    run_mypy_for_files,
    write_github_outputs,
)


def _registry_with_statuses(**overrides: str) -> Registry:
    """Load the real registry and override specific module statuses."""
    reg = load_registry(DEFAULT_REGISTRY_PATH)
    updated = dict(reg.modules)
    for key, status in overrides.items():
        updated[key] = replace(updated[key], status=status)
    return replace(reg, modules=updated)


def test_real_registry_loads_and_covers_all_kadi_python_files() -> None:
    """Every Python file in kadi/ must map to a registered module."""
    reg = load_registry(DEFAULT_REGISTRY_PATH)
    kadi_files = sorted(Path("kadi").rglob("*.py"))
    assert kadi_files, "Expected Python files under kadi/"

    changes = [FileChange(status="M", path=str(p)) for p in kadi_files]
    result = compute_scope(changes, reg)
    assert len(result.detected_modules) == len(reg.modules)


def test_scenario_01_single_migrated_module() -> None:
    """Scenario 1: PR modifying one file of a single migrated module."""
    reg = _registry_with_statuses(**{"kadi.io": "quality_validated"})
    changes = [FileChange(status="M", path="kadi/io/__init__.py")]

    result = compute_scope(changes, reg)

    assert result.detected_modules == ("kadi.io",)
    assert result.run_ruff is True
    assert result.ruff_targets == ("kadi/io",)
    assert result.run_mypy is True
    assert result.mypy_modules == ("kadi.io",)
    assert result.mypy_targets == ("kadi/io",)
    assert result.run_tests is True
    assert result.test_targets == (
        "tests/unit/io",
        "tests/property/io",
        "tests/security/io",
    )
    assert result.run_config_validation is False


def test_scenario_02_single_unmigrated_module() -> None:
    """Scenario 2: PR modifying a single not_started module runs tests without legacy lint/mypy block."""
    reg = load_registry(DEFAULT_REGISTRY_PATH)
    changes = [FileChange(status="M", path="kadi/market/pricing.py")]

    result = compute_scope(changes, reg)

    assert result.detected_modules == ("kadi.market",)
    assert result.run_ruff is False
    assert result.ruff_targets == ()
    assert result.run_mypy is False
    assert result.mypy_modules == ()
    assert result.run_tests is True
    assert result.test_targets == ("tests/test_market",)


def test_scenario_03_two_migrated_modules() -> None:
    """Scenario 3: PR modifying two migrated modules runs both."""
    reg = _registry_with_statuses(
        **{"kadi.io": "quality_validated", "kadi.market": "in_progress"}
    )
    changes = [
        FileChange(status="M", path="kadi/io/__init__.py"),
        FileChange(status="M", path="kadi/market/pricing.py"),
    ]

    result = compute_scope(changes, reg)

    assert result.detected_modules == ("kadi.io", "kadi.market")
    assert result.ruff_targets == ("kadi/io", "kadi/market")
    assert result.mypy_modules == ("kadi.io", "kadi.market")
    assert result.mypy_targets == ("kadi/io", "kadi/market")
    assert result.test_targets == (
        "tests/unit/io",
        "tests/property/io",
        "tests/security/io",
        "tests/test_market",
    )


def test_scenario_04_module_and_shared_module() -> None:
    """Scenario 4: PR modifying a shared module also triggers active consumers."""
    reg = _registry_with_statuses(
        **{"kadi.market": "quality_validated", "kadi.weather": "quality_validated"}
    )
    changes = [FileChange(status="M", path="kadi/_sources/open_meteo.py")]

    result = compute_scope(changes, reg)

    assert result.detected_modules == ("kadi._sources",)
    assert result.impacted_modules == ("kadi._sources", "kadi.market")
    assert "kadi/market" in result.ruff_targets
    assert "kadi/market" in result.mypy_targets
    assert "kadi/weather" not in result.mypy_targets
    assert "tests/test_sources" in result.test_targets
    assert "tests/test_market" in result.test_targets


def test_scenario_05_tests_only_change() -> None:
    """Scenario 5: PR modifying only v2 test files runs ruff and pytest."""
    reg = load_registry(DEFAULT_REGISTRY_PATH)
    changes = [FileChange(status="M", path="tests/unit/test_errors.py")]

    result = compute_scope(changes, reg)

    assert result.detected_modules == ()
    assert result.run_ruff is True
    assert result.ruff_targets == ("tests/unit/test_errors.py",)
    assert result.run_mypy is False
    assert result.run_tests is True
    assert result.test_targets == ("tests/unit/test_errors.py",)


def test_scenario_06_pyproject_and_config_change() -> None:
    """Scenario 6: PR modifying pyproject.toml triggers config & broad checks."""
    reg = _registry_with_statuses(**{"kadi.io": "quality_validated"})
    changes = [FileChange(status="M", path="pyproject.toml")]

    result = compute_scope(changes, reg)

    assert result.config_changed is True
    assert result.run_config_validation is True
    assert result.run_ruff is True
    assert "kadi/io" in result.ruff_targets
    assert "kadi/errors.py" in result.ruff_targets
    assert result.run_mypy is True
    assert "kadi/io" in result.mypy_targets
    assert "kadi/errors.py" in result.mypy_targets
    assert result.run_tests is True
    assert result.test_targets == ("tests",)


def test_scenario_07_rename_and_deletion() -> None:
    """Scenario 7: Rename from retired path and deletion detect replacement and active scope."""
    reg = _registry_with_statuses(**{"kadi.io": "in_progress"})
    diff_output = (
        "R100\tkadi/kidas/cache.py\tkadi/io/new_cache.py\nD\tkadi/market/obsolete.py\n"
    )
    changes = parse_git_name_status(diff_output)

    existing = {
        "kadi/errors.py",
        "kadi/config.py",
        "kadi/cache.py",
        "kadi/_http.py",
        "kadi/_types.py",
        "kadi/io",
        "kadi/processing",
        "kadi/market",
        "tests/unit/io",
        "tests/property/io",
        "tests/security/io",
        "tests/unit/processing",
        "tests/security",
        "tests/integration/io_processing",
        "tests/test_root_api.py",
        "tests/test_market",
    }
    result = compute_scope(changes, reg, path_exists=lambda p: p in existing)

    assert result.detected_modules == ("kadi.io", "kadi.market")
    assert "kadi.processing" in result.impacted_modules
    assert "kadi.core" in result.impacted_modules
    assert "kadi/io" in result.ruff_targets
    assert "kadi/processing" in result.ruff_targets
    assert "kadi/io" in result.mypy_targets
    assert "kadi/processing" in result.mypy_targets
    assert "tests/unit/io" in result.test_targets
    assert "tests/unit/processing" in result.test_targets
    assert "tests/security" in result.test_targets
    assert "tests/integration/io_processing" in result.test_targets
    assert "tests/test_root_api.py" in result.test_targets
    assert "tests/test_market" in result.test_targets


def test_retired_path_deletion_triggers_v2_replacement_checks() -> None:
    """Deleting files under retired kadi/kidas triggers v2 io, processing, security, and root tests."""
    reg = load_registry(DEFAULT_REGISTRY_PATH)
    changes = [
        FileChange(status="D", path="kadi/kidas/cache.py"),
        FileChange(status="D", path="kadi/kidas/pipeline.py"),
    ]
    result = compute_scope(changes, reg)

    assert result.detected_modules == ()
    assert set(result.impacted_modules) == {
        "kadi.core",
        "kadi.io",
        "kadi.processing",
        "kadi.root",
    }
    assert result.run_ruff is True
    assert result.run_mypy is True
    assert result.run_tests is True
    assert "tests/unit/io" in result.test_targets
    assert "tests/unit/processing" in result.test_targets
    assert "tests/security" in result.test_targets
    assert "tests/integration/io_processing" in result.test_targets
    assert "tests/test_root_api.py" in result.test_targets


def test_retired_path_reintroduction_or_modification_is_rejected() -> None:
    """Adding, modifying, or renaming into a retired path raises ScopeDetectionError."""
    reg = load_registry(DEFAULT_REGISTRY_PATH)
    for bad_change in (
        FileChange(status="A", path="kadi/kidas/reborn.py"),
        FileChange(status="M", path="kadi/kidas/cache.py"),
        FileChange(status="R", old_path="kadi/io/csv.py", path="kadi/kidas/csv.py"),
    ):
        with pytest.raises(
            ScopeDetectionError,
            match="Forbidden reintroduction or modification of retired legacy path",
        ):
            compute_scope([bad_change], reg)


def test_scenario_transversal_kadi_init_change() -> None:
    """Modifying kadi/__init__.py triggers transversal checks and full tests."""
    reg = _registry_with_statuses(**{"kadi.io": "quality_validated"})
    changes = [FileChange(status="M", path="kadi/__init__.py")]

    result = compute_scope(changes, reg)

    assert result.transversal_changed is True
    assert result.run_tests is True
    assert result.test_targets == ("tests",)
    assert "kadi/io" in result.mypy_targets


def test_scenario_11_no_python_changes() -> None:
    """Scenario 11: PR with documentation-only changes skips targeted jobs."""
    reg = load_registry(DEFAULT_REGISTRY_PATH)
    changes = [FileChange(status="M", path="README.md")]

    result = compute_scope(changes, reg)

    assert result.detected_modules == ()
    assert result.run_ruff is False
    assert result.run_mypy is False
    assert result.run_tests is False
    assert result.run_config_validation is False


def test_scenario_12_unregistered_module_raises_explicit_error() -> None:
    """Scenario 12a: Unregistered kadi/ file fails explicitly instead of skipping."""
    reg = load_registry(DEFAULT_REGISTRY_PATH)
    changes = [FileChange(status="A", path="kadi/unregistered_pkg/demo.py")]

    with pytest.raises(ScopeDetectionError, match="Unregistered production file"):
        compute_scope(changes, reg)


def test_processing_module_and_plural_integration_test_prefixes_are_detected() -> None:
    """Verify kadi.processing and both singular/plural integration test paths trigger checks."""
    reg = load_registry(DEFAULT_REGISTRY_PATH)
    existing = {
        "kadi/processing",
        "tests/unit/processing",
        "tests/property/processing",
        "tests/security/processing",
        "tests/integration/test_sample.py",
        "tests/integrations/io_processing/test_uc1.py",
    }
    changes = [
        FileChange(status="A", path="kadi/processing/clean.py"),
        FileChange(status="A", path="tests/integration/test_sample.py"),
        FileChange(status="A", path="tests/integrations/io_processing/test_uc1.py"),
    ]

    result = compute_scope(changes, reg, path_exists=lambda p: p in existing)

    assert result.detected_modules == ("kadi.processing",)
    assert result.run_ruff is True
    assert "kadi/processing" in result.ruff_targets
    assert "tests/integration/test_sample.py" in result.ruff_targets
    assert "tests/integrations/io_processing/test_uc1.py" in result.ruff_targets
    assert result.run_mypy is True
    assert result.mypy_targets == ("kadi/processing",)
    assert "tests/unit/processing" in result.test_targets
    assert "tests/property/processing" in result.test_targets
    assert "tests/security/processing" in result.test_targets


def test_scenario_12_invalid_git_refs_raise_explicit_error() -> None:
    """Scenario 12b: Invalid git refs fail explicitly."""
    with pytest.raises(ScopeDetectionError, match="Unable to compute git diff"):
        get_git_changes("nonexistent_ref_aaa", "nonexistent_ref_bbb")


def test_write_github_outputs_format(tmp_path: Path) -> None:
    """Verify GITHUB_OUTPUT key=value formatting."""
    reg = _registry_with_statuses(**{"kadi.io": "quality_validated"})
    result = compute_scope([FileChange(status="M", path="kadi/io/__init__.py")], reg)
    out_file = tmp_path / "github_output.txt"

    write_github_outputs(result, out_file)
    content = out_file.read_text(encoding="utf-8")

    assert 'detected_modules=["kadi.io"]' in content
    assert "ruff_targets=kadi/io" in content
    assert "mypy_targets=kadi/io" in content
    assert "run_ruff=true" in content
    assert "run_mypy=true" in content
    assert "run_tests=true" in content


def test_run_mypy_for_files_skips_unmigrated_module() -> None:
    """Pre-commit mypy hook returns 0 without blocking on not_started modules."""
    rc = run_mypy_for_files(["kadi/market/pricing.py"], DEFAULT_REGISTRY_PATH)
    assert rc == 0


def test_run_mypy_for_files_checks_scope_script() -> None:
    """Pre-commit mypy hook strictly checks scripts/ci_detect_quality_scope.py."""
    rc = run_mypy_for_files(
        ["scripts/ci_detect_quality_scope.py"], DEFAULT_REGISTRY_PATH
    )
    assert rc == 0


def test_quality_validated_weather_package_enforces_mypy_ruff_and_retired_paths() -> (
    None
):
    """Promoted quality_validated kadi.weather triggers package-wide mypy/ruff and blocks retired files."""
    reg = load_registry(DEFAULT_REGISTRY_PATH)
    assert reg.modules["kadi.weather"].status == "quality_validated"

    changes = [
        FileChange(status="A", path="kadi/weather/series.py"),
        FileChange(status="M", path="kadi/weather/providers.py"),
    ]
    result = compute_scope(changes, reg)

    assert result.detected_modules == ("kadi.weather",)
    assert result.run_mypy is True
    assert result.run_ruff is True
    assert "kadi/weather" in result.mypy_targets
    assert "kadi.weather" in result.mypy_modules
    assert "kadi/weather" in result.ruff_targets

    # Retired legacy weather files are blocked from modification or reintroduction,
    # while deleting them routes to v2 weather replacement tests.
    for retired_weather in (
        "kadi/weather/data.py",
        "kadi/weather/phenology.py",
        "kadi/weather/hydrology.py",
        "kadi/weather/risk.py",
    ):
        with pytest.raises(ScopeDetectionError, match="retired legacy path"):
            compute_scope([FileChange(status="M", path=retired_weather)], reg)
        deleted_result = compute_scope(
            [FileChange(status="D", path=retired_weather)], reg
        )
        assert "kadi.weather" in deleted_result.impacted_modules
        assert "tests/unit/weather" in deleted_result.test_targets
        assert retired_weather not in deleted_result.mypy_targets

    # Config changes (such as pyproject.toml) include quality_validated kadi/weather.
    cfg_result = compute_scope([FileChange(status="M", path="pyproject.toml")], reg)
    assert "kadi/weather" in cfg_result.mypy_targets
    assert "kadi/weather" in cfg_result.ruff_targets

    # Shared kadi.core consumer changes also trigger kadi/weather without retired paths.
    core_result = compute_scope([FileChange(status="M", path="kadi/errors.py")], reg)
    assert "kadi.weather" in core_result.impacted_modules
    assert "kadi/weather" in core_result.mypy_targets
    assert "kadi/weather/data.py" not in core_result.mypy_targets


def test_incremental_strict_submodules_inside_not_started_package(
    tmp_path: Path,
) -> None:
    """Explicit strict submodules inside a not_started package trigger targeted mypy and ruff."""
    reg = load_registry(DEFAULT_REGISTRY_PATH)
    assert reg.modules["kadi.market"].status == "not_started"

    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        '[[tool.mypy.overrides]]\nmodule = ["kadi.market.pricing"]\nstrict = true\n',
        encoding="utf-8",
    )

    result = compute_scope(
        [FileChange(status="M", path="kadi/market/pricing.py")],
        reg,
        pyproject_path=pyproject,
    )
    assert result.detected_modules == ("kadi.market",)
    assert result.run_mypy is True
    assert result.run_ruff is True
    assert result.mypy_targets == ("kadi/market/pricing.py",)
    assert result.mypy_modules == ("kadi.market.pricing",)
    assert result.ruff_targets == ("kadi/market/pricing.py",)

    # Unmigrated sibling inside the same not_started package stays non-blocking.
    sibling = compute_scope(
        [FileChange(status="M", path="kadi/market/logistics.py")],
        reg,
        pyproject_path=pyproject,
    )
    assert sibling.run_mypy is False
    assert sibling.run_ruff is False


def test_run_mypy_for_files_checks_strict_weather_submodules() -> None:
    """Pre-commit mypy hook strictly validates kadi/weather/series.py and providers.py."""
    rc = run_mypy_for_files(
        ["kadi/weather/series.py", "kadi/weather/providers.py"],
        DEFAULT_REGISTRY_PATH,
    )
    assert rc == 0


def test_mypy_strict_config_rejects_type_errors_in_weather_submodules(
    tmp_path: Path,
) -> None:
    """Repository pyproject.toml enforces strict mypy on kadi.weather.series and providers."""
    pyproject = Path("pyproject.toml").resolve()
    weather_dir = tmp_path / "kadi" / "weather"
    weather_dir.mkdir(parents=True)
    (tmp_path / "kadi" / "__init__.py").write_text("", encoding="utf-8")
    (weather_dir / "__init__.py").write_text("", encoding="utf-8")
    # Missing annotations and incompatible return type fail strictly under pyproject.toml.
    (weather_dir / "series.py").write_text(
        "def bad_series(x):\n    return x + 1\n", encoding="utf-8"
    )
    (weather_dir / "providers.py").write_text(
        "def bad_provider() -> int:\n    return 'not-an-int'\n", encoding="utf-8"
    )

    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "mypy",
            "--config-file",
            str(pyproject),
            "--cache-dir",
            str(tmp_path / ".mypy_cache"),
            "kadi/weather/series.py",
            "kadi/weather/providers.py",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode != 0
    combined = proc.stdout + proc.stderr
    assert "kadi/weather/series.py" in combined
    assert "kadi/weather/providers.py" in combined
    assert "no-untyped-def" in combined
    assert "return-value" in combined
