# ADR-0002 - Nom et namespace du module d'entrées-sorties (D2)

- **Statut :** Accepted
- **Date :** 2026-12-13
- **Décision liée :** D2
- **Décideur(s) :** Mainteneur (décision explicite du 2026-12-13)
- **Exigences / UC concernés :** `FR-IO-01` à `FR-IO-52`, `CC-11`, `UC-1`, `UC-6`, `UC-7`, `UC-10`

## Contexte

Dans KadiPy `v1.2.2`, `kadi.io` existait déjà comme façade mais importait depuis `kadi.kidas.sources`, inversant le sens de dépendance souhaité. En v2.0.0, la couche d'entrées-sorties devient un module racine sans dépendance interne (`kadi.io -> stdlib et tiers uniquement`), regroupant `csv`, `excel`, `json`, `netcdf` et `api`.

## Problème à résoudre

Le nom `kadi.io` comporte-t-il un risque de confusion ou de masquage avec le module standard Python `io`, ou doit-il être renommé en `kadi.files` ?

## Options examinées

1. **Option A (proposition initiale) : conserver le nom `kadi.io`.**
   - Avantages : standard dans l'écosystème scientifique Python (`scipy.io`, `pandas.io`, `skimage.io`), couvre à la fois les fichiers locaux et les API distantes (`io.api`), déjà présent en v1.2.2.
   - Inconvénients : un import `from kadi import io` dans un fichier utilisateur masque le module stdlib `io` si celui-ci est importé sous le même nom court.
2. **Option B : renommer le module en `kadi.files`.**
   - Avantages : aucun risque de collision avec `import io`.
   - Inconvénients : `files` est trompeur pour `read_api` (HTTP/JSON distant) et rompt inutilement avec la convention `scipy.io` / `pandas.io`.

## Décision

**Décision acceptée (Option A) :** retenir `kadi.io`. Le module est toujours documenté et utilisé sous sa forme qualifiée (`import kadi` puis `kadi.io.read_csv(...)`, ou `import kadi.io as kio`), et jamais via un import interne nu susceptible de masquer la bibliothèque standard.

## Justification

En Python 3 (imports absolus par défaut), un sous-module `kadi.io` ne masque pas le module standard `io` dans la bibliothèque tant que les imports internes utilisent des chemins absolus (`import io` vs `from kadi.io import ...`). Le nom `io` décrit fidèlement les entrées-sorties fichiers et API.

## Conséquences positives

- API expressive et alignée sur les usages Pandas/SciPy (`kadi.io.read_csv`, `kadi.io.write`).
- Compatibilité conceptuelle avec l'existence de `kadi.io` en v1.2.2.

## Conséquences négatives et compromis

- Les exemples de documentation doivent privilégier `kadi.io.read_csv(...)` plutôt que `from kadi import io` pour éviter toute collision dans les scripts utilisateurs.

## Impacts sur l'API, la configuration et la migration

- Règle `import-linter` : `kadi.io` ne dépend d'aucun autre module de `kadi`.
- Sous-modules : `kadi.io.csv`, `kadi.io.excel`, `kadi.io.json`, `kadi.io.netcdf`, `kadi.io.api`.

## Actions de suivi

- Vérifier en Phase 1 avec `ruff` et `pytest` l'absence de conflit avec la stdlib `io`.

## Références

- [REACTORISATION.md](../specifications/REACTORISATION.md) (sections 3.2, 3.3 et 12)
- [EXIGENCE.md](../specifications/EXIGENCE.md) (section 3, `FR-IO-*`)
- [ADR-0001](./ADR-0001-package-and-import-names.md)

