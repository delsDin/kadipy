# Matrice T11 : migration des API et correspondance des 27 fichiers (151 tests) de `tests/test_kidas/`

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 |
| Lot | Phase 3, lot T11 (Migration, suppression et sécurisation) |
| Date | 2026-12-26 |
| Baseline | `refactor/v2.0.0` (`ab6637f`) |
| Références | `ADR-0002`, `ADR-0003`, `ADR-0004`, `ADR-0007`, `ADR-0008`, `ADR-0009`, `io-contracts.md`, `processing-contracts.md` |

## 1. Matrice complète des API historiques `kadi.kidas` -> KadiPy 2.0.0

| Symbole v1.2.2 | Statut T11 | Remplacement v2.0.0 | Notes contractuelles |
|---|---|---|---|
| `kadi.kidas.Source`, `DataSource` | Retiré (`ADR-0004`) | Fonctions pures `kadi.io.*` | Fin des classes de source mutables. |
| `CSVSource`, `CSVDataSource` | Remplacé | `kadi.io.read_csv`, `write_csv`, `info`, `ping` | Détection déterministe, `on_bad_lines="error"`, conservation verbatim des valeurs manquantes. |
| `ExcelSource`, `ExcelDataSource` | Remplacé | `kadi.io.list_sheets`, `read_excel`, `write_excel`, `info`, `ping` | Détection d'en-tête par feuille, vraies plages fusionnées `.xlsx` uniquement (zéro `ffill` global), `.xls` en lecture via `kadipy[xls]`. |
| `JSONSource`, `JSONDataSource` | Remplacé | `kadi.io.read_json`, `write_json`, `info`, `ping` | RFC 8259 strict, aplatissement itératif, détection de collisions, 4 orientations d'écriture. |
| `NetCDFSource`, `NetCDFDataSource` | Remplacé | `kadi.io.read_netcdf`, `write_netcdf`, `info` | Imports paresseux `xarray`/`netCDF4` (`ADR-0009`), multi-variables, tranches inclusives ascendantes/descendantes, UTC strict, zéro emprise Bénin implicite. |
| `APISource`, `APIDataSource` | Remplacé | `kadi.io.read_api`, `write_api`, `ping` + `kadi._http.HttpClient` | HTTPS obligatoire (`CC-08`), injection explicite `HttpRequester` (`ADR-0007`), Bearer header uniquement (`CC-15`). |
| `Cleaner`, `DataCleaner` | Remplacé | `kadi.processing.clean`, `drop_duplicates`, `impute`, `drop_outliers`, `parse_dates`, `normalize_text`, `strip_chars` | Fonctions pures non mutantes, `OutlierResult` sans perte de données, `CleaningReport` figé. |
| `Validator`, `DataValidator` | Remplacé | `kadi.processing.validate`, `check_schema`, `check_ranges`, `check_coordinates`, `check_unique`, `check_reference`, `score` | `CheckResult`, `QualityScore` et `ValidationReport` figés, positions 0-based, messages anglais sans valeurs brutes (`CC-15`). |
| `Normalizer`, `DataNormalizer` | Remplacé (générique) / Différé (tables natives) | `kadi.processing.snake_case_columns`, `convert_units`, `convert_currency`, `to_crop_code`, `to_market`, `add_geometry` | `rate`, `mapping` et `reference` explicites ; tables natives cultures/marchés différées par `G4`/`DE-3`. |
| `Pipeline`, `DataPipeline` | Remplacé | `kadi.processing.Pipeline`, `PipelineStep`, `PipelineCachePort`, `PipelineResult`, `PipelineReport`, `StepReport` | Allowlist statique, sérialisation JSON versionnée, SHA-256 déterministe, `on_error` (`raise`/`continue`), zéro `pickle`. |
| `Cache`, `DataCache` | Remplacé | `kadi.cache.CacheStore`, `CacheStorePipelineAdapter` | Stockage SQLite unique (`D-CACHE-01`), TTL par appel, version de schéma, écriture atomique, zéro `pickle`, aucune lecture de `kidas_cache.db`. |
| `load_clean`, `load_and_clean` | Retiré (`ADR-0004`) | Composition explicite de `kadi.processing.Pipeline` ou appels `kadi.io` + `kadi.processing` | Aucun alias global caché. |

