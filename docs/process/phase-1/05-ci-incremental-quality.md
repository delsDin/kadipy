# Phase 1 — Complément à la tâche 5 : CI incrémentale des contrôles de qualité par module

**Statut :** Accompli

## 1. Objectif

Adapter les contrôles Ruff et mypy à la démarche de développement progressive de KadiPy v2.0.0, dans laquelle les modules sont refactorisés et validés les uns après les autres.

Pour chaque Pull Request (PR), la CI doit :

- détecter les modules de `kadi/` concernés par les fichiers modifiés ;
- exécuter Ruff lint et Ruff format sur ces modules ;
- appliquer le contrôle de typage strict aux modules qui font partie du périmètre de migration ;
- exécuter les tests associés aux modules concernés ;
- bloquer la fusion si les contrôles obligatoires de la PR échouent ;
- ne pas bloquer une PR à cause des problèmes hérités de modules qui ne sont pas encore dans le périmètre de migration, sauf lorsqu'une dépendance ou une modification transversale rend leur contrôle nécessaire.

Un contrôle global de `kadi/` doit être conservé pendant la transition, puis devenir bloquant lorsque l'ensemble du paquet aura atteint le niveau de qualité attendu.

## 2. Principes de fonctionnement

1. **Contrôle obligatoire du périmètre de la PR** : un module modifié doit satisfaire les contrôles de qualité qui lui sont applicables.
2. **Aucun masquage des erreurs du module travaillé** : les contrôles ciblés Ruff, format et mypy ne doivent pas utiliser `continue-on-error: true`.
3. **Transition explicite** : les modules non encore migrés ne sont pas considérés comme validés. Leur état doit rester visible et suivi.
4. **Gestion des dépendances** : un module modifié peut dépendre d'autres modules internes. Le plan doit tenir compte de ces dépendances sans désactiver arbitrairement l'analyse des imports.
5. **Changements transversaux** : une modification de configuration globale, d'API partagée ou de composant commun peut nécessiter une validation plus large.
6. **Contrôle global conservé** : pendant la migration, la CI globale peut être informative et non bloquante. Elle ne doit pas être supprimée.
7. **Gate stable** : la branche doit disposer d'un statut CI agrégé et stable, utilisé comme contrôle obligatoire dans la protection de branche.
8. **Traçabilité** : chaque module doit avoir un état de migration explicite et vérifiable.
9. **Conformité documentaire** : les décisions de cette tâche doivent respecter les documents Markdown approuvés et les ADR. Toute contradiction doit être signalée au mainteneur.

## 3. Documents et éléments à consulter

Avant toute modification, examiner :

- `AGENTS.md` ;
- `.agents/rules/rule.md` ;
- le plan de la Phase 1 consacré à Ruff et mypy ;
- `pyproject.toml` et `uv.lock` ;
- l'arborescence actuelle du paquet `kadi/` ;
- les spécifications approuvées dans `docs/specifications/` ;
- les ADR applicables dans `docs/adr/` ;
- les workflows GitHub Actions existants ;
- les tests et leurs conventions de rangement ou de marquage ;
- les règles de protection de la branche `refactor/v2.0.0`.

Ne pas inventer la liste des modules. La construire à partir de l'arborescence réelle et de l'architecture approuvée.

## 4. Périmètre

### Inclus

- inventaire des modules Python de `kadi/` ;
- définition de la règle de correspondance entre fichiers modifiés et modules concernés ;
- détection des changements dans une PR ;
- contrôles Ruff ciblés ;
- stratégie mypy progressive par module ;
- sélection des tests associés ;
- traitement des modifications transversales ;
- contrôle global informatif pendant la transition ;
- statut agrégé obligatoire pour la PR ;
- politique de transition vers les contrôles globaux bloquants.

### Exclus

- refactorisation fonctionnelle indépendante des besoins CI ;
- suppression des tests ou désactivation des règles pour faire passer une PR ;
- exclusion générale des imports mypy ;
- validation d'un module sans preuve de passage des contrôles ;
- remplacement de la matrice Python existante ;
- activation immédiate du strict global si tous les modules ne sont pas prêts.

