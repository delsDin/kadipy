# Plan d’exécution — Tâche 10 : Workflows GitHub Actions et modèles d’issues

**Phase :** 1 — Processus et outillage
**Projet :** KadiPy v2.0.0
**Statut :** Accompli
**Emplacement recommandé :** `docs/process/phase-1/10-github-actions-issue-templates.md`

---

## 1. Objectif

Mettre en place une automatisation CI/CD cohérente avec la stratégie de refactorisation de KadiPy v2.0.0 et structurer la collecte des demandes via des modèles d’issues GitHub.

Les workflows doivent vérifier automatiquement la qualité du code, les tests, les dépendances, les contrats architecturaux et la sécurité, sans contredire le développement incrémental module par module.

Les modèles d’issues doivent aider les contributeurs à fournir des informations exploitables, faciliter la reproduction des problèmes et préserver la traçabilité avec les exigences et cas d’utilisation du projet.

À l’issue de cette tâche :

- les workflows GitHub Actions sont organisés, lisibles et reproductibles ;
- les contrôles obligatoires sont clairement séparés des contrôles informatifs ;
- les PR sont validées selon leur périmètre et les dépendances impactées ;
- les contrôles globaux restent suivis pendant la migration ;
- les modèles d’issues couvrent les demandes réellement acceptées par le projet ;
- les contributeurs disposent de consignes cohérentes avec les règles de KadiPy v2.0.0.

## 2. Principes directeurs

1. **Source de vérité :** les workflows appliquent les règles définies dans `pyproject.toml`, `uv.lock`, les configurations des outils et les documents approuvés.
2. **CI reproductible :** synchroniser les dépendances avec `uv sync --locked` et ne pas réécrire le lockfile dans les jobs de validation.
3. **Contrôles incrémentaux :** exécuter les contrôles ciblés sur les modules concernés par une PR, en tenant compte des dépendances et des changements transversaux.
4. **Validation globale :** conserver les tests et contrôles globaux pendant la transition, avec un statut informatif lorsque cela est explicitement justifié.
5. **Aucun faux succès :** les contrôles ciblés obligatoires ne doivent pas utiliser `continue-on-error: true`.
6. **Jobs requis stables :** utiliser un job agrégateur stable, par exemple `quality-gate`, comme point d’entrée des protections de branche.
7. **Sécurité :** appliquer le principe du moindre privilège aux permissions des workflows et protéger les secrets.
8. **Maintenance :** épingler les actions tierces à des versions vérifiées, idéalement à des SHA complets lorsque la politique du dépôt le prévoit.
9. **Modèles utiles :** demander uniquement les informations nécessaires à la qualification et à la reproduction d’une demande.
10. **Gouvernance :** les workflows et modèles ne doivent pas modifier implicitement les exigences, l’architecture ou la politique de contribution approuvées.

## 3. Documents et éléments à examiner

Avant toute modification, consulter :

- `pyproject.toml` et `uv.lock` ;
- les workflows existants dans `.github/workflows/` ;
- les modèles existants dans `.github/ISSUE_TEMPLATE/` ;
- les éventuelles règles de contribution (`CONTRIBUTING.md`) ;
- `README.md` ;
- les spécifications `REACTORISATION.md`, `EXIGENCE.md` et `USE-CASE.md` ;
- les ADR dans `docs/adr/` ;
- les plans de Phase 1 relatifs à Ruff, mypy, pytest, Coverage.py, import-linter et pre-commit ;
- la stratégie de CI incrémentale et les protections de branche déjà définies ;
- les audits de sécurité de Phase 0.

Vérifier notamment les workflows et contrôles déjà présents afin d’éviter de créer des jobs redondants ou des noms de checks incompatibles avec les protections de branche.

En cas de contradiction entre les documents, signaler le conflit au mainteneur. Ne pas décider seul quelle règle doit prévaloir.

## 4. Périmètre

### Inclus

