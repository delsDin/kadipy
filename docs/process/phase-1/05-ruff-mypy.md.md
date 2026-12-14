# Phase 1 — Plan 5 : Configurer Ruff et `mypy --strict` pour KadiPy

**Statut :** Accompli

## 1. Objectif

Configurer Ruff pour le linting et le formatage, puis mypy en mode strict pour le paquet `kadi/`. Centraliser les paramètres dans `pyproject.toml`, rendre les contrôles reproductibles en local et dans la CI, et préserver les contrats fonctionnels et techniques approuvés de KadiPy v2.0.0.

Le périmètre mypy strict est `kadi/` uniquement. Ne pas l'étendre automatiquement à tout le dépôt.

## 2. Principes

1. `pyproject.toml` reste la référence de configuration des outils et des dépendances.
2. Ruff assure le linting et le formatage ; mypy vérifie les types.
3. Toute exclusion ou exception doit être ciblée, justifiée et documentée.
4. Ne pas modifier le comportement métier ou une API publique uniquement pour faire disparaître un diagnostic sans vérifier les contrats et obtenir l'approbation requise.
5. Les documents Markdown approuvés et les ADR font autorité. En cas de contradiction, la signaler et demander un arbitrage.
6. Les versions des outils doivent être déclarées et verrouillées selon le mécanisme retenu par le projet.
7. Ne pas masquer les erreurs par des désactivations globales ou un recours artificiel à `Any`.

## 3. Éléments à consulter

Avant toute modification, examiner dans `refactor/v2.0.0` :

- `AGENTS.md` et `.agents/rules/rule.md` ;
- `pyproject.toml` et `uv.lock` ;
- les spécifications approuvées dans `docs/specifications/` ;
- les ADR applicables dans `docs/adr/` ;
- l'organisation du paquet `kadi/` ;
- les workflows CI et les instructions développeur.

Repérer les configurations existantes de Ruff, Black, isort, Flake8, Pylint et mypy. Ne pas conserver plusieurs outils concurrents pour une même fonction sans raison documentée.

## 4. Périmètre

### Inclus

- audit initial des configurations et diagnostics ;
- configuration Ruff lint et format ;
- configuration `mypy --strict` pour `kadi/` ;
- corrections nécessaires dans le périmètre convenu ;
- commandes développeur documentées ;
- intégration des contrôles dans la CI.

### Exclus

- refactorisation métier sans lien avec les diagnostics ;
- typage strict de tout le dépôt ;
- changement non approuvé d'API ou de contrat ;
- ajout d'un autre linter ou formateur sans décision ;
- désactivation globale de règles pour obtenir artificiellement un résultat vert.

## 5. Auditer l'état initial

1. Examiner les fichiers Python de `kadi/`.
2. Relever les configurations et outils déjà présents.
3. Repérer les conventions d'import, de nommage, de docstrings et d'annotations.
4. Identifier les dépendances tierces sans informations de types.
5. Exécuter les contrôles initiaux si les outils sont disponibles.
6. Conserver les diagnostics avant correction.

Le relevé initial doit préciser les fichiers examinés, les commandes exécutées, les diagnostics par catégorie et les risques identifiés. Ne pas corriger avant d'avoir compris l'origine des diagnostics.

## 6. Déclarer Ruff et mypy comme dépendances de développement

Examiner les groupes de dépendances existants dans `pyproject.toml`.

- Déclarer Ruff et mypy dans le groupe approprié, selon la convention réelle du projet.
- Ne pas créer un groupe redondant.
- Choisir des versions compatibles avec les versions Python prises en charge.
- Mettre à jour le verrouillage avec la commande officielle du gestionnaire retenu.
- Ne pas modifier manuellement le fichier de verrouillage.
- Ne pas effectuer une mise à niveau générale sans nécessité.

Le nom du groupe et les contraintes de versions doivent être déterminés à partir de la configuration existante, et non supposés dans ce plan.

## 7. Configurer Ruff pour le linting

Déclarer Ruff dans `pyproject.toml` et fixer explicitement :

- la racine du projet ;
- les versions Python cibles, cohérentes avec la politique du dépôt ;
- les chemins contrôlés ;
- les exclusions nécessaires ;
- les familles de règles activées ;
- les règles ignorées, avec justification.

Examiner notamment les règles relatives aux erreurs Python, aux imports, aux pratiques obsolètes et aux simplifications sûres. Ne pas activer aveuglément toutes les règles disponibles. La configuration doit rester lisible et maintenable.

Les règles d'import doivent respecter l'architecture approuvée de KadiPy. Ruff ne doit pas servir à réorganiser arbitrairement les couches du package.

## 8. Configurer Ruff pour le formatage

Configurer le formateur Ruff dans `pyproject.toml`. Définir les paramètres utiles, notamment :

- longueur de ligne ;
- version Python cible ;
- exclusions éventuelles ;
- conventions de guillemets et de fins de ligne si elles sont fixées par le projet.

Vérifier que le linting et le formateur ne se contredisent pas. Toute exception doit être ciblée et expliquée. Deux exécutions successives du formateur ne doivent pas produire de changements supplémentaires.

