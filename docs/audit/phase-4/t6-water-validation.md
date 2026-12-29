# Rapport de baseline et de validation T6 - Hydrologie et bilan hydrique (`kadi.weather.water`)

| Champ | Valeur |
|---|---|
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| SHA d'entrée T6 | `347ada1` (PR #363 clôture T5 fusionnée après PR #362 `f5aa204`) |
| Branche de travail T6 | `feat/phase4-t6-water` |
| Date | `2026-12-29` |
| Environnement | `.kadi_venv` (Python `3.14.4`) + environnement vierge sans `geo` vérifié |
| Statut registre `kadi.weather` | `not_started` (conservé conformément au plan Phase 4 ; T6 ne vaut pas validation globale de `kadi.weather`) |

---

## 1. Baseline T6.0 et arbitrages mainteneur (`2026-12-29`)

- **Baseline legacy avant implémentation (`347ada1`) :** `pytest tests/weather/test_hydrology.py tests/weather/test_issue_186.py tests/weather/test_session_detected_soil.py` -> **`10 passed, 7 warnings in 0.85s`** (`Hydrology.runoff_cn()` à `0 %` de couverture ; défaut P1 `et0_fao56_penman` avec `z=200 m` codé en dur et `rnl=0.2*Rs`).
- **Arbitrages validés :**
  - **`1B` :** livrer le module pur v2 `kadi/weather/water.py` (13 symboles exportés dans `kadi/weather/__init__.py` et inscrit en `mypy --strict` dans `pyproject.toml`) **et** migrer dès T6 `Weather.water_balance(...)` et `Weather.water_balance_report(...)` dans `kadi/weather/session.py` (réutilisation en mémoire de l'historique `FR-WE-72`, détection SoilGrids paresseuse sans écrasement et sans repli silencieux, retrait de l'enveloppe legacy `Weather.et0_hargreaves`), tout en conservant `kadi/weather/hydrology.py` et `tests/weather/test_hydrology.py` / `test_issue_186.py` / `test_performance.py` intacts jusqu'au retrait coordonné en T8/T9.
  - **`2A-1` :** publier `CROP_KC` (`MappingProxyType` immuable à 2 niveaux, 5 cultures anglaises sans `"manioc"`, stades `"initial"`, `"mid"`, `"end"`, rejet par `ValidationError` de `"ini"` / `"late"` / culture inconnue) selon FAO-56 Table 12 (`maize` grain sec `end=0.35`, `cassava` An 1 `mid=0.80/end=0.30`), en documentant l'écart `maize end=0.35` vs `soil_crop_params.json late=0.60` et le suivi agronome INRAB dans `docs/audit/phase-4/t6-scientific-parameters-register.md`.
  - **`2B-1` :** publier `SOIL_PARAMS` (`MappingProxyType[SoilClass, SoilParameters]`, 4 classes anglaises `ferruginous`, `ferrallitic`, `sandy`, `loamy`, rejet des anciens noms français par `ValidationError(argument="soil")`) avec provenance explicitement **provisoire** (non mesurée sur parcelle, en attente de validation pédologue/INRAB) et injection de `SoilParameters` personnalisés (`UC-3` A3).
  - **`2C-1` :** appliquer les équations SCS-CN Hawkins et al. (1985) / Chow, Maidment & Mays (1988) avec les seuils AMC du contrat T1 (`12.5 / 35.5 mm`) tout en consignant la nuance NEH-4 (dormant `12.7 / 27.9 mm` vs croissance `35.6 / 53.3 mm`) dans le registre T6.
  - **`3A-1` :** utiliser `"penman_monteith"` dans `water_balance` uniquement lorsque `elevation_m is not None` et que les 3 colonnes Penman (`relative_humidity_pct`, `wind_speed_m_s`, `solar_radiation_mj_m2`) sont présentes ; lever `DataError` si `elevation_m` est fourni sans ces 3 colonnes (zéro repli silencieux vers Hargreaves) ; utiliser `"hargreaves"` lorsque `elevation_m is None`.
  - **`3B-1` :** lever `DataError(required_count, available_count, missing_count)` sur série vide, colonne manquante, lacune calendaire ou `NaN` (`FR-WE-58`, `CR-0003`) ; exposer les colonnes journalières en `float64` non arrondi (`precip_mm`, `runoff_mm`, `effective_precip_mm`, `et0_mm`, `etc_mm`, `deficit_mm`, `reserve_mm`, `stress_index`) via `.to_dataframe()` uniquement (zéro attribut `.daily`) ; compter `stress_days` par inégalité stricte `stress_index > stress_threshold`.
  - **`4` :** adopter les 13 noms publics approuvés de `kadi.weather.water`, aligner et inclure `docs/process/phase-4/07-plan-t6-hydrologie-bilan-hydrique-kadi-weather.md`, sans modifier `EXIGENCE.md`, `USE-CASE.md`, `tests/reference/`, `INVENTAIRE-NOMS-WEATHER.md`, `kadi/weather/README.md` ni `docs/audit/quality/module-migration-registry.json`.
  - **Clarification revue PR #364 (Option A) :** documentation explicite dans les docstrings de `water.py` et `session.py`, le registre scientifique T6 et `test_water.py` que `etc_mm` / `total_etc_mm` représentent la demande potentielle standard `ETc = Kc * ET0` (et non l'évapotranspiration réelle réduite `ETa = Ks * ETc` lorsque `reserve_mm == 0.0`) et que le défaut `initial_deficit_mm = 0.0` suppose un sol initialement à la capacité au champ (`reserve_mm = taw_mm`).