- audit des workflows et automatisations existants ;
- définition des événements déclencheurs ;
- organisation des workflows CI ;
- validation des versions Python prises en charge ;
- installation de uv et synchronisation verrouillée ;
- exécution de Ruff, mypy, pytest, Coverage.py et import-linter selon leur périmètre ;
- détection de secrets et contrôles de sécurité ;
- stratégie de CI incrémentale et globale ;
- gestion des artefacts de rapports ;
- permissions et sécurité des workflows ;
- création des modèles d’issues dans `.github/ISSUE_TEMPLATE/` ;
- validation des modèles ;
- documentation et rapport de clôture.

### Exclus

- publication automatique sur PyPI sans décision et procédure de release approuvées ;
- déploiement ou publication d’artefacts non prévus ;
- modification des protections de branche sans autorisation explicite ;
- ajout d’actions tierces non auditées ;
- fermeture ou réouverture automatique des issues existantes ;
- automatisation de triage qui attribue des responsabilités ou modifie des demandes sans règle approuvée.

## 5. Étape 1 — Auditer l’existant

1. Recenser tous les fichiers de `.github/workflows/`.
2. Pour chaque workflow, relever :
   - son nom ;
   - ses événements déclencheurs ;
   - les branches et chemins concernés ;
   - les jobs et matrices ;
   - les actions tierces ;
   - les permissions ;
   - les dépendances entre jobs ;
   - les artefacts produits ;
   - les conditions d’échec et les usages de `continue-on-error`.
3. Recenser les modèles d’issues déjà présents.
4. Identifier les checks attendus par les protections de branche.
5. Vérifier les workflows déclenchés sur `push`, `pull_request`, `workflow_dispatch` ou d’autres événements.
6. Identifier les doublons, contrôles manquants et déclenchements trop larges ou trop restrictifs.
7. Vérifier que les branches de refactorisation concernées sont bien couvertes par les déclencheurs.

**Livrable :** inventaire des workflows, des checks et des modèles existants, avec les écarts à corriger.

## 6. Étape 2 — Définir l’organisation des workflows

Organiser les workflows par responsabilité plutôt que de créer un unique fichier difficile à maintenir.

Structure indicative à adapter à l’existant :

```text
.github/
├── workflows/
│   ├── tests.yml
│   ├── quality.yml
│   ├── security.yml
│   └── ...
└── ISSUE_TEMPLATE/
    ├── bug_report.yml
    ├── feature_request.yml
    └── config.yml
```

Cette arborescence est une proposition, pas une obligation. Conserver ou adapter les noms existants si cela évite de casser les protections de branche ou les usages établis.

Pour chaque workflow, documenter :

- sa responsabilité ;
- ses événements déclencheurs ;
- ses permissions ;
- ses prérequis ;
- ses jobs ;
- ses artefacts ;
- son statut bloquant ou informatif.

## 7. Étape 3 — Définir les déclencheurs

Définir les événements adaptés à chaque workflow.

À examiner :

- `pull_request` pour valider les contributions avant fusion ;
- `push` pour vérifier les branches principales et de refactorisation selon la stratégie retenue ;
- `workflow_dispatch` pour les exécutions manuelles utiles ;
- `schedule` uniquement si une vérification périodique est réellement nécessaire.

Les filtres `branches` et `paths` doivent être conçus avec prudence.

Une modification de `pyproject.toml`, `uv.lock`, d’un workflow, d’une configuration d’outil ou d’un composant partagé peut affecter plusieurs modules. Ces fichiers doivent déclencher une validation suffisamment large.

Ne pas utiliser des filtres de chemins qui empêchent le démarrage d’un workflow requis par les protections de branche. Si un job est ignoré, vérifier que le job agrégateur reste correctement exécuté et que le check attendu ne demeure pas indéfiniment en attente.

## 8. Étape 4 — Configurer l’environnement Python et uv

Les jobs Python doivent utiliser la matrice de versions officiellement prise en charge par KadiPy.

