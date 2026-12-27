# Inventaire et suivi de migration qualité des modules `kadi/`

Ce document suit l'état de migration Ruff, formatage, `mypy` strict et validation fonctionnelle de chaque module de `kadi/` pendant la refactorisation `v1.2.2` vers `v2.0.0`.

La source de vérité lue par la CI incrémentale est [module-migration-registry.json](module-migration-registry.json).

## 1. États de migration

- `not_started` : module legacy v1.2.2 non encore refactorisé.
- `in_progress` : module en cours de refactorisation (entre dans le périmètre `mypy` strict et Ruff bloquant).
- `quality_validated` : contrôles Ruff, formatage, `mypy` strict et tests du module réussis et approuvés.
- `integrated` : module validé dans l'intégration globale v2.0.0.

Un module ne peut jamais passer à `quality_validated` si ses contrôles ont été ignorés ou exécutés avec `continue-on-error: true`.

## 2. Inventaire et suivi de migration (Phase 3, lot T11 retrait de `kadi.kidas`)

| Module | Chemin | Rôle | Dépendances internes directes | Tests associés | Ruff lint | Ruff format | Mypy strict | Validation fonctionnelle | Statut |
|---|---|---|---|---|---|---|---|---|---|
| `kadi.core` (socle v2.0.0) | `kadi/errors.py`, `config.py`, `cache.py`, `_http.py`, `_types.py` | Socle technique v2.0.0 (exceptions, `Settings`, `CacheStore` + `CacheStorePipelineAdapter`, `_http`, `_types`) | Aucune (contrat `import-linter` 5/5) | `tests/unit/test_{errors,config_v2,types,http,cache_v2}.py`, `tests/unit/processing/test_pipeline_cache_adapter.py`, `tests/property/test_core_properties.py`, `tests/security/test_{core,deserialization}_security.py` | 0 erreur | 5/5 conformes | `strict = true` (0 erreur) | Unitaires, adaptateur pipeline, propriétés, sécurité (incluant scanner AST global) et doctests verts | `quality_validated` |
| `kadi._legacy` | `kadi/_legacy/` (3 fichiers) | Isolement transitoire des aides v1.2.2 (`config`, `cache`), à supprimer avant v2.0.0 (Phases 4/5) | `kadi.root` | `tests/test_config.py`, `tests/test_cache.py` | 0 erreur | 3/3 conformes | Transitoire (`ignore_errors`) | Baseline v1.2.2 verte | `not_started` |
| `kadi` (`kadi.root`) | `kadi/__init__.py`, `exceptions.py` | Exports racine (chargement paresseux PEP 562, réexports I/O v2 complets, symboles/alias Kidas retirés en T11, `WeatherSession`/`MarketSession` reportés aux Phases 4/5) et `exceptions.py` préservé pour météo/marché | `kadi.io`, `kadi.market`, `kadi.weather` (paresseux) | `tests/test_root_api.py`, `tests/security/test_core_security.py`, `tests/test_scrap_fuel.py` | Legacy (`exceptions.py`) | Legacy (`exceptions.py`) | Legacy (override `not_started`) | Baseline verte | `not_started` |
| `kadi._sources` | `kadi/_sources/` (6 fichiers) | Clients de sources partagées (Open-Meteo, CHIRPS, SoilGrids, WFP, change) ; préservé en Phase 3 pour `weather` et `market` | `kadi.root`, `kadi._legacy` | `tests/weather/`, `tests/test_market/` | 62 erreurs | 6/6 à reformater | Legacy (override `not_started`) | Baseline verte | `not_started` |
| `kadi._utils` | `kadi/_utils/` (2 fichiers) | Utilitaires partagés (coordonnées, réseau) | `kadi.root` | `tests/weather/` | 21 erreurs | 2/2 à reformater | Legacy (override `not_started`) | Baseline verte | `not_started` |
| `kadi.io` | `kadi/io/` (`__init__.py`, `csv.py`, `excel.py`, `json.py`, `netcdf.py`, `api.py`) | Entrées-sorties (`ADR-0002`, `ADR-0007`), surface complète v2.0.0 livrée (T2 CSV, T3 Excel, T4 JSON, T5 NetCDF, T6 API et dispatch `write`/`info`/`ping`) | `kadi.errors` uniquement (`import-linter` vérifié, 5/5 contrats) | `tests/unit/io/test_{csv,excel,json,netcdf,api,api_client_conformance,dispatch}.py`, `tests/property/io/test_{csv,excel,json,netcdf,api,dispatch}_properties.py`, `tests/security/io/test_{csv,excel,json,netcdf,api,dispatch}_security.py` | 0 erreur | 6/6 conformes | `strict = true` (0 erreur) | 288 tests ciblés + doctests verts, couverture lignes+branches 90 % | `quality_validated` |
| `kadi.processing` | `kadi/processing/` (`__init__.py`, `clean.py`, `validate.py`, `normalize.py`, `pipeline.py`) | Préparation tabulaire pure en mémoire et pipeline déclaratif (`ADR-0003`, `ADR-0008`), lots T7 `clean`, T8 `validate`, T9 `normalize` générique et T10 `pipeline` livrés (`crops.py` différé par G4/DE-3) | `kadi.errors` et `kadi.io` (import paresseux dans `pipeline.py`, `import-linter` 5/5) | `tests/unit/processing/`, `tests/property/processing/`, `tests/security/processing/`, `tests/integration/processing/`, `tests/integration/io_processing/` | 0 erreur | 5/5 conformes | `strict = true` (0 erreur) | Sous-modules `clean`, `validate`, `normalize` et `pipeline` + scénarios hors ligne UC-1, UC-7 et UC-10 validés (Phase 3 clôturée sous réserves explicites via PR #348, SHA `44c89e5` ; `crops.py` bloqué `G4`/`DE-3`, `QU-5` ouvert) | `in_progress` |
| `kadi.market` | `kadi/market/` (9 fichiers) | Marchés, prix, logistique, aide à la décision (gate D7 avant Phase 5) | `kadi._sources`, `kadi.root`, `kadi._legacy` | `tests/test_market/` | 158 erreurs | 9/10 à reformater | Legacy (override `not_started`) | Baseline verte (178 tests) | `not_started` |
| `kadi.weather` | `kadi/weather/` (7 fichiers) | Agroclimatologie, phénologie, hydrologie, risque (gate D6 avant Phase 4) | `kadi._sources`, `kadi._utils`, `kadi.root`, `kadi._legacy` | `tests/weather/` | 155 erreurs | 7/8 à reformater | Legacy (override `not_started`) | Baseline verte (131 tests) | `not_started` |

> **Note Phase 3 (PR #329 à #348, clôture sous réserves au SHA `44c89e5`) :** le package legacy `kadi.kidas` (unique résidu de `pickle` en production) et sa suite `tests/test_kidas/` ont été retirés en T11 ; le chemin `kadi/kidas` est verrouillé dans `retired_paths` du registre pour empêcher toute réintroduction. `kadi.io` demeure `quality_validated` (`90,40 %` combiné lignes+branches sans `xlrd` sur `96bd8a5`). La Phase 3 est clôturée sous réserves explicites via la PR #348 (SHA `44c89e5`), sans clôturer ces réserves : `kadi.processing` reste au statut `in_progress` tant que `G4`/`DE-3` et `QU-5` restent ouverts (et `D6`, `SPEC-006` demeurent suivis). `kadi._legacy`, `kadi._sources` et `kadi.exceptions` sont préservés pour les domaines non migrés (`kadi.weather`, `kadi.market`) et planifiés pour retrait coordonné en Phases 4 et 5.

Total archive dans [ruff-mypy-baseline-v1.2.2.txt](ruff-mypy-baseline-v1.2.2.txt) :
- `ruff check kadi/` : 689 erreurs (571 auto-corrigibles)
- `ruff format --check kadi/` : 42 fichiers a reformater, 3 conformes
- `mypy --strict kadi/` : 391 erreurs dans 39 fichiers sur 42

## 3. Procedure de promotion d'un module vers le strict

Lorsqu'un module entre en migration (Phase 2 et suivantes) :

1. Mettre a jour son statut dans [module-migration-registry.json](module-migration-registry.json) (`in_progress`, puis `quality_validated` apres validation approuvee).
2. Dans [pyproject.toml](../../../pyproject.toml), retirer ce module du bloc transitoire `[[tool.mypy.overrides]]` (`ignore_errors = true`) et l'ajouter au bloc `[[tool.mypy.overrides]]` (`strict = true`).
3. Verifier localement `ruff check`, `ruff format --check`, `mypy <chemin>` (sans `--strict` global) et `pytest` sur le module et ses consommateurs.
4. Mettre a jour le tableau ci-dessus dans la meme PR.

## 4. Criteres de bascule vers une CI globale bloquante

La bascule vers une CI globale bloquante sur tout `kadi/` sera decidee par le mainteneur lorsque :

- tous les modules recenses auront atteint `quality_validated` ou `integrated` ;
- le bloc transitoire `ignore_errors = true` aura ete entierement supprime de `pyproject.toml` ;
- `ruff check kadi/` et `ruff format --check kadi/` passeront a 0 erreur ;
- `mypy --strict kadi/` passera a 0 erreur ;
- la suite complete `pytest` passera sur la matrice Python cible ;
- le mainteneur approuvera le retrait de `continue-on-error: true` du job global.
