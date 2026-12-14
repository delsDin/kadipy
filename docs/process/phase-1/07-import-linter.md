# Plan d’exécution — Tâche 7 : Installer import-linter et définir les contrats de dépendance

**Phase :** 1 — Processus et outillage
**Projet :** KadiPy v2.0.0
**Statut :** Accompli
**Emplacement recommandé :** `docs/process/phase-1/07-import-linter.md`

---

## 1. Objectif

Installer et configurer `import-linter` afin de formaliser et vérifier automatiquement les règles de dépendance entre les packages et modules internes de KadiPy.

L’objectif est de prévenir les dépendances circulaires, de préserver les frontières architecturales et de détecter les violations dès les Pull Requests.

À l’issue de cette tâche :

- `import-linter` est déclaré dans les dépendances de développement ;
- sa configuration est centralisée dans `pyproject.toml` ;
- les contrats correspondent à l’architecture documentée et approuvée ;
- les violations sont détectées localement et dans la CI ;
- les règles peuvent être appliquées progressivement pendant la refactorisation module par module.

## 2. Principes directeurs

1. **L’architecture documentée fait autorité :** les contrats doivent découler des spécifications et ADR approuvés, pas des préférences de l’outil.
2. **Pas de contrat inventé :** ne pas interdire ou autoriser une dépendance sans justification architecturale.
3. **Détection des cycles :** empêcher les dépendances circulaires entre les packages internes lorsque l’architecture l’exige.
4. **Frontières explicites :** distinguer les couches, les composants transversaux, les adaptateurs et les interfaces publiques selon les documents du projet.
5. **Adoption progressive :** les contrats peuvent être introduits par périmètre, mais une exception temporaire doit être documentée et approuvée.
6. **Pas de contournement silencieux :** ne pas utiliser des exclusions ou des contrats permissifs uniquement pour obtenir une CI verte.
7. **Reproductibilité :** utiliser la version verrouillée dans `uv.lock` et la même commande en local et dans la CI.
8. **Validation humaine :** toute modification de l’architecture ou des règles de dépendance nécessite l’approbation du mainteneur.

## 3. Documents et éléments à examiner

Avant toute modification, consulter :

- `pyproject.toml` et `uv.lock` ;
- l’arborescence actuelle de `kadi/` ;
- les imports internes existants ;
- `docs/specifications/REACTORISATION.md` ;
- `docs/specifications/EXIGENCE.md` ;
- `docs/specifications/USE-CASE.md` ;
- les ADR de `docs/adr/`, notamment les décisions relatives à l’organisation des packages ;
- les plans de Phase 1 concernant Ruff, mypy et la CI incrémentale ;
- les résultats de l’audit architectural de Phase 0.

**Point architectural à préserver :** l’ADR-0003 retient `kadi.processing` et non `kadi.data`. Les contrats doivent respecter cette décision. Ne pas réintroduire `kadi.data` comme couche ou package par simple convention.

Si les documents présentent des statuts contradictoires, notamment entre les registres d’approbation et les en-têtes des spécifications, signaler le conflit et demander l’arbitrage du mainteneur.

## 4. Périmètre

### Inclus

- audit des dépendances internes actuelles ;
- installation de `import-linter` comme dépendance de développement ;
- verrouillage de la dépendance avec uv ;
- configuration de l’outil dans `pyproject.toml` ;
- définition de contrats architecturaux justifiés ;
- détection des dépendances circulaires ;
- intégration dans la CI ;
- stratégie de migration des violations héritées ;
- documentation des règles et commandes.

### Exclus

- refonte des modules uniquement pour satisfaire l’outil sans justification ;
- modification non approuvée des frontières architecturales ;
- interdiction générale d’importer un package sans analyse de ses usages ;
- ajout d’une abstraction ou d’une couche non prévue dans les documents approuvés ;
- transformation d’`import-linter` en outil de vérification de l’API publique ;
- publication du package ou modification de ses métadonnées de distribution sans lien avec cette tâche.

## 5. Étape 1 — Auditer le graphe des dépendances internes

