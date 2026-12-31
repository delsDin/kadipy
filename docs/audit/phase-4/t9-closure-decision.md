# Décision formelle de clôture T9.9 - Phase 4 `kadi.weather` (`T9-L9`)

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 (`delsDin/kadipy`) |
| Phase / Lot | Phase 4 - Agroclimatologie et météo (`kadi.weather`), lot final T9 (`T9.8` / `T9.9`, PR 3) |
| Branche cible | `refactor/v2.0.0` |
| SHA audité et validé en CI (`refactor/v2.0.0`) | `ed5dd17c5e491478e8000ae4103981851cc38007` (fusion PR `#374` le `2026-12-31T17:03:31Z`, SHA revu en CI : `d4bb3b60d3ffa3c257904ac18f8028e8fd5b4788`) |
| Chaîne de traçabilité T9 | PR `#372` (`1106f696790ec5a8196ceb2dd659d4af04361101`, entrée T9) -> PR `#373` (`da4b204afbb8181bde1b6186f23d90aeccd8a61a`, audit T9.0-T9.6) -> PR `#374` (`ed5dd17c5e491478e8000ae4103981851cc38007`, retrait legacy T9.6 + outillage/vérifications T9.7) -> PR 3 (`docs/phase4-t9-closure-decision`) |
| Date de décision | `2026-12-31` |
| Décideur | Mainteneur humain (`delsDin`) |
| Décision prononcée (`T9.9`) | **Option B - Clôture technique avec réserves** |
| Statut final du module dans le registre | `kadi.weather` promu de `not_started` à **`quality_validated`** (avec réserves scientifiques et transverses explicitement documentées) |

## 1. Décision formelle (`T9.9`)

Conformément aux critères définis dans `docs/process/phase-4/10-plan-t9-qualite-audit-cloture.md` (§7 T9.9 et §14) et aux preuves consignées dans `docs/audit/phase-4/t9-weather-audit-report.md` et `docs/audit/phase-4/t9-legacy-retirement-audit.md`, le mainteneur prononce pour la Phase 4 (`kadi.weather`) la décision suivante :

> **Option B : Clôture technique avec réserves.**

### Justification du choix d'Option B

- **Pourquoi Option C (Clôture refusée) ne s'applique pas :** aucun défaut P1 ni P2 ne subsiste dans `kadi.weather` ; les `50/50` exigences `FR-WE-*` disposent de preuves automatisées et vérifiées en CI ; les 4 anciens modules `kadi/weather/{data,phenology,hydrology,risk}.py` et le shim `__getattr__` ont été physiquement retirés et verrouillés dans `retired_paths` sans toucher aux composants Phase 5 protégés ; les `19/19` contrôles CI GitHub Actions sont au vert sur le SHA candidat ; la simulation reste isolée dans `kadi.weather.simulation` sans bascule silencieuse possible.
- **Pourquoi Option A (Clôture complète sans réserve) n'est pas retenue :** plusieurs validations scientifiques, calibrages empiriques (`DE-6`) et consultations d'experts métiers externes (agronome / pédologue / hydrologue INRAB, climatologue, géomaticien, conseiller terrain, formateur) ne sont pas encore réalisés, et les portes transverses `G4/DE-3`, `QU-5`, `SPEC-006`, `D7` (Phase 5) et `UC-9` (release globale) restent explicitement ouvertes.

Conformément aux règles de gouvernance du projet, cette clôture technique **ne revendique aucune calibration scientifique, ni validation agronomique, pédologique, climatologique ou terrain non acquise**.

## 2. Synthèse des preuves de validation sur `ed5dd17`

### 2.1 Chaîne complète des livrables Phase 4 (`T0` à `T9`)

