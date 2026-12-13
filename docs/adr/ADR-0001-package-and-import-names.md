# ADR-0001 - Nom du dépôt, distribution PyPI et package importable (D1)

- **Statut :** Accepted
- **Date :** 2026-12-13
- **Décision liée :** D1
- **Décideur(s) :** Mainteneur (décision explicite du 2026-12-13)
- **Exigences / UC concernés :** `CC-11`, `UC-9`

## Contexte

KadiPy 2.0.0 applique la règle de nommage en anglais pour l'ensemble de son API publique (`CC-11`). Dans la version historique `v1.2.2`, trois identifiants distincts coexistent :
1. le dépôt GitHub : `delsDin/kadipy` ;
2. le nom de distribution PyPI (`pyproject.toml`, `[project].name`) : `kadipy` (`pip install kadipy`) ;
3. le package Python importable (`pyproject.toml`, `include = ["kadi*"]`) : `kadi` (`import kadi`).

## Problème à résoudre

Faut-il conserver le nom d'import `kadi` (distinct du nom de distribution `kadipy`) ou aligner le nom d'import sur `kadipy` lors du passage à la version majeure `2.0.0` ?

## Options examinées

1. **Option A (proposition initiale) : conserver `kadipy` (dépôt et distribution PyPI) et `kadi` (package importable).**
   - Avantages : nom court et mémorisable (esprit Pandas / `import kadi`), continuité avec la marque et les usages v1.x, aucune rupture sur PyPI (`pip install kadipy`).
   - Inconvénients : légère distinction entre `pip install kadipy` et `import kadi` (classique dans l'écosystème Python : `scikit-learn`/`sklearn`, `beautifulsoup4`/`bs4`, `Pillow`/`PIL`).
2. **Option B : renommer le package importable en `kadipy` (`import kadipy`).**
   - Avantages : identité stricte entre nom de distribution et nom d'import.
   - Inconvénients : nom plus long dans tous les exemples et appels de façade (`kadipy.io.read_csv`, `kadipy.Weather`), rupture supplémentaire sans gain technique.

## Décision

**Décision acceptée (Option A) :**
- dépôt GitHub : `delsDin/kadipy` ;
- distribution PyPI : `kadipy` (`pip install kadipy`) ;
- package Python importable : `kadi` (`import kadi`), accepté comme seule exception de marque à la règle `CC-11`.

## Justification

La distinction `pip install kadipy` / `import kadi` est déjà établie sur PyPI depuis v1.0.0, familière aux utilisateurs Python et cohérente avec l'objectif d'une API concise.

## Conséquences positives

- Continuité du nom de distribution PyPI et de l'identité du projet.
- Syntaxe courte pour les appels directs (`kadi.io`, `kadi.processing`, `kadi.Weather`, `kadi.Market`).

## Conséquences négatives et compromis

- Nécessite de documenter clairement la correspondance `pip install kadipy` -> `import kadi` dès le `README.md` et le guide de démarrage.

## Impacts sur l'API, la configuration et la migration

- `pyproject.toml` conserve `name = "kadipy"` et `include = ["kadi*"]`.
- `README.md` et `docs/guides/` rappellent explicitement les trois noms.

## Actions de suivi

- Maintenir la correspondance `pip install kadipy` -> `import kadi` dans `README.md` et `docs/guides/`.

## Références

- [REACTORISATION.md](../specifications/REACTORISATION.md) (sections 3.2 et 12)
- [EXIGENCE.md](../specifications/EXIGENCE.md) (`CC-11`)
- [pyproject.toml](../../pyproject.toml)

