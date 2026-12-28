# Rapport de baseline et de validation T5 - Phénologie et GDD (`kadi.weather`)

| Champ | Valeur |
|---|---|
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| SHA d'entrée T5 | `be847c38fd0d77c06716dfd65d6bd0a5d320ad93` (PR #361 clôture T4 fusionnée après PR #360 `b4433b6`) |
| Branche de travail T5 | `feat/phase4-t5-season-growth` (fusionnée via PR #362) |
| PR et SHA de fusion | PR #362 fusionnée dans `refactor/v2.0.0` au commit `f5aa204b43f8e861832bec8706c3398d5a9bf9ea` (tête revue `18aca98630b070c37c4802e5d875569bf7ebde3d`) |
| Date | `2026-12-28` |
| Environnement | `.kadi_venv` (Python `3.14.4`) + environnement vierge sans `geo` vérifié |
| Statut registre `kadi.weather` | `not_started` (conservé conformément au plan Phase 4 ; T5 ne vaut pas validation globale de `kadi.weather`) |

---

## 1. Baseline T5.0 et arbitrages mainteneur (`2026-12-28`)

- **Baseline legacy avant implémentation (`be847c3`) :** `pytest tests/weather/test_phenology.py tests/weather/test_session.py` -> **`18 passed, 11 warnings in 1.23s`** (`0 %` de couverture historique sur `Phenology.cessation()`).
- **Arbitrages validés :**
  - **`1A` :** livrer les modules purs v2 `kadi/weather/season.py` et `kadi/weather/growth.py`, leurs exports dans `kadi/weather/__init__.py` et leur passage en `mypy --strict` dans `pyproject.toml`, tout en conservant `kadi/weather/session.py` transitoire et `tests/weather/` intacts jusqu'à la bascule homogène de la façade `Weather` en T8.
  - **`2A` :** publier `CROP_PARAMS` (`MappingProxyType` immuable, 5 cultures anglaises sans `"manioc"`) avec provenance primaire de `Tbase` et statut explicitement provisoire de `gdd_required` (en attente d'avis agronome/INRAB), documenté dans `docs/audit/phase-4/t5-scientific-parameters-register.md`.
  - **`3A` et `3B` :** Walter-Anyadike cumulatif progressif exigeant le seuil absolu de Walter (`>= 50.8 mm`) sur la fenêtre, rejet par `None` des fenêtres contenant des `NaN`, cessation à rebours `>= 20.0 mm` avec invariant strict `cessation >= onset`, comptage d'années calendaires complètes sans `NaN` (`reliable = (years_count >= 30)`), et rejet par `DataError` de toute période GDD comportant des températures manquantes (`FR-WE-44`, `CC-02`), plafond optionnel `t_upper` appliqué avant moyenne.
  - **`4` :** noms publics conformes à `weather-contracts.md` (`onset`, `cessation`, `OnsetResult`, `CessationResult`, `growing_degree_days`, `CROP_PARAMS`, `CropGrowthParams`, `GDDResult`), sans modifier `EXIGENCE.md`, `USE-CASE.md`, `tests/reference/`, `INVENTAIRE-NOMS-WEATHER.md` ni `module-migration-registry.json`, et inclusion/alignement de `docs/process/phase-4/06-plan-t5-phenologie-degres-jours-croissance-kadi-weather.md`.

---

## 2. Résultats de validation locale T5 (`.kadi_venv` avec `geo` et venv vierge sans `geo`)

| Contrôle | Résultat observé |
|---|---|
| `ruff check` et `ruff format --check` (`10` fichiers Python T5) | **`All checks passed!`** (`0` violation sur `8d521ce` et `18aca98`) |
| `ruff check --select C901 <= 10` (`__init__.py`, `season.py`, `growth.py`) | **`All checks passed!`** (`0` violation sur `8d521ce` et `18aca98`) |
| `uv lock --check` | **`Resolved 93 packages`** (exécuté sur `8d521ce` ; `pyproject.toml` et `uv.lock` inchangés dans `18aca98`) |
| `uv run --locked --no-sync mypy` (configuration globale incluant `season` et `growth` en strict) | **`Success: no issues found in 50 source files`** (vérifié sur `18aca98`) |
| `uv run --locked --no-sync lint-imports` | **`Analyzed 48 files, 109 dependencies. Contracts: 5 kept, 0 broken.`** (vérifié sur `18aca98`) |
| Suite météo v2 (`tests/{unit,property,security,integration,performance}/weather/`) avec couverture branches (`--cov=kadi.weather`) | **`233 passed`** en `10,00 s` sur `8d521ce` (`growth.py` : **`99 %`** `135` stmts, `0` miss, `56` branches, `1` partielle ; `season.py` : **`98 %`** `266` stmts, `4` miss, `100` branches, `4` partielles ; `series.py` : **`99 %`**, `providers.py` : **`98 %`**, `location.py` : **`100 %`**, `_benin_boundary.py` : **`100 %`**) ; tests ciblés `growth` + propriétés + oracles UC-2 sur `18aca98` : **`20 passed`** en `1,40 s` (incluant `test_sorghum_uses_hammer_1993_base_temperature_11_c`) |
| Doctests (`--doctest-modules location.py providers.py series.py season.py growth.py`) | **`11 passed`** en `0,46 s` sur `8d521ce` ; doctest `growth.py` revérifié sur `18aca98` (**`1 passed`** en `0,39 s`, rapportés séparément de `pytest tests/`) |
| Suite complète hors ligne avec `--extra geo` (`uv run --locked --no-sync python -m pytest tests/ -q`, identique à `.github/workflows/tests.yml`) | **`1 358 passed, 1 skipped` (`xlrd`), `6 deselected` (`integration`)** en `52,55 s` sur `18aca98` (`1 357 passed` sur `8d521ce` avant l'ajout du test de régression `sorghum`) |
| Environnement vierge **sans** `--extra geo` (commande exacte de `tests-no-geo`) | **`ZERO-GEO T5 IMPORT CHECK OK` ; `230 passed, 10 skipped`** en `10,52 s` localement sur `8d521ce` + job CI `Base install without geo extra (Python 3.12)` vert sur `18aca98` (`season` et `growth` tournent intégralement sans `geo`) |

---

## 3. Correspondance des tests historiques (`tests/weather/test_phenology.py` conservé intact)

- `tests/weather/test_phenology.py` (`11` tests) et `tests/weather/test_session.py` (`7` tests) restent intacts et verts jusqu'à la bascule de la façade `Weather` en T8 (`1A`).
- Leurs équivalents v2 enrichis résident dans `tests/unit/weather/test_season.py`, `tests/unit/weather/test_growth.py`, `tests/property/weather/test_season_growth_properties.py`, `tests/integration/weather/test_uc2_phenology_oracles.py`, `tests/performance/weather/test_season_growth_performance.py` et `tests/security/weather/test_weather_io.py`.

---

## 4. Résultats CI GitHub Actions et fusion PR #362 (`18aca98630b070c37c4802e5d875569bf7ebde3d`)

- **PR #362 fusionnée dans `refactor/v2.0.0` :** `f5aa204b43f8e861832bec8706c3398d5a9bf9ea` (`2` commits : `8d521ce` implémentation T5 + `18aca98` alignement de `CROP_PARAMS["sorghum"].t_base_c` de `10.0` à `11.0 °C` selon Hammer, Carberry & Muchow, 1993, *Field Crops Research* 33(3), 293-310).
- **Tests (`run 52379377716`) :** `Python 3.12` (`success`), `Python 3.13` (`success`), `Python 3.14` (`success`), `Base install without geo extra (Python 3.12)` (`success`), `Excel optional extra (.xls, Python 3.12)` (`success`), `Offline integration (UC-1, UC-7, UC-10, Python 3.12)` (`success`).
- **Quality (`run 52379377944`) :** `quality-gate` (`Detect quality scope`, `Ruff targeted (blocking)`, `Mypy targeted (blocking)`, `Tests targeted (blocking)`, `Import contracts (blocking)`) (`success`), `Global quality advisory (kadi/)` (`success`).
- **Sécurité :** `Gitleaks secret scan` (`run 52379377959`, `success`), `CodeQL`, `Analyze (python)` et `Analyze (actions)` (`run 52379368551`, `success`).
- **Intégration réseau réel (rapportée séparément, non bloquante `continue-on-error: true`) :** `Tests d'intégration (réseau réel)` (`run 52379377716`, `job 162016900650`) terminé en `success` (`2026-12-28T20:35:37Z`) ; conformément à la politique CI, ce job non bloquant reste toujours évalué séparément des suites déterministes hors ligne.

---

## 5. Réserves et étapes suivantes maintenues ouvertes

- **Clôture T5 effectuée :** PR #362 fusionnée (`f5aa204`) avec `17/17` contrôles CI bloquants verts sur `18aca98`.
- **Façade `Weather` (`FR-WE-71`, `FR-WE-72`) :** bascule homogène de `Weather.history`, `Weather.onset`, `Weather.cessation` et `Weather.growing_degree_days` reportée à T8 (`1A`).
- **Lots suivants non démarrés :** T6 (`water.py`), T7 (`drought.py`), T8 (`simulation.py`, `report.py`, `session.py`), T9 (clôture globale `kadi.weather`).
- **Réserves antérieures inchangées :** `G4 / DE-3`, `QU-5`, `SPEC-006`, `D7`, `DC-WE-03`, `DC-WE-04`, consultations externes (`pending`, notamment validation variétale INRAB sur `CROP_PARAMS.gdd_required`), et statut `not_started` de `kadi.weather` dans `docs/audit/quality/module-migration-registry.json`.