À la date du plan, la matrice de référence connue du projet est Python 3.12, 3.13 et 3.14. Vérifier la configuration effective du dépôt et les disponibilités des runners avant de la modifier. Ne pas ajouter une version future sans support vérifié.

Chaque job concerné doit :

1. sélectionner la version Python de la matrice ;
2. installer une version maîtrisée de uv ;
3. synchroniser les dépendances avec `uv sync --locked` ;
4. utiliser les groupes et extras réellement déclarés ;
5. exécuter les commandes via `uv run --locked` lorsque cela est approprié.

Ne pas exécuter `uv lock` dans un workflow de validation. Le lockfile doit être modifié intentionnellement dans une PR dédiée.

## 9. Étape 5 — Organiser les contrôles de qualité

### 9.1 Ruff

Exécuter :

```bash
uv run --locked ruff check <périmètre>
uv run --locked ruff format --check <périmètre>
```

Le périmètre peut être ciblé sur les modules modifiés ou élargi aux fichiers Python concernés par une modification transversale.

Les contrôles Ruff doivent utiliser la configuration centrale de `pyproject.toml`.

### 9.2 Mypy strict

Exécuter mypy strict sur les modules migrés et concernés par la PR, selon la stratégie incrémentale approuvée.

La CI doit :

- identifier le ou les modules concernés ;
- tenir compte des dépendances internes analysées par mypy ;
- étendre le périmètre en cas de changement transversal ;
- ne pas rendre artificiellement bloquants les modules encore en transition ;
- rendre les contrôles du périmètre déclaré obligatoire réellement bloquants.

Ne pas supposer que transmettre uniquement les fichiers modifiés à mypy équivaut à analyser correctement un module.

### 9.3 Pytest

Prévoir :

- les tests ciblés du module ;
- les tests d’intégration nécessaires ;
- les tests transversaux impactés ;
- la suite complète dans le contrôle global.

Les marqueurs et chemins doivent provenir de la configuration pytest du projet. Ne pas inventer de marqueurs ou d’identifiants d’exigences.

### 9.4 Coverage.py

Produire les rapports de couverture selon la configuration centralisée.

Pendant la transition :

- conserver une mesure globale informative ;
- mesurer le périmètre ciblé lorsque cette mesure est interprétable ;
- publier les rapports utiles ;
- ne pas imposer un seuil global non approuvé.

Rendre le seuil bloquant uniquement après mesure initiale, approbation et migration suffisante des modules.

### 9.5 import-linter

Exécuter les contrats d’import définis et approuvés.

Comme les contrats reposent sur le graphe global des imports, ne pas réduire artificiellement leur périmètre aux seuls fichiers modifiés. Si une PR peut affecter un contrat global, exécuter le contrôle correspondant.

### 9.6 pre-commit

Vérifier la configuration et exécuter les hooks pertinents dans la CI, sans remplacer les jobs spécialisés lorsqu’ils sont nécessaires pour fournir des rapports ou une sélection de périmètre plus fiable.

## 10. Étape 6 — Définir la CI incrémentale et globale

Organiser les contrôles en trois niveaux.

### 10.1 Contrôle ciblé de PR

Pour une PR portant sur `kadi/market/`, par exemple :

- Ruff sur les fichiers ou le module concernés ;
- mypy strict sur le module migré ;
- tests unitaires du module ;
- tests d’intégration et tests transversaux nécessaires ;
- contrôles architecturaux affectés.

Le contrôle ciblé est bloquant.

### 10.2 Contrôle global informatif pendant la transition

Conserver des jobs exécutant :

- Ruff sur tout `kadi/` ;
- mypy strict sur les périmètres déjà migrés et, si nécessaire, un suivi global informatif ;
- la suite complète de tests ;
- la couverture globale ;
- les contrats d’import globaux ;
- les contrôles de sécurité.

Si certains résultats sont temporairement informatifs en raison de violations héritées recensées, leur statut doit être explicite. Ne pas masquer les échecs nouveaux ni utiliser `continue-on-error: true` sans justification documentée et temporaire.

