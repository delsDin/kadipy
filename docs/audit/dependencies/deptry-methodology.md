# Méthodologie d'analyse `deptry` - KadiPy v1.2.2

> **Outil :** `deptry` `0.25.1`  
> **Python :** `3.14.4`  
> **Environnement isolé :** `../kadipy-dependency-audit-env-v1.2.2/`  
> **Code analysé :** `../kadipy-v1.2.2-baseline/` (commit `5dc02827c2db989b551623ce1624c1959755841d`)

---

## 1. Principes d'isolation

- L'environnement d'audit `../kadipy-dependency-audit-env-v1.2.2/` est créé hors des dépôts `kadipy/` et `kadipy-v1.2.2-baseline/`.
- `kadipy==1.2.2` (`[dev]`) et `deptry==0.25.1` y sont installés sans modifier aucun fichier versionné de `../kadipy-v1.2.2-baseline/`.
- Les métadonnées de l'environnement sont figées dans :
  - `docs/audit/dependencies/dependency-audit-python-version.txt`
  - `docs/audit/dependencies/dependency-audit-environment.txt`
  - `docs/audit/dependencies/deptry-version.txt`

## 2. Deux passes complémentaires

### Passe 1 : Analyse initiale non filtrée (référence brute)

Conformément à la section 8 du plan P0.6, une première analyse non filtrée est exécutée sur la racine du worktree baseline sans aucune option `--ignore` ni `--per-rule-ignores` :

```bash
deptry ../kadipy-v1.2.2-baseline \
  --config ../kadipy-v1.2.2-baseline/pyproject.toml \
  --json-output docs/audit/dependencies/deptry-report-v1.2.2.json \
  --verbose
```

- **Fichiers inclus par défaut :** `kadi/`, `config/`, `scripts/`, `examples/` (y compris les notebooks `.ipynb`, `ignore_notebooks=False`).
- **Exclusions par défaut de `deptry` :** `venv`, `\.venv`, `\.direnv`, `tests`, `\.git`, `setup\.py`.
- **Remarque :** par défaut, `deptry` traite les extras `[project.optional-dependencies].dev` comme des dépendances standards tant que `--optional-dependencies-dev-groups dev` n'est pas précisé, ce qui explique les alertes `DEP002` sur les plugins `pytest-*` et `mkdocs*`.

### Passe 2 : Analyse ciblée du code livré (`kadi/` uniquement)

Pour isoler les vraies dépendances du package publié sur PyPI (`include = ["kadi*"]` dans `pyproject.toml`), une seconde analyse est exécutée sur `../kadipy-v1.2.2-baseline/kadi` en déclarant le groupe `dev` comme dépendances de développement :

```bash
deptry ../kadipy-v1.2.2-baseline/kadi \
  --config ../kadipy-v1.2.2-baseline/pyproject.toml \
  --pep621-dev-dependency-groups dev \
  --known-first-party kadi \
  --json-output docs/audit/dependencies/deptry-report-v1.2.2-kadi-only.json
```

(Note : `deptry 0.25.1` signale que `--pep621-dev-dependency-groups` sera remplacé par `--optional-dependencies-dev-groups` dans une future version.)

- **Périmètre inclus :** les 42 fichiers Python du package `kadi/`.
- **Périmètre exclu et justifications :**
  - `tests/` : code de test non livré dans le wheel PyPI.
  - `config/` et `scripts/` : utilitaires CI/scraping non inclus dans `include = ["kadi*"]`.
  - `examples/` et `docs/` : notebooks et documentation, non livrés dans le wheel.

## 3. Vérification manuelle des limites statiques

Toute alerte `DEP002` est vérifiée manuellement par recherche dans le code source (`grep`) afin de distinguer :
- les **backends indirects** chargés dynamiquement par `pandas` ou `xarray` (`openpyxl`, `netCDF4`, `rasterio`, `xlrd`) ;
- les **outils CLI ou plugins** (`pytest-*`, `mkdocs*`) ;
- les **dépendances réellement inutilisées** dans le package livré (`geopy`, `joblib`, `Unidecode`, `beautifulsoup4`).