## 2. Correspondance des 27 fichiers supprimés (25 fichiers `test_*.py` + 2 supports, 151 tests)

Légende des décisions :
- **Conserver (couvert v2)** : comportement contractuel préservé et déjà prouvé par un test v2 existant (ou renforcé en T11).
- **Remplacer (contrat v2)** : comportement repris avec une nouvelle signature ou un nouveau contrat d'erreur/retour v2.
- **Retirer (ADR-0004)** : comportement ou API v1 volontairement abandonné (shims, alias dépréciés, cache `pickle`, `ffill` global, emprise Bénin implicite).
- **Différer (`G4`/`DE-3`)** : comportement dépendant des tables natives de cultures/marchés encore bloquées par `G4`/`DE-3`.

| Fichier legacy (`tests/test_kidas/`) | Nb tests | Décision | Preuve v2 / justification |
|---|---:|---|---|
| `__init__.py` (support) | 0 | Retirer (ADR-0004) | Marqueur de package de la suite legacy `tests/test_kidas/`. |
| `conftest.py` (support) | 0 | Retirer (ADR-0004) | Fixture autouse substituant `kadi.kidas.pipeline.Cache` ; inutile car `kadi.cache.CacheStore` ne touche jamais `HOME` sans chemin explicite (`tests/security/test_core_security.py`). |
| `test_csv_source.py` | 16 | Conserver (14) / Retirer (2) | 14 comportements `ping`/`info`/encodage/séparateur/lecture/écriture couverts par `tests/unit/io/test_csv.py` et `test_dispatch.py` ; 2 tests v1 retirés (`CSVDataSource` warning, attribut mutable `_last_read`). |
| `test_sources.py` | 29 | Conserver (18) / Remplacer (8) / Retirer (3) | Excel (7 couverts par `test_excel.py` + `test_dispatch.py`, `test_unmerge_forward_fill` retiré car `ffill` global interdit en v2), JSON (7 couverts par `test_json.py` + `test_dispatch.py`), API (5 couverts par `test_api.py` + `test_http.py`, `APIDataSource` warning retiré), Cache (8 remplacés par `tests/unit/test_cache_v2.py` + `test_pipeline_cache_adapter.py`, historique v1 retiré). |
| `test_netcdf_source.py` | 5 | Conserver (3) / Remplacer (1) / Retirer (1) | `info`/dimensions, écriture et erreurs couverts par `test_netcdf.py` + `test_dispatch.py` ; emprise Bénin implicite remplacée par bornes explicites `lat_bounds`/`lon_bounds` (`test_netcdf.py`) ; alias déprécié retiré (`ADR-0004`). |
| `test_optional_netcdf.py` | 1 | Conserver | Couvert par `tests/security/io/test_netcdf_security.py` (blocage isolé `xarray`/`netCDF4` via `sys.meta_path`). |
| `test_processing.py` | 61 | Conserver (37) / Remplacer (17) / Différer (4) / Retirer (3) | `TestCleaner` (15) couverts par `tests/unit/processing/test_clean.py` ; `TestValidator` (16) couverts par `test_validate.py` ; `TestNormalizer` (10 : 6 couverts par `test_normalize.py`, 4 tests de dictionnaires intégrés `std_crops`/`std_markets`/`mappings` différés par `G4`/`DE-3`) ; `TestPipeline` (20 : 17 couverts/remplacés par `test_pipeline.py` + `test_uc7_pipeline_cache.py`, 3 tests spécifiques clé 16 caractères / raccourcis fluides v1 retirés par `ADR-0004`). |
| `test_issue_65.py` | 1 | Conserver | Restitution du rapport depuis le cache et distinction des étapes couvertes par `test_uc7_pipeline_cache.py` et `test_pipeline.py`. |
| `test_issue_177.py` | 3 | Conserver | Conservation des valeurs manquantes par `drop_outliers` (`iqr`, `zscore`, `mad`) couverte par `tests/unit/processing/test_clean.py`. |
| `test_issue_179.py` | 1 | Conserver | Marchés vides / manquants sans coordonnées couverts par `tests/unit/processing/test_normalize.py`. |
| `test_issue_180.py` | 1 | Remplacer | Géolocalisation `to_market` (`market_lat`, `market_lon`) couverte par `tests/unit/processing/test_normalize.py` (rapport stateful v1 retiré). |
| `test_issue_181.py` | 1 | Conserver | Réessais sur timeout couverts par `tests/unit/test_http.py` (`HttpClient`). |
| `test_issue_182.py` | 1 | Conserver | Détection indépendante de ligne d'en-tête par feuille Excel couverte par `tests/unit/io/test_excel.py`. |
| `test_issue_183.py` | 1 | Conserver | Tranchage NetCDF sur axes décroissants couvert par `tests/unit/io/test_netcdf.py` et `tests/property/io/test_netcdf_properties.py`. |
| `test_issue_184.py` | 1 | Conserver | Lecture NetCDF tabulaire dans `Pipeline.run` couverte par `tests/unit/processing/test_pipeline.py::test_pipeline_reads_csv_excel_json_and_netcdf_via_kadi_io`. |
| `test_issue_185.py` | 4 | Remplacer (2) / Différer (2) | Arguments nommés déclaratifs pour `convert_units`/`convert_currency` dans `Pipeline` couverts par `test_pipeline.py` ; dictionnaires natifs `std_crops`/`std_markets` différés par `G4`/`DE-3` (appels positionnels v1 retirés par `ADR-0004`). |
| `test_issue_202.py` | 1 | Conserver | Indépendance des rapports `PipelineReport` entre exécutions garantie par dataclasses figées et vérifiée dans `test_pipeline.py`. |
| `test_issue_203.py` | 2 | Conserver | Distinction cache hit vs lecture disque et isolation vis-à-vis de `HOME` couvertes par `test_uc7_pipeline_cache.py` et `test_core_security.py`. |
| `test_issue_204.py` | 1 | Conserver | Comptage de toutes les occurrences dupliquées avec `keep=False` couvert par `tests/unit/processing/test_clean.py`. |
| `test_issue_205.py` | 1 | Conserver | Acceptation des résolutions `datetime64` (`s`, `ms`, `us`, `ns`) dans `check_schema` couverte par `tests/unit/processing/test_validate.py`. |
| `test_issue_206.py` | 2 | Remplacer | En v2, `check_unique` exige un `subset` non vide (`ValidationError(argument="subset")`, couvert par `test_validate.py`). |
| `test_issue_208.py` | 2 | Conserver | Inspection Excel `info()` et détection d'en-tête `auto` / explicite couvertes par `tests/unit/io/test_dispatch.py` et `test_excel.py`. |
| `test_pipeline_cleaning_diagnostics.py` | 1 | Remplacer | En v2, `Pipeline` exécute des étapes pures sans modifier le `DataFrame` d'entrée (`test_pipeline.py`, `test_pipeline_properties.py`). |
| `test_pipeline_excel_cache.py` | 1 | Conserver | Séparation des clés de cache par feuille Excel couverte par `tests/integrations/io_processing/test_uc7_pipeline_cache.py::test_uc7_multisheet_excel_does_not_collide_in_cache`. |
| `test_pipeline_normalization_report.py` | 1 | Remplacer | Rapports immuables par exécution dans `PipelineReport.steps` (`test_pipeline.py`). |
| `test_pipeline_normalization_routes.py` | 4 | Remplacer (2) / Retirer (2) | Routage allowlisté vers `normalize` couvert par `test_pipeline.py` ; noms legacy `norm_cols` et routes non nommées retirés (`ADR-0004`). |
| `test_pipeline_validation.py` | 9 | Conserver (6) / Remplacer (2) / Retirer (1) | Exécution de toutes les fonctions `validate` (`check_schema`, `check_ranges`, `check_coordinates`, `check_unique`, `check_reference`, `score`, `validate`) et rejet des paramètres non nommés couverts par `test_pipeline.py` ; alias legacy `check_fk` retiré (`ADR-0004`). |
| **Total (27 fichiers : 25 tests + 2 supports)** | **151** | **Couverture complète auditée** | **Somme vérifiée ligne par ligne et par collecte réelle sur la baseline `ab6637f` (`pytest tests/test_kidas/ --collect-only -q` -> `151 tests collected`). Aucun comportement contractuel v2 perdu ; scénarios UC-1, UC-7 et UC-10 vérifiés de bout en bout dans `tests/integrations/io_processing/`.** |
