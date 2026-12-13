# Compte rendu de revue et d'approbation des spécifications - KadiPy 2.0.0 (P0.7)

> **Date :** 2026-12-13  
> **Branche :** `refactor/v2.0.0`  
> **Statut de sortie P0.7 :** `ready_for_approval` (tous les constats bloquants P0 et importants P1 sont résolus ; en attente de validation formelle finale et des arbitrages D1-D7 / experts par phase)

---

## 1. Versions candidates des documents examinés

| Document | Chemin | Empreinte SHA-256 (version révisée) | Statut éditorial |
|---|---|---|---|
| Plan de refactorisation | `docs/specifications/REACTORISATION.md` | `4f3f19c57bee3c7bb9fbba87a62fd01fad54a17fed941fd4186d6079ed66e3ad` | Candidat révisé (`ready_for_approval`) |
| Catalogue des exigences | `docs/specifications/EXIGENCE.md` | `1288e0cc9a9f7ae6142bf52c9517324a2f45e5fdb1e3ac3a9e2665966d02c65f` | Candidat révisé (`ready_for_approval`) |
| Cas d'utilisation | `docs/specifications/USE-CASE.md` | `2ff23258a99f29c5716da928ecef1ce582bee0cd9923b8b9657591ac48d59a8d` | Candidat révisé (`ready_for_approval`) |

Aucune modification n'a été appliquée au code ni au worktree `../kadipy-v1.2.2-baseline/`.

---

## 2. Résolution des constats P0 et P1 (arbitrages du 2026-12-13)

- **P0 résolus (2/2) :**
  - `SPEC-002` / `D8` : `.agents/rules/rule.md` aligné sur les règles v2.0.0 (anglais pour le code, les docstrings, les commentaires, les messages d'erreur et la documentation technique ; français conservé pour le pilotage interne).
  - `SPEC-005` : contrat `Protocol RainForecast` spécifié dans `EXIGENCE.md` (`FR-MA-39`, `FR-MA-62`) et `USE-CASE.md` (`UC-5`) : `rain_probability(days: int = 1) -> RainProbabilityResult` avec `tomorrow: float` dans `[0.0, 1.0]`, sans repli silencieux.
- **P1 résolus (6/6) :**
  - `SPEC-001` : périmètre harmonisé (`EXIGENCE.md` porte les 176 exigences ; la bibliothèque couvre `UC-1` à `UC-10` définis dans `USE-CASE.md`, avec `UC-1` à `UC-5` comme noyau de référence Phase 0).
  - `SPEC-003` : mention « prix de carburant de repli » retirée de `REACTORISATION.md` section 3.10 ; aucun prix par défaut imposé (`FR-MA-34`, `FR-MA-35`).
  - `SPEC-004` : `FR-WE-62` aligné sur McKee et al. (1993) avec bornes semi-ouvertes sans chevauchement (`wet >= 1,0`, `normal [-1,0 ; 1,0[`, `moderate [-1,5 ; -1,0[`, `severe [-2,0 ; -1,5[`, `extreme < -2,0`, confirmation finale en `DE-2`).
  - `SPEC-007` : comptage de `EXIGENCE.md` section 11 corrigé (176 exigences exactes) et couverture unitaire/intégration dédiée formalisée en section 9 pour les 37 exigences hors UC ; `traceability-matrix.csv` régénérée.
  - `SPEC-011` : `FR-MA-50` à `FR-MA-53` rattachées à `UC-4` et fenêtre d'historique clarifiée (90 jours journaliers vs 24 mois pour séries mensuelles HAPI/WFP afin d'atteindre 20 observations).
  - `SPEC-012` : cas d'erreur `UC-E5-e` (`FR-MA-35`, carburant non configuré -> `ConfigurationError`) ajouté à `UC-5` et `UC-E5-b` corrigé vers la table des pertes de qualité (`FR-MA-36`).

---

## 3. Points restants (non bloquants pour l'entrée en Phase 1)

- **Constats P2 / P3 reportés à la passe éditoriale ou aux phases concernées :** `SPEC-006`, `SPEC-008`, `SPEC-009`, `SPEC-010`, `SPEC-013`, `SPEC-014`.
- **Décisions d'architecture à consigner en ADR (`docs/adr/`) :** `D1` à `D7` (proposées) et `D8` (approuvée).
- **Consultations experts / utilisateurs (planifiées avant Phases 3 à 5) :** `DE-1` à `DE-7` et `QU-1` à `QU-5`.

---

## 4. Approbation formelle

| Rôle | Nom | Décision | Date | Réserves |
|---|---|---|---|---|
| Mainteneur | À compléter | En attente (`ready_for_approval`) | 2026-12-13 | `D8` et P0/P1 validés ; `D1`-`D7` à confirmer en ADR |
| Expert agronomie / climat | À compléter | En attente | - | `DE-1`, `DE-2`, `DE-3`, `DE-6` |
| Expert économie / post-récolte | À compléter | En attente | - | `DE-5`, `DE-7` |
| Représentants utilisateurs | À compléter | En attente | - | `QU-1` à `QU-5` |
