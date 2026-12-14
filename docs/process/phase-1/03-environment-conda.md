# Phase 1 — Plan 3 : Préparer `environment.yml` pour les développeurs Conda

**Statut :** Accompli

## 1. Objectif

Fournir aux développeurs utilisant Conda un moyen reproductible de créer un environnement de développement KadiPy, cohérent avec `pyproject.toml`, la politique Python du projet et les dépendances réellement nécessaires.

`environment.yml` décrit l'environnement Conda. Il ne devient pas une seconde source de vérité pour les dépendances Python du package.

## 2. Principes à respecter

1. `pyproject.toml` reste la référence pour les métadonnées, les dépendances Python, les extras et les configurations d'outils.
2. `uv.lock` reste le verrouillage de référence du flux uv. Il ne constitue pas un verrouillage Conda.
3. `environment.yml` décrit l'environnement Conda des développeurs ; il ne remplace ni `pyproject.toml` ni `uv.lock`.
4. Toute dépendance ajoutée doit être justifiée. Ne pas dupliquer inutilement les dépendances Python.
5. Ne pas modifier la politique Python ou les contrats du package sans décision approuvée.
6. `environment.yml` ne constitue pas une recette de publication sur `conda-forge`.

## 3. Documents à consulter

Avant toute modification, examiner dans la branche `refactor/v2.0.0` :

- `pyproject.toml` et `uv.lock` ;
- `docs/specifications/REACTORISATION.md` ;
- `docs/specifications/EXIGENCE.md` et `docs/specifications/USE-CASE.md` ;
- les ADR applicables, notamment ceux qui fixent la version minimale de Python et la politique de dépendances ;
- `AGENTS.md` et `.agents/rules/rule.md` ;
- les workflows CI et les instructions d'installation du README.

Les documents Markdown approuvés font autorité. En cas de contradiction, consigner le conflit et demander un arbitrage au mainteneur. Ne pas choisir silencieusement une interprétation.

## 4. Périmètre

### Inclus

- examiner la compatibilité Conda des dépendances ;
- créer ou mettre à jour `environment.yml` ;
- définir les commandes de création et d'activation ;
- vérifier la cohérence des versions Python ;
- tester l'environnement Conda depuis un clone propre ;
- documenter les différences éventuelles avec uv.

### Exclus

- remplacer uv comme gestionnaire de référence ;
- remplacer ou modifier le rôle de `pyproject.toml` ;
- publier KadiPy sur Anaconda ou `conda-forge` ;
- créer une recette Conda de distribution ;
- modifier les versions Python prises en charge sans approbation ;
- ajouter ou mettre à jour des dépendances sans justification.

## 5. Vérifier la politique de versions Python

La base actuelle du projet est Python `>=3.12`. La matrice CI de référence comprend Python 3.12, 3.13 et 3.14.

1. Lire `requires-python` dans `pyproject.toml`.
2. Vérifier les versions réellement testées dans les workflows CI.
3. Vérifier les contraintes de version Python des dépendances.
4. Choisir une version par défaut pour l'environnement Conda.
5. Distinguer version minimale, version par défaut et matrice de compatibilité.
6. Ne pas annoncer une compatibilité qui n'est ni déclarée ni vérifiée.

Si `environment.yml` ne configure qu'une seule version, préciser que la matrice CI reste chargée de vérifier les autres versions officiellement prises en charge.

## 6. Examiner les dépendances

Établir l'inventaire des dépendances nécessaires à l'environnement développeur. Pour chacune, relever :

- sa catégorie : exécution, développement, test ou dépendance système ;
- son emplacement de déclaration actuel ;
- sa disponibilité dans les canaux Conda envisagés ;
- ses contraintes de version, de plateforme et de Python.

Ne pas recopier automatiquement toutes les dépendances de `pyproject.toml` dans `environment.yml`.

Définir une méthode vérifiable pour installer le package en mode éditable et rendre disponibles les outils de développement. Cette méthode doit respecter les groupes ou extras réellement déclarés dans le projet. Si ces groupes ne sont pas directement consommables par la méthode retenue, documenter une solution explicite. Ne pas inventer un extra, un groupe ou une commande.

