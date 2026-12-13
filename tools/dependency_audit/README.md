# Audit des dépendances KadiPy v1.2.2 (`deptry`)

Ce dossier documente la procédure reproductible permettant de relancer l'analyse statique des dépendances sur la baseline `v1.2.2` sans modifier le worktree historique `../kadipy-v1.2.2-baseline/`.

## Prérequis

- Worktree baseline propre sur le commit `5dc02827c2db989b551623ce1624c1959755841d` (`v1.2.2`) dans `../kadipy-v1.2.2-baseline/`.
- Environnement virtuel isolé `../kadipy-dependency-audit-env-v1.2.2/`.

## Création de l'environnement isolé

Depuis la racine du dépôt `kadipy/` :

```bash
python3 -m venv ../kadipy-dependency-audit-env-v1.2.2
source ../kadipy-dependency-audit-env-v1.2.2/bin/activate
python -m pip install --upgrade pip
python -m pip install "../kadipy-v1.2.2-baseline[dev]" deptry
rm -rf ../kadipy-v1.2.2-baseline/build ../kadipy-v1.2.2-baseline/kadipy.egg-info
```

## Exécution des analyses `deptry`

### 1. Analyse initiale non filtrée (racine complète)

```bash
source ../kadipy-dependency-audit-env-v1.2.2/bin/activate
deptry ../kadipy-v1.2.2-baseline \
  --config ../kadipy-v1.2.2-baseline/pyproject.toml \
  --json-output docs/audit/dependencies/deptry-report-v1.2.2.json \
  --verbose
```

### 2. Analyse ciblée du code livré (`kadi/` uniquement)

```bash
source ../kadipy-dependency-audit-env-v1.2.2/bin/activate
deptry ../kadipy-v1.2.2-baseline/kadi \
  --config ../kadipy-v1.2.2-baseline/pyproject.toml \
  --optional-dependencies-dev-groups dev \
  --known-first-party kadi \
  --json-output docs/audit/dependencies/deptry-report-v1.2.2-kadi-only.json
```

## Livrables produits

- `docs/audit/dependencies/inventory-v1.2.2.md`
- `docs/audit/dependencies/deptry-methodology.md`
- `docs/audit/dependencies/deptry-report-v1.2.2.json`
- `docs/audit/dependencies/deptry-report-v1.2.2-kadi-only.json`
- `docs/audit/dependencies/deptry-console-v1.2.2.txt`
- `docs/audit/dependencies/dependency-audit-v1.2.2.md`
- `docs/audit/dependencies/dependency-audit-python-version.txt`
- `docs/audit/dependencies/dependency-audit-environment.txt`
- `docs/audit/dependencies/deptry-version.txt`

