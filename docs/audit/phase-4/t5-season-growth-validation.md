# Rapport de baseline et de validation T5 - Phénologie et GDD (`kadi.weather`)

| Champ | Valeur |
|---|---|
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| SHA d'entrée T5 | `be847c38fd0d77c06716dfd65d6bd0a5d320ad93` (PR #361 clôture T4 fusionnée après PR #360 `b4433b6`) |
| Branche de travail T5 | `feat/phase4-t5-season-growth` |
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
| `ruff check` et `ruff format --check` (`10` fichiers Python T5) | **`All checks passed!`** ; **`10 files already formatted`** |
| `ruff check --select C901 <= 10` (`__init__.py`, `season.py`, `growth.py`) | **`All checks passed!`** (`0` violation) |
| `uv lock --check` | **`Resolved 93 packages`** |
| `uv run --locked --no-sync mypy` (configuration globale incluant `season` et `growth` en strict) | **`Success: no issues found in 50 source files`** |
| `uv run --locked --no-sync lint-imports` | **`Analyzed 48 files, 109 dependencies. Contracts: 5 kept, 0 broken.`** |
| Suite météo v2 (`tests/{unit,property,security,integration,performance}/weather/`) avec couverture branches (`--cov=kadi.weather`) | **`233 passed`** en `10,00 s` (`0` échec) ; `growth.py` : **`99 %`** (`135` stmts, `0` miss, `56` branches, `1` partielle), `season.py` : **`98 %`** (`266` stmts, `4` miss, `100` branches, `4` partielles), `series.py` : **`99 %`**, `providers.py` : **`98 %`**, `location.py` : **`100 %`**, `_benin_boundary.py` : **`100 %`** |
| Doctests (`--doctest-modules location.py providers.py series.py season.py growth.py`) | **`11 passed`** en `0,46 s` (rapportés séparément de `pytest tests/`) |
| Suite complète hors ligne avec `--extra geo` (`uv run --locked --no-sync python -m pytest tests/ -q`, identique à `.github/workflows/tests.yml`) | **`1 357 passed, 1 skipped` (`xlrd`), `6 deselected` (`integration`)** en `56,32 s` |
| Environnement vierge **sans** `--extra geo` (commande exacte de `tests-no-geo`) | **`ZERO-GEO T5 IMPORT CHECK OK` ; `230 passed, 10 skipped`** en `10,52 s` (`0` échec ; `season` et `growth` tournent intégralement sans `geo`) |

---

## 3. Correspondance des tests historiques (`tests/weather/test_phenology.py` conservé intact)

- `tests/weather/test_phenology.py` (`11` tests) et `tests/weather/test_session.py` (`7` tests) restent intacts et verts jusqu'à la bascule de la façade `Weather` en T8 (`1A`).
- Leurs équivalents v2 enrichis résident dans `tests/unit/weather/test_season.py`, `tests/unit/weather/test_growth.py`, `tests/property/weather/test_season_growth_properties.py`, `tests/integration/weather/test_uc2_phenology_oracles.py`, `tests/performance/weather/test_season_growth_performance.py` et `tests/security/weather/test_weather_io.py`.

---

## 4. Réserves et étapes suivantes maintenues ouvertes

- **CI multi-version et revue PR :** la validation GitHub Actions (`Python 3.12`/`3.13`/`3.14`, `tests-no-geo`, `quality-gate` incluant `Mypy targeted` sur `season.py` et `growth.py`) reste à observer après ouverture de la PR T5.
- **Façade `Weather` (`FR-WE-71`, `FR-WE-72`) :** bascule homogène de `Weather.history`, `Weather.onset`, `Weather.cessation` et `Weather.growing_degree_days` reportée à T8 (`1A`).
- **Lots suivants non démarrés :** T6 (`water.py`), T7 (`drought.py`), T8 (`simulation.py`, `report.py`, `session.py`), T9 (clôture globale `kadi.weather`).
- **Réserves antérieures inchangées :** `G4 / DE-3`, `QU-5`, `SPEC-006`, `D7`, `DC-WE-03`, `DC-WE-04`, consultations externes (`pending`, notamment validation variétale INRAB sur `CROP_PARAMS.gdd_required`), et statut `not_started` de `kadi.weather` dans `docs/audit/quality/module-migration-registry.json`.
