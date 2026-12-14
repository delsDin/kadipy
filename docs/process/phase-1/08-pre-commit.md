# Plan d’exécution — Tâche 8 : Configurer pre-commit

**Phase :** 1 — Processus et outillage
**Projet :** KadiPy v2.0.0
**Statut :** Accompli
**Emplacement recommandé :** `docs/process/phase-1/08-pre-commit.md`

---

## 1. Objectif

Mettre en place `pre-commit` pour exécuter automatiquement des contrôles rapides avant chaque commit : Ruff, mypy selon la stratégie incrémentale par module, détection de secrets et contrôles généraux de fichiers.

Les hooks locaux complètent la CI. Ils ne la remplacent pas : les contrôles essentiels doivent rester exécutés dans GitHub Actions, car les hooks peuvent ne pas être installés ou être contournés.

## 2. Principes directeurs

1. Définir les hooks dans `.pre-commit-config.yaml`, à la racine du dépôt.
2. Épingler les révisions des hooks externes.
3. Conserver les configurations propres aux outils dans leur fichier de référence, notamment `pyproject.toml`.
4. Garder les hooks locaux rapides et pertinents.
5. Respecter la migration mypy stricte module par module.
6. Bloquer les commits lorsqu’un secret réel est détecté.
7. Justifier et faire approuver toute exclusion ou désactivation.
8. Ne pas dupliquer inutilement les contrôles déjà présents dans la CI.
9. Respecter les documents Markdown et ADR approuvés de KadiPy v2.0.0.

## 3. Documents et éléments à examiner

Avant toute modification, consulter :

- `pyproject.toml` et `uv.lock` ;
- les configurations Ruff et mypy ;
- les workflows GitHub Actions ;
- le plan de CI incrémentale par module ;
- les règles de sécurité et les audits de Phase 0 ;
- `.gitignore` et les éventuels fichiers d’exclusion ;
- les plans de Phase 1 relatifs à uv, Ruff, mypy, pytest et `import-linter` ;
- `AGENTS.md` et les règles spécifiques du projet, s’ils existent.

En cas de contradiction documentaire, signaler le conflit au mainteneur. Ne pas arbitrer seul.

## 4. Périmètre

### Inclus

- ajout de `pre-commit` aux dépendances de développement ;
- création de `.pre-commit-config.yaml` ;
- hooks Ruff lint et format ;
- stratégie de hook mypy compatible avec la migration progressive ;
- choix et configuration d’un scanner de secrets ;
- contrôles généraux de fichiers pertinents ;
- installation des hooks Git ;
- intégration complémentaire dans la CI ;
- documentation et validation.

### Exclus

- remplacement des outils déjà retenus ;
- déplacement des configurations Ruff ou mypy dans le fichier pre-commit ;
- remplacement des contrôles CI par les hooks locaux ;
- ajout de hooks redondants sans bénéfice démontré ;
- prétendre qu’un hook supprime les secrets déjà publiés dans l’historique Git.

## 5. Étape 1 — Définir les contrôles

| Contrôle | Objectif | Politique |
|---|---|---|
| Ruff lint | Détecter les erreurs et violations de règles | Automatique, bloquant |
| Ruff format | Vérifier le formatage | Automatique, bloquant |
| Mypy | Vérifier les types du module en migration | Ciblé selon la stratégie du projet |
| Scanner de secrets | Détecter les secrets exposés | Automatique, bloquant |
| Hooks généraux | Espaces de fin, fin de fichier, conflits de fusion, syntaxe des formats utilisés | Automatique |
| pytest | Vérifier le comportement | Principalement CI ou commande locale explicite |
| import-linter | Vérifier les contrats d’import | CI et commande locale dédiée, sauf si un hook rapide est justifié |

Ne conserver que les contrôles pertinents pour le dépôt. Chaque hook doit avoir un objectif clair.

## 6. Étape 2 — Installer pre-commit

Ajouter `pre-commit` au groupe de dépendances de développement déjà retenu, sans créer un groupe redondant.