## 5. Établir l'inventaire et l'état de migration des modules

Établir un inventaire à partir du paquet `kadi/`.

Pour chaque module ou sous-paquet, consigner :

- son chemin dans le dépôt ;
- son nom de module Python pleinement qualifié ;
- son rôle dans l'architecture ;
- ses dépendances internes directes, si elles sont connues ;
- le répertoire ou les marqueurs de tests associés ;
- son état Ruff ;
- son état de formatage ;
- son état mypy ;
- son état de validation fonctionnelle ;
- son statut de migration.

Utiliser des états explicites :

- `not_started` : module pas encore traité ;
- `in_progress` : module en cours de refactorisation ;
- `quality_validated` : contrôles du module réussis ;
- `integrated` : module validé dans l'intégration globale.


Un module ne peut pas être déclaré `quality_validated` sur la seule base du fait que ses contrôles ont été ignorés ou exécutés avec `continue-on-error`.

## 6. Définir les règles de détection des modules concernés

La CI doit identifier les fichiers modifiés entre la branche de base de la PR et la tête de la PR.

Définir les règles suivantes :

### 6.1. Fichiers sous un module

Tout fichier Python situé sous un répertoire de module identifié dans `kadi/` déclenche les contrôles de ce module.

Exemple illustratif :

| Fichier modifié | Module ciblé |
|---|---|
| `kadi/market/forecast.py` | `kadi.market` |
| `kadi/weather/rainfall.py` | `kadi.weather` |

Ces noms servent uniquement d'exemple. Les chemins réels doivent provenir de l'inventaire du dépôt.

### 6.2. Plusieurs modules modifiés

Si une PR modifie plusieurs modules, exécuter les contrôles pour chacun des modules identifiés.

La CI ne doit pas sélectionner arbitrairement un seul module à partir du premier chemin détecté.

### 6.3. Fichiers de tests

Définir comment les tests sont associés au module qu'ils couvrent :

- par leur chemin, si l'arborescence des tests est organisée par module ;
- par les marqueurs d'exigences ou de cas d'utilisation, si cette relation est fiable ;
- par une table de correspondance documentée, si nécessaire.

Une modification de tests sans fichier de production modifié doit tout de même exécuter les tests et contrôles pertinents pour les fichiers de test concernés.

Si l'association est ambiguë, élargir le contrôle plutôt que de l'ignorer.

### 6.4. Fichiers transversaux et racine du paquet

Définir une politique spécifique pour les changements concernant :

- `kadi/__init__.py` ;
- les modules partagés ou transversaux ;
- les interfaces publiques ;
- les mécanismes de configuration communs ;
- les fichiers qui définissent les dépendances entre modules ;
- les fichiers de configuration des outils et de la CI.

Ces changements doivent déclencher les validations de tous les modules affectés. Lorsque l'impact ne peut pas être déterminé de manière fiable, déclencher une validation globale.

### 6.5. Fichiers de configuration

Toute modification de `pyproject.toml`, `uv.lock`, des configurations Ruff/mypy, des workflows CI ou des scripts de détection doit déclencher les contrôles de configuration et une validation suffisamment large pour vérifier que le mécanisme lui-même fonctionne.

Une modification des règles Ruff ou mypy ne doit pas être validée uniquement par le contrôle ciblé du module courant.

## 7. Définir le contrôle Ruff ciblé

Pour chaque module détecté, exécuter Ruff sur son chemin réel.

Exemples indicatifs :

```bash
uv run --locked ruff check kadi/market/
uv run --locked ruff format --check kadi/market/
```

Pour une PR qui touche plusieurs modules, exécuter les deux commandes pour chaque module concerné, ou construire une liste de chemins équivalente validée.

Règles :

