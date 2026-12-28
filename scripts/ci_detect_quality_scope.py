"""Detect incremental CI quality scope from changed files in a PR or push.

This script maps git diff entries (including renames and deletions) against
the module migration registry at
``docs/audit/quality/module-migration-registry.json`` and emits structured
outputs for GitHub Actions jobs (``ruff-targeted``, ``mypy-targeted``,
``tests-targeted``, and ``quality-gate``).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tomllib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_REGISTRY_PATH = Path("docs/audit/quality/module-migration-registry.json")
DEFAULT_PYPROJECT_PATH = Path("pyproject.toml")


class ScopeDetectionError(RuntimeError):
    """Raised when the CI quality scope cannot be determined reliably."""


@dataclass(frozen=True)
class FileChange:
    """Represents a single changed path from ``git diff --name-status``."""

    status: str
    path: str
    old_path: str | None = None

    def all_paths(self) -> tuple[str, ...]:
        """Return both old and new paths for renames, otherwise the path."""
        if self.old_path is not None:
            return (self.old_path, self.path)
        return (self.path,)


@dataclass(frozen=True)
class ModuleInfo:
    """Metadata for a registered module under ``kadi/``."""

    key: str
    qualified_name: str
    paths: tuple[str, ...]
    mypy_modules: tuple[str, ...]
    internal_dependencies: tuple[str, ...]
    consumers: tuple[str, ...]
    tests: tuple[str, ...]
    transversal: bool
    shared: bool
    status: str


@dataclass(frozen=True)
class RetiredPathInfo:
    """Metadata for a retired legacy path under ``kadi/``."""

    path: str
    reason: str
    replacement_modules: tuple[str, ...]
    replacement_tests: tuple[str, ...]


@dataclass(frozen=True)
class Registry:
    """Loaded module migration registry."""

    valid_statuses: tuple[str, ...]
    mypy_enforced_statuses: tuple[str, ...]
    config_trigger_paths: tuple[str, ...]
    modules: dict[str, ModuleInfo]
    retired_paths: tuple[RetiredPathInfo, ...] = ()


@dataclass(frozen=True)
class ScopeResult:
    """Computed incremental CI execution scope."""

    detected_modules: tuple[str, ...]
    impacted_modules: tuple[str, ...]
    mypy_modules: tuple[str, ...]
    ruff_targets: tuple[str, ...]
    mypy_targets: tuple[str, ...]
    test_targets: tuple[str, ...]
    run_ruff: bool
    run_mypy: bool
    run_tests: bool
    run_config_validation: bool
    transversal_changed: bool
    config_changed: bool

    def to_dict(self) -> dict[str, Any]:
        """Serialize the scope result to a JSON-compatible dictionary."""
        return {
            "detected_modules": list(self.detected_modules),
            "impacted_modules": list(self.impacted_modules),
            "mypy_modules": list(self.mypy_modules),
            "ruff_targets": list(self.ruff_targets),
            "mypy_targets": list(self.mypy_targets),
            "test_targets": list(self.test_targets),
            "run_ruff": self.run_ruff,
            "run_mypy": self.run_mypy,
            "run_tests": self.run_tests,
            "run_config_validation": self.run_config_validation,
            "transversal_changed": self.transversal_changed,
            "config_changed": self.config_changed,
        }


def load_registry(path: Path = DEFAULT_REGISTRY_PATH) -> Registry:
    """Load and validate the module migration registry JSON file.

    Args:
        path: Path to the JSON registry file.

    Returns:
        Validated ``Registry`` instance.

    Raises:
        ScopeDetectionError: If the registry cannot be read or is invalid.
    """
    if not path.is_file():
        raise ScopeDetectionError(f"Module migration registry not found: {path}")

    try:
        raw: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ScopeDetectionError(f"Failed to parse registry {path}: {exc}") from exc

    valid_statuses = tuple(raw.get("valid_statuses", ()))
    mypy_enforced = tuple(raw.get("mypy_enforced_statuses", ()))
    config_triggers = tuple(raw.get("config_trigger_paths", ()))
    raw_modules = raw.get("modules")
    if not isinstance(raw_modules, dict) or not raw_modules:
        raise ScopeDetectionError("Registry must define a non-empty 'modules' mapping.")

    modules: dict[str, ModuleInfo] = {}
    for key, entry in raw_modules.items():
        status = str(entry.get("status", ""))
        if status not in valid_statuses:
            raise ScopeDetectionError(
                f"Module '{key}' has invalid status '{status}'. "
                f"Expected one of {valid_statuses}."
            )
        modules[key] = ModuleInfo(
            key=key,
            qualified_name=str(entry["qualified_name"]),
            paths=tuple(entry["paths"]),
            mypy_modules=tuple(entry.get("mypy_modules", ())),
            internal_dependencies=tuple(entry.get("internal_dependencies", ())),
            consumers=tuple(entry.get("consumers", ())),
            tests=tuple(entry.get("tests", ())),
            transversal=bool(entry.get("transversal", False)),
            shared=bool(entry.get("shared", False)),
            status=status,
        )

    raw_retired = raw.get("retired_paths", [])
    if not isinstance(raw_retired, list):
        raise ScopeDetectionError("Registry 'retired_paths' must be a list.")
    retired_paths: list[RetiredPathInfo] = []
    for item in raw_retired:
        if not isinstance(item, dict) or not item.get("path"):
            raise ScopeDetectionError(
                "Each entry in 'retired_paths' must define a non-empty 'path'."
            )
        retired_paths.append(
            RetiredPathInfo(
                path=str(item["path"]),
                reason=str(item.get("reason", "Retired legacy path.")),
                replacement_modules=tuple(item.get("replacement_modules", ())),
                replacement_tests=tuple(item.get("replacement_tests", ())),
            )
        )

    return Registry(
        valid_statuses=valid_statuses,
        mypy_enforced_statuses=mypy_enforced,
        config_trigger_paths=config_triggers,
        modules=modules,
        retired_paths=tuple(retired_paths),
    )


def parse_git_name_status(output: str) -> list[FileChange]:
    """Parse ``git diff --name-status -M`` output into ``FileChange`` items.

    Args:
        output: Raw stdout from ``git diff --name-status -M``.

    Returns:
        List of parsed ``FileChange`` entries.

    Raises:
        ScopeDetectionError: If a non-empty line is malformed.
    """
    changes: list[FileChange] = []
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split("\t")
        code = parts[0]
        if code.startswith(("R", "C")):
            if len(parts) != 3:
                raise ScopeDetectionError(
                    f"Malformed rename/copy git diff line: {raw_line!r}"
                )
            changes.append(FileChange(status=code[0], old_path=parts[1], path=parts[2]))
        else:
            if len(parts) != 2:
                raise ScopeDetectionError(f"Malformed git diff line: {raw_line!r}")
            changes.append(FileChange(status=code[0], path=parts[1]))
    return changes


def get_git_changes(base_ref: str, head_ref: str) -> list[FileChange]:
    """Run ``git diff --name-status -M`` between ``base_ref`` and ``head_ref``.

    Args:
        base_ref: Base commit or ref (for example PR base SHA).
        head_ref: Head commit or ref (for example PR head SHA).

    Returns:
        List of ``FileChange`` objects.

    Raises:
        ScopeDetectionError: If git fails to compute the diff.
    """
    if not base_ref or not head_ref:
        raise ScopeDetectionError("Both --base and --head refs must be non-empty.")

    cmd = ["git", "diff", "--name-status", "-M", f"{base_ref}...{head_ref}"]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        # Fallback for direct two-commit diff when merge-base is unavailable.
        fallback_cmd = ["git", "diff", "--name-status", "-M", base_ref, head_ref]
        proc = subprocess.run(fallback_cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise ScopeDetectionError(
                f"Unable to compute git diff between '{base_ref}' and '{head_ref}': "
                f"{proc.stderr.strip()}"
            )
    return parse_git_name_status(proc.stdout)


def _matches_path(candidate: str, registered: str) -> bool:
    """Return True if ``candidate`` equals or lives under ``registered``."""
    norm_cand = candidate.rstrip("/")
    norm_reg = registered.rstrip("/")
    return norm_cand == norm_reg or norm_cand.startswith(f"{norm_reg}/")


def _find_module_for_path(path: str, registry: Registry) -> ModuleInfo | None:
    """Find the registered module owning a path under ``kadi/``."""
    for module in registry.modules.values():
        if any(_matches_path(path, mod_path) for mod_path in module.paths):
            return module
    return None


def _find_retired_path(path: str, registry: Registry) -> RetiredPathInfo | None:
    """Find the retired legacy path rule matching ``path``, if any."""
    for retired in registry.retired_paths:
        if _matches_path(path, retired.path):
            return retired
    return None


def _is_removal_side(change: FileChange, changed_path: str) -> bool:
    """Return True if ``changed_path`` is being deleted or moved away."""
    if change.status == "D":
        return True
    return change.old_path is not None and changed_path == change.old_path


_V2_TEST_PREFIXES: tuple[str, ...] = (
    "tests/unit/",
    "tests/security/",
    "tests/property/",
    "tests/integration/",
    "tests/integrations/",
    "tests/system/",
)
_V2_TEST_FILES: frozenset[str] = frozenset(
    {"tests/test_ci_quality_scope.py", "tests/test_validate_commit_msg.py"}
)


def _is_v2_test_file(path: str) -> bool:
    """Return True if ``path`` belongs to the v2.0.0 strict-linted test suite."""
    return path in _V2_TEST_FILES or path.startswith(_V2_TEST_PREFIXES)


def _existing_paths(
    paths: Sequence[str], path_exists: Callable[[str], bool]
) -> list[str]:
    """Filter paths to those existing on disk while preserving order."""
    seen: set[str] = set()
    result: list[str] = []
    for item in paths:
        if item not in seen and path_exists(item):
            seen.add(item)
            result.append(item)
    return result


def _load_strict_mypy_modules(
    pyproject_path: Path = DEFAULT_PYPROJECT_PATH,
) -> tuple[str, ...]:
    """Read exact ``kadi.*`` strict-mypy module names declared in ``pyproject.toml``."""
    if not pyproject_path.is_file():
        return ()
    try:
        raw = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ScopeDetectionError(
            f"Failed to parse pyproject.toml at {pyproject_path}: {exc}"
        ) from exc

    overrides = raw.get("tool", {}).get("mypy", {}).get("overrides", [])
    if not isinstance(overrides, list):
        return ()

    strict_modules: list[str] = []
    seen: set[str] = set()
    for entry in overrides:
        if not isinstance(entry, dict) or entry.get("strict") is not True:
            continue
        mod_list = entry.get("module", ())
        if isinstance(mod_list, str):
            mod_list = (mod_list,)
        if not isinstance(mod_list, (list, tuple)):
            continue
        for mod_name in mod_list:
            if (
                isinstance(mod_name, str)
                and mod_name.startswith("kadi.")
                and "*" not in mod_name
                and mod_name not in seen
            ):
                seen.add(mod_name)
                strict_modules.append(mod_name)
    return tuple(strict_modules)


def _resolve_incremental_strict_submodules(
    registry: Registry,
    exists: Callable[[str], bool],
    pyproject_path: Path,
) -> dict[str, tuple[str, str]]:
    """Map individual strict-mypy ``kadi/`` files inside not-yet-enforced packages.

    Returns a mapping ``{relative_file_path: (owner_module_key, qualified_module_name)}``
    allowing migrated submodules of a package still marked ``not_started`` in the
    registry (for example ``kadi/weather/providers.py`` and
    ``kadi/weather/series.py``) to be checked by blocking Ruff and mypy CI jobs
    without lifting enforcement prematurely onto unmigrated legacy sibling files.
    """
    enforced_statuses = set(registry.mypy_enforced_statuses)
    strict_map: dict[str, tuple[str, str]] = {}
    for mod_name in _load_strict_mypy_modules(pyproject_path):
        rel_base = mod_name.replace(".", "/")
        file_path = f"{rel_base}.py"
        init_path = f"{rel_base}/__init__.py"
        resolved = (
            file_path
            if exists(file_path)
            else (init_path if exists(init_path) else None)
        )
        if resolved is None:
            continue
        owner = _find_module_for_path(resolved, registry)
        if owner is not None and owner.status not in enforced_statuses:
            strict_map[resolved] = (owner.key, mod_name)
    return strict_map


def compute_scope(
    changes: Sequence[FileChange],
    registry: Registry,
    path_exists: Callable[[str], bool] | None = None,
    pyproject_path: Path = DEFAULT_PYPROJECT_PATH,
) -> ScopeResult:
    """Compute targeted CI commands from a list of git file changes.

    Args:
        changes: Changed files from git diff.
        registry: Loaded module migration registry.
        path_exists: Optional predicate to check if a path exists on disk.
        pyproject_path: Path to ``pyproject.toml`` used to discover per-file
            strict mypy overrides within incrementally migrated packages.

    Returns:
        Structured ``ScopeResult`` with targets and boolean run flags.

    Raises:
        ScopeDetectionError: If a changed Python file under ``kadi/`` is not
            mapped to any registered module.
    """
    exists = path_exists if path_exists is not None else lambda p: Path(p).exists()
    strict_submodules = _resolve_incremental_strict_submodules(
        registry, exists, pyproject_path
    )

    detected_modules: set[str] = set()
    impacted_modules: set[str] = set()
    mypy_modules: set[str] = set()
    ruff_targets: list[str] = []
    mypy_targets: list[str] = []
    test_targets: list[str] = []

    config_changed = False
    transversal_changed = False
    run_full_tests = False

    enforced_statuses = set(registry.mypy_enforced_statuses)

    for change in changes:
        for changed_path in change.all_paths():
            if any(
                _matches_path(changed_path, trigger)
                for trigger in registry.config_trigger_paths
            ):
                config_changed = True
                run_full_tests = True

            if changed_path.startswith("kadi/") and changed_path.endswith(".py"):
                module = _find_module_for_path(changed_path, registry)
                if module is None:
                    retired = _find_retired_path(changed_path, registry)
                    if retired is not None:
                        if not _is_removal_side(change, changed_path):
                            raise ScopeDetectionError(
                                f"Forbidden reintroduction or modification of retired "
                                f"legacy path '{changed_path}': {retired.reason}"
                            )
                        for repl_mod in retired.replacement_modules:
                            if repl_mod in registry.modules:
                                impacted_modules.add(repl_mod)
                        test_targets.extend(
                            _existing_paths(retired.replacement_tests, exists)
                        )
                        continue
                    raise ScopeDetectionError(
                        f"Unregistered production file '{changed_path}'. "
                        "Add its module to docs/audit/quality/"
                        "module-migration-registry.json before running CI."
                    )
                detected_modules.add(module.key)
                impacted_modules.add(module.key)
                if changed_path in strict_submodules and exists(changed_path):
                    _, strict_mod = strict_submodules[changed_path]
                    ruff_targets.append(changed_path)
                    mypy_targets.append(changed_path)
                    mypy_modules.add(strict_mod)
                if module.transversal:
                    transversal_changed = True
                    run_full_tests = True
                elif module.shared:
                    for consumer in module.consumers:
                        if consumer in registry.modules:
                            impacted_modules.add(consumer)

            elif changed_path.startswith("tests/") and changed_path.endswith(".py"):
                if exists(changed_path):
                    if _is_v2_test_file(changed_path):
                        ruff_targets.append(changed_path)
                    test_targets.append(changed_path)
                else:
                    parent = str(Path(changed_path).parent)
                    if exists(parent):
                        test_targets.append(parent)
                if Path(changed_path).name == "conftest.py":
                    run_full_tests = True

            elif changed_path in {
                "scripts/ci_detect_quality_scope.py",
                "scripts/validate_commit_msg.py",
            }:
                if exists(changed_path):
                    ruff_targets.append(changed_path)
                    mypy_targets.append(changed_path)
                if exists("tests/test_ci_quality_scope.py"):
                    test_targets.append("tests/test_ci_quality_scope.py")
                if exists("tests/test_validate_commit_msg.py"):
                    test_targets.append("tests/test_validate_commit_msg.py")

    # Add targets for all directly detected modules.
    # Both Ruff and mypy are enforced on modules in enforced_statuses
    # (in_progress, quality_validated, integrated); not_started legacy modules
    # remain tracked in quality-global-advisory.
    for mod_key in sorted(detected_modules):
        module = registry.modules[mod_key]
        if module.status in enforced_statuses:
            ruff_targets.extend(_existing_paths(module.paths, exists))
            mypy_modules.add(mod_key)
            mypy_targets.extend(_existing_paths(module.paths, exists))
        test_targets.extend(_existing_paths(module.tests, exists))

    # Add consumer impacts for shared modules.
    for mod_key in sorted(impacted_modules - detected_modules):
        module = registry.modules[mod_key]
        test_targets.extend(_existing_paths(module.tests, exists))
        if module.status in enforced_statuses:
            ruff_targets.extend(_existing_paths(module.paths, exists))
            mypy_modules.add(mod_key)
            mypy_targets.extend(_existing_paths(module.paths, exists))
        else:
            for strict_path, (owner_key, strict_mod) in sorted(
                strict_submodules.items()
            ):
                if owner_key == mod_key and exists(strict_path):
                    ruff_targets.append(strict_path)
                    mypy_targets.append(strict_path)
                    mypy_modules.add(strict_mod)

    # Transversal or config changes re-validate all migrated/enforced modules
    # as well as individual strict-mypy submodules within incrementally migrated packages.
    if transversal_changed or config_changed:
        for mod_key, module in sorted(registry.modules.items()):
            if module.status in enforced_statuses:
                impacted_modules.add(mod_key)
                mypy_modules.add(mod_key)
                ruff_targets.extend(_existing_paths(module.paths, exists))
                mypy_targets.extend(_existing_paths(module.paths, exists))
        for strict_path, (_, strict_mod) in sorted(strict_submodules.items()):
            if exists(strict_path):
                mypy_modules.add(strict_mod)
                ruff_targets.append(strict_path)
                mypy_targets.append(strict_path)

    if run_full_tests and exists("tests"):
        test_targets = ["tests"]

    final_ruff = tuple(_existing_paths(ruff_targets, exists))
    final_mypy = tuple(_existing_paths(mypy_targets, exists))
    final_tests = tuple(_existing_paths(test_targets, exists))

    return ScopeResult(
        detected_modules=tuple(sorted(detected_modules)),
        impacted_modules=tuple(sorted(impacted_modules)),
        mypy_modules=tuple(sorted(mypy_modules)),
        ruff_targets=final_ruff,
        mypy_targets=final_mypy,
        test_targets=final_tests,
        run_ruff=bool(final_ruff),
        run_mypy=bool(final_mypy),
        run_tests=bool(final_tests),
        run_config_validation=config_changed,
        transversal_changed=transversal_changed,
        config_changed=config_changed,
    )


def write_github_outputs(result: ScopeResult, output_path: Path) -> None:
    """Write ScopeResult fields in GitHub Actions ``GITHUB_OUTPUT`` format.

    Args:
        result: Computed ``ScopeResult``.
        output_path: File path provided by ``$GITHUB_OUTPUT``.
    """
    lines = [
        f"detected_modules={json.dumps(list(result.detected_modules))}",
        f"impacted_modules={json.dumps(list(result.impacted_modules))}",
        f"mypy_modules={json.dumps(list(result.mypy_modules))}",
        f"ruff_targets={' '.join(result.ruff_targets)}",
        f"mypy_targets={' '.join(result.mypy_targets)}",
        f"test_targets={' '.join(result.test_targets)}",
        f"run_ruff={'true' if result.run_ruff else 'false'}",
        f"run_mypy={'true' if result.run_mypy else 'false'}",
        f"run_tests={'true' if result.run_tests else 'false'}",
        f"run_config_validation={'true' if result.run_config_validation else 'false'}",
        f"transversal_changed={'true' if result.transversal_changed else 'false'}",
        f"config_changed={'true' if result.config_changed else 'false'}",
    ]
    with output_path.open("a", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def run_ruff_for_files(
    files: Sequence[str],
    *,
    mode: str,
    registry_path: Path = DEFAULT_REGISTRY_PATH,
) -> int:
    """Run targeted Ruff (``check`` or ``format``) on migrated modules and v2 tests.

    Args:
        files: Relative paths of staged or modified Python files.
        mode: Either ``"check"`` or ``"format"``.
        registry_path: Path to ``module-migration-registry.json``.

    Returns:
        Exit code (``0`` if no migrated targets apply or Ruff succeeds).
    """
    registry = load_registry(registry_path)
    changes = [FileChange(status="M", path=f) for f in files]
    result = compute_scope(changes, registry)
    if not result.run_ruff:
        return 0
    if mode == "check":
        cmd = ["ruff", "check", *result.ruff_targets]
    else:
        cmd = ["ruff", "format", "--check", *result.ruff_targets]
    proc = subprocess.run(cmd, check=False)
    return proc.returncode


def run_mypy_for_files(
    files: Sequence[str],
    registry_path: Path = DEFAULT_REGISTRY_PATH,
) -> int:
    """Run targeted mypy on migrated modules touched by ``files``.

    Intended for local pre-commit invocation so unmigrated (``not_started``)
    modules do not artificially block commits while migrated modules and CI
    tooling remain strictly type-checked.

    Args:
        files: Relative paths of staged or modified Python files.
        registry_path: Path to ``module-migration-registry.json``.

    Returns:
        Exit code (``0`` if no migrated targets apply or mypy succeeds).
    """
    registry = load_registry(registry_path)
    changes = [FileChange(status="M", path=f) for f in files]
    result = compute_scope(changes, registry)
    if not result.run_mypy:
        return 0
    cmd = [sys.executable, "-m", "mypy", *result.mypy_targets]
    proc = subprocess.run(cmd, check=False)
    return proc.returncode


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for CI scope detection and local pre-commit mypy hook.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Exit code (``0`` on success, non-zero on error).
    """
    parser = argparse.ArgumentParser(
        description="Detect incremental CI quality scope for KadiPy."
    )
    parser.add_argument("--base", default=None, help="Base git ref or commit SHA.")
    parser.add_argument("--head", default=None, help="Head git ref or commit SHA.")
    parser.add_argument(
        "--run-mypy-files",
        nargs="*",
        default=None,
        help="Run progressive mypy on migrated modules affected by these files.",
    )
    parser.add_argument(
        "--run-ruff-check-files",
        nargs="*",
        default=None,
        help="Run progressive ruff check on migrated modules and v2 tests.",
    )
    parser.add_argument(
        "--run-ruff-format-files",
        nargs="*",
        default=None,
        help="Run progressive ruff format --check on migrated modules and v2 tests.",
    )
    parser.add_argument(
        "--registry",
        type=Path,
        default=DEFAULT_REGISTRY_PATH,
        help="Path to module-migration-registry.json.",
    )
    parser.add_argument(
        "--github-output",
        type=Path,
        default=None,
        help="Optional path to GITHUB_OUTPUT file.",
    )
    args = parser.parse_args(argv)

    if args.run_ruff_check_files is not None:
        try:
            return run_ruff_for_files(
                args.run_ruff_check_files, mode="check", registry_path=args.registry
            )
        except ScopeDetectionError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1

    if args.run_ruff_format_files is not None:
        try:
            return run_ruff_for_files(
                args.run_ruff_format_files, mode="format", registry_path=args.registry
            )
        except ScopeDetectionError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1

    if args.run_mypy_files is not None:
        try:
            return run_mypy_for_files(args.run_mypy_files, args.registry)
        except ScopeDetectionError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1

    if not args.base or not args.head:
        parser.error("Either --run-mypy-files or both --base and --head are required.")

    try:
        registry = load_registry(args.registry)
        changes = get_git_changes(args.base, args.head)
        result = compute_scope(changes, registry)
    except ScopeDetectionError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.github_output is not None:
        write_github_outputs(result, args.github_output)

    print(json.dumps(result.to_dict(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