## 7. Créer `environment.yml`

Créer le fichier à la racine du dépôt, sauf si l'organisation du projet justifie un autre emplacement.

Il doit préciser :

- un nom d'environnement explicite ;
- les canaux Conda retenus et leur ordre ;
- une contrainte Python cohérente avec la politique du projet ;
- les dépendances strictement nécessaires ;
- la méthode d'installation du package et des outils développeur.

Exemple indicatif, à adapter après audit :

```yaml
name: kadipy-dev
channels:
  - conda-forge
dependencies:
  - python=3.12
  - pip
  - pip:
      - -e .
```

Cet exemple n'est pas une spécification définitive. Vérifier les dépendances et la méthode d'installation avant de le reprendre. Éviter les versions arbitraires ; toute contrainte doit être justifiée.

## 8. Définir et vérifier les commandes

Les commandes ci-dessous sont indicatives ; les valider avec le fichier réel :

```bash
conda env create -f environment.yml
conda activate kadipy-dev
python --version
python -c "import kadi; print(kadi.__file__)"
```

Documenter également la commande officielle d'exécution des tests et vérifier que les outils nécessaires sont présents dans l'environnement Conda. Ne pas présenter une commande comme officielle tant qu'elle n'a pas été testée.

## 9. Vérifier la cohérence avec uv

1. Le projet est installé depuis le même `pyproject.toml`.
2. Les dépendances d'exécution obtenues sont cohérentes.
3. Les versions Python respectent la politique commune.
4. Les tests et contrôles qualité produisent des résultats cohérents.
5. Les différences de résolution sont identifiées et documentées.
6. `uv.lock` reste propre au flux uv ; ne pas le présenter comme un verrouillage Conda.
7. Ne pas modifier automatiquement `environment.yml` pour masquer une divergence.

Une différence de résolution n'est pas nécessairement une erreur, mais elle doit être comprise et ne doit pas compromettre le fonctionnement du package.

## 10. Tester dans un environnement Conda propre

Effectuer les vérifications dans un environnement neuf :

- [x] `conda env create -f environment.yml` aboutit.
- [x] L'environnement peut être activé (`kadipy-dev`).
- [x] La version Python respecte la contrainte prévue (`Python 3.12.16`, `>=3.12`).
- [x] Le package s'installe correctement (`kadipy==2.0.0.dev0` en mode éditable).
- [x] `import kadi` fonctionne.
- [x] Les tests du projet sont exécutables (`519 passed, 4 deselected`).
- [x] Les contrôles qualité retenus sont disponibles et exécutables (`pytest`, `pytest-cov`, `build`, `mkdocs`).
- [x] Aucun test ou import ne dépend accidentellement de paquets installés dans l'environnement Conda global.
- [x] Les instructions fonctionnent depuis un environnement neuf.
- [x] Les limites de plateforme sont documentées (`linux-64` vérifiée ; Windows et macOS non testés localement).

Si plusieurs systèmes d'exploitation sont officiellement pris en charge, tester les plateformes pertinentes ou préciser celles qui n'ont pas été vérifiées.

## 11. Documenter l'utilisation

Mettre à jour le README ou la documentation d'installation. La section Conda doit préciser :

- le public visé : développeurs utilisant Conda ;
- les prérequis ;
- les commandes de création et d'activation ;
- la procédure de mise à jour après modification des dépendances ;
- la procédure de suppression de l'environnement, si utile ;
- les limites connues ;
- la différence entre environnement de développement et installation du package pour un utilisateur final.

Ne pas laisser entendre que `environment.yml` permet à lui seul d'installer KadiPy depuis un canal Conda.

## 12. Maintenance

1. Toute nouvelle dépendance Python est d'abord évaluée et déclarée dans `pyproject.toml`.
2. Déterminer ensuite si elle doit aussi apparaître explicitement dans `environment.yml`.
3. Toute modification de version Python doit être cohérente avec `requires-python`, les ADR et la CI.
4. Après une modification, recréer l'environnement et relancer les tests.
5. Ne pas mettre à jour arbitrairement toutes les dépendances pour résoudre un problème local.
6. Soumettre les changements à la revue et à l'approbation du mainteneur.

