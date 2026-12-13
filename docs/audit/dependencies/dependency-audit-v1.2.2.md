# Rapport d'audit des dépendances - KadiPy v1.2.2

> **Version auditée :** KadiPy `v1.2.2`  
> **Commit de référence :** `5dc02827c2db989b551623ce1624c1959755841d`  
> **Branche de travail :** `refactor/v2.0.0`  
> **Outil :** `deptry` `0.25.1` (Python `3.14.4`)  
> **Date :** 2026-12-13

---

## 1. Objet et périmètre de l'audit

Cet audit établit la photographie fiable des dépendances déclarées et réellement utilisées par KadiPy `v1.2.2` avant la refactorisation vers KadiPy `2.0.0`. Aucune dépendance historique n'a été supprimée, ajoutée ni mise à jour pendant cet audit.

## 2. Commit et version analysés

- **Worktree baseline :** `../kadipy-v1.2.2-baseline/`
- **Tag :** `v1.2.2`
- **Commit exact :** `5dc02827c2db989b551623ce1624c1959755841d`
- **État Git :** propre, non modifié.

## 3. Fichiers de déclaration recensés

Voir l'inventaire détaillé dans `docs/audit/dependencies/inventory-v1.2.2.md` :
- `pyproject.toml` (PEP 621 + `setuptools`)
- `requirements.txt` (alias `-e ".[dev]"`)
- `.github/workflows/*.yml` (consommateurs CI)

## 4. Source de vérité retenue et justification

**`pyproject.toml`** est l'unique source de vérité des dépendances en `v1.2.2`. `requirements.txt` ne duplique aucune liste et délègue directement à `-e ".[dev]"`.

## 5. Environnement et version de `deptry`

- Environnement isolé : `../kadipy-dependency-audit-env-v1.2.2/`
- Python : `Python 3.14.4` (`dependency-audit-python-version.txt`)
- `deptry` : `0.25.1` (`deptry-version.txt`)
- Environnement complet figé : `dependency-audit-environment.txt`

## 6. Périmètre des fichiers scannés et exclusions

Voir `docs/audit/dependencies/deptry-methodology.md` :
- **Passe 1 (non filtrée)** : racine `../kadipy-v1.2.2-baseline` (`deptry-report-v1.2.2.json`, sortie console `deptry-console-v1.2.2.txt`, code retour `3`).
- **Passe 2 (code livré `kadi/` uniquement, 42 fichiers, groupe dev=`dev`)** : `deptry-report-v1.2.2-kadi-only.json` (code retour `3`).

## 7. Résumé des résultats par règle (`DEP001` à `DEP005`)

| Règle | Signification | Passe 1 (non filtrée, racine) | Passe 2 (`kadi/` uniquement, dev=`dev`) |
|---|---|---:|---:|
| `DEP001` | Import utilisé mais non déclaré | 0 | 0 |
| `DEP002` | Dépendance déclarée mais non détectée | 17 | 8 |
| `DEP003` | Import d'une dépendance transitive | 0 | 0 |
| `DEP004` | Dépendance dev utilisée en production | 0 | 0 |
| `DEP005` | Dépendance appartenant à la stdlib | 0 | 0 |

## 8. Résultats qualifiés et faux positifs documentés

