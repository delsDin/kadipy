# Plan T7 - Sécheresse et risque de pluie (`kadi.weather.drought`)

**Projet :** KadiPy v2.0.0
**Branche cible :** `refactor/v2.0.0`
**Phase :** Phase 4 - `kadi.weather`
**Lot :** T7
**Périmètre arbitré (`2026-12-30`) :** module pur `kadi.weather.drought` (`PROVISIONAL_FORECAST_WEIGHTS`, `DroughtMethod`, `DroughtSeverity`, `SPIResult`, `MarkovResult`, `HurstResult`, `DroughtResult`, `DailyRainProb`, `RainProbResult`, `spi`, `drought_severity`, `markov_transitions`, `hurst_exponent`, `rain_probability` ; `14` exports dans `kadi.weather.__all__`, inscrit en `mypy --strict`). La bascule de la façade `Weather.drought` / `Weather.rain_probability` et le retrait de `kadi/weather/risk.py` sont différés à T8 (`2A`) afin de préserver sans rupture anticipée les consommateurs legacy de `kadi/market` et `tests/weather/test_session.py`.

## 1. Objet et règle de gouvernance

T7 implémente et valide les capacités pures de `kadi.weather.drought` relatives :

- au suivi de la sécheresse météorologique par l'indice standardisé de précipitation (`spi`, `drought_severity`) conforme à McKee et al. (1993) et au guide OMM `WMO-No. 1090` ;
- à la dynamique statistique des précipitations journalières (`markov_transitions`, `hurst_exponent`) ;
- à l'estimation explicite du risque de pluie à court terme `J+1..J+7` (`rain_probability`) conformément au contrat `DE-6-A` (score expérimental borné dans `[0, 1]`, `experimental=True`, `calibrated=False`, `event_aligned=False` par défaut, et conformité structurelle `kadi._types.RainForecast` / `RainProbabilityResult` pour `FR-MA-39`) ;
- à la restitution d'indicateurs immuables, datés, sourcés et accompagnés de leurs limites d'interprétation.

T7 produit des indicateurs d'aide à l'analyse. Il ne présente jamais une estimation comme une certitude ni un score expérimental non calibré comme une probabilité calibrée, et ne formule aucune recommandation agronomique ou financière automatique.

**Règle de gouvernance :** l'implémentation de `kadi/weather/drought.py` ne démarre qu'après fusion de la demande de changement normative préalable **`CR-0005` (`DC-WE-03`)** dans `refactor/v2.0.0`.

## 2. État de référence et dépendances

### 2.1 État réel vérifié de la branche (`ce27741`, T7 fusionné)

| Jalon | État vérifié (`2026-12-31`) |
|---|---|
| T1 - Décisions et contrats | Fusionné (`PR #352 c75576b`, `PR #353 ab50bf8`) : `DE-2C-3`, `DE-2D-1`, `DE-6-A`, signatures et dataclasses figés dans `docs/specifications/contracts/weather-contracts.md`. |
| T2 à T5 | Fusionnés dans `refactor/v2.0.0` (`location`, `providers`, `series`, `season`, `growth` ; `CR-0001`, `CR-0002`, `CR-0003` implémentées). |
| T6 - Hydrologie et bilan hydrique | Fusionné dans `refactor/v2.0.0` (`PR #365 bea7670`, `PR #364 bb25898`, clôture `PR #366 6cc2c36` ; `17/17` contrôles CI bloquants verts sur `e3fe89e`). |
| Baseline legacy `kadi/weather/risk.py` | `pytest tests/weather/test_risk.py tests/weather/test_issue_198.py tests/weather/test_performance.py` -> **`29 passed, 2 warnings in 1.53s`** sur `6cc2c36`. |
| Porte normative `CR-0005` (`DC-WE-03`) | **Fusionnée dans `refactor/v2.0.0`** via **PR #367** (`02fad73a692ac5603f62398a0c5309e1cd3a2e55`, `18/18` checks CI terminés). |
| Implémentation T7 (`kadi.weather.drought`) | **Fusionnée dans `refactor/v2.0.0`** via **PR #368** (`ce277417c6c71742b0c1921d98fd59f630fa4776`, tête PR revue `61947d9cad3c1ec1e81ce86bd18485fbd1a186be` incluant le durcissement `Option A` *fail-closed* de provenance journalière ; **`17/17` contrôles CI bloquants verts** sur Python `3.12`/`3.13`/`3.14` + `tests-no-geo` + `quality-gate` + `Gitleaks` + `CodeQL` + job réseau non bloquant terminé avec succès = `18/18` checks verts ; `drought.py` `99 %` lignes/branches ; rapport archivé dans `docs/audit/phase-4/t7-drought-validation.md`). |

