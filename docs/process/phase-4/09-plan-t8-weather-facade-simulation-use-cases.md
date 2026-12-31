# T8 - Façade `Weather`, fiche de localité, simulation isolée et cas d'utilisation UC-2 / UC-3 / UC-6 / UC-8

## 1. Informations générales

| Élément | Valeur |
|---|---|
| Projet | KadiPy v2.0.0 |
| Phase | Phase 4 - Weather |
| Lot | T8 |
| Intitulé | Façade `Weather`, fiche de localité, simulation isolée et cas d'utilisation |
| Branche cible | `refactor/v2.0.0` |
| Branches de travail | `docs/phase4-t8-cr-0006-dc-we-04-simulation` (PR #370 `4b7a2e0`, fusionnée), `feat/phase4-t8-facade-simulation` (PR #371 `055b7b1`, tête revue `6a83044`, fusionnée), `docs/phase4-t8-closure-sync` (clôture) |
| Lots précédents | T0 à T7 fusionnés et clôturés dans `refactor/v2.0.0` (PR #369 `267e2a5`) |
| Dépendance préalable | `CR-0006` (`DC-WE-04`) approuvée, appliquée et fusionnée via PR #370 (`4b7a2e081f9c850a39c659d47cf03097d2c0d8a4`) avant démarrage de `feat/phase4-t8-facade-simulation` |
| Statut actuel | Clôturé (`2026-12-31`) : PR normative #370 (`4b7a2e0`) et PR code/tests #371 (`055b7b1`, tête revue `6a83044`, `17/17` contrôles CI bloquants verts + job réseau non bloquant terminé avec succès, `18/18` checks verts) fusionnées dans `refactor/v2.0.0` ; synchronisation de clôture sur `docs/phase4-t8-closure-sync` |
| Périmètre | Façade publique `kadi.weather.session` (`Weather`), fiche de localité `kadi.weather.report` (`LocalityReport`, `locality_report`, `export_locality_report`, `UC-6` / `QU-1-A`), simulation isolée `kadi.weather.simulation` (`simulated_weather`, `SyntheticWeatherProvider` hors `__all__`, `UC-8` / `QU-4-B`), adaptation minimale des ponts legacy `kadi.market` (`4A`), et cas d'utilisation `UC-2`, `UC-3`, `UC-5` (`RainForecast`), `UC-6` et `UC-8` |

## 2. Objectif

Intégrer les fonctionnalités météorologiques de KadiPy derrière une façade `Weather` cohérente, stable et documentée, en s'appuyant sur les composants développés et validés pendant les lots T2 à T7.

Le lot doit également :

- finaliser et exposer la surface v2 pure de la façade `Weather` (`kadi/weather/session.py`), sans aucun shim de compatibilité v1.x (`ADR-0004`) et sans aucun import legacy (`5A`) ;
- livrer la fiche de localité `kadi/weather/report.py` (`LocalityReport`, `locality_report`, `export_locality_report` en CSV et JSON uniquement via `kadi.io.write`, `UC-6` / `QU-1-A`) ;
- isoler explicitement les mécanismes de simulation météorologique dans `kadi/weather/simulation.py` (`simulated_weather`, `SyntheticWeatherProvider` strictement hors de `kadi.weather.__all__`, `CR-0006` / `DC-WE-04` / `QU-4-B`) ;
- préserver l'ensemble des contrats publics approuvés, la conformité structurelle `RainForecast` (`FR-MA-39`, `event_aligned=False` sur la façade) et la compatibilité des ponts transitoires `kadi.market` (`4A`) ;
- garantir l'absence d'effets de bord, d'I/O et d'accès réseau implicites (`CC-07`, `FR-WE-70`) ainsi que la réutilisation en mémoire de l'historique par session (`FR-WE-72`) ;
- fournir une couverture de tests traçable entre exigences, cas d'utilisation (`UC-2`, `UC-3`, `UC-5` contrat `RainForecast`, `UC-6`, `UC-8`), implémentation et preuves CI.

T8 ne constitue pas une refonte des algorithmes scientifiques déjà validés en T2 à T7 ni le retrait physique des anciens fichiers legacy (`data.py`, `phenology.py`, `hydrology.py`, `risk.py`), qui reste différé à T9 (`5A`).

## 3. Conditions préalables obligatoires

### 3.1. Gouvernance de `DC-WE-04` (`CR-0006`)

Aucun développement de code T8 (`feat/phase4-t8-facade-simulation`) ne doit commencer avant la satisfaction et la fusion de toutes les conditions suivantes :

- [x] `DC-WE-04` formellement ouverte (`CR-0006`, `docs/changes/CR-0006-dc-we-04-isolated-weather-simulation.md`).
- [x] Motif et périmètre de la décision documentés (`FR-WE-73`, `UC-2` A3, `UC-8`, `QU-4-B`).
- [x] Impacts sur les contrats existants identifiés (absence de paramètre `simulated` sur `Weather(...)`, isolation dans `kadi.weather.simulation`, `3` exports `kadi.weather.report`, `58 -> 61` symboles triés dans `kadi.weather.__all__`, adaptation minimale des ponts `kadi.market`).
- [x] Options techniques examinées (`QU-4-A` écartée vs `QU-4-B` retenue ; arbitrages `1A` à `5A`).
- [x] Décision approuvée par le mainteneur (`@delsDin`, `2026-12-31`, arbitrages `1A`, `2A`, `3A`, `4A`, `5A`).
- [x] Décision appliquée dans les documents normatifs (`EXIGENCE.md` `SHA-256 ff0564f9...`, `USE-CASE.md` `SHA-256 91754e21...`, `weather-contracts.md`, `decision-register.md`, `t1-decisions-and-contracts-review.md`, `00-phase-4-kadi-weather-plan.md`, `09-plan-t8-weather-facade-simulation-use-cases.md`).
- [x] Exigences et matrices de traçabilité mises à jour (`traceability-matrix.csv`, `weather-requirements-tests-matrix.csv` avec `t0_status` préservé intact).
- [x] Traçabilité entre `DC-WE-04`, `CR-0006` et T8 vérifiée (`docs/changes/README.md`).
- [x] PR normative `docs/phase4-t8-cr-0006-dc-we-04-simulation` fusionnée dans `refactor/v2.0.0` avant création de `feat/phase4-t8-facade-simulation` (PR #370 `4b7a2e081f9c850a39c659d47cf03097d2c0d8a4`).

**Règle :** une décision discutée ou proposée ne constitue pas une décision approuvée. La fusion de la PR normative `CR-0006` dans `refactor/v2.0.0` reste le verrou d'entrée strict avant tout code T8 (`1A`).

### 3.2. Vérification des lots précédents

- [x] T0 et T1 : audit initial, décisions scientifiques et contrats publics fusionnés (`7aed7d1`, `38acd47`, `c75576b`, `ab50bf8`).
- [x] T2 : localisation et initialisation `Weather` sans I/O vérifiées (PR #354 `e201b04`, PR #355 `34a5960`, PR #356 `9cdaba7`, CI `17/17` verte).
- [x] T3 : fournisseur Open-Meteo et séries journalières disponibles (PR #357 `3606709`, PR #358 `9a12bc4`, PR #359 `50dd014`, CI `17/17` verte).
- [x] T4 : intégration CHIRPS v3.0 (extra `geo`) et SoilGrids (hors `geo`) disponible selon `ADR-0010` (PR #360 `b4433b6`, PR #361 `be847c3`, CI bloquante `17/17` verte dont `tests-no-geo`).
- [x] T5 : saison (`season.py`) et croissance (`growth.py`) disponibles (PR #362 `f5aa204`, PR #363 `347ada1`, CI bloquante `17/17` verte).
- [x] T6 : hydrologie et bilan hydrique FAO-56 Ch. 8 (`water.py` + `Weather.water_balance`/`water_balance_report`) disponibles (PR #365 `bea7670`, PR #364 `bb25898`, PR #366 `6cc2c36`, CI bloquante `17/17` verte).
- [x] T7 : sécheresse, SPI OMM 7 classes McKee, Markov, Hurst et risque pluviométrique `RainProbResult` (`drought.py`) disponibles (PR #367 `02fad73`, PR #368 `ce27741`, tête revue `61947d9`, CI `18/18` verte dont `17/17` bloquants).
- [x] PR et documents de clôture des lots T0 à T7 synchronisés dans `refactor/v2.0.0` (PR #369 `267e2a5`).
- [x] Réserves scientifiques et techniques (`G4`/`DE-3`, `QU-5`, `SPEC-006`, `D7`, calibration `DE-6`, validations externes `pending`) toujours explicitement identifiées.

## 4. Principes d'architecture et arbitrages approuvés (`1A`-`5A`)

### 4.1. Façade `Weather` et répartition des modules T8

La façade `kadi.weather.session.Weather` fournit un point d'accès cohérent aux fonctionnalités météorologiques, sans reproduire leur logique métier.

Principes :

- délégation stricte vers les modules spécialisés v2 ;
- validation des paramètres au niveau contractuellement prévu (`kadi.errors.ValidationError`) ;
- séparation nette entre orchestration, calcul scientifique, rapport et simulation ;
- absence totale d'accès réseau, de lecture/écriture disque et d'initialisation `CacheStore` à l'import (`CC-07`) et à la construction (`FR-WE-70`) ;
- réutilisation en mémoire des séries historiques chargées par session (`FR-WE-72`) et du sol détecté, sans écrasement croisé entre appels ;
- gestion explicite des erreurs (`kadi.errors`) sans repli silencieux (`CC-01`) ;
- absence totale d'imports legacy dans `kadi/weather/session.py` (`5A`) et absence de dépendance circulaire avec `kadi.market`.

Modules spécialisés de `kadi.weather` sollicités ou livrés en T8 :

- `kadi.weather.location` (`Location`, zones et régimes)
- `kadi.weather.providers` (`OpenMeteoProvider`, `ChirpsProvider`, `SoilGridsProvider`, `fetch_merged_history`)
- `kadi.weather.series` (`WeatherSeries`, validation et fusion)
- `kadi.weather.season` (`onset`, `cessation`, `OnsetResult`, `CessationResult`)
- `kadi.weather.growth` (`growing_degree_days`, `GDDResult`, `CROP_PARAMS`)
- `kadi.weather.water` (`et0_hargreaves`, `et0_penman_monteith`, `runoff`, `water_balance`, `water_balance_report`, `SOIL_PARAMS`, `CROP_KC`, `CROP_DEPLETION_FRACTION`)
- `kadi.weather.drought` (`spi`, `drought_severity`, `markov_transitions`, `hurst_exponent`, `rain_probability`, `DroughtResult`, `RainProbResult`)
- `kadi.weather.report` (**livrable T8**, `UC-6` / `QU-1-A`) : `LocalityReport`, `locality_report`, `export_locality_report` (CSV et JSON uniquement via `kadi.io.write`) -> **`3` nouveaux exports ajoutés à `kadi.weather.__all__`** (`58 -> 61` symboles triés, arbitrage `3A`)
- `kadi.weather.simulation` (**livrable T8**, `UC-8` / `QU-4-B`, `CR-0006`) : `simulated_weather`, `SyntheticWeatherProvider` -> **strictement hors de `kadi.weather.__all__`** (arbitrage `3A`)

Arbitrages transitoires approuvés pour T8 :

- **`3A` (nomenclature et surface publique) :** `kadi/weather/session.py` (`Weather`), `kadi/weather/report.py` (`LocalityReport`, `locality_report`, `export_locality_report` exportés dans `kadi.weather.__all__`), `kadi/weather/simulation.py` (`simulated_weather`, `SyntheticWeatherProvider` hors `__all__`), tous sous `mypy --strict` et `C901 <= 10`.
- **`4A` (zéro shim v1 sur `Weather` et pont transitoire minimal `kadi.market`) :** aucun shim v1.x n'est conservé ou réintroduit dans `Weather` (`ADR-0004`). Les deux ponts consommateurs legacy `kadi/market/logistics.py::_rain_prob` et `kadi/market/__init__.py::assess_climate_risk` sont adaptés de façon minimale pour consommer nativement `RainForecast.rain_probability(days=...) -> RainProbabilityResult.tomorrow` et `Weather.drought(method="spi", window_months=3) -> DroughtResult.spi.severity` (tout en préservant le repli `dict` pour les mocks Phase 5 encore en place), et les tests legacy impactés (`tests/test_market/test_logistics_weather_api.py`, `tests/test_market/test_market_integration.py`, `tests/weather/test_session.py`, `tests/weather/test_chirps.py`, `tests/integrations/test_weather_integration.py`) sont mis à jour en conséquence.
- **`5A` (retrait progressif legacy) :** 100 % des imports legacy (`kadi.weather.data`, `phenology`, `hydrology`, `risk`, `kadi.exceptions`, `kadi._legacy`) sont retirés de `kadi/weather/session.py` dès T8. La suppression physique de `kadi/weather/{data,phenology,hydrology,risk}.py`, du `__getattr__` de `kadi/weather/__init__.py` et des suites historiques `tests/weather/` est différée au lot de clôture T9.

La façade ne doit pas devenir un second moteur de calcul.

### 4.2. Préservation des contrats existants

Les décisions déjà approuvées restent strictement applicables :

- surface v2 unique sur `Weather` (`ADR-0004`) : `location`, `forecast`, `history`, `onset`, `cessation`, `growing_degree_days`, `drought`, `rain_probability`, `water_balance`, `water_balance_report`, `locality_report` (aucun alias v1.x `historical`, `gdd`, `rain_prob`, `loader`, `WeatherSession`) ;
- conserver `WeatherSeries`, `CropGrowthParams`, `onset()`, `cessation()`, `min_mm` et les noms/signatures figés dans `docs/specifications/contracts/weather-contracts.md` ;
- respecter l'invariant façade `Weather.rain_probability(...)` (`DE-6-A`) : validation exclusive des 4 paramètres exposés `(days, min_mm, forecast_weights, source)` par `ValidationError`, retour systématique `RainProbResult` avec `event_aligned=False`, `experimental=True`, `calibrated=False`, et conformité structurelle `isinstance(weather, RainForecast)` (`FR-MA-39`) ;
- préserver les copies défensives des DataFrames (`.to_dataframe()`, aucun attribut public `.data` ou `.daily`) ;
- retourner des dataclasses nommées, immuables (`frozen=True, slots=True`) et typées (`FR-WE-74`) ;
- ne pas introduire de stockage mutable partagé ni de sérialisation `pickle`.

Toute évolution d'un contrat doit être justifiée et approuvée avant son implémentation.

### 4.3. Simulation isolée (`CR-0006` / `DC-WE-04`)

Conformément à `CR-0006` (`DC-WE-04`, `QU-4-B`) et `weather-contracts.md` §13, la simulation est strictement séparée des fournisseurs météorologiques réels :

- **Point d'entrée unique isolé :** `kadi.weather.simulation.simulated_weather(lat, lon, name=None, *, seed: int | None = None, clock: Callable[[], datetime] | None = None) -> Weather` appuyé sur `SyntheticWeatherProvider` (implémentant `WeatherProvider`, `ForecastProvider` et `SoilProvider`) ;
- **Absence de paramètre `simulated` sur `Weather(...)` :** le constructeur de production n'expose aucun drapeau de simulation ;
- **Isolation de l'API publique :** `simulated_weather` et `SyntheticWeatherProvider` restent **strictement hors de `kadi.weather.__all__`** ;
- **Zéro réseau et zéro cache persistant :** aucune instanciation ni appel de `kadi._http.HttpClient` ou `kadi.cache.CacheStore` ;
- **Déterminisme local :** générateur local `numpy.random.default_rng(...)` (sans jamais muter l'état global `np.random`), reproductibilité bit à bit à `(seed, lat, lon, dates)` identiques pour tout `seed` entier, ou entropie fraîche `SeedSequence()` exposée sur `provider.seed` lorsque `seed is None` ;
- **Validité physique et saisonnalité :** respect strict des bornes `FR-WE-22` (`temp_min_c <= temp_max_c` dans `[-5.0, 55.0]`, `precip_mm >= 0.0`, `precip_prob_pct` dans `[0.0, 100.0]`, variables Penman optionnelles bornées) et saisonnalité par zone (`south` bimodal, `centre` transitionnel, `north` unimodal) ;
- **Provenance canonique et propagation virale (`CC-05`, `CC-06`) :** `ProvenanceEntry(source="kadi-synthetic-weather", simulated=True, fetched_at_utc=...)` et `simulated=True` propagés sur tous les résultats, fiches de localité et exports CSV/JSON, y compris lors de tout mélange réel + simulé ;
- **Zéro bascule implicite (`CC-01`) :** une erreur réseau ou cache sur un `Weather(...)` de production lève `SourceUnavailableError` sans jamais basculer vers `SyntheticWeatherProvider` ;
- **Limites scientifiques explicites :** la documentation indique que les séries synthétiques sont réservées à la formation, aux démonstrations et aux tests hors ligne, jamais aux décisions agronomiques/financières réelles ni comme preuves scientifiques.

## 5. Découpage du travail

### T8.0 - Préparation et ouverture normative (`CR-0006` / `DC-WE-04`)

Objectif : établir les conditions permettant de commencer le code T8.

- [x] Examiner les décisions, contrats et réserves de Phase 4.
- [x] Ouvrir `DC-WE-04` via `CR-0006`.
- [x] Documenter les alternatives techniques (`QU-4-A` vs `QU-4-B`, arbitrages `1A`-`5A`).
- [x] Faire approuver la décision et les arbitrages par le mainteneur (`2026-12-31`).
- [x] Appliquer la décision aux documents normatifs (`EXIGENCE.md`, `USE-CASE.md`, `weather-contracts.md`, `decision-register.md`, `t1-decisions-and-contracts-review.md`, plans Phase 4).
- [x] Identifier les exigences impactées (`FR-WE-70`..`74`, `FR-X-01`, `FR-X-05`, `FR-X-06`, `FR-MA-39`, `CC-01`, `CC-05`, `CC-06`, `CC-07`, `CC-14`).
- [x] Identifier les fichiers et modules concernés (`session.py`, `report.py`, `simulation.py`, `__init__.py`, `pyproject.toml`, ponts legacy `market`).
- [x] Synchroniser la matrice de traçabilité et le présent plan T8.
- [x] Fusionner la PR normative `docs/phase4-t8-cr-0006-dc-we-04-simulation` dans `refactor/v2.0.0` (PR #370 `4b7a2e0`).

Livrable : `CR-0006` (`DC-WE-04`) approuvée, appliquée et fusionnée.

Critère de sortie : PR normative fusionnée dans `refactor/v2.0.0` ; aucune ambiguïté normative ne bloque le démarrage de `feat/phase4-t8-facade-simulation`.

### T8.1 - Conception détaillée de la façade `Weather`, de `report.py` et de `simulation.py`

Objectif : vérifier l'alignement exact des signatures, délégations, validations et caches de session avec `weather-contracts.md`.

Travaux :

- [x] Vérifier toutes les signatures et types de retour de `Weather` (`weather-contracts.md` §2.2), `LocalityReport` / `locality_report` / `export_locality_report` (§11.1) et `simulated_weather` / `SyntheticWeatherProvider` (§13).
- [x] Définir la politique de cache session en mémoire (`FR-WE-72`) pour l'historique `(source, start, end, include_penman_vars)` et le sol détecté, avec isolation stricte contre toute mutation par l'appelant.
- [x] Vérifier les règles d'importation (`import-linter`), l'absence de dépendance circulaire avec `kadi.market` et le passage en `mypy --strict` de `kadi.weather.{session,report,simulation}`.
- [x] Valider le contrat exact des ponts transitoires `kadi/market/logistics.py::_rain_prob` et `kadi/market/__init__.py::assess_climate_risk` (`4A`, durcis par `_select_matching_kwargs` dans `6a83044`).

Critères de sortie :

- toutes les méthodes publiques disposent d'un contrat conforme à `weather-contracts.md` ;
- aucune responsabilité scientifique n'est dupliquée dans `session.py`.

### T8.2 - Intégration de la façade `Weather` (`kadi/weather/session.py`)

Objectif : finaliser la façade v2 pure sans aucun import legacy (`5A`) ni shim v1 (`4A`).

Travaux :

- [x] Implémenter et connecter l'ensemble des méthodes approuvées : `location`, `forecast`, `history`, `onset`, `cessation`, `growing_degree_days`, `drought`, `rain_probability`, `water_balance`, `water_balance_report`, `locality_report`.
- [x] Supprimer 100 % des imports legacy dans `kadi/weather/session.py`.
- [x] Appliquer la validation stricte des paramètres et préserver les exceptions `kadi.errors` sans repli silencieux.
- [x] Garantir l'invariant `event_aligned=False` sur `Weather.rain_probability(...)` et la conformité structurelle `isinstance(weather, RainForecast)`.
- [x] Garantir l'absence d'I/O et d'appels réseau à l'import et à l'initialisation (`CC-07`, `FR-WE-70`) ainsi que la réutilisation de l'historique par session (`FR-WE-72`).
- [x] Adapter de façon minimale les ponts legacy `kadi/market/logistics.py::_rain_prob` et `kadi/market/__init__.py::assess_climate_risk` (`4A`, durcis par inspection de signature `_select_matching_kwargs` dans `6a83044`).
- [x] Activer `mypy --strict` sur `kadi.weather.session`, `kadi.weather.report` et `kadi.weather.simulation` dans `pyproject.toml`.

Tests :

- tests unitaires des méthodes, délégations, caches session, validations et erreurs (`tests/unit/weather/test_weather_facade.py`) ;
- tests de conformité `RainForecast` avec faux consommateur Market (sans importer `kadi.market`) ;
- tests de sécurité (zéro I/O à l'import et au constructeur, zéro import legacy dans `session.py`, zéro `geo`) ;
- tests d'API publique (`61` symboles triés dans `kadi.weather.__all__`) et doctests.

Critère de sortie : `Weather` fonctionne en API v2 pure, sans dupliquer les modules spécialisés et sans dépendre d'aucun module legacy.

### T8.3 - Simulation météorologique isolée (`kadi/weather/simulation.py`)

Objectif : implémenter la simulation isolée conformément à `CR-0006` (`DC-WE-04`, `QU-4-B`).

Travaux :

- [x] Implémenter `SyntheticWeatherProvider` (satisfaisant `WeatherProvider`, `ForecastProvider`, `SoilProvider`) et `simulated_weather(lat, lon, name=None, *, seed=None, clock=None) -> Weather`.
- [x] Garantir zéro appel `HttpClient`, zéro `CacheStore`, `default_rng` local sans mutation globale, reproductibilité bit à bit à `seed` entier et exposition de `provider.seed` lorsque `seed is None`.
- [x] Garantir le respect des bornes physiques `FR-WE-22`, de la saisonnalité par zone (`south`/`centre`/`north`) et des variables Penman optionnelles.
- [x] Propager `ProvenanceEntry(source="kadi-synthetic-weather", simulated=True, fetched_at_utc=...)` et `simulated=True` sur toutes les méthodes et exports, y compris en cas de mélange réel + simulé (`CC-05`).
- [x] Vérifier l'absence de `simulated_weather` et `SyntheticWeatherProvider` dans `kadi.weather.__all__` et l'absence de paramètre `simulated` sur `Weather(...)`.
- [x] Documenter les limites d'utilisation des données synthétiques dans les docstrings en anglais (`ADR-0006`).

Tests :

- tests unitaires de génération, saisonnalité par zone, validation de paramètres, déterminisme (`seed` entier vs `None`) et provenance ;
- tests basés sur les propriétés (`hypothesis`) sur les bornes physiques `FR-WE-22` et la reproductibilité ;
- tests de sécurité et d'isolation (zéro réseau, zéro cache, zéro pollution de `kadi.weather.__all__`, non-bascule implicite sur `Weather(...)` en échec).

Critère de sortie : la simulation répond à `CR-0006` (`DC-WE-04`) et `UC-8` sans contaminer l'API publique ni les chemins réels.

### T8.4 - Intégration et vérification du cas d'utilisation UC-2

Objectif : vérifier le scénario `UC-2` de bout en bout via `Weather` sur le jeu de référence gelé Abomey 1991-2020.

Travaux :

- [x] Vérifier le scénario nominal (`Weather` -> `Location` ADM0 + zone/régime -> `onset` -> `cessation` -> `growing_degree_days("maize", ...)` -> `drought(method="spi", window_months=3)` -> objets nommés immuables `FR-WE-74`).
- [x] Vérifier les scénarios alternatifs (`A1` bimodal/transitionnel, `A2` série sèche retournant `None`, `A3` simulation isolée `simulated_weather`, `A4` réutilisation en mémoire de l'historique `FR-WE-72` avec compteur fournisseur `== 1`).
- [x] Vérifier les cas d'erreur (`UC-E2-a` hors Bénin `ValidationError`, `UC-E2-b` fournisseur indisponible `SourceUnavailableError`, `UC-E2-c` historique SPI insuffisant `DataError`, `UC-E2-d` culture inconnue `ValidationError`, `UC-E2-e` températures manquantes `DataError`).

Critère de sortie : `UC-2` est couvert de bout en bout par des tests d'intégration hors ligne exécutables et déterministes.

### T8.5 - Intégration et vérification du cas d'utilisation UC-3

Objectif : vérifier le scénario `UC-3` de bout en bout via `Weather` sur les jeux de référence gelés.

Travaux :

- [x] Vérifier le scénario nominal (`w.water_balance(crop="maize", soil="loamy")`, FAO-56 Ch. 8 `RAW`/`Ks`/`ETa`/`unmet_etc`/`DP`, conservation massique exacte).
- [x] Vérifier les scénarios alternatifs (`A1` Penman-Monteith, `A2` `w.water_balance_report(...)` multi-cultures `FR-X-02`, `A3` `SoilParameters` explicite sans appel SoilGrids, `A4` `depletion_fraction` explicite, réutilisation de l'historique `FR-WE-72`).
- [x] Vérifier les cas d'erreur (`UC-E3-a` sol inconnu, `UC-E3-b` culture inconnue, `UC-E3-c` humidité hors `[0 ; 100] %`, `UC-E3-d` données manquantes ou `NaN` -> `DataError` atomique avec dates ISO).

Critère de sortie : `UC-3` est couvert de bout en bout par des tests d'intégration hors ligne exécutables et déterministes.

### T8.6 - Implémentation et vérification du cas d'utilisation UC-6 (`kadi/weather/report.py`)

Objectif : livrer la fiche de localité (`QU-1-A`) et vérifier `UC-6` de bout en bout.

Travaux :

- [x] Implémenter `LocalityReport`, `locality_report` et `export_locality_report` dans `kadi/weather/report.py`, et connecter `Weather.locality_report(...)`.
- [x] Exporter ces `3` symboles dans `kadi.weather.__all__` (`58 -> 61` symboles triés, arbitrage `3A`).
- [x] Implémenter l'export CSV et JSON uniquement via `kadi.io.write` (`QU-1-A`, rejet des formats non supportés par `ValidationError`), incluant `simulated` et `input_provenance` (`FR-X-05`, `CC-05`, `CC-06`), ainsi que `to_dict()` et `to_dataframe()` avec copies défensives.
- [x] Implémenter la sémantique de dégradation partielle explicite (`UC-E6-a` prévision indisponible, `UC-E6-b` historique insuffisant pour SPI -> indicateur `None` + cause enregistrée dans `unavailable_indicators`, zéro valeur de repli `CC-01`).
- [x] Vérifier la reproductibilité (`A2`, `CC-14`, `FR-X-06` : sorties JSON et CSV identiques à horloge contrôlée ou hors horodatage `generated_at_utc`) et les erreurs d'export (`UC-E6-c`).

Critère de sortie : `UC-6` et `kadi.weather.report` sont implémentés et couverts de bout en bout par des tests unitaires, sécurité et d'intégration hors ligne.

### T8.7 - Intégration et vérification du cas d'utilisation UC-8 (côté météo)

Objectif : vérifier le scénario `UC-8` côté météo via `kadi.weather.simulation.simulated_weather` (`CR-0006` / `DC-WE-04`).

Travaux :

- [x] Vérifier le scénario nominal (`simulated_weather(lat, lon, name, seed=...)` exécutant `history`, `forecast`, `onset`, `cessation`, `growing_degree_days`, `drought`, `rain_probability`, `water_balance`, `water_balance_report`, `locality_report` et `export_locality_report` hors réseau et hors cache).
- [x] Vérifier le déterminisme bit à bit à `seed` entier identique et la propagation virale `simulated=True` + provenance `kadi-synthetic-weather` (`A1` mélange réel + simulé -> `simulated=True`, `CC-05`).
- [x] Vérifier `UC-E8-a` : sur `Weather(...)` de production sans réseau/cache, `SourceUnavailableError` est levée sans jamais activer la simulation (`CC-01`).
- [x] Rappeler explicitement que la partie `Market(..., simulated=True)` de `UC-8` (`FR-MA-05`, `FR-MA-63`) relève de la Phase 5.

Critère de sortie : la partie météo de `UC-8` est couverte de bout en bout par des tests exécutables, isolés du réseau et du cache.

### T8.8 - Intégration transversale et non-régression

Objectif : vérifier la cohérence globale, les frontières d'architecture et la non-régression.

- [x] Vérifier les interactions entre toutes les méthodes de `Weather`, la réutilisation d'historique (`FR-WE-72`) et l'isolation contre les mutations d'appelant.
- [x] Vérifier la non-régression complète des lots T2 à T7, de `kadi.io`, de `kadi.processing`, du socle et de `kadi.market` (ponts `4A` et suites existantes).
- [x] Vérifier les suites historiques adaptées (`tests/test_market/test_logistics_weather_api.py`, `tests/test_market/test_market_integration.py`, `tests/weather/test_session.py`, `tests/weather/test_chirps.py`, `tests/integrations/test_weather_integration.py`).
- [x] Vérifier `import-linter`, l'absence d'I/O à l'import/constructeur et l'exécution dans un environnement sans extra `geo` (`tests-no-geo`).

Critère de sortie : tous les contrôles statiques, unitaires, propriétés, sécurité, intégration hors ligne, doctests et `tests-no-geo` passent sans régression.

### T8.9 - Documentation et clôture T8

Objectif : rendre l'intégration vérifiable et maintenir la traçabilité documentaire exacte.

- [x] Vérifier les docstrings Google en anglais (`ADR-0006`) et doctests exécutables sur `session.py`, `report.py` et `simulation.py`.
- [x] Documenter les limites scientifiques de la simulation dans `simulation.py` et le rapport T8.
- [x] Produire le rapport de validation `docs/audit/phase-4/t8-facade-simulation-validation.md`.
- [x] Après fusion de la PR code T8 (PR #371 `055b7b1`), synchroniser les matrices de traçabilité (`traceability-matrix.csv`, `weather-requirements-tests-matrix.csv` en préservant `t0_status`), `CR-0006` (`Implemented`), `00-phase-4-kadi-weather-plan.md` et le présent plan T8 dans la PR de clôture `docs/phase4-t8-closure-sync`.

Critère de sortie : les documents reflètent exactement le comportement implémenté, le SHA revu et les preuves CI réelles.

## 6. Matrice de couverture des cas d'utilisation

| Cas | Contrat source | Opérations et modules concernés | Tests requis | Statut |
|---|---|---|---|---|
| `UC-2` | `USE-CASE.md` (`UC-2`), `EXIGENCE.md` (`FR-WE-01`..`03`, `10`, `12`, `14`, `20`..`24`, `30`..`36`, `40`..`42`, `60`..`62`, `70`..`74`, `CC-01`, `02`, `05`, `06`), `weather-contracts.md` §§2-10 | `Weather` (`location`, `history`, `onset`, `cessation`, `growing_degree_days`, `drought`), `season`, `growth`, `drought` | Nominal sur jeu gelé Abomey 30 ans, `A1` bimodal/transitionnel, `A2` `None`, `A3` simulation isolée, `A4` réutilisation historique `FR-WE-72`, erreurs `UC-E2-a` à `UC-E2-e` | Vérifié CI T8 (PR #371 `055b7b1`, `18/18` CI verte sur `6a83044`) |
| `UC-3` | `USE-CASE.md` (`UC-3`), `EXIGENCE.md` (`FR-WE-50`..`58`, `FR-X-02`, `CC-01`, `02`, `06`), `weather-contracts.md` §10 | `Weather.water_balance`, `Weather.water_balance_report`, `kadi.weather.water` | Nominal FAO-56 Ch. 8 sur Abomey gelé, `A1` Penman-Monteith, `A2` rapport multi-cultures, `A3` `SoilParameters`, `A4` `depletion_fraction`, erreurs `UC-E3-a` à `UC-E3-d` | Vérifié CI T8 (PR #371 `055b7b1`, `18/18` CI verte sur `6a83044`) |
| `UC-5` (contrat météo) | `USE-CASE.md` (`UC-5` préconditions), `EXIGENCE.md` (`FR-MA-39`, `FR-WE-66`, `67`, `CC-05`), `weather-contracts.md` §12 | `Weather.rain_probability` conforme `kadi._types.RainForecast`, `RainProbResult`, pont `kadi/market/logistics.py::_rain_prob` (`4A`) | Conformité structurelle `isinstance(w, RainForecast)`, `event_aligned=False`, faux consommateur Market sans import `kadi.market`, non-régression pont `logistics` | Vérifié CI T8 côté météo et pont transitoire (PR #371 `055b7b1`, `18/18` CI verte sur `6a83044` ; `logistics.cost` Phase 5) |
| `UC-6` | `USE-CASE.md` (`UC-6`), `EXIGENCE.md` (`FR-X-01`, `FR-X-05`, `FR-X-06`, `FR-WE-10`, `11`, `30`, `34`, `40`, `60`, `66`, `FR-IO-08`, `CC-01`, `05`, `06`, `14`), `weather-contracts.md` §11.1 (`QU-1-A`) | `Weather.locality_report`, `kadi.weather.report` (`LocalityReport`, `locality_report`, `export_locality_report`), `kadi.io.write` | Nominal complet, export CSV/JSON (`simulated`, `input_provenance`), `A1` JSON sans perte, `A2` reproductibilité, erreurs `UC-E6-a` (prévision absente), `UC-E6-b` (historique court), `UC-E6-c` (chemin invalide) | Vérifié CI T8 (PR #371 `055b7b1`, `18/18` CI verte sur `6a83044`) |
| `UC-8` (côté météo) | `USE-CASE.md` (`UC-8`, `CR-0006`), `EXIGENCE.md` (`FR-WE-73`, `FR-WE-74`, `FR-X-06`, `CC-01`, `05`, `06`), `weather-contracts.md` §13 (`QU-4-B`) | `kadi.weather.simulation` (`simulated_weather`, `SyntheticWeatherProvider` hors `__all__`) + `Weather` + `report` | Nominal complet hors réseau/cache, reproductibilité `seed` bit à bit, `A1` mélange réel + simulé (`simulated=True`), `UC-E8-a` zéro bascule implicite sur `Weather(...)` ; `Market(..., simulated=True)` différé Phase 5 | Vérifié CI T8 côté météo (PR #370 `4b7a2e0` + PR #371 `055b7b1`, `18/18` CI verte sur `6a83044` ; `Market` Phase 5) |

Pour chaque cas d'utilisation, la traçabilité relie le scénario fonctionnel, les exigences (`@pytest.mark.requirement(...)`), les méthodes de la façade, les modules spécialisés, les données d'entrée, les résultats attendus, les tests exécutés et les preuves CI sur le SHA exact. Aucun scénario n'est déclaré couvert sur la seule base de tests unitaires isolés.

## 7. Organisation des tests

Respecter l'organisation v2 existante dans le dépôt sans supprimer prématurément les suites historiques (retrait différé à T9 selon `5A`) :

```text
tests/
├── unit/
│   └── weather/
│       ├── test_weather_facade.py   # façade Weather : délégations, validations, cache session FR-WE-72, RainForecast (nom distinct de tests/weather/test_session.py)
│       ├── test_report.py           # LocalityReport, locality_report, export_locality_report (CSV/JSON, dégradation partielle)
│       └── test_simulation.py       # simulated_weather, SyntheticWeatherProvider, déterminisme, provenance, hors __all__
├── property/
│   └── weather/
│       └── test_simulation_properties.py  # bornes physiques FR-WE-22, saisonnalité et reproductibilité Hypothesis
├── security/
│   └── weather/
│       └── test_simulation_and_facade_security.py  # 0 réseau, 0 cache, 0 I/O constructeur, 0 import legacy dans session.py, 0 geo
├── integration/
│   └── weather/
│       └── test_weather_use_cases.py  # scénarios bout en bout UC-2, UC-3, UC-5 (RainForecast), UC-6, UC-8 hors ligne
├── weather/                         # tests historiques conservés jusqu'à T9 (adaptations ciblées 4A uniquement)
└── test_market/                     # tests historiques market (adaptations ciblées 4A sur les mocks Weather)
```

Règles :

- conserver les tests historiques pertinents jusqu'à T9 (`5A`) ;
- ne supprimer aucun test sans analyse de couverture et justification ;
- isoler strictement les tests réseau réels (non bloquants) des tests hors ligne bloquants ;
- ne jamais utiliser les données simulées comme oracles scientifiques ;
- éviter toute fixture globale mutable et toute mutation de `np.random` global ;
- marquer les tests avec `@pytest.mark.requirement(...)` pour maintenir la correspondance exigences/tests.

## 8. Exigences de qualité

### Code

- [x] Respect strict de PEP 8 et formatage `ruff format --check`.
- [x] `ruff check` sans erreur et complexité cyclomatique `C901 <= 10` sur chaque fonction/méthode de `session.py`, `report.py` et `simulation.py`.
- [x] `mypy --strict` sans erreur sur `kadi/weather/session.py`, `kadi/weather/report.py` et `kadi/weather/simulation.py` (déplacés dans le bloc `strict = true` de `pyproject.toml`).
- [x] `pytest` et doctests (`pytest --doctest-modules`) réussis.
- [x] Respect des contrats d'importation (`import-linter`, `5/5` contrats maintenus).
- [x] Absence de dépendances circulaires (`kadi.weather` n'importe jamais `kadi.market`).
- [x] Absence de `pickle`, d'I/O cachée et de fallback silencieux (`CC-01`, `CC-07`, `FR-WE-70`).
- [x] Conformité stricte `ADR-0006` : code, identifiants, commentaires, docstrings (style Google), messages d'erreur et documentation technique en anglais (documents de gouvernance, d'audit et de spécification interne en français).
- [x] Absence de tout import legacy dans `kadi/weather/session.py` (`5A`) et absence de tout shim v1.x sur `Weather` (`4A`, `ADR-0004`).

### Tests

- [x] Tests unitaires de la façade (`session.py`), de la fiche de localité (`report.py`) et de la simulation isolée (`simulation.py`).
- [x] Tests basés sur les propriétés (`hypothesis`) sur la simulation (`FR-WE-22`, déterminisme).
- [x] Tests de sécurité (zéro réseau, zéro cache, zéro I/O à l'import/constructeur, zéro fuite dans `__all__`, zéro import legacy).
- [x] Tests d'intégration de bout en bout des cas d'utilisation `UC-2`, `UC-3`, `UC-5` (`RainForecast`), `UC-6` et `UC-8` (côté météo).
- [x] Tests de non-régression complets (`tests/` et ponts `4A` dans `kadi.market`).
- [x] Vérification de l'installation minimale sans extra `geo` (`tests-no-geo`).

### CI

Exécuter et archiver les preuves des contrôles bloquants sur le SHA exact de la PR :

- Tests sur Python 3.12, 3.13 et 3.14 ;
- `tests-no-geo` (sans extra `geo`) ;
- `quality-gate` (`ruff`, `mypy`, `import-linter`, couverture) ;
- `Gitleaks` et `CodeQL` ;
- job réseau réel (`Tests d'intégration (réseau réel)`) suivi séparément sans jamais être confondu avec les contrôles bloquants hors ligne.

## 9. Livrables attendus

| Référence | Livrable |
|---|---|
| L8-01 | `CR-0006` (`DC-WE-04`) approuvée, appliquée et fusionnée (`docs/changes/CR-0006-dc-we-04-isolated-weather-simulation.md`) |
| L8-02 | Plan T8 aligné (`ADR-0006`, `kadi.weather.report`, T0-T7 clôturés, arbitrages `1A`-`5A`) |
| L8-03 | Implémentation v2 pure de la façade `Weather` (`kadi/weather/session.py`) + ponts transitoires `kadi.market` (`4A`) |
| L8-04 | Implémentation de la fiche de localité (`kadi/weather/report.py`, `3` exports ajoutés à `kadi.weather.__all__`, `58 -> 61`) |
| L8-05 | Implémentation de la simulation isolée (`kadi/weather/simulation.py`, hors `kadi.weather.__all__`) |
| L8-06 | Tests d'intégration bout en bout `UC-2`, `UC-3`, `UC-5` (`RainForecast`), `UC-6` et `UC-8` (côté météo) |
| L8-07 | Tests unitaires, propriétés (`hypothesis`), sécurité, doctests, non-régression et vérification sans extra `geo` |
| L8-08 | Rapport de validation T8 (`docs/audit/phase-4/t8-facade-simulation-validation.md`) |
| L8-09 | Synchronisation documentaire et traçabilité post-fusion (PR de clôture T8) |

## 10. Critères de clôture

T8 peut être clôturé uniquement lorsque :

- [x] `CR-0006` (`DC-WE-04`) est approuvée et appliquée dans les documents normatifs (`2026-12-31`).
- [x] La PR normative `CR-0006` est fusionnée dans `refactor/v2.0.0` (PR #370 `4b7a2e0`).
- [x] La façade `Weather` respecte les contrats approuvés (`ADR-0004`, zéro import legacy, `FR-WE-70`..`74`, `RainForecast`, `event_aligned=False`).
- [x] `kadi.weather.report` (`LocalityReport`, `locality_report`, `export_locality_report` CSV/JSON `QU-1-A`) est livré et porte `kadi.weather.__all__` à `61` symboles triés.
- [x] La simulation isolée (`kadi.weather.simulation`) respecte `CR-0006` (`DC-WE-04`) et ses symboles restent strictement hors de `kadi.weather.__all__`.
- [x] Les cas d'utilisation `UC-2`, `UC-3`, `UC-5` (contrat `RainForecast`), `UC-6` et `UC-8` (côté météo) sont vérifiés de bout en bout.
- [x] Les tests de non-régression, doctests, contrôles qualité (`ruff`, `C901 <= 10`, `mypy --strict`, `import-linter`) et `tests-no-geo` sont tous réussis.
- [x] Les preuves CI sur le SHA exact (`6a83044`, fusion PR #371 `055b7b1`, `18/18` checks verts dont `17/17` bloquants) et le rapport `docs/audit/phase-4/t8-facade-simulation-validation.md` sont archivés.
- [x] La matrice de traçabilité et les documents Phase 4 sont synchronisés post-fusion tout en conservant `t0_status` intact et les réserves non résolues ouvertes (`docs/phase4-t8-closure-sync`).

Aucune réserve scientifique ou décision non résolue ne doit être clôturée implicitement par T8.

## 11. Réserves à maintenir

Les points suivants restent indépendants de la réussite technique de T8 :

- `DE-6` : calibration empirique des prévisions (`calibrated=False`, `experimental=True`, `event_aligned=False` sur `Weather.rain_probability`) tant que les validations climatologiques requises ne sont pas obtenues ;
- `G4 / DE-3` : nomenclature officielle des cultures, unités et références locales ;
- `QU-5` : gouvernance des tables de référence ;
- `SPEC-006` : points encore ouverts sur `CC-01`, `CC-02`, `FR-DA-30`, `FR-MA-07` ;
- `D7` et `UC-8` côté marché (`Market(..., simulated=True)`, `FR-MA-05`, `FR-MA-63`) : Phase 5 ;
- validations externes en attente (`pending`) par agronome, climatologue, pédologue/hydrologue, formateur (sur `QU-4`) et conseiller terrain (sur `QU-1` post-v2.0.0) ;
- `CR-0006` (`DC-WE-04`) : implémentée et fusionnée en T8 (PR #370 `4b7a2e0` + PR #371 `055b7b1`, tête revue `6a83044`, `18/18` checks CI verts) ; la consultation formateur externe (`QU-4`) et la coordination côté `kadi.market` (`FR-MA-05`, `FR-MA-63`) restent ouvertes.

Le statut global de `kadi.weather` dans `docs/audit/quality/module-migration-registry.json` reste conservé à `not_started` jusqu'au lot de clôture et d'audit final T9.

## 12. Règles de conduite du lot

1. Le mainteneur approuve chaque création ou modification structurante et tous les noms publics proposés.
2. Les documents Markdown approuvés du dépôt constituent la référence normative.
3. Aucun contrat ne doit être modifié implicitement pour faciliter l'implémentation.
4. Aucun test ne doit être supprimé pour obtenir artificiellement une CI verte.
5. Les fonctionnalités de simulation ne doivent jamais être utilisées pour masquer l'absence de données réelles (`CC-01`).
6. Les résultats simulés ne constituent pas une validation scientifique.
7. Les modifications restent strictement limitées au périmètre T8 (et aux ponts minimaux `4A` approuvés).
8. Tout code, commentaire, docstring, message d'erreur et documentation technique est rédigé en anglais (`ADR-0006`).
9. Chaque PR est revue sur un SHA précis, avec preuves CI réelles et sans commit direct sur `refactor/v2.0.0`.
10. Les décisions, tests, preuves CI et réserves restent traçables.

## 13. Séquence d'exécution

```text
T8.0  PR normative CR-0006 / DC-WE-04 (docs/phase4-t8-cr-0006-dc-we-04-simulation) -> fusion dans refactor/v2.0.0
  |
  v
T8.1  Vérification fine contrats Weather / report / simulation / ponts market (4A)
  |
  v
T8.2  Façade Weather v2 pure (session.py, 0 import legacy) + ponts market (4A)
  |
  +------> T8.3  Simulation isolée (simulation.py, hors __all__)
  |
  +------> T8.6  Fiche de localité (report.py, +3 exports -> 61)
  |
  v
T8.4 / T8.5 / T8.6 / T8.7  Vérification bout en bout UC-2, UC-3, UC-5 (RainForecast), UC-6, UC-8
  |
  v
T8.8  Intégration transversale, sécurité, propriétés, doctests, tests-no-geo et non-régression
  |
  v
T8.9  Rapport de validation T8 + PR de clôture et synchronisation post-fusion
```

## 14. Définition de terminé

T8 est terminé lorsque la PR normative `CR-0006` (`DC-WE-04`) est fusionnée, que la façade `Weather` expose l'API v2 pure sans dépendance legacy, que `kadi.weather.report` livre la fiche de localité CSV/JSON (`61` symboles triés dans `kadi.weather.__all__`), que `kadi.weather.simulation` demeure strictement isolée hors `__all__`, que `UC-2`, `UC-3`, `UC-5` (`RainForecast`), `UC-6` et `UC-8` (côté météo) sont vérifiés par des tests traçables sur la CI bloquante (incluant `tests-no-geo`), et que le rapport de validation et la synchronisation documentaire permettent une revue indépendante.

**Aucun démarrage de la branche code `feat/phase4-t8-facade-simulation` avant la fusion de la PR normative `CR-0006` (`DC-WE-04`) dans `refactor/v2.0.0`.**
