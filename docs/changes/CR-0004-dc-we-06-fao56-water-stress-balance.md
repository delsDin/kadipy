# CR-0004 (`DC-WE-06`) - Adopter le bilan hydrique journalier FAO-56 Chapitre 8 avec `RAW`, `Ks`, `ETa`, demande non satisfaite, percolation profonde, amorçage AMC pré-période et rejet strict des précipitations manquantes (`FR-WE-54`, `FR-WE-56`, `FR-WE-58`, `UC-3`)

- **Statut :** Implemented *(normatif appliqué via PR #365 `bea7670` ; amendement de revue `1A-i`/`2A`/`3A`/`4A` et implémentation T6 fusionnés dans `refactor/v2.0.0` via PR #364 `bb25898`, tête `e3fe89e`, `17/17` contrôles CI bloquants verts)*
- **Date de création :** 2026-12-29
- **Auteur :** Mainteneur (`@delsDin`) avec assistance agent de développement
- **Décideur :** Mainteneur (`@delsDin`)
- **Type de changement :** Exigence / API publique / Formule scientifique
- **Références liées :** `DC-WE-06`, `CR-0003` (`DC-WE-05`), `FR-WE-21`, `FR-WE-53`, `FR-WE-54`, `FR-WE-55`, `FR-WE-56`, `FR-WE-57`, `FR-WE-58`, `FR-X-02`, `CC-01`, `CC-02`, `UC-3`, `ADR-0004`, `ADR-0006`, `G4 / DE-3`, PR #364 (`feat/phase4-t6-water`), PR #365 (`bea7670`)

## 1. Besoin et justification

### Faits vérifiés dans le dépôt

1. Dans `docs/specifications/EXIGENCE.md` (§5.6, `FR-WE-54`, SHA-256 `f0f660da14413c46ce768f70654604503de02db2e6abea629074cf17842f2a5b`), la formulation initiale prescrivait un bilan journalier produisant pluie efficace, `ETc`, déficit, réserve utile et indice de stress avec `reserve + deficit = TAW` (`FR-WE-54`) et `0 <= deficit <= TAW` (`FR-WE-55`), contractualisé en T1 dans `docs/specifications/contracts/weather-contracts.md` (§10) par `dr = clip(dr - P_eff + ETc, 0, TAW)` et `stress = dr / TAW`.
2. Lors de la revue technique de la PR #364 (`feat/phase4-t6-water`), deux limites physiques du modèle à réservoir simple écrêté ont été relevées :
   - lorsque la réserve utile s'épuise (`reserve_mm -> 0`), l'écrêtage `min(TAW, ...)` masque la différence entre la demande évaporative potentielle (`ETc`), l'évapotranspiration réelle effectivement soutenable par le sol (`ETa`) et la demande évaporative non satisfaite (`ETc - ETa`) ;
   - lorsque la pluie efficace excède le déficit courant (`P_eff - ETa > deficit_prev`), l'écrêtage `max(0, ...)` masque la perte par percolation profonde (`DP`) au-delà de la capacité au champ.
3. En hydrologie agricole standard (Allen, R. G., Pereira, L. S., Raes, D., & Smith, M., 1998, *Crop evapotranspiration: Guidelines for computing crop water requirements*, FAO Irrigation and Drainage Paper No. 56, Chapitre 8, Eqs. 81, 83, 84, 85, 88 et Table 22), le bilan journalier de la zone racinaire distingue explicitement la demande potentielle `ETc`, la réserve facilement utilisable `RAW = p * TAW`, le coefficient de stress hydrique `Ks`, l'évapotranspiration réelle `ETa`, la demande non satisfaite et la percolation profonde `DP`, assurant une fermeture massique exacte sans écrêtage silencieux.
4. En cohérence avec `CR-0003` (`DC-WE-05`, `FR-WE-21`), les séries météorologiques construites en T3 conservent les précipitations manquantes à `NaN` sans jamais les remplacer par `0,0 mm`. Dans un bilan hydrique à fermeture massique exacte (`FR-WE-54`), une observation manquante de précipitations (`NaN`) rend impossible la mise à jour valide de l'état du réservoir : la précondition de complétude et le rejet explicite par `DataError` avec identification des dates concernées doivent donc être synchronisés explicitement dans `FR-WE-54`, `FR-WE-58`, `UC-3` (`UC-E3-d`) et `weather-contracts.md`.
5. Le mainteneur (`@delsDin`) a formellement arbitré et approuvé l'ensemble des choix scientifiques, de nommage, de séquençage (`1A`, `2A`, `3A`, `3P-1`, `4 Oui`, `5A`) ainsi que le complément normatif sur les précipitations manquantes (`FR-WE-58` sans modification de `kadi/errors.py`) le `2026-12-29`, puis l'amendement de revue PR #364 (`1A-i`, `2A`, `3A`, `4A`) le `2026-12-29` (amorçage AMC pré-période `prior_precip_mm` + repli neutre AMC II lorsque `< 5` jours antérieurs sont connus, `Ks` effectif réalisé sur très faibles `TAW` personnalisés, et clarification documentaire de `SoilParameters.ksat_mm_h`).

## 2. Comportement actuel vs comportement proposé

- **Comportement actuel (`EXIGENCE.md` avant `CR-0004`, contrat T1 et code initial PR #364) :**
  - `dr = clip(dr_prev - P_eff + ETc, 0.0, TAW)`, `reserve = TAW - dr`, `stress_index = dr / TAW`.
  - Aucun calcul de `RAW`, `Ks`, `ETa`, `unmet_etc` ni `deep_percolation` ; l'excès au-dessus de la capacité au champ et le déficit au-delà de `TAW` sont absorbés silencieusement par `clip`.
  - `WaterBalanceResult.to_dataframe()` expose 8 colonnes (`precip_mm`, `runoff_mm`, `effective_precip_mm`, `et0_mm`, `etc_mm`, `deficit_mm`, `reserve_mm`, `stress_index`).
- **Comportement proposé et approuvé (`CR-0004` / `DC-WE-06`, FAO-56 Chapitre 8) :**
  - **Table des fractions d'épuisement de base `CROP_DEPLETION_FRACTION`** (FAO-56 Table 22, pour `ETc ~= 5 mm/j`, immuable `MappingProxyType`, mêmes 5 cultures anglaises que `CROP_KC` et `CROP_PARAMS`) :
    - `maize`: `0.55` (maïs grain, aligné sur `CROP_KC["maize"]`) ;
    - `rice`: `0.20` (riz ; **Note FAO-56 Table 22 Footnote 4** : en riziculture inondée, `0.20` est défini par rapport à la saturation et non à la capacité au champ ; limite documentée explicitement dans les docstrings et le registre T6, surcharge possible via `depletion_fraction`) ;
    - `cassava`: `0.35` (manioc Année 1, aligné sur `CROP_KC["cassava"]` Année 1 ; Année 2 FAO-56 = `0.40`) ;
    - `sorghum`: `0.55` (sorgho grain) ;
    - `tomato`: `0.40` (tomate).
  - **Ajustement climatique journalier de `p` (arbitrage `3A` + `3P-1`, FAO-56 Table 22 Footnote 2) :**
    - Si `depletion_fraction` est fourni explicitement (strictement dans `(0.0, 1.0)`, sinon `ValidationError`), il remplace `p_base = CROP_DEPLETION_FRACTION[crop]`.
    - Chaque jour $i$, $p_i = \text{clip}(p_{\text{base}} + 0.04 \cdot (5.0 - \text{ET}_{c,i}),\; 0.10,\; 0.80)$, puis $\text{RAW}_i = p_i \cdot \text{TAW}$ (FAO-56 Eq. 83).
    - Helper public : `crop_depletion_fraction(crop: str, *, etc_mm: float | None = None) -> float` (retourne $p_{\text{Table 22}}$ si `etc_mm is None`, ou $p_i$ ajusté Footnote 2 si `etc_mm >= 0.0` fini).
  - **Coefficient de stress hydrique effectif `Ks`, évapotranspiration réelle `ETa`, demande non satisfaite et percolation profonde (arbitrages `1A`, `2A`, amendement PR #364 `2A`, FAO-56 Eqs. 81, 84, 85, 88) :**
    - $D_{\text{ref},i} = \max(0.0,\; D_{r,i-1} - P_{\text{eff},i})$.
    - $K_{s,\text{eq84},i} = 1.0$ si $D_{\text{ref},i} \le \text{RAW}_i$, sinon $K_{s,\text{eq84},i} = \max(0.0,\; (\text{TAW} - D_{\text{ref},i}) / (\text{TAW} - \text{RAW}_i))$.
    - $S_{i-1} = \text{TAW} - D_{r,i-1}$.
    - Lorsque $\text{ET}_{c,i} > 0.0$ et $S_{i-1} + P_{\text{eff},i} < K_{s,\text{eq84},i} \cdot \text{ET}_{c,i}$ (cas des très faibles `TAW` personnalisés où la disponibilité physique en eau plafonne le prélèvement), $\text{ET}_{a,i} = S_{i-1} + P_{\text{eff},i}$ et $K_{s,i} = \min(K_{s,\text{eq84},i},\; (S_{i-1} + P_{\text{eff},i}) / \text{ET}_{c,i}) = \text{ET}_{a,i} / \text{ET}_{c,i}$ ; sinon $K_{s,i} = K_{s,\text{eq84},i}$ et $\text{ET}_{a,i} = K_{s,i} \cdot \text{ET}_{c,i}$ (strictement identique sur tous les sols standard `TAW >= 60 mm`, et sans division par zéro lorsque $\text{ET}_{c,i} = 0.0$).
    - $\text{unmet\_etc}_i = \text{ET}_{c,i} - \text{ET}_{a,i} = (1.0 - K_{s,i}) \cdot \text{ET}_{c,i} \ge 0.0$.
    - $\text{DP}_i = \max(0.0,\; P_{\text{eff},i} - \text{ET}_{a,i} - D_{r,i-1}) \ge 0.0$ (avec irrigation $I_i = 0$ et remontée capillaire $CR_i = 0$).
    - $D_{r,i} = D_{r,i-1} - P_{\text{eff},i} + \text{ET}_{a,i} + \text{DP}_i \in [0.0, \text{TAW}]$, $S_i = \text{TAW} - D_{r,i}$.
  - **Indice de stress hydrique FAO-56 (arbitrage `2A`) :**
    - `stress_index = 1.0 - ks` dans `[0.0, 1.0]` (`0.0` dans la zone `RAW` hors plafonnement physique, croissant jusqu'à `1.0` au point de flétrissement, toujours bien défini même si `ETc == 0.0`, et cohérent en tout point avec $\text{ET}_{a,i} = K_{s,i} \cdot \text{ET}_{c,i}$ et $\text{unmet\_etc}_i = \text{stress\_index}_i \cdot \text{ET}_{c,i}$).
    - `stress_days` conserve le décompte strict `stress_index > stress_threshold` (`FR-X-02`).
  - **Amorçage SCS-CN AMC pré-période et repli neutre AMC II (`FR-WE-56`, amendement PR #364 `1A-i`) :**
    - Un paramètre optionnel `prior_precip_mm: Sequence[float] | None = None` acceptant `0` à `5` cumuls journaliers chronologiques finis (`>= 0.0 mm`) précédant immédiatement le jour `0` est ajouté sur `water_balance`, `water_balance_report`, `Weather.water_balance` et `Weather.water_balance_report`.
    - Lorsque `prior_precip_mm is None`, `water_balance_report` (sur `series`) ainsi que `Weather.water_balance` et `Weather.water_balance_report` (sur l'historique déjà présent en cache de session) extraient automatiquement jusqu'à `5` jours journaliers contigus finis immédiatement antérieurs à `start` (en s'arrêtant immédiatement sur tout trou ou `NaN`, sans jamais imputer `0,0 mm`).
    - Tout jour de début de série disposant de moins de `5` jours antérieurs connus utilise la classe neutre **AMC II (`cn_amc2`)** au lieu de biaiser les jours `0..4` vers AMC I (sec).
  - **Statut descriptif de `SoilParameters.ksat_mm_h` (`FR-WE-53`, amendement PR #364 `3A`) :**
    - `ksat_mm_h` reste exposé sur `SoilParameters` conformément à `FR-WE-53`, et les docstrings, `weather-contracts.md` ainsi que `t6-scientific-parameters-register.md` précisent explicitement qu'il s'agit d'un descripteur physique de sol non consommé par les équations journalières SCS-CN / FAO-56 Chapitre 8.
  - **Invariants massiques exacts (sans écrêtage silencieux) :**
    - $S_i + D_{r,i} = \text{TAW}$ et $0.0 \le D_{r,i} \le \text{TAW}$ (`FR-WE-54`, `FR-WE-55`) ;
    - $S_i - S_{i-1} = P_{\text{eff},i} - \text{ET}_{a,i} - \text{DP}_i$ (conservation journalière exacte) ;
    - $\sum P_i = \sum RO_i + \sum \text{ET}_{a,i} + \sum \text{DP}_i + (S_N - S_0)$ (conservation globale) ;
    - $\text{ET}_{a,i} = K_{s,i} \cdot \text{ET}_{c,i}$, $\text{ET}_{c,i} = \text{ET}_{a,i} + \text{unmet\_etc}_i$ et $\text{unmet\_etc}_i = \text{stress\_index}_i \cdot \text{ET}_{c,i}$ (cohérence et partition exactes).
  - **Gestion explicite des précipitations et données journalières manquantes (`FR-WE-54`, `FR-WE-58`, `CR-0003` / `DC-WE-05`) :**
    - Avant toute mise à jour de l'état du réservoir hydrique, `water_balance` et `water_balance_report` vérifient atomiquement la complétude de toutes les colonnes requises (`precip_mm`, `temp_min_c`, `temp_max_c`, plus `relative_humidity_pct`, `wind_speed_m_s`, `solar_radiation_mj_m2` lorsque `elevation_m` est fourni) sur une grille journalière continue sans trou.
    - Si la série est vide, si une colonne requise manque, si des jours calendaires manquent ou si une ou plusieurs observations de précipitations (`precip_mm`) ou d'autres variables requises sont `NaN`, le système lève immédiatement `kadi.errors.DataError` (signature socle Phase 2 inchangée dans `kadi/errors.py`) en renseignant `required_count`, `available_count`, `missing_count` (`CC-02`) **et en identifiant dans le message les dates ISO concernées (`YYYY-MM-DD`, triées chronologiquement, affichées exhaustivement jusqu'à 10 dates puis `... (+N more)` au-delà)**.
    - Toute imputation automatique ou assimilation d'une valeur manquante (`NaN`) à une journée sans pluie (`0,0 mm`) est strictement interdite ; la distinction entre jour sec avéré (`0,0 mm`) et observation indisponible (`NaN`) est intégralement préservée.
    - Aucune mise à jour partielle de l'état du réservoir hydrique ni aucun `WaterBalanceResult` partiel n'est calculé ou retourné lorsque les données journalières requises sont incomplètes.
  - **Surface publique approuvée (arbitrage `4`) :**
    - Nouveaux exports dans `kadi.weather.water` et `kadi.weather.__all__` : `CROP_DEPLETION_FRACTION`, `crop_depletion_fraction`.
    - Nouveaux paramètres optionnels `depletion_fraction: float | None = None` et `prior_precip_mm: Sequence[float] | None = None` sur `water_balance`, `water_balance_report`, `Weather.water_balance` et `Weather.water_balance_report`.
    - 13 colonnes journalières dans `WaterBalanceResult.to_dataframe()` : `precip_mm`, `runoff_mm`, `effective_precip_mm`, `et0_mm`, `etc_mm`, `raw_mm`, `ks`, `eta_mm`, `unmet_etc_mm`, `deep_percolation_mm`, `deficit_mm`, `reserve_mm`, `stress_index`.
    - 3 nouveaux champs agrégés sur `WaterBalanceResult` : `total_eta_mm: float`, `total_unmet_etc_mm: float`, `total_deep_percolation_mm: float`.

## 3. Périmètre exact et fichiers concernés

- **Documents normatifs et traçabilité mis à jour par cette PR normative (`5A`) :**
  - `docs/changes/CR-0004-dc-we-06-fao56-water-stress-balance.md`
  - `docs/changes/README.md`
  - `docs/specifications/EXIGENCE.md` (§5.6 `FR-WE-54` et `FR-WE-58`)
  - `docs/specifications/USE-CASE.md` (`UC-3` scénario principal, scénario alternatif A4 et cas d'erreur `UC-E3-d`)
  - `docs/specifications/contracts/weather-contracts.md` (en-tête, §2.1, §2.3, §2.4, §8, §10, §11, §14, §18, §19.1, §19.2)
  - `docs/audit/specifications/decision-register.md` (en-tête)
  - `docs/audit/specifications/traceability-matrix.csv` (`FR-WE-54` et `FR-WE-58`)
  - `docs/audit/phase-4/weather-requirements-tests-matrix.csv` (`FR-WE-54` et `FR-WE-58`, `t0_status` préservé intact)
  - `docs/audit/phase-4/t1-decisions-and-contracts-review.md` (§9)
  - `docs/process/phase-4/00-phase-4-kadi-weather-plan.md` (en-tête, §3.1, §4, §5 T6)
- **Implémentation cible (mise à jour de la PR #364 `feat/phase4-t6-water` après fusion de cette PR normative) :**
  - `kadi/weather/water.py`, `kadi/weather/__init__.py`, `kadi/weather/session.py`
  - `tests/unit/weather/test_water.py`, `tests/unit/weather/test_providers.py`, `tests/property/weather/test_water_properties.py`, `tests/integration/weather/test_uc3_water_oracles.py`, `tests/performance/weather/test_water_performance.py`, `tests/weather/test_session.py`, `tests/weather/test_session_detected_soil.py`
  - `docs/audit/phase-4/t6-scientific-parameters-register.md`, `docs/audit/phase-4/t6-water-validation.md`, `docs/process/phase-4/07-plan-t6-hydrologie-bilan-hydrique-kadi-weather.md`

### Empreintes SHA-256 des documents normatifs

| Document | SHA-256 avant `CR-0004` | SHA-256 après PR #365 (`bea7670`) | SHA-256 après amendement PR #364 (`4A`) |
|---|---|---|---|
| `docs/specifications/EXIGENCE.md` | `f0f660da14413c46ce768f70654604503de02db2e6abea629074cf17842f2a5b` | `33cf8fd79291fe861ff6f2a88d045c0d1cddb5767f9cedefa8ed83ec40fe0b2e` | `1575d8d866086601410ab4ad1affbd68479a191c6fb4a3d3ff7d5d63e0b57a18` |
| `docs/specifications/USE-CASE.md` | `7bb366fbd9bdb3733745514dff623fac2d9f731a9495f02d7a0405d602b24b6f` | `6cdce9ab81183ba00faa3a02cedda61db02c81b172a99d89c9fca4356d84d075` | `6cdce9ab81183ba00faa3a02cedda61db02c81b172a99d89c9fca4356d84d075` *(inchangé)* |

*(Le compte rendu historique de Phase 0 `docs/audit/specifications/specification-approval.md` du `2026-12-13` et les artefacts gelés de `tests/reference/` sont conservés strictement intacts.)*

## 4. Analyse d'impact

| Domaine | Impact évalué | Mesure prévue |
|---|---|---|
| API publique et signatures | Mineur additif en v2.0.0 (`CROP_DEPLETION_FRACTION`, `crop_depletion_fraction`, paramètre optionnel `depletion_fraction=None`, 5 nouvelles colonnes journalières, 3 nouveaux champs agrégés sur `WaterBalanceResult`) | Noms approuvés par le mainteneur (`rule.md` §9.2) et contractualisés dans `weather-contracts.md` avant implémentation |
| Comportement métier / scientifique | Adoption complète de FAO-56 Chapitre 8 (`RAW`, `Ks`, `ETa`, `unmet_etc`, `DP`, `stress_index = 1 - Ks`) avec fermeture massique exacte ; écart assumé et documenté par rapport au réservoir simple non stressé de v1.2.2 (`ADR-0004`) | Oracles analytiques FAO-56 Ch. 8 et propriétés `hypothesis` ajoutés en T6 ; limite riz inondé Footnote 4 documentée ; validation agronome INRAB suivie (`pending`) |
| Données de référence et oracles (`tests/reference/`) | Aucun fichier gelé modifié ; `OR-WE-07` (`et0_hargreaves` somme `543.3461 mm`, `reserve + deficit == taw`) et `OR-WE-08` (FAO-56 Ex. 18) préservés à 100 % | Extension d'`OR-WE-09` avec cas analytiques FAO-56 Ch. 8 et conservation massique |
| Dépendances (`pyproject.toml`, `uv.lock`) | Aucune | Aucune |
| Tests et couverture (`pytest`, `mypy`, `ruff`, `import-linter`) | Extension des tests unitaires, propriétés `hypothesis`, intégration UC-3 et doctests dans la PR #364 rebasée, incluant la validation explicite des précipitations manquantes (`NaN` isolé/multiple vs jour sec `0,0 mm`, dates ISO dans `DataError`, blocage avant mise à jour du réservoir) | Exécutés et vérifiés en CI sur Python 3.12, 3.13 et 3.14 + `tests-no-geo` |
| Sécurité et secrets (`gitleaks`, permissions CI) | Aucun | Aucune nouvelle I/O, aucun secret, calcul purement en mémoire |
| Documentation et matrice de traçabilité | Mise à jour de `EXIGENCE.md`, `USE-CASE.md`, `weather-contracts.md`, `decision-register.md`, `traceability-matrix.csv`, `weather-requirements-tests-matrix.csv` et plans Phase 4 | Appliquée dans cette PR normative dédiée avant mise à jour du code |

## 5. Risques et alternatives examinées

- **Alternatives écartées :**
  - *Fusionner le modèle simple écrêté sous réserve (Option 1) :* écartée car la perte de fermeture massique à l'épuisement demeurait non résolue dans le contrat fonctionnel.
  - *Réservoir simple conservatif sans `RAW` ni `Ks` (Option 2) :* écartée au profit de la formulation standard FAO-56 Chapitre 8 (`Option 3`), directement adossée à une référence internationale publiée.
  - *Déficit strict de début de journée $D_{r,i-1}$ dans `Ks` (`1B`) :* écartée car elle produirait `ETa = 0` le jour d'un fort orage survenant après épuisement complet.
  - *Maintien de `stress_index = deficit / TAW` (`2B`) :* écartée car elle signalerait un stress à `0.51 * TAW` pour le maïs alors que la culture reste dans la zone `RAW` (`p = 0.55`, `Ks = 1.0`).
  - *Fraction `p` fixe sans ajustement climatique (`3B`) et sans surcharge `depletion_fraction` (`3P-2`) :* écartées pour préserver la fidélité à FAO-56 Table 22 Footnote 2 et permettre l'adaptation locale (notamment riz pluvial).
  - *Bundler CR normative et code dans la même PR (`5B`) :* écartée au profit de la séparation normative préalable (`5A`), alignée sur PR #354 (`CR-0001`/`CR-0002`) et PR #357 (`CR-0003`).
- **Risques identifiés et atténuation :**
  - *Hypothèse riz inondé (Footnote 4 FAO-56) :* explicitement documentée dans les docstrings et `t6-scientific-parameters-register.md`, avec contournement propre via `depletion_fraction`.
  - *Validation agronomique locale :* l'avis de l'agronome / pédologue INRAB sur `CROP_KC`, `CROP_DEPLETION_FRACTION`, `SOIL_PARAMS` et seuils AMC reste explicitement suivi (`pending`), sans jamais être déclaré réalisé.
  - *Performance 10 ans (`< 0,5 s`) :* le calcul journalier `RAW`/`Ks`/`ETa`/`DP` reste en $O(N)$ sur tableaux NumPy / scalaires Python ; vérifié par `tests/performance/weather/test_water_performance.py`.

## 6. Plan de vérification avant intégration

- [x] `git diff --check`
- [x] `uv lock --check` (aucune dépendance modifiée)
- [x] `UV_PROJECT_ENVIRONMENT=.kadi_venv uv run --locked --no-sync lint-imports`
- [x] Empreintes SHA-256 vérifiées sur `EXIGENCE.md` et `USE-CASE.md`
- [x] Mise à jour des documents normatifs, des contrats et des matrices de traçabilité
- [x] `ruff check`, `ruff format --check`, `C901 <= 10`, `mypy`, `pytest` (unitaires, propriétés `hypothesis`, oracles UC-3, rejet `DataError` sur précipitations `NaN` avec dates ISO vs jour sec `0,0 mm` et blocage avant mise à jour du réservoir, performance, sécurité, doctests) et `tests-no-geo` (vérifiés localement et en CI sur PR #364 tête `e3fe89e`, `17/17` contrôles bloquants verts + job réseau non bloquant terminé séparément, fusionnée à `bb25898`)

## 7. Décision du mainteneur

- **Décision :** Approuvé
- **Date :** 2026-12-29
- **Conditions ou commentaires :** Arbitrages approuvés par le mainteneur (`@delsDin`) : `1A` ($D_{\text{ref},i} = \max(0, D_{r,i-1} - P_{\text{eff},i})$), `2A` (`stress_index = 1.0 - ks`), `3A` (ajustement climatique FAO-56 Table 22 Footnote 2), `3P-1` (paramètre optionnel `depletion_fraction: float | None = None`), `4` (noms publics `CROP_DEPLETION_FRACTION`, `crop_depletion_fraction`, 13 colonnes journalières, `total_eta_mm`, `total_unmet_etc_mm`, `total_deep_percolation_mm`), `5A` (PR normative dédiée #365 fusionnée à `bea7670` avant mise à jour de la PR #364) et complément normatif `FR-WE-54`/`FR-WE-58`/`UC-E3-d` sur le rejet atomique par `DataError` avec identification des dates ISO (`YYYY-MM-DD`, jusqu'à 10 dates affichées puis `... (+N more)`) en cas de précipitations ou données journalières manquantes (`NaN`), sans modification de `kadi/errors.py`. Amendement de revue PR #364 approuvé le `2026-12-29` (`1A-i`, `2A`, `3A`, `4A`) : ajout de `prior_precip_mm: Sequence[float] | None = None`, extraction automatique des `<= 5` jours contigus finis pré-`start` et repli neutre AMC II (`FR-WE-56`) ; `Ks` effectif réalisé sur très faibles `TAW` personnalisés garantissant inconditionnellement `ETa = Ks * ETc` et `unmet_etc = stress_index * ETc` (`FR-WE-54`) ; clarification documentaire de `SoilParameters.ksat_mm_h` (`FR-WE-53`, non consommé par le bilan journalier) ; synchronisation normative directe sur `feat/phase4-t6-water` (`4A`). Les réserves antérieures (`G4`/`DE-3`, `QU-5`, `SPEC-006`, `D7`), les portes `DC-WE-03` (avant T7) et `DC-WE-04` (avant T8), les consultations externes en attente (`pending`) et le statut `not_started` de `kadi.weather` dans le registre de migration restent inchangés.
- **PR / Commit d'implémentation :** Application normative initiale sur PR #365 (`bea7670`, branche `docs/phase4-t6-cr-0004-fao56-water-stress`) ; implémentation complète et amendement `1A-i`/`2A`/`3A`/`4A` fusionnés dans `refactor/v2.0.0` via PR #364 (`bb2589866ed67e89ba70f2a0e6e01dda277cba65`, tête revue `e3fe89e96e02cec71ecf0224452bbb14f5320639`, `17/17` contrôles CI bloquants verts).
