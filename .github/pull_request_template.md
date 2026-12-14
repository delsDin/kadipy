## Summary and Motivation

<!-- Briefly describe what this Pull Request changes and why. -->

- Related issue(s): <!-- e.g. Closes #123 or Refs #123 -->

## Type of Change

- [ ] Bug fix
- [ ] New feature / enhancement
- [ ] Refactoring (no functional change)
- [ ] Documentation
- [ ] CI / tooling / dependencies
- [ ] Security
- [ ] ADR / specification / change request

## Affected Modules and Scope

- [ ] `kadi.io`
- [ ] `kadi.processing` (legacy `kadi.kidas`)
- [ ] `kadi.weather`
- [ ] `kadi.market`
- [ ] `kadi` (core / config / cache / exceptions)
- [ ] `tests/`
- [ ] `docs/` / `.github/` / tooling

## Traceability

- Requirements (`EXIGENCE.md`): <!-- e.g. FR-IO-01, CC-05, or N/A -->
- Use cases (`USE-CASE.md`): <!-- e.g. UC-1, or N/A -->
- ADRs / Change Requests: <!-- e.g. ADR-0002, CR-0001, or N/A -->

## Verification Performed

<!-- List the commands you actually ran locally and their observed outcomes. -->

- [ ] `uv lock --check`
- [ ] `uv run --locked lint-imports`
- [ ] `uv run --locked ruff check <targets>`
- [ ] `uv run --locked ruff format --check <targets>`
- [ ] `uv run --locked mypy <targets>` (without global `--strict` for per-module checks)
- [ ] `uv run --locked python -m pytest <targets>`

Observed results:
```text
<!-- Paste concise test / check summary here -->
```

## Governance and Security Checklist

- [ ] No real secrets, API keys, tokens, or credentials are included in code, tests, or logs.
- [ ] Frozen v1.2.2 reference datasets, outputs, and independent oracles (`tests/reference/`) were not altered without explicit justification and approval.
- [ ] Changes comply with accepted ADRs (`ADR-0001` to `ADR-0006`) and respect open gates (`D6`, `D7`).
- [ ] Public API changes, new dependencies, or module migrations have been reviewed and approved, and `docs/audit/quality/module-migration-registry.json` was updated if applicable.
- [ ] Relevant tests and documentation (`CONTRIBUTING.md`, docstrings, migration guide) were updated.