## 9. Configurer mypy strictement pour `kadi/`

Configurer mypy dans `pyproject.toml` pour que le contrôle strict porte sur le paquet `kadi/`.

Vérifier notamment :

- la résolution du paquet et de ses sous-modules ;
- les annotations des paramètres et valeurs de retour ;
- les types de variables et d'attributs ;
- les types génériques ;
- les valeurs optionnelles et les contrôles de `None` ;
- les retours de fonctions ;
- les imports de bibliothèques tierces ;
- les interactions avec les API dynamiques ;
- les éventuels stubs de types nécessaires.

Commande de référence indicative, à valider depuis la racine du dépôt :

```bash
mypy --strict kadi/
```

Ne pas étendre implicitement ce contrôle à `tests/`, aux scripts ou à toute autre partie du dépôt.

### 9.1. Dépendances tierces et stubs

Pour chaque diagnostic lié à une bibliothèque tierce :

1. vérifier si elle fournit ses propres informations de types ;
2. vérifier si des stubs adaptés existent ;
3. évaluer si leur ajout est justifié ;
4. documenter les limites restantes.

Ne pas ignorer globalement les imports manquants pour faire disparaître les diagnostics.

### 9.2. Exceptions

Si une exception est inévitable :

- la limiter au module ou à la ligne concernés ;
- utiliser un `type: ignore` ciblé, avec code d'erreur lorsque possible ;
- expliquer la raison ;
- éviter les `Any` non maîtrisés et les exclusions de modules entiers ;
- inscrire l'exception dans le rapport de clôture.

Une exception temporaire devrait être accompagnée d'une action de résolution.

## 10. Corriger les diagnostics

Traiter les diagnostics par lots :

1. erreurs de linting ;
2. imports et organisation ;
3. annotations manquantes ;
4. incompatibilités de types ;
5. valeurs optionnelles et nulles ;
6. types génériques et structures de données ;
7. exceptions justifiées.

Pour chaque correction, comprendre le diagnostic, vérifier le comportement attendu, appliquer la correction minimale et ajouter ou adapter un test si le comportement peut être affecté.

Ne pas remplacer un type précis par `Any` simplement pour satisfaire mypy. Ne pas modifier une signature publique sans vérifier les spécifications et obtenir l'approbation requise.

## 11. Définir les commandes standard

Les commandes suivantes sont indicatives et doivent être validées avec les groupes et scripts réellement déclarés :

```bash
uv run ruff check .
uv run ruff check . --fix
uv run ruff format --check .
uv run ruff format .
uv run mypy --strict kadi/
uv run python -m pytest
```

`--fix` et le formatage modifient les fichiers : examiner les changements produits avant de les valider. Les commandes de vérification (`check` et `format --check`) doivent être utilisées dans la CI sans modifier le dépôt.

## 12. Intégrer les contrôles dans la CI

Mettre à jour le workflow qualité approprié afin de :

1. installer les dépendances avec le verrouillage activé ;
2. utiliser les versions verrouillées de Ruff et mypy ;
3. exécuter le linting ;
4. vérifier le formatage sans modification ;
5. exécuter mypy strict sur `kadi/` ;
6. conserver la matrice Python existante pour les tests ;
7. faire échouer les contrôles obligatoires en cas de diagnostic non accepté.

Un job qualité dédié est possible si cela rend le workflow plus lisible. Éviter les installations et configurations dupliquées. Ne pas réduire la matrice Python pour simplifier l'intégration.

## 13. Vérifier la reproductibilité

Effectuer les contrôles depuis un environnement propre :

- [x] Synchronisation des dépendances avec verrouillage activé (`uv sync --locked --group dev --extra geospatial`).
- [ ] `ruff check` s'exécute sans erreur *(Option 1 Phase 1 : 689 diagnostics archivés sur le code legacy v1.2.2 dans `docs/audit/quality/ruff-mypy-baseline-v1.2.2.txt`, porte bloquante à partir de la Phase 2)*.
- [ ] `ruff format --check` confirme le formatage *(Option 1 Phase 1 : 42 fichiers legacy à reformater, non modifiés en Phase 1)*.
- [ ] `mypy --strict kadi/` ne produit aucun diagnostic non accepté *(Option 1 Phase 1 : 391 erreurs archivées sur 39 fichiers legacy, 0 section inutilisée dans `pyproject.toml`)*.
- [x] La suite de tests passe (`519 passed`).
- [x] Les commandes fonctionnent depuis la racine du dépôt.
- [x] Les résultats sont cohérents sur les versions Python vérifiées.
- [x] La CI exécute les mêmes contrôles (`.github/workflows/quality.yml`, mode rapport en Phase 1 puis bloquant dès Phase 2).
- [x] Aucun fichier généré ou environnement local n'est contrôlé par erreur (`extend-exclude` configuré).

Si un outil ne prend pas en charge une version de la matrice, documenter précisément la limite et demander une décision avant de modifier la matrice ou la politique de compatibilité.

## 14. Documenter les conventions