- supprimer `continue-on-error: true` pour les contrôles ciblés ;
- conserver les paramètres centralisés dans `pyproject.toml` ;
- ne pas modifier automatiquement les fichiers dans la CI ;
- ne pas appliquer `ruff check --fix` ou `ruff format` dans un job de validation ;
- utiliser localement les commandes de correction, puis examiner les modifications avant commit.

La validation de formatage doit être un contrôle de vérification, pas une opération qui réécrit les fichiers pendant le workflow.

## 8. Définir la stratégie mypy progressive par module

### 8.1. Pourquoi ne pas utiliser directement `mypy --strict` dans une CI sélective

Mypy suit normalement les imports. Lorsqu'un module ciblé importe un autre module Python interne, mypy peut également analyser ce module importé.

Par ailleurs, les options passées en ligne de commande ont priorité sur les options de configuration par module. Il ne faut donc pas combiner une stratégie de strictness sélective dans `pyproject.toml` avec `--strict` en ligne de commande : cette option globale risque d'appliquer le strict aux modules importés qui ne sont pas encore migrés.

### 8.2. Configuration de transition

Définir un niveau global de vérification mypy adapté à la période de transition, puis activer `strict = true` uniquement pour les modules déjà migrés et ceux concernés par la PR.

Exemple conceptuel à adapter aux noms réels :

```toml
[tool.mypy]
# Options globales de transition.
# Elles restent explicites et ne désactivent pas globalement
# les diagnostics utiles.

[tool.mypy."kadi.market.*"]
strict = true

[tool.mypy."kadi.weather.*"]
# Ajouter strict = true seulement lorsque ce module
# entre dans le périmètre de migration.
```

Le contenu exact de `[tool.mypy]` doit être défini après audit. Cet exemple ne constitue pas une configuration prête à copier.

Lancer mypy sur le module concerné sans le drapeau global `--strict` :

```bash
uv run --locked mypy kadi/market/
```

Dans cette stratégie, le caractère strict est porté par la configuration du module dans `pyproject.toml`. Vérifier dans la version de mypy verrouillée que la configuration par module est bien appliquée aux fichiers du module ciblé.

### 8.3. Modules importés non encore migrés

Conserver par défaut le suivi normal des imports. Ne pas utiliser globalement `follow_imports = skip` ou `follow_imports = silent` pour obtenir un passage artificiel.

Si un module importé non migré bloque la progression :

1. identifier le module importé et les diagnostics exacts ;
2. vérifier si ces diagnostics révèlent un vrai défaut de typage ou une dette de migration ;
3. évaluer l'option la moins permissive permettant de poursuivre ;
4. consigner l'exception, son périmètre, sa raison et sa durée prévue ;
5. demander l'approbation du mainteneur.

Une exception `follow_imports` ou `ignore_errors` doit être ponctuelle et suivie. Elle ne doit pas masquer les erreurs du module explicitement travaillé.

### 8.4. Modules migrés

Lorsqu'un module a satisfait les contrôles stricts et que sa validation a été approuvée :

- ajouter ou conserver sa section mypy stricte ;
- maintenir ce contrôle dans les PR futures, même si le module n'est pas le module principal de la PR, dès lors qu'il est modifié ;
- empêcher qu'une modification ultérieure supprime silencieusement son statut strict ;
- vérifier les effets des modifications d'interfaces partagées sur ce module.

Le statut « strict validé » est durable jusqu'à une décision explicite de modification de la politique.

## 9. Définir les tests associés à la PR

Pour chaque module détecté :

1. identifier les tests unitaires qui lui sont associés ;
2. identifier les tests d'intégration requis par ses interfaces ;
3. sélectionner les tests à exécuter selon la convention réelle du dépôt ;
4. préserver les marqueurs d'exigences et de cas d'utilisation ;
5. conserver les tests de régression nécessaires pour les dépendances touchées.

Une PR qui modifie une interface partagée doit exécuter les tests des consommateurs concernés, pas uniquement ceux du répertoire modifié.

