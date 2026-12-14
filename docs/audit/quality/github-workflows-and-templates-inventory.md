# Inventaire des workflows GitHub Actions et modeles d'issues (Phase 1)

**Date :** 2026-12-14
**Branche :** `refactor/v2.0.0`

## 1. Inventaire des workflows (`.github/workflows/`)

| Workflow | Responsabilite | Declencheurs | Permissions | Matrice / Environnement | Jobs bloquants | Jobs informatifs | Artefacts |
|---|---|---|---|---|---|---|---|
| `quality.yml` | Qualite incrementale par module + contrats d'import + gate stable | `push` (`main`, `refactor/v2.0.0`), `pull_request` (`main`, `refactor/v2.0.0`), `workflow_dispatch` | `contents: read` | Python `3.12`, `uv 0.11.16` verrouille | `detect-scope`, `ruff-targeted`, `mypy-targeted`, `tests-targeted`, `import-linter`, `quality-gate` | `quality-global-advisory` (`continue-on-error: true`) | Aucun |
| `tests.yml` | Suite complete de tests + couverture multi-versions | `push` (`main`, `refactor/v2.0.0`, `v*`), `pull_request` (`main`, `refactor/v2.0.0`), `workflow_dispatch` | `contents: read` | Python `3.12`, `3.13`, `3.14` (`ADR-0005`), `uv 0.11.16` verrouille | `tests` (`--cov-fail-under=70`) | `integration` (`continue-on-error: true`, appels reseau reels) | `coverage-xml-py312` (`coverage.xml`, retention 14j, sans secret) |
| `secrets-scan.yml` | Detection de secrets (Gitleaks) | `push` (`main`, `refactor/**`), `pull_request`, `workflow_dispatch` | `contents: read` | `gitleaks/gitleaks-action@v2`, `.gitleaks.toml`, `--redact=100` | `gitleaks` | Aucun | Aucun |
| `docs.yml` | Publication MkDocs sur GitHub Pages | `push` (`main`), `workflow_dispatch` | `contents: write` | Python `3.12`, `uv 0.11.16` verrouille (`--group docs`) | `docs` | Aucun | Aucun |
| `publish.yml` | Build et publication PyPI (Trusted Publishing OIDC) | `release` (`published`), `push` (`tags: v*.*.*`) | `id-token: write`, `contents: write` | Python `3.12` | `build`, `publish` | Aucun | `dist` (`dist/`) |
| `update_fuel_prices.yml` | Mise a jour quotidienne des prix carburants via PR | `schedule` (`0 2 * * *`), `workflow_dispatch` | `contents: write`, `pull-requests: write` | Python `3.12` | `update-fuel-prices` | Aucun | Aucun |

## 2. Actions tierces epinglees

- `actions/checkout@v4`
- `actions/setup-python@v5`
- `actions/upload-artifact@v4`
- `actions/download-artifact@v4`
- `astral-sh/setup-uv@v5` (avec `version: "0.11.16"`)
- `codecov/codecov-action@v4` (`fail_ci_if_error: false`)
- `gitleaks/gitleaks-action@v2` (`--redact=100`)
- `pypa/gh-action-pypi-publish@release/v1`
- `peter-evans/create-pull-request@v6`

## 3. Job agregateur stable (`quality-gate`)

- **Nom exact du check :** `quality-gate` (dans `.github/workflows/quality.yml`).
- **Role :** verifier que `detect-scope` et `import-linter` ont reussi, et que chaque job cible requis (`ruff-targeted`, `mypy-targeted`, `tests-targeted`) a termine en `success` (sans autoriser un job requis saute par erreur).
- **Independance :** ne depend pas de `quality-global-advisory` pendant la periode de transition.
- **Protection de branche :** a activer et verifier manuellement dans GitHub (`Settings > Branches`) sur `refactor/v2.0.0` apres le premier push du workflow.

## 4. Modeles d'issues (`.github/ISSUE_TEMPLATE/`)

Rediges en anglais conformement a `ADR-0006` :

- `.github/ISSUE_TEMPLATE/bug_report.yml` : formulaire de rapport de bug (label `bug`), incluant avertissement anti-secrets, comportement observe/attendu, exemple minimal sans secret, versions KadiPy/Python, OS, methode d'installation, module concerne, reference optionnelle `FR-*`/`UC-*` et checklist securite obligatoire.
- `.github/ISSUE_TEMPLATE/feature_request.yml` : formulaire de demande d'evolution (label `enhancement`), centré sur le besoin et le cas d'usage sans prejuger de l'acceptation, avec module concerne, reference optionnelle `FR-*`/`UC-*` et impacts potentiels sur l'API.
- `.github/ISSUE_TEMPLATE/config.yml` : `blank_issues_enabled: false` (approuve par le mainteneur) et liens verifies uniquement (documentation officielle `https://delsDin.github.io/kadipy/` et `CONTRIBUTING.md`).
