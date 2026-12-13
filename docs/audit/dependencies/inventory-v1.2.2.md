# Inventaire des dépendances - KadiPy v1.2.2

> **Version auditée :** KadiPy `v1.2.2`  
> **Commit de référence :** `5dc02827c2db989b551623ce1624c1959755841d`  
> **Branche de travail :** `refactor/v2.0.0`  
> **Date :** 2026-12-13

---

## 1. Fichiers de déclaration recensés dans `v1.2.2`

Commande d'inventaire exécutée sur `../kadipy-v1.2.2-baseline` :

```bash
git -C ../kadipy-v1.2.2-baseline ls-files | grep -E \
  '(^|/)(pyproject\.toml|setup\.cfg|setup\.py|requirements[^/]*\.txt|constraints[^/]*\.txt|Pipfile|Pipfile\.lock|poetry\.lock|uv\.lock|pdm\.lock|environment\.yml|environment\.yaml|conda-lock\.yml|tox\.ini|noxfile\.py)$'
```

| Chemin | Rôle | Gestionnaire | Autorité | Versionnement | Utilisation | Cohérence |
|---|---|---|---|---|---|---|
| `pyproject.toml` | Dépendances runtime, extras `dev`, `geospatial`, `xls`, métadonnées PEP 621 et build `setuptools` | `pip` / `setuptools` | **Source de vérité principale** | Bornes inférieures (`>=`), sauf `xlrd<2.0` et `pymdown-extensions<12; python_version == '3.10'` | Installation PyPI, build, CI, tests, documentation | Cohérent en interne ; duplication de `rioxarray` et `rasterio` entre `dev` et `geospatial` |
| `requirements.txt` | Alias de développement (`-e ".[dev]"`) | `pip` | Fichier dérivé (pointeur) | Délégué à `pyproject.toml` | Installation locale dev | Cohérent (aucune liste dupliquée) |
| `.github/workflows/tests.yml`, `docs.yml`, `publish.yml`, `update_fuel_prices.yml` | Exécution CI/CD | `pip` / GitHub Actions | Consommateurs | Délégué à `pyproject.toml` | Tests, docs, publication PyPI OIDC, scraping carburant | Cohérent |

Aucun fichier de verrouillage (`poetry.lock`, `uv.lock`, `pdm.lock`, `Pipfile.lock`, `conda-lock.yml`) n'existe dans `v1.2.2`. La contrainte Python déclarée dans `pyproject.toml` est `requires-python = ">=3.9"`.

---

## 2. Inventaire des dépendances déclarées (`pyproject.toml`)

### 2.1 Dépendances runtime (`[project.dependencies]`)

| Package | Contrainte | Module importé | Emplacement d'utilisation dans `v1.2.2` | Nature | Contrainte Python/OS |
|---|---|---|---|---|---|
| `requests` | `>=2.25` | `requests` | `kadi/_sources/*`, `kadi/market/logistics.py`, `kadi/kidas/sources/api_source.py` | Directe | Aucune |
| `beautifulsoup4` | `>=4.11` | `bs4` | `config/scrap_fuel.py:16` uniquement (absent de `kadi/`) | Directe (script CI hors wheel) | Aucune |
| `pandas` | `>=1.3` | `pandas` | `kadi/kidas/*`, `kadi/weather/*`, `kadi/market/*` | Directe | Aucune |
| `numpy` | `>=1.21` | `numpy` | `kadi/weather/*`, `kadi/market/*`, `kadi/kidas/*` | Directe | Aucune |
| `openpyxl` | `>=3.0` | `openpyxl` | Backend indirect `pandas.read_excel()` dans `kadi/kidas/sources/excel_source.py` | Indirecte (backend `.xlsx`) | Aucune |
| `geopy` | `>=2.2` | `geopy` | Aucun import détecté dans `kadi/`, `config/` ni `scripts/` | Non utilisée | Aucune |
| `scikit-learn` | `>=1.0` | `sklearn` | `kadi/market/forecasting.py:18-20` | Directe | Aucune |
| `joblib` | `>=1.1` | `joblib` | Aucun import direct détecté dans `kadi/`, `config/` ni `scripts/` | Transitive de `scikit-learn` | Aucune |
| `xarray` | `>=2023.1` | `xarray` | `kadi/_sources/chirps.py`, `kadi/kidas/sources/netcdf_source.py` | Directe (optionnelle géospatiale/NetCDF) | Aucune |
| `netCDF4` | `>=1.6` | `netCDF4` | Backend indirect `xarray.open_dataset()` dans `NetCDFSource` et `kadi/io/__init__.py` | Indirecte (backend NetCDF) | Aucune |
| `chardet` | `>=5.0` | `chardet` | `kadi/kidas/sources/csv_source.py:19` | Directe | Aucune |
| `scipy` | `>=1.9` | `scipy` | `kadi/kidas/cleaner.py`, `kadi/weather/risk.py`, `kadi/market/decision_support.py` | Directe | Aucune |
| `shapely` | `>=2.0` | `shapely` | `kadi/kidas/normalizer.py:564` (import conditionnel) | Directe (conditionnelle) | Aucune |
| `Unidecode` | `>=1.3` | `unidecode` | Aucun import détecté dans `kadi/`, `config/` ni `scripts/` | Non utilisée | Aucune |

### 2.2 Extras optionnels (`[project.optional-dependencies]`)

| Extra | Package | Contrainte | Module / usage | Contrainte Python/OS |
|---|---|---|---|---|
| `geospatial` | `rioxarray` | `>=0.14` | `kadi/_sources/chirps.py:109` (import conditionnel, accessor xarray) | Aucune |
| `geospatial` | `rasterio` | `>=1.3` | Backend indirect `xr.open_dataset(..., engine="rasterio")` dans `chirps.py` | Aucune |
| `xls` | `xlrd` | `<2.0` | Backend indirect `pandas.read_excel()` pour anciens fichiers `.xls` OLE | Aucune |
| `dev` | `pytest` | `>=7.0` | Suite de tests (`tests/`) | Aucune |
| `dev` | `pytest-cov` | `>=4.0` | Plugin couverture pytest | Aucune |
| `dev` | `pytest-mock` | `>=3.7` | Plugin fixture `mocker` | Aucune |
| `dev` | `responses` | `>=0.21` | Mock HTTP dans les tests | Aucune |
| `dev` | `requests-mock` | `>=1.9` | Mock HTTP dans les tests (redondant avec `responses` à vérifier) | Aucune |
| `dev` | `pytest-timeout` | `>=2.1` | Plugin timeout pytest | Aucune |
| `dev` | `rioxarray` | `>=0.14` | Dupliqué depuis l'extra `geospatial` | Aucune |
| `dev` | `rasterio` | `>=1.3` | Dupliqué depuis l'extra `geospatial` | Aucune |
| `dev` | `mkdocs` | `>=1.3` | Génération documentation | Aucune |
| `dev` | `mkdocs-material` | `>=8.0` | Thème MkDocs | Aucune |
| `dev` | `mkdocs-static-i18n` | `>=1.2` | Plugin i18n MkDocs | Aucune |
| `dev` | `mkdocstrings[python]` | `>=0.20` | Génération API docs | Aucune |
| `dev` | `pymdown-extensions` | `<12` | Compatibilité `mkdocstrings` sous Python 3.10 | `python_version == '3.10'` |