Références normatives faisant autorité :
- `docs/specifications/EXIGENCE.md` (`FR-WE-60` à `FR-WE-67`, `FR-MA-39`, `CC-01`, `CC-02`, `CC-05`, `CC-06`, `CC-07`, `CC-11`, `CC-12`, `CC-13`)
- `docs/specifications/USE-CASE.md` (`UC-2`, `UC-5`, `UC-6`)
- `docs/specifications/contracts/weather-contracts.md` (§§2, 6, 7, 9, 10, 10.1, 11, 12, 14, 18, 19)
- `docs/changes/CR-0005-dc-we-03-spi-wmo-mckee-classes.md`
- `docs/audit/phase-4/t1-decisions-and-contracts-review.md` (§§4, 5, 8 `OR-WE-10`, `OR-WE-11`, `OR-WE-12`)
- `kadi/_types.py` (`RainForecast`, `RainProbabilityResult`, `ProvenanceEntry`, `DateInput` ; Phase 2 `quality_validated`, non modifié)

### 2.2 Décisions et réserves préalables

| Référence | Sujet | Condition pour T7 |
|---|---|---|
| `CR-0005` / `DC-WE-03` | SPI OMM stratifié, 7 classes McKee et règles `NaN`/blocs Hurst (`FR-WE-60` à `FR-WE-62`, `FR-WE-65`) | Approuvée et appliquée dans la PR normative préalable ; à fusionner avant toute branche de code `feat/phase4-t7-drought`. |
| `DE-6-A` | Score expérimental de risque de pluie (`FR-WE-66`, `FR-WE-67`, `FR-MA-39`) | Appliqué intégralement tel que contractualisé en T1 (`experimental=True`, `calibrated=False`, `event_aligned=False` par défaut ; protocole Brier/ECE/log-loss conservé ouvert pour un futur passage à `calibrated=True`). |
| `DC-WE-04` | Simulation isolée (`kadi.weather.simulation`) | Maintenue `not_opened` / hors périmètre T7 (requise avant T8). |
| `G4 / DE-3` et `QU-5` | Référentiels cultures, marchés et gouvernance tables | Maintenues ouvertes ; aucune table métier bloquée n'est introduite en T7. |
| `SPEC-006` et `D7` | Clarifications transverses et prévision de prix | Maintenues ouvertes ; `kadi.weather` n'importe jamais `kadi.market`. |
| Consultations externes | Agronome / climatologue béninois | Statut **`pending`** (jamais déclaré réalisé sans preuve directe). |
| Registre de migration | `docs/audit/quality/module-migration-registry.json` | `kadi.weather` conservé à `not_started` jusqu'à la clôture T9. |

## 3. Arbitrages mainteneur enregistrés (`2026-12-30`)

