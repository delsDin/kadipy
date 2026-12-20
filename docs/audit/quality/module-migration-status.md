# Inventaire et suivi de migration qualité des modules `kadi/`

Ce document suit l'état de migration Ruff, formatage, `mypy` strict et validation fonctionnelle de chaque module de `kadi/` pendant la refactorisation `v1.2.2` vers `v2.0.0`.

La source de vérité lue par la CI incrémentale est [module-migration-registry.json](module-migration-registry.json).

## 1. États de migration

- `not_started` : module legacy v1.2.2 non encore refactorisé.
- `in_progress` : module en cours de refactorisation (entre dans le périmètre `mypy` strict et Ruff bloquant).
- `quality_validated` : contrôles Ruff, formatage, `mypy` strict et tests du module réussis et approuvés.
- `integrated` : module validé dans l'intégration globale v2.0.0.

Un module ne peut jamais passer à `quality_validated` si ses contrôles ont été ignorés ou exécutés avec `continue-on-error: true`.

## 2. Inventaire et suivi de migration (fin de Phase 2 / audit T0 de Phase 3)

| Module | Chemin | Rôle | Dépendances internes directes | Tests associés | Ruff lint | Ruff format | Mypy strict | Validation fonctionnelle | Statut |
|---|---|---|---|---|---|---|---|---|---|
| `kadi.core` (socle v2.0.0) | `kadi/errors.py`, `config.py`, `cache.py`, `_http.py`, `_types.py` | Socle technique v2.0.0 (exceptions, `Settings`, `CacheStore`, `_http`, `_types`) | Aucune (contrat `import-linter` 4/4) | `tests/unit/test_{errors,config_v2,types,http,cache_v2}.py`, `tests/property/test_core_properties.py`, `tests/security/test_core_security.py` | 0 erreur | 5/5 conformes | `strict = true` (0 erreur) | 129 unitaires + 11 propriétés + 10 sécurité + doctests verts | `quality_validated` |
| `kadi._legacy` | `kadi/_legacy/` (3 fichiers) | Isolement transitoire des aides v1.2.2 (`config`, `cache`), à supprimer avant v2.0.0 | `kadi.root` | `tests/test_config.py`, `tests/test_cache.py` | 0 erreur | 3/3 conformes | Transitoire (`ignore_errors`) | Baseline v1.2.2 verte | `not_started` |
| `kadi` (`kadi.root`) | `kadi/__init__.py`, `exceptions.py` | Exports racine (chargement paresseux PEP 562 dans `__init__.py`, zéro effet de bord `CC-07`) et exceptions legacy | `kadi.io`, `kadi.kidas`, `kadi.market`, `kadi.weather` (paresseux) | `tests/test_root_api.py`, `tests/security/test_core_security.py`, `test_issue_200.py`, `test_issue_201.py`, `test_scrap_fuel.py` | Legacy (`exceptions.py`) | Legacy (`exceptions.py`) | Legacy (override `not_started`) | Baseline verte | `not_started` |
| `kadi._sources` | `kadi/_sources/` (6 fichiers) | Clients de sources partagées (Open-Meteo, CHIRPS, SoilGrids, WFP, change) ; préservé en Phase 3 pour `weather` et `market` | `kadi.root`, `kadi._legacy` | `tests/weather/`, `tests/test_market/` | 62 erreurs | 6/6 à reformater | Legacy (override `not_started`) | Baseline verte | `not_started` |
| `kadi._utils` | `kadi/_utils/` (2 fichiers) | Utilitaires partagés (coordonnées, réseau) | `kadi.root` | `tests/weather/` | 21 erreurs | 2/2 à reformater | Legacy (override `not_started`) | Baseline verte | `not_started` |
| `kadi.io` | `kadi/io/` (1 fichier) | Entrées-sorties (`ADR-0002`), audit T0 réalisé (Phase 3) | `kadi.kidas` (legacy ; sera découplé en Phase 3) | `tests/test_kidas/`, `tests/test_root_api.py` | 17 erreurs | 1/1 à reformater | Legacy (override `not_started`) | Baseline verte (151 + 7 tests) | `not_started` (audit T0 terminé ; passage `in_progress` au lot d'implémentation `kadi.io`) |
| `kadi.kidas` | `kadi/kidas/` (13 fichiers) | Pipeline legacy contenant l'unique usage résiduel de `pickle` (`cache.py`), à remplacer par `kadi.processing` en Phase 3 (`ADR-0003`) | `kadi.root` | `tests/test_kidas/` | 202 erreurs | 13/14 à reformater | Legacy (override `not_started`) | Baseline verte (151 tests) | `not_started` (en cours de remplacement en Phase 3) |
| `kadi.market` | `kadi/market/` (9 fichiers) | Marchés, prix, logistique, aide à la décision (gate D7 avant Phase 5) | `kadi._sources`, `kadi.root`, `kadi._legacy` | `tests/test_market/` | 158 erreurs | 9/10 à reformater | Legacy (override `not_started`) | Baseline verte (178 tests) | `not_started` |
| `kadi.weather` | `kadi/weather/` (7 fichiers) | Agroclimatologie, phénologie, hydrologie, risque (gate D6 avant Phase 4) | `kadi._sources`, `kadi._utils`, `kadi.root`, `kadi._legacy` | `tests/weather/` | 155 erreurs | 7/8 à reformater | Legacy (override `not_started`) | Baseline verte (131 tests) | `not_started` |

> **Note T0 (Option A approuvée le 2026-12-20) :** `module-migration-registry.json` reste volontairement inchangé durant l'audit T0 (voir [t0-audit-initial.md](../phase-3/t0-audit-initial.md), section 10). `kadi.io` passera à `in_progress` lors du premier lot modifiant `kadi/io/`, et `kadi.processing` sera ajouté au registre lors du premier lot créant `kadi/processing/__init__.py`.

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