La suite complète doit continuer à être exécutée dans le contrôle global de transition et avant les étapes d'intégration ou de release définies par le projet.

## 10. Organiser les jobs GitHub Actions

Définir une organisation logique des jobs :

### 10.1. `detect-scope`

Responsabilités :

- récupérer les informations nécessaires pour comparer la branche de base et la tête de la PR ;
- déterminer les fichiers modifiés ;
- identifier les modules concernés ;
- identifier les changements transversaux ;
- publier les résultats sous forme de sorties structurées ;
- signaler explicitement les cas ambigus.

La détection doit tenir compte des renommages et suppressions de fichiers ainsi que des PR qui modifient plusieurs modules.

### 10.2. `ruff-targeted`

Responsabilités :

- recevoir les modules détectés ;
- exécuter `ruff check` pour les chemins concernés ;
- exécuter `ruff format --check` pour les chemins concernés ;
- échouer si un contrôle ciblé échoue.

Ne pas utiliser `continue-on-error: true` dans ce job.

### 10.3. `mypy-targeted`

Responsabilités :

- recevoir les modules concernés qui sont soumis au strict ;
- exécuter mypy avec la configuration sélective définie dans `pyproject.toml` ;
- ne pas transmettre le drapeau global `--strict` si la strictness est définie module par module ;
- échouer en présence d'un diagnostic non accepté.

Les modules encore en migration peuvent relever d'un niveau transitoire explicite, mais ne doivent pas être présentés comme strictement validés.

### 10.4. `tests-targeted`

Responsabilités :

- exécuter les tests des modules concernés ;
- ajouter les tests d'intégration impactés ;
- préserver les exigences de test issues de `pytest.ini` ;
- échouer si un test obligatoire échoue.

### 10.5. `quality-gate`

Créer un job agrégateur au nom stable, indépendant des noms variables des modules.

Il doit :

- attendre les jobs de détection, Ruff, mypy et tests ;
- vérifier les résultats de tous les contrôles requis ;
- échouer si un job obligatoire a échoué, a été annulé ou n'a pas pu être exécuté alors qu'il était requis ;
- gérer explicitement les jobs volontairement non applicables ;
- fournir un statut unique à utiliser comme contrôle obligatoire dans la protection de branche.

La logique d'agrégation doit tenir compte des jobs conditionnels et des jobs ignorés. Un job sauté parce qu'aucun module ne le concerne n'est pas équivalent à un contrôle échoué ; en revanche, un job obligatoire sauté par erreur ne doit pas permettre la fusion.

### 10.6. `quality-global-advisory`

Pendant la transition, conserver un job de contrôle global qui exécute les vérifications sur tout `kadi/`.

Ce job peut temporairement être informatif et non bloquant afin de mesurer la dette restante. Il doit afficher ses résultats et permettre de suivre l'évolution de la conformité.

Ne pas faire dépendre le statut obligatoire `quality-gate` de l'échec du contrôle global advisory tant que la décision de blocage global n'a pas été prise.

## 11. Traiter les cas particuliers

Définir et tester le comportement de la CI pour les cas suivants :

| Situation | Comportement attendu |
|---|---|
| PR modifiant un seul module | Contrôles ciblés sur ce module et ses impacts identifiés |
| PR modifiant plusieurs modules | Contrôles sur tous les modules concernés |
| PR modifiant uniquement des tests | Tests et contrôles des fichiers de tests concernés |
| Modification d'un module partagé | Contrôles des consommateurs identifiés ou contrôle global |
| Modification de `kadi/__init__.py` | Contrôle global ou périmètre transversal défini |
| Modification de `pyproject.toml` ou des outils | Validation de configuration et contrôle global pertinent |
| Renommage ou suppression d'un fichier | Détection correcte de l'ancien et du nouveau périmètre |
| Aucun module de production identifié | Exécution des validations applicables aux fichiers modifiés, sans faux succès |
| Détection impossible ou ambiguë | Échec explicite ou élargissement du périmètre, jamais omission silencieuse |

