# Rapport de baseline et de validation T6 - Hydrologie et bilan hydrique (`kadi.weather.water`)

| Champ | Valeur |
|---|---|
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| SHA de fusion T6 (`refactor/v2.0.0`) | `bb2589866ed67e89ba70f2a0e6e01dda277cba65` (PR #364 fusionnée le `2026-12-29`, tête PR revue `e3fe89e96e02cec71ecf0224452bbb14f5320639`) |
| SHA d'entrée T6 | `347ada1` (PR #363 clôture T5) puis `bea7670` (PR #365 `CR-0004` / `DC-WE-06` fusionnée dans `refactor/v2.0.0`) |
| Branche de travail T6 | `feat/phase4-t6-water` (PR #364 fusionnée) |
| Date de clôture | `2026-12-30` (fusion PR #364 le `2026-12-29`) |
| Environnement | `.kadi_venv` (Python `3.14.4`) + environnement vierge sans `geo` vérifié |
| Statut registre `kadi.weather` | `not_started` (conservé conformément au plan Phase 4 ; T6 ne vaut pas validation globale de `kadi.weather`) |

---

## 1. Baseline T6.0 et arbitrages mainteneur (`2026-12-29`)

- **Baseline legacy avant implémentation (`347ada1`) :** `pytest tests/weather/test_hydrology.py tests/weather/test_issue_186.py tests/weather/test_session_detected_soil.py` -> **`10 passed, 7 warnings in 0.85s`** (`Hydrology.runoff_cn()` à `0 %` de couverture ; défaut P1 `et0_fao56_penman` avec `z=200 m` codé en dur et `rnl=0.2*Rs`).
- **Arbitrages validés :**
  - **`1B` :** livrer le module pur v2 `kadi/weather/water.py` (`15` symboles exportés dans `kadi/weather/__init__.py` après `CR-0004` et inscrit en `mypy --strict` dans `pyproject.toml`) **et** migrer dès T6 `Weather.water_balance(...)` et `Weather.water_balance_report(...)` dans `kadi/weather/session.py` (réutilisation en mémoire de l'historique `FR-WE-72`, détection SoilGrids paresseuse sans écrasement et sans repli silencieux, retrait de l'enveloppe legacy `Weather.et0_hargreaves`), tout en conservant `kadi/weather/hydrology.py` et `tests/weather/test_hydrology.py` / `test_issue_186.py` / `test_performance.py` intacts jusqu'au retrait coordonné en T8/T9.
  - **`2A-1` :** publier `CROP_KC` (`MappingProxyType` immuable à 2 niveaux, 5 cultures anglaises sans `"manioc"`, stades `"initial"`, `"mid"`, `"end"`, rejet par `ValidationError` de `"ini"` / `"late"` / culture inconnue) selon FAO-56 Table 12 (`maize` grain sec `end=0.35`, `cassava` An 1 `mid=0.80/end=0.30`), en documentant l'écart `maize end=0.35` vs `soil_crop_params.json late=0.60` et le suivi agronome INRAB dans `docs/audit/phase-4/t6-scientific-parameters-register.md`.
  - **`2B-1` :** publier `SOIL_PARAMS` (`MappingProxyType[SoilClass, SoilParameters]`, 4 classes anglaises `ferruginous`, `ferrallitic`, `sandy`, `loamy`, rejet des anciens noms français par `ValidationError(argument="soil")`) avec provenance explicitement **provisoire** (non mesurée sur parcelle, en attente de validation pédologue/INRAB) et injection de `SoilParameters` personnalisés (`UC-3` A3).
  - **`2C-1` :** appliquer les équations SCS-CN Hawkins et al. (1985) / Chow, Maidment & Mays (1988) avec les seuils AMC du contrat T1 (`12.5 / 35.5 mm`) tout en consignant la nuance NEH-4 (dormant `12.7 / 27.9 mm` vs croissance `35.6 / 53.3 mm`) dans le registre T6.
  - **`3A-1` :** utiliser `"penman_monteith"` dans `water_balance` uniquement lorsque `elevation_m is not None` et que les 3 colonnes Penman (`relative_humidity_pct`, `wind_speed_m_s`, `solar_radiation_mj_m2`) sont présentes ; lever `DataError` si `elevation_m` est fourni sans ces 3 colonnes (zéro repli silencieux vers Hargreaves) ; utiliser `"hargreaves"` lorsque `elevation_m is None`.
  - **`3B-1`, `CR-0004` (`DC-WE-06`, PR #365 `bea7670`) et amendement de revue PR #364 (`1A-i`, `2A`, `3A`, `4A`) :**
    - bilan hydrique FAO-56 Chapitre 8 (`1A` déficit post-infiltration $D_{\text{ref},i} = \max(0, D_{r,i-1} - P_{\text{eff},i})$, `2A` `Ks` effectif réalisé $\min(K_{s,\text{eq84}}, (S_{i-1} + P_{\text{eff}}) / \text{ET}_c)$ lorsque $\text{ET}_c > 0$ garantissant inconditionnellement `ETa = Ks * ETc`, `unmet_etc = stress_index * ETc` et `stress_index = 1.0 - ks` y compris sur très faibles `TAW` personnalisés, `3A` ajustement climatique journalier Footnote 2 $p_i = \text{clip}(p_{\text{base}} + 0.04 (5.0 - \text{ET}_{c,i}), 0.10, 0.80)$, `3P-1` surcharge optionnelle `depletion_fraction` dans `(0.0, 1.0)`, `4` exports `CROP_DEPLETION_FRACTION` et `crop_depletion_fraction`, `13` colonnes `float64` via `.to_dataframe()`, `total_eta_mm`, `total_unmet_etc_mm`, `total_deep_percolation_mm`) garantissant la fermeture massique exacte (`reserve_i - reserve_prev == effective_precip - eta - dp` et `etc == eta + unmet_etc`) sans écrêtage silencieux ;
    - amorçage SCS-CN AMC pré-période (`1A-i`, `FR-WE-56`) : paramètre optionnel `prior_precip_mm: Sequence[float] | None = None` (`0..5` jours chronologiques finis `>= 0.0 mm`) sur `water_balance`, `water_balance_report`, `Weather.water_balance` et `Weather.water_balance_report`, extraction automatique des `<= 5` jours contigus finis immédiatement antérieurs à `start` lorsqu'ils sont déjà présents dans `series` ou le cache de session (sans jamais imputer `0.0 mm` sur lacune/`NaN`), et repli neutre **AMC II (`cn_amc2`)** lorsque `< 5` jours antérieurs sont connus ;
    - descripteur pédologique `ksat_mm_h` (`3A`, `FR-WE-53`) : conservé sur `SoilParameters` et documenté explicitement (docstrings, `weather-contracts.md`, registre T6) comme descripteur physique normatif non consommé par les équations journalières SCS-CN / FAO-56 Chapitre 8 ;
    - gestion explicite des précipitations manquantes (`FR-WE-58`, `CR-0003`, `CR-0004`) : validation atomique avant toute mise à jour du réservoir hydrique, rejet par `DataError(required_count, available_count, missing_count)` identifiant les dates ISO chronologiques (`YYYY-MM-DD`, jusqu'à 10 dates puis `... (+N more)`), interdiction absolue d'assimiler `NaN` à un jour sec `0.0 mm`, sans modifier `kadi/errors.py` ;
    - `stress_days` compté par inégalité stricte `stress_index > stress_threshold`, défaut `initial_deficit_mm = 0.0` (capacité au champ initiale) documenté explicitement.
  - **`4` et `4A` :** adopter les `15` noms publics approuvés de `kadi.weather.water` (`13` initiaux + `CROP_DEPLETION_FRACTION` et `crop_depletion_fraction` de `CR-0004`), synchroniser directement sur la PR #364 les documents normatifs (`EXIGENCE.md` `SHA-256 1575d8d8...`, `CR-0004`, `weather-contracts.md`, plans et matrices CSV), sans modifier `tests/reference/`, `INVENTAIRE-NOMS-WEATHER.md`, `kadi/weather/README.md`, `kadi/errors.py` ni `docs/audit/quality/module-migration-registry.json`.

---

## 2. Résultats de validation locale T6 (`.kadi_venv` avec `geo` et venv vierge sans `geo`)

| Contrôle | Résultat observé |
|---|---|
| `ruff check` et `ruff format --check` (`12` fichiers Python T6 modifiés/créés, incluant `session.py`) | **`All checks passed!`** ; **`12 files already formatted`** |
| `ruff check --select C901 <= 10` (`__init__.py`, `water.py`, `session.py`) | **`All checks passed!`** (`0` violation) |
| `uv lock --check` | **`Resolved 93 packages`** |
| `uv run --locked --no-sync mypy` (configuration globale incluant `kadi.weather.water` en strict) | **`Success: no issues found in 51 source files`** |
| `uv run --locked --no-sync lint-imports` | **`Analyzed 49 files, 118 dependencies. Contracts: 5 kept, 0 broken.`** |
| Suite météo v2 (`tests/{unit,property,security,integration,performance}/weather/`) avec couverture branches (`--cov=kadi.weather`) | **`293 passed`** en `10,98 s` (`0` échec) ; `water.py` : **`99 %`** (`540` stmts, `5` miss, `154` branches, `4` partielles), `growth.py` : **`99 %`**, `series.py` : **`99 %`**, `season.py` : **`98 %`**, `providers.py` : **`98 %`**, `location.py` : **`100 %`**, `_benin_boundary.py` : **`100 %`** |
| Doctests (`--doctest-modules location.py providers.py series.py season.py growth.py water.py`) | **`18 passed`** en `0,49 s` (`7` dans `water.py`, rapportés séparément de `pytest tests/`) |
| Oracles UC-3 et FAO-56 (`OR-WE-07`, `OR-WE-08`, `OR-WE-09`) | `OR-WE-07` (`water_balance_invariants_oracle.json`) : `min=2.1067`, `mean=4.5279`, `max=6.1974`, `sum=543.3461 mm`, `max(\|reserve+deficit-150\|)=0.0`, fermeture massique cumulée exacte ; `OR-WE-08` (FAO-56 Ex. 18 Uccle) : `3.8801 mm/j` (Eq. 17) et `3.7873 mm/j` (Eq. 19) ; `OR-WE-09` SCS-CN (`prior_precip_mm`, extraction pré-`start`, repli neutre AMC II) + régimes analytiques FAO-56 Ch. 8 (`RAW`, `Ks` effectif réalisé sur post-infiltration et faibles `TAW`, `ETa = Ks * ETc`, `unmet_etc = stress_index * ETc`, `DP`, `ETc = 0`) + conservation massique inconditionnelle Hypothesis (`TAW >= 2 mm`) exacte (`<= 1e-9 mm`) ; rejet atomique `FR-WE-58` (`NaN` vs `0.0 mm`, dates ISO dans `DataError`, blocage avant mise à jour du réservoir) ; budget 10 ans (`3 650` j) `< 0,5 s` vérifié pour Hargreaves et Penman-Monteith |
| Suite complète hors ligne avec `--extra geo` (`uv run --locked --no-sync python -m pytest tests/ -q`, identique à `.github/workflows/tests.yml`) | **`1 417 passed, 1 skipped` (`xlrd`), `6 deselected` (`integration`)** en `58,17 s` |
| Environnement vierge **sans** `--extra geo` (commande exacte de `tests-no-geo`) | **`Base install OK: 0 geo packages installed.` ; `289 passed, 10 skipped`** en `11,63 s` (`0` échec ; `water.py` et `Weather.water_balance` tournent intégralement sans `geo`) |
| CI GitHub Actions multi-version observée sur PR #364 (`e3fe89e96e02cec71ecf0224452bbb14f5320639`, fusionnée à `bb25898`) | **`17/17` contrôles bloquants verts** (`Python 3.12`, `Python 3.13`, `Python 3.14`, `Base install without geo extra`, `Excel optional extra (.xls)`, `Offline integration (UC-1, UC-7, UC-10)`, `Detect quality scope`, `Import contracts (blocking)`, `Ruff targeted (blocking)`, `Mypy targeted (blocking)`, `Tests targeted (blocking)`, `Global quality advisory (kadi/)`, `quality-gate`, `Gitleaks secret scan`, `CodeQL`, `Analyze (python)`, `Analyze (actions)`) + job non bloquant `Tests d'intégration (réseau réel)` terminé avec succès séparément (`18/18` checks verts) |

---

## 3. Correspondance des tests historiques et adaptations de façade (`1B`)

- `tests/weather/test_hydrology.py` (`8` tests), `tests/weather/test_issue_186.py` (`1` test) et `tests/weather/test_performance.py` restent intacts et verts sur `kadi.weather.hydrology.Hydrology` jusqu'à son retrait coordonné en T8/T9.
- `tests/weather/test_session_detected_soil.py`, `tests/weather/test_session.py` et `tests/integrations/test_weather_integration.py` ont été alignés sur la migration `1B` de `Weather.water_balance(...)` et `Weather.water_balance_report(...)`.
- La couverture v2 complète réside dans `tests/unit/weather/test_water.py`, `tests/property/weather/test_water_properties.py`, `tests/integration/weather/test_uc3_water_oracles.py`, `tests/performance/weather/test_water_performance.py`, `tests/unit/weather/test_providers.py` et `tests/security/weather/test_weather_io.py`.

---

## 4. Réserves et étapes suivantes maintenues ouvertes

- **CI multi-version et fusion PR #364 :** validées et fusionnées dans `refactor/v2.0.0` au SHA `bb2589866ed67e89ba70f2a0e6e01dda277cba65` (tête revue `e3fe89e96e02cec71ecf0224452bbb14f5320639`, `17/17` contrôles CI bloquants verts + job réseau non bloquant terminé séparément).
- **Façade `Weather` restante (`FR-WE-71`, `FR-WE-72`) :** les autres méthodes de `Weather` (`forecast`, `history`, `onset`, `cessation`, `growing_degree_days`, `drought`, `rain_probability`, `locality_report`) restent à migrer en T7/T8 ; `kadi/weather/session.py` reste hors `mypy --strict` tant que ces méthodes legacy subsistent.
- **Lots suivants non démarrés :** T7 (`drought.py`, conditionné par l'ouverture/application préalable de `DC-WE-03`), T8 (`simulation.py` conditionné par `DC-WE-04`, `report.py`, finalisation `session.py`), T9 (clôture globale `kadi.weather`).
- **Réserves antérieures et limites scientifiques inchangées :** `G4 / DE-3`, `QU-5`, `SPEC-006`, `D7`, `DC-WE-03`, `DC-WE-04`, consultations externes (`pending`, dont validation agronome/pédologue/hydrologue INRAB sur `PARAM-WE-01`, `PARAM-WE-03`, `PARAM-WE-04` et `CROP_DEPLETION_FRACTION`, incluant la limite riz inondé Footnote 4), et statut `not_started` de `kadi.weather` dans `docs/audit/quality/module-migration-registry.json`.
