# CR-0005 (`DC-WE-03`) - Adopter le SPI stratifié par mois calendaire OMM (`WMO-No. 1090`), les 7 classes de McKee et al. (1993), l'exclusion stricte des mois incomplets et les règles de données manquantes Hurst (`FR-WE-60`, `FR-WE-61`, `FR-WE-62`, `FR-WE-65`, `UC-2`)

- **Statut :** Implemented *(normatif appliqué et fusionné via PR #367 `02fad73a692ac5603f62398a0c5309e1cd3a2e55` le `2026-12-30` ; implémentation code, tests, durcissement `Option A` de provenance journalière et validation multi-version fusionnés via PR #368 `ce277417c6c71742b0c1921d98fd59f630fa4776` le `2026-12-31`, tête PR revue `61947d9cad3c1ec1e81ce86bd18485fbd1a186be`, `17/17` contrôles CI bloquants verts + job réseau non bloquant terminé avec succès)*
- **Date de création :** 2026-12-30
- **Auteur :** Mainteneur (`@delsDin`) avec assistance agent de développement
- **Décideur :** Mainteneur (`@delsDin`)
- **Type de changement :** Exigence / Formule scientifique / Classification de sévérité
- **Références liées :** `DC-WE-03`, `DE-2C-3`, `DE-2D-1`, `CR-0003` (`DC-WE-05`), `FR-WE-21`, `FR-WE-60`, `FR-WE-61`, `FR-WE-62`, `FR-WE-63`, `FR-WE-64`, `FR-WE-65`, `FR-WE-66`, `FR-WE-67`, `FR-MA-39`, `CC-01`, `CC-02`, `UC-2`, `ADR-0004`, `ADR-0006`, `OR-WE-10`, PR #352 (`c75576b`), PR #353 (`ab50bf8`), PR #366 (`6cc2c36`)

## 1. Besoin et justification

### Faits vérifiés dans le dépôt

1. Dans `docs/specifications/EXIGENCE.md` (§5.7, `FR-WE-62`, SHA-256 `1575d8d866086601410ab4ad1affbd68479a191c6fb4a3d3ff7d5d63e0b57a18`), la rédaction initiale prescrivait une agrégation provisoire en 5 classes (`wet`, `normal`, `moderate`, `severe`, `extreme`, portant explicitement la mention `(à confirmer en DE-2)`), tandis que le code legacy `kadi/weather/risk.py` (`Risk._severity`) produisait des étiquettes erronées (`-1,0..1,0` classé `"mild"`, absence de classe `"extreme"`).
2. En climatologie opérationnelle standard (McKee, Doesken & Kleist, 1993 ; Organisation Météorologique Mondiale, 2012, *Standardized Precipitation Index User Guide*, `WMO-No. 1090`, Table 1), le SPI définit **7 catégories symétriques** sans chevauchement ni trou, incluant explicitement `very_wet` (`1,5 <= SPI < 2,0`) et `extremely_wet` (`SPI >= 2,0`).
3. Lors de l'audit empirique T1 (`.kadi_venv`, `docs/audit/phase-4/t1-decisions-and-contracts-review.md` §4) sur le jeu gelé de 30 ans `tests/reference/datasets/v1.0.0/uc2/climate_daily_abomey_1991_2020.csv`, l'agrégation glissante non stratifiée (`pooled`, utilisée en v1.2.2 et dans la référence historique P0.3 `spi_3m_oracle.json` `-0,5043`) produit un faux diagnostic de sécheresse sévère/extrême en saison sèche d'harmattan (`DJF 2020`, `0,1 mm`, médiane DJF `2,5 mm` -> `-1,9947`), alors que la **stratification par mois calendaire OMM (`WMO-No. 1090`)** donne `-0,8218` (`near_normal`) en DJF et `-0,6503` (`near_normal`, `n = 30` occurrences OND ; Thom 1958 = `-0,6504`) en OND 2020 (`73,4 mm`).
4. En cohérence avec `CR-0003` (`DC-WE-05`, `FR-WE-21`), aucune précipitation manquante (`NaN`) ni lacune calendaire ne doit être imputée à `0,0 mm` : tout mois calendaire incomplet (jour manquant ou `NaN`) doit être strictement exclu des cumuls mensuels SPI, et les minima de `FR-WE-61` portent explicitement sur le mois calendaire cible (`>= 30` occurrences complètes du mois cible et `>= 10` cumuls strictement positifs, sans dégénérescence constante de l'ajustement Gamma).
5. Le mainteneur (`@delsDin`) a validé l'orientation T1 (`DE-2C-3`, `DE-2D-1`, `2026-12-27`, PR #352/#353) et formellement arbitré les modalités complètes d'application normative et d'implémentation T7 (`1A`, `2A`, `3A-1`, `3B-1`, `3C-1`, `3D`, `4A`) le `2026-12-30`.

## 2. Comportement actuel vs comportement approuvé

- **Comportement antérieur (`EXIGENCE.md` avant `CR-0005` et code legacy `kadi/weather/risk.py`) :**
  - `FR-WE-60` et `FR-WE-61` ne précisaient pas la stratification par mois calendaire OMM ni l'exclusion des mois incomplets contenant des `NaN`.
  - `FR-WE-62` définissait 5 classes asymétriques (`wet`, `normal`, `moderate`, `severe`, `extreme`, à confirmer en `DE-2`).
  - `Risk.spi` utilisait une fenêtre glissante `window * 30` jours (`min_periods = days // 2`), mélangeait tous les mois calendaires (`pooled`), appliquait `q / 2.0` en `x = 0`, retournait `0.0` sur écart-type nul et arrondissait à 2 décimales.
  - `FR-WE-65` ne précisait ni le traitement des lacunes calendaires / `NaN` ni le comportement en cas de blocs à écart-type nul ou d'échelles R/S insuffisantes (`Risk.hurst` appliquait `np.mean`/`np.std` directement sur les `NaN` et retournait silencieusement `0.5` si `< 3` échelles).
- **Comportement approuvé (`CR-0005` / `DC-WE-03`, arbitrages `1A`, `3A-1`, `3B-1`) :**
  - **Échelle temporelle (`FR-WE-60`, `3A-1`) :** `window_months` est un entier dans `[1 ; 24]` (rejet de `bool`, `< 1` ou `> 24` par `ValidationError(argument="window_months")`), avec couverture explicite des échelles standard OMM `1, 3, 6, 12` mois.
  - **Complétude mensuelle et stratification calendaire OMM (`FR-WE-60`, `3B-1`, `CR-0003`) :**
    - Les précipitations journalières sont agrégées par mois calendaire réel (28/29/30/31 jours, années bissextiles préservées).
    - Tout mois calendaire incomplet (jour manquant par rapport à la longueur réelle du mois ou toute valeur `NaN` dans `precip_mm`) est marqué incomplet et strictement exclu ; une fenêtre de `window_months` mois consécutifs n'est retenue que si chacun de ses `window_months` mois constitutifs est complet. Aucune valeur `NaN` n'est jamais assimilée à `0,0 mm`.
    - L'échantillon de référence est constitué exclusivement des cumuls complets finissant sur le **même mois calendaire cible** (`reference_month`, dernier mois complet disponible de la série).
  - **Ajustement Gamma et correction de masse nulle (`FR-WE-60`, `FR-WE-61`, `3B-1`) :**
    - Vérification des minima sur le mois calendaire cible : au moins `30` occurrences complètes (`sample_years >= 30`) et au moins `10` cumuls strictement positifs (`> 0.0 mm`), sinon `kadi.errors.DataError` renseignant `required_count`, `available_count`, `missing_count` (`CC-02`).
    - Si les cumuls positifs sont constants (variance nulle) ou si l'ajustement Gamma par maximum de vraisemblance (`scipy.stats.gamma.fit(..., floc=0)`) échoue ou produit des paramètres non finis / `<= 0`, `spi` lève explicitement `DataError` (aucun retour silencieux `0.0`).
    - Correction de masse nulle OMM (`WMO-No. 1090` / Edwards & McKee 1997) : $q = n_0 / N$, $H(x) = q + (1 - q) \cdot G(x)$ avec $H(0) = q$, bornage dans `[1e-6, 1 - 1e-6]` puis $\text{SPI} = \Phi^{-1}(H)$, sans arrondi prématuré.
  - **7 catégories symétriques de McKee et al. (1993) / OMM `WMO-No. 1090` Table 1 (`FR-WE-62`, `DE-2C-3`) :**
    - `"extremely_wet"` : `SPI >= 2.0`
    - `"very_wet"` : `1.5 <= SPI < 2.0`
    - `"moderately_wet"` : `1.0 <= SPI < 1.5`
    - `"near_normal"` : `-1.0 < SPI < 1.0`
    - `"moderately_dry"` : `-1.5 < SPI <= -1.0`
    - `"severely_dry"` : `-2.0 < SPI <= -1.5`
    - `"extremely_dry"` : `SPI <= -2.0`
    - Toute entrée booléenne ou non finie (`NaN`, `+inf`, `-inf`) lève `ValidationError(..., argument="spi_value")`.
  - **Règles normatives `hurst_exponent` (`FR-WE-65`, arbitrage `3C-1`, cohérent avec `CR-0003`) :** réindexation sur grille journalière lorsque l'index est un `DatetimeIndex` (aucune suppression silencieuse de dates, aucune imputation `NaN -> 0,0 mm`), exclusion des blocs R/S non chevauchants de taille `w` (`min_w = 10`, croissance géométrique `1,5`) contenant un `NaN` ou un écart-type nul, levée de `DataError` (avec compteurs `CC-02` lorsque dénombrables) si `< 100` observations finies ou `< 3` échelles valides (aucun repli silencieux `0,5`), et bornage du résultat dans `[0,01 ; 0,99]`.
  - **Précisions associées sur le lot T7 (`2A`, `3D`, `4A`) :**
    - Périmètre T7 : module pur `kadi/weather/drought.py` (`mypy --strict`, `14` exports dans `kadi/weather/__init__.py`) ; `kadi/weather/risk.py` et la bascule de `Weather.drought` / `Weather.rain_probability` dans `session.py` sont différés à T8 pour préserver les consommateurs legacy de `kadi/market` et `tests/weather/test_session.py` jusqu'au retrait coordonné (`2A`).
    - `rain_probability` (`FR-WE-66`, `FR-WE-67`, `FR-MA-39`, `3D`) : maintien intégral du contrat T1 `DE-6-A` (score expérimental `[0, 1]`, `experimental=True`, `calibrated=False`, `event_aligned=False` par défaut, `PROVISIONAL_FORECAST_WEIGHTS`, `RainProbResult(RainProbabilityResult)`, mode `event_aligned=True` strictement opt-in sur `drought.rain_probability(...)`).

## 3. Périmètre exact et fichiers concernés

- **Documents normatifs, contrats, plan T7 et traçabilité mis à jour dans cette PR normative (`1A`, `4A`) :**
  - `docs/changes/CR-0005-dc-we-03-spi-wmo-mckee-classes.md`
  - `docs/changes/README.md`
  - `docs/specifications/EXIGENCE.md` (§5.7 `FR-WE-60`, `FR-WE-61`, `FR-WE-62`, `FR-WE-65`)
  - `docs/specifications/USE-CASE.md` (`UC-2` étape 5 et cas d'erreur `UC-E2-c`)
  - `docs/specifications/contracts/weather-contracts.md` (en-tête, §1.2, §10, §14, §19.1)
  - `docs/audit/specifications/decision-register.md` (en-tête et ligne `DE-2`)
  - `docs/audit/phase-4/t1-decisions-and-contracts-review.md` (§9)
  - `docs/audit/specifications/traceability-matrix.csv` (`FR-WE-60`, `FR-WE-61`, `FR-WE-62`, `FR-WE-65`)
  - `docs/audit/phase-4/weather-requirements-tests-matrix.csv` (`FR-WE-60`, `FR-WE-61`, `FR-WE-62`, `FR-WE-65`, `t0_status` préservé strictement intact)
  - `docs/process/phase-4/00-phase-4-kadi-weather-plan.md` (en-tête, §3.1, §5 T7)
  - `docs/process/phase-4/08-plan-t7-secheresse-risque-pluie-kadi-weather.md` (plan T7 aligné et versionné sans suffixe `-corrige`)
- **Implémentation cible (lot T7 sur branche `feat/phase4-t7-drought` après fusion de cette PR normative) :**
  - `kadi/weather/drought.py`, `kadi/weather/__init__.py`, `pyproject.toml` (inscription de `kadi.weather.drought` en `mypy --strict`)
  - `tests/unit/weather/test_drought.py`, `tests/unit/weather/test_providers.py`, `tests/property/weather/test_drought_properties.py`, `tests/integration/weather/test_uc2_drought_oracles.py`, `tests/performance/weather/test_drought_performance.py`, `tests/security/weather/test_weather_io.py`
  - `docs/audit/phase-4/t7-drought-validation.md`

### Empreintes SHA-256 des documents normatifs

| Document | SHA-256 avant `CR-0005` (`6cc2c36`) | SHA-256 après `CR-0005` |
|---|---|---|
| `docs/specifications/EXIGENCE.md` | `1575d8d866086601410ab4ad1affbd68479a191c6fb4a3d3ff7d5d63e0b57a18` | `2478dae892f6880dcb3f588dea9d0abbe39bfd4161d3a370779f0a31f90058c5` |
| `docs/specifications/USE-CASE.md` | `6cdce9ab81183ba00faa3a02cedda61db02c81b172a99d89c9fca4356d84d075` | `28a2a5d582dd90a32dd8269f972777f219b63d632db70f34fdb1a6cda63195e3` |

*(Le compte rendu historique de Phase 0 `docs/audit/specifications/specification-approval.md` du `2026-12-13`, `kadi/errors.py`, `kadi/_types.py`, `docs/audit/quality/module-migration-registry.json` et les artefacts gelés de `tests/reference/`, dont `spi_3m_oracle.json`, sont conservés strictement intacts.)*

## 4. Analyse d'impact

| Domaine | Impact évalué | Mesure prévue |
|---|---|---|
| API publique et signatures | Aucune rupture supplémentaire par rapport à `weather-contracts.md` (`14` symboles déjà contractualisés en T1, approuvés en `4A`) | Validation explicite de `window_months` dans `[1, 24]` et `spi_value` fini dans `kadi/weather/drought.py` |
| Comportement scientifique | Élimination du biais critique de saison sèche (harmattan DJF `-1,9947` -> `-0,8218` `near_normal`), alignement strict sur McKee et al. (1993) et OMM `WMO-No. 1090`, zéro imputation `0,0 mm` sur mois incomplets | Vérification contre `OR-WE-10` (`-0,6503` OND / `-0,8218` DJF à `<= 0,01`), propriétés `hypothesis` et suivi climatologue externe (`pending`) |
| Données de référence et oracles (`tests/reference/`) | Aucun fichier gelé modifié ; `spi_3m_oracle.json` (`-0,5043` `pooled`) reste intact comme preuve historique P0.3 | Oracle indépendant `OR-WE-10` vérifié en tests d'intégration sur `climate_daily_abomey_1991_2020.csv` sans modifier `tests/reference/` |
| Dépendances (`pyproject.toml`, `uv.lock`) | Aucune nouvelle dépendance (`scipy`, `numpy`, `pandas` déjà en base ; zéro dépendance `geo`) | Vérifié en CI dans `tests-no-geo` |
| Tests et couverture | Extension prévue dans `tests/{unit,property,security,integration,performance}/weather/` lors du lot T7 | Exécutés sur Python 3.12, 3.13, 3.14 et `tests-no-geo` dans la PR T7 |
| Sécurité et secrets | Aucun (calculs purement en mémoire, zéro I/O, zéro réseau) | Vérifié par `tests/security/weather/test_weather_io.py` en T7 |
| Documentation et traçabilité | Mise à jour synchronisée d'`EXIGENCE.md`, `USE-CASE.md`, `weather-contracts.md`, `decision-register.md`, `t1-decisions-and-contracts-review.md`, plans Phase 4 et matrices CSV | Appliquée dans cette PR normative dédiée avant démarrage du code T7 |

## 5. Risques et alternatives examinées

- **Alternatives écartées :**
  - *Conserver l'agrégation en 5 classes (`DE-2C-1` / `DE-2C-2`) :* écartée car non conforme aux 7 catégories standard publiées par McKee et al. (1993) et OMM `WMO-No. 1090`.
  - *Conserver le SPI non stratifié (`pooled`, `DE-2D-2`) :* écartée car induit une fausse sécheresse sévère/extrême en saison sèche d'harmattan au Bénin (`DJF 2020` -> `-1,9947`).
  - *Limiter `CR-0005` à `FR-WE-62` seul (`1B`) :* écartée car elle laisserait une ambiguïté normative dans `FR-WE-60`/`FR-WE-61` entre fenêtres glissantes et occurrences du mois calendaire cible.
  - *Retourner `0.0` sur cumuls positifs constants (`3B-2`) :* écartée pour éviter de masquer une série dégénérée où l'ajustement Gamma n'est pas identifiable.
- **Risques identifiés et atténuation :**
  - *Écart assumé par rapport à l'oracle historique P0.3 `spi_3m_oracle.json` (`-0,5043` `pooled` vs `-0,6503` OMM stratifié) :* documenté explicitement dans `t1-decisions-and-contracts-review.md` §4/§8 et `CR-0005`, sans jamais modifier `tests/reference/`.
  - *Consultations climatologue/agronome externes :* restent explicitement au statut `pending` ; aucune validation externe non obtenue n'est déclarée réalisée.

## 6. Plan de vérification avant intégration

- [x] `git diff --check`
- [x] `uv lock --check` (aucune dépendance modifiée)
- [x] `UV_PROJECT_ENVIRONMENT=.kadi_venv uv run --locked --no-sync lint-imports`
- [x] Empreintes SHA-256 vérifiées sur `EXIGENCE.md` et `USE-CASE.md`
- [x] Intégrité CSV (`traceability-matrix.csv`, `weather-requirements-tests-matrix.csv`, `t0_status` préservé intact)
- [x] Mise à jour des documents normatifs, des contrats, du plan T7 et des matrices de traçabilité
- [x] `ruff check`, `ruff format --check`, `C901 <= 10`, `mypy --strict`, `pytest` (unitaires, propriétés `hypothesis`, oracles `OR-WE-10`/`OR-WE-11`/`OR-WE-12`, sécurité, performance, doctests) et `tests-no-geo` (exécutés et validés sur PR #368 `61947d9`, `17/17` contrôles CI bloquants verts sur Python `3.12`/`3.13`/`3.14` + `tests-no-geo` + `quality-gate` + `Gitleaks` + `CodeQL`, fusionnée à `ce27741`)

## 7. Décision du mainteneur

- **Décision :** Approuvé et implémenté
- **Date :** 2026-12-30 (approbation et fusion normative PR #367) / 2026-12-31 (fusion implémentation T7 PR #368)
- **Conditions ou commentaires :** Arbitrages approuvés par le mainteneur (`@delsDin`) : `1A` (PR normative dédiée préalable couvrant `FR-WE-60`, `FR-WE-61`, `FR-WE-62`, `FR-WE-65` et `UC-2`, complétée par arbitrage Option A lors de la revue PR #367 pour la synchronisation explicite de `FR-WE-65`), `2A` (module pur `kadi/weather/drought.py` en T7 et bascule façade `Weather` différée à T8 pour préserver `kadi/market` et `tests/weather/test_session.py`), `3A-1` (`window_months` entier dans `[1, 24]`), `3B-1` (`H(0) = q` OMM, exclusion stricte des mois incomplets, `DataError` sur ajustement Gamma dégénéré/constant), `3C-1` (`hurst_exponent` avec réindexation journalière si `DatetimeIndex`, exclusion des blocs contenant `NaN` ou écart-type nul, `DataError` si `< 100` observations finies ou `< 3` échelles valides), `3D` (maintien intégral du contrat T1 `DE-6-A` score expérimental `[0, 1]`, complété par arbitrage `Option A` lors de la revue PR #368 pour une liste blanche *fail-closed* de provenances journalières reconnues en mode `event_aligned=True`), `4A` (`14` noms publics validés et plan T7 versionné sous `docs/process/phase-4/08-plan-t7-secheresse-risque-pluie-kadi-weather.md`). Les réserves antérieures (`G4`/`DE-3`, `QU-5`, `SPEC-006`, `D7`), la porte `DC-WE-04` (avant T8), les consultations externes (`pending`) et le statut `not_started` de `kadi.weather` dans le registre de migration restent inchangés.
- **PR / Commit d'implémentation :** PR normative #367 (`02fad73a692ac5603f62398a0c5309e1cd3a2e55`, `2026-12-30`) ; PR code et tests T7 #368 (`ce277417c6c71742b0c1921d98fd59f630fa4776`, tête PR revue `61947d9cad3c1ec1e81ce86bd18485fbd1a186be`, `2026-12-31`, `18/18` checks CI verts).
