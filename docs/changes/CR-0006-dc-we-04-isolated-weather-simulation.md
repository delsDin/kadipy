# CR-0006 (`DC-WE-04`) - Isoler la simulation météorologique dans `kadi.weather.simulation` sans paramètre `simulated` sur `Weather(...)` (`FR-WE-73`, `UC-2`, `UC-8`)

- **Statut :** Implemented *(normatif appliqué et fusionné dans `EXIGENCE.md`, `USE-CASE.md`, `weather-contracts.md`, `decision-register.md`, `t1-decisions-and-contracts-review.md`, `00-phase-4-kadi-weather-plan.md`, `09-plan-t8-weather-facade-simulation-use-cases.md` et les matrices de traçabilité via PR #370 `4b7a2e081f9c850a39c659d47cf03097d2c0d8a4` ; implémentation code T8, durcissement post-revue et tests fusionnés via PR #371 `055b7b1a69078a00e84c06961308a7788acdfd2a`, tête revue `6a83044228c0f500b5336e9389cca9f6985216dd`, `18/18` contrôles CI verts dont `17/17` bloquants)*
- **Date de création :** 2026-12-31
- **Auteur :** Mainteneur (`@delsDin`) avec assistance agent de développement
- **Décideur :** Mainteneur (`@delsDin`)
- **Type de changement :** Exigence / API publique / Sûreté d'utilisation
- **Références liées :** `DC-WE-04`, `QU-4-B`, `FR-WE-70`, `FR-WE-71`, `FR-WE-72`, `FR-WE-73`, `FR-WE-74`, `FR-X-01`, `FR-X-05`, `FR-X-06`, `FR-MA-39`, `CC-01`, `CC-05`, `CC-06`, `CC-07`, `UC-2`, `UC-3`, `UC-6`, `UC-8`, `ADR-0004`, `ADR-0006`, `ADR-0010`, PR #352 (`c75576b`), PR #353 (`ab50bf8`), PR #368 (`ce27741`), PR #369 (`267e2a5`)

## 1. Besoin et justification

### Faits vérifiés dans le dépôt

1. Dans `docs/specifications/EXIGENCE.md` (§5.8, `FR-WE-73`, SHA-256 `2478dae892f6880dcb3f588dea9d0abbe39bfd4161d3a370779f0a31f90058c5`) et `docs/specifications/USE-CASE.md` (`UC-2` A3 et `UC-8`, SHA-256 `28a2a5d582dd90a32dd8269f972777f219b63d632db70f34fdb1a6cda63195e3`), la rédaction initiale prévoyait `Weather(lat, lon, name, simulated=True)`.
2. Lors de l'arbitrage T1 (`QU-4-B`, `2026-12-27`, PR #352/#353, `docs/audit/phase-4/t1-decisions-and-contracts-review.md` §7 et `docs/specifications/contracts/weather-contracts.md` §§3.2 et 13), exposer un booléen `simulated=True` directement sur le constructeur de production `Weather(...)` a été identifié comme un risque d'activation accidentelle hors formation/démonstration et de confusion entre parcours décisionnels réels et données synthétiques.
3. Tous les lots préalables **T0 à T7** sont désormais fusionnés et clôturés sur `refactor/v2.0.0` (`267e2a5`, PR #369). Le plan T8 (`docs/process/phase-4/09-plan-t8-weather-facade-simulation-use-cases.md` §§1, 3.1, 14) et `weather-contracts.md` (§19.1) bloquent strictement tout démarrage du code T8 tant que `DC-WE-04` n'est pas formellement ouverte, approuvée et appliquée dans les documents normatifs.
4. Le `2026-12-31`, le mainteneur (`@delsDin`) a formellement approuvé les arbitrages complets d'entrée T8 (`1A`, `2A`, `3A`, `4A`, `5A`), incluant l'ouverture et l'application préalable de `CR-0006` (`DC-WE-04`), l'alignement du plan T8 sur `ADR-0006` (code, commentaires, docstrings, messages d'erreur et documentation technique en anglais) et l'inclusion explicite de `kadi.weather.report` (`UC-6` / `QU-1-A`).

## 2. Comportement actuel vs comportement approuvé

- **Comportement antérieur (`EXIGENCE.md` `FR-WE-73` et `USE-CASE.md` `UC-2` A3 / `UC-8` avant `CR-0006`) :**
  - `Weather(lat, lon, name, simulated=True)` devait activer la simulation depuis le constructeur de production.
  - Aucun mode simulation météo n'était implémenté dans la v1.2.2 ni dans la façade transitoire `kadi/weather/session.py`.
- **Comportement approuvé (`CR-0006` / `DC-WE-04`, `QU-4-B`, arbitrages `1A`, `2A`, `3A`, `4A`, `5A`) :**
  - **Absence stricte de paramètre `simulated` sur `Weather(...)` :** le constructeur de production `kadi.weather.Weather(lat, lon, name=None, *, settings=None, cache=None, http_client=None, history_provider=None, forecast_provider=None, soil_provider=None, clock=None)` n'expose aucun argument `simulated`.
  - **Module dédié et isolation de la surface publique :** le mode simulation est isolé dans `kadi.weather.simulation` via la fabrique `simulated_weather(lat, lon, name=None, *, seed: int | None = None, clock: Callable[[], datetime] | None = None) -> Weather` et le fournisseur `SyntheticWeatherProvider` (implémentant `WeatherProvider`, `ForecastProvider` et `SoilProvider`). Les symboles `simulated_weather` et `SyntheticWeatherProvider` restent **strictement hors de `kadi.weather.__all__`** (`QU-4-B`).
  - **Garanties de sûreté non négociables :**
    1. **Zéro réseau et zéro cache persistant :** `SyntheticWeatherProvider` n'instancie ni n'appelle jamais `kadi._http.HttpClient` ni `kadi.cache.CacheStore`.
    2. **Déterminisme local :** utilise un générateur local `numpy.random.default_rng(...)` (sans jamais muter l'état global `np.random`). Une graine entière `seed` garantit une reproductibilité bit à bit pour les mêmes `(seed, lat, lon, dates)` ; lorsque `seed is None`, une entropie fraîche `numpy.random.SeedSequence()` est créée et sa graine résolue est exposée sur `provider.seed` pour inspection et rejeu.
    3. **Validité physique et saisonnalité cohérente :** les séries générées respectent `FR-WE-22` (`temp_min_c <= temp_max_c` dans `[-5.0, 55.0]`, `precip_mm >= 0.0`, `precip_prob_pct` dans `[0.0, 100.0]`, variables Penman optionnelles physiquement bornées) et reflètent la saisonnalité par zone (`south` bimodal, `centre` transitionnel, `north` unimodal).
    4. **Provenance canonique et propagation virale (`CC-05`, `CC-06`) :** chaque charge utile générée porte `ProvenanceEntry(source="kadi-synthetic-weather", simulated=True, fetched_at_utc=...)` ; tous les résultats, fiches de localité et exports CSV/JSON portent `simulated=True` ; toute combinaison d'une entrée réelle et d'une entrée simulée force `simulated=True`.
    5. **Zéro bascule automatique (`CC-01`) :** une instance de production `Weather(...)` en échec réseau ou sans cache lève `SourceUnavailableError` et ne bascule jamais vers `SyntheticWeatherProvider`.
    6. **Limites explicites :** la documentation rappelle que les séries synthétiques sont destinées uniquement à la formation, aux démonstrations et aux tests hors ligne, et ne constituent jamais une preuve scientifique ni une base de décision agronomique ou financière réelle.
  - **Périmètre T8 associé (`2A`, `3A`, `4A`, `5A`) :**
    - `kadi/weather/session.py` (`Weather`, `mypy --strict`, `C901 <= 10`, API v2 pure conforme `ADR-0004` et `RainForecast`, avec invariant `event_aligned=False` sur `Weather.rain_probability(...)`).
    - `kadi/weather/report.py` (`mypy --strict`, `C901 <= 10`) : `LocalityReport`, `locality_report`, `export_locality_report` (CSV/JSON uniquement via `kadi.io.write`, `QU-1-A`) -> **`3` nouveaux exports dans `kadi.weather.__all__`** (`58 -> 61` symboles triés).
    - `kadi/weather/simulation.py` (`mypy --strict`, `C901 <= 10`) : `simulated_weather`, `SyntheticWeatherProvider` -> **hors de `kadi.weather.__all__`**.
    - Pont transitoire minimal dans `kadi/market/logistics.py::_rain_prob` et `kadi/market/__init__.py::assess_climate_risk` (`4A`) pour consommer nativement `Weather` v2 / `RainForecast` sans introduire aucun shim v1.x dans `Weather` ; conservation des 4 anciens fichiers `kadi/weather/{data,phenology,hydrology,risk}.py` jusqu'au retrait coordonné en T9 (`5A`).
    - La partie `Market(..., simulated=True)` de `UC-8` (`FR-MA-05`, `FR-MA-63`) reste inchangée jusqu'à la Phase 5.

## 3. Périmètre exact et fichiers concernés

- **Documents normatifs, contrats, plans et traçabilité mis à jour dans cette PR normative (`1A`, `2A`) :**
  - `docs/changes/CR-0006-dc-we-04-isolated-weather-simulation.md`
  - `docs/changes/README.md`
  - `docs/specifications/EXIGENCE.md` (§5.8 `FR-WE-73`)
  - `docs/specifications/USE-CASE.md` (`UC-2` A3 et `UC-8`)
  - `docs/specifications/contracts/weather-contracts.md` (en-tête, note de gouvernance, §19.1)
  - `docs/audit/specifications/decision-register.md` (en-tête et ligne `QU-4`)
  - `docs/audit/phase-4/t1-decisions-and-contracts-review.md` (§7 et §9)
  - `docs/process/phase-4/00-phase-4-kadi-weather-plan.md` (en-tête, §3.1, §5 T8)
  - `docs/process/phase-4/09-plan-t8-weather-facade-simulation-use-cases.md` (aligné `ADR-0006`, `kadi.weather.report`, T0-T7 clôturés, arbitrages `1A`-`5A`)
  - `docs/audit/specifications/traceability-matrix.csv` (`FR-WE-73`)
  - `docs/audit/phase-4/weather-requirements-tests-matrix.csv` (`FR-WE-73`, `t0_status` préservé strictement intact)
- **Implémentation cible (lot T8 sur branche `feat/phase4-t8-facade-simulation` après fusion de cette PR normative) :**
  - `kadi/weather/session.py`, `kadi/weather/report.py`, `kadi/weather/simulation.py`, `kadi/weather/__init__.py`, `pyproject.toml`
  - Pont transitoire minimal : `kadi/market/logistics.py`, `kadi/market/__init__.py` (`4A`)
  - Tests unitaires, propriétés, sécurité, intégration/système (`UC-2`, `UC-3`, `UC-5` `RainForecast`, `UC-6`, `UC-8`) et adaptation des tests historiques impactés
  - `docs/audit/phase-4/t8-facade-simulation-validation.md`

### Empreintes SHA-256 des documents normatifs

| Document | SHA-256 avant `CR-0006` (`267e2a5`) | SHA-256 après `CR-0006` |
|---|---|---|
| `docs/specifications/EXIGENCE.md` | `2478dae892f6880dcb3f588dea9d0abbe39bfd4161d3a370779f0a31f90058c5` | `ff0564f9c1da4cf9ee7e997528040abdd466ab17fcc12e84abd3e45deb94060d` |
| `docs/specifications/USE-CASE.md` | `28a2a5d582dd90a32dd8269f972777f219b63d632db70f34fdb1a6cda63195e3` | `91754e2131eb188ff8d6a3b9a8752d086041b45d0c17373216c96a7fe63c2632` |

*(Le compte rendu historique de Phase 0 `docs/audit/specifications/specification-approval.md` du `2026-12-13`, `kadi/errors.py`, `kadi/_types.py`, `docs/audit/quality/module-migration-registry.json` et tous les artefacts gelés de `tests/reference/` restent strictement intacts.)*

## 4. Analyse d'impact

| Domaine | Impact évalué | Mesure prévue |
|---|---|---|
| API publique et signatures | `Weather(...)` n'expose pas `simulated` ; `kadi.weather.simulation.simulated_weather` et `SyntheticWeatherProvider` restent hors de `kadi.weather.__all__` ; `kadi.weather.report` ajoute `3` exports (`LocalityReport`, `locality_report`, `export_locality_report`, `58 -> 61` symboles) | Vérifié par tests d'API publique, doctests et `mypy --strict` en T8 |
| Sûreté opérationnelle | Élimination du risque d'activation accidentelle de données synthétiques en production ; séparation matérielle des parcours réels et de formation/démo | Tests d'isolation réseau (`0` `HttpClient`), zéro `CacheStore`, propagation virale `simulated=True` et non-bascule après `SourceUnavailableError` |
| Données de référence et oracles (`tests/reference/`) | Aucun fichier gelé modifié ; les résultats simulés ne sont jamais utilisés comme oracles scientifiques | Tests UC-2/UC-3 sur jeux gelés distincts des tests UC-8 simulés |
| Dépendances (`pyproject.toml`, `uv.lock`) | Aucune nouvelle dépendance (`numpy`, `pandas`, `kadi.io` déjà en base ; zéro dépendance `geo`) | Vérifié en CI dans `tests-no-geo` |
| Documentation et traçabilité | Mise à jour synchronisée d'`EXIGENCE.md`, `USE-CASE.md`, `weather-contracts.md`, `decision-register.md`, `t1-decisions-and-contracts-review.md`, plans Phase 4 et matrices CSV | Appliquée dans cette PR normative dédiée avant démarrage du code T8 |

## 5. Risques et alternatives examinées

- **Alternatives écartées :**
  - *Exposer `Weather(..., simulated=True)` directement sur le constructeur de production (`QU-4-A`) :* écartée car accroît le risque d'activation involontaire dans un script opérationnel ou un notebook conseiller.
  - *Exporter `simulated_weather` dans `kadi.weather.__all__` :* écartée conformément à `QU-4-B` afin d'imposer un import explicite depuis `kadi.weather.simulation`.
- **Risques identifiés et atténuation :**
  - *Divergence temporaire avec `Market(..., simulated=True)` en Phase 5 (`UC-8`, `FR-MA-05`, `FR-MA-63`) :* documentée explicitement dans `USE-CASE.md` et `decision-register.md` ; l'alignement côté `kadi.market` sera arbitré au démarrage de la Phase 5.
  - *Consultation formateur externe :* maintenue explicitement au statut `pending` ; aucune validation externe non obtenue n'est déclarée réalisée.

## 6. Plan de vérification avant intégration

- [x] `git diff --check`
- [x] `uv lock --check` (aucune dépendance modifiée)
- [x] `UV_PROJECT_ENVIRONMENT=.kadi_venv uv run --locked --no-sync lint-imports`
- [x] Empreintes SHA-256 vérifiées sur `EXIGENCE.md` et `USE-CASE.md`
- [x] Intégrité CSV (`traceability-matrix.csv`, `weather-requirements-tests-matrix.csv`, `t0_status` préservé intact)
- [x] Mise à jour des documents normatifs, des contrats, du plan T8 et des matrices de traçabilité
- [x] `ruff check`, `ruff format --check`, `C901 <= 10`, `mypy --strict` (`session.py`, `report.py`, `simulation.py`), `pytest` (unitaires, propriétés, sécurité, intégration/système `UC-2`/`UC-3`/`UC-5`/`UC-6`/`UC-8`, doctests) et `tests-no-geo` (vérifiés localement et en CI sur PR #371 `055b7b1`, tête revue `6a83044`, `17/17` contrôles CI bloquants verts sur Python `3.12`/`3.13`/`3.14` + job réseau non bloquant terminé avec succès séparément, `18/18` checks verts)

## 7. Décision du mainteneur

- **Décision :** Approuvé
- **Date :** 2026-12-31
- **Conditions ou commentaires :** Arbitrages approuvés par le mainteneur (`@delsDin`) : `1A` (PR normative dédiée préalable `CR-0006` / `DC-WE-04` avant tout code T8), `2A` (alignement de `09-plan-t8-weather-facade-simulation-use-cases.md` sur `ADR-0006` anglais pour code/commentaires/docstrings, ajout explicite de `kadi.weather.report` et clôture T0-T7), `3A` (périmètre et noms publics validés : `Weather` v2 dans `session.py`, `LocalityReport`/`locality_report`/`export_locality_report` dans `report.py` portant `kadi.weather.__all__` à `61` symboles, `simulated_weather`/`SyntheticWeatherProvider` dans `simulation.py` hors `__all__`), `4A` (zéro shim v1 dans `Weather` et adaptation minimale des ponts legacy `kadi/market/logistics.py::_rain_prob` et `kadi/market/__init__.py::assess_climate_risk` + tests associés), `5A` (coupure de 100 % des imports legacy dans `session.py` dès T8 et retrait physique des 4 fichiers legacy `data.py`/`phenology.py`/`hydrology.py`/`risk.py` différé à T9). Les réserves antérieures (`G4`/`DE-3`, `QU-5`, `SPEC-006`, `D7`, calibration `DE-6`), les consultations externes (`pending`) et le statut `not_started` de `kadi.weather` dans le registre restent inchangés.
- **PR / Commit d'implémentation :** Application normative fusionnée via PR #370 (`4b7a2e081f9c850a39c659d47cf03097d2c0d8a4`, branche `docs/phase4-t8-cr-0006-dc-we-04-simulation`) ; implémentation code T8, durcissement post-revue et tests fusionnés via PR #371 (`055b7b1a69078a00e84c06961308a7788acdfd2a`, tête revue `6a83044228c0f500b5336e9389cca9f6985216dd`, branche `feat/phase4-t8-facade-simulation`, `18/18` contrôles CI verts dont `17/17` bloquants).