Mettre à jour la documentation développeur avec :

- le rôle de Ruff et les commandes lint/format ;
- le rôle de mypy strict et son périmètre `kadi/` ;
- la procédure de correction des diagnostics ;
- la politique d'exception ;
- les contrôles à exécuter avant une Pull Request.

La documentation doit rester cohérente avec `AGENTS.md` et `.agents/rules/rule.md`. Toute modification de ces règles doit être soumise à l'approbation du mainteneur.

## 15. Critères d'acceptation

- [x] Ruff et mypy sont déclarés dans les dépendances de développement appropriées (`pyproject.toml` + `uv.lock`).
- [x] Les configurations sont centralisées dans `pyproject.toml`, sauf exception justifiée.
- [x] Ruff lint contrôle le périmètre convenu.
- [x] Ruff format vérifie le formatage.
- [x] Les paramètres Ruff respectent la politique Python du projet (`py312`).
- [x] mypy fonctionne avec `--strict` sur `kadi/`.
- [x] Les diagnostics initiaux sont archivés (`docs/audit/quality/ruff-mypy-baseline-v1.2.2.txt`) ; correction différée aux Phases 2 à 5 selon l'Option 1 approuvée par le mainteneur.
- [x] Aucune désactivation globale injustifiée n'a été ajoutée.
- [x] Les tests passent (`519 passed`).
- [x] Les commandes sont documentées (`CONTRIBUTING.md`).
- [x] Les contrôles sont intégrés à la CI (`.github/workflows/quality.yml`).
- [x] Les contrôles sont reproductibles depuis un environnement propre (`uv sync --locked`).
- [x] Les modifications respectent les spécifications et ADR approuvés.

## 16. Gestion des écarts

Pour chaque difficulté, consigner le fichier et la ligne, l'outil et le diagnostic exacts, la cause, la correction envisagée, les conséquences possibles sur l'API ou l'architecture et la décision du mainteneur si un arbitrage est nécessaire.

Ne pas masquer un diagnostic par une exclusion générale, une désactivation globale ou un type artificiellement permissif.

## 17. Livrables

- configuration Ruff dans `pyproject.toml` ;
- configuration mypy strict pour `kadi/` ;
- dépendances de développement et verrouillage mis à jour ;
- corrections de code nécessaires et approuvées ;
- workflow CI mis à jour ;
- documentation développeur mise à jour ;
- résultats des contrôles ;
- compte rendu de clôture.

## 18. Compte rendu de clôture

Le rapport final doit préciser :

1. les fichiers créés ou modifiés ;
2. les versions de Ruff et mypy retenues ;
3. les règles Ruff activées et les exceptions ;
4. le périmètre contrôlé par Ruff ;
5. le résultat de `mypy --strict kadi/` ;
6. les éventuels `type: ignore` et leur justification ;
7. les tests exécutés et leurs résultats ;
8. les versions Python vérifiées ;
9. les résultats CI ;
10. les limites ou décisions encore ouvertes.

La tâche ne peut être déclarée terminée que lorsque les critères d'acceptation sont vérifiés.

---

## 19. Compte rendu d'exécution (2026-12-14)

- **Décision mainteneur appliquée :** Option 1 (ne pas modifier les 42 fichiers legacy v1.2.2 en Phase 1 ; archiver le relevé initial ; rendre les portes bloquantes à partir de la Phase 2 sur les modules réécrits).
- **Fichiers créés ou modifiés :** `pyproject.toml`, `uv.lock`, `.github/workflows/quality.yml`, `CONTRIBUTING.md`, `docs/audit/quality/ruff-mypy-baseline-v1.2.2.txt`, `docs/process/phase-1/05-ruff-mypy.md.md`.
- **Versions verrouillées :** `ruff 0.17.7`, `mypy 2.4.1`, `types-requests 2.33.0.20261030` (sous `Python 3.14.4` local, cible `py312` / `3.12`).
- **Règles Ruff activées :** `E`, `F`, `W`, `I`, `B`, `UP`, `D` (convention Google, `E501` délégué à `ruff format`), `line-length = 88`, `quote-style = "double"`, `line-ending = "lf"`, `known-first-party = ["kadi"]`.
- **Overrides mypy ciblés :** `ignore_missing_imports = true` uniquement pour `chardet`, `netCDF4`, `pandas`, `rasterio`, `rioxarray`, `scipy`, `shapely`, `sklearn` (0 section inutilisée).
- **Relevé initial archivé (`docs/audit/quality/ruff-mypy-baseline-v1.2.2.txt`) :**
  - `ruff check kadi/` : 689 diagnostics (571 auto-fixables).
  - `ruff format --check kadi/` : 42 fichiers à reformater.
  - `mypy --strict kadi/` : 391 erreurs dans 39 fichiers sur 42.
- **Exceptions `type: ignore` ajoutées dans le code :** 0 (code `kadi/` non modifié en Phase 1).
- **Action de suivi Phase 2 :** retirer `continue-on-error: true` dans `.github/workflows/quality.yml` sur les modules v2.0.0 au fur et à mesure de leur réécriture.
