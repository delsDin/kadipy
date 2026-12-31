# Rapport de baseline et de validation T7 - Sécheresse et risque de pluie (`kadi.weather.drought`)

| Champ | Valeur |
|---|---|
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| SHA de fusion T7 (`refactor/v2.0.0`) | `ce277417c6c71742b0c1921d98fd59f630fa4776` (PR #368 fusionnée le `2026-12-31`, tête PR revue `61947d9cad3c1ec1e81ce86bd18485fbd1a186be`) |
| SHA de base (`refactor/v2.0.0`) | `02fad73a692ac5603f62398a0c5309e1cd3a2e55` (PR #367 `CR-0005` / `DC-WE-03` fusionnée le `2026-12-30`) |
| Branche de travail T7 | `feat/phase4-t7-drought` (PR #368 fusionnée) |
| Date de clôture | `2026-12-31` |
| Environnement | `.kadi_venv` (Python `3.14.4`) + environnement vierge sans `geo` + matrice CI GitHub Actions (`Python 3.12`/`3.13`/`3.14`) |
| Statut registre `kadi.weather` | `not_started` (conservé conformément au plan Phase 4 ; T7 ne vaut pas validation globale de `kadi.weather`) |

---

## 1. Baseline T7.0 et arbitrages mainteneur (`2026-12-30`)

- **Baseline legacy avant implémentation (`6cc2c36`) :** `pytest tests/weather/test_risk.py tests/weather/test_issue_198.py tests/weather/test_performance.py` -> **`29 passed, 2 warnings in 1.53s`** (`Risk.spi` en fenêtre glissante `window*30` jours `pooled`, `Risk._severity` classant `-1.0..1.0` en `"mild"`, `Risk.hurst` en `229,79 ms` sur 30 ans avec repli silencieux `0.5`, `Risk.rain_prob` avec pondération `70/30` et repli silencieux `0.5/0.5`).
- **Porte normative préalable `CR-0005` (`DC-WE-03`) :** ouverte, approuvée, appliquée et fusionnée dans `refactor/v2.0.0` via la PR #367 (`02fad73a692ac5603f62398a0c5309e1cd3a2e55`, `18/18` checks CI terminés) avant tout code T7.
- **Arbitrages appliqués en T7 :**
  - **`2A` :** livrer le module pur v2 `kadi/weather/drought.py` (`14` symboles publics exportés dans `kadi/weather/__init__.py`, portant `__all__` de `44` à `58` symboles triés, inscrit en `mypy --strict` dans `pyproject.toml`) tout en conservant `kadi/weather/risk.py` et les méthodes legacy `Weather.drought` / `Weather.rain_prob` dans `kadi/weather/session.py` intacts jusqu'à la bascule coordonnée en T8 (préservation des consommateurs legacy `kadi/market/logistics.py`, `kadi/market/__init__.py` et `tests/weather/test_session.py`).
  - **`3A-1` :** `spi(..., window_months=3)` accepte tout entier `window_months` dans `[1, 24]` (rejet de `bool`, `< 1`, `> 24` ou non-entier par `ValidationError(argument="window_months")`), avec couverture dédiée sur les échelles standard OMM `1, 3, 6, 12`, l'échelle borne `24` et `OR-WE-10` (SPI-3).
  - **`3B-1` :** agrégation par mois calendaire réel (28/29/30/31 jours, années bissextiles préservées), exclusion stricte de tout mois calendaire incomplet (jour manquant ou `NaN`, zéro imputation `0.0 mm`), stratification sur le dernier mois calendaire complet disponible (`reference_month`), levée de `DataError` (avec compteurs `CC-02`) si `< 30` occurrences complètes du mois cible, `< 10` cumuls strictement positifs ou échec/dégénérescence constante de l'ajustement Gamma MLE (`floc=0`), correction de masse nulle OMM `H(0) = q` et `H(x) = q + (1 - q) * G(x)`, bornage `[1e-6, 1 - 1e-6]`, transformation normale inverse sans arrondi prématuré, et `drought_severity` sur les 7 catégories exactes de McKee et al. (1993) / OMM `WMO-No. 1090` Table 1 (`ValidationError` sur non-finis et booléens).
  - **`3C-1` :** `hurst_exponent(..., max_window_days=1095)` réindexe sur grille journalière continue si l'entrée porte un index de dates (zéro suppression de dates, zéro imputation `NaN -> 0.0`), accepte les séries réelles signées finies (permettant les tests théoriques sur bruit blanc gaussien et marche aléatoire de `FR-WE-65` / `OR-WE-11`), exclut tout bloc R/S non chevauchant (`min_w=10`, croissance `1.5`) contenant un `NaN` ou un écart-type nul, lève `DataError` (`CC-02`) si `< 100` observations finies ou `< 3` échelles valides (zéro repli silencieux `0.5`) et borne dans `[0.01, 0.99]`.
  - **`3D` (`DE-6-A`) + durcissement post-revue PR #368 (`Option A`, `2026-12-31`) :** application intégrale du contrat `weather-contracts.md` §12 pour `rain_probability`, `DailyRainProb`, `RainProbResult(RainProbabilityResult)` (`slots=True` avec appel explicite `RainProbabilityResult.__post_init__(self)`) et `PROVISIONAL_FORECAST_WEIGHTS` (`MappingProxyType` `0.85` à `0.40`). Mode par défaut expérimental (`experimental=True`, `calibrated=False`, `event_aligned=False`, `forecast_event="max_hourly_gt_0.1mm"`, `markov_event=f"daily_sum_ge_{float(min_mm)}mm"`), horizons stricts `J+1..J+days` (`1..7`, jamais `J+0`), propagation Markov pure $p_0 P^k$ (zéro contamination récursive, zéro repli `0.5/0.5`), exclusion des prévisions `NaN`/`+inf`/`-inf` (`FR-WE-67` sans jamais gonfler le risque à `1.0`), rejet par `ValidationError` des probabilités finies hors `[0.0, 100.0]`, mode `event_aligned=True` strictement opt-in sur `drought.rain_probability(...)` avec validation **fail-closed par liste blanche documentée** (`open-meteo-ensemble-daily`, `ecmwf-ens-daily`, `noaa-gefs-daily`, `meteo-benin-daily-calibrated`), rejetant à la fois toute source max-horaire (`open-meteo`, `open-meteo-forecast`, `open-meteo-v1-forecast`) et toute source non documentée ou uniquement historique (`chirps`, `soilgrids`, `kadi-synthetic-weather`, étiquette arbitraire).
  - **`4A` :** exactement `14` exports publics dans `kadi.weather.drought` et `58` exports triés dans `kadi.weather.__all__` ; import paresseux de `scipy.stats` à l'intérieur de `spi(...)` pour préserver `CC-07` (`0` chargement de `scipy`, `requests` ou `geo` lors de `import kadi.weather`).

---

## 2. Résultats de validation locale T7 (`.kadi_venv` avec `geo` et venv vierge sans `geo`)

| Contrôle | Résultat observé localement (`2026-12-30`) |
|---|---|
| `ruff check` et `ruff format --check` (`kadi/weather/drought.py`, `kadi/weather/__init__.py` et `6` fichiers de tests T7) | **`All checks passed!`** ; formatage conforme |
| `ruff check --select C901 <= 10` (`kadi/weather/__init__.py`, `kadi/weather/drought.py`) | **`All checks passed!`** (`0` violation) |
| `uv lock --check` | **`Resolved 93 packages in 14ms`** |
| `uv run --locked --no-sync mypy kadi` (`kadi.weather.drought` en `strict = true`) | **`Success: no issues found in 52 source files`** |
| `uv run --locked --no-sync lint-imports` | **`Analyzed 50 files, 122 dependencies. Contracts: 5 kept, 0 broken.`** |
| Doctests (`--doctest-modules location.py providers.py series.py season.py growth.py water.py drought.py`) | **`24 passed in 1.15s`** (`6` dans `drought.py`, rapportés séparément de `pytest tests/`) |
| Suite T7 ciblée (`test_drought.py`, `test_providers.py`, `test_drought_properties.py`, `test_uc2_drought_oracles.py`, `test_drought_performance.py`, `test_weather_io.py`) | **`67 passed in 6.14s`** ; `drought.py` : **`99 %`** lignes + branches (`472` stmts, `4` miss, `172` branches, `5` partielles) |
| Suite météo v2 complète (`tests/{unit,property,security,integration,performance}/weather/`, `--cov=kadi.weather --cov-branch`) | **`350 passed in 18.04s`** (`0` échec) ; `drought.py` **`99 %`**, `water.py` **`99 %`**, `growth.py` **`99 %`**, `series.py` **`99 %`**, `providers.py` **`98 %`**, `season.py` **`98 %`**, `location.py` **`100 %`**, `_benin_boundary.py` **`100 %`** |
| Suite complète hors ligne avec `--extra geo` (`pytest tests/ -q`, identique à `.github/workflows/tests.yml`) | **`1 474 passed, 1 skipped` (`xlrd`), `6 deselected` (`integration`)** en `61,67 s` |
| Environnement vierge **sans** `--extra geo` (commande exacte de `tests-no-geo`) | **`Base install OK: 0 geo packages installed.` ; `345 passed, 10 skipped`** en `18,73 s` (`0` échec ; `drought.py` tourne intégralement sans `geo`) |
| Sécurité et isolation (`tests/security/weather/test_weather_io.py`) | Import à froid de `kadi.weather` et `kadi.weather.drought` vérifié en sous-processus isolé : `0` I/O, `0` réseau, `0` chargement avide de `scipy`, `requests`, `certifi`, `kadi._legacy` ou des 5 paquets `geo` |
| CI GitHub Actions multi-version observée sur PR #368 (`61947d9cad3c1ec1e81ce86bd18485fbd1a186be`, fusionnée à `ce27741`) | **`17/17` contrôles bloquants verts** (`Python 3.12`, `Python 3.13`, `Python 3.14`, `Base install without geo extra (Python 3.12)`, `Excel optional extra (.xls, Python 3.12)`, `Offline integration (UC-1, UC-7, UC-10, Python 3.12)`, `Detect quality scope`, `Import contracts (blocking)`, `Ruff targeted (blocking)`, `Mypy targeted (blocking)`, `Tests targeted (blocking)`, `Global quality advisory (kadi/)`, `quality-gate`, `Gitleaks secret scan`, `CodeQL`, `Analyze (python)`, `Analyze (actions)`) + job non bloquant `Tests d'intégration (réseau réel)` terminé avec succès séparément (`18/18` checks verts le `2026-12-31`) |

---

## 3. Oracles scientifiques (`OR-WE-10`, `OR-WE-11`, `OR-WE-12`) et performances observées

### 3.1 `OR-WE-10` - SPI-3 stratifié OMM (`WMO-No. 1090`) sur jeu gelé `climate_daily_abomey_1991_2020.csv`

- **OND 2020 (`reference_month = 12`, fin `2020-12-31`, `n = 30` occurrences complètes, `precip_total_mm = 73.40 mm`, `q = 0.0000`) :** `spi = -0.650328` (`severity = "near_normal"`), conforme à `-0.6503` à `< 1e-4` (tolérance `<= 0.01`). L'oracle historique gelé P0.3 `tests/reference/oracles/uc2/spi_3m_oracle.json` (`-0.5043` `pooled`) est conservé strictement intact.
- **Constat factuel vérifié sur DJF (`reference_month = 2`, fin `2020-02-29`) :** sur la tranche brute `1991-01-01..2020-02-29` du fichier gelé, `1990-12` est absent du CSV, si bien qu'il n'existe que **`29` fenêtres DJF complètes** (`1991-12..1992-02` à `2019-12..2020-02`, valeur OMM brute `-0.821824` sur `n = 29`). En conformité stricte avec `FR-WE-61` et `CR-0005`, `spi(precip.loc[:"2020-02-29"], window_months=3)` lève explicitement `DataError(required_count=30, available_count=29, missing_count=1)`. En ajoutant un mois complet de référence `1990-12` sec (`0.0 mm` harmattan) pour obtenir `n = 30` occurrences complètes DJF (`precip_total_mm = 0.10 mm`, `q = 0.1667`), `spi` retourne **`-0.843922`** (`severity = "near_normal"`, en accord exact `< 1e-6` avec le calcul indépendant `scipy.stats.gamma` OMM), confirmant l'élimination du faux diagnostic de sécheresse sévère (`-1.9947`) de la version `pooled` legacy.

### 3.2 `OR-WE-11` - Markov et Hurst

- **Jeu gelé Abomey 30 ans (`10 958` jours, `min_mm = 1.0`) :**
  - `markov_transitions` : `transitions_count = 10 957`, `p_dry_dry = 0.823931`, `p_dry_wet = 0.176069` (somme `1.0`), `p_wet_dry = 0.237564`, `p_wet_wet = 0.762436` (somme `1.0`, persistance humide `p_wet_wet > p_dry_wet`).
  - `hurst_exponent` : `sample_days = 10 958`, `hurst_exponent = 0.893353` (persistance climatique réaliste dans `(0.50, 0.99)`).
- **Séries analytiques et théoriques (`tests/unit/weather/test_drought.py`) :** matrice Markov périodique exacte (`<= 1e-12`), saut des paires `NaN` et lacunes calendaires (`FR-WE-64`), bruit blanc gaussien (`n = 5 000`) dans `[0.40, 0.65]` et marche aléatoire `> 0.65`.

### 3.3 `OR-WE-12` - Score expérimental de risque de pluie (`DE-6-A`) et protocole `RainForecast` (`FR-MA-39`)

- Rejeu hors ligne des prévisions Open-Meteo gelées (`open_meteo_forecast_cotonou_raw.json`, `open_meteo_forecast_parakou_raw.json`, couvrant `J+0..J+6`) combinées à l'historique Abomey 30 ans : `days = 6` produit un `RainProbResult` borné (`experimental=True`, `calibrated=False`, `event_aligned=False`, `forecast_event="max_hourly_gt_0.1mm"`, `markov_event="daily_sum_ge_1.0mm"`), tandis que `days = 7` lève explicitement `DataError(required_count=7, available_count=6, missing_count=1)`.
- Compatibilité structurelle `isinstance(result, RainProbabilityResult)` et `isinstance(adapter, RainForecast)` vérifiée sur un consommateur simulé de logistique sans jamais importer `kadi.market` ni modifier `kadi/_types.py`.

### 3.4 Performances locales observées (30 ans Abomey, `10 958` jours, après chargement initial `scipy`)

| Fonction | Temps observé (`.kadi_venv`, Python `3.14.4`) | Budget cible (`REACTORISATION.md` §6) | Comparaison baseline v1.2.2 |
|---|---|---|---|
| `spi(..., window_months=3)` | **`3,50 ms`** | `< 200 ms` | Conforme (57x sous le budget) |
| `markov_transitions(...)` | **`1,92 ms`** | `< 200 ms` | Conforme (104x sous le budget) |
| `hurst_exponent(...)` | **`3,90 ms`** | `< 200 ms` | **59x plus rapide** que `229,79 ms` en v1.2.2 |
| `rain_probability(..., days=7)` | **`2,25 ms`** | `< 200 ms` | Conforme (89x sous le budget) |

---

## 4. Réserves et étapes suivantes maintenues ouvertes

- **CI GitHub Actions multi-version (`Python 3.12`/`3.13`/`3.14`) et fusion PR #368 :** validées et fusionnées dans `refactor/v2.0.0` au SHA `ce277417c6c71742b0c1921d98fd59f630fa4776` (tête PR revue `61947d9cad3c1ec1e81ce86bd18485fbd1a186be`, `17/17` contrôles CI bloquants verts + job réseau non bloquant terminé avec succès séparément, compatibilité `slots=True` de `RainProbResult` confirmée sous Python 3.12, 3.13 et 3.14).
- **Façade `Weather` et retrait legacy (`2A`) :** `kadi/weather/risk.py` et `Weather.drought` / `Weather.rain_prob` dans `kadi/weather/session.py` restent conservés jusqu'à T8 (préservant `kadi/market/logistics.py`, `kadi/market/__init__.py` et `tests/weather/test_session.py`).
- **Calibration empirique `DE-6` :** `rain_probability` conserve `calibrated=False` et `experimental=True` tant que des prévisions d'ensemble journalières appariées à des pluviomètres béninois n'ont pas été évaluées (Brier, ECE, log-loss) et validées par un climatologue.
- **Lots suivants non démarrés :** T8 (`simulation.py` conditionné par l'ouverture/application préalable de `DC-WE-04`, `report.py`, finalisation de la façade `Weather` dans `session.py`, retrait coordonné des modules legacy météo) et T9 (clôture globale `kadi.weather`).
- **Réserves antérieures inchangées :** `G4 / DE-3`, `QU-5`, `SPEC-006`, `D7`, porte `DC-WE-04` (avant T8), consultations externes (`pending`) et statut `not_started` de `kadi.weather` dans `docs/audit/quality/module-migration-registry.json`.
