# Plan T6 - Hydrologie et bilan hydrique (`kadi.weather.water`)

**Projet :** KadiPy v2.0.0
**Branche cible :** `refactor/v2.0.0`
**Phase :** Phase 4 - `kadi.weather`
**Lot :** T6
**Périmètre arbitré (`2026-12-29`) :** module pur `kadi.weather.water` (`et0_hargreaves`, `et0_penman_monteith`, `runoff`, `soil_parameters`, `crop_coefficient`, `crop_depletion_fraction`, `water_balance`, `water_balance_report`, `SOIL_PARAMS`, `CROP_KC`, `CROP_DEPLETION_FRACTION`, `CropStage`, `SoilParameters`, `WaterBalanceResult`, `WaterBalanceReport` ; `15` exports) et migration contrôlée de `Weather.water_balance` et `Weather.water_balance_report` dans `kadi.weather.session` (arbitrages T6 `1B`, `2A-1`, `2B-1`, `2C-1`, `3A-1`, `3B-1`, `4`, `CR-0004` / `DC-WE-06` `1A`, `2A`, `3A`, `3P-1`, `4`, `5A`, `FR-WE-58`, et amendement de revue PR #364 `1A-i`, `2A`, `3A`, `4A`).

## 1. Objectif du lot

T6 dote `kadi.weather` d'un socle hydrologique pur, déterministe, strictement typé et testable hors ligne, aligné sur les contrats approuvés en T1 (`docs/specifications/contracts/weather-contracts.md`, `EXIGENCE.md` `FR-WE-50` à `FR-WE-58` et `FR-X-02`, `USE-CASE.md` `UC-3`).

Le périmètre fonctionnel livré couvre :

1. l'évapotranspiration de référence (`et0_hargreaves` FAO-56 Eq. 52 et `et0_penman_monteith` FAO-56 complet avec altitude explicite `elevation_m` et Eq. 39 corrigée) ;
2. le ruissellement journalier SCS-CN (`runoff`) avec ajustement AMC I/II/III sur 5 jours (`12,5 / 35,5 mm`, Hawkins/Chow) ;
3. les paramètres pédologiques immuables (`SOIL_PARAMS`, `SoilParameters`, `soil_parameters`, statut explicitement provisoire, injection de valeurs mesurées supportée), les coefficients culturaux FAO-56 Table 12 (`CROP_KC`, `CropStage`, `crop_coefficient`) et les fractions d'épuisement FAO-56 Table 22 (`CROP_DEPLETION_FRACTION`, `crop_depletion_fraction`, ajustement Footnote 2) ;
4. le bilan hydrique journalier de la zone racinaire FAO-56 Chapitre 8 (`water_balance`, `WaterBalanceResult` avec stockage privé `_daily` et `.to_dataframe()` en copie profonde sur `13` colonnes canoniques : `RAW`, `Ks` post-infiltration, `ETa`, `unmet_etc_mm`, `deep_percolation_mm`, `stress_index = 1 - Ks`, fermeture massique exacte et rejet atomique des précipitations manquantes `FR-WE-58`) et le rapport multi-cultures (`water_balance_report`, `WaterBalanceReport`, `FR-X-02`) ;
5. la migration de `Weather.water_balance` et `Weather.water_balance_report` dans `kadi/weather/session.py` (`1B`) avec surcharge `depletion_fraction`, réutilisation de l'historique en session (`FR-WE-72`), détection SoilGrids paresseuse sans repli silencieux et zéro I/O au constructeur (`FR-WE-70`).

Le modèle de réservoir journalier est une représentation comptable FAO-56 Chapitre 8 de la zone racinaire en culture pluviale ($I = 0$, $CR = 0$). Il ne constitue pas un modèle hydrologique distribué, un modèle de ruissellement de bassin versant, un modèle de riziculture inondée à saturation, une prescription d'irrigation ni une mesure de terrain.

## 2. État de référence et prérequis

### 2.1 État réel de la branche et lots précédents

| Jalon | État de référence vérifié (`2026-12-29`) |
|---|---|
| T2 - Localisation | Fusionné (`PR #354`, `PR #355`, `PR #356`) ; `Location` immuable expose `south`/`centre`/`north` et `bimodal`/`transitional`/`unimodal`. |
| T3 - Fournisseurs et séries | Fusionné (`PR #357`, `PR #358`, `PR #359`) ; `OpenMeteoProvider(..., include_penman_vars=True)` (conversion vent 10 m -> 2 m FAO-56 Eq. 47) et `WeatherSeries` disponibles. |
| T4 - CHIRPS, SoilGrids et extra `geo` | Fusionné (`PR #360` `b4433b6`, `PR #361` `be847c3`) ; `SoilGridsProvider` (base hors `geo`, `SoilClass`, zéro repli `"ferruginous"`) et `ChirpsProvider` (`extra="geo"`) disponibles. |
| T5 - Phénologie et GDD | Fusionné dans `refactor/v2.0.0` via PR #362 (`f5aa204`, tête `18aca98`, CI `18/18` verte dont `17/17` bloquants) et clôture synchronisée via PR #363 (`347ada1`). |
| T6 - Hydrologie et bilan hydrique | `CR-0004` (`DC-WE-06`, PR #365 `bea7670`) et lot complet T6 fusionnés dans `refactor/v2.0.0` via PR #364 (`bb2589866ed67e89ba70f2a0e6e01dda277cba65`, tête revue `e3fe89e96e02cec71ecf0224452bbb14f5320639`, `17/17` contrôles CI bloquants verts + job réseau non bloquant réussi séparément). |

Références normatives faisant autorité :
- `docs/specifications/EXIGENCE.md` (`FR-WE-50` à `FR-WE-58`, `FR-X-02`, `FR-WE-70`, `FR-WE-72`, `FR-WE-74`)
- `docs/specifications/USE-CASE.md` (`UC-3`)
- `docs/specifications/contracts/weather-contracts.md` (§§2, 3, 6, 10, 11, 14)
- `docs/audit/phase-4/t1-decisions-and-contracts-review.md` (§8 `PARAM-WE-01`, `03`, `04`, `06` et `OR-WE-07..09`)
- `docs/process/phase-4/00-phase-4-kadi-weather-plan.md`
- `INVENTAIRE-NOMS-WEATHER.md`

### 2.2 Contrats transversaux obligatoires

| Sujet | Règle appliquée en T6 |
|---|---|
| Séries météo | Colonnes canoniques `WeatherSeries` (`precip_mm`, `temp_min_c`, `temp_max_c`, et optionnellement `relative_humidity_pct`, `wind_speed_m_s`, `solar_radiation_mj_m2`), validées sans mutation par `validate_weather_series`. |
| Précipitations manquantes (`CR-0003`, `CR-0004`, `FR-WE-58`) | `0.0 mm` est une observation valide de jour sec ; toute série vide, colonne absente, lacune calendaire ou valeur `NaN` (notamment `precip_mm`) lève atomiquement `DataError(required_count, available_count, missing_count)` avant toute mise à jour du réservoir en identifiant les dates ISO concernées (`YYYY-MM-DD`, jusqu'à 10 dates puis `... (+N more)`). Zéro substitution par `0.0 mm`. |
| Distinction ET0 / ETc / ETa (`CR-0004` / `DC-WE-06`) | `et0_mm` (référence FAO-56), `etc_mm = Kc * et0_mm` (demande potentielle standard), `raw_mm = p_i * taw_mm` (ajustement climatique Footnote 2 + surcharge optionnelle `depletion_fraction`), `ks = min(ks_eq84, (reserve_prev + P_eff) / etc)` si `etc > 0` (sinon `ks_eq84` sur déficit post-infiltration `max(0, D_prev - P_eff)`), `eta_mm = ks * etc`, `unmet_etc_mm = etc - eta = stress_index * etc`, `deep_percolation_mm = max(0, P_eff - eta - D_prev)` et `stress_index = 1 - ks` avec fermeture massique exacte ; `prior_precip_mm` (`0..5` j) ou extraction automatique pré-`start` avec repli neutre AMC II si `< 5` jours antérieurs sont connus (`FR-WE-56`). `SoilParameters.ksat_mm_h` (`FR-WE-53`) est un descripteur physique normatif non consommé par le bilan journalier. L'irrigation (`I = 0`) et la remontée capillaire (`CR = 0`) ne sont pas modélisées. |
| État initial du réservoir | Par défaut `initial_deficit_mm = 0.0` (sol supposé initialement à la capacité au champ, `reserve_mm = taw_mm`, 100 % de réserve utile) ; en contexte sec sans spin-up, un `initial_deficit_mm > 0.0` explicite dans `[0.0, taw_mm]` doit être fourni. |
| Sélection ET0 (`3A-1`) | `"penman_monteith"` uniquement si `elevation_m is not None` et les 3 colonnes Penman sont présentes ; `DataError` si `elevation_m` est fourni sans ces colonnes ; `"hargreaves"` si `elevation_m is None`. |
| Immutabilité (`FR-WE-74`) | `SoilParameters`, `WaterBalanceResult` (stockage privé `_daily`, copie profonde via `.to_dataframe()`, zéro attribut `.daily`), `WaterBalanceReport` (`MappingProxyType`), `SOIL_PARAMS`, `CROP_KC`. |
| Provenance et simulation (`CC-05`, `CC-06`) | Propagation virale de `simulated` et concaténation de `input_provenance` (météo + SoilGrids lorsque `soil=None`). Zéro repli simulé implicite. |
| I/O et façade (`FR-WE-70`, `FR-WE-72`) | `kadi/weather/water.py` 100 % pur sans I/O ni `geo` ; `Weather(...)` conserve zéro I/O au constructeur et réutilise en mémoire l'historique et le sol détecté. |

### 2.3 Réserves et décisions maintenues ouvertes

- `G4 / DE-3` reste ouvert : `CROP_KC`, `CROP_DEPLETION_FRACTION` et `SOIL_PARAMS` ne constituent pas un référentiel officiel de cultures ou de sols du Bénin.
- `QU-5` reste ouvert : gouvernance des tables de référence.
- `SPEC-006` reste ouvert (`CC-01`, `CC-02`, `FR-DA-30`, `FR-MA-07`).
- `D7` reste réservé à la Phase 5 (`kadi.market`).
- `DC-WE-03` (7 classes SPI, avant T7) et `DC-WE-04` (simulation isolée, avant T8) restent `not_opened` / `not_applied`.
- Les consultations externes (agronome, pédologue, hydrologue INRAB sur `PARAM-WE-01`, `PARAM-WE-03`, `PARAM-WE-04` et `CROP_DEPLETION_FRACTION`) restent au statut **`pending`**.
- Les paramètres pédologiques `SOIL_PARAMS` et les classifications SoilGrids ne sont pas des mesures locales de parcelle et sont explicitement marqués comme provisoires.
- **Limites explicites FAO-56 Ch. 8 (`CR-0004` / `DC-WE-06`) :** pour le riz (`CROP_DEPLETION_FRACTION["rice"] = 0.20`), la Note 4 FAO-56 Table 22 précise que la fraction est définie par rapport à la saturation en riziculture inondée ; en contexte pluvial ou calibré localement, l'appelant peut fournir `depletion_fraction` explicite (`UC-3` A4). Par ailleurs `initial_deficit_mm = 0.0` suppose par défaut la capacité au champ initiale (`reserve_mm = taw_mm`).
- `docs/audit/quality/module-migration-registry.json` maintient `kadi.weather` à `not_started` jusqu'à la clôture T9.

## 3. Architecture cible livrée

```text
kadi/weather/
├── __init__.py       # +15 exports publics water.py (44 symboles triés)
├── location.py       # T2 (fusionné)
├── providers.py      # T3/T4 (fusionné)
├── series.py         # T3/T4 (fusionné)
├── season.py         # T5 (fusionné)
├── growth.py         # T5 (fusionné)
├── water.py          # T6 : ET0, SCS-CN, SOIL_PARAMS, CROP_KC, CROP_DEPLETION_FRACTION, crop_depletion_fraction, water_balance (FAO-56 Ch. 8), water_balance_report
├── session.py        # T6 (1B) : Weather.water_balance et Weather.water_balance_report migrés v2
└── hydrology.py      # legacy v1.2.2 conservé transitoirement pour tests/weather/ jusqu'à T8/T9
```

## 4. Arbitrages mainteneur enregistrés (`2026-12-29`)

| Point | Arbitrage retenu | Résumé |
|---|---|---|
| Architecture et façade | **`1B`** | Module pur `kadi/weather/water.py` (`mypy --strict`, 13 exports) + migration immédiate de `Weather.water_balance` et `Weather.water_balance_report` dans `session.py` (retrait de `Weather.et0_hargreaves` legacy, adaptation de `test_session_detected_soil.py`, `test_session.py` et `test_weather_integration.py`). |
| Coefficients `CROP_KC` (`PARAM-WE-01`) | **`2A-1`** | FAO-56 Table 12 (`maize` grain sec `end=0.35`, `cassava` An 1 `mid=0.80/end=0.30`, 5 cultures anglaises sans `"manioc"`, stades `"initial"`/`"mid"`/`"end"`). Écart documenté vs `soil_crop_params.json` (`late=0.60`). |
| Table `SOIL_PARAMS` (`PARAM-WE-03`) | **`2B-1`** | 4 classes anglaises (`ferruginous`, `ferrallitic`, `sandy`, `loamy`), valeurs de référence provisoires (`100/82/15`, `130/75/35`, `60/65/100`, `150/78/10`), rejet des noms français, injection explicite `SoilParameters` (`UC-3` A3). |
| Seuils AMC SCS-CN (`PARAM-WE-04`) | **`2C-1`** | Formules Hawkins (1985) / Chow (1988) et seuils contrat T1 (`12,5 / 35,5 mm`), nuance NEH-4 (dormant vs croissance) consignée dans le registre T6. |
| Sélection ET0 | **`3A-1`** | Penman-Monteith si et seulement si `elevation_m is not None` et 3 colonnes Penman présentes ; `DataError` si `elevation_m` est fourni sans ces colonnes ; Hargreaves si `elevation_m is None`. |
| Données manquantes et stress | **`3B-1` + `CR-0004`** | Rejet atomique `DataError` avec compteurs `CC-02` et dates ISO (`YYYY-MM-DD`, jusqu'à 10 dates puis `... (+N more)`) avant toute mise à jour du réservoir sur vide/lacune/`NaN` (`FR-WE-58`, `kadi/errors.py` inchangé) ; `13` colonnes journalières `float64` (`precip_mm`, `runoff_mm`, `effective_precip_mm`, `et0_mm`, `etc_mm`, `raw_mm`, `ks`, `eta_mm`, `unmet_etc_mm`, `deep_percolation_mm`, `deficit_mm`, `reserve_mm`, `stress_index`) ; `stress_index = 1 - ks` (`2A`) et `stress_days` strict `stress_index > stress_threshold`. |
| FAO-56 Chapitre 8 (`CR-0004` / `DC-WE-06`) | **`1A`, `2A`, `3A`, `3P-1`, `4`, `5A` + revue PR #364 (`1A-i`, `2A`, `3A`, `4A`)** | `D_ref = max(0, D_prev - P_eff)` (`1A`), `Ks` effectif réalisé sur très faibles `TAW` garantissant `ETa = Ks * ETc` et `unmet_etc = stress_index * ETc`, `stress_index = 1 - ks` (`2A`), ajustement Footnote 2 de `p` (`3A`), `depletion_fraction` optionnel (`3P-1`), `prior_precip_mm` (`0..5` j) + extraction pré-`start` + repli neutre AMC II (`1A-i`), clarification descriptive de `ksat_mm_h` (`3A`), exports `CROP_DEPLETION_FRACTION` et `crop_depletion_fraction`, `total_eta_mm`, `total_unmet_etc_mm`, `total_deep_percolation_mm` (`4`), PR normative #365 fusionnée (`bea7670`) puis amendement `4A` synchronisé sur PR #364. |
| Gouvernance documentaire | **`4`** | Inclusion/alignement de `07-plan-t6`, création de `t6-scientific-parameters-register.md` et `t6-water-validation.md`, mise à jour des matrices CSV ; aucune modification de `tests/reference/`, `INVENTAIRE-NOMS-WEATHER.md`, `kadi/weather/README.md`, `kadi/errors.py` ni `module-migration-registry.json`. |

## 5. Suivi d'exécution et vérifications

### Sous-lots exécutés
- [x] **T6.0 - Inventaire et baseline :** SHA `347ada1` vérifié (PR #362 + PR #363 fusionnées), baseline legacy `10 passed, 7 warnings`, contradiction `07-plan-t6` vs `weather-contracts.md` arbitrée.
- [x] **T6.1 / T6.2 - Registre scientifique et contrats :** `docs/audit/phase-4/t6-scientific-parameters-register.md` produit, arbitrages `1B` / `2A-1` / `2B-1` / `2C-1` / `3A-1` / `3B-1` / `4` appliqués.
- [x] **T6.3 à T6.6 - Implémentation `kadi/weather/water.py` :** types immuables, validation stricte, `et0_hargreaves`, `et0_penman_monteith`, `runoff`, `soil_parameters`, `crop_coefficient`, `water_balance`, `water_balance_report` (`mypy --strict`, `C901 <= 10`).
- [x] **T6.7 - Façade `Weather` (`1B`) :** `Weather.water_balance` et `Weather.water_balance_report` migrés dans `kadi/weather/session.py` avec cache en mémoire (`FR-WE-72`), résolution SoilGrids paresseuse sans écrasement ni repli, zéro I/O au constructeur (`FR-WE-70`).
- [x] **T6.8 - Tests, propriétés, sécurité, performance et oracles :**
  - `tests/unit/weather/test_water.py` et `tests/unit/weather/test_providers.py`
  - `tests/property/weather/test_water_properties.py` (Hypothesis : conservation exacte, bornes `[0, taw]`, ordre AMC, monotonie `P - Q`, parité Eq. 17 / Eq. 19)
  - `tests/integration/weather/test_uc3_water_oracles.py` (`OR-WE-07` exact `543,3461 mm`, `UC-3` A1/A2/A3, transport Open-Meteo Penman, `FR-WE-72`, zéro repli SoilGrids)
  - `tests/performance/weather/test_water_performance.py` (`3 650` jours 10 ans `< 0,5 s` Hargreaves et Penman-Monteith)
  - `tests/security/weather/test_weather_io.py` (import à froid sans I/O ni `geo`, audit AST sans `requests`/`pickle`/legacy)
- [x] **T6.9 - Documentation et contrôles locaux (après intégration `CR-0004` / `DC-WE-06` + `FR-WE-58` + amendement `1A-i`/`2A`/`3A`/`4A`) :**
  - `ruff check`, `ruff format --check` (`12` fichiers), `C901 <= 10` : **0 violation**.
  - `mypy` (`51` fichiers incluant `kadi.weather.water` en strict) : **0 erreur**.
  - `lint-imports` : **5 kept, 0 broken**.
  - Couverture branches `kadi/weather/water.py` : **`99 %`** (`540` stmts, `5` miss, `154` branches, `4` partielles).
  - Doctests (`location`, `providers`, `series`, `season`, `growth`, `water`) : **`18 passed`** (`7` dans `water.py`, séparés).
  - Suite complète hors ligne (`pytest tests/ -q`) : **`1 417 passed, 1 skipped` (`xlrd`), `6 deselected` (`integration`)**.
  - Environnement vierge sans `geo` (`tests-no-geo`) : **`Base install OK: 0 geo packages installed.` ; `289 passed, 10 skipped`**.
- [x] **CI GitHub Actions multi-version (`Python 3.12`/`3.13`/`3.14`, `tests-no-geo`, `quality-gate`, `Gitleaks`, `CodeQL`) et revue/fusion PR #364** : **`17/17` contrôles bloquants verts** sur la tête revue `e3fe89e96e02cec71ecf0224452bbb14f5320639` (+ job non bloquant `Tests d'intégration (réseau réel)` réussi séparément), fusionnée dans `refactor/v2.0.0` à `bb2589866ed67e89ba70f2a0e6e01dda277cba65`.

## 6. Hors périmètre explicite

- SPI, Markov, Hurst et probabilité de pluie (T7 ; `DC-WE-03` reste `not_opened`).
- Simulation isolée (`kadi.weather.simulation`, `DC-WE-04` reste `not_opened`), rapports de localité (`report.py`) et finalisation des autres méthodes de `Weather` (T8).
- Irrigation (`I > 0`), remontée capillaire (`CR > 0`), riziculture inondée à saturation, modélisation de bassin versant ou recommandation agronomique.
- Prévision de prix de `kadi.market` et décision `D7` (Phase 5).
- Clôture des réserves `G4 / DE-3`, `QU-5`, `SPEC-006` ou déclaration d'une validation externe sans preuve.

## 7. Critères d'acceptation T6

- [x] Prérequis T2 à T5 et porte normative `CR-0004` (`DC-WE-06`, PR #365 `bea7670`) vérifiés sur `refactor/v2.0.0`.
- [x] Module `kadi/weather/water.py` conforme aux contrats approuvés (`FR-WE-50` à `FR-WE-58`, `FR-X-02`, `CR-0004`) et inscrit en `mypy --strict`.
- [x] `et0_hargreaves`, `et0_penman_monteith`, `runoff` et le bilan hydrique FAO-56 Ch. 8 validés contre `OR-WE-07` (`543,3461 mm`), `OR-WE-08` (FAO-56 Exemple 18 `3,8801 mm/j`) et `OR-WE-09` (régimes analytiques `RAW`, `Ks`, `ETa`, `unmet_etc`, `DP`).
- [x] Conservation exacte `reserve_mm + deficit_mm == taw_mm`, fermeture massique journalière/cumulée (`reserve_t - reserve_prev == effective_precip - eta - dp`), cohérence `eta == ks * etc` / `unmet_etc == stress_index * etc`, partition `etc == eta + unmet_etc` et bornes `[0, taw_mm]` démontrées inconditionnellement par Hypothesis (`TAW >= 2 mm`).
- [x] Amorçage SCS-CN AMC pré-période (`prior_precip_mm`, extraction automatique des jours contigus finis pré-`start`) et repli neutre AMC II lorsque `< 5` jours antérieurs sont connus vérifiés (`FR-WE-56`).
- [x] Données manquantes (`NaN`, lacunes, séries vides) rejetées atomiquement avant mise à jour du réservoir par `DataError` identifiant les dates ISO concernées sans substitution par `0.0 mm` (`FR-WE-58`, `CR-0003`, `CR-0004`).
- [x] Paramètres `SOIL_PARAMS`, `CROP_KC` et `CROP_DEPLETION_FRACTION` immuables, sourcés et explicitement qualifiés (provisoires pour `SOIL_PARAMS`, `ksat_mm_h` documenté comme descripteur normatif non consommé par le bilan journalier, limite Footnote 4 pour le riz, suivi INRAB maintenu ouvert).
- [x] Façade `Weather.water_balance` et `Weather.water_balance_report` migrée (`1B`) avec surcharges `depletion_fraction` et `prior_precip_mm`, zéro I/O au constructeur (`FR-WE-70`) et réutilisation de l'historique (`FR-WE-72`).
- [x] Zéro dépendance `geo` requise, vérifié dans un venv vierge sans `geo` (`289 passed, 10 skipped`).
- [x] Couverture branches `water.py` >= 90 % (`99 %`), performance 10 ans `< 0,5 s`, `ruff` / `C901 <= 10` / `mypy` / `lint-imports` verts.
- [x] Contrôles CI multi-version GitHub Actions observés sur le SHA exact `e3fe89e96e02cec71ecf0224452bbb14f5320639` (`17/17` contrôles bloquants verts + job réseau non bloquant séparé) et fusion PR #364 validée (`bb2589866ed67e89ba70f2a0e6e01dda277cba65`).
- [x] Réserves `G4 / DE-3`, `QU-5`, `SPEC-006`, `D7`, `DC-WE-03`, `DC-WE-04`, consultations externes et statut `not_started` du registre préservés.
