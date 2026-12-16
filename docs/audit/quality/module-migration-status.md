# Inventaire et suivi de migration qualite des modules `kadi/`

Ce document suit l'etat de migration Ruff, formatage, `mypy` strict et validation fonctionnelle de chaque module de `kadi/` pendant la refactorisation `v1.2.2` vers `v2.0.0`.

La source de verite lue par la CI incrémentale est [module-migration-registry.json](module-migration-registry.json).

## 1. Etats de migration

- `not_started` : module legacy v1.2.2 non encore refactorise.
- `in_progress` : module en cours de refactorisation (entre dans le perimetre `mypy` strict cible).
- `quality_validated` : controles Ruff, formatage, `mypy` strict et tests du module reussis et approuves.
- `integrated` : module valide dans l'integration globale v2.0.0.

Un module ne peut jamais passer a `quality_validated` si ses controles ont ete ignores ou executes avec `continue-on-error: true`.

## 2. Inventaire et suivi de migration (Phase 2)

| Module | Chemin | Role | Dependances internes directes | Tests associes | Ruff lint | Ruff format | Mypy strict | Validation fonctionnelle | Statut |
|---|---|---|---|---|---|---|---|---|---|
| `kadi.core` (socle v2.0.0) | `kadi/errors.py`, `config.py`, `cache.py`, `_http.py`, `_types.py` | Socle technique v2.0.0 (exceptions, `Settings`, `CacheStore`, `_http`, `_types`) | Aucune (hors `kadi._legacy` transitoire) | `tests/unit/test_{errors,config_v2,types,http,cache_v2}.py`, `tests/security/test_core_security.py` | 0 erreur | 5/5 conformes | `strict = true` (0 erreur) | 49 tests + doctests verts | `quality_validated` |
| `kadi._legacy` | `kadi/_legacy/` (3 fichiers) | Isolement transitoire des aides v1.2.2 (`config`, `cache`), a supprimer avant v2.0.0 | `kadi.root` | `tests/test_config.py`, `tests/test_cache.py` | 0 erreur | 3/3 conformes | Transitoire (`ignore_errors`) | Baseline v1.2.2 verte | `not_started` |
| `kadi` (`kadi.root`) | `kadi/__init__.py`, `exceptions.py` | Exports racine et exceptions legacy | `kadi.io`, `kadi.kidas`, `kadi.market`, `kadi.weather` | `tests/test_root_api.py`, `test_issue_200.py`, `test_issue_201.py`, `test_scrap_fuel.py` | Legacy | Legacy | Legacy (override `not_started`) | Baseline v1.2.2 verte | `not_started` |
| `kadi._sources` | `kadi/_sources/` (6 fichiers) | Clients de sources partagees (Open-Meteo, CHIRPS, SoilGrids, WFP, change) | `kadi.root` | `tests/weather/`, `tests/test_market/` | 85 erreurs | 6/6 a reformater | Legacy (override `not_started`) | Baseline v1.2.2 verte | `not_started` |
| `kadi._utils` | `kadi/_utils/` (2 fichiers) | Utilitaires partages (coordonnees, reseau) | `kadi.root` | `tests/weather/` | 21 erreurs | 2/2 a reformater | Legacy (override `not_started`) | Baseline v1.2.2 verte | `not_started` |
| `kadi.io` | `kadi/io/` (1 fichier) | Entrees-sorties (ADR-0002) | `kadi.kidas` (legacy ; sera decouple en Phase 2) | `tests/test_kidas/` | 17 erreurs | 1/1 a reformater | Legacy (override `not_started`) | Baseline v1.2.2 verte | `not_started` |
| `kadi.kidas` | `kadi/kidas/` (13 fichiers) | Pipeline legacy (remplace par `kadi.processing` en Phase 3, ADR-0003) | `kadi.root` | `tests/test_kidas/` | 202 erreurs | 13/14 a reformater | Legacy (override `not_started`) | Baseline v1.2.2 verte | `not_started` |
| `kadi.market` | `kadi/market/` (9 fichiers) | Marches, prix, logistique, aide a la decision (gate D7 avant Phase 5) | `kadi._sources`, `kadi.root` | `tests/test_market/` | 158 erreurs | 9/10 a reformater | Legacy (override `not_started`) | Baseline v1.2.2 verte | `not_started` |
| `kadi.weather` | `kadi/weather/` (7 fichiers) | Agroclimatologie, phenologie, hydrologie, risque (gate D6 avant Phase 4) | `kadi._sources`, `kadi._utils`, `kadi.root` | `tests/weather/` | 155 erreurs | 7/8 a reformater | Legacy (override `not_started`) | Baseline v1.2.2 verte | `not_started` |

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
