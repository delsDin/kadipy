# CR-0001 (`DC-WE-01`) - Remplacer la boîte englobante provisoire du Bénin par le polygone national ADM0 UN SALB / HDX

- **Statut :** Implemented *(normatif appliqué PR #354 `e201b04` ; implémentation code T2 fusionnée PR #355 `34a5960`, CI `17/17` verte sur `442d65b`)*
- **Date de création :** 2026-12-27
- **Auteur :** Mainteneur (`@delsDin`) avec assistance agent de développement
- **Décideur :** Mainteneur (`@delsDin`)
- **Type de changement :** Exigence / Architecture / Données de référence spatiales
- **Références liées :** `DC-WE-01`, `DE-1`, `DE-1-A`, `FR-WE-02`, `FR-WE-70`, `FR-DA-22`, `CC-07`, `UC-2`, `UC-E2-a`, `ADR-0010`, PR #352 (`c75576b`), PR #353 (`ab50bf8`)

## 1. Besoin et justification

### Faits vérifiés dans le dépôt

1. Dans `docs/specifications/EXIGENCE.md` (§1, ligne 24), la définition initiale de la « Zone d'étude » reposait sur une boîte englobante rectangulaire provisoire (`latitude 6,0° à 12,5° N`, `longitude 0,7° à 3,9° E`) explicitement marquée comme en attente de confirmation (`DE-1`).
2. L'audit T0 (`docs/audit/phase-4/t0-audit-initial.md` et `weather-requirements-tests-matrix.csv`) a démontré qu'aucune boîte englobante rectangulaire (ni l'historique `[2,5..12,5 x -1,5..4,0]`, ni la provisoire `[6,0..12,5 x 0,7..3,9]`) ne permet de rejeter des localités étrangères limitrophes exigées par `FR-WE-02`, notamment Lomé (`6,13° N, 1,22° E`), Aného, Badagry, Lagos, Gaya ou Diapaga.
3. En Phase 4 T1 (`docs/audit/phase-4/t1-decisions-and-contracts-review.md` §3 et `docs/specifications/contracts/weather-contracts.md` §4.1), le mainteneur a approuvé l'orientation **`DE-1-A`** : polygone national administratif ADM0 complet non simplifié UN SALB / HDX `cod-ab-ben` (`ben_admin0.geojson`, `CRS84`, licence `CC BY 3.0 IGO`, `8 864` sommets, aire `115 436,09 km^2`), compilé hors ligne dans un module interne de constantes Python pures `kadi/weather/_benin_boundary.py` et évalué par un prédicat Python pur `covers` sans tampon (`0 deg`) et sans dépendance `shapely`.
4. Ce choix satisfait simultanément `FR-WE-02` (rejet exact hors territoire), `FR-WE-70` (zéro lecture/écriture fichier dans `Location(...)` et `Weather(...)`), `CC-07` (zéro I/O à l'import) et `ADR-0010` (aucune dépendance `geo` / `shapely` en installation de base).

## 2. Comportement actuel vs comportement proposé

- **Comportement actuel (`EXIGENCE.md` avant CR-0001) :** la zone d'étude est définie par une boîte englobante rectangulaire provisoire (`6,0° à 12,5° N`, `0,7° à 3,9° E`) ; `Location` dans v1.2.2 lit `CONFIG["weather"]["gps_validation_bbox"]` depuis `kadi._legacy.config` et lève `LocationError`.
- **Comportement proposé (`CR-0001` / `DC-WE-01`) :** la zone d'étude normative est le territoire national du Bénin défini par le polygone ADM0 complet non simplifié UN SALB / HDX `cod-ab-ben` (`CRS84`, `CC BY 3.0 IGO`), évalué par le prédicat `covers` en Python pur sans tampon ni `shapely` ; toute coordonnée hors territoire lève `kadi.errors.ValidationError` en citant l'argument (`lat` ou `lon`) et la contrainte territoriale béninoise WGS84.

## 3. Périmètre exact et fichiers concernés

- **Documents normatifs et traçabilité mis à jour par cette CR :**
  - `docs/specifications/EXIGENCE.md` (§1 `Zone d'étude`, §5.1 `FR-WE-02`, §8 `DE-1`)
  - `docs/specifications/USE-CASE.md` (`UC-2` préconditions, étape 1 et cas d'erreur `UC-E2-a`)
  - `docs/audit/specifications/traceability-matrix.csv` (`FR-WE-02`)
- **Documents de gouvernance et suivi synchronisés :**
  - `docs/changes/README.md`
  - `docs/audit/specifications/decision-register.md` (`DE-1`)
  - `docs/specifications/contracts/weather-contracts.md` (en-tête et §19.1)
  - `docs/audit/phase-4/t1-decisions-and-contracts-review.md` (§9)
  - `docs/process/phase-4/00-phase-4-kadi-weather-plan.md` et `03-plan-t2-localisation-configuration-meteo-kadi-weather.md`
- **Implémentation cible (lot T2 ultérieur, hors cette PR documentaire) :**
  - `kadi/weather/_benin_boundary.py` (généré hors ligne), `kadi/weather/location.py`, tests unitaires/propriétés/sécurité T2.
- **Alignement ultérieur planifié (hors T2) :** `kadi.processing.check_coordinates` (`FR-DA-22`).

### Empreintes SHA-256 des documents normatifs

| Document | SHA-256 avant `CR-0001`/`CR-0002` | SHA-256 après `CR-0001`/`CR-0002` |
|---|---|---|
| `docs/specifications/EXIGENCE.md` | `8b256990313e64790027f33f6ae94f3abe87d376f0f53cc72701c703e5f0eb36` | `5ff2d59c6d527e3be12f8f3da0fd07fdec7c33d38ed8fef87563f81d0fe0721f` |
| `docs/specifications/USE-CASE.md` | `d74f0ff24718d17e5069771993f0bb15f814722b18edb77b9d3f9149c8715a16` | `7bb366fbd9bdb3733745514dff623fac2d9f731a9495f02d7a0405d602b24b6f` |

*(Le compte rendu historique de Phase 0 `docs/audit/specifications/specification-approval.md` du `2026-12-13` est conservé intact.)*

## 4. Analyse d'impact

| Domaine | Impact évalué | Mesure prévue |
|---|---|---|
| API publique et signatures | Mineur (changement d'exception v1 `LocationError` -> v2 `ValidationError` déjà prévu par `FR-WE-02` et `ADR-0004`) | Signatures `Location(lat, lon, name=None)` inchangées |
| Comportement métier / scientifique | Précision territoriale réelle (rejet exact de Lomé, Aného, Badagry, Lagos, Gaya, Diapaga et golfe de Guinée) | Tests contre 37 points témoins et parité `0` divergence avec `shapely.covers()` en validation hors ligne (`OR-WE-01`) |
| Données de référence et oracles (`tests/reference/`) | Aucun oracle gelé v1.2.2 modifié | Nouvel oracle indépendant `OR-WE-01` en T2 |
| Dépendances (`pyproject.toml`, `uv.lock`) | Aucune nouvelle dépendance (`0` `shapely` en base) | Prédicat Python pur + constantes compilées dans `_benin_boundary.py` |
| Tests et couverture (`pytest`, `mypy`, `ruff`, `import-linter`) | Nouveaux tests unitaires, de propriétés et d'absence d'I/O en T2 | Vérifiés dans la PR d'implémentation T2 |
| Sécurité et secrets (`gitleaks`, permissions CI) | Aucun secret ni accès réseau au runtime | Zéro lecture disque/réseau au constructeur (`FR-WE-70`) et à l'import (`CC-07`) |
| Documentation et matrice de traçabilité | Mise à jour de `EXIGENCE.md`, `USE-CASE.md`, `traceability-matrix.csv` et registres Phase 4 | Effectuée dans cette PR avant démarrage du code T2 ; attribution `CC BY 3.0 IGO` portée dans `_benin_boundary.py` |

## 5. Risques et alternatives examinées

- **Alternatives écartées :**
  - `DE-1-B` (`shapely` en dépendance de base) : écartée car contredit `ADR-0010` (installation de base légère sans `geo`).
  - `DE-1-C` (boîte englobante rectangulaire) : écartée car incapable de satisfaire `FR-WE-02` sur les villes frontalières étrangères (Lomé, Badagry, Gaya).
  - Fichier GeoJSON lu à l'exécution : écarté car violerait `FR-WE-70` (zéro lecture disque au constructeur).
- **Risques identifiés et atténuation :**
  - Inversion d'axes `(lon, lat)` vs `(lat, lon)` : tests explicites sur coordonnées inversées de Cotonou (`(2.4183, 6.3654)`) et validation contre `OR-WE-01`.
  - Suivi expert externe : la consultation directe d'un géomaticien sur un éventuel export IGN Bénin reste explicitement consignée comme **suivi optionnel en attente** et n'est pas présentée comme réalisée.

## 6. Plan de vérification avant intégration

- [x] `git diff --check`
- [x] `uv lock --check` (aucune dépendance modifiée)
- [x] `uv run --locked lint-imports`
- [x] `uv run --locked ruff check <cibles>` et `ruff format --check <cibles>` (vérifiés localement sur le code T2)
- [x] `uv run --locked mypy <cibles>` (vérifié localement en strict sur le code T2)
- [x] `uv run --locked python -m pytest <tests_concernés>` (vérifié localement sur les tests T2, dont `OR-WE-01`)
- [x] Mise à jour des documents normatifs (`EXIGENCE.md`, `USE-CASE.md`) et de la matrice de traçabilité (`traceability-matrix.csv`)

## 7. Décision du mainteneur

- **Décision :** Approuvé
- **Date :** 2026-12-27
- **Conditions ou commentaires :** Orientation `DE-1-A` validée en T1 puis approuvée formellement le `2026-12-27` pour application normative avant démarrage du code T2. Le suivi géomaticien reste explicitement ouvert et optionnel ; l'alignement ultérieur de `kadi.processing.check_coordinates` (`FR-DA-22`) reste hors périmètre T2.
- **PR / Commit d'implémentation :** Application normative PR #354 (`e201b04`) ; implémentation code T2 fusionnée dans `refactor/v2.0.0` via PR #355 (`34a5960afe84c2bef6c9ed0977601ed36a734c23`, tête `442d65b`).