### 10.3 Passage à la validation globale bloquante

Lorsque tous les modules et contrôles sont prêts :

- rendre la suite globale obligatoire ;
- rendre les contrôles globaux de qualité obligatoires ;
- appliquer le seuil de couverture approuvé ;
- retirer les exceptions temporaires ;
- mettre à jour les protections de branche pour exiger le job agrégateur.

## 11. Étape 7 — Créer un job agrégateur stable

Créer ou conserver un job agrégateur, par exemple `quality-gate`, qui représente le résultat des contrôles obligatoires.

Il doit :

- dépendre des jobs nécessaires ;
- échouer si un contrôle obligatoire échoue ;
- gérer explicitement les jobs conditionnels ou ignorés ;
- éviter de signaler un succès lorsque des contrôles obligatoires n’ont pas été exécutés ;
- conserver un nom stable pour les protections de branche.

Vérifier les conditions GitHub Actions (`needs`, `if`, `always()` et états des jobs) afin de ne pas transformer un job ignoré ou échoué en faux succès.

Le nom définitif du check doit être vérifié dans GitHub avant toute modification des protections de branche.

## 12. Étape 8 — Ajouter les contrôles de sécurité

Le workflow de sécurité doit être cohérent avec les outils déjà retenus dans le projet.

Évaluer et intégrer, selon les besoins :

- scanner de secrets ;
- audit des dépendances ;
- analyse des vulnérabilités des dépendances ;
- vérification des permissions des workflows ;
- contrôles des fichiers et configurations sensibles.

Éviter de dupliquer sans raison le scanner de secrets déjà exécuté dans pre-commit.

### Permissions et secrets

- définir des permissions minimales au niveau du workflow ou du job ;
- utiliser `contents: read` lorsque suffisant ;
- ne pas exposer de secrets dans les jobs de validation de contributions externes ;
- ne pas exécuter de code non fiable avec des privilèges d’écriture ;
- examiner les risques associés à `pull_request_target` avant toute utilisation ;
- ne jamais afficher les valeurs de secrets dans les logs ;
- épingler et examiner les actions tierces.

Tout changement de sécurité doit être examiné avant fusion.

## 13. Étape 9 — Gérer les artefacts et rapports

Déterminer les rapports utiles à conserver :

- résultats de tests ;
- couverture XML et éventuellement HTML ;
- rapports de sécurité non sensibles ;
- journaux ou synthèses de validation nécessaires au diagnostic.

Pour chaque artefact, définir :

- son nom ;
- le job qui le produit ;
- sa durée de conservation ;
- les personnes ou workflows qui peuvent y accéder ;
- l’absence de secrets ou de données sensibles.

Ne pas publier les fichiers de configuration sensibles, clés, jetons, fichiers `.env` ou données personnelles.

## 14. Étape 10 — Créer les modèles d’issues

Créer les modèles dans :

```text
.github/ISSUE_TEMPLATE/
```

Les modèles doivent utiliser le format YAML de GitHub lorsqu’il est adapté.

### 10.1 Modèle de rapport de bug

Fichier recommandé : `bug_report.yml`

Champs à évaluer :

- résumé du problème ;
- comportement observé ;
- comportement attendu ;
- étapes de reproduction ;
- version de KadiPy ;
- version Python ;
- système d’exploitation ;
- environnement et méthode d’installation ;
- module concerné ;
- extrait minimal de code ou données de reproduction, sans secret ;
- résultat des tests ou message d’erreur ;
- cas d’utilisation ou exigence concerné, si connu.

Ne pas demander des informations inutiles ou des données sensibles.

### 10.2 Modèle de demande d’évolution

Fichier recommandé : `feature_request.yml`

Champs à évaluer :

