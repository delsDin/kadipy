# CR-0003 (`DC-WE-05`) - Conserver les précipitations manquantes à `NaN` sans comblement par zéro (`FR-WE-21`)

- **Statut :** Approved *(normatif appliqué dans `EXIGENCE.md` et `traceability-matrix.csv` ; implémentation code prévue en T3)*
- **Date de création :** 2026-12-28
- **Auteur :** Mainteneur (`@delsDin`) avec assistance agent de développement
- **Décideur :** Mainteneur (`@delsDin`)
- **Type de changement :** Exigence / Comportement scientifique
- **Références liées :** `DC-WE-05`, `FR-WE-20`, `FR-WE-21`, `FR-WE-22`, `FR-WE-24`, `CC-01`, `UC-2`, `ADR-0010`, PR #352 (`c75576b`), PR #353 (`ab50bf8`), PR #355 (`34a5960`), PR #356 (`9cdaba7`)

## 1. Besoin et justification

### Faits vérifiés dans le dépôt

1. Dans `docs/specifications/EXIGENCE.md` (§5.3, ligne 211), la formulation initiale de `FR-WE-21` prescrivait : *« Le système doit combler les trous d'au plus 3 jours consécutifs par interpolation linéaire pour les températures, et par zéro pour les précipitations. Au-delà, les valeurs restent manquantes. »*
2. En agroclimatologie tropicale (contexte béninois), une pluie journalière est un phénomène discontinu et asymétrique : **`0,0 mm` représente une mesure valide d'absence de pluie (jour sec avéré)**, tandis que **`NaN` représente une observation indisponible**. Remplacer silencieusement des jours de précipitations manquants par `0,0` crée de faux jours secs, biaise vers le bas les cumuls de pluie, peut déclencher de fausses séquences sèches (`> 7` jours secs dans Sivakumar pour l'`onset`), fausser le bilan hydrique FAO-56 (`T6`) et biaiser le SPI (`T7`), en contradiction avec `CC-01` (ne jamais fabriquer de mesure silencieuse).
3. En Phase 4 T1 (`docs/specifications/contracts/weather-contracts.md` §8 et §19.1, `docs/audit/phase-4/t1-decisions-and-contracts-review.md` §9), le mainteneur a validé l'orientation **Option B** pour `FR-WE-21` : conserver l'interpolation linéaire uniquement pour les lacunes consécutives de `1` à `3` jours sur les températures (`temp_min_c`, `temp_max_c`) entre deux observations valides, ne **jamais** combler les précipitations manquantes par `0,0` (quelle que soit la longueur de la lacune) et compter explicitement ces jours dans `WeatherSeries.missing_precip_days`.
4. Dans `docs/specifications/USE-CASE.md`, aucune étape ni aucun cas d'erreur ne prescrivait le comblement par zéro de `FR-WE-21` ; `USE-CASE.md` reste donc inchangé.

## 2. Comportement actuel vs comportement proposé

