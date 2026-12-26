# T0 — Plan d’audit initial et de caractérisation

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 |
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| Phase | 3 — `kadi.io` et `kadi.processing` |
| Tâche | T0 — Audit initial et caractérisation |
| Statut | Fusionné dans `refactor/v2.0.0` (PR #329, commit `40e18f5`) |
| Environnement | `.kadi_venv` |
| Référence principale | `01-plan-implementation-io-processing.md`, tâche T0 |

> **Règle de T0 : caractériser avant de transformer.** Cette tâche établit un état de référence vérifiable. Elle ne modifie pas le comportement de production, ne réécrit pas les tests historiques et ne supprime aucun fichier. Toute anomalie découverte est enregistrée, puis traitée dans le lot approprié ou par une demande de changement.

---

## 1. Objectif

Établir une photographie fiable de l’état de `kadi.io`, `kadi.kidas` et `kadi._sources` sur la branche `refactor/v2.0.0`, afin de préparer leur migration vers `kadi.io` et `kadi.processing` sans casser les composants qui restent nécessaires aux phases suivantes.

À la fin de T0, l’équipe doit pouvoir répondre, preuves à l’appui, aux questions suivantes :

1. Quel commit exact constitue la référence de départ ?
2. Quels fichiers, fonctions, classes et comportements existent dans les anciens modules ?
3. Quels modules, tests, scripts ou points d’entrée dépendent directement ou indirectement de ces éléments ?
4. Quels comportements historiques correspondent à des exigences v2, lesquels sont obsolètes et lesquels nécessitent une décision ?
5. Où se trouvent les usages de `pickle` et les autres chemins de désérialisation concernés dans le code de production ?
6. Quelle est la baseline réelle des tests et des contrôles de qualité avant migration ?
7. Quels risques et décisions (G1 à G5, D6 et D7) conditionnent les lots suivants ?

**Résultat attendu :** un audit reproductible, suffisamment détaillé pour découper T1 et les lots d’implémentation sans supposer le comportement de l’ancien code.

## 2. Périmètre

### 2.1 À inspecter

- `kadi/io/` et ses exports publics ;
- `kadi/kidas/`, dont `sources/`, `cache.py`, `cleaner.py`, `normalizer.py`, `pipeline.py` et `validator.py` ;
- `kadi/_sources/` et les modules qui en dépendent ;
- les consommateurs internes situés dans `kadi/` ;
- les tests liés à Kidas, aux sources, à `io`, à `weather` et à `market` ;
- les scripts, commandes, exemples ou points d’entrée de production qui importent ces modules ;
- les dépendances, extras, marqueurs pytest et workflows CI pertinents ;
- les usages de sérialisation/désérialisation dans le code de production ;
- le registre et le rapport de migration des modules.

### 2.2 Hors périmètre

T0 ne doit pas :

- reconstruire une API publique ou choisir de nouvelles signatures ;
- corriger les défauts historiques, sauf si une correction est indispensable pour exécuter l’audit — auquel cas elle fait l’objet d’une tâche séparée ;
- modifier les résultats attendus des tests historiques pour les faire passer ;
- déplacer mécaniquement `tests/test_kidas/` vers les nouveaux répertoires ;
- supprimer `kadi.kidas`, `kadi._sources` ou des fichiers de tests ;
- changer les dépendances de base ou les extras ;
- décider de G1 à G5, de D6 ou de D7 ;
- modifier les données ou oracles gelés de `tests/reference/` ;
- réécrire les exemples ou notebooks.

Une découverte hors périmètre doit être consignée avec son impact et son propriétaire de traitement, sans être corrigée implicitement.

## 3. Préconditions et règles de travail

Avant toute inspection :

1. Se placer à la racine du dépôt `delsDin/kadipy`.
2. Utiliser l’environnement `.kadi_venv` déjà prévu par le projet.
3. Ne pas lancer de commande destructive (`clean`, suppression de fichiers, réinstallation non nécessaire, migration automatique, reset Git, etc.).
4. Ne pas modifier de fichier de production ni de test historique pendant la collecte de la baseline.
5. Enregistrer les commandes et leur résultat — ou, au minimum, leur code de retour et les sorties utiles — dans le rapport T0.
6. Distinguer systématiquement : **fait observé**, **hypothèse**, **risque** et **décision requise**.

### 3.1 Vérification Git

```bash
git status --short --branch
git branch --show-current
git rev-parse HEAD
git log -1 --oneline --decorate
git remote -v
git fetch origin
git status -sb
git diff --stat
git diff --cached --stat
```

Conditions :

- la branche courante doit être `refactor/v2.0.0` ou une branche d’audit créée depuis sa tête validée ;
- le SHA de départ doit être enregistré ;
- l’état de travail doit être propre avant de commencer, ou les changements préexistants doivent être identifiés et exclus explicitement de l’audit ;
- si la branche locale n’est pas à jour avec la référence distante, ne pas rebaser ni fusionner silencieusement : consigner l’écart et synchroniser selon le processus Git du projet.

`git fetch` actualise les références distantes, mais ne modifie pas les fichiers de travail. Si l’accès réseau n’est pas disponible, noter que la fraîcheur de la référence distante n’a pas pu être vérifiée.

## 4. Déroulement de l’audit

### T0.1 — Établir l’état de référence du dépôt

**Actions**

- relever le SHA, la branche, la date de l’audit et l’état Git ;
- relever les versions de Python, uv et des outils présents dans `.kadi_venv` ;
- confirmer que la version Python utilisée est compatible avec le projet ;
- relever la configuration des tests, des marqueurs et des outils de qualité.

**Commandes indicatives**

```bash
python --version
uv --version
.kadi_venv/bin/python --version
.kadi_venv/bin/python -m pytest --version
.kadi_venv/bin/ruff --version
.kadi_venv/bin/mypy --version
```

Si un exécutable n’existe pas dans `.kadi_venv/bin/`, ne pas l’installer pendant T0 : indiquer simplement qu’il n’est pas disponible dans l’environnement courant.

**À consigner**

- SHA de départ et branche ;
- état propre/non propre ;
- versions des outils ;
- éventuelle différence entre branche locale et distante ;
- commandes non exécutables et raisons.

### T0.2 — Inventorier les modules et leurs interfaces historiques

**Actions**

1. Lister récursivement les fichiers Python de `kadi/io`, `kadi/kidas` et `kadi/_sources`.
2. Pour chaque package, relever les exports de `__init__.py`, les classes, fonctions, constantes et types publics.
3. Repérer les signatures, valeurs par défaut, paramètres `**kwargs`, retours, exceptions et effets de bord observables.
4. Identifier les imports exécutés à l’import et les chargements conditionnels de dépendances optionnelles.
5. Repérer les fonctions qui combinent plusieurs responsabilités (lecture, nettoyage, validation, normalisation, cache ou accès réseau).

**Commandes de départ**

```bash
find kadi/io kadi/kidas kadi/_sources -type f -print 2>/dev/null | sort
find kadi/io kadi/kidas kadi/_sources -type f -name '*.py' -print 2>/dev/null | sort
rg -n '^(class|def) |^__all__|^from |^import ' kadi/io kadi/kidas kadi/_sources
```

Compléter la lecture des fichiers : une recherche textuelle ne suffit pas à caractériser les signatures ni les comportements.

**Table à produire**

| Champ | Contenu attendu |
|---|---|
| Ancien chemin | Chemin du fichier et symbole concerné |
| API historique | Nom, signature et visibilité apparente |
| Responsabilité observée | Lecture, nettoyage, validation, normalisation, cache, source, etc. |
| Entrées / sorties | Types, colonnes, format et unités si identifiables |
| Erreurs | Exceptions levées et conditions observées |
| Effets de bord | Fichiers, réseau, configuration, logs, mutation d’entrée |
| Dépendances | Modules internes et paquets tiers utilisés |
| Destination provisoire | `kadi.io`, `kadi.processing`, autre phase, obsolète ou à décider |
| Exigence candidate | `FR-IO-*`, `FR-DA-*`, `CC-*`, UC concerné ou aucune |
| Confiance | Confirmé par code + test, code seulement, test seulement, incertain |

Ne pas déduire qu’un symbole est public uniquement parce qu’il est importable : distinguer exports déclarés, usages internes et API historique observée.

### T0.3 — Cartographier les consommateurs et le graphe de dépendances

**Actions**

- rechercher toutes les références à `kadi.io`, `kadi.kidas`, `kadi.kidas.sources` et `kadi._sources` ;
- rechercher les imports relatifs et les réexports qui masquent une dépendance directe ;
- identifier les consommateurs par domaine : core, weather, market, scripts, tests ou autres ;
- repérer les imports dynamiques, les `importlib`, les `__import__` et les imports à l’intérieur des fonctions ;
- différencier les références de code de production des références présentes uniquement dans les tests ou la documentation.

**Commandes de départ**

```bash
rg -n --glob '*.py' \
  'kadi\.io|kadi\.kidas|kadi\.kidas\.sources|kadi\._sources' \
  kadi tests scripts 2>/dev/null

rg -n --glob '*.py' \
  'importlib|__import__\s*\(|import_module\s*\(' \
  kadi 2>/dev/null

rg -n --glob '*.py' \
  'from\s+\.+|import\s+\.' \
  kadi/io kadi/kidas kadi/_sources 2>/dev/null
```

Adapter les chemins `scripts/` et les autres répertoires à ceux qui existent effectivement dans le dépôt.

**Règles de cartographie**

- Un import direct est une dépendance confirmée.
- Un appel indirect via une façade ou un réexport doit être remonté jusqu’au module concret.
- Une chaîne d’import ne prouve pas à elle seule un usage fonctionnel : vérifier les appels et les chemins d’exécution.
- Une référence dans un test historique ne signifie pas qu’un module de production en dépend.
- Une dépendance de `weather` ou `market` vers `kadi._sources` doit être signalée comme contrainte de migration des phases 4/5 ; elle ne justifie pas une suppression en Phase 3.

**Table à produire**

| Consommateur | Import / symbole utilisé | Mode d’accès | Usage effectif | Phase de migration | Risque si supprimé |
|---|---|---|---|---|---|

La table doit permettre d’identifier tous les consommateurs actifs avant toute suppression future.

### T0.4 — Caractériser les tests historiques

**Actions**

- inventorier les fichiers de `tests/test_kidas/` et leur correspondance avec les anciens modules ;
- identifier les tests situés à la racine de `tests/` qui couvrent `io`, `kidas` ou les sources ;
- examiner les suites `weather` et `market` pour repérer les dépendances partagées ;
- relever les fixtures, données de référence, marqueurs et mocks utilisés ;
- déterminer si les tests vérifient un contrat de comportement ou seulement une structure interne de l’ancien code ;
- identifier les tests absents pour des comportements pourtant exigés par `FR-IO-*` ou `FR-DA-*`.

**Commandes de départ**

```bash
find tests -type f \( -name 'test_*.py' -o -name 'conftest.py' \) -print | sort
rg -n --glob '*.py' \
  'kidas|kadi\.io|_sources|FR-IO-|FR-DA-|UC-1|UC-7|UC-10' \
  tests 2>/dev/null
rg -n 'markers|pytest|filterwarnings|addopts|testpaths' \
  pyproject.toml pytest.ini setup.cfg tox.ini 2>/dev/null
```

**Classification obligatoire des tests**

- `caractérisation` : décrit le comportement historique constaté ;
- `contrat v2 réutilisable` : valide une exigence v2 sans dépendre d’un détail d’implémentation ancien ;
- `à réécrire` : teste un comportement devenu obsolète ou un détail interne ;
- `à conserver temporairement` : protège un consommateur qui n’est pas encore migré ;
- `hors périmètre Phase 3` : couvre weather, market ou un autre domaine qui sera migré plus tard.

Ne pas déplacer ni réécrire les tests à ce stade. Un même test peut être utile comme caractérisation tout en étant impropre à devenir un test de contrat v2 : documenter cette distinction.

### T0.5 — Cartographier les usages de `pickle` et les désérialisations

L’objectif est de préparer la suppression de `pickle` décidée pour la Phase 3, sans commencer cette suppression pendant T0.

**Recherches minimales**

```bash
rg -n -i --glob '*.py' \
  '(^|\s)(import pickle|from pickle import)|pickle\.(load|loads|dump|dumps)' \
  kadi 2>/dev/null

rg -n -i --glob '*.py' \
  'dill|cloudpickle|joblib\.(load|dump)|read_pickle|to_pickle|shelve|marshal' \
  kadi 2>/dev/null

rg -n -i --glob '*.py' \
  'torch\.load|yaml\.load|loads?\s*\(' \
  kadi 2>/dev/null
```

Ces recherches sont des détecteurs de candidats, pas une preuve automatique de vulnérabilité. Examiner chaque résultat et classer précisément le mécanisme.

**Pour chaque occurrence, consigner**

- chemin, ligne, symbole et module propriétaire ;
- opération : sérialisation, désérialisation, import, wrapper, API de compatibilité ou simple mention ;
- données concernées et origine : fichier local, cache, réseau, entrée utilisateur ou donnée de confiance ;
- possibilité de déclenchement en production ;
- consommateur et comportement dépendant ;
- traitement prévu : supprimer avec `kadi.kidas`, remplacer, déplacer dans un autre lot ou demander une décision.

**Distinctions importantes**

- `pickle.load` / `pickle.loads` et les wrappers qui les appellent sont des désérialisations pickle directes.
- `pickle.dump` / `pickle.dumps` sont des sérialisations ; les noter également, car elles indiquent un format historique à éliminer.
- `joblib`, `dill`, `cloudpickle`, `pandas.read_pickle`, `shelve` et certains appels de bibliothèques peuvent reposer sur des mécanismes de désérialisation apparentés : vérifier le comportement exact de l’API utilisée et ne pas assimiler toutes les occurrences à un `pickle.load` direct sans preuve.
- Les occurrences dans les tests, fixtures ou documentation doivent être séparées du code de production.
- Un scan sans résultat ne suffit pas à conclure : examiner les wrappers et les appels indirects repérés dans les modules historiques.

**Livrable :** inventaire global des usages de sérialisation/désérialisation dans le code de production, avec un statut explicite pour chaque occurrence. Il servira à élargir le test de sécurité à tout le code de production pendant la migration.

### T0.6 — Auditer les dépendances, extras et outils de qualité

**Actions**

- relever les dépendances de base et les groupes/extras du projet ;
- établir quelles bibliothèques sont importées par chaque module historique ;
- comparer les imports réels avec les déclarations de `pyproject.toml` et le lockfile ;
- identifier les imports optionnels, les gardes conditionnelles et les erreurs produites lorsqu’une dépendance manque ;
- relever les versions Python, les matrices CI et les jobs qui couvrent les modules concernés ;
- relever les configurations Ruff, mypy, import-linter, pytest et coverage ;
- repérer les règles d’exclusion ou les périmètres de qualité qui pourraient omettre les nouveaux modules ou tests.

**Commandes de départ**

```bash
sed -n '1,280p' pyproject.toml
rg -n 'pytest|ruff|mypy|import-linter|coverage|cov|python-version|matrix|extras' \
  pyproject.toml .github 2>/dev/null
rg -n --glob '*.py' \
  'find_spec|import_module|try:|except ImportError|except ModuleNotFoundError' \
  kadi/io kadi/kidas kadi/_sources 2>/dev/null
```

Compléter par la lecture des workflows CI effectivement présents et des éventuels fichiers de configuration séparés.

**Table à produire**

| Module / fonction | Dépendance | Déclarée où ? | Import obligatoire ou optionnel ? | Comportement si absente | Exigence / extra concerné |
|---|---|---|---|---|---|

Ne pas renommer ou ajouter d’extra pendant T0. En particulier, présenter clairement l’écart entre les contrats NetCDF, les dépendances actuellement installées et les extras existants ; la décision relève de G3.

### T0.7 — Établir la baseline des tests et de la qualité

Cette étape mesure l’état avant migration. Elle ne doit pas réparer les échecs rencontrés.

**Avant exécution**

1. Lire la configuration pytest et relever les marqueurs réellement déclarés.
2. Identifier les tests réseau, les tests lents et les tests nécessitant des secrets ou services externes.
3. Vérifier que l’environnement `.kadi_venv` contient les dépendances de test.
4. Enregistrer les versions et le SHA Git afin de rendre les résultats attribuables à un état précis.

**Tests ciblés**

Exécuter les suites existantes qui caractérisent Kidas, `io`, les sources et leurs consommateurs. Les chemins exacts sont ceux qui existent dans l’inventaire ; ne pas supposer qu’un chemin proposé pour la cible v2 existe déjà.

Exemple, si le répertoire historique est présent :

```bash
.kadi_venv/bin/python -m pytest tests/test_kidas -q
```

Exécuter également les tests weather et market concernés par les imports de `kadi._sources`, ainsi que les tests de `io` identifiés à la racine de `tests/`.

**Suite générale**

Après examen des marqueurs et des prérequis, exécuter la commande de suite générale équivalente à celle de la CI du dépôt. Par exemple :

```bash
.kadi_venv/bin/python -m pytest -q
```

Si cette commande inclut des tests réseau ou des tests nécessitant des secrets, utiliser la séparation exacte définie par le projet et lancer les tests réseau uniquement dans le job prévu. Ne pas inventer un marqueur tel que `network` ou `integration` : vérifier son nom et sa sémantique avant de filtrer.

**Contrôles statiques**

Lancer les contrôles de base tels qu’ils sont configurés dans le dépôt, si leurs exécutables sont disponibles :

```bash
.kadi_venv/bin/ruff check kadi
.kadi_venv/bin/ruff format --check kadi
.kadi_venv/bin/mypy --strict kadi
.kadi_venv/bin/lint-imports
```

Ces commandes sont des exemples de collecte : les arguments exacts doivent refléter les scripts CI et la configuration mypy/import-linter en vigueur. Ne pas attribuer à T0 un échec préexistant ni élargir artificiellement le périmètre strict.

**Résultats à enregistrer**

- commande exacte et répertoire d’exécution ;
- SHA testé et version de Python ;
- code de retour ;
- nombre de tests passés, échoués, ignorés et sautés, si disponible ;
- durée ;
- premier diagnostic utile pour chaque échec ;
- présence ou absence de réseau, secrets et services externes ;
- résultat de chaque contrôle statique.

Un échec de baseline doit être classé comme préexistant, environnemental, intermittent ou indéterminé. Ne pas le corriger dans T0.

### T0.8 — Construire la matrice de traçabilité ancien → cible

Consolider les résultats précédents dans une matrice unique. Chaque ancien symbole ou comportement significatif doit apparaître une seule fois comme ligne principale ; les consommateurs et tests peuvent être référencés dans des colonnes ou annexes.

| Élément historique | Fichier / symbole | Consommateurs | Tests de caractérisation | Exigence v2 | Cible proposée | Action / décision |
|---|---|---|---|---|---|---|

Valeurs autorisées pour `Cible proposée` :

- `kadi.io` ;
- `kadi.processing` ;
- autre module de KadiPy — nommer le module ;
- phase 4 ou 5 — préciser le consommateur ;
- obsolète / aucune reprise ;
- à décider.

Valeurs recommandées pour `Action / décision` :

- reprendre le comportement après alignement sur le contrat v2 ;
- réécrire selon l’exigence ;
- conserver temporairement jusqu’à migration d’un consommateur ;
- remplacer par une interface injectée ;
- supprimer après preuve d’absence de consommateur ;
- ouvrir une demande de changement ;
- ne pas migrer dans la Phase 3.

Ne pas forcer une correspondance lorsqu’aucune exigence v2 ne justifie le comportement historique. Signaler explicitement les exigences sans implémentation ou test historique correspondant.

### T0.9 — Mettre à jour le suivi de migration

Après l’inventaire et seulement lorsque les fichiers et responsabilités sont confirmés :

1. lire le schéma de `docs/audit/quality/module-migration-registry.json` et les conventions déjà utilisées ;
2. passer `kadi.io` à `in_progress` conformément au plan de Phase 3 ;
3. ajouter `kadi.processing` avec ses chemins, dépendances prévues et statut `in_progress` ;
4. conserver `kadi.kidas` comme module historique en cours de remplacement, sans le déclarer intégré ou supprimé ;
5. mettre à jour `module-migration-status.md` pour expliquer le statut et le périmètre ;
6. vérifier la cohérence entre le registre, le rapport et l’état réel du code.

Si le schéma du registre n’accepte pas ces statuts ou exige des champs supplémentaires, respecter le schéma existant et documenter l’écart au lieu de modifier arbitrairement son format. Les changements de suivi doivent être inclus dans la PR d’audit, pas disséminés dans des commits sans rapport.

## 5. Livrables de T0

Le livrable principal recommandé est un rapport unique, par exemple :

`docs/audit/phase-3/t0-audit-initial.md`

Le chemin définitif doit respecter l’organisation documentaire déjà retenue dans le dépôt. Le rapport contient les éléments suivants, directement ou sous forme de tableaux annexes :

1. **Contexte reproductible** : branche, SHA, date, état Git, versions de l’environnement.
2. **Inventaire des modules** : fichiers, symboles et responsabilités historiques.
3. **Carte des consommateurs** : références directes et indirectes, avec distinction production/tests/documentation.
4. **Caractérisation des tests** : tests réutilisables, tests historiques à réécrire, tests à conserver et couverture manquante.
5. **Inventaire pickle/désérialisation** : occurrences vérifiées, portée et action future.
6. **Audit des dépendances** : extras, imports optionnels, configuration et CI.
7. **Baseline** : commandes, résultats et échecs préexistants.
8. **Matrice ancien → cible** : correspondance aux exigences et décision d’action.
9. **Risques et décisions** : G1 à G5, D6/D7 et éventuelles contradictions documentaires.
10. **Mise à jour du registre** : preuve de cohérence avec le statut d’audit.

Aucun rapport ne doit présenter une hypothèse comme une observation confirmée. Joindre des extraits de commandes ciblés ou des références de fichiers/lignes lorsque cela rend le constat vérifiable.

## 6. Critères d’acceptation de T0

T0 est terminé lorsque les critères suivants sont tous satisfaits :

- [x] SHA exact et état de la branche de référence enregistrés.
- [x] Inventaire récursif de `kadi/io`, `kadi/kidas` et `kadi/_sources` terminé.
- [x] Exports, signatures, responsabilités et effets de bord historiques caractérisés.
- [x] Tous les consommateurs internes directs et indirects repérés ou les limites de détection explicitement indiquées.
- [x] Les dépendances de `weather` et `market` à `kadi._sources` sont identifiées et protégées contre une suppression prématurée.
- [x] Les tests historiques pertinents sont classés ; aucun test n’a été réécrit pour la baseline.
- [x] Les usages de `pickle` et mécanismes apparentés dans le code de production ont été recensés et vérifiés individuellement.
- [x] Les extras, imports optionnels, marqueurs pytest, workflows CI et périmètres de qualité ont été relevés.
- [x] La baseline ciblée et la baseline générale prévue ont été exécutées, ou les impossibilités sont documentées.
- [x] Chaque exigence concernée est reliée à un comportement/test historique, ou explicitement signalée comme non couverte.
- [x] G1 à G5 et D6/D7 disposent d’un état : bloquant pour quel lot, information manquante et décision attendue.
- [x] Le registre et le rapport de migration sont cohérents avec l’état réel.
- [x] Le rapport T0 a été relu ; aucune suppression, réécriture ou correction non approuvée n’a été introduite.

**T0 ne valide pas la qualité de `kadi.io` ou `kadi.processing` v2.** Il valide seulement que l’état initial est suffisamment connu pour spécifier les contrats et engager la migration.

## 7. Risques à surveiller pendant T0

| Risque | Conséquence | Mesure de maîtrise |
|---|---|---|
| Import indirect masqué par une façade | Suppression d’un module encore utilisé | Rechercher les réexports, appels dynamiques et chaînes d’import ; vérifier les appels effectifs |
| Tests historiques couplés à l’implémentation | Fausse impression de couverture v2 | Classer séparément caractérisation et tests de contrat |
| Usage de `pickle` indirect | Désérialisation non repérée par une recherche simple | Examiner les wrappers et APIs tierces candidates, pas uniquement les imports directs |
| Test réseau ou secret indisponible | Baseline incomplète | Identifier le job CI correspondant et enregistrer explicitement la limitation |
| Dépendance optionnelle déclarée comme obligatoire | Mauvaise conception de l’extra | Comparer code, `pyproject.toml`, lockfile et contrats avant toute décision |
| Consommateur `weather` / `market` oublié | Régression dans les phases 4/5 | Tracer les usages de `kadi._sources` et interdire leur suppression sans preuve |
| Registre de migration modifié trop tôt | Statut de qualité trompeur | Mettre à jour les statuts uniquement selon le schéma et les preuves collectées |
| Comportement non documenté interprété comme exigence | Reprise injustifiée de l’API v1 | Exiger une exigence, un cas d’utilisation ou une décision approuvée pour chaque reprise |

## 8. Découpage de la PR T0

Une PR dédiée est recommandée afin de garder une frontière claire entre audit et implémentation.

**Inclus dans la PR :**

- le rapport d’audit T0 ;
- les éventuelles annexes d’inventaire réellement nécessaires ;
- la mise à jour cohérente du registre et du statut de migration ;
- les corrections purement documentaires indispensables pour éviter une contradiction, à condition qu’elles ne changent pas les contrats approuvés.

**Exclus de la PR :**

- toute modification de `kadi/io/`, `kadi/kidas/` ou `kadi/_sources/` ;
- toute suppression de fichiers ;
- toute réécriture/déplacement des tests historiques ;
- tout changement de dépendance ou d’extra ;
- toute modification des oracles et jeux de référence ;
- toute décision G1 à G5 ou D6/D7 non approuvée.

**Critères de revue de la PR :**

- les constats sont sourcés par les chemins et symboles concernés ;
- les références de consommateurs ne se limitent pas à une recherche de texte ;
- les résultats de baseline sont associés au bon SHA ;
- les limites de l’audit sont explicites ;
- la matrice ancien → cible ne transforme pas automatiquement l’API historique en API v2 ;
- les dépendances différées des phases 4/5 restent protégées.

## 9. Passage à T1

T1 — Contrats publics et décisions d’architecture peut commencer lorsque T0 est accepté et que :

1. les comportements à reprendre sont identifiés par exigence ;
2. les consommateurs à migrer et ceux à préserver sont connus ;
3. les comportements historiques sans équivalent v2 sont isolés ;
4. les risques bloquants pour G1 à G5 sont suffisamment documentés ;
5. les besoins de référence (cultures, marchés, unités et géométrie) sont identifiés ;
6. la baseline permet de distinguer les régressions futures des échecs préexistants.

Les décisions G1 à G5 peuvent être préparées dans T1, mais T0 ne les tranche pas. Les lots NetCDF, pipeline/cache et référentiels ne commencent pas tant que les décisions qui conditionnent directement leur architecture ne sont pas acceptées.

---

## 10. Fiche de clôture T0

| Élément | Résultat / preuve |
|---|---|
| SHA de départ | `dc302a3205ca3ec7ad870a8b695881bd43b1c01c` (`dc302a3`) |
| Branche et état Git | `docs/phase3-t0-audit` créée depuis `refactor/v2.0.0` (alignée sur `origin/refactor/v2.0.0`) ; aucune modification dans `kadi/`, `tests/` ni `pyproject.toml` |
| Date de l’audit | 2026-12-20 |
| Environnement Python / uv | `.kadi_venv` Python 3.14.4, `uv 0.11.16`, `pytest 9.2.0`, `ruff 0.17.7`, `mypy 2.4.1`, `import-linter 2.17` |
| Inventaire `kadi.io` | 1 fichier (`kadi/io/__init__.py`, 373 L, 19 exports déléguant à `kadi.kidas.sources.*`) ; voir `docs/audit/phase-3/t0-audit-initial.md` section 2 |
| Inventaire `kadi.kidas` | 13 fichiers Python (5 866 L) + README (`sources/*`, `cleaner`, `validator`, `normalizer`, `cache`, `pipeline`) ; voir section 2 |
| Inventaire `kadi._sources` | 6 fichiers Python (1 711 L : `open_meteo`, `chirps`, `soilgrids`, `wfp_client`, `exchange_client`, `__init__`) ; voir section 2 |
| Consommateurs et imports indirects | `kadi.kidas` consommé uniquement par `kadi/io/__init__.py` et `kadi/__init__.py` ; `kadi._sources` activement consommé par `kadi.weather`, `kadi.market` et `scripts/setup_offline_data.py` (protégé en Phase 3) |
| Caractérisation des tests historiques | Suites `tests/test_kidas/` (25 fichiers), `tests/test_root_api.py`, `tests/weather/` (11), `tests/test_market/` (16) classées ; lacunes de contrat v2 recensées en section 4 |
| Usages `pickle` / désérialisation | Unique foyer en production : `kadi/kidas/cache.py` (L15, L242, L270) ; 0 usage `dill`/`cloudpickle`/`joblib`/`shelve`/`marshal`/`yaml.load` ; voir section 5 |
| Dépendances et extras | Écarts `xarray`/`netCDF4`/`shapely` (en base au lieu d'extra `geo`), extra `xls` (`xlrd<2.0`), extra `geospatial` (`rioxarray`, `rasterio`) et `_V2_TEST_PREFIXES` (`tests/integration/` vs `tests/integrations/`) documentés en section 6 |
| Baseline ciblée | `tests/test_kidas` : 151 passed (2,54 s) ; `test_root_api.py` : 7 passed (1,71 s) ; `tests/weather` : 131 passed (1,76 s) ; `tests/test_market` : 178 passed (30,86 s) |
| Baseline générale | `.kadi_venv/bin/python -m pytest -q` : **712 passed, 4 deselected** (`-m "not integration"`), 218 warnings (36,92 s) |
| Ruff / format / mypy / import-linter | `ruff check` : 281 erreurs (`io`: 17, `kidas`: 202, `_sources`: 62) ; `ruff format` : 20/21 fichiers à reformater ; `mypy` strict hors ignore : 132 / 115 / 16 erreurs (`kadi.core`: 0 erreur) ; `lint-imports` : 4/4 contrats respectés |
| Matrice ancien -> cible | Complétée en section 8 de `docs/audit/phase-3/t0-audit-initial.md` |
| G1 à G5 | Tous documentés avec lots bloqués et décisions attendues en T1 (section 9.1) |
| D6 / D7 | Restent `open` (gates Phases 4 et 5, hors périmètre Phase 3) ; `DE-1`, `DE-3`, `QU-5` signalés |
| Registre de migration | Option A approuvée par le mainteneur : `module-migration-registry.json` conservé intact en T0 pour ne pas casser `quality-gate` ni `test_ci_quality_scope.py` ; `module-migration-status.md` mis à jour |
| PR d'audit | PR #329 (`docs/phase3-t0-audit` -> `refactor/v2.0.0`, fusionnée au commit `40e18f57cf497bd3fcd33437b1754a9a493451c6`) |
| Réserves restantes | `rg` absent (substitué par `git grep`/AST) ; 4 tests `integration` réseau réel exclus par défaut en local et exécutés en CI ; décisions G1 à G5 à trancher en T1 |
| Approbation | Approuvé et fusionné dans `refactor/v2.0.0` (PR #329, commit `40e18f57cf497bd3fcd33437b1754a9a493451c6`) |

**Statut actuel :** Fusionné dans `refactor/v2.0.0` (PR #329, commit `40e18f5`). Audit T0 exécuté et documenté dans `docs/audit/phase-3/t0-audit-initial.md`.
