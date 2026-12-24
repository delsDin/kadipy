"""Unit tests for incremental CI quality scope detection.

Covers the 12 validation scenarios from
``docs/process/phase-1/05-ci-incremental-quality.md`` (Section 16).
"""

from __future__ import annotations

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
    """Scenario 4: PR modifying a shared module also triggers consumers."""
    reg = _registry_with_statuses(
        **{"kadi.market": "quality_validated", "kadi.weather": "quality_validated"}
    )
    changes = [FileChange(status="M", path="kadi/_sources/open_meteo.py")]

    result = compute_scope(changes, reg)

    assert result.detected_modules == ("kadi._sources",)
    assert result.impacted_modules == ("kadi._sources", "kadi.market", "kadi.weather")
    assert "kadi/market" in result.ruff_targets
    assert "kadi/market" in result.mypy_targets
    assert "kadi/weather" in result.mypy_targets
    assert "tests/weather" in result.test_targets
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
    """Scenario 7: Rename across modules and deletion detect old and new scope."""
    reg = _registry_with_statuses(**{"kadi.io": "in_progress"})
    diff_output = (
        "R100\tkadi/kidas/cache.py\tkadi/io/new_cache.py\nD\tkadi/market/obsolete.py\n"
    )
    changes = parse_git_name_status(diff_output)

    existing = {
        "kadi/kidas",
        "kadi/io",
        "kadi/market",
        "tests/unit/io",
        "tests/property/io",
        "tests/security/io",
        "tests/test_kidas",
        "tests/test_market",
    }
    result = compute_scope(changes, reg, path_exists=lambda p: p in existing)

    assert result.detected_modules == ("kadi.io", "kadi.kidas", "kadi.market")
    assert result.ruff_targets == ("kadi/io",)
    assert result.mypy_targets == ("kadi/io",)
    assert result.test_targets == (
        "tests/unit/io",
        "tests/property/io",
        "tests/security/io",
        "tests/test_kidas",
        "tests/test_market",
    )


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