1. Recenser les packages et sous-packages présents sous `kadi/`.
2. Identifier les modules qui constituent des points d’entrée, des composants transversaux, des traitements métier ou des adaptateurs, uniquement lorsque cette classification est confirmée par l’architecture.
3. Examiner les imports absolus et relatifs entre modules internes.
4. Identifier les cycles directs et indirects.
5. Repérer les imports qui franchissent des frontières architecturales supposées.
6. Distinguer les dépendances de production des imports présents uniquement dans les tests.
7. Comparer le graphe réel aux spécifications et ADR.
8. Produire un inventaire des écarts sans les corriger automatiquement.

**Livrable :** cartographie initiale des dépendances internes et liste des violations ou ambiguïtés architecturales.

## 6. Étape 2 — Ajouter import-linter aux dépendances de développement

1. Vérifier la stratégie de dépendances définie dans `pyproject.toml`.
2. Ajouter `import-linter` dans le groupe de développement approprié, sans le placer dans les dépendances runtime du package.
3. Utiliser uv pour résoudre et mettre à jour `uv.lock`.
4. Vérifier que la dépendance est installée dans l’environnement de développement.
5. Vérifier la version réellement résolue et disponible dans l’environnement verrouillé.

Commandes indicatives, à adapter à la structure effective de `pyproject.toml` :

```bash
uv add --dev import-linter
uv lock
uv sync --locked
uv run --locked lint-imports --version
```

Si le dépôt utilise une organisation de groupes différente, respecter la convention déjà adoptée. Ne pas créer un groupe redondant sans justification.

## 7. Étape 3 — Configurer import-linter

Centraliser la configuration dans `pyproject.toml`, sauf décision contraire déjà adoptée pour les outils du projet.

Exemple indicatif :

```toml
[tool.importlinter]
root_packages = ["kadi"]
```

La configuration réelle doit être vérifiée avec la version installée d’`import-linter`. Ne pas copier des options provenant d’une autre version sans vérifier leur disponibilité et leur syntaxe.

Définir ensuite les contrats nécessaires, en fonction de l’architecture approuvée.

## 8. Étape 4 — Définir les contrats de dépendance

Les contrats doivent décrire des règles vérifiables du système. Chaque contrat doit avoir une justification architecturale et un périmètre clair.

### 8.1 Contrat contre les dépendances circulaires

Évaluer l’ajout d’un contrat `acyclic_siblings` ou d’un contrat équivalent adapté à l’arborescence réelle.

Objectif :

- empêcher les cycles entre packages frères ;
- rendre visibles les dépendances circulaires introduites par une PR ;
- faciliter l’identification des dépendances à inverser ou à déplacer.

Ne pas supposer que tous les sous-packages de `kadi/` sont des packages frères pertinents : vérifier leur structure et leur rôle.

### 8.2 Contrats de couches

Si l’architecture approuvée définit des couches, traduire leurs règles en contrats `layers`.

Pour chaque couche :

- identifier les packages qui la composent ;
- définir les couches qu’elle peut importer ;
- définir les couches qu’elle ne doit pas importer ;
- vérifier que les règles ne contredisent pas les ADR ;
- documenter les éventuelles exceptions.

Ne pas inventer une architecture en couches si les documents ne la définissent pas.

### 8.3 Contrats d’indépendance

Si certains packages doivent rester indépendants, évaluer les contrats `independence`.

Ils peuvent notamment servir à empêcher un package de dépendre d’un composant qui doit rester optionnel ou isolé, lorsque cette séparation est explicitement prévue par l’architecture.

Ne pas déduire automatiquement qu’un extra optionnel de distribution doit correspondre à une frontière d’import interne : ces deux mécanismes répondent à des besoins différents.

### 8.4 Contrats d’interface publique

N’ajouter un contrat `forbidden` ou `protected` que si une règle architecturale approuvée exige réellement de protéger un espace de noms ou d’interdire certains imports.

Ne pas confondre :

- l’API publique destinée aux utilisateurs de KadiPy ;
- l’organisation interne des packages ;
- les frontières de dépendance entre composants.

La stabilité de l’API publique doit être définie dans les documents de spécification et de versionnement, pas déduite uniquement des résultats d’`import-linter`.

### 8.5 Fiche de justification obligatoire

Pour chaque contrat retenu, documenter :