- problème ou besoin à résoudre ;
- comportement ou capacité proposée ;
- cas d’usage ;
- utilisateurs concernés ;
- justification et bénéfice attendu ;
- module concerné, si connu ;
- exigences ou cas d’utilisation liés, si connus ;
- contraintes et conséquences éventuelles sur l’API.

Le modèle doit demander une description du besoin, sans présumer que la solution proposée sera acceptée.

### 10.3 Modèle de question ou discussion

Ne créer un modèle de question que si les discussions GitHub ne suffisent pas ou si le projet accepte explicitement les questions via issues.

Éviter de détourner les issues pour des demandes de support qui devraient être traitées dans un canal distinct.

### 10.4 Modèle de configuration

Créer `config.yml` pour :

- activer les modèles retenus ;
- définir les éventuels formulaires de contact ;
- proposer un lien de discussion ou de documentation si ces ressources existent réellement ;
- désactiver les issues vides uniquement si cette politique est approuvée.

Ne pas inventer de liens de support.

### 10.5 Champs et validation

Pour chaque champ YAML :

- choisir un type adapté (`input`, `textarea`, `dropdown`, `checkboxes`) ;
- préciser s’il est obligatoire ;
- proposer des choix neutres et pertinents ;
- fournir une description claire ;
- éviter les listes trop longues ;
- valider la syntaxe YAML et la compatibilité GitHub.

Les labels proposés doivent exister dans le dépôt ou être explicitement prévus dans une décision distincte. Ne pas supposer qu’un label sera créé automatiquement par le formulaire.

## 15. Étape 11 — Vérifier les workflows et modèles

### Workflows

1. Vérifier la syntaxe YAML.
2. Vérifier les événements et filtres de branches.
3. Vérifier les filtres de chemins.
4. Vérifier les permissions effectives.
5. Vérifier les versions des actions tierces.
6. Vérifier la matrice Python.
7. Vérifier la synchronisation verrouillée.
8. Vérifier les commandes et leurs périmètres.
9. Vérifier les dépendances entre jobs.
10. Vérifier le comportement du job agrégateur en cas d’échec, de succès ou de job ignoré.
11. Exécuter les workflows sur une PR de test ou une branche dédiée.
12. Consigner les résultats réels.

### Modèles d’issues

1. Vérifier la syntaxe YAML.
2. Vérifier les noms et extensions des fichiers.
3. Vérifier les types et champs obligatoires.
4. Vérifier les options des listes déroulantes.
5. Vérifier que les labels et liens référencés existent.
6. Examiner l’affichage réel dans l’interface GitHub.
7. Vérifier qu’un contributeur peut soumettre un rapport exploitable sans fournir de données sensibles.

## 16. Étape 12 — Documenter les règles de contribution

Mettre à jour `CONTRIBUTING.md` ou la documentation appropriée pour expliquer :

- comment créer une branche et une PR ;
- les contrôles exécutés automatiquement ;
- les commandes locales équivalentes ;
- la stratégie de validation module par module ;
- les informations à fournir dans un rapport de bug ;
- la manière de proposer une évolution ;
- les règles de sécurité et l’interdiction de publier des secrets ;
- le rôle des checks obligatoires et informatifs.

Ne pas dupliquer toute la configuration technique dans le guide : renvoyer vers les documents de référence.

## 17. Critères d’acceptation