| Lot | Périmètre livré | PR / SHA sur `refactor/v2.0.0` | Décisions / CR associées |
|---|---|---|---|
| `T0` | Audit initial, inventaire API, cartographie dépendances, matrice initiale (`t0_status` figé) | `7aed7d1`, `38acd47` | Baseline `v1.2.2` intacte |
| `T1` | Revue des décisions, `ADR-0010` (`D6-C` extra `geo`) et `weather-contracts.md` | `c75576b`, `ab50bf8` | `ADR-0010`, `D6`, `DE-1`, `DE-2`, `DE-6`, `QU-1`, `QU-4` |
| `T2` | `Location`, polygone ADM0 UN SALB `_benin_boundary.py`, zéro I/O construction | PR `#354` (`e201b04`), PR `#355` (`34a5960`), PR `#356` (`9cdaba7`) | `CR-0001` (`DC-WE-01`), `CR-0002` (`DC-WE-02`) |
| `T3` | `OpenMeteoProvider`, `WeatherSeries`, politique de lacunes `NaN` | PR `#357` (`3606709`), PR `#358` (`9a12bc4`), PR `#359` (`50dd014`) | `CR-0003` (`DC-WE-05`) |
| `T4` | `ChirpsProvider` v3.0 (`extra="geo"`), `SoilGridsProvider` (base), `fetch_merged_history` | PR `#360` (`b4433b6`), PR `#361` (`be847c3`) | `ADR-0010`, `tests-no-geo` |
| `T5` | `season.py` (Sivakumar, Walter-Anyadike cumulatif, cessation) et `growth.py` (GDD) | PR `#362` (`f5aa204`), PR `#363` (`347ada1`) | `CR-0002` (`DC-WE-02`), `t5-scientific-parameters-register.md` |
| `T6` | `water.py` (ET0 Hargreaves/Penman FAO-56, SCS-CN AMC I/II/III, bilan FAO-56 Ch. 8) | PR `#365` (`bea7670`), PR `#364` (`bb25898`), PR `#366` (`6cc2c36`) | `CR-0004` (`DC-WE-06`), `t6-scientific-parameters-register.md` |
| `T7` | `drought.py` (SPI OMM `WMO-No. 1090`, 7 classes McKee, Markov, Hurst, `rain_probability`) | PR `#367` (`02fad73`), PR `#368` (`ce27741`), PR `#369` (`267e2a5`) | `CR-0005` (`DC-WE-03`), `DE-6-A` |
| `T8` | Façade `Weather` v2 pure, `report.py` (`LocalityReport` CSV/JSON), `simulation.py`, ponts `kadi.market` | PR `#370` (`4b7a2e0`), PR `#371` (`055b7b1`), PR `#372` (`1106f69`) | `CR-0006` (`DC-WE-04`), `QU-1-A`, `QU-4-B` |
| `T9` | Audit complet (`T9.0`-`T9.6`), retrait physique legacy + `mutmut`/`interrogate` (`T9.7`), clôture (`T9.8`-`T9.9`) | PR `#373` (`da4b204`), PR `#374` (`ed5dd17`), PR 3 (`docs/phase4-t9-closure-decision`) | `ADR-0004`, `ADR-0006`, Option B T9.9 |

### 2.2 Preuves CI GitHub Actions sur PR `#374` (`d4bb3b60d3ffa3c257904ac18f8028e8fd5b4788`)

| Workflow GitHub Actions | Identifiant de run | Jobs vérifiés | Résultat observé |
|---|---|---|---|
| `Tests` | `53003950659` | `Python 3.12`, `Python 3.13`, `Python 3.14`, `Base install without geo extra (Python 3.12)`, `Excel optional extra (.xls, Python 3.12)`, `Offline integration (UC-1, UC-7, UC-10, Python 3.12)`, `Tests d'intégration (réseau réel)` | `7/7 success` |
| `Quality` | `53003950805` | `Detect quality scope`, `Ruff targeted (blocking)`, `Mypy targeted (blocking)`, `Tests targeted (blocking)`, `Import contracts (blocking)`, `quality-gate`, `Global quality advisory (kadi/)` | `7/7 success` |
| `Secrets Scan` | `53003950602`, `53003947381` | `Gitleaks secret scan` (x2) | `2/2 success` |
| `CodeQL` | `53003948318` | `Analyze (python)`, `Analyze (actions)`, `CodeQL` | `3/3 success` |
| **Total CI PR `#374`** | **4 workflows** | **`19` check runs exécutés (`0` échec, `0` skipped)** | **`19/19 success`** |

### 2.3 Synthèse des métriques locales vérifiées en T9.7 (`ed5dd17`)

