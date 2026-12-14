"""Validate Git commit messages against KadiPy Conventional Commits rules.

Used as a local ``pre-commit`` hook on the ``commit-msg`` stage. Allows
Git-generated merge, revert, fixup, and squash messages without friction.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Sequence
from pathlib import Path

ALLOWED_TYPES: tuple[str, ...] = (
    "feat",
    "fix",
    "refactor",
    "docs",
    "test",
    "build",
    "ci",
    "perf",
    "security",
    "chore",
)

MAX_SUBJECT_LENGTH = 100

_BYPASS_PREFIXES: tuple[str, ...] = (
    "Merge ",
    "Revert ",
    'Revert "',
    "fixup! ",
    "squash! ",
    "amend! ",
)

_CONVENTIONAL_RE = re.compile(
    rf"^(?P<type>{'|'.join(ALLOWED_TYPES)})"
    r"(?:\((?P<scope>[a-z0-9][a-z0-9._/-]*)\))?"
    r"(?P<breaking>!)?: "
    r"(?P<description>\S.*)$"
)

_FORBIDDEN_TASK_NUMBER_RE = re.compile(
    r"(?i)(?:\bphase[-_\s]?\d+\b|\btask[-_\s]?\d+\b|\bt[aâ]che[-_\s]?\d+\b"
    r"|\bstep[-_\s]?\d+\b|\b[eé]tape[-_\s]?\d+\b|\bplan[-_\s]?\d+\b|\bp\d+\.\d+\b)"
)


def extract_subject(raw_message: str) -> str:
    """Return the first non-comment, non-empty line of a commit message.

    Args:
        raw_message: Full commit message file content.

    Returns:
        The stripped subject line, or an empty string if none exists.
    """
    for line in raw_message.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        return stripped
    return ""


def validate_commit_message(raw_message: str) -> tuple[bool, str]:
    """Validate a commit message against KadiPy Conventional Commits rules.

    Args:
        raw_message: Full text of the commit message.

    Returns:
        Tuple ``(is_valid, reason)``. When valid, ``reason`` is ``"OK"``.
    """
    subject = extract_subject(raw_message)
    if not subject:
        return (False, "Commit message subject is empty.")

    if subject.startswith(_BYPASS_PREFIXES):
        return (True, "OK")

    if len(subject) > MAX_SUBJECT_LENGTH:
        return (
            False,
            f"Commit subject exceeds {MAX_SUBJECT_LENGTH} characters "
            f"({len(subject)} chars): {subject!r}",
        )

    match = _CONVENTIONAL_RE.match(subject)
    if match is None:
        allowed = ", ".join(ALLOWED_TYPES)
        return (
            False,
            "Commit subject must follow Conventional Commits: "
            "'<type>(<scope>): <short description in English>' "
            f"(allowed types: {allowed}). Got: {subject!r}",
        )

    description = match.group("description")
    if description.endswith("."):
        return (
            False,
            f"Commit subject description must not end with a period: {subject!r}",
        )

    forbidden_match = _FORBIDDEN_TASK_NUMBER_RE.search(subject)
    if forbidden_match is not None:
        return (
            False,
            "Commit subject must not mention internal task, step, plan, or phase "
            f"numbers ({forbidden_match.group(0)!r}). Describe the technical change "
            "using a domain scope (e.g. io, ci, build, docs, governance) instead.",
        )

    return (True, "OK")


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for the ``commit-msg`` hook.

    Args:
        argv: Optional argument list expecting a single path to the commit
            message file (defaults to ``sys.argv[1:]``).

    Returns:
        ``0`` if valid, ``1`` otherwise.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        print(
            "Usage: python scripts/validate_commit_msg.py <commit-msg-file>",
            file=sys.stderr,
        )
        return 1

    msg_path = Path(args[0])
    if not msg_path.is_file():
        print(f"ERROR: Commit message file not found: {msg_path}", file=sys.stderr)
        return 1

    raw = msg_path.read_text(encoding="utf-8")
    is_valid, reason = validate_commit_message(raw)
    if not is_valid:
        print(f"ERROR: {reason}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