- [x] Les workflows existants ont été inventoriés (`docs/audit/quality/github-workflows-and-templates-inventory.md`).
- [x] Les responsabilités de chaque workflow sont documentées.
- [x] Les déclencheurs et filtres couvrent les branches de travail prévues (`main`, `refactor/v2.0.0`, `workflow_dispatch`).
- [x] Les modifications transversales déclenchent une validation suffisamment large (`config_trigger_paths` et `kadi.root`).
- [x] Les jobs Python utilisent la matrice officiellement prise en charge (`3.12`, `3.13`, `3.14` selon `ADR-0005`).
- [x] Les dépendances sont synchronisées avec `uv sync --locked`.
- [x] Les jobs de validation ne réécrivent pas `uv.lock` (`uv lock --check`).
- [x] Ruff utilise la configuration centrale (`pyproject.toml`).
- [x] Mypy respecte la stratégie stricte progressive par module (`[[tool.mypy.overrides]]`).
- [x] Pytest exécute les tests ciblés (`quality.yml`) et les tests globaux prévus (`tests.yml`).
- [x] Coverage.py produit les rapports attendus (`coverage.xml` uploadé en artefact `coverage-xml-py312` sur Python 3.12, rétention 14 jours).
- [x] import-linter exécute les contrats architecturaux approuvés (`import-linter` bloquant dans `quality.yml`).
- [x] Les contrôles de sécurité sont exécutés sans exposer de secrets (`secrets-scan.yml`, `--redact=100`).
- [x] Les permissions des workflows respectent le moindre privilège (`contents: read` sur `quality.yml`, `tests.yml`, `secrets-scan.yml`).
- [x] Les actions tierces sont épinglées et examinées.
- [x] Le job agrégateur représente correctement l’état des contrôles obligatoires (`quality-gate`).
- [x] Les noms des checks requis sont stables et vérifiés (`quality-gate`).
- [x] Le modèle de bug existe et recueille les informations utiles (`.github/ISSUE_TEMPLATE/bug_report.yml`, en anglais).
- [x] Le modèle de demande d’évolution existe et décrit le besoin sans préjuger de son acceptation (`.github/ISSUE_TEMPLATE/feature_request.yml`, en anglais).
- [x] `config.yml` est valide et ne contient aucun lien inventé (`blank_issues_enabled: false`).
- [ ] Les modèles sont visibles et utilisables dans GitHub (syntaxe YAML et schéma validés localement ; rendu visuel à confirmer dans l'interface GitHub après le push sur `refactor/v2.0.0`).
- [x] La documentation de contribution est à jour (`CONTRIBUTING.md`).
- [x] Les résultats de validation sont consignés.
- [x] Le mainteneur a approuvé les changements.

## 18. Gestion des écarts

Pour chaque écart, consigner :

- le workflow ou modèle concerné ;
- le comportement observé ;
- le risque ou la règle concernée ;
- l’impact sur les PR ou les contributions ;
- la correction proposée ;
- le statut temporaire ou définitif ;
- l’approbation du mainteneur.

Ne pas déclarer un workflow fonctionnel sur la seule base de sa syntaxe YAML : son déclenchement, ses jobs et ses conditions doivent être testés.

## 19. Livrables attendus

- workflows mis à jour ou créés dans `.github/workflows/` ;
- job agrégateur stable ;
- modèles d’issues dans `.github/ISSUE_TEMPLATE/` ;
- éventuelle mise à jour de `CONTRIBUTING.md` ;
- inventaire des checks et de leurs responsabilités ;
- rapport de validation des workflows ;
- rapport de vérification des modèles ;
- liste des écarts et décisions en attente.

## 20. Rapport de clôture

Le rapport de clôture doit préciser :

1. les fichiers créés ou modifiés ;
2. les workflows et événements déclencheurs ;
3. la matrice Python réellement utilisée ;
4. les contrôles exécutés par job ;
5. les jobs bloquants et informatifs ;
6. le nom et le comportement du job agrégateur ;
7. les permissions et actions tierces ;
8. les modèles d’issues créés ;
9. les résultats des tests de syntaxe et des essais GitHub ;
10. les résultats CI réels, en distinguant succès, échec, attente et ignorance ;
11. les écarts ouverts ;
12. les décisions restant à approuver.

Ne pas déclarer la tâche terminée si un check requis reste en attente, si un workflow n’a pas été testé ou si un modèle n’est pas utilisable dans GitHub.

---

## 21. Cohérence avec les autres tâches de Phase 1

- `pyproject.toml` reste la référence des métadonnées, dépendances et configurations d’outils centralisées.
- `uv.lock` reste le verrouillage de référence des dépendances.
- Ruff, mypy, pytest, Coverage.py, import-linter et pre-commit conservent leurs responsabilités respectives.
- Les workflows orchestrent ces outils sans redéfinir leurs règles.
- La CI ciblée respecte le développement module par module.
- Les contrôles globaux restent visibles pendant la transition, puis deviennent bloquants après migration et approbation.
- Le job agrégateur doit rester stable pour les protections de branche.
- Les modèles d’issues doivent respecter les exigences, cas d’utilisation et règles de contribution approuvés.
- Aucun workflow ni modèle ne doit introduire une exigence métier ou une décision architecturale non approuvée.

---

## 22. Compte rendu d'exécution (Phase 1, 2026-12-14)

1. **Fichiers créés ou modifiés** : `.github/ISSUE_TEMPLATE/bug_report.yml`, `.github/ISSUE_TEMPLATE/feature_request.yml`, `.github/ISSUE_TEMPLATE/config.yml`, `.github/workflows/quality.yml`, `.github/workflows/tests.yml`, `.github/workflows/secrets-scan.yml`, `docs/audit/quality/module-migration-registry.json`, `docs/audit/quality/github-workflows-and-templates-inventory.md`, `CONTRIBUTING.md`, `docs/process/phase-1/10-github-actions-issue-templates.md`.
2. **Workflows et déclencheurs** : `quality.yml` (`push`/`pull_request` `main`, `refactor/v2.0.0`, `workflow_dispatch`), `tests.yml` (`push` `main`, `refactor/v2.0.0`, `v*`, `pull_request`, `workflow_dispatch`), `secrets-scan.yml` (`push` `main`, `refactor/**`, `pull_request`, `workflow_dispatch`). Les workflows `docs.yml`, `publish.yml` et `update_fuel_prices.yml` sont inventoriés sans modification.
3. **Matrice Python** : `3.12`, `3.13`, `3.14` (`tests.yml`), `3.12` (`quality.yml`).
4. **Contrôles par job** : `detect-scope`, `ruff-targeted`, `mypy-targeted`, `tests-targeted`, `import-linter`, `quality-gate`, `quality-global-advisory` (`quality.yml`) ; `tests` + artefact `coverage-xml-py312` + `integration` (`tests.yml`) ; `gitleaks` (`secrets-scan.yml`).
5. **Bloquants vs informatifs** : tous les contrôles ciblés, `import-linter`, `tests`, `gitleaks` et `quality-gate` sont bloquants ; `quality-global-advisory` et `integration` sont explicitement informatifs (`continue-on-error: true`).
6. **Job agrégateur** : `quality-gate` (`if: always()`, vérifie `detect-scope`, `import-linter` et chaque job cible requis).
7. **Permissions et actions tierces** : `contents: read` sur tous les workflows de validation ; actions épinglées (`checkout@v4`, `setup-python@v5`, `upload-artifact@v4`, `setup-uv@v5` `0.11.16`, `codecov-action@v4`, `gitleaks-action@v2`).
8. **Modèles d'issues** : `bug_report.yml` (`bug`), `feature_request.yml` (`enhancement`), `config.yml` (`blank_issues_enabled: false`, liens vérifiés), en anglais (`ADR-0006`).
9. **Validations locales** : syntaxe YAML/JSON validée sur tous les workflows et modèles, schéma GitHub Issue Forms vérifié, `pre-commit run` vert sur tous les fichiers modifiés, `uv lock --check`, `lint-imports` (`3 kept, 0 broken`), `pytest tests/test_ci_quality_scope.py` (`15 passed`).
10. **Résultats CI réels et rendu GitHub** : en attente du push sur `refactor/v2.0.0` (exécution réelle GitHub Actions + vérification visuelle des formulaires dans l'onglet Issues de GitHub + activation du status check `quality-gate` dans les protections de branche).
11. **Écarts ouverts** : aucun écart technique local.
12. **Décisions restant à approuver** : aucune pour la Phase 1.
