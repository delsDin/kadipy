# Compte rendu de revue et d'approbation des spécifications - KadiPy 2.0.0 (P0.7 / P0.8)

> **Date :** 2026-12-13  
> **Branche :** `refactor/v2.0.0`  
> **Statut de sortie Phase 0 :** `approved` (périmètre Phase 0 validé ; tous les constats P0/P1 résolus ; décisions `D1` à `D5` et `D8` acceptées en ADR)

---

## 1. Versions approuvées des documents de spécification

| Document | Chemin | Empreinte SHA-256 | Statut éditorial |
|---|---|---|---|
| Plan de refactorisation | `docs/specifications/REACTORISATION.md` | `7bdf1ebeef642b343bf988d42ebc803a39d76336da28066757e5bb870754f928` | Approuvé (Phase 0) |
| Catalogue des exigences | `docs/specifications/EXIGENCE.md` | `eab760e697599977891966a9fadc8f4bd5dfbbe28219d2a6ae353f2e737f1a9c` | Approuvé (Phase 0) |
| Cas d'utilisation | `docs/specifications/USE-CASE.md` | `9071ad8b78f0b82e5c4cfca0950b9cf149d36409ebe99bf61196a22a1eb21351` | Approuvé (Phase 0) |

Aucune modification n'a été appliquée au code ni au worktree `../kadipy-v1.2.2-baseline/`.

---

## 2. Résolution des constats P0/P1 et décisions d'architecture (2026-12-13)

- **Décisions d'architecture acceptées (`docs/adr/`) :**
  - `D1` (`ADR-0001`) : dépôt `delsDin/kadipy`, distribution PyPI `kadipy`, import Python `kadi`.
  - `D2` (`ADR-0002`) : module `kadi.io` (toujours qualifié).
  - `D3` (`ADR-0003`) : module **`kadi.processing`** (propagé dans toutes les spécifications et la matrice).
  - `D4` (`ADR-0004`) : rupture assumée en v2.0.0 sans shims, `docs/migration.md` obligatoire avant publication.
  - `D5` (`ADR-0005`) : `requires-python = ">=3.12"` (cible `3.12`, `3.13`, `3.14`, `3.15`, `3.16`).
  - `D8` (`ADR-0006`) : anglais pour le code, les commentaires, les docstrings et la documentation technique v2.0.0 (`.agents/rules/rule.md` aligné).
- **Constats P0 résolus (2/2) :** `SPEC-002` (`D8`), `SPEC-005` (`Protocol RainForecast`).
- **Constats P1 résolus (6/6) :** `SPEC-001`, `SPEC-003`, `SPEC-004`, `SPEC-007`, `SPEC-011`, `SPEC-012`.

---

## 3. Gates et points ouverts planifiés pour les phases suivantes

- **Gates d'architecture ouverts :** `D6` (extra CHIRPS `geo`, gate avant Phase 4) et `D7` (prévision des prix expérimentale, gate avant Phase 5) dans `docs/adr/README.md`.
- **Constats P2 / P3 non bloquants :** `SPEC-006`, `SPEC-008`, `SPEC-009`, `SPEC-010`, `SPEC-013`, `SPEC-014` (à traiter au fil des phases concernées).
- **Validations experts et utilisateurs (planifiées avant Phases 3 à 5) :** `DE-1` à `DE-7` et `QU-1` à `QU-5`.

---

## 4. Approbation formelle

| Rôle | Décision | Date | Portée / réserves |
|---|---|---|---|
| Mainteneur | **Approuvé** | 2026-12-13 | Spécifications Phase 0, P0/P1 et `ADR-0001` à `ADR-0006` (`D1`-`D5`, `D8`) acceptés ; `D6`/`D7` en gates Phases 4 et 5 |
| Expert agronomie / climat | Planifié avant Phase 4 | - | `DE-1`, `DE-2`, `DE-3`, `DE-6` |
| Expert économie / post-récolte | Planifié avant Phase 5 | - | `DE-5`, `DE-7` |
| Représentants utilisateurs | Planifié avant Phases 3 à 5 | - | `QU-1` à `QU-5` |