| Point | Arbitrage retenu | Règle normative et technique appliquée |
|---|---|---|
| Séquençage `DC-WE-03` | **`1A` (+ Option A PR #367)** | PR normative dédiée préalable `docs/phase4-t7-cr-0005-dc-we-03-spi-drought` (`CR-0005`, `EXIGENCE.md` `FR-WE-60..62` et `FR-WE-65`, `USE-CASE.md` `UC-2`, contrats et matrices CSV) avant toute branche de code `feat/phase4-t7-drought`. |
| Périmètre module / façade | **`2A`** | Module pur `kadi/weather/drought.py` (`mypy --strict`, `14` exports dans `kadi/weather/__init__.py`) en T7 ; conservation intacte de `kadi/weather/risk.py` et report de la bascule de `Weather.drought` / `Weather.rain_probability` à T8 (préserve `kadi/market/logistics.py`, `kadi/market/__init__.py` et `tests/weather/test_session.py`). |
| Échelles `window_months` SPI | **`3A-1`** | Entier `window_months` dans `[1, 24]` (rejet de `bool`, `< 1`, `> 24` par `ValidationError(argument="window_months")`), avec tests dédiés sur les échelles standard OMM `1, 3, 6, 12` et `OR-WE-10` (SPI-3). |
| Cas limites SPI | **`3B-1`** | `H(0) = q` (OMM `WMO-No. 1090`), clip `[1e-6, 1 - 1e-6]`, exclusion stricte de tout mois calendaire incomplet (jour manquant ou `NaN`, zéro imputation `0,0 mm`), `DataError` (`CC-02`) si `< 30` occurrences complètes du mois cible, `< 10` cumuls positifs ou échec / dégénérescence constante de l'ajustement Gamma. |
| `hurst_exponent` avec `NaN` | **`3C-1`** | Aucune imputation `NaN -> 0.0` ni suppression silencieuse de dates ; réindexation sur grille journalière si `DatetimeIndex`, exclusion des blocs de taille `w` contenant un `NaN` ou un écart-type nul, `DataError` si `< 100` observations finies ou `< 3` échelles valides ; bornage `[0.01, 0.99]`. |
| `rain_probability` (`DE-6-A`) | **`3D` (Oui)** | Contrat T1 `weather-contracts.md` §12 appliqué intégralement : `experimental=True`, `calibrated=False`, `event_aligned=False` par défaut, `PROVISIONAL_FORECAST_WEIGHTS` (`0.85` à `0.40`), `markov_event = f"daily_sum_ge_{float(min_mm)}mm"` dérivé en `__post_init__`, propagation Markov pure $p_0 P^k$ (zéro repli `0,5/0,5`, zéro contamination récursive), mode `event_aligned=True` opt-in exclusivement sur `drought.rain_probability(...)` (`daily_precip_prob_pct`, `daily_prob_threshold_mm == min_mm`, provenance journalière non Open-Meteo `v1/forecast`), conformité `RainProbabilityResult` et `RainForecast` (`slots=True` compatible Python 3.12-3.14). |
| Noms publics et plan T7 | **`4A`** | Validation des `14` exports publics de `kadi.weather.drought`, alignement des chemins de tests sur la convention du dépôt (`tests/{unit,property,security,integration,performance}/weather/test_drought*.py`, `tests/reference/` gelé intact), versionnement sous `docs/process/phase-4/08-plan-t7-secheresse-risque-pluie-kadi-weather.md`. |

## 4. Principes scientifiques et hors périmètre

### 4.1 Séparation stricte des concepts

- **Sécheresse météorologique (`spi`, `drought_severity`) :** anomalie standardisée des précipitations sur une échelle mensuelle donnée par rapport à la climatologie du même mois calendaire (`WMO-No. 1090`). Distincte de la sécheresse agricole et du stress hydrique racinaire T6 (`kadi.weather.water`).
- **Persistance et transitions journalières (`markov_transitions`, `hurst_exponent`) :** statistiques descriptives sur la série historique observée (`Gabriel & Neumann 1962` ; `Hurst 1951`, `Mandelbrot & Wallis 1969`), sans prétendre à une prévision saisonnière.
- **Risque de pluie court terme (`rain_probability`, `J+1..J+7`) :** score expérimental borné dans `[0, 1]` combinant prévision externe et propagation Markov pure, distinguant explicitement `precip_prob_pct` (horaire max Open-Meteo `> 0,1 mm`) de `daily_precip_prob_pct` (dépassement de cumul journalier). Ne jamais exposer comme probabilité calibrée tant que le protocole hors échantillon (`Brier`, `ECE`, `log-loss` sur données appariées réelles) n'a pas été exécuté et validé.

### 4.2 Hors périmètre T7

- Bascule de `Weather.drought` / `Weather.rain_probability`, `LocalityReport`, `kadi.weather.simulation` (`DC-WE-04`) et retrait de `kadi/weather/risk.py` (T8).
- Simulation climatique ou séries synthétiques (T8).
- Calibration empirique sur observations pluviométriques Météo-Bénin + archive d'ensembles journaliers (données absentes de `tests/reference/`, condition d'évolution vers `calibrated=True`).
- Recommandations agronomiques, prévision de prix (`D7`, Phase 5) ou décisions automatisées d'assurance/crédit.

## 5. Architecture cible et organisation des tests

### 5.1 Code cible T7

```text
kadi/weather/
├── __init__.py       # +14 exports publics drought.py (58 symboles triés)
├── drought.py        # T7 : spi, drought_severity, markov_transitions, hurst_exponent, rain_probability et dataclasses figées (mypy --strict, C901 <= 10, 0 I/O, 0 geo)
└── risk.py           # legacy v1.2.2 conservé transitoirement jusqu'à T8/T9
```

### 5.2 Tests obligatoires T7 (sans modifier `tests/reference/`)

Conformément à `.agents/rules/rule.md` §10.1 et à la convention réelle du dépôt :

```text
tests/
├── unit/weather/test_drought.py              # SPI, 7 classes McKee, Markov, Hurst, rain_probability, RainProbResult (slots=True), validations
├── property/weather/test_drought_properties.py  # Hypothesis : partition 7 classes, sommes lignes Markov = 1, bornes Hurst et rain_probability
├── integration/weather/test_uc2_drought_oracles.py # OR-WE-10 (OND -0.6503 / DJF -0.8218 sur dataset gelé UC-2), OR-WE-11, OR-WE-12, protocole RainForecast
├── performance/weather/test_drought_performance.py # Budgets 30 ans SPI / Markov / Hurst (vs baseline 230 ms legacy)
└── security/weather/test_weather_io.py       # Extension : import à froid drought.py (0 I/O, 0 geo, 0 requests/pickle/legacy)
```

