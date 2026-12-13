# ADR-0006 - Langue du code, des docstrings et de la documentation technique (D8)

- **Statut :** Accepted
- **Date :** 2026-12-13
- **Décision liée :** D8 (issue du constat bloquant `SPEC-002` de P0.7)
- **Décideur(s) :** Mainteneur (décision explicite du 2026-12-13)
- **Exigences / UC concernés :** `CC-11`, `UC-9`

## Contexte

Lors de la revue P0.7, une contradiction bloquante (`SPEC-002`) a été identifiée entre `REACTORISATION.md` (anglais partout pour le code, les docstrings, commentaires et documentation technique) et `.agents/rules/rule.md` (docstrings et documentation en français).

## Problème à résoudre

Quelle langue appliquer de manière uniforme aux docstrings, commentaires, messages d'erreur et documentation technique de KadiPy `2.0.0` ?

## Options examinées

1. **Option A (retenue) : anglais pour tout le code, les commentaires, les docstrings (style Google), les messages d'erreur et la documentation technique v2.0.0 ; français autorisé pour les documents de pilotage, d'audit et de spécification interne.**
2. **Option B : code anglais avec docstrings et documentation en français.**

## Décision

**Décision acceptée :** retenir l'**Option A** et aligner `.agents/rules/rule.md` sur les règles de KadiPy v2.0.0.

## Justification

Assure la cohérence avec `CC-11`, facilite l'adoption internationale et supprime toute ambiguïté pour les outils de contrôle (`ruff`, `interrogate`, doctests) dès la Phase 1.

## Conséquences positives

- Uniformité complète de la base de code et de l'API publique.
- Alignement entre `REACTORISATION.md` et `.agents/rules/rule.md`.

## Conséquences négatives et compromis

- Nécessite la réécriture en anglais des docstrings et de la documentation utilisateur en Phase 6.

## Impacts sur l'API, la configuration et la migration

- `.agents/rules/rule.md` mis à jour le 2026-12-13.

## Actions de suivi

- Appliquer la règle dans toutes les PR à partir de la Phase 1.

## Références

- [requirements-review.md](../audit/specifications/requirements-review.md) (`SPEC-002`)
- [rule.md](../../.agents/rules/rule.md)

