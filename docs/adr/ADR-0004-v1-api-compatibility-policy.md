# ADR-0004 - Politique de compatibilité entre l'API v1.x et v2.0.0 (D4)

- **Statut :** Accepted
- **Date :** 2026-12-13
- **Décision liée :** D4
- **Décideur(s) :** Mainteneur (décision explicite du 2026-12-13)
- **Exigences / UC concernés :** `CC-01` à `CC-15`, `UC-9`

## Contexte

KadiPy `v1.2.2` accumule des shims `__getattr__`, des tables `_DEPRECATED`, des signatures bilingues français/anglais, des `**kwargs` permissifs et des replis silencieux vers des données simulées. KadiPy `v2.0.0` change la quasi-totalité des noms publics, impose l'anglais partout, remplace les dictionnaires par des dataclasses typées et supprime tout repli silencieux.

## Problème à résoudre

Faut-il maintenir une couche de compatibilité ascendante (alias et shims dépréciés) dans KadiPy `2.0.0`, ou assumer une rupture franche de version majeure accompagnée d'un guide de migration ?

## Options examinées

1. **Option A (proposition initiale) : aucune compatibilité ascendante en v2.0.0, avec un guide de migration complet (`docs/migration.md`).**
   - Avantages : base de code propre sans shims `__getattr__`, respect immédiat de `CC-11` (anglais uniquement) et `CC-01` (aucun repli silencieux), coût de maintenance réduit.
   - Inconvénients : les scripts v1.x doivent être adaptés lors de la montée en version majeure.
2. **Option B : conserver des alias et adaptateurs v1.x avec `DeprecationWarning` jusqu'en v3.0.**
   - Avantages : transition plus douce pour des scripts existants.
   - Inconvénients : maintient du code bilingue, des signatures incompatibles avec les nouveaux contrats typés et un risque de réintroduire des replis silencieux ou des tests couplés aux anciens shims.

## Décision

**Décision acceptée (Option A) :**
- KadiPy `2.0.0` est une version majeure (SemVer) avec changements incompatibles assumés.
- Aucune compatibilité ascendante automatique avec v1.x n'est maintenue dans le code v2.0.0 (suppression de tous les `_DEPRECATED` et shims `__getattr__`).
- Le guide `docs/migration.md`, partant des API réellement publiées en `v1.2.2`, est un **livrable obligatoire** avant la publication de `v2.0.0`.
- La branche `v1.2.x` peut recevoir des correctifs critiques si nécessaire, indépendamment de v2.0.0.

## Justification

Conserver une couche de compatibilité pour une réécriture complète où les types de retour, les exceptions et la politique de simulation changent fondamentalement coûte plus cher en maintenance et en complexité que de fournir une migration claire vers une API saine.

## Conséquences positives

- Code source minimal, lisible et strictement typé (`mypy --strict`).
- Zéro ambiguïté sur la façon unique de réaliser chaque tâche.

## Conséquences négatives et compromis

- Les utilisateurs de v1.2.2 doivent suivre `docs/migration.md` pour migrer vers v2.0.0.

## Impacts sur l'API, la configuration et la migration

- Suppression de toutes les tables de dépréciation en Phase 7 (ou dès la réécriture par module).
- Obligation de livrer `docs/migration.md` avec exemples avant/après basés sur `v1.2.2`.

## Actions de suivi

- Rédiger `docs/migration.md` en Phase 7 (critère de sortie release).

## Références

- [REACTORISATION.md](../specifications/REACTORISATION.md) (sections 1.2, 3.5, 7 et 12)
- [ADR-0001](./ADR-0001-package-and-import-names.md)
- [ADR-0003](./ADR-0003-data-module-name.md)