- **Comportement actuel (`EXIGENCE.md` avant CR-0003 ; code legacy v1.2.2) :** `FR-WE-21` demandait de combler les trous de précipitations de `1` à `3` jours par `0,0` (et `WeatherLoader._normalize` en v1.2.2 interpolait puis remplaçait tous les `NaN` de pluie par `0,0` sans limite de durée).
- **Comportement proposé (`CR-0003` / `DC-WE-05`, Option B) :**
  - `temp_min_c` et `temp_max_c` : interpolation linéaire uniquement pour les lacunes consécutives de `1` à `3` jours encadrées par deux observations valides ; les lacunes de `4` jours ou plus et les lacunes aux bords de série restent à `NaN` ; le nombre de valeurs effectivement interpolées est compté dans `WeatherSeries.filled_temp_gap_days`.
  - `precip_mm` : aucune imputation automatique ; toute observation manquante reste `NaN` quelle que soit la durée de la lacune, `0,0 mm` demeure strictement réservé aux mesures sèches réelles, et le nombre de jours manquants du calendrier final est compté dans `WeatherSeries.missing_precip_days`.
  - `precip_prob_pct` : aucune imputation implicite ; les valeurs manquantes restent `NaN`.
  - `temp_mean_c` : calculée après interpolation des températures selon `FR-WE-24` (`NaN` si l'une des deux bornes de température manque).

## 3. Périmètre exact et fichiers concernés

- **Document normatif et traçabilité mis à jour par cette CR :**
  - `docs/specifications/EXIGENCE.md` (§5.3 `FR-WE-21`)
  - `docs/audit/specifications/traceability-matrix.csv` (`FR-WE-21`, et synchronisation post-fusion PR #355 `34a5960` des lignes T2)
- **Documents de gouvernance et suivi synchronisés :**
  - `docs/changes/README.md`
  - `docs/specifications/contracts/weather-contracts.md` (en-tête, §8 et §19.1)
  - `docs/audit/specifications/decision-register.md` (en-tête)
  - `docs/audit/phase-4/t1-decisions-and-contracts-review.md` (§9)
  - `docs/audit/phase-4/weather-requirements-tests-matrix.csv` (`FR-WE-21` + synchronisation post-fusion PR #355 `34a5960` des lignes T2, `t0_status` préservé intact)
  - `docs/process/phase-4/00-phase-4-kadi-weather-plan.md` et `04-plan-t3-fournisseurs-open-meteo-series-meteo-kadi-weather.md`
- **Implémentation cible (lot T3 ultérieur, hors cette PR documentaire) :**
  - `kadi/weather/series.py` (`WeatherSeries`, `validate_weather_series`, `build_daily_series`)
  - `kadi/weather/providers.py` (`OpenMeteoProvider`)
  - Suites de tests T3 (`tests/unit/weather/`, `tests/property/weather/`, `tests/security/`, `tests/integrations/`).

### Empreintes SHA-256 des documents normatifs

| Document | SHA-256 avant `CR-0003` | SHA-256 après `CR-0003` |
|---|---|---|
| `docs/specifications/EXIGENCE.md` | `5ff2d59c6d527e3be12f8f3da0fd07fdec7c33d38ed8fef87563f81d0fe0721f` | `f0f660da14413c46ce768f70654604503de02db2e6abea629074cf17842f2a5b` |
| `docs/specifications/USE-CASE.md` | `7bb366fbd9bdb3733745514dff623fac2d9f731a9495f02d7a0405d602b24b6f` | Inchangé (`7bb366fbd9bdb3733745514dff623fac2d9f731a9495f02d7a0405d602b24b6f`) |

*(Le compte rendu historique de Phase 0 `docs/audit/specifications/specification-approval.md` du `2026-12-13` est conservé intact.)*

## 4. Analyse d'impact

| Domaine | Impact évalué | Mesure prévue |
|---|---|---|
| API publique et signatures | Aucune rupture supplémentaire par rapport au contrat figé en T1 (`WeatherSeries.missing_precip_days`, `filled_temp_gap_days`, `build_daily_series`, `validate_weather_series`) | Signatures contractuelles de `weather-contracts.md` conservées à l'identique |
| Comportement métier / scientifique | Élimine le biais de faux jours secs dans les séries pluviométriques ; les lots T5 (`season`), T6 (`water`) et T7 (`drought`) devront gérer explicitement les `NaN` de `precip_mm` (jamais traités silencieusement comme `0,0`) | Règles explicites de gestion des `NaN` testées en T3 puis dans T5/T6/T7 |
| Données de référence et oracles (`tests/reference/`) | Aucun oracle gelé v1.2.2 modifié | Séries synthétiques et propriétés dédiées ajoutées en T3 |
| Dépendances (`pyproject.toml`, `uv.lock`) | Aucune | Aucune |
| Tests et couverture (`pytest`, `mypy`, `ruff`, `import-linter`) | Nouveaux tests unitaires et Hypothesis sur trous 1-3 j, >= 4 j, bords de série et distinction `NaN` vs `0,0 mm` en T3 | Vérifiés dans la PR d'implémentation T3 |
| Sécurité et secrets (`gitleaks`, permissions CI) | Aucun | Aucun impact sécurité |
| Documentation et matrice de traçabilité | Mise à jour de `EXIGENCE.md`, `traceability-matrix.csv`, `weather-requirements-tests-matrix.csv` et documents Phase 4 | Effectuée dans cette PR avant démarrage du code T3 |

## 5. Risques et alternatives examinées

- **Alternative écartée (Option A : conserver le comblement par `0,0` sur `1` à `3` jours) :** écartée car elle confond absence de mesure et jour sec avéré, en contradiction avec l'intégrité agroclimatique et le principe `CC-01`.
- **Risques identifiés et atténuation :**
  - Propagation de `NaN` vers les algorithmes aval (T5/T6/T7) : chaque module aval consommant `WeatherSeries` devra définir et tester explicitement sa politique face aux `NaN` de précipitation (comptabilisés dans `missing_precip_days`) sans imputation silencieuse.
  - Validation externe : l'avis de l'agronome / climatologue béninois reste explicitement suivi (`pending`) avant les lots scientifiques T5 et T7.

## 6. Plan de vérification avant intégration

- [x] `git diff --check`
- [x] `uv lock --check` (aucune dépendance modifiée)
- [x] `uv run --locked lint-imports`
- [ ] `uv run --locked ruff check <cibles>` et `ruff format --check <cibles>` (à exécuter dans la PR d'implémentation T3)
- [ ] `uv run --locked mypy <cibles>` (à exécuter dans la PR d'implémentation T3)
- [ ] `uv run --locked python -m pytest <tests_concernés>` (à exécuter dans la PR d'implémentation T3 sur `series.py` et `providers.py`)
- [x] Mise à jour du document normatif (`EXIGENCE.md`) et des matrices de traçabilité (`traceability-matrix.csv`, `weather-requirements-tests-matrix.csv`)

## 7. Décision du mainteneur

- **Décision :** Approuvé
- **Date :** 2026-12-28
- **Conditions ou commentaires :** Orientation Option B validée en T1 puis approuvée formellement le `2026-12-28` pour application normative dans `EXIGENCE.md` avant démarrage du code T3. Les réserves antérieures (`G4`/`DE-3`, `QU-5`, `SPEC-006`, `D7`), les demandes `DC-WE-03` (avant T7) et `DC-WE-04` (avant T8), les consultations externes en attente et le statut `not_started` de `kadi.weather` restent inchangés.
- **PR / Commit d'implémentation :** Application normative sur branche `docs/phase4-t3-gate-dc-we-05` (implémentation code prévue en PR T3 `feat/phase4-t3-open-meteo-series`).