## 6. Suivi d'exécution

- [x] **T7.0 - Cadrage et baseline :** SHA `6cc2c36` vérifié (T6 clôturé via PR #366), baseline legacy `tests/weather/test_risk.py` / `test_issue_198.py` / `test_performance.py` (`29 passed, 2 warnings`), consommateurs `kadi/market` inventoriés, arbitrages `1A`, `2A`, `3A-1`, `3B-1`, `3C-1`, `3D`, `4A` validés.
- [x] **T7.1 - Porte normative `CR-0005` (`DC-WE-03`) :** `CR-0005` rédigée, `EXIGENCE.md` (`FR-WE-60..62`, `FR-WE-65`), `USE-CASE.md` (`UC-2`), `weather-contracts.md`, `decision-register.md`, `t1-decisions-and-contracts-review.md`, plans Phase 4 et matrices CSV fusionnés dans `refactor/v2.0.0` via PR #367 (`02fad73`).
- [x] **T7.2 - Implémentation `kadi/weather/drought.py` :** implémenté sur `feat/phase4-t7-drought` (`14` exports dans `kadi/weather/__init__.py` = `58` symboles triés, `kadi.weather.drought` inscrit en `mypy --strict` dans `pyproject.toml`, `C901 <= 10`, import paresseux de `scipy.stats`).
- [x] **T7.3 - Tests, oracles, propriétés, sécurité, performance et doctests :** vérifiés localement (`67 passed` ciblés, `99 %` lignes/branches sur `drought.py`, `350 passed` météo v2, `1 474 passed` hors ligne, `345 passed, 10 skipped` sans `geo`, `24` doctests, `OR-WE-10`/`OR-WE-11`/`OR-WE-12`, rapport `docs/audit/phase-4/t7-drought-validation.md`).
- [x] **T7.4 - Validation CI multi-version et clôture T7 :** **`18/18` contrôles CI GitHub Actions verts** (`17/17` bloquants sur Python `3.12`/`3.13`/`3.14`, `tests-no-geo`, `quality-gate`, `Gitleaks`, `CodeQL` + job réseau non bloquant terminé avec succès) sur `61947d9`, PR #368 fusionnée dans `refactor/v2.0.0` à `ce27741` le `2026-12-31`, `CR-0005` passée à `Implemented`, rapport `docs/audit/phase-4/t7-drought-validation.md` et matrices CSV synchronisés.

## 7. Critères d'acceptation T7

- [x] Porte normative `CR-0005` (`DC-WE-03`) ouverte, approuvée et appliquée dans `EXIGENCE.md` et `USE-CASE.md`.
- [x] PR normative `CR-0005` fusionnée dans `refactor/v2.0.0` avant ouverture de la PR code T7 (PR #367 `02fad73`).
- [x] `kadi/weather/drought.py` conforme à `weather-contracts.md` (`14` exports, `mypy --strict`, `ruff`, `C901 <= 10`, couverture branches `99 % >= 90 %`, doctests verts, provenance journalière `event_aligned=True` durcie *fail-closed* `Option A`).
- [x] Oracles indépendants `OR-WE-10` (OND `-0,6503`, DJF `n = 29` `DataError` et `n = 30` `-0,8439` `near_normal`), `OR-WE-11` (Markov analytique et Hurst bruit blanc / persistant) et `OR-WE-12` (`RainProbResult`, `DE-6-A`, `RainForecast` sans importer `kadi.market`) vérifiés en CI multi-version sans modifier `tests/reference/`.
- [x] Zéro imputation `NaN -> 0,0 mm`, zéro repli silencieux `0,5/0,5`, zéro I/O à l'import (`CC-07`), zéro dépendance `geo` (`tests-no-geo` vert en CI).
- [x] Contrôles CI GitHub Actions multi-version (`Python 3.12`/`3.13`/`3.14`, `tests-no-geo`, `quality-gate`, `Gitleaks`, `CodeQL`) verts sur le SHA exact (`61947d9`, `18/18` checks `success`) et fusion validée (PR #368 `ce27741`).
- [x] Réserves `G4 / DE-3`, `QU-5`, `SPEC-006`, `D7`, `DC-WE-04`, consultations externes (`pending`) et statut `not_started` de `kadi.weather` dans le registre préservés.