| ID | Package | Règle | Fichier / section | Interprétation et vérification manuelle | Décision provisoire | Justification et risque |
|---|---|---|---|---|---|---|
| `DEP-A01` | `beautifulsoup4` | `DEP002` (passe 2) | `pyproject.toml` (runtime) | Importé uniquement dans `config/scrap_fuel.py:16` (script CI hors wheel `kadi*`), absent de `kadi/` | **Reclasser** | Alourdit inutilement l'installation utilisateur ; déplacer vers un extra/groupe `scripts` ou `dev`. Risque nul pour le package `kadi`. |
| `DEP-A02` | `geopy` | `DEP002` (passes 1 et 2) | `pyproject.toml` (runtime) | 0 occurrence dans `kadi/`, `config/` et `scripts/` (`logistics.py` implémente Haversine avec `math`) | **Supprimer** | Dépendance morte ; retrait sûr en v2.0.0 après vérification des tests. |
| `DEP-A03` | `joblib` | `DEP002` (passes 1 et 2) | `pyproject.toml` (runtime) | 0 import direct dans `kadi/`, `config/` et `scripts/` ; déjà dépendance transitive de `scikit-learn` | **Supprimer** | Inutile comme dépendance directe tant qu'aucun module n'importe `joblib`. |
| `DEP-A04` | `Unidecode` | `DEP002` (passes 1 et 2) | `pyproject.toml` (runtime) | 0 occurrence dans `kadi/`, `config/` et `scripts/` | **Supprimer** | Dépendance morte ; `unicodedata` de la stdlib couvre la normalisation unicode. |
| `DEP-A05` | `openpyxl` | `DEP002` (passes 1 et 2) | `pyproject.toml` (runtime) | Faux positif statique : backend requis par `pandas.read_excel()` dans `ExcelSource` pour `.xlsx` | **Conserver** (ou extra `excel`) | Nécessaire pour UC-1 Excel ; sa suppression casserait `read_excel` sur `.xlsx`. |
| `DEP-A06` | `netCDF4` | `DEP002` (passes 1 et 2) | `pyproject.toml` (runtime) | Faux positif statique : backend requis par `xarray` dans `NetCDFSource` et `kadi/io/__init__.py` | **Reclasser** | Dépendance binaire lourde ; déplacer avec `xarray` dans un extra optionnel `geo` / `netcdf` en v2.0.0. |
| `DEP-A07` | `rasterio` | `DEP002` (passes 1 et 2, signalé 2x en passe 1) | `pyproject.toml` (`geospatial` et `dev`) | Faux positif statique : utilisé via `xr.open_dataset(..., engine="rasterio")` dans `chirps.py` ; déclaré en double dans `dev` et `geospatial` | **Conserver** (dédupliquer) | Requis pour l'extra `geospatial` ; éviter la duplication dans `dev` en utilisant `kadipy[geospatial]`. |
| `DEP-A08` | `xlrd` | `DEP002` (passes 1 et 2) | `pyproject.toml` (`xls`) | Faux positif statique : backend optionnel `pandas.read_excel()` pour `.xls` OLE (`<2.0`) | **Conserver** | Bien isolé dans l'extra `xls` avec borne `<2.0`. |
| `DEP-A09` | `pytest-cov`, `pytest-mock`, `requests-mock`, `pytest-timeout` | `DEP002` (passe 1 uniquement) | `pyproject.toml` (`dev`) | Plugins pytest et mocks de tests (hors `kadi/`) | **Conserver** / **Investiguer** | `requests-mock` et `responses` coexistent dans `dev` ; vérifier si un seul suffit en v2.0.0. |
| `DEP-A10` | `mkdocs`, `mkdocs-material`, `mkdocs-static-i18n`, `mkdocstrings`, `pymdown-extensions` | `DEP002` (passe 1 uniquement) | `pyproject.toml` (`dev`) | Outils CLI et plugins de documentation | **Reclasser** | Séparer dans un extra ou groupe `docs` distinct de `dev` en v2.0.0. |

## 9. Incohérences entre les fichiers de dépendances

- **Duplication interne dans `pyproject.toml`** : `rioxarray>=0.14` et `rasterio>=1.3` sont déclarés à la fois dans `optional-dependencies.dev` et `optional-dependencies.geospatial` (ce qui explique le doublon `rasterio` dans la passe 1 de `deptry`).
- **Dépendances lourdes en runtime** : `xarray`, `netCDF4` et `shapely` sont dans `[project.dependencies]` alors qu'ils sont déjà gérés en import conditionnel dans le code (`kadi/io/__init__.py`, `kadi/kidas/normalizer.py`), ce qui alourdit l'installation minimale et contredit l'objectif v2.0.0 de l'extra `geo` (FR-IO-30, FR-WE-13).
- **Script hors package en runtime** : `beautifulsoup4` est en runtime alors qu'il ne sert qu'au script CI `config/scrap_fuel.py`.
- **Dépendances de test potentiellement redondantes** : `responses` et `requests-mock` sont tous deux dans `dev`.

## 10. Risques et points à investiguer