---

## 2. Résultats de validation locale T6 (`.kadi_venv` avec `geo` et venv vierge sans `geo`)

| Contrôle | Résultat observé |
|---|---|
| `ruff check` et `ruff format --check` (`12` fichiers Python T6 modifiés/créés, incluant `session.py`) | **`All checks passed!`** ; **`12 files already formatted`** |
| `ruff check --select C901 <= 10` (`__init__.py`, `water.py`, `session.py`) | **`All checks passed!`** (`0` violation) |
| `uv lock --check` | **`Resolved 93 packages`** |
| `uv run --locked --no-sync mypy` (configuration globale incluant `kadi.weather.water` en strict) | **`Success: no issues found in 51 source files`** |
| `uv run --locked --no-sync lint-imports` | **`Analyzed 49 files, 118 dependencies. Contracts: 5 kept, 0 broken.`** |
| Suite météo v2 (`tests/{unit,property,security,integration,performance}/weather/`) avec couverture branches (`--cov=kadi.weather`) | **`284 passed`** en `10,41 s` (`0` échec) ; `water.py` : **`99 %`** (`424` stmts, `2` miss, `118` branches, `1` partielle), `growth.py` : **`99 %`**, `series.py` : **`99 %`**, `season.py` : **`98 %`**, `providers.py` : **`98 %`**, `location.py` : **`100 %`**, `_benin_boundary.py` : **`100 %`** |
| Doctests (`--doctest-modules location.py providers.py series.py season.py growth.py water.py`) | **`17 passed`** en `0,48 s` (rapportés séparément de `pytest tests/`) |
| Oracles UC-3 et FAO-56 (`OR-WE-07`, `OR-WE-08`, `OR-WE-09`) | `OR-WE-07` (`water_balance_invariants_oracle.json`) : `min=2.1067`, `mean=4.5279`, `max=6.1974`, `sum=543.3461 mm`, `max(\|reserve+deficit-150\|)=0.0` ; `OR-WE-08` (FAO-56 Ex. 18 Uccle) : `3.8801 mm/j` (Eq. 17) et `3.7873 mm/j` (Eq. 19) ; `OR-WE-09` SCS-CN exact (`<= 1e-9 mm`) ; budget 10 ans (`3 650` j) `< 0,5 s` vérifié pour Hargreaves et Penman-Monteith |
| Suite complète hors ligne avec `--extra geo` (`uv run --locked --no-sync python -m pytest tests/ -q`, identique à `.github/workflows/tests.yml`) | **`1 409 passed, 1 skipped` (`xlrd`), `6 deselected` (`integration`)** en `58,91 s` (incluant `test_water_balance_potential_etc_at_exhaustion_and_field_capacity_default`) |
| Environnement vierge **sans** `--extra geo` (commande exacte de `tests-no-geo`) | **`ZERO-GEO T6 IMPORT CHECK OK` ; `280 passed, 10 skipped`** en `20,80 s` (`0` échec ; `water.py` et `Weather.water_balance` tournent intégralement sans `geo`) |

---

## 3. Correspondance des tests historiques et adaptations de façade (`1B`)

- `tests/weather/test_hydrology.py` (`8` tests), `tests/weather/test_issue_186.py` (`1` test) et `tests/weather/test_performance.py` restent intacts et verts sur `kadi.weather.hydrology.Hydrology` jusqu'à son retrait coordonné en T8/T9.
- `tests/weather/test_session_detected_soil.py`, `tests/weather/test_session.py` et `tests/integrations/test_weather_integration.py` ont été alignés sur la migration `1B` de `Weather.water_balance(...)` et `Weather.water_balance_report(...)`.
- La couverture v2 complète réside dans `tests/unit/weather/test_water.py`, `tests/property/weather/test_water_properties.py`, `tests/integration/weather/test_uc3_water_oracles.py`, `tests/performance/weather/test_water_performance.py`, `tests/unit/weather/test_providers.py` et `tests/security/weather/test_weather_io.py`.

---

## 4. Réserves et étapes suivantes maintenues ouvertes

- **CI multi-version et revue PR :** la validation GitHub Actions (`Python 3.12`/`3.13`/`3.14`, `tests-no-geo`, `quality-gate` incluant `Mypy targeted` sur `water.py`) reste à observer après ouverture de la PR T6.
- **Façade `Weather` restante (`FR-WE-71`, `FR-WE-72`) :** les autres méthodes de `Weather` (`forecast`, `history`, `onset`, `cessation`, `growing_degree_days`, `drought`, `rain_probability`, `locality_report`) restent à migrer en T7/T8 ; `kadi/weather/session.py` reste hors `mypy --strict` tant que ces méthodes legacy subsistent.
- **Lots suivants non démarrés :** T7 (`drought.py`, conditionné par l'ouverture/application préalable de `DC-WE-03`), T8 (`simulation.py` conditionné par `DC-WE-04`, `report.py`, finalisation `session.py`), T9 (clôture globale `kadi.weather`).
- **Réserves antérieures et limites scientifiques inchangées :** `G4 / DE-3`, `QU-5`, `SPEC-006`, `D7`, `DC-WE-03`, `DC-WE-04`, consultations externes (`pending`, dont validation agronome/pédologue/hydrologue INRAB sur `PARAM-WE-01`, `PARAM-WE-03`, `PARAM-WE-04` et évaluation ultérieure d'un modèle `ETa` / `Ks` / `RAW`), et statut `not_started` de `kadi.weather` dans `docs/audit/quality/module-migration-registry.json`.