## 13. Critères d'acceptation

- [x] `environment.yml` existe à l'emplacement convenu (racine du dépôt).
- [x] Il est cohérent avec `requires-python` (`>=3.12`).
- [x] La version Python choisie (`3.12`) est prise en charge (`ADR-0005`).
- [x] Les dépendances sont justifiées et ne créent pas une seconde source de vérité (`-e ".[dev]"`).
- [x] La stratégie d'installation éditable est vérifiée.
- [x] Les outils développeur nécessaires sont disponibles selon une méthode documentée.
- [x] La création d'un environnement Conda propre réussit.
- [x] `import kadi` fonctionne.
- [x] Les tests et contrôles qualité retenus sont exécutables (`519 passed`, `python -m build` OK).
- [x] Les instructions Conda sont documentées (`CONTRIBUTING.md`) et testées.
- [x] Les différences avec uv sont documentées.
- [x] Aucun changement non approuvé n'a été apporté aux dépendances ou à la politique Python.

## 14. Gestion des écarts

Pour chaque difficulté, consigner le problème, la commande, l'environnement, la dépendance ou version Python impliquée, le comportement attendu et obtenu, les solutions envisagées et leurs conséquences sur uv, la CI et les utilisateurs.

Ne pas contourner une incompatibilité en abaissant silencieusement la version minimale de Python, en supprimant un test ou en modifiant un contrat documenté.

## 15. Livrables

- `environment.yml` ;
- documentation Conda mise à jour ;
- résultats des tests dans un environnement Conda propre ;
- liste des différences éventuelles entre Conda et uv ;
- compte rendu de clôture.

## 16. Compte rendu de clôture

Le rapport final doit présenter :

1. les fichiers créés ou modifiés ;
2. la version Python retenue et sa justification ;
3. les dépendances ajoutées et leur justification ;
4. les commandes Conda exécutées ;
5. les résultats de création, d'installation, d'import et de tests ;
6. les plateformes vérifiées ;
7. les écarts par rapport à uv ;
8. les limites restantes ;
9. les décisions nécessitant encore l'approbation du mainteneur.

La tâche ne peut être déclarée terminée que lorsque les critères d'acceptation sont vérifiés.

---

## 17. Compte rendu d'exécution (2026-12-14)

- **Fichiers créés ou modifiés :** `environment.yml`, `CONTRIBUTING.md`, `docs/process/phase-1/03-environment-conda.md`.
- **Version Python retenue :** `python=3.12` (résolue en `3.12.16` via `conda-forge` + `nodefaults`), choisie car c'est la version minimale officielle (`ADR-0005`) ; la matrice CI couvre `3.12`, `3.13` et `3.14`.
- **Dépendances déclarées dans `environment.yml` :** `python=3.12`, `pip` et `-e ".[dev]"` (aucune duplication des dépendances de `pyproject.toml`).
- **Commandes exécutées (`conda 26.1.1`) :**
  - `conda env create -f environment.yml -y` : succès (`Python 3.12.16`, `kadipy-2.0.0.dev0` éditable).
  - `conda run -n kadipy-dev python -c "import kadi; print(kadi.__file__)"` : `/home/dels/Bureau/Projet-KADIPY/kadipy/kadi/__init__.py`.
  - `conda run -n kadipy-dev python -m build` : succès (wheel 192 KiB, sdist 170 KiB).
  - `conda run -n kadipy-dev python -m pytest -q` : **519 passed, 4 deselected, 218 warnings en 83,49 s**.
- **Plateforme vérifiée :** Linux x86_64 (`linux-64`, Ubuntu 26.04.1 LTS). Windows et macOS non testés localement.
- **Écarts par rapport à `uv` (`Python 3.14.4`) :** `rioxarray==0.23.0` dans Conda (`Python 3.12.16`) contre `0.25.2` dans `uv.lock` (`Python 3.14.4`) ; toutes les autres dépendances majeures sont identiques (`numpy 2.5.5`, `pandas 3.1.2`, `scipy 1.18.1`, `scikit-learn 1.10.0`, `xarray 2026.12.0`, `rasterio 1.5.2`). `uv.lock` reste propre au flux `uv`.