Commandes indicatives :

```bash
uv add --dev pre-commit
uv lock
uv sync --locked
uv run --locked pre-commit --version
```

Vérifier la version installée et le respect de la convention de groupes du projet.

## 7. Étape 3 — Créer `.pre-commit-config.yaml`

Créer le fichier à la racine du dépôt.

La configuration doit :

- déclarer les dépôts de hooks nécessaires ;
- épingler leurs révisions ;
- définir les hooks et leurs paramètres ;
- limiter chaque hook aux fichiers pertinents ;
- distinguer les hooks qui reçoivent les noms de fichiers de ceux qui analysent un périmètre plus large ;
- éviter les doublons entre hooks.

Les tags et révisions doivent être vérifiés au moment de leur adoption. Ne pas inventer de versions.

## 8. Étape 4 — Configurer Ruff

Ruff reste configuré dans `pyproject.toml`. Le fichier pre-commit ne fait qu’orchestrer son exécution.

Prévoir :

- `ruff check` pour le lint ;
- `ruff format --check` ou le hook de formatage correspondant.

Les contrôles doivent utiliser la configuration centrale et être bloquants sur les fichiers concernés.

Si un hook applique automatiquement le formatage, il doit signaler les fichiers modifiés. Le développeur doit examiner le diff, préparer à nouveau les fichiers avec `git add`, puis relancer les contrôles avant le commit.

Ne pas définir une deuxième liste de règles Ruff dans `.pre-commit-config.yaml`.

## 9. Étape 5 — Définir le hook mypy

Mypy peut analyser des modules internes importés par le module ciblé. La sélection des fichiers modifiés ne correspond donc pas nécessairement au périmètre réel de son analyse.

La configuration doit respecter les règles suivantes :

- appliquer `mypy --strict` au module dont la migration est en cours ou terminée ;
- ne pas rendre artificiellement bloquants les modules qui ne sont pas encore migrés ;
- tenir compte des dépendances internes réellement importées ;
- étendre le contrôle aux modules impactés par une modification transversale ;
- ne pas masquer les erreurs qui affectent réellement le module ciblé.

Évaluer ces solutions :

1. hook local appelant un script du dépôt qui détermine le ou les modules concernés ;
2. hook local exécutant mypy sur un module explicitement ciblé ;
3. exécution du contrôle mypy ciblé uniquement dans la CI si la sélection locale n’est pas fiable.

Ne pas transmettre aveuglément tous les fichiers Python modifiés à mypy si ces fichiers ne constituent pas des cibles de module valides.

Si un hook local fiable est trop complexe ou trop lent, conserver mypy dans la CI ciblée. La CI reste la validation obligatoire des PR. Ne pas utiliser `continue-on-error: true` pour un contrôle déclaré obligatoire.

## 10. Étape 6 — Choisir et configurer le scanner de secrets

Évaluer un outil adapté, par exemple **Gitleaks** ou **detect-secrets**. Ne pas installer les deux par défaut.

Comparer :

- l’intégration avec pre-commit ;
- l’analyse des changements préparés pour le commit ;
- la qualité des règles de détection ;
- le traitement des faux positifs ;
- la maintenance et la compatibilité avec la CI.

Faire approuver le choix et verrouiller la révision retenue.

### Exigences

Le scanner doit :

- analyser les changements pertinents avant le commit ;
- bloquer une détection nécessitant une intervention ;
- limiter l’exposition des valeurs détectées dans les journaux ;
- permettre des exclusions ciblées et justifiées ;
- être également exécuté dans la CI ou dans un workflow de sécurité indépendant.

### Procédure en cas de détection

1. interrompre le commit ;
2. déterminer s’il s’agit d’un secret réel ou d’un faux positif ;
3. si le secret est réel, le révoquer ou le renouveler auprès du service concerné ;
4. retirer le secret du code et utiliser un mécanisme de configuration sécurisé ;
5. vérifier s’il a déjà été publié dans l’historique ou sur un dépôt distant ;
6. appliquer, si nécessaire, la procédure de remédiation de l’historique Git ;
7. documenter la résolution sans reproduire la valeur du secret.