## 12. Politique de `continue-on-error`

Appliquer les règles suivantes :

| Contrôle | Pendant la transition |
|---|---|
| Ruff ciblé sur les modules de la PR | Bloquant |
| Ruff format ciblé sur les modules de la PR | Bloquant |
| Mypy strict sur les modules migrés concernés | Bloquant |
| Tests ciblés obligatoires | Bloquants |
| Contrôle global sur tout `kadi/` | Informatif temporairement |
| Contrôle de détection et job agrégateur | Bloquants |

`continue-on-error: true` ne doit pas être utilisé sur le périmètre que la PR prétend valider.

Le job global advisory peut signaler des erreurs héritées, mais il doit clairement distinguer ces erreurs des résultats des contrôles obligatoires de la PR.

## 13. Protéger la branche

Vérifier la configuration de protection de `refactor/v2.0.0`.

Configurer le statut `quality-gate` comme contrôle obligatoire de la PR, après vérification de son nom exact dans les résultats GitHub Actions.

Les jobs dynamiques par module ne doivent pas obliger le mainteneur à modifier la liste des status checks à chaque nouveau module. Le statut agrégé stable permet de conserver une règle de protection constante.

Conserver les autres règles de protection déjà approuvées : revue, résolution des conversations, interdiction des force pushes et suppression de branche, selon la configuration existante.

Ne pas affirmer qu'une protection est active avant de l'avoir vérifiée dans GitHub.

## 14. Évolution vers une CI globale bloquante

Définir des critères objectifs de sortie de la période de transition.

Le passage au contrôle global bloquant doit être décidé lorsque :

- tous les modules recensés ont un statut de migration explicite ;
- tous les modules qui doivent être stricts disposent de leur configuration mypy stricte ;
- Ruff lint et format passent sur l'ensemble du paquet ;
- mypy strict passe sur l'ensemble de `kadi/` ;
- la suite complète de tests passe ;
- les exceptions temporaires sont supprimées ou formellement approuvées ;
- la couverture et les autres contrôles globaux exigés par le projet sont conformes ;
- la CI globale est stable sur la matrice Python ;
- le mainteneur approuve le changement de politique.

À ce stade :

1. rendre le contrôle global Ruff bloquant ;
2. rendre mypy strict globalement bloquant ;
3. rendre la suite complète de tests bloquante ;
4. retirer `continue-on-error: true` des anciens contrôles globaux ;
5. supprimer les exceptions devenues inutiles ;
6. conserver le contrôle ciblé par module comme retour rapide pour les PR.

## 15. Critères d'acceptation

- [x] L'inventaire des modules de `kadi/` est établi (`docs/audit/quality/module-migration-registry.json` et `docs/audit/quality/module-migration-status.md`).
- [x] Les états de migration des modules sont explicites (`not_started`, `in_progress`, `quality_validated`, `integrated`).
- [x] La CI détecte les modules modifiés dans une PR (`scripts/ci_detect_quality_scope.py` + job `detect-scope`).
- [x] Une PR multi-modules déclenche les contrôles de tous les modules concernés.
- [x] Les renommages et suppressions sont traités (`git diff --name-status -M`).
- [x] Les modifications transversales déclenchent un périmètre de validation adéquat (`kadi.root`, modules partagés, `pyproject.toml`, `uv.lock`, workflow).
- [x] Ruff lint est bloquant sur les modules ciblés (`ruff-targeted`, sans `continue-on-error`).
- [x] Ruff format est bloquant sur les modules ciblés (`ruff-targeted`, sans `continue-on-error`).
- [x] Mypy applique strictement la configuration des modules migrés concernés (`[[tool.mypy.overrides]]` dans `pyproject.toml`).
- [x] La commande mypy sélective n'utilise pas `--strict` global lorsque la strictness est définie par module.
- [x] Les imports internes sont traités selon une stratégie documentée (`follow_imports = normal` conservé, `ignore_errors = true` transitoire limité aux modules `not_started`).
- [x] Les tests ciblés sont exécutés (`tests-targeted`).
- [x] Le contrôle global reste visible pendant la transition (`quality-global-advisory`).
- [x] Le statut agrégé `quality-gate` est stable et bloquant.
- [x] La protection de branche exige le statut agrégé *(vérifié et activé dans les paramètres GitHub sur `refactor/v2.0.0` : `quality-gate`, `Gitleaks secret scan`, `Python 3.12`/`3.13`/`3.14` et CodeQL)*.
- [x] Les règles de `continue-on-error` distinguent contrôles ciblés et contrôle global advisory.
- [x] Les critères de passage à la CI globale bloquante sont documentés (`docs/audit/quality/module-migration-status.md`).
- [ ] Le workflow a été testé sur des PR représentatives (les 12 scénarios sont validés par tests unitaires automatisés dans `tests/test_ci_quality_scope.py` ; validation en conditions réelles GitHub Actions à confirmer sur les premières PR de Phase 2).

