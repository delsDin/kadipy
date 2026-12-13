# ADR-0003 - Nom et périmètre du module de préparation des données (D3)

- **Statut :** Accepted
- **Date :** 2026-12-13
- **Décision liée :** D3
- **Décideur(s) :** Mainteneur (décision explicite du 2026-12-13)
- **Exigences / UC concernés :** `FR-DA-01` à `FR-DA-44`, `CC-11`, `UC-1`, `UC-7`, `UC-10`

## Contexte

En KadiPy `v1.2.2`, le module de préparation de données s'appelait `kadi.kidas` (acronyme interne peu explicite pour un nouvel utilisateur) et mélangeait sources de données (`kidas.sources`), cache (`kidas.cache`), nettoyage, normalisation et validation.

## Problème à résoudre

Quel nom anglais clair donner au module remplaçant `kadi.kidas` et comment délimiter strictement sa frontière avec `kadi.io` ?

## Options examinées

1. **Option A (proposition initiale) : `kadi.data`.**
   - Avantages : court et familier.
   - Inconvénients : terme générique susceptible d'être confondu avec des jeux de données statiques embarqués ou des tables de référence, plutôt qu'avec des opérations de transformation.
2. **Option B (retenue) : `kadi.processing`.**
   - Avantages : exprime explicitement le rôle de traitement et de préparation des données en mémoire (`kadi.processing.clean`, `kadi.processing.validate`, `kadi.processing.normalize`, `kadi.processing.Pipeline`), sans abréviation et sans ambiguïté avec des fichiers de données.
   - Inconvénients : nom légèrement plus long que `data`.

## Décision

**Décision acceptée (Option B) :** nommer le module **`kadi.processing`** avec un périmètre strict :
- `kadi.processing` regroupe uniquement la transformation, le contrôle qualité, la normalisation en mémoire (`clean`, `validate`, `normalize`, `crops`) et l'orchestration déclarative (`pipeline`).
- Chaque fonction de `kadi.processing` est pure (ne modifie pas en place le `DataFrame` reçu).
- Toute lecture/écriture de fichiers ou d'API appartient exclusivement à `kadi.io` (`kadi.processing -> kadi.io, kadi.errors`).
- Les identifiants d'exigences existants `FR-DA-*` sont conservés tels quels pour préserver la stabilité des identifiants et la traçabilité.

## Justification

`kadi.processing` lève toute ambiguïté entre « données stockées » et « traitement des données », respecte la règle de nommage sans abréviation et clarifie la séparation de responsabilités avec `kadi.io`.

## Conséquences positives

- Séparation sémantique immédiate : `kadi.io` (lecture/écriture) vs `kadi.processing` (nettoyage, validation, normalisation, pipeline).
- Suppression de l'acronyme opaque `kidas` et de la dépendance inversée constatée en v1.2.2.

## Conséquences négatives et compromis

- Rupture de nom par rapport à `kadi.kidas` (couverte par `docs/migration.md`, voir ADR-0004) et propagation du nom `kadi.processing` dans `REACTORISATION.md`, `EXIGENCE.md` et `USE-CASE.md`.

## Impacts sur l'API, la configuration et la migration

- Remplace `kadi.kidas` (et la proposition initiale `kadi.data`) dans toute l'architecture, la documentation, les tests et les notebooks.
- Règle `import-linter` dédiée en Phase 1 : `kadi.processing -> kadi.io, kadi.errors`.

## Actions de suivi

- Propager `kadi.processing` dans `REACTORISATION.md`, `EXIGENCE.md`, `USE-CASE.md` et `traceability-matrix.csv` (fait en P0.8).

## Références

- [REACTORISATION.md](../specifications/REACTORISATION.md) (sections 3.2, 3.3, 3.5 et 12)
- [EXIGENCE.md](../specifications/EXIGENCE.md) (section 4, `FR-DA-*`)
- [ADR-0002](./ADR-0002-io-module-name.md)
- [ADR-0004](./ADR-0004-v1-api-compatibility-policy.md)