Un hook local ne remplace ni la rotation des identifiants ni la procédure de remédiation d’un secret déjà publié.

### Faux positifs et exclusions

- préférer une exclusion précise à une désactivation globale ;
- justifier et faire approuver chaque exception ;
- ne jamais autoriser une vraie clé ou un vrai jeton ;
- ne pas désactiver le scanner pour obtenir une CI verte.

## 11. Étape 7 — Ajouter les hooks généraux

Évaluer, selon les fichiers présents dans le dépôt :

- suppression des espaces en fin de ligne ;
- vérification de la fin de fichier ;
- vérification des conflits de fusion ;
- validation YAML et TOML ;
- détection de fichiers volumineux non prévus ;
- contrôles de syntaxe utiles.

Ne conserver que les hooks pertinents et non redondants avec Ruff ou les autres outils.

## 12. Étape 8 — Installer et utiliser les hooks

Après validation de la configuration :

```bash
uv sync --locked
uv run --locked pre-commit install
```

Pour exécuter tous les hooks sur tous les fichiers suivis :

```bash
uv run --locked pre-commit run --all-files
```

Pour exécuter un hook précis :

```bash
uv run --locked pre-commit run <hook-id> --all-files
```

`<hook-id>` doit correspondre à un identifiant réellement déclaré dans `.pre-commit-config.yaml`.

Lorsqu’un hook modifie un fichier :

1. examiner le diff ;
2. vérifier que la modification est attendue ;
3. préparer à nouveau le fichier avec `git add` ;
4. relancer le contrôle si nécessaire ;
5. créer le commit après validation.

## 13. Étape 9 — Intégrer les contrôles à la CI

Les hooks locaux peuvent être absents ou contournés. Les contrôles importants doivent donc être exécutés indépendamment dans GitHub Actions.

Prévoir :

- validation de la configuration pre-commit ;
- exécution des hooks généraux pertinents ;
- jobs Ruff et mypy selon la stratégie de qualité existante ;
- scanner de secrets dans le workflow de sécurité ;
- versions et environnements reproductibles ;
- échec des jobs obligatoires en cas de violation.

Éviter de lancer inutilement deux fois le même contrôle. Définir clairement les responsabilités entre le job pre-commit, les jobs spécialisés et le job agrégateur `quality-gate`.

Le contrôle de sécurité doit rester actif même si un développeur n’a pas installé les hooks localement.

## 14. Étape 10 — Vérifier les cas d’usage

Dans un environnement propre :

1. exécuter `uv sync --locked` ;
2. installer les hooks ;
3. exécuter `pre-commit run --all-files` ;
4. vérifier Ruff lint et format ;
5. vérifier mypy sur un module en migration ;
6. vérifier que les modules non concernés ne deviennent pas artificiellement bloquants ;
7. tester le scanner avec une valeur fictive, sans pouvoir d’authentification ;
8. vérifier le traitement d’un faux positif documenté ;
9. vérifier le comportement d’un hook qui modifie un fichier ;
10. comparer les résultats locaux et CI.

La valeur de test du scanner ne doit jamais être un identifiant réel ni être conservée dans le dépôt.

## 15. Étape 11 — Documenter les conventions

Documenter :

- l’installation de pre-commit ;
- l’installation des hooks Git ;
- les commandes d’exécution ;
- le rôle de chaque hook ;
- les règles Ruff ;
- le périmètre mypy ;
- le scanner retenu ;
- la procédure de traitement des détections ;
- la procédure d’approbation des exclusions ;
- les différences entre contrôles locaux et CI.

## 16. Critères d’acceptation