- **Surface publique et architecture (`T9.1`) :** `61` symboles anglais dans `kadi.weather.__all__`, `16` dataclasses publiques `@dataclass(frozen=True, slots=True)`, `Weather` conforme structurellement à `kadi._types.RainForecast`, `0` I/O à l'import (`CC-07`) ni à la construction (`FR-WE-70`), `import-linter` `5 kept, 0 broken`.
- **Qualité statique, complexité et typage :** `ruff check` et `ruff format --check` verts, `C901 <= 10` (`0` dépassement sur les 12 fichiers `kadi/weather/`), `mypy` strict vert sur `kadi/weather/` et `mypy kadi` (`50 source files`).
- **Docstrings (`interrogate -v kadi/weather/`) :** `87/87` (`100,0 %`, seuil `100,0 %`).
- **Tests de mutation (`mutmut`, seuil `>= 70 %`) :**
  - `kadi/weather/water.py` : `1 824 / 2 191` tués (`83,25 %`, `367` survivants, `0` timeout) ;
  - `kadi/weather/season.py` : `782 / 949` tués (`82,40 %`, `167` survivants, `0` timeout) ;
  - `kadi/weather/drought.py` : `1 256 / 1 549` tués (`81,08 %`, `293` survivants, `0` timeout) ;
  - `kadi/weather/growth.py` : `284 / 372` tués (`76,34 %`, `88` survivants, `0` timeout) ;
  - total des 4 modules de formules scientifiques : **`4 146 / 5 061` tués (`81,92 %`, `0` timeout, `0` sans test)**.
- **Tests et couverture hors ligne :** `29` doctests `kadi/weather/`, `383` tests v2 météo (`unit` `326`, `property` `21`, `security` `14`, `performance` `4`, `integration` `18`), `51` tests `tests/test_sources/`, `21` tests `tests/test_ci_quality_scope.py`, `24` tests `offline-integration`, `1 439 passed, 1 skipped` (`xlrd`) sur `pytest tests/`, couverture lignes + branches **`99 %`** sur `kadi/weather/*` (`__init__.py` à `100 %`) et **`93 %`** sur `kadi/` global.
- **Installation sans `geo` et packaging wheel :** `0` paquet géospatial installé dans le venv vierge `tests-no-geo` (`378 passed, 10 skipped`), wheel `kadipy-2.0.0.dev0-py3-none-any.whl` contenant exactement les `12` fichiers v2 `kadi/weather/*.py` et `0` fichier legacy.
- **Intégrité normative :** `EXIGENCE.md` (`SHA-256 ff0564f9c1da4cf9ee7e997528040abdd466ab17fcc12e84abd3e45deb94060d`), `USE-CASE.md` (`SHA-256 91754e2131eb188ff8d6a3b9a8752d086041b45d0c17373216c96a7fe63c2632`), `tests/reference/` intact depuis la Phase 0 (`a66bd64`), et `t0_status` strictement préservé dans `docs/audit/phase-4/weather-requirements-tests-matrix.csv`.

## 3. Traitement du registre des anomalies (`T9`)

| ID | Sévérité | État à la clôture T9 | Référence |
|---|---|---|---|
| `ANOM-T9-01` | `P3` | **Résolu** (`CR-0002` passé à `Implemented`) | PR `#374` (`ed5dd17`) |
| `ANOM-T9-02` | `P3` | **Différé en Phase 5** (`kadi/market/__init__.py::Market.climate_risk` L692, libellés McKee) | Arbitrage `1A` |
| `ANOM-T9-03` | `P3` | **Résolu côté `kadi.weather`** (`docs/migration.md`, `kadi/weather/README.md`, retrait des 8 directives `mkdocstrings` legacy) ; refonte globale `mkdocs build --strict` hors Phase 4 | PR `#374` (`ed5dd17`) |
| `ANOM-T9-04` | `P3` | **Différé en Phase 5** (`scripts/setup_offline_data.py`, retrait coordonné `kadi._sources` / `kadi._legacy`) | Mainteneur (Phase 5) |
| `ANOM-T9-05` | `P3` | **Résolu** (`interrogate>=1.7` et `mutmut>=3.10` intégrés et vérifiés) | PR `#374` (`ed5dd17`) |

Aucun défaut bloquant P1 ou P2 n'est ouvert à la clôture.

## 4. Réserves explicitement maintenues ouvertes et actions différées

Les éléments suivants ne sont **pas** clôturés par la présente décision et doivent rester visibles dans les registres de suivi :

