# ADR-0005 - Version minimale de Python prise en charge (D5)

- **Statut :** Accepted
- **Date :** 2026-12-13
- **Décision liée :** D5
- **Décideur(s) :** Mainteneur (décision explicite du 2026-12-13)
- **Exigences / UC concernés :** `UC-9`, compatibilité CI (`REACTORISATION.md` section 6)

## Contexte

KadiPy `v1.2.2` déclarait `requires-python = ">=3.9"`, et la proposition initiale de `REACTORISATION.md` visait Python `>=3.10`. Or, à la date de l'arbitrage (2026-12-13) :
- Python `3.9` et Python `3.10` ont atteint leur fin de vie (Python 3.10 : fin de vie le 1er octobre 2026, PEP 619) et ne reçoivent plus de mises à jour de sécurité amont ;
- l'environnement de développement et d'audit de KadiPy fonctionne déjà sous Python `3.14.4` (tests baseline P0.4 et audit P0.6 verts avec `numpy==2.5.5`, `pandas==3.1.2`, `scipy==1.18.1`, `scikit-learn==1.10.0`, `xarray==2026.12.0`).

## Problème à résoudre

Quelle version minimale de Python retenir pour KadiPy `2.0.0` afin de garantir un support de sécurité actif, un typage moderne et une compatibilité durable avec la pile scientifique ?

## Options examinées

1. **Option A (proposition initiale) : `requires-python = ">=3.10"`.**
   - Rejetée : Python 3.10 est en fin de vie depuis le 1er octobre 2026 (risque sécurité et contournements CI inutiles comme `pymdown-extensions<12`).
2. **Option B : `requires-python = ">=3.11"`.**
   - Écartée : horizon de maintenance plus court que 3.12 et pas de gain significatif pour une nouvelle version majeure 2.0.0.
3. **Option C (retenue) : `requires-python = ">=3.12"` (cible de support : Python `3.12`, `3.13`, `3.14`, `3.15`, `3.16`).**
   - Avantages : version LTS/maintenue avec support de sécurité actif, syntaxe de typage moderne (PEP 695 `type`, `@override`, `tomllib` en stdlib), suppression des workarounds Python 3.10, excellente disponibilité des wheels scientifiques (`numpy`, `pandas`, `scipy`, `xarray`).
   - Inconvénients : exclut les environnements figés sur Python 3.9 à 3.11 (qui peuvent continuer à utiliser `kadipy==1.2.2`).

## Décision

**Décision acceptée :** KadiPy `2.0.0` exige **Python `>=3.12`** (`requires-python = ">=3.12"`), avec une plage de versions ciblées et suivies en CI couvrant **Python 3.12, 3.13, 3.14, 3.15 et 3.16** (au fur et à mesure de leur disponibilité sur les runners CI).

## Justification

Retenir Python `>=3.12` élimine les versions en fin de vie, simplifie le typage strict (`mypy --strict`), garantit un horizon de maintenance de plusieurs années pour KadiPy 2.x et aligne la bibliothèque sur les versions modernes de la pile scientifique.

## Conséquences positives

- Suppression de la dépendance conditionnelle `pymdown-extensions<12; python_version == '3.10'`.
- Utilisation native de `tomllib` (stdlib depuis 3.11) pour la lecture de `fuel.toml` (`DE-4`) sans dépendance externe.
- Typage moderne et performances d'exécution améliorées de CPython 3.12+.

## Conséquences négatives et compromis

- Les utilisateurs encore sous Python <= 3.11 doivent mettre à jour Python ou rester sur KadiPy `v1.2.2`.
- La matrice CI devra être étendue progressivement aux versions `3.15` et `3.16` dès leur disponibilité sur GitHub Actions.

## Impacts sur l'API, la configuration et la migration

- `pyproject.toml` (en Phase 1/2) : `requires-python = ">=3.12"` et classifieurs `Programming Language :: Python :: 3.12` à `3.16`.
- `REACTORISATION.md` (sections 2, 6 et 12) : mise à jour de la cible Python.
- Matrice CI GitHub Actions : `3.12`, `3.13`, `3.14` immédiatement, puis `3.15` et `3.16` dès disponibilité des images runners.
- Documentation d'installation et `docs/migration.md` : mention explicite du prérequis Python `>=3.12`.

## Actions de suivi

- Propager `>=3.12` dans `REACTORISATION.md` et `decision-register.md` (fait en P0.8).
- Mettre à jour `pyproject.toml`, `noxfile.py` et `.github/workflows/tests.yml` dès la Phase 1.

## Références

- [Python Developer's Guide - Status of Python versions](https://devguide.python.org/versions/)
- [PEP 619 - Python 3.10 Release Schedule](https://peps.python.org/pep-0619/)
- [dependency-audit-v1.2.2.md](../audit/dependencies/dependency-audit-v1.2.2.md)