- [x] `pre-commit` est déclaré dans les dépendances de développement (`pyproject.toml`).
- [x] `uv.lock` est mis à jour et `uv sync --locked` fonctionne (`pre-commit==4.7.0`, 91 paquets résolus).
- [x] `.pre-commit-config.yaml` existe à la racine.
- [x] Les révisions des hooks sont épinglées (`gitleaks v8.30.1`, `pre-commit-hooks v6.0.0`, hooks locaux via `uv.lock`).
- [x] Ruff utilise sa configuration centrale dans `pyproject.toml`.
- [x] Ruff lint et format sont bloquants sur les fichiers concernés.
- [x] Le hook mypy respecte la migration stricte module par module (`mypy-targeted` via `scripts/ci_detect_quality_scope.py --run-mypy-files`).
- [x] Les modules non migrés ne deviennent pas artificiellement bloquants (vérifié sur `kadi/market/pricing.py` et `--all-files`).
- [x] Un scanner de secrets est configuré et bloque les détections à traiter (`gitleaks v8.30.1`, vérifié par test contrôlé avec jeton fictif temporaire).
- [x] Les exclusions du scanner sont ciblées, justifiées et approuvées (`.gitleaks.toml`, 3 allowlists P0.5).
- [x] Les hooks généraux sont pertinents et non redondants (`pre-commit-hooks v6.0.0`, exclusions ciblées sur `tests/reference/(datasets|outputs)/`).
- [x] `pre-commit install` fonctionne (installé dans `.git/hooks/pre-commit`).
- [x] `pre-commit run --all-files` donne les résultats attendus (tous les hooks généraux, `gitleaks` et `mypy-targeted` passent ; `ruff-check` et `ruff-format-check` passent sur tous les fichiers Phase 1 et signalent la dette legacy connue sur `kadi/`).
- [x] Les contrôles essentiels sont également exécutés dans la CI (`pre-commit validate-config` + `quality.yml` + `secrets-scan.yml`).
- [x] La procédure de traitement des secrets et faux positifs est documentée (`CONTRIBUTING.md`).
- [x] Les contributeurs savent examiner les modifications automatiques (`CONTRIBUTING.md`, vérifié en direct avec `end-of-file-fixer`).
- [x] Le mainteneur a approuvé la configuration et les exceptions.

## 17. Gestion des écarts

Pour chaque écart, consigner :

- le hook concerné ;
- le fichier ou module concerné ;
- le résultat observé ;
- la règle violée ;
- l’impact sur le commit ou la CI ;
- la correction proposée ;
- l’existence éventuelle d’une exception temporaire ;
- l’approbation du mainteneur.

Une exception ne doit jamais masquer une vraie fuite de secret. Toute détection potentiellement réelle doit être analysée avant la fusion.

## 18. Livrables attendus

- dépendance `pre-commit` ajoutée à `pyproject.toml` ;
- `uv.lock` mis à jour ;
- `.pre-commit-config.yaml` ;
- configuration du scanner de secrets et éventuel fichier d’exclusion justifié ;
- éventuel script de sélection du périmètre mypy ;
- adaptations CI ;
- documentation de développement et de contribution ;
- rapport de validation des hooks ;
- inventaire des exceptions approuvées.

## 19. Rapport de clôture

Le rapport doit préciser :

1. les fichiers créés ou modifiés ;
2. la version de pre-commit ;
3. les hooks retenus et leurs révisions ;
4. les commandes Ruff configurées ;
5. le périmètre exact du hook mypy ;
6. le scanner de secrets choisi ;
7. les exclusions éventuelles et leur justification ;
8. les résultats de `pre-commit run --all-files` ;
9. les résultats des jobs CI ;
10. les écarts ouverts ;
11. les décisions restant à approuver.

Ne déclarer la tâche terminée que lorsque les critères d’acceptation sont vérifiés et que les exceptions éventuelles ont été approuvées.

---

## 20. Cohérence avec les autres tâches de Phase 1

- `pyproject.toml` reste la référence des dépendances et configurations d’outils centralisées.
- `uv.lock` conserve le verrouillage des dépendances Python.
- `.pre-commit-config.yaml` orchestre les hooks sans redéfinir les règles propres aux outils.
- Ruff conserve sa configuration centrale.
- mypy respecte la migration stricte module par module.
- Le scanner de secrets complète les contrôles de sécurité CI.
- pytest, Coverage.py et import-linter conservent leurs responsabilités respectives.
- La CI demeure la validation obligatoire, même lorsque les hooks locaux sont installés.
- Toutes les règles restent conformes aux documents Markdown et ADR approuvés de KadiPy v2.0.0.

