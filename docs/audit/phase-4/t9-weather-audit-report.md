# Rapport d'audit technique T9 - `kadi.weather` (`T9-L1` à `T9-L5` et `T9-L7`)

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 (`delsDin/kadipy`) |
| Phase / Lot | Phase 4 - Weather, lot T9 (PR 1 `#373` fusionnée à `da4b204` ; PR 2 `#374` fusionnée à `ed5dd17` ; PR 3 décision de clôture T9.9) |
| Branche cible | `refactor/v2.0.0` |
| SHA audité (`refactor/v2.0.0`) | PR 1 : `1106f696790ec5a8196ceb2dd659d4af04361101` (PR `#372`) ; PR 2 : fusionnée `ed5dd17c5e491478e8000ae4103981851cc38007` (tête CI `d4bb3b60d3ffa3c257904ac18f8028e8fd5b4788`, PR `#374` fusionnée le `2026-12-31T17:03:31Z`) |
| Branches de travail | PR 1 : `docs/phase4-t9-audit-and-legacy-inventory` (`#373`, fusionnée) ; PR 2 : `refactor/phase4-t9-legacy-retirement` (`#374`, fusionnée) ; PR 3 : `docs/phase4-t9-closure-decision` |
| Date d'audit | `2026-12-31` |
| Environnement d'audit | `.kadi_venv` (Python `3.14.4`, `uv.lock` `93` paquets en PR 1, `103` paquets en PR 2 après ajout de `interrogate==1.7.0` et `mutmut==3.10.0`) |
| Arbitrages mainteneur appliqués | `1A + 1C-1` (3 PR séquentielles + 3 livrables consolidés), `2A` (retrait ciblé des 4 fichiers legacy en PR 2, composants Phase 5 protégés, tests `kadi._sources` déplacés dans `tests/test_sources/`), `3B` (ajout `mutmut` + `interrogate` en PR 2 pour T9.7), `4A` (documentation et `CR-0002` en PR 2), `5A` (Option B - Clôture technique avec réserves + `quality_validated` actés en PR 3 dans `t9-closure-decision.md`) |
| Statut registre `kadi.weather` | Promu à `quality_validated` en PR 3 (avec réserves documentées dans `docs/audit/phase-4/t9-closure-decision.md`) |

## 1. Contrôle d'entrée et gel du périmètre (`T9.0`)

Toutes les conditions d'entrée fixées par `docs/process/phase-4/10-plan-t9-qualite-audit-cloture.md` (§4) ont été vérifiées sur le dépôt :

