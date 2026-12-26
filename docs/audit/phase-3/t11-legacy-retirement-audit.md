# Audit T11 : retrait de `kadi.kidas` et inventaire des consommateurs

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 |
| Phase / Lot | Phase 3, lot T11 (Migration, suppression et sécurisation) |
| Date de l'audit | 2026-12-26 |
| Baseline vérifiée (`refactor/v2.0.0`) | `ab6637fcb85f1ea5ea6650f09a4943df2505bde8` (`ab6637f`, PR #342 fusionnée) |
| Branche de travail | `refactor/phase3-t11-legacy-retirement` |
| Environnement | `.kadi_venv` (Python 3.14.4, pandas 3.1.2 verrouillé) |
| Décisions ratifiées | Option 2A (report `WeatherSession`/`MarketSession` aux Phases 4/5), Option 3B (préservation de `kadi/exceptions.py`), Option 4A (`retired_paths` CI), Option 5A (retrait navigation `mkdocs.yml` + bandeaux d'archive) |

## 1. Inventaire complet du package `kadi/kidas/` (avant suppression)

Le package historique `kadi/kidas/` comprenait 14 fichiers (13 fichiers Python totalisant 6 091 lignes et 1 `README.md`) :

| Fichier | Lignes | Rôle historique | Destination v2 |
|---|---:|---|---|
| `kadi/kidas/__init__.py` | 155 | Exports `Source`, `*Source`, `Cleaner`, `Validator`, `Normalizer`, `Cache`, `Pipeline`, `load_clean` + `_DEPRECATED_KIDAS` | Supprimé (`ADR-0003`, `ADR-0004`) |
| `kadi/kidas/cache.py` | 647 | Cache SQLite dédié `~/.kadi/kidas_cache/kidas_cache.db` utilisant `pickle.dumps`/`pickle.loads` (L15, L242, L270) | Remplacé par `kadi.cache.CacheStore` + `CacheStorePipelineAdapter` (`ADR-0008`), zéro `pickle` |
| `kadi/kidas/cleaner.py` | 718 | Classe `Cleaner` et alias `DataCleaner` | Remplacé par `kadi.processing.clean` |
| `kadi/kidas/validator.py` | 638 | Classe `Validator` et alias `DataValidator` | Remplacé par `kadi.processing.validate` |
| `kadi/kidas/normalizer.py` | 674 | Classe `Normalizer` et alias `DataNormalizer` | Remplacé par `kadi.processing.normalize` (tables natives différées par `G4`/`DE-3`) |
| `kadi/kidas/pipeline.py` | 880 | Classe `Pipeline` et alias `DataPipeline` | Remplacé par `kadi.processing.pipeline` |
| `kadi/kidas/sources/__init__.py` | 81 | Exports sources legacy + `_DEPRECATED_SOURCES` | Remplacé par `kadi.io` (`ADR-0002`) |
| `kadi/kidas/sources/base.py` | 197 | Classe abstraite mutable `Source` / `DataSource` | Retiré volontairement (`ADR-0004`) |
| `kadi/kidas/sources/csv_source.py` | 471 | `CSVSource` / `CSVDataSource` | Remplacé par `kadi.io.csv` (`read_csv`, `write_csv`) |
| `kadi/kidas/sources/excel_source.py` | 426 | `ExcelSource` / `ExcelDataSource` | Remplacé par `kadi.io.excel` (`list_sheets`, `read_excel`, `write_excel`) |
| `kadi/kidas/sources/json_source.py` | 362 | `JSONSource` / `JSONDataSource` | Remplacé par `kadi.io.json` (`read_json`, `write_json`) |
| `kadi/kidas/sources/netcdf_source.py` | 401 | `NetCDFSource` / `NetCDFDataSource` | Remplacé par `kadi.io.netcdf` (`read_netcdf`, `write_netcdf`) |
| `kadi/kidas/sources/api_source.py` | 441 | `APISource` / `APIDataSource` | Remplacé par `kadi.io.api` (`read_api`, `write_api`, `HttpRequester`) |
| `kadi/kidas/README.md` | - | Documentation locale v1 | Supprimé ; migration documentée dans `docs/migration.md` |

## 2. Inventaire des consommateurs dans le dépôt (`T11-G1`)

### 2.1 Code de production (`kadi/`)

La recherche statique (`git grep` et AST) sur l'ensemble de `kadi/` hors `kadi/kidas/` confirme :

- **Unique consommateur actif de `kadi.kidas` :** `kadi/__init__.py` (lignes 45-49 `_LAZY_EXPORTS`, lignes 80-84 `__all__`, lignes 146-150 `_DEPRECATED`) pour les 5 classes (`Cleaner`, `Validator`, `Normalizer`, `Cache`, `Pipeline`) et leurs 5 alias dépréciés (`DataCleaner`, `DataValidator`, `DataNormalizer`, `DataCache`, `DataPipeline`).
- **Zéro import ou dépendance** envers `kadi.kidas` dans `kadi/weather/`, `kadi/market/`, `kadi/_sources/`, `kadi/_legacy/`, `kadi/_utils/`, `kadi/io/`, `kadi/processing/`, `kadi/errors.py`, `kadi/config.py`, `kadi/cache.py`, `kadi/_http.py`, `kadi/_types.py` et `scripts/`.
- **Mentions textuelles uniquement :** docstrings explicatives dans `kadi/io/__init__.py`, `kadi/processing/__init__.py`, `kadi/processing/pipeline.py`, `kadi/exceptions.py`, et clé de configuration legacy `"kidas"` dans `kadi/_legacy/config.py` (L78, préservée avec `kadi/_legacy/` jusqu'aux Phases 4/5).

### 2.2 Désérialisation et `pickle` dans `kadi/`

La recherche statique sur `pickle`, `shelve`, `marshal`, `dill`, `cloudpickle`, `joblib`, `read_pickle` et `allow_pickle` dans tout `kadi/` confirme :

- **Unique usage exécutable :** `kadi/kidas/cache.py` (lignes 15, 242 et 270).
- **Après suppression de `kadi/kidas/` :** zéro usage exécutable de désérialisation non sûre dans l'ensemble du code de production `kadi/**/*.py`, vérifié en continu par le scanner AST global dans `tests/security/test_deserialization_security.py`.

### 2.3 Suite de tests (`tests/`)

- `tests/test_kidas/` : **27 fichiers** (25 fichiers de tests `test_*.py` collectant **151 tests** + 2 fichiers de support `conftest.py` et `__init__.py`), tous dédiés à `kadi.kidas` (classés individuellement dans `t11-api-migration-matrix.md`).
- `tests/test_root_api.py` : vérifiait les 5 exports racine Kidas et 3 alias dépréciés Kidas (`DataCleaner`, `DataValidator`, `DataNormalizer`) ; mis à jour pour vérifier leur absence (`AttributeError`) et les exports v2 retenus.
- `tests/test_ci_quality_scope.py` : scénario 7 utilisait `kadi/kidas/cache.py` ; mis à jour avec des tests explicites pour `retired_paths` (suppression, renommage et réintroduction interdite).
- `tests/security/` : listes d'imports interdits mentionnant `'kadi.kidas'` conservées et complétées par la preuve que `import kadi.kidas` lève `ModuleNotFoundError` et que `importlib.util.find_spec("kadi.kidas")` retourne `None`.
- `tests/reference/outputs/v1.2.2/uc1/execution.log` : log historique figé v1.2.2 (strictement préservé sans modification).

### 2.4 Configuration, CI et documentation

- `pyproject.toml` : retrait de `"kadi.kidas"` et `"kadi.kidas.*"` dans `[[tool.mypy.overrides]]` (`ignore_errors = true`) ; révision des contrats `import-linter` selon le support des modules retirés.
- `docs/audit/quality/module-migration-registry.json` et `module-migration-status.md` : retrait de l'entrée active `kadi.kidas`, ajout du bloc `retired_paths` (`kadi/kidas`), mise à jour des dépendances/consommateurs de `kadi.root` et `kadi.core`.
- `scripts/ci_detect_quality_scope.py` : prise en charge de `retired_paths` (suppression/renommage déclenchant les tests v2 de remplacement ; ajout/modification sous chemin retiré bloqué par `ScopeDetectionError`).
- `mkdocs.yml` : retrait des entrées `kidas` de la navigation active (EN lignes 84-90 et FR lignes 145-151).
- `docs/en/kidas/index.md` et `docs/fr/kidas/index.md` : ajout d'un avertissement explicite d'archive historique v1.2.2 (fichiers conservés comme archive selon Option 5A).
- `docs/migration.md` : mise à jour de la section 4.2 pour refléter le retrait effectif de `kadi.kidas` et l'absence d'ouverture/conversion/suppression automatique de `~/.kadi/kidas_cache/kidas_cache.db`.

## 3. Décisions sur les composants adjacents et points différés (`T11-G2` à `T11-G6`)

| Sujet / Gate | Décision ratifiée en T11 | Justification et échéance |
|---|---|---|
| `T11-G2` (`WeatherSession`, `MarketSession` dans `kadi/__init__.py`) | **Différés (Option 2A)** | Maintenus dans `kadi/__init__.py` (`_DEPRECATED`) jusqu'aux Phases 4 (`kadi.weather`) et 5 (`kadi.market`). Tous les symboles et alias Kidas sont retirés. |
| `T11-G3` (`kadi/exceptions.py`) | **Préservé intact (Option 3B)** | Encore consommé par `kadi/_legacy/cache.py`, `kadi/_sources/`, `kadi/_utils/` et `kadi/weather/`. Retrait coordonné lors de la migration Phases 4/5. |
| `T11-G4` (`kadi/_legacy/`) | **Préservé en T11** | Consommé par `kadi._sources`, `kadi.market` et `kadi.weather`. Bloquant avant publication finale v2.0.0 (`ADR-0004`), retrait planifié en Phases 4/5. |
| `T11-G5` (`kadi/_sources/`) | **Préservé en T11** | Clients partagés (Open-Meteo, CHIRPS, SoilGrids, WFP, change) requis par `kadi.weather` et `kadi.market`. |
| `T11-G6` (Cache utilisateur `~/.kadi/kidas_cache/kidas_cache.db`) | **Jamais ouvert, converti ni supprimé** | Protection stricte des données locales utilisateur ; recalcul dans `kadi.cache.CacheStore` documenté dans `docs/migration.md`. |
| `G4` / `DE-3` et `QU-5` | **Restent `open`** | `kadi/processing/crops.py` non créé ; `kadi.processing` demeure au statut `in_progress` jusqu'à clôture transversale Phase 3. |
| `examples/kidas/` et `tests/reference/` | **Strictement préservés** | Notebooks historiques hors périmètre Phase 3 ; jeux de données et oracles gelés intacts. |
