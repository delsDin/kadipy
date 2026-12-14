"""Unit tests for the Conventional Commits validator hook."""

from __future__ import annotations

from pathlib import Path

import pytest
from scripts.validate_commit_msg import main, validate_commit_message


@pytest.mark.parametrize(
    "message",
    [
        "feat(io): add strict CSV encoding detector",
        "fix(weather): handle empty rainfall series in SPI-3",
        "refactor(io)!: decouple readers from legacy kidas package",
        "docs(adr): add ADR template and creation procedure",
        "ci(quality): configure incremental quality workflow",
        "build(deps): lock import-linter and pre-commit in uv.lock",
        "security(core): remove hardcoded HAPI fallback identifier",
        "chore: update gitignore for local virtual environments",
        "feat(data): mise a jour automatique des prix des carburants",
        "Merge pull request #321 from delsDin/data/fuel-prices-update",
        'Revert "feat(io): add strict CSV encoding detector"',
        "fixup! feat(io): add strict CSV encoding detector",
        "squash! docs(adr): add ADR template",
        "# Git comment\n\nfeat(processing): implement pure DataFrame cleaner\n",
    ],
)
def test_valid_commit_messages(message: str) -> None:
    """Valid Conventional Commits and Git-generated messages must pass."""
    is_valid, reason = validate_commit_message(message)
    assert is_valid is True, reason


@pytest.mark.parametrize(
    "message",
    [
        "",
        "# Only comments\n# Another comment\n",
        "update stuff",
        "FEAT(io): uppercase type is invalid",
        "unknown(io): unsupported commit type",
        "feat(IO): uppercase scope is invalid",
        "feat(io): description ending with a period.",
        "feat(io): " + "a" * 100,
        "ci(phase-1): configure incremental quality workflow",
        "docs(governance): complete task 12 conventions",
        "build(deps): finish step 5 ruff configuration",
        "chore(audit): close P0.4 benchmark capture",
        "docs(process): add plan 11 for codeowners",
    ],
)
def test_invalid_commit_messages(message: str) -> None:
    """Non-conforming commit messages must be rejected with an explanation."""
    is_valid, reason = validate_commit_message(message)
    assert is_valid is False
    assert reason != "OK"


def test_cli_entrypoint_accepts_and_rejects_files(tmp_path: Path) -> None:
    """CLI exits 0 for valid files and 1 for invalid or missing files."""
    valid_file = tmp_path / "VALID_MSG"
    valid_file.write_text(
        "docs(governance): document branch and commit rules\n", encoding="utf-8"
    )
    assert main([str(valid_file)]) == 0

    invalid_file = tmp_path / "INVALID_MSG"
    invalid_file.write_text("bad commit message\n", encoding="utf-8")
    assert main([str(invalid_file)]) == 1

    assert main([str(tmp_path / "MISSING_MSG")]) == 1