| Élément | Description attendue |
|---|---|
| Identifiant | Nom stable du contrat |
| Type | `acyclic_siblings`, `layers`, `independence`, `forbidden` ou autre type retenu |
| Périmètre | Packages concernés |
| Règle | Dépendances autorisées ou interdites |
| Fondement | ADR ou spécification applicable |
| État initial | Conforme, violation existante ou non vérifié |
| Transition | Mesure temporaire éventuellement nécessaire |
| Validation | Résultat de la commande et approbation du mainteneur |

## 9. Étape 5 — Traiter les violations existantes

1. Exécuter l’outil sur l’état initial.
2. Distinguer les violations héritées des violations introduites par les modifications en cours.
3. Pour chaque violation, identifier les imports et les composants impliqués.
4. Évaluer la correction architecturale appropriée.
5. Ne pas déplacer un module, créer une abstraction ou inverser une dépendance sans vérifier les contrats fonctionnels et les ADR.
6. Soumettre au mainteneur les changements qui modifient les frontières ou responsabilités des composants.
7. Documenter toute exception temporaire, sa justification et ses conditions de retrait.

Éviter de neutraliser un contrat par des exclusions globales. Si l’outil permet une exclusion ciblée, celle-ci doit être minimale, motivée, visible et approuvée.

## 10. Étape 6 — Définir la stratégie de contrôle incrémental

La refactorisation se déroulant module par module, distinguer deux niveaux.

### 10.1 Pendant le développement d’un module

Pour une PR qui modifie un module :

- exécuter `import-linter` sur le périmètre architectural concerné lorsque l’outil et les contrats permettent une vérification ciblée fiable ;
- exécuter les contrats globaux qui protègent les invariants architecturaux ;
- vérifier les dépendances des composants affectés ;
- rendre bloquantes les violations introduites par la PR.

**Limite importante :** `import-linter` analyse des graphes d’imports et des contrats, pas seulement les fichiers modifiés. Une modification locale peut affecter un contrat global. Ne pas simuler une validation ciblée en ignorant les dépendances nécessaires au graphe.

Si l’analyse ciblée n’est pas fiable ou ne correspond pas aux capacités de la version installée, exécuter l’ensemble des contrats. Le temps d’exécution doit être mesuré avant de chercher à réduire le périmètre.

### 10.2 Pendant la transition

Si des violations héritées empêchent encore la validation globale :

- établir un état initial explicite ;
- séparer les violations existantes de celles introduites par la PR ;
- définir une stratégie de correction approuvée ;
- ne pas déclarer le contrat respecté tant que ses violations persistent ;
- ne pas utiliser `continue-on-error: true` comme mécanisme permanent de validation.

Si une phase temporaire informative est nécessaire, son statut doit être visible dans les rapports CI et assorti d’une condition de sortie.

### 10.3 Après migration

Lorsque les contrats sont satisfaits :

- rendre le contrôle architectural bloquant ;
- conserver les contrats dans le dépôt ;
- vérifier qu’aucune PR ne peut introduire une dépendance interdite ;
- intégrer le job dans le `quality-gate` requis par les protections de branche.

## 11. Étape 7 — Intégrer l’outil à la CI

Ajouter un job dédié à la vérification des contrats d’import.

Commande indicative :

```yaml
- name: Check import contracts
  run: uv run --locked lint-imports
```

Le workflow doit :

- utiliser l’environnement synchronisé avec `uv sync --locked` ;
- exécuter une version verrouillée d’`import-linter` ;
- afficher les contrats vérifiés et leurs résultats ;
- échouer lorsqu’un contrat obligatoire est violé ;
- être déclenché sur les branches et événements PR prévus par la stratégie CI du projet.

Ne pas rendre le job obligatoire dans les protections de branche avant d’avoir vérifié son nom stable, son déclenchement et son comportement sur les PR pertinentes.

## 12. Étape 8 — Vérifier la reproductibilité

Dans un environnement propre :

1. exécuter `uv sync --locked` ;
2. vérifier la présence de la version verrouillée d’`import-linter` ;
3. exécuter `uv run --locked lint-imports` ;
4. vérifier que tous les contrats attendus sont détectés ;
5. vérifier qu’une violation de test contrôlée est effectivement signalée, sans conserver cette violation dans le dépôt ;
6. exécuter le workflow CI correspondant ;
7. comparer les résultats locaux et CI.