| Catégorie | Élément / ID | Statut maintenu | Suivi attendu et responsable |
|---|---|---|---|
| Calibration scientifique | `DE-6` (`rain_probability` : `experimental=True`, `calibrated=False`, `event_aligned=False`) | **Ouvert** | Acquisition d'observations pluviométriques béninoises appariées à un ensemble journalier, évaluation Brier/ECE/log-loss par horizon et approbation climatologue |
| Paramètres agronomiques et pédologiques provisoires | `CROP_PARAMS.gdd_required` (dont sorgho), `SOIL_PARAMS`, `CROP_KC` / `CROP_DEPLETION_FRACTION`, seuils AMC SCS-CN (`12,5 / 35,5 mm`), seuils latitudinaux `7,5° N` / `9,0° N` (`DE-2`) | **Provisoires, non validés par expert** | Validation variétale/pédologique/hydrologique/climatologique INRAB et experts béninois ; les paramètres restent injectables par argument |
| Consultations externes | Géomaticien (`DE-1`), agronome CHIRPS (`D6`), agronome/climatologue (`DE-2`), conseiller terrain (`QU-1`), formateur (`QU-4`) | **Non réalisées (`pending`)** | Comptes rendus datés requis avant toute levée de réserve |
| Portes transverses Phase 3 | `G4 / DE-3` (tables cultures et contenants), `QU-5` (gouvernance des tables de référence), `SPEC-006` (`CC-01`, `CC-02`, `FR-DA-30`, `FR-MA-07`) | **Ouvertes** | Traitement formel par décision dédiée ; aucune table non sourcée introduite |
| Composants partagés protégés | `kadi/exceptions.py`, `kadi/_legacy/`, `kadi/_sources/`, `kadi/_utils/`, `tests/test_sources/` (`51` tests) | **Protégés jusqu'en Phase 5** | Retrait coordonné uniquement après migration complète de `kadi.market` |
| Porte d'entrée Phase 5 | `D7` (prévision des prix `kadi.market`), `DE-4`, `DE-5`, `DE-7`, `QU-2`, `QU-3`, migration `Market.climate_risk` (`ANOM-T9-02`) et `logistics.cost` (`UC-5`), partie `Market` de `UC-8` | **Ouverte (hors Phase 4)** | Arbitrage `D7` et ADR requis avant tout code Phase 5 (`kadi.market`) |
| Release globale et site vitrine | Contrôle global `UC-9`, refonte `mkdocs build --strict` (échec amont sur l'archive Phase 3 `docs/fr/kidas/cleaner.md`) | **Différés** | Contrôle release pré-publication v2.0.0 et chantier documentation dédiés |

## 5. Effets de gouvernance actés dans la PR 3

En application directe de la présente décision ratifiée par le mainteneur :

1. Promotion de `kadi.weather` au statut **`quality_validated`** dans `docs/audit/quality/module-migration-registry.json` (`ruff_errors: 0`, `ruff_format_files_to_reformat: 0`, `mypy_strict_status: "passing"`, `functional_status: "v2.0.0_weather_quality_validated_with_reserves"`).
2. Consolidation de `[[tool.mypy.overrides]]` (`strict = true`) dans `pyproject.toml` vers `"kadi.weather"` et `"kadi.weather.*"` et mise à jour de `tests/test_ci_quality_scope.py` (tout en conservant la couverture du verrouillage `retired_paths` et de la détection incrémentale sur modules `not_started` pour la Phase 5).
3. Synchronisation finale de `docs/audit/phase-4/t9-weather-audit-report.md`, `docs/audit/phase-4/weather-requirements-tests-matrix.csv` (colonne `t0_status` strictement intacte), `docs/audit/specifications/traceability-matrix.csv`, `docs/audit/specifications/decision-register.md`, `docs/migration.md`, `docs/process/phase-4/10-plan-t9-qualite-audit-cloture.md` et `docs/process/phase-4/00-phase-4-kadi-weather-plan.md`.
4. La Phase 4 (`kadi.weather`) est techniquement clôturée avec réserves. Le démarrage de la Phase 5 (`kadi.market`) reste conditionné à la levée préalable de la porte `D7` et des décisions métier associées (`DE-4`, `DE-5`, `DE-7`, `QU-2`, `QU-3`).