1. **PR #372 fusionnée :** `docs/phase4-t8-closure-sync` fusionnée dans `refactor/v2.0.0` le `2026-12-31T15:50:28Z` au SHA `1106f696790ec5a8196ceb2dd659d4af04361101` (`15/15` jobs exécutés `success`, `3` jobs ciblés `skipped` sur PR documentaire, `quality-gate` `success`).
2. **Synchronisation normative complète :** `CR-0001` (`DC-WE-01`, PR #354/#355), `CR-0002` (`DC-WE-02`, PR #354/#355/#362, anomalie P3 `ANOM-T9-01` relevée sur la fiche CR), `CR-0003` (`DC-WE-05`, PR #357/#358), `CR-0004` (`DC-WE-06`, PR #365/#364), `CR-0005` (`DC-WE-03`, PR #367/#368) et `CR-0006` (`DC-WE-04`, PR #370/#371) sont toutes appliquées dans `EXIGENCE.md` (`SHA-256 ff0564f9c1da4cf9ee7e997528040abdd466ab17fcc12e84abd3e45deb94060d`), `USE-CASE.md` (`SHA-256 91754e2131eb188ff8d6a3b9a8752d086041b45d0c17373216c96a7fe63c2632`), `weather-contracts.md` et les matrices CSV.
3. **Traçabilité T0-T8 archivée :** rapports `t0-audit-initial.md` à `t8-facade-simulation-validation.md`, registres scientifiques `t5-scientific-parameters-register.md` et `t6-scientific-parameters-register.md`, et `tests/reference/` intact depuis la Phase 0 (`git log -- tests/reference/` s'arrête au commit `a66bd64`, `0` modification sur les Phases 1 à 4).
4. **Gel fonctionnel :** aucune nouvelle fonctionnalité ni modification de contrat n'est introduite dans T9.

## 2. Audit des contrats publics et de l'architecture (`T9.1` / `T9-L1`)

### 2.1 Surface publique `kadi.weather.__all__` et signatures

Vérification directe par introspection Python et AST sur `1106f69` :

- **`kadi.weather.__all__` :** exactement **`61` symboles uniques** ordonnés selon la convention `isort` (`9` constantes `UPPER_CASE`, `28` classes/types `PascalCase`, `24` fonctions `snake_case`), alignés à `100 %` sur `docs/specifications/contracts/weather-contracts.md` et couverts par `tests/unit/weather/test_providers.py::test_weather_package_exports_exact_t8_public_api`.
- **Isolation stricte de la simulation (`CR-0006` / `QU-4-B`) :** `simulated_weather` et `SyntheticWeatherProvider` sont absents de `kadi.weather.__all__` et inaccessibles en attribut sur `kadi.weather` (`hasattr(kadi.weather, ...) is False`).
- **Absence de paramètre `simulated` sur `Weather(...)` :** signature vérifiée `Weather(self, lat, lon, name=None, *, settings=None, cache=None, http_client=None, history_provider=None, forecast_provider=None, soil_provider=None, clock=None)`.
- **Absence de shims v1.x sur `Weather` (`ADR-0004`) :** zéro méthode/propriété v1 (`historical`, `gdd`, `rain_prob`, `drought_index`, `loader`, `phenology`, `risk`, `WeatherSession`). Le mécanisme transitoire `__getattr__` / `_DEPRECATED_LEGACY_MAP` dans `kadi/weather/__init__.py` reste le seul point de résolution legacy et est planifié pour retrait en PR 2 (`T9.6`).
- **Immutabilité et typage des 16 dataclasses de résultat (`FR-WE-74`) :** `Location`, `WeatherSeries`, `OnsetResult`, `CessationResult`, `CropGrowthParams`, `GDDResult`, `SoilParameters`, `WaterBalanceResult`, `WaterBalanceReport`, `SPIResult`, `MarkovResult`, `HurstResult`, `DroughtResult`, `DailyRainProb`, `RainProbResult` et `LocalityReport` sont toutes vérifiées `@dataclass(frozen=True, slots=True)`. `WeatherSeries` et `WaterBalanceResult` n'exposent aucun attribut public `.data` ni `.daily` (copies défensives exclusivement via `.to_dataframe()`).
- **Conformité structurelle `RainForecast` (`FR-MA-39`) :** `isinstance(Weather(9.34, 2.63, "Parakou"), kadi._types.RainForecast) is True` sans aucun import de `kadi.market`.

### 2.2 Frontières d'importation, effets de bord et répartition des modules

- **Contrôle AST des 12 fichiers v2 `kadi/weather/*.py` (`29 361` lignes dont `18 888` lignes de constantes ADM0 compilées dans `_benin_boundary.py`) :**
  - `0` import de `kadi._legacy`, `kadi._sources`, `kadi._utils`, `kadi.exceptions`, `kadi.market`, `pickle`, `shelve`, `marshal` ;
  - `0` appel à `print`, `eval`, `exec` ;
  - `0` import de `kadi.weather.{data,phenology,hydrology,risk}` hors du bloc transitoire `_resolve_legacy_class` dans `kadi/weather/__init__.py` (ciblé pour retrait en PR 2) ;
  - `87/87` (`100 %`) docstrings publiques présentes sur les modules, classes, fonctions et méthodes publiques.
- **Contrats `import-linter` :** `Analyzed 52 files, 138 dependencies. Contracts: 5 kept, 0 broken.` (`no-circular-dependencies-between-top-level-packages`, `weather-and-market-independence`, `io-must-not-import-domain-modules`, `processing-must-import-only-io-and-errors`, `core-foundation-must-not-import-domain-modules`).
- **Zéro I/O à l'import (`CC-07`) et à la construction (`FR-WE-70`) :** vérifié en sous-processus isolé (`tests/security/weather/test_weather_initialization.py`, `test_weather_io.py`, `test_simulation_and_facade_security.py` : `13 passed in 14.62s`), confirmant `0` accès disque/SQLite/env/réseau et `0` chargement avide de `kadi.io`, `scipy`, `kadi._legacy`, `kadi.market` ou des 5 paquets `geo`.
- **Ponts transitoires côté `kadi.market` (`4A`) :** deux points bornés audités dans `kadi/market/logistics.py::_rain_prob` (`L101-145`) et `kadi/market/__init__.py::Market.climate_risk` (`L581-708`), utilisant `_select_matching_kwargs` par inspection de signature (`inspect.signature(...).bind(...)`) sans dépendance inverse depuis `kadi.weather`. Une anomalie mineure P3 est relevée dans `Market.climate_risk` ligne 692 (`ANOM-T9-02`).

**Conclusion `T9.1` :** conforme, `0` écart P1/P2.

## 3. Audit des providers, des données et de la provenance (`T9.2` / `T9-L2`)

| Domaine audité | Contrat vérifié | Preuves exécutées sur `1106f69` | Niveau de validation |
|---|---|---|---|
| Localisation ADM0 Bénin (`FR-WE-01`..`04`, `DE-1-A`) | Polygone ADM0 UN SALB / HDX `cod-ab-ben` compilé dans `_benin_boundary.py`, `covers` Python pur sans tampon ni `shapely`, zones `south`/`centre`/`north` et régimes `bimodal`/`transitional`/`unimodal` | `tests/unit/weather/test_location.py`, `tests/property/weather/test_location_properties.py`, `tests/performance/weather/test_location_performance.py`, couverture `location.py` `100 %`, `_benin_boundary.py` `100 %` | Vérifié localement et en CI (suivi géomaticien optionnel ouvert) |
| Open-Meteo (`FR-WE-10`, `11`, `14`, `15`, `16`) | Transport exclusif `kadi._http` (HTTPS `CC-08`, timeout `CC-09`, retries `CC-10`), `CacheStore` JSON atomique sans `pickle` (TTL `86 400 s` / `31 536 000 s` surchargeables, horloge injectable), horizons `[1, 16]` validés avant cache/HTTP, rejeu des 3 JSON gelés `tests/reference/` | `tests/unit/weather/test_open_meteo_provider.py`, `tests/integration/weather/test_open_meteo_transport.py`, `tests/security/weather/test_weather_io.py`, couverture `providers.py` `98 %` | Vérifié localement et en CI |
| CHIRPS v3.0 (`FR-WE-12`, `13`, `23`, `ADR-0010`) | Opt-in explicite derrière `extra="geo"` (`ConfigurationError(key="rasterio", extra="geo")` avant HTTP si absent), URL `v3.0/daily/final/rnl`, délai officiel `21 j`, `unpublished_dates` exclus sans `0.0` ni bascule Open-Meteo, validation CRS + `rasterio.warp.transform`, fusion explicite `fetch_merged_history` / `merge_precipitation_series` | `tests/unit/weather/test_chirps_provider.py`, `tests/property/weather/test_chirps_properties.py`, `tests/integration/weather/test_chirps_soilgrids_transport.py`, `tests/security/weather/test_weather_io.py` | Vérifié localement et en CI (suivi agronome complémentaire ouvert) |
| SoilGrids v2.0 (`FR-WE-14`, `16`, `53`, `ADR-0010`) | Strictement hors `extra="geo"`, `kadi._http` + `CacheStore` TTL `365 j`, table immuable `WRB_TO_SOIL_CLASS` (`32` groupes), zéro repli silencieux `"ferrugineux"` (`SourceUnavailableError` si indisponible ou WRB non mappé) | `tests/unit/weather/test_soilgrids_provider.py`, `tests/integration/weather/test_chirps_soilgrids_transport.py`, `tests/security/weather/test_weather_io.py` | Vérifié localement et en CI |
| Séries journalières et lacunes (`FR-WE-20`..`24`, `CR-0003`) | Grille continue `[start, end]`, températures interpolées uniquement sur trous intérieurs `1..3 j` (`4+ j` et bords `NaN`), `precip_mm` manquante strictement conservée à `NaN` (`0.0 mm` préservé comme jour sec), `ValidationError` sur bornes physiques (`[-5, 55] °C`, `precip_mm >= 0`, etc.) | `tests/unit/weather/test_series.py`, `test_weather_series.py`, `tests/property/weather/test_series_properties.py`, `test_gap_filling_properties.py`, couverture `series.py` `99 %` | Vérifié localement et en CI |
| Provenance, confidentialité et non-bascule (`CC-01`, `05`, `06`, `15`) | `ProvenanceEntry(source, simulated, fetched_at_utc)` UTC sur chaque sortie, propagation virale `simulated=True` lors de tout mélange réel + simulé, rédaction de jetons dans logs/erreurs/cache, zéro bascule automatique vers simulation | `tests/security/weather/test_weather_io.py`, `test_simulation_and_facade_security.py`, `tests/integration/weather/test_weather_use_cases.py` | Vérifié localement et en CI (`SPEC-006` sur `CC-01`/`CC-02` reste ouvert) |

**Conclusion `T9.2` :** conforme, aucun fallback silencieux ni mélange non signalé entre réel et simulé.

## 4. Audit des traitements, modèles et paramètres provisoires (`T9.3` / `T9-L3`)

### 4.1 Vérification logicielle et confrontation aux oracles

- **Phénologie (`season.py`, `98 %`) :** Sivakumar (1988) `unimodal` dès le 1er mai (`20 mm / 3 j`, contrôle `30 j` sans séquence sèche `> 7 j` `< 1,0 mm`), Walter-Anyadike cumulatif progressif `bimodal`/`transitional` (`CR-0002`, `onset_2=None` autorisé sur `S2` sèche), cessation à rebours `>= 20,0 mm`, invariant strict `cessation >= onset` vérifié par `hypothesis`, `reliable = (years_count >= 30)`. Abomey 2020 : `onset_1 = 2020-05-22`, `cessation_1 = 2020-10-10` (`141 j`).
- **Degrés-jours (`growth.py`, `99 %`) :** formule simple sans plafond par défaut + `t_upper` optionnel avant moyenne, plafonnement `pct_cycle <= 100.0`, stades `vegetative`/`flowering`/`maturity`, distinction stricte températures `<= Tbase` (`0.0`) vs manquantes (`DataError`). Accord exact sur `gdd_maize_2020_oracle.json` (`2004.35` sans plafond, `1906.30` avec `t_upper=30.0`).
- **Hydrologie et bilan hydrique (`water.py`, `99 %`) :** ET0 Hargreaves exact sur `OR-WE-07` (`543.3461 mm` sur `water_balance_invariants_oracle.json`), ET0 Penman-Monteith exact sur FAO-56 Exemple 18 `OR-WE-08` (`3.8801 mm/j` Eq. 17 vs `3.9 mm/j` publié ; `3.7873 mm/j` Eq. 19), SCS-CN AMC I/II/III avec amorçage pré-période (`prior_precip_mm` / extraction pré-`start`) et repli neutre AMC II (`CR-0004`), bilan FAO-56 Chapitre 8 (`RAW`, `Ks` effectif réalisé, `ETa`, `unmet_etc_mm`, `deep_percolation_mm`, fermeture massique exacte vérifiée par `hypothesis`), rejet atomique par `DataError` avec dates ISO sur précipitations/données manquantes sans imputation `0.0 mm`.
- **Sécheresse et probabilité de pluie (`drought.py`, `99 %`) :** SPI stratifié par mois calendaire OMM (`WMO-No. 1090`, `CR-0005`), exclusion stricte des mois incomplets, `H(0) = q`, `7` classes symétriques McKee et al. (1993), accord exact `OR-WE-10` (OND `-0.650328` ; DJF `n=29` `DataError`, `n=30` `-0.843922` `near_normal`), Markov `float64` sans repli `0.5/0.5`, Hurst R/S vectorisé (`3.90 ms` sur 30 ans, exclusion blocs `NaN`/variance nulle), score expérimental `rain_probability` (`DE-6-A`) avec `experimental=True`, `calibrated=False`, `event_aligned=False` par défaut (et invariant strict `event_aligned=False` sur `Weather.rain_probability(...)`), opt-in `event_aligned=True` *fail-closed* uniquement sur `drought.rain_probability(...)`.

### 4.2 Inventaire des paramètres provisoires et validations scientifiques encore requises

Conformément aux règles d'audit (§6 et §10), aucun paramètre provisoire n'est déclaré validé scientifiquement ni validé par un expert métier :

| Paramètre / table | Valeurs actuelles dans le code | Étiquetage vérifié dans le code | Validation scientifique / experte requise |
|---|---|---|---|
| `CROP_PARAMS` (`growth.py`) | `maize` (`10.0 °C`, `1300`), `rice` (`10.0`, `1500`), `cassava` (`14.0`, `3000`), `sorghum` (`11.0 °C` Hammer et al. 1993, `1400`), `tomato` (`10.0`, `1000`) | Champ `source` indique explicitement `gdd_required: provisional inherited baseline ... pending Benin agronomist/INRAB validation` pour les 5 cultures (y compris le sorgho) | Validation variétale INRAB / agronome béninois (en particulier les cumuls `gdd_required` et le paramétrage du sorgho) |
| `SOIL_PARAMS` (`water.py`) | `ferruginous` (`100`, `82`, `15`), `ferrallitic` (`130`, `75`, `35`), `sandy` (`60`, `65`, `100`), `loamy` (`150`, `78`, `10`) | Champ `source` indique explicitement `Provisional reference assumption ... not field-measured; pending Benin pedologist/INRAB validation` (écart `150` vs `120 mm` documenté) | Validation pédologue / hydrologue INRAB ; `SoilParameters` reste injectable en argument |
| `CROP_KC` et `CROP_DEPLETION_FRACTION` (`water.py`) | Tables FAO-56 Table 12 (`maize` `0.30/1.20/0.35`, `rice` `1.05/1.20/0.90`, `cassava` An 1 `0.30/0.80/0.30`, `sorghum` `0.30/1.00/0.55`, `tomato` `0.60/1.15/0.70`) et Table 22 (`0.55`, `0.20`, `0.35`, `0.55`, `0.40`) | Documentés FAO-56 (`t6-scientific-parameters-register.md`) ; `depletion_fraction` surchargeable | Confirmation agronome local (maïs grain vs vert `0.35` vs `0.60`, manioc An 1 vs An 2) |
| Seuils AMC SCS-CN (`water.py`) | `12.5 mm` / `35.5 mm` sur 5 jours | Documentés dans `t6-scientific-parameters-register.md` (`PARAM-WE-04`) | Confirmation hydrologue / agronome (nuance NEH-4 saison dormante vs croissance) |
| `PROVISIONAL_FORECAST_WEIGHTS` et `RainProbResult` (`drought.py`) | `{1: 0.85, 2: 0.775, 3: 0.70, 4: 0.625, 5: 0.55, 6: 0.475, 7: 0.40}` | Drapeaux explicites vérifiés : `experimental=True`, `calibrated=False`, `event_aligned=False`, `forecast_event="max_hourly_gt_0.1mm"`, `markov_event="daily_sum_ge_<min_mm>mm"` | **Porte `DE-6` ouverte :** acquisition d'observations pluviométriques béninoises appariées à un ensemble journalier, évaluation Brier/ECE/log-loss par horizon et approbation climatologue |
| Seuils latitudinaux `7.5° N` / `9.0° N` et fenêtres phénologiques (`location.py`, `season.py`) | `south < 7.5`, `centre [7.5, 9.0[`, `north >= 9.0` ; `S1` Jan-Juil, `S2` Août-Déc | Documentés comme zonage statique distinct de la climatologie observée (`DE-2`) | Relecture agronome / climatologue béninois (`pending`) |

**Conclusion `T9.3` :** conforme sur le plan logiciel et contractuel ; aucune calibration ou validation externe non acquise n'est revendiquée.

## 5. Audit de la simulation isolée (`T9.4` / `T9-L4`)

Vérifications exécutées sur `1106f69` (`tests/unit/weather/test_simulation.py`, `tests/property/weather/test_simulation_properties.py`, `tests/security/weather/test_simulation_and_facade_security.py`, `tests/integration/weather/test_weather_use_cases.py`, couverture `simulation.py` `97 %`) :

- **Isolation d'entrée (`CR-0006` / `DC-WE-04`) :** accessible exclusivement par import explicite de `kadi.weather.simulation.simulated_weather` et `SyntheticWeatherProvider` (absents de `kadi.weather.__all__` et de `Weather.__init__`).
- **Générateur local et reproductibilité :** utilise `numpy.random.default_rng(...)` dérivé par `(seed, kind, location, year)` via `blake2b` sans jamais muter `np.random` global. À `seed=42` identique, `h1.to_dataframe().equals(h2.to_dataframe()) is True` ; lorsque `seed=None`, `SeedSequence()` génère une entropie entière inspectable sur `provider.seed` pour rejeu exact.
- **Zéro réseau, zéro cache persistant, zéro `geo` :** parcours complet de `simulated_weather` réussi avec `socket`, `sqlite3`, `HttpClient`, `CacheStore` et paquets `geo` bloqués (`test_simulated_weather_runs_with_network_cache_and_geo_hard_blocked`).
- **Validité physique et saisonnalité :** propriétés `hypothesis` vérifiant `FR-WE-22` (`temp_min_c <= temp_max_c` dans `[-5.0, 55.0]`, `precip_mm >= 0.0`, `precip_prob_pct` dans `[0.0, 100.0]`, variables Penman bornées) et profils saisonniers distincts `south`/`centre`/`north`.
- **Provenance virale et non-bascule :** `ProvenanceEntry(source="kadi-synthetic-weather", simulated=True, fetched_at_utc=...)` et `simulated=True` propagés à tous les résultats, rapports et exports CSV/JSON (y compris mélange réel + simulé `UC-8 A1`). Sur `Weather(...)` de production en panne réseau, `SourceUnavailableError` est levée sans jamais activer la simulation (`UC-E8-a`).

**Conclusion `T9.4` :** conforme, `0` écart.

## 6. Audit des cas d'utilisation et des exports (`T9.5` / `T9-L5`)

| Cas d'utilisation | Exigences clés vérifiées | Preuves exécutées sur `1106f69` | Périmètre couvert vs différé |
|---|---|---|---|
| `UC-2` | `FR-WE-01`..`04`, `10`, `12`, `14`, `20`..`24`, `30`..`36`, `40`..`44`, `60`..`62`, `70`..`74`, `CC-01`, `02`, `05`, `06` | `tests/integration/weather/test_weather_use_cases.py::test_uc2_end_to_end_nominal_alternatives_and_errors`, `test_uc2_phenology_oracles.py`, `test_uc2_drought_oracles.py` (`17` marqueurs `UC-2`) | Couvert intégralement hors ligne (nominal, `A1`..`A4`, `UC-E2-a`..`e`, oracles GDD et SPI-3 OMM) |
| `UC-3` | `FR-WE-50`..`58`, `FR-X-02`, `CC-01`, `02`, `06` | `tests/integration/weather/test_weather_use_cases.py::test_uc3_end_to_end_water_balance_report_alternatives_and_errors`, `test_uc3_water_oracles.py` (`13` marqueurs `UC-3`) | Couvert intégralement hors ligne (nominal, `A1`..`A4`, `UC-E3-a`..`d`, oracles Hargreaves/Penman/FAO-56 Ch. 8) |
| `UC-5` (contrat météo) | `FR-MA-39`, `FR-WE-66`, `67`, `CC-05` | `tests/integration/weather/test_weather_use_cases.py::test_uc5_weather_satisfies_rain_forecast_protocol_and_market_bridge`, `tests/test_market/test_logistics_weather_api.py` (`2` marqueurs `UC-5`) | Contrat `RainForecast`, invariant `event_aligned=False` et pont transitoire `logistics._rain_prob` vérifiés ; migration complète `logistics.cost` différée à la Phase 5 |
| `UC-6` | `FR-X-01`, `FR-X-05`, `FR-X-06`, `FR-IO-08`, `CC-01`, `05`, `06`, `14` | `tests/unit/weather/test_report.py`, `tests/integration/weather/test_weather_use_cases.py::test_uc6_locality_report_export_reproducibility_and_error_paths` (`3` marqueurs `UC-6`) | Complet pour CSV et JSON via `kadi.io.write` (`QU-1-A`, rejet HTML/PDF/Excel/URL, dégradation partielle `UC-E6-a`/`b`, erreur `UC-E6-c`, reproductibilité bit à bit) ; suivi conseiller terrain post-v2.0.0 ouvert |
| `UC-8` (côté météo) | `FR-WE-73`, `FR-WE-74`, `FR-X-06`, `CC-01`, `05`, `06` | `tests/unit/weather/test_simulation.py`, `tests/security/weather/test_simulation_and_facade_security.py`, `tests/integration/weather/test_weather_use_cases.py::test_uc8_isolated_weather_simulation_determinism_mixing_and_no_fallback` (`3` marqueurs `UC-8`) | Complet côté `kadi.weather` ; partie `Market(..., simulated=True)` (`FR-MA-05`, `FR-MA-63`) différée à la Phase 5 ; consultation formateur `pending` |
| `UC-9` (partiel météo) | `FR-WE-13`, `FR-WE-70`, `CC-07`, `CC-08`, `CC-11`, `CC-15` | `tests/security/weather/` (`13` tests), `tests-no-geo` (`PR #371` / `PR #372`) (`1` marqueur `UC-9`) | Périmètre `kadi.weather` vérifié ; contrôle global release `UC-9` différé après Phase 5 |

**Écart documentaire relevé (`ANOM-T9-03`) :** les exemples de `kadi/weather/README.md` et des pages `docs/{en,fr}/weather/` décrivent encore les anciennes classes v1.2.2 (`WeatherLoader`, `historical()`, `gdd()`, `rain_prob()`), contrairement aux docstrings exécutables v2 (`29` doctests passés). Correction planifiée en PR 2 (`4A`).

## 7. Synthèse qualité logicielle (`T9.7`)

### 7.1 Baseline PR 1 sur `1106f69` (avant retrait legacy en PR 2)

Toutes les vérifications ci-dessous ont été exécutées directement par l'auditeur sur le SHA `1106f696790ec5a8196ceb2dd659d4af04361101` dans `.kadi_venv` (Python `3.14.4`) avant le retrait physique des 4 fichiers legacy.

| Contrôle exécuté sur `1106f69` | Résultat observé par l'auditeur | Statut |
|---|---|---|
| `ruff check` et `ruff format --check` (`12` modules v2 `kadi/weather/` + `5` dossiers `tests/*/weather/`) | `All checks passed!` ; `47 files already formatted` | Vert local |
| `ruff check --select C901 <= 10` (`12` modules v2 `kadi/weather/`) | `All checks passed!` (`0` fonction `> 10`) | Vert local |
| `mypy` (`12` modules v2 en `strict = true` + `mypy kadi`) | `Success: no issues found in 12 source files` ; `Success: no issues found in 54 source files` | Vert local |
| `lint-imports` | `Analyzed 52 files, 138 dependencies. Contracts: 5 kept, 0 broken.` | Vert local |
| Docstrings publiques (contrôle AST sur les `12` modules v2 `kadi/weather/`) | `87/87` (`100 %`, `0` manquante) | Vert local (`interrogate` en PR 2) |
| Doctests (`pytest --doctest-modules` sur les `12` modules v2 `kadi/weather/`) | `29 passed in 2.08s` | Vert local |
| Tests v2 `kadi.weather` par catégorie | `unit`: `324 passed` (`3.60 s`) ; `property`: `21 passed` (`6.91 s`) ; `security`: `13 passed` (`14.62 s`) ; `performance`: `4 passed` (`4.47 s`) ; `integration`: `18 passed` (`5.80 s`) ; total **`380 passed`** | Vert local |
| Suite complète hors ligne (`coverage run --branch -m pytest tests/ -q`) | **`1 507 passed, 1 skipped` (`xlrd`), `6 deselected` (`integration`)** en `63.51 s` | Vert local |
| Couverture combinée lignes + branches (`12` modules v2 `kadi/weather/`) | **`98 %`** (`3 219` stmts, `41` miss, `1 114` branches, `34` partielles ; `location.py` `100 %`, `_benin_boundary.py` `100 %`, `series.py` `99 %`, `growth.py` `99 %`, `water.py` `99 %`, `drought.py` `99 %`, `report.py` `99 %`, `session.py` `99 %`, `providers.py` `98 %`, `season.py` `98 %`, `simulation.py` `97 %`, `__init__.py` `57 %` uniquement dû au `__getattr__` legacy retiré en PR 2) | Vert (`>= 90 %`) |
| Couverture combinée globale `kadi/` | **`91 %`** (`10 587` stmts, `871` miss, `3 722` branches, `312` partielles) | Vert (`>= 85 %`) |
| Environnement vierge temporaire **sans** `--extra geo` (commande exacte de `tests-no-geo` sur `1106f69`) | **`Base install OK: 0 geo packages installed.` ; `375 passed, 10 skipped in 24.81s`** (`0` échec) | Vert local |
| Marqueurs `@pytest.mark.requirement` dans les tests v2 météo | **`50/50` `FR-WE-*`** couverts (`0` exigence orpheline), `74` identifiants marqués au total | Vert local |
| `mkdocs build --strict` (constat baseline avant PR 2) | Échoue déjà en amont sur l'archive Phase 3 `docs/fr/kidas/cleaner.md` (`kadi.kidas.cleaner.Cleaner` introuvable) et signale les dossiers internes sous `docs/` ; `8` directives `mkdocstrings` legacy subsistent dans `docs/{en,fr}/weather/` (`ANOM-T9-03`) | Constat consigné |
| Résolution à sec `mutmut` + `interrogate` (`3B`) | `mutmut==3.10.0` et `interrogate==1.7.0` résolus sans conflit pour Python `3.12` et `3.14` (`24` paquets) | Pré-vérifié (intégration et exécution PR 2) |
| CI GitHub Actions (`Python 3.12`/`3.13`/`3.14`, `tests-no-geo`, `tests-xls`, `quality-gate`, `Gitleaks`, `CodeQL`) | Dernière exécution verte sur PR #371 (`6a83044`, `18/18` checks verts) et PR #372 (`b6ed231`, `15/15` exécutés `success` + `3` ciblés `skipped`) ; validation finale T9.7 attendue sur le SHA candidat de PR 2 | En attente PR 2 |

### 7.2 Vérification finale locale T9.7 sur PR 2 (`refactor/phase4-t9-legacy-retirement`, après retrait legacy)

Toutes les vérifications ci-dessous ont été exécutées localement dans `.kadi_venv` (Python `3.14.4`, `uv.lock` `103` paquets) après suppression physique de `kadi/weather/{data,phenology,hydrology,risk}.py`, retrait du bloc `__getattr__` legacy dans `kadi/weather/__init__.py`, migration des tests v2 et déplacement des 51 tests `kadi._sources.{soilgrids,chirps}` dans `tests/test_sources/`, verrouillage des 4 chemins dans `retired_paths` et correction de `ANOM-T9-01`, `ANOM-T9-03` et `ANOM-T9-05` :

| Contrôle exécuté sur PR 2 | Résultat observé par l'auditeur | Statut |
|---|---|---|
| `uv lock --check` | `Resolved 103 packages in 20ms` (`interrogate==1.7.0`, `mutmut==3.10.0` verrouillés) | Vert local |
| `ruff check` et `ruff format --check` (`12` modules v2 `kadi/weather/`, `scripts/ci_detect_quality_scope.py`, `tests/test_ci_quality_scope.py`, `5` dossiers `tests/*/weather/`, plus cibles `quality.yml` `kadi.core`/`kadi.io`/`kadi.processing`) | `All checks passed!` ; `50 files already formatted` + `16 files already formatted` | Vert local |
| `ruff check --select C901 <= 10` (`12` modules v2 `kadi/weather/`) | `All checks passed!` (`0` fonction `> 10`) | Vert local |
| `mypy` (`kadi/weather` + `scripts/ci_detect_quality_scope.py`, cibles `quality.yml` et `mypy kadi`) | `Success: no issues found in 13 source files` ; `16 source files` ; `50 source files` | Vert local |
| `lint-imports` | `Analyzed 48 files, 120 dependencies. Contracts: 5 kept, 0 broken.` | Vert local |
| `interrogate -v kadi/weather/` (`3B`, seuil `100 %`) | **`TOTAL: 87/87 (100.0 %) PASSED (minimum: 100.0%)`** (`12/12` fichiers à `100 %`) | Vert local |
| `mutmut run` (`3B`, seuil `>= 70 %` sur les 4 modules de formules scientifiques) | **`water.py` : `1 824/2 191` tués (`83,25 %`, `367` survivants)** ; **`season.py` : `782/949` tués (`82,40 %`, `167` survivants)** ; **`drought.py` : `1 256/1 549` tués (`81,08 %`, `293` survivants)** ; **`growth.py` : `284/372` tués (`76,34 %`, `88` survivants)** ; **total : `4 146/5 061` tués (`81,92 %`, `0` timeout, `0` sans test)** | Vert local (`4/4 >= 70 %`) |
| Doctests (`pytest --doctest-modules kadi/weather/ -q`) | `29 passed in 4.83s` | Vert local |
| Tests v2 `kadi.weather` par catégorie | `unit` : `326 passed` (`7.12 s`) ; `property` : `21 passed` (`6.20 s`) ; `security` : `14 passed` (`5.95 s`, inclut vérification `ModuleNotFoundError` / `find_spec is None` sur les 4 modules retirés) ; `performance` : `4 passed` (`1.20 s`) ; `integration` : `18 passed` (`3.05 s`) ; total **`383 passed`** | Vert local |
| Tests connecteurs protégés (`tests/test_sources/`) et détecteur CI (`tests/test_ci_quality_scope.py`) | `tests/test_sources/` : **`51 passed in 0.79s`** ; `tests/test_ci_quality_scope.py` : **`21 passed in 8.15s`** | Vert local |
| Suite complète hors ligne (`coverage run --branch -m pytest tests/ -q`) | **`1 439 passed, 1 skipped` (`xlrd`), `6 deselected` (`integration`)** en `64.75 s` | Vert local |
| Suite `offline-integration` (`tests/integration/io_processing/` + `tests/integration/processing/`, `-m "not network"`) | **`24 passed in 8.62s`** | Vert local |
| Couverture combinée lignes + branches (`12` modules v2 `kadi/weather/`) | **`99 %`** (`3 191` stmts, `26` miss, `1 100` branches, `28` partielles ; `__init__.py` **`100 %`**, `_benin_boundary.py` `100 %`, `location.py` `100 %`, `drought.py` `99 %`, `growth.py` `99 %`, `report.py` `99 %`, `series.py` `99 %`, `session.py` `99 %`, `water.py` `99 %`, `providers.py` `98 %`, `season.py` `98 %`, `simulation.py` `97 %`) | Vert (`>= 90 %`) |
| Couverture combinée globale `kadi/` | **`93 %`** (`9 712` stmts, `601` miss, `3 482` branches, `260` partielles) | Vert (`>= 85 %`) |
| Environnement vierge temporaire **sans** `--extra geo` (commande exacte CI `tests-no-geo`) | **`Base install OK: 0 geo packages installed.` ; `378 passed, 10 skipped in 20.23s`** (`0` échec) | Vert local |
| Packaging wheel (`uv build --wheel`) | `kadipy-2.0.0.dev0-py3-none-any.whl` contient exactement les `12` fichiers v2 `kadi/weather/*.py` et `0` fichier legacy (`data.py`, `phenology.py`, `hydrology.py`, `risk.py` absents) | Vert local |
| CI GitHub Actions sur le SHA candidat de PR `#374` (`d4bb3b60d3ffa3c257904ac18f8028e8fd5b4788`, fusionnée `ed5dd17c5e491478e8000ae4103981851cc38007`) | **`19/19` check runs `success`** (`0` échec, `0` skipped) : `Tests` (run `53003950659` : `Python 3.12`/`3.13`/`3.14`, `tests-no-geo`, `tests-xls`, `offline-integration`, `Tests d'intégration (réseau réel)`), `Quality` (run `53003950805` : `detect-scope`, `ruff-targeted`, `mypy-targeted`, `tests-targeted`, `import-linter`, `quality-gate`, `quality-global-advisory`), `Secrets Scan` (runs `53003950602`/`53003947381`), `CodeQL` (run `53003948318`). Décision formelle T9.9 consignée dans `docs/audit/phase-4/t9-closure-decision.md`. | **Vert CI (`19/19`)** |

## 8. Registre des anomalies détectées (`10-plan-t9-qualite-audit-cloture.md` §11)

Aucun défaut bloquant **P1** ou **P2** n'a été détecté dans `kadi.weather` sur le SHA `1106f69`. Cinq anomalies **P3** (mineures, documentaires ou hors `kadi.weather`) sont enregistrées :

| ID | Sévérité | Fichier / symbole / exigence | SHA observé | Description reproductible et preuve | Impact | Correction proposée et échéance | Décision / responsable |
|---|---|---|---|---|---|---|---|
| `ANOM-T9-01` | `P3` | `docs/changes/CR-0002-dc-we-02-agroclimatic-zoning-transitional.md`, `docs/changes/README.md` (`DC-WE-02`) | `1106f69` | La fiche `CR-0002` et sa ligne dans `docs/changes/README.md` affichent encore `Approved (season T5 en attente)` alors que `Location` (T2 PR #355 `34a5960`) et `season` (T5 PR #362 `f5aa204`) sont implémentés et marqués `implemented` ailleurs. | Incohérence documentaire mineure | Passer `CR-0002` au statut `Implemented` dans les 2 fichiers en PR 2 (`4A`) | **Résolu en PR 2 (`4A`)** |
| `ANOM-T9-02` | `P3` | `kadi/market/__init__.py::Market.climate_risk` (`L692`, hors `kadi.weather`) | `1106f69` | La condition `if severity in ("moderate", "severe"):` teste les anciens libellés v1.2.2 alors que `Weather.drought(method="spi")` v2 (`CR-0005`) retourne les 7 classes McKee (`"moderately_dry"`, `"severely_dry"`, `"extremely_dry"`). | Le message textuel `recommendation` de `Market.climate_risk` n'ajoute pas le suffixe sécheresse sur les libellés v2 (`drought_severity` reste néanmoins exact) | Différé à la Phase 5 lors de la migration de `kadi.market` pour ne pas étendre T9 à `kadi.market` | Ratifié (`1A`), différé Phase 5 |
| `ANOM-T9-03` | `P3` | `kadi/weather/README.md`, `docs/migration.md`, `docs/{en,fr}/weather/*.md` (`ADR-0004`, `ADR-0006`) | `1106f69` | `kadi/weather/README.md` et `docs/{en,fr}/weather/` documentent encore l'API v1.2.2 (`WeatherLoader`, `Phenology`, `Hydrology`, `Risk`) avec `8` directives `::: kadi.weather.{data,phenology,hydrology,risk}.*` ; `docs/migration.md` n'a pas encore de section `kadi.weather`. Par ailleurs, `mkdocs build --strict` échoue en amont sur l'archive Phase 3 `docs/fr/kidas/cleaner.md` (hors Phase 4). | Rupture `mkdocstrings` sur les pages `weather` après retrait des 4 fichiers legacy ; absence du guide de migration météo | En PR 2 (`4A`) : ajouter la section `kadi.weather` à `docs/migration.md`, réécrire `kadi/weather/README.md` en anglais v2, retirer les `8` directives `mkdocstrings` legacy de `docs/{en,fr}/weather/` avec bandeaux d'archive v1.2.2 (sans refonte du site vitrine) | **Résolu côté `kadi.weather` en PR 2 (`4A`)** (refonte MkDocs globale hors Phase 4) |
| `ANOM-T9-04` | `P3` | `scripts/setup_offline_data.py` (`L53-54`) | `1106f69` | Le script hors CI importe `from kadi.config import CONFIG` (symbole déplacé dans `kadi._legacy.config` en Phase 2) et `kadi._sources.chirps` (protégé jusqu'en Phase 5). | Script utilitaire v1.2.2 cassé ; aucun impact sur le package `kadi/` ni sur la CI bloquante | Consigné dans l'inventaire ; traitement différé au retrait coordonné de `kadi._sources` et `kadi._legacy` en Phase 5 | Mainteneur (Phase 5) |
| `ANOM-T9-05` | `P3` | `pyproject.toml`, `uv.lock` (`00-phase-4-kadi-weather-plan.md` §5 T9) | `1106f69` | `mutmut` et `interrogate` ne sont pas encore déclarés dans `[dependency-groups].dev` ni installés dans `.kadi_venv` (`interrogate` est configuré dans `[tool.interrogate]`). | Contrôles `mutmut >= 70 %` et `interrogate 100 %` non exécutés sur `1106f69` (docstrings `87/87` déjà vérifiées par Ruff `D` + AST) | En PR 2 (`3B`) : ajouter `mutmut>=3.10` et `interrogate>=1.7` aux dépendances de développement (`pyproject.toml` + `uv.lock`) et exécuter `interrogate` (`100 %`) + `mutmut` (`>= 70 %`) sur `water`, `drought`, `season` et `growth` | **Résolu en PR 2 (`3B`)** (`interrogate` `100 %`, `mutmut` `76,34 %` à `83,25 %`) |