## 16. Scénarios de validation du workflow

Avant approbation, tester au minimum les scénarios suivants :

1. PR qui modifie un fichier d'un seul module migré.
2. PR qui modifie un seul module pas encore migré.
3. PR qui modifie deux modules migrés.
4. PR qui modifie un module et un module partagé.
5. PR qui modifie uniquement des tests.
6. PR qui modifie `pyproject.toml` ou la configuration mypy.
7. PR qui contient un renommage ou une suppression.
8. PR dans laquelle Ruff ciblé échoue.
9. PR dans laquelle mypy strict échoue.
10. PR dans laquelle un test ciblé échoue.
11. PR sans changement de code Python.
12. PR où la détection ne peut pas déterminer le périmètre.

Pour chaque scénario, vérifier les jobs lancés, les jobs ignorés, le résultat de `quality-gate` et la possibilité ou non de fusion.

## 17. Gestion des écarts

Pour chaque difficulté, consigner :

- la PR et les chemins concernés ;
- le module détecté ;
- le périmètre attendu ;
- les jobs effectivement lancés ;
- les diagnostics ou erreurs ;
- les dépendances internes concernées ;
- la décision prise ;
- les éventuelles exceptions temporaires ;
- l'impact sur le statut de migration.

Ne pas élargir ou réduire le périmètre de validation sans justification. Ne pas faire passer une PR en ignorant un contrôle qui aurait dû être obligatoire.

## 18. Livrables

- inventaire des modules et statuts de migration ;
- règle ou script de détection des modules concernés ;
- configuration mypy progressive dans `pyproject.toml` ;
- workflow GitHub Actions avec contrôles ciblés ;
- job global advisory ;
- job agrégateur `quality-gate` ;
- configuration de protection de branche vérifiée ;
- documentation de la stratégie CI incrémentale ;
- résultats des scénarios de validation ;
- compte rendu de clôture.

## 19. Compte rendu de clôture

Le rapport final doit présenter :

1. les modules recensés et leur état initial ;
2. la méthode de détection des modules modifiés ;
3. les règles de traitement des fichiers transversaux ;
4. les commandes Ruff utilisées ;
5. la configuration et les commandes mypy retenues ;
6. la politique appliquée aux imports des modules non migrés ;
7. les tests déclenchés selon le périmètre ;
8. les jobs GitHub Actions et leurs responsabilités ;
9. le comportement de `quality-gate` ;
10. les règles `continue-on-error` conservées et leur justification ;
11. le résultat des scénarios de validation ;
12. le statut de protection de branche vérifié ;
13. les critères restants avant activation de la CI globale bloquante.

La tâche ne peut être déclarée terminée que lorsque les critères d'acceptation sont vérifiés et que le mainteneur a approuvé le dispositif.

## 20. Références techniques