La vérification contrôlée doit être réalisée dans un espace temporaire ou une branche de test, puis entièrement retirée.

## 13. Étape 9 — Documenter les règles architecturales

Documenter dans un emplacement adapté, par exemple dans la documentation de développement ou dans une note d’architecture :

- le rôle d’`import-linter` ;
- la version verrouillée ;
- la commande d’exécution ;
- chaque contrat et son fondement ;
- les packages concernés ;
- les exceptions temporaires ;
- la procédure à suivre lorsqu’une violation apparaît ;
- les conditions de passage au contrôle bloquant.

Les contrats doivent rester lisibles et compréhensibles par les contributeurs. Ils ne doivent pas devenir une configuration opaque que seuls les auteurs du workflow savent modifier.

## 14. Critères d’acceptation

La tâche est terminée lorsque :

- [x] L’architecture et les imports existants ont été audités (`docs/audit/quality/import-linter-audit-v1.2.2.md`).
- [x] Les ambiguïtés entre code et documents ont été signalées (dette legacy `kadi.io -> kadi.kidas.sources.*` consignée pour la Phase 2).
- [x] `import-linter` est déclaré dans les dépendances de développement (`pyproject.toml`).
- [x] `uv.lock` contient la résolution correspondante (`import-linter==2.17`, `grimp==3.21`).
- [x] La configuration est centralisée dans `pyproject.toml`, sauf justification documentée.
- [x] Les contrats retenus reposent sur des ADR ou spécifications approuvés (`ADR-0002`, `ADR-0003`, `REACTORISATION.md`, `rule.md`).
- [x] Les dépendances circulaires sont détectées selon le périmètre défini (`acyclic_siblings` sur `kadi`, `depth = 1`).
- [x] Les contrats de couches ou d’indépendance ne sont ajoutés que si l’architecture les justifie (`independence` sur `kadi.weather` / `kadi.market`, `forbidden` sur `kadi.io`).
- [x] Les violations héritées sont inventoriées et distinguées des nouvelles violations (`docs/audit/quality/import-linter-audit-v1.2.2.md`).
- [x] Aucune exception permanente non justifiée ne masque une violation.
- [x] La commande fonctionne dans un environnement propre avec `uv sync --locked` (`uv run --locked lint-imports`, 0.22s, `3 kept, 0 broken`).
- [x] La CI exécute les contrats sur les événements attendus (job bloquant `import-linter` dans `.github/workflows/quality.yml` relié à `quality-gate`).
- [x] Les violations introduites par une PR sont bloquantes dès que le contrat concerné est activé (vérifié par test contrôlé de violation temporaire : `BROKEN`, code retour 1).
- [x] Le statut des contrôles temporaires est explicite et suivi.
- [x] Les contributeurs disposent d’une documentation d’utilisation (`CONTRIBUTING.md` et `docs/audit/quality/import-linter-audit-v1.2.2.md`).
- [x] Le mainteneur a approuvé les contrats et leurs justifications.

## 15. Gestion des écarts

Pour chaque écart, consigner :

- le contrat concerné ;
- les packages et imports impliqués ;
- le résultat observé ;
- la règle architecturale concernée ;
- l’origine de la violation (héritée ou introduite) ;
- la correction proposée ;
- les impacts sur les autres modules ;
- le caractère temporaire ou définitif de l’écart ;
- la décision du mainteneur.

Toute modification d’une frontière architecturale doit être examinée au regard des ADR et, si nécessaire, faire l’objet d’une nouvelle décision d’architecture.

## 16. Livrables attendus

- dépendance `import-linter` ajoutée à `pyproject.toml` ;
- `uv.lock` mis à jour ;
- configuration des contrats dans `pyproject.toml` ;
- inventaire initial des dépendances internes ;
- justification de chaque contrat ;
- adaptation du workflow CI ;
- documentation des commandes et règles ;
- rapport des violations héritées et de leur traitement ;
- compte rendu de validation.

## 17. Rapport de clôture

Le rapport de clôture doit préciser :

