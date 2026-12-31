# Audit des dépendances legacy et recommandation de suppression T9.6 (`T9-L6`)

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 (`delsDin/kadipy`) |
| Phase / Lot | Phase 4 - Weather, lot T9 (`T9.6`, PR 1 sans suppression physique) |
| Branche cible | `refactor/v2.0.0` |
| SHA audité (`refactor/v2.0.0`) | `1106f696790ec5a8196ceb2dd659d4af04361101` (PR #372 fusionnée le `2026-12-31T15:50:28Z`) |
| Branche de travail PR 1 | `docs/phase4-t9-audit-and-legacy-inventory` |
| Date de l'inventaire | `2026-12-31` |
| Orientation mainteneur | Arbitrage `2A` (retrait des 4 fichiers legacy `kadi/weather/` + `__getattr__` en PR 2 ; composants partagés Phase 5 strictement protégés) |

> **Règle impérative (`10-plan-t9-qualite-audit-cloture.md` §7 T9.6 et §12) :** aucune suppression physique n'est effectuée dans cette PR 1. Le présent document établit l'inventaire exhaustif des références dans tout le dépôt et formalise la décision de suppression soumise à ratification avant exécution isolée en PR 2 (`refactor/phase4-t9-legacy-retirement`).

## 1. Inventaire complet des fichiers legacy dans `kadi/weather/`

| Fichier | Lignes | Imports internes legacy constatés | Remplacement v2 vérifié | Statut proposé en PR 2 |
|---|---:|---|---|---|
| `kadi/weather/data.py` | `807` | `kadi._legacy.cache`, `kadi._legacy.config`, `kadi.exceptions`, `kadi._sources` (`open_meteo`, `chirps`), `kadi._utils.network` | `kadi.weather.providers` (`OpenMeteoProvider`, `ChirpsProvider`, `fetch_merged_history`) + `kadi.weather.series` (`build_daily_series`, `merge_precipitation_series`, `validate_weather_series`, `WeatherSeries`) + `kadi.cache.CacheStore` + `kadi._http.HttpClient` | **Supprimer** + verrouiller dans `retired_paths` |
| `kadi/weather/phenology.py` | `620` | `kadi.exceptions` (`DataError`, `CropError`) | `kadi.weather.season` (`onset`, `cessation`, `OnsetResult`, `CessationResult`) + `kadi.weather.growth` (`growing_degree_days`, `CROP_PARAMS`, `CropGrowthParams`, `GDDResult`) | **Supprimer** + verrouiller dans `retired_paths` |
| `kadi/weather/hydrology.py` | `532` | `kadi.exceptions` (`DataError`, `CropError`, `ValidationError`), `kadi._sources.soilgrids` | `kadi.weather.water` (`et0_hargreaves`, `et0_penman_monteith`, `runoff`, `water_balance`, `water_balance_report`, `SOIL_PARAMS`, `CROP_KC`, `CROP_DEPLETION_FRACTION`) + `kadi.weather.providers.SoilGridsProvider` | **Supprimer** + verrouiller dans `retired_paths` |
| `kadi/weather/risk.py` | `630` | `kadi.exceptions` (`DataError`, `ValidationError`) | `kadi.weather.drought` (`spi`, `drought_severity`, `markov_transitions`, `hurst_exponent`, `rain_probability`, `SPIResult`, `MarkovResult`, `HurstResult`, `DroughtResult`, `RainProbResult`, `DailyRainProb`) | **Supprimer** + verrouiller dans `retired_paths` |
| `kadi/weather/__init__.py` (`_DEPRECATED_LEGACY_MAP`, `_resolve_legacy_class`, `__getattr__`, `L154-210`) | `57` | Imports paresseux de `kadi.weather.{data,phenology,hydrology,risk}` (`WeatherLoader`, `WeatherData`, `Phenology`, `Hydrology`, `Risk`, `RiskIndicators`) | Exports statiques v2 uniquement (`61` symboles triés dans `__all__`, zéro `__getattr__` legacy conformément à `ADR-0004`) | **Retirer le bloc `__getattr__` legacy** |
| `kadi/weather/README.md` | `179` | Documentation française v1.2.2 (`WeatherLoader`, `historical`, `gdd`, `rain_prob`, `soil_type="ferrugineux"`) | Documentation technique v2 en anglais (`ADR-0006`) | **Réécrire en anglais v2 (`4A`)** |

Total du code de production legacy à retirer en PR 2 : **`4` fichiers (`2 589` lignes)** + `57` lignes transitoires dans `kadi/weather/__init__.py`.

## 2. Recherche exhaustive des consommateurs dans l'ensemble du dépôt

Recherche statique (AST + regex sur `kadi/`, `tests/`, `scripts/`, `examples/`, `benchmarks/`, `tools/`, `docs/`, `.github/`, `pyproject.toml`, `mkdocs.yml`) exécutée sur `1106f69` :

### 2.1 Code de production (`kadi/`)

- **Imports exécutables des 4 modules legacy hors eux-mêmes :** **uniquement `kadi/weather/__init__.py` (`L163`, `L167`, `L171`, `L175`)**.
- **`kadi/__init__.py` :** aucun symbole météo legacy (`WeatherSession` déjà retiré en T2 ; `_DEPRECATED` ne conserve que `MarketSession` pour Phase 5 ; `_LAZY_EXPORTS["Weather"]` pointe sur `kadi.weather.session.Weather`).
- **`kadi/market/` :** **0 import** de `kadi.weather.{data,phenology,hydrology,risk}` ni de `WeatherLoader`/`Phenology`/`Hydrology`/`Risk`. Les deux ponts transitoires autorisés (`kadi/market/logistics.py::_rain_prob` et `kadi/market/__init__.py::Market.climate_risk`) consomment nativement `Weather.rain_probability(...)` et `Weather.drought(...)` via `_select_matching_kwargs`, sans aucun couplage d'import vers `kadi.weather`.
- **Mentions uniquement en commentaires ou docstrings (non exécutables) :** `kadi/_sources/soilgrids.py` (`L7`, `L57`), `kadi/_sources/chirps.py` (`L238`), `kadi/weather/water.py` (`L1`).

### 2.2 Composants partagés protégés (strictement préservés jusqu'à la Phase 5)

Conformément à `10-plan-t9-qualite-audit-cloture.md` §7 T9.6, `00-phase-4-kadi-weather-plan.md` §1.3 et l'arbitrage `2A` :

| Composant protégé | Consommateurs vérifiés sur `1106f69` | Décision T9.6 |
|---|---|---|
| `kadi/exceptions.py` | `kadi/_legacy/`, `kadi/_sources/`, `kadi/_utils/`, `kadi/market/`, `tests/test_market/` | **Préservé intact** (retrait Phase 5) |
| `kadi/_legacy/` (`config.py`, `cache.py`, `__init__.py`) | `kadi/_sources/`, `kadi/market/`, `tests/test_config.py`, `tests/test_cache.py` | **Préservé intact** (retrait Phase 5) |
| `kadi/_sources/` (`open_meteo.py`, `chirps.py`, `soilgrids.py`, `wfp.py`, `exchange.py`, `__init__.py`) | `kadi/market/`, `tests/test_market/`, `tests/weather/test_soilgrids.py`, `tests/weather/test_chirps.py`, `scripts/setup_offline_data.py` | **Préservé intact** (retrait Phase 5) |
| `kadi/_utils/` (`coordinates.py` `46` L, `network.py` `54` L) | Après suppression de `kadi/weather/data.py`, `0` import exécutable dans `kadi/` ; référencé dans `pyproject.toml` (`ignore_errors`) et listes d'interdiction `tests/security/` | **Préservé intact (`2A`)** (retrait coordonné Phase 5) |
| `tests/reference/` | Jeux de données, captures v1.2.2 et oracles gelés Phase 0 (`git log` intact depuis `a66bd64`) | **Strictement préservé intact** |
| `tools/capture_reference/` (`capture_uc2.py`, `capture_uc3.py`) | Scripts historiques de capture v1.2.2 (preuve P0.3) | **Préservés intacts** (archives historiques) |
| `tools/benchmarks/` (`benchmark_uc2.py`, `benchmark_uc3.py`) | Scripts historiques de benchmark v1.2.2 | **Préservés intacts** (archives historiques) |
| `examples/weather/*.ipynb` | Notebooks v1.2.2 (`00_session.ipynb` à `06_risk.ipynb`, symétrique `examples/kidas/` en Phase 3 T11) | **Préservés intacts** (hors périmètre T9) |

### 2.3 Suite de tests historique `tests/weather/` (`11` fichiers, `122` tests collectés)

Chaque fichier de `tests/weather/` a été audité individuellement pour garantir qu'aucune couverture utile n'est perdue :

| Fichier `tests/weather/` | Tests | Cible réelle testée | Couverture v2 de remplacement | Action recommandée en PR 2 (`2A`) |
|---|---:|---|---|---|
| `test_data.py` | `9` | `WeatherLoader`, `WeatherData` (`kadi.weather.data`) | `tests/unit/weather/test_open_meteo_provider.py`, `test_series.py`, `test_weather_series.py`, `tests/integration/weather/test_open_meteo_transport.py` (`324` unit + `18` integration) | **Supprimer** (100 % remplacé) |
| `test_phenology.py` | `11` | `Phenology` (`kadi.weather.phenology`) | `tests/unit/weather/test_season.py`, `test_growth.py`, `tests/property/weather/test_season_growth_properties.py`, `tests/integration/weather/test_uc2_phenology_oracles.py` | **Supprimer** (100 % remplacé) |
| `test_hydrology.py` | `8` | `Hydrology` (`kadi.weather.hydrology`) | `tests/unit/weather/test_water.py`, `tests/property/weather/test_water_properties.py`, `tests/integration/weather/test_uc3_water_oracles.py` | **Supprimer** (100 % remplacé) |
| `test_risk.py` | `22` | `Risk`, `RiskIndicators` (`kadi.weather.risk`) | `tests/unit/weather/test_drought.py`, `tests/property/weather/test_drought_properties.py`, `tests/integration/weather/test_uc2_drought_oracles.py` | **Supprimer** (100 % remplacé) |
| `test_issue_186.py` | `1` | `Hydrology` (rejet culture normalisée, `CropError` legacy) | `tests/unit/weather/test_water.py::test_crop_coefficient_rejects_unknown_crop_and_unknown_stage`, `test_growth.py::test_growing_degree_days_rejects_unknown_crops_and_invalid_inputs` | **Supprimer** (100 % remplacé) |
| `test_issue_198.py` | `3` | `Risk` (états manquants Markov) | `tests/unit/weather/test_drought.py::test_markov_transitions_all_dry_all_wet_and_error_paths` | **Supprimer** (100 % remplacé) |
| `test_performance.py` | `4` | `Hydrology`, `Risk` (perf v1.2.2) | `tests/performance/weather/test_location_performance.py`, `test_season_growth_performance.py`, `test_water_performance.py`, `test_drought_performance.py` (`4` tests v2) | **Supprimer** (100 % remplacé) |
| `test_session.py` | `7` | **`Weather` v2** (`kadi.weather`) | Complète `tests/unit/weather/test_weather_facade.py` | **Migrer / fusionner sous `tests/unit/weather/`** (préserver les 7 tests) |
| `test_session_detected_soil.py` | `1` | **`Weather` v2** (isolation sol explicite vs détecté, `FR-WE-72`) | Référencé dans `weather-requirements-tests-matrix.csv` (`FR-WE-72`) | **Migrer sous `tests/unit/weather/test_weather_facade.py`** (préserver le test et mettre à jour la matrice en PR 3) |
| `test_soilgrids.py` | `31` | **`kadi._sources.soilgrids`** (module protégé Phase 5) | `kadi.weather` utilise `SoilGridsProvider` (`test_soilgrids_provider.py`), mais `kadi._sources.soilgrids` reste protégé jusqu'en Phase 5 | **Déplacer vers `tests/test_sources/test_soilgrids.py`** (`2A` ratifié) tant que `kadi._sources` existe |
| `test_chirps.py` | `25` | Mixte : `20` tests `kadi._sources.chirps` (protégé), `4` tests `WeatherLoader` (legacy), `1` test `Weather.history` v2 (`test_session_historical_propage_source`) | Les `4` tests `WeatherLoader` sont 100 % remplacés par `test_chirps_provider.py` et `test_chirps_soilgrids_transport.py` ; `test_session_historical_propage_source` est v2 | **Nettoyer et déplacer :** retirer les `4` tests `WeatherLoader`, migrer le `1` test v2 sous `tests/unit/weather/`, **déplacer les `20` tests `kadi._sources.chirps` vers `tests/test_sources/test_chirps.py`** (`2A` ratifié) afin de retirer complètement `tests/weather/` |

### 2.4 Configuration, CI, tests de sécurité et documentation

- **`pyproject.toml` (`L272-275`) :** retirer `"kadi.weather.data"`, `"kadi.weather.hydrology"`, `"kadi.weather.phenology"`, `"kadi.weather.risk"` du bloc `ignore_errors = true` et simplifier le bloc `strict = true` vers `"kadi.weather"` et `"kadi.weather.*"` ; ajouter `mutmut` et `interrogate` aux dépendances de développement (`3B`).
- **`docs/audit/quality/module-migration-registry.json` :**
  - ajouter les `4` chemins retirés (`kadi/weather/data.py`, `kadi/weather/phenology.py`, `kadi/weather/hydrology.py`, `kadi/weather/risk.py`) dans `retired_paths` (verrouillage anti-réintroduction CI identique à `kadi/kidas` en Phase 3 T11) ;
  - mettre à jour les dépendances et tests de `kadi.weather` (`internal_dependencies`: `["kadi.core", "kadi.io"]` au lieu de `kadi._sources`/`kadi._utils`/`kadi.root` ; `tests`: les 5 dossiers `tests/{unit,property,security,performance,integration}/weather`), retirer `kadi.weather` des consommateurs de `kadi._legacy`, `kadi._sources` et `kadi._utils`, et pointer les tests de `kadi._sources` vers les tests conservés des connecteurs protégés. *(La promotion du champ `status` de `kadi.weather` à `quality_validated` intervient uniquement en PR 3 après décision T9.9 selon `§12` étape 8 et `5A`.)*
- **`tests/test_ci_quality_scope.py` (`L115-128`) :** adapter `test_scenario_04_module_and_shared_module` (puisque `kadi._sources` n'a plus `kadi.weather` comme consommateur après retrait legacy) et ajouter un test explicite sur les `4` nouveaux `retired_paths` de `kadi/weather/` (suppression autorisée, réintroduction bloquée par `ScopeDetectionError`).
- **`tests/security/weather/test_simulation_and_facade_security.py` (`L65-68`) :** conserver la liste des modules interdits et ajouter la preuve explicite que `importlib.util.find_spec("kadi.weather.<legacy>") is None` et `import kadi.weather.<legacy>` lève `ModuleNotFoundError` (symétrique à `tests/security/` pour `kadi.kidas`).
- **`docs/{en,fr}/weather/*.md` (`8` directives `mkdocstrings`), `docs/migration.md` et `kadi/weather/README.md` (`4A`) :**
  - retirer les `8` directives cassantes (`::: kadi.weather.data.WeatherLoader`, `::: kadi.weather.phenology.Phenology`, `::: kadi.weather.hydrology.Hydrology`, `::: kadi.weather.risk.Risk` dans `docs/{en,fr}/weather/{index,phenology,hydrology,risk}.md`) avec bandeaux d'archive v1.2.2 ;
  - ajouter la section complète `kadi.weather` v1.2.2 -> v2.0.0 dans `docs/migration.md` (`ADR-0004`) ;
  - mettre à jour `kadi/weather/README.md` en anglais v2.0.0 (`ADR-0006`) ;
  - corriger `ANOM-T9-01` (`CR-0002` -> `Implemented`).

## 3. Décision de suppression recommandée (`T9.6`)

Sur la base de l'inventaire exhaustif ci-dessus :

- **Recommandation formelle :** **Suppression partielle ciblée autorisée en PR 2 (`refactor/phase4-t9-legacy-retirement`)**, conformément à l'arbitrage `2A` :
  1. **Supprimer** `kadi/weather/{data,phenology,hydrology,risk}.py`, le bloc transitoire `__getattr__` / `_DEPRECATED_LEGACY_MAP` dans `kadi/weather/__init__.py`, leurs `4` overrides `ignore_errors` dans `pyproject.toml`, les `7` fichiers de tests purement legacy de `tests/weather/` et les `4` tests `WeatherLoader` de `test_chirps.py`.
  2. **Migrer et préserver** les `9` tests v2 existants (`test_session.py` `7`, `test_session_detected_soil.py` `1`, `test_session_historical_propage_source` `1`) sous `tests/unit/weather/`.
  3. **Protéger strictement** `kadi/exceptions.py`, `kadi/_legacy/`, `kadi/_sources/`, `kadi/_utils/`, les `51` tests des clients protégés `kadi._sources.{soilgrids,chirps}` (déplacés dans `tests/test_sources/` et déclarés dans `kadi._sources.tests` du registre afin de retirer complètement `tests/weather/`, arbitrage `2A` ratifié), `tests/reference/`, `tools/capture_reference/`, `tools/benchmarks/` et `examples/weather/`.
  4. **Verrouiller** les `4` chemins retirés dans `retired_paths` (`module-migration-registry.json`) et vérifier `tests/security/weather/` (`ModuleNotFoundError` + `find_spec is None`).
  5. **Intégrer `mutmut` + `interrogate` (`3B`) et exécuter T9.7 complet** (tests multi-versions `3.12`/`3.13`/`3.14`, `tests-no-geo`, `tests-xls`, `quality-gate`, `Gitleaks`, `CodeQL`, `interrogate` `100 %`, `mutmut >= 70 %` sur `water`, `drought`, `season`, `growth`) sur le SHA candidat de PR 2 avant la décision finale T9.9 en PR 3.