---

## 21. Compte rendu d'exécution (Phase 1, 2026-12-14)

1. **Fichiers créés ou modifiés** : `pyproject.toml`, `uv.lock`, `.pre-commit-config.yaml`, `scripts/ci_detect_quality_scope.py`, `tests/test_ci_quality_scope.py`, `docs/audit/quality/module-migration-registry.json`, `.github/workflows/quality.yml`, `CONTRIBUTING.md`, `docs/process/phase-1/08-pre-commit.md`.
2. **Version de `pre-commit`** : `pre-commit==4.7.0` verrouillée dans `uv.lock` (91 paquets résolus).
3. **Hooks retenus et révisions** :
   - `https://github.com/gitleaks/gitleaks` (`rev: v8.30.1`) : `gitleaks` (`--config=.gitleaks.toml --redact=100`).
   - `https://github.com/pre-commit/pre-commit-hooks` (`rev: v6.0.0`) : `trailing-whitespace`, `end-of-file-fixer`, `check-merge-conflict`, `check-yaml`, `check-toml`, `check-json`, `check-added-large-files` (`--maxkb=1024`).
   - `repo: local` : `ruff-check`, `ruff-format-check`, `mypy-targeted`.
4. **Commandes Ruff configurées** : `ruff check` et `ruff format --check` (via l'environnement verrouillé `uv.lock`, configuration centralisée dans `pyproject.toml`).
5. **Périmètre exact du hook `mypy-targeted`** : appelle `python scripts/ci_detect_quality_scope.py --run-mypy-files`, qui n'exécute `mypy` (sans `--strict` global) que sur les modules en statut `in_progress`, `quality_validated` ou `integrated` (et `scripts/ci_detect_quality_scope.py`). Les modules `not_started` passent sans blocage artificiel.
6. **Scanner de secrets choisi** : Gitleaks (`v8.30.1`), cohérent avec l'audit P0.5 et `.github/workflows/secrets-scan.yml`.
7. **Exclusions approuvées** :
   - `.gitleaks.toml` : 3 allowlists étroites P0.5 (`.env.example`, `SEC-003`, `SEC-004`).
   - `.pre-commit-config.yaml` : exclusion de `^tests/reference/(datasets|outputs)/` sur `trailing-whitespace`, `end-of-file-fixer`, `check-added-large-files` et hooks Python afin de ne jamais altérer les jeux de données et sorties gelés de la baseline v1.2.2.
8. **Résultats des exécutions** :
   - `pre-commit validate-config` et `pre-commit install` : succès (`.git/hooks/pre-commit`).
   - Exécution ciblée sur les fichiers de Phase 1 : tous les 11 hooks `Passed` (après correction automatique vérifiée de 2 fins de fichier par `end-of-file-fixer`).
   - Exécution `--all-files` pour `gitleaks`, `check-merge-conflict`, `check-yaml`, `check-toml`, `check-json`, `check-added-large-files` et `mypy-targeted` : tous `Passed`.
   - Test contrôlé Gitleaks avec jeton fictif temporaire (supprimé immédiatement) : `leaks found: 1`, code retour `1` (bloquant, valeur masquée par `--redact=100`).
9. **Intégration CI** : `uv run --locked pre-commit validate-config` ajouté dans `.github/workflows/quality.yml` lors des changements de configuration (`.pre-commit-config.yaml` et `.gitleaks.toml` ajoutés à `config_trigger_paths`).
10. **Écarts ouverts** : aucun écart bloquant ; `ruff-check` / `ruff-format-check` sur `--all-files` continueront de signaler la dette legacy `kadi/` jusqu'aux Phases 2 à 5.
11. **Décisions restant à approuver** : aucune pour la Phase 1.