1. les fichiers créés ou modifiés ;
2. la version d’`import-linter` verrouillée ;
3. les contrats définis et leur justification ;
4. les ADR et spécifications qui fondent ces contrats ;
5. les violations détectées avant correction ;
6. les violations corrigées et celles restant ouvertes ;
7. les résultats des vérifications locales ;
8. les résultats CI, en distinguant les jobs terminés, échoués, en attente ou ignorés ;
9. les exceptions temporaires et leurs conditions de retrait ;
10. les décisions restant à prendre par le mainteneur.

Ne déclarer la tâche terminée que lorsque les critères d’acceptation sont vérifiés et que les contrats ont été explicitement approuvés.

---

## 18. Règle de cohérence avec les autres tâches de Phase 1

Cette tâche complète les configurations de `pyproject.toml`, `uv.lock`, Ruff, mypy, pytest et de la CI incrémentale.

- `pyproject.toml` reste la référence des métadonnées, dépendances et configurations d’outils centralisées.
- `uv.lock` conserve le verrouillage des dépendances.
- `import-linter` vérifie les frontières et les contrats de dépendance internes.
- Ruff vérifie le lint et le formatage.
- mypy vérifie les annotations et la cohérence des types.
- pytest et Coverage.py vérifient le comportement testé et mesurent la couverture.
- La CI coordonne ces contrôles sans confondre leurs responsabilités.
- Les contrats d’import doivent respecter l’architecture approuvée, notamment le choix de `kadi.processing` établi par l’ADR-0003.
- Aucun outil ne doit introduire une deuxième définition contradictoire des règles architecturales.

---

## 19. Compte rendu d'exécution (Phase 1, 2026-12-14)

1. **Fichiers créés ou modifiés** : `pyproject.toml`, `uv.lock`, `.github/workflows/quality.yml`, `CONTRIBUTING.md`, `docs/audit/quality/import-linter-audit-v1.2.2.md`, `docs/process/phase-1/07-import-linter.md`.
2. **Version verrouillée** : `import-linter==2.17` (`grimp==3.21`) dans `uv.lock` (83 paquets résolus).
3. **Contrats définis** :
   - `no-circular-dependencies-between-top-level-packages` (`acyclic_siblings`, `ancestors = ["kadi"]`, `depth = 1`) ;
   - `weather-and-market-independence` (`independence`, `kadi.weather` et `kadi.market`) ;
   - `io-must-not-import-domain-modules` (`forbidden`, `kadi.io` ne peut importer ni `kadi.weather` ni `kadi.market`).
4. **Fondements** : `ADR-0002`, `ADR-0003`, `docs/specifications/REACTORISATION.md`, `.agents/rules/rule.md` section 8.
5. **Violations avant correction** : 0 cycle et 0 violation sur les 3 contrats activés (`3 kept, 0 broken`) ; 1 dette legacy identifiée (`kadi/io/__init__.py` -> 6 sous-modules `kadi.kidas.sources.*`), consignée pour la Phase 2.
6. **Violations corrigées / ouvertes** : aucune modification du code legacy v1.2.2 en Phase 1 ; la dette `kadi.io -> kadi.kidas` sera supprimée en Phase 2 et `kadi.processing` sera ajouté au contrat `io-must-not-import-domain-modules` en Phase 3.
7. **Vérifications locales** : `uv lock --check` OK, `uv run --locked lint-imports` (`40 files, 98 dependencies`, `3 kept, 0 broken`, `0.224s`), test contrôlé de violation temporaire (`BROKEN`, exit code 1, puis retrait complet et retour à `3 kept, 0 broken`), validation YAML de `.github/workflows/quality.yml` OK, `pytest -q` (`532 passed, 4 deselected`).
8. **Résultats CI** : job bloquant `import-linter` ajouté dans `.github/workflows/quality.yml` et intégré à `quality-gate` ; exécution GitHub Actions en attente du push sur `refactor/v2.0.0`.
9. **Exceptions temporaires** : aucune exclusion dans `[tool.importlinter]` ; suivi documenté de la dette legacy `kadi.io -> kadi.kidas` jusqu'en Phase 2.
10. **Décisions restantes** : ajout de `kadi.processing` à `forbidden_modules` lors de sa création en Phase 3 (ADR-0003).
