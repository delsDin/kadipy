# CR-0002 (`DC-WE-02`) - Introduire le régime agroclimatique `transitional` pour la zone `centre`

- **Statut :** Implemented *(normatif appliqué dans `EXIGENCE.md`, `USE-CASE.md` et `traceability-matrix.csv` via PR #354 `e201b04` ; `Location` implémentée en T2 PR #355 `34a5960` ; `season` implémentée en T5 PR #362 `f5aa204`, `17/17` contrôles CI bloquants verts sur `18aca98` ; suivi agronome/climatologue externe maintenu `pending`)*
- **Date de création :** 2026-12-27
- **Auteur :** Mainteneur (`@delsDin`) avec assistance agent de développement
- **Décideur :** Mainteneur (`@delsDin`)
- **Type de changement :** Exigence / Comportement scientifique
- **Références liées :** `DC-WE-02`, `DE-2`, `DE-2A-2`, `FR-WE-03`, `FR-WE-31`, `FR-WE-32`, `UC-2`, `A1`, PR #352 (`c75576b`), PR #353 (`ab50bf8`)

## 1. Besoin et justification

### Faits vérifiés dans le dépôt

1. Dans `docs/specifications/EXIGENCE.md` (§1 ligne 29 et §5.1 `FR-WE-03`), seules deux valeurs de régime pluviométrique étaient listées (`bimodal` et `unimodal`), tandis que la zone agroclimatique comprenait trois classes latitudinales (`south` : `lat < 7,5° N`, `centre` : `7,5 <= lat < 9,0° N`, `north` : `lat >= 9,0° N`).
2. Climatologiquement, la bande centrale du Bénin (nord du Zou / Collines, `7,5° N` à `9,0° N`, Yabi & Afouda 2012) constitue une zone de transition dont la deuxième saison pluvieuse est fréquemment atténuée ou absente selon les années ; l'assimiler à un régime `bimodal` strict masque cette réalité agroclimatique.
3. En Phase 4 T1 (`docs/audit/phase-4/t1-decisions-and-contracts-review.md` §4 et `docs/specifications/contracts/weather-contracts.md` §4.2, §10), le mainteneur a approuvé l'option **`DE-2A-2`** :
   - `lat < 7.5` -> `zone="south"`, `regime="bimodal"` ;
   - `7.5 <= lat < 9.0` -> `zone="centre"`, `regime="transitional"` ;
   - `lat >= 9.0` -> `zone="north"`, `regime="unimodal"`.
   - En phénologie (`FR-WE-31`, lot T5), les régimes `bimodal` et `transitional` utilisent tous deux Walter-Anyadike cumulatif progressif sur les deux fenêtres (`S1` janvier-juillet, `S2` août-décembre), avec `onset_2=None` explicitement autorisé lorsque la seconde saison ne se déclenche pas (`FR-WE-32`).

## 2. Comportement actuel vs comportement proposé

- **Comportement actuel (`EXIGENCE.md` et `USE-CASE.md` avant CR-0002) :** `FR-WE-03` ne prévoit que `bimodal` et `unimodal` ; `FR-WE-31` et `UC-2` ne mentionnent que les zones bimodales pour Walter-Anyadike ; le code v1.2.2 renvoie les zones en français (`Sud`, `Centre`, `Nord`) et associe `Centre` à `bimodal`.
- **Comportement proposé (`CR-0002` / `DC-WE-02`) :** `Location` détermine statiquement et de manière déterministe `zone` dans `("south", "centre", "north")` et `regime` dans `("bimodal", "transitional", "unimodal")` selon les seuils `7.5° N` et `9.0° N` ; `onset` applique Sivakumar pour `unimodal` et Walter-Anyadike cumulatif progressif pour `bimodal` et `transitional` (avec `onset_2=None` autorisé).

## 3. Périmètre exact et fichiers concernés

- **Documents normatifs et traçabilité mis à jour par cette CR :**
  - `docs/specifications/EXIGENCE.md` (§1 `Régime bimodal / transitionnel / unimodal`, §5.1 `FR-WE-03`, §5.4 `FR-WE-31`, §8 `DE-2`)
  - `docs/specifications/USE-CASE.md` (`UC-2` étapes 1 et 2, scénario alternatif `A1`)
  - `docs/audit/specifications/traceability-matrix.csv` (`FR-WE-03`, `FR-WE-31`)
- **Documents de gouvernance et suivi synchronisés :**
  - `docs/changes/README.md`
  - `docs/audit/specifications/decision-register.md` (`DE-2`)
  - `docs/specifications/contracts/weather-contracts.md` (en-tête et §19.1)
  - `docs/audit/phase-4/t1-decisions-and-contracts-review.md` (§9)
  - `docs/process/phase-4/00-phase-4-kadi-weather-plan.md` et `03-plan-t2-localisation-configuration-meteo-kadi-weather.md`
- **Implémentation cible (hors cette PR documentaire) :**
  - Lot T2 : `kadi/weather/location.py` (`AgroclimaticZone`, `RainfallRegime`, classification statique, `OR-WE-02`)
  - Lot T5 : `kadi/weather/season.py` (`onset`, `cessation`, `OR-WE-04`)

### Empreintes SHA-256 des documents normatifs

| Document | SHA-256 avant `CR-0001`/`CR-0002` | SHA-256 après `CR-0001`/`CR-0002` |
|---|---|---|
| `docs/specifications/EXIGENCE.md` | `8b256990313e64790027f33f6ae94f3abe87d376f0f53cc72701c703e5f0eb36` | `5ff2d59c6d527e3be12f8f3da0fd07fdec7c33d38ed8fef87563f81d0fe0721f` |
| `docs/specifications/USE-CASE.md` | `d74f0ff24718d17e5069771993f0bb15f814722b18edb77b9d3f9149c8715a16` | `7bb366fbd9bdb3733745514dff623fac2d9f731a9495f02d7a0405d602b24b6f` |

*(Le compte rendu historique de Phase 0 `docs/audit/specifications/specification-approval.md` du `2026-12-13` est conservé intact.)*

## 4. Analyse d'impact

| Domaine | Impact évalué | Mesure prévue |
|---|---|---|
| API publique et signatures | Ajout de la valeur littérale `"transitional"` dans `RainfallRegime = Literal["bimodal", "transitional", "unimodal"]` | Déjà contractualisé dans `weather-contracts.md` (§2.4, §4.2) ; correspondance v1->v2 à documenter dans `docs/migration.md` |
| Comportement métier / scientifique | Classification statique fidèle à la zone de transition centrale du Bénin ; distinction claire entre zonage statique et climatologie observée | Tests paramétrés autour de `7.5° N` et `9.0° N` (`OR-WE-02`) et série transitionnelle en T5 (`OR-WE-04`) |
| Données de référence et oracles (`tests/reference/`) | Aucun oracle gelé v1.2.2 modifié | Nouveaux oracles `OR-WE-02` (T2) et `OR-WE-04` (T5) |
| Dépendances (`pyproject.toml`, `uv.lock`) | Aucune | Aucune |
| Tests et couverture (`pytest`, `mypy`, `ruff`, `import-linter`) | Nouveaux tests unitaires et de propriétés en T2 et T5 | Vérifiés dans les PR d'implémentation T2 et T5 |
| Sécurité et secrets (`gitleaks`, permissions CI) | Aucun | Calcul purement déterministe sur la latitude |
| Documentation et matrice de traçabilité | Mise à jour de `EXIGENCE.md`, `USE-CASE.md`, `traceability-matrix.csv` et registres Phase 4 | Effectuée dans cette PR avant démarrage du code T2 |

## 5. Risques et alternatives examinées

- **Alternatives écartées :**
  - `DE-2A-1` (maintenir 2 régimes en rattachant `centre` à `bimodal`) : écartée car masque l'incertitude de la seconde saison en zone centrale.
  - Classification dynamique à partir de données réseau dans `Location` : écartée car violerait `FR-WE-70` et mélangerait localisation statique et analyse de séries.
- **Risques identifiés et atténuation :**
  - Confusion entre zonage latitudinal statique (`Location.zone`/`Location.regime`) et détection empirique de saison : docstrings explicites et tests de contrat en T2 et T5.
  - Validation externe : l'avis direct d'un agronome / climatologue béninois sur `DE-2` reste explicitement maintenu **`pending`** et suivi avant les lots scientifiques T5 et T7.

## 6. Plan de vérification avant intégration

- [x] `git diff --check`
- [x] `uv lock --check` (aucune dépendance modifiée)
- [x] `uv run --locked lint-imports`
- [x] `uv run --locked ruff check <cibles>` et `ruff format --check <cibles>` (vérifiés en CI pour `location.py` PR #355 `34a5960` et `season.py` PR #362 `f5aa204`)
- [x] `uv run --locked mypy <cibles>` (vérifiés en CI strict pour `location.py` PR #355 `34a5960` et `season.py` PR #362 `f5aa204`)
- [x] `uv run --locked python -m pytest <tests_concernés>` (`OR-WE-02` vérifié en CI T2 PR #355 `34a5960` ; `OR-WE-04` vérifié en CI T5 PR #362 `f5aa204`)
- [x] Mise à jour des documents normatifs (`EXIGENCE.md`, `USE-CASE.md`) et de la matrice de traçabilité (`traceability-matrix.csv`)

## 7. Décision du mainteneur

- **Décision :** Approuvé
- **Date :** 2026-12-27
- **Conditions ou commentaires :** Orientation `DE-2A-2` validée en T1 puis approuvée formellement le `2026-12-27` pour application normative avant démarrage du code T2. La validation externe agronome / climatologue reste explicitement en attente et suivie avant T5 et T7.
- **PR / Commit d'implémentation :** Application normative PR #354 (`e201b04`), `Location` implémentée en T2 PR #355 (`34a5960`, tête `442d65b`), `season` implémentée en T5 PR #362 (`f5aa204`, tête `18aca98`).