- **Bornes supérieures absentes** : toutes les dépendances runtime n'ont que des bornes inférieures (`>=`), sans plafond de version majeure (`pandas 3.x`, `numpy 2.x`, `scikit-learn 1.10`). La suite de tests v1.2.2 passe sous Python 3.14.4, mais des avertissements de dépréciation (`Pandas4Warning`) apparaissent déjà.
- **Compatibilité Python** : `pyproject.toml` déclare `requires-python = ">=3.9"` et des classifieurs jusqu'à Python 3.12, alors que l'environnement de test courant tourne sous Python 3.14.4. La cible Python v2.0.0 doit être clarifiée (ex. `>=3.10` ou `>=3.11`).
- **Empreinte mémoire à l'import** : comme mesuré en P0.4 (~178-182 MiB RSS sur UC-2 à UC-5), la séparation des extras (`geo`, `ml`) et le chargement paresseux réduiront nettement le coût d'installation et de démarrage.

## 11. Recommandations et décisions pour KadiPy 2.0.0

| Package | Catégorie v1.2.2 | Décision v2.0.0 | Catégorie cible v2.0.0 | Impact |
|---|---|---|---|---|
| `requests` | runtime | **Conserver** + **Borner** | runtime | Client HTTP principal |
| `pandas` | runtime | **Conserver** + **Borner** | runtime | Coeur tabulaire (`io`, `data`, `weather`, `market`) |
| `numpy` | runtime | **Conserver** + **Borner** | runtime | Calculs numériques |
| `scipy` | runtime | **Conserver** + **Borner** | runtime | Statistiques (SPI, IQR, `linprog` portefeuille) |
| `chardet` | runtime | **Conserver** (ou **Remplacer** par `charset-normalizer`, déjà transitif de `requests`) | runtime | Détection d'encodage CSV |
| `openpyxl` | runtime | **Conserver** (ou extra `excel`) | runtime ou `excel` | Lecture/écriture `.xlsx` (UC-1) |
| `scikit-learn` | runtime | **Conserver** (ou **Reclasser** en extra `ml`) | runtime ou `ml` | Utilisé uniquement dans `forecasting.py` (régression linéaire) |
| `xarray` | runtime | **Reclasser** | extra `geo` | Allège l'installation minimale ; déjà importé conditionnellement |
| `netCDF4` | runtime | **Reclasser** | extra `geo` | Backend NetCDF de `xarray` |
| `shapely` | runtime | **Reclasser** | extra `geo` | Déjà importé conditionnellement dans `normalizer.py` |
| `rioxarray`, `rasterio` | `geospatial` + `dev` | **Conserver** (dédupliquer) | extra `geo` | Connecteur raster CHIRPS |
| `xlrd<2.0` | `xls` | **Conserver** | extra `xls` | Anciens fichiers `.xls` OLE |
| `beautifulsoup4` | runtime | **Reclasser** | groupe `scripts` / `dev` | Utilisé uniquement par `config/scrap_fuel.py` |
| `geopy` | runtime | **Supprimer** | aucun | Non utilisé dans le code |
| `joblib` | runtime | **Supprimer** | aucun | Non importé directement |
| `Unidecode` | runtime | **Supprimer** | aucun | Non utilisé dans le code |
| `responses` / `requests-mock` | `dev` | **Investiguer** | groupe `dev` | Choisir une seule bibliothèque de mock HTTP |
| `mkdocs*`, `pymdown-extensions` | `dev` | **Reclasser** | groupe `docs` | Séparer les dépendances de documentation des tests |

## 12. Limites de l'analyse

- `deptry` réalise une analyse statique d'AST : il ne détecte pas les backends chargés par nom de chaîne (`engine="rasterio"`, `openpyxl`, `netCDF4`, `xlrd`), ce qui a nécessité une vérification manuelle.
- Cet audit ne remplace pas un audit de vulnérabilités CVE (`pip-audit`) ni une revue juridique des licences.
- L'environnement d'analyse utilise Python 3.14.4 et les dernières versions compatibles sur PyPI (aucun fichier de verrouillage n'existant en v1.2.2).

## 13. Commande permettant de reproduire l'audit

Voir la procédure complète dans `tools/dependency_audit/README.md`.