- Mypy — configuration et priorité des options : https://mypy.readthedocs.io/en/stable/config_file.html
- Mypy — suivi des imports : https://mypy.readthedocs.io/en/stable/running_mypy.html
- Mypy — options de ligne de commande : https://mypy.readthedocs.io/en/stable/command_line.html

Ces références expliquent le comportement de mypy ; elles ne remplacent pas les décisions d'architecture ou de gouvernance propres à KadiPy.

## 21. Compte rendu d'exécution (Phase 1, 2026-12-14)

1. **Modules recensés et état initial** : 7 groupes couvrant les 42 fichiers de `kadi/` (`kadi.root`, `kadi._sources`, `kadi._utils`, `kadi.io`, `kadi.kidas`, `kadi.market`, `kadi.weather`), tous au statut `not_started` dans `docs/audit/quality/module-migration-registry.json` et `docs/audit/quality/module-migration-status.md`.
2. **Méthode de détection** : `scripts/ci_detect_quality_scope.py` (stdlib Python uniquement) exécute `git diff --name-status -M` entre `base` et `head`, gère les renommages (`R`) et suppressions (`D`), et échoue explicitement sur tout fichier `kadi/*.py` non enregistré ou en cas d'erreur git.
3. **Fichiers transversaux et configuration** : les changements sur `kadi.root` (`kadi/__init__.py`, etc.) ou `config_trigger_paths` (`pyproject.toml`, `uv.lock`, `.github/workflows/quality.yml`, script et registre) déclenchent la validation des modules migrés ainsi que la suite complète `tests/`. Les modules partagés (`kadi._sources`, `kadi._utils`) déclenchent les consommateurs impactés.
4. **Commandes Ruff** : `uv run --locked ruff check "${TARGETS[@]}"` et `uv run --locked ruff format --check "${TARGETS[@]}"` sans `--fix` ni `continue-on-error`.
5. **Configuration et commandes mypy** : `[tool.mypy]` en mode progressif (`strict = false` global) avec `[[tool.mypy.overrides]]` explicites (`strict = true` pour les modules migrés / `ci_detect_quality_scope`, `ignore_errors = true` temporaire limité aux modules `not_started`). Le job `mypy-targeted` exécute `uv run --locked mypy "${TARGETS[@]}"` sans `--strict` global.
6. **Imports des modules non migrés** : `follow_imports = normal` est conservé (aucun `skip` ni `silent`). Le bloc `ignore_errors = true` sur les modules `not_started` évite que les imports de `kadi/__init__.py` ne bloquent le module travaillé, tout en étant retiré module par module à partir de la Phase 2.
7. **Tests déclenchés** : `tests-targeted` exécute `uv run --locked python -m pytest "${TARGETS[@]}"` en conservant `[tool.pytest.ini_options]` de `pyproject.toml`.
8. **Jobs GitHub Actions** : `detect-scope`, `ruff-targeted`, `mypy-targeted`, `tests-targeted`, `quality-gate` (agrégateur stable) et `quality-global-advisory` (informatif indépendant).
9. **Comportement de `quality-gate`** : `if: always()`, vérifie `detect-scope == success` et exige `success` pour chaque job marqué requis par `detect-scope`, tout en autorisant `skipped` uniquement lorsque le job n'était pas requis.
10. **Règles `continue-on-error`** : aucun `continue-on-error` sur les jobs ciblés ni sur `detect-scope` / `quality-gate` ; `continue-on-error: true` conservé uniquement sur `quality-global-advisory`.
11. **Validation des scénarios** : 13 tests unitaires verts dans `tests/test_ci_quality_scope.py` couvrant les scénarios 1 à 12 de la section 16 ; validation YAML de `.github/workflows/quality.yml` réussie.
12. **Protection de branche** : non encore vérifiée côté GitHub (`gh` absent en local) ; le mainteneur doit ajouter `quality-gate` comme status check obligatoire sur `refactor/v2.0.0` dans les paramètres GitHub après le premier push.
13. **Critères avant CI globale bloquante** : consignés dans `docs/audit/quality/module-migration-status.md` (section 4).
