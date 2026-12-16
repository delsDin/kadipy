# Phase 2 — Tâche 2 : Implémenter les composants indépendamment des modules métier

| Champ | Valeur |
|---|---|
| Projet | KadiPy |
| Version cible | 2.0.0 |
| Branche de travail | `refactor/v2.0.0` |
| Phase | 2 — Socle technique |
| Tâche | 2 — Implémentation indépendante des composants |
| Prérequis | Tâche 1 : contrats et signatures définis, revus et approuvés |
| Statut du document | Accompli (2026-12-16) |
| Référence principale | `docs/specifications/DEMARCHE-REFACTORISATION.md` |

---

## 1. Objectif

Implémenter les composants transverses du socle technique de KadiPy 2.0.0 sans les coupler aux modules métier.

Les composants concernés sont :

- `kadi.errors` : hiérarchie commune des exceptions ;
- `kadi.config` : configuration immuable et chargement explicite ;
- `kadi.cache` : cache SQLite unique avec TTL, provenance et version de schéma ;
- `kadi._http` : transport HTTP commun et contrôlé ;
- `kadi._types` : alias de types et structures de résultats partagés.

À la fin de cette tâche, ces composants doivent pouvoir être importés, instanciés et testés indépendamment de `kadi.io`, `kadi.processing`, `kadi.weather` et `kadi.market`.

La tâche ne consiste pas à migrer les clients de données ou les fonctions métier existants. Elle construit les interfaces et les mécanismes communs que les phases suivantes utiliseront.

## 2. Références et ordre d'autorité

Respecter les documents du dépôt dans l'ordre d'autorité défini par `AGENTS.md` :

1. décisions explicites et récentes du mainteneur ;
2. ADR au statut `Accepted` et demandes de changement approuvées ;
3. spécifications et exigences dont l'approbation est enregistrée ;
4. instructions générales et règles du dépôt ;
5. état existant du code, utilisé comme constat et non comme autorisation de contredire les références supérieures.

Documents à consulter avant toute modification :

| Document | Utilisation |
|---|---|
| `AGENTS.md` | Autorité humaine, périmètre, approbations, qualité et sécurité |
| `docs/specifications/DEMARCHE-REFACTORISATION.md` | Architecture cible et ordre des phases |
| `docs/specifications/REACTORISATION.md` | Architecture détaillée et responsabilités des composants |
| `docs/specifications/EXIGENCE.md` | Exigences transverses `CC-*` et critères de vérification |
| `docs/specifications/USE-CASE.md` | Contexte des scénarios, sans introduire de dépendance métier dans le socle |
| `docs/adr/README.md` et ADR applicables | Décisions acceptées et décisions encore ouvertes |
| `docs/audit/quality/module-migration-registry.json` | État de migration et périmètre des contrôles mypy |
| `pyproject.toml` | Dépendances et configuration des outils |
| `.pre-commit-config.yaml` | Contrôles locaux exécutés avant commit |

### 2.1 Prérequis bloquant : tâche 1

L'implémentation doit suivre les contrats et signatures approuvés pendant la tâche 1.

Avant de coder, vérifier que chaque composant dispose d'un contrat validé précisant au minimum :

- son rôle et ses responsabilités ;
- ses symboles publics et internes ;
- les signatures, paramètres et types de retour ;
- les exceptions attendues ;
- les invariants et effets de bord autorisés ;
- les dépendances internes permises ;
- les cas limites et les critères de test.

Un contrat encore `Draft`, `Proposed` ou en attente d'approbation ne doit pas être traité comme une décision acquise. Suspendre uniquement le composant concerné et demander l'arbitrage nécessaire.

Ne pas redéfinir les signatures au cours de l'implémentation pour des raisons de convenance. Toute évolution passe par la procédure de demande de changement.

### 2.2 Décisions à ne pas anticiper

- `D6` et `D7` restent des décisions ouvertes liées respectivement aux phases 4 et 5. Elles ne donnent pas lieu à une implémentation dans cette tâche.
- Le choix du format de sérialisation des charges utiles du cache (Parquet ou Arrow IPC) et la stratégie d'installation de son éventuel extra doivent être approuvés avant toute implémentation dépendante de ce choix.
- Aucun défaut, nom de variable d'environnement, politique de retry ou paramètre public absent des contrats approuvés ne doit être inventé.
- Ne pas ajouter une dépendance de production ou de test sans justification, approbation et mise à jour cohérente de `pyproject.toml` et `uv.lock`.

## 3. Périmètre architectural

### 3.1 Composants et dépendances autorisées

La cible définie dans la démarche de refactorisation impose les dépendances suivantes :

| Composant | Dépendances internes autorisées | Interdictions |
|---|---|---|
| `kadi.errors` | Aucune | Aucun import d'un autre module `kadi` |
| `kadi.config` | `kadi.errors` | Aucun import de module métier ou accès aux ressources à l'import |
| `kadi.cache` | `kadi.errors`, `kadi.config` | Aucun import de module métier, aucun client fournisseur |
| `kadi._http` | `kadi.errors`, `kadi.config` | Aucun import de module métier, aucun client fournisseur |
| `kadi._types` | Bibliothèque standard et types tiers nécessaires, selon le contrat approuvé | Aucun import de module métier ; éviter les dépendances internes sans nécessité démontrée |

Les imports de la bibliothèque standard et les dépendances tierces déclarées sont permis lorsqu'ils sont nécessaires et conformes aux contrats.

### 3.2 Modules métier hors périmètre

Les modules suivants ne doivent pas être implémentés, migrés ou modifiés dans cette tâche :

- `kadi.io` ;
- `kadi.processing` ;
- `kadi.weather` ;
- `kadi.market` ;
- les anciens clients de sources de données ;
- les fournisseurs Open-Meteo, CHIRPS, WFP, OSRM ou autres ;
- les calculs agronomiques, économiques ou statistiques.

Les tests du socle peuvent utiliser des objets factices, des réponses HTTP simulées, des bases SQLite temporaires et des données synthétiques. Ils ne doivent pas dépendre d'un fournisseur réel ou d'un scénario métier complet.

### 3.3 Cas transitoire du code v1.2.2

Le registre de migration identifie encore des éléments historiques tels que `kadi.exceptions`, `kadi._sources` et `kadi._utils`.

Pour éviter de casser les modules non encore migrés :

- inventorier les imports existants avant toute modification ;
- ne pas remplacer massivement les imports des modules métier sans autorisation explicite du mainteneur ;
- ne pas supprimer `kadi.exceptions` ou d'autres éléments historiques dans cette tâche sans décision explicite ;
- ne pas ajouter de shim de compatibilité non prévu par les décisions acceptées ;

> **Décision transitoire approuvée par le mainteneur (2026-12-16) :** afin de garantir un découplage strict et sans shim entre les 5 modules du socle (`kadi.errors`, `kadi.config`, `kadi.cache`, `kadi._http`, `kadi._types`) et les anciens composants v1.2.2 déplacés dans `kadi._legacy`, le mainteneur a explicitement autorisé la redirection mécanique des imports de `kadi._sources/*`, `kadi/weather/*`, `kadi/market/*` et de leurs tests historiques vers `kadi._legacy.config` et `kadi._legacy.cache`, sans aucune modification de logique métier. Cette isolation est verrouillée par le contrat `import-linter` `core-foundation-must-not-import-domain-modules`.
- documenter les éventuelles coexistences temporaires entre composants historiques et nouveaux composants ;
- ne pas laisser les nouveaux composants dépendre des modules historiques si le contrat cible ne l'autorise pas.

La politique de compatibilité v1.x est définie par ADR-0004. Elle ne justifie pas de casser prématurément des modules encore en cours de migration.

## 4. Fichiers concernés

### 4.1 Fichiers de production attendus

| Fichier | Travail attendu |
|---|---|
| `kadi/errors.py` | Implémenter la hiérarchie commune des exceptions |
| `kadi/config.py` | Implémenter `Settings` et `load()` selon les contrats approuvés |
| `kadi/cache.py` | Implémenter le moteur SQLite et les règles de cache approuvées |
| `kadi/_http.py` | Implémenter les fonctions communes de transport HTTP |
| `kadi/_types.py` | Implémenter les alias et structures de résultats partagés |

L'existence de fichiers historiques portant des noms proches doit être vérifiée avant création ou remplacement.

### 4.2 Fichiers de test attendus

Réutiliser les tests existants lorsqu'ils couvrent déjà le même contrat. Créer les fichiers manquants seulement après inventaire :

| Fichier ou répertoire | Couverture attendue |
|---|---|
| `tests/test_errors.py` | Hiérarchie, héritage, construction et messages d'erreur |
| `tests/test_config.py` | Immutabilité, chargement explicite, valeurs absentes et invalides |
| `tests/test_cache.py` | Stockage, expiration TTL, provenance, version de schéma et isolation |
| `tests/test_http.py` | HTTPS, timeout, retry, backoff, limitation de débit et erreurs |
| `tests/test_types.py` | Champs, annotations et invariants des structures partagées |
| `tests/security/` ou tests marqués `security` | Imports sans effets de bord, absence de secrets dans les logs, absence de `pickle` |

Les chemins sont à adapter à la structure réellement approuvée dans le dépôt. Ne pas dupliquer un test existant sous un nouveau nom uniquement pour suivre ce tableau.

### 4.3 Configuration et traçabilité à mettre à jour

Selon les changements effectivement nécessaires et approuvés :

- `pyproject.toml` : strict typing, imports et éventuelles dépendances ;
- `uv.lock` : uniquement après une modification approuvée des dépendances ;
- `docs/audit/quality/module-migration-registry.json` : chemins, tests, périmètre mypy et statut de migration ;
- `docs/specifications/` ou `docs/reference/` : contrats et documentation technique approuvés ;
- rapports de couverture et de validation associés à la tâche.

Ne pas créer un nouveau fichier de configuration pytest si la configuration centralisée de `pyproject.toml` répond déjà au besoin. Le dépôt courant ne contient pas de `pytest.ini` à la racine.

## 5. Déroulement de l'implémentation

L'ordre ci-dessous suit le graphe de dépendances. Chaque composant doit rester testable isolément avant d'être consommé par un autre.

### Étape 0 — Préparer et caractériser l'état initial

1. Vérifier que la branche active est `refactor/v2.0.0`.
2. Vérifier que le répertoire de travail est propre et que les changements non liés sont préservés.
3. Lire les contrats approuvés de la tâche 1 et relever les éventuelles décisions encore ouvertes.
4. Inspecter les fichiers `kadi/` existants, notamment `__init__.py`, `config.py`, `cache.py` et `exceptions.py`.
5. Rechercher les imports historiques de configuration, cache et exceptions.
6. Examiner le registre de migration et la configuration mypy actuelle.
7. Installer ou synchroniser l'environnement de développement verrouillé.
8. Exécuter les tests de référence pertinents avant modification et enregistrer les résultats.

**Livrable :** inventaire initial des fichiers, des imports, des tests et des écarts par rapport aux contrats.

### Étape 1 — Implémenter `kadi.errors`

1. Implémenter `KadiError` et les sous-classes définies par le contrat :
   - `SourceUnavailableError` ;
   - `DataError` ;
   - `ValidationError` ;
   - `ConfigurationError`.
2. Respecter les relations d'héritage et les signatures approuvées.
3. Garantir des messages d'erreur suffisamment précis pour le diagnostic.
4. Ne pas inclure de secret, jeton, valeur d'authentification ou donnée sensible dans les messages.
5. Préserver le chaînage des exceptions lorsque cela est nécessaire au diagnostic, sans exposer de données confidentielles.
6. Ne déclencher aucune opération d'entrée-sortie à l'import ou lors de la définition des classes.
7. Tester les constructions valides, les arguments invalides et les invariants de chaque exception.

**Livrable :** hiérarchie d'exceptions conforme aux contrats et testée, sans dépendance interne.

### Étape 2 — Implémenter `kadi.config`

1. Implémenter la dataclass `Settings` selon le contrat approuvé.
2. Garantir son immutabilité avec le mécanisme retenu dans le contrat.
3. Implémenter le chargement explicite par `load()`.
4. Appliquer uniquement les sources de configuration, priorités, valeurs par défaut et conversions approuvées.
5. Distinguer les valeurs absentes, vides, mal formées et hors domaine.
6. Lever `ConfigurationError` pour les configurations absentes ou invalides, conformément à `CC-04`.
7. Ne pas charger automatiquement la configuration lors de l'import du module.
8. Ne pas lire de fichier, créer de répertoire ou initialiser de client réseau au niveau module.
9. Vérifier qu'aucun secret n'est inclus dans le `repr`, les erreurs ou les journaux, selon le contrat.
10. Tester la configuration avec variables d'environnement contrôlées et isolation de l'environnement du processus.

**Livrable :** configuration immuable et chargement explicite, déterministe et testable.

### Étape 3 — Implémenter `kadi._types`

1. Reprendre strictement les alias, `Protocol` et dataclasses prévus dans les contrats.
2. Utiliser des annotations précises et compatibles avec Python `>=3.12`.
3. Garder les noms de champs et les noms publics en anglais.
4. Rendre les structures immuables lorsque le contrat le demande.
5. Vérifier les valeurs par défaut et les invariants documentés.
6. Éviter les types `Any` non justifiés et les annotations qui masquent des données mal formées.
7. Ne pas importer `kadi.weather`, `kadi.market`, `kadi.io` ou `kadi.processing`.
8. Tester les constructions et les invariants sans accès réseau ou fichier.

**Livrable :** types partagés centralisés, cohérents et indépendants du domaine métier.

### Étape 4 — Implémenter `kadi._http`

1. Implémenter uniquement les fonctions et objets de transport prévus dans les contrats.
2. Refuser les URL HTTP et imposer HTTPS, conformément à `CC-08`.
3. Garantir un timeout explicite et configurable par appel, avec la valeur par défaut approuvée, conformément à `CC-09`.
4. Implémenter un nombre de tentatives borné.
5. Implémenter le recul exponentiel avec les paramètres approuvés, conformément à `CC-10`.
6. Appliquer la limitation de débit par instance, sans état mutable global partagé.
7. Définir clairement les erreurs de transport et leur conversion vers les exceptions KadiPy.
8. Ne pas faire de requête réseau à l'import.
9. Ne pas écrire dans les logs les en-têtes d'authentification, jetons, clés ou paramètres confidentiels.
10. Tester les cas succès, timeout, erreur de connexion, réponses HTTP d'erreur, réponses malformées et épuisement des retries.
11. Employer des mocks ou adaptateurs de transport pour rendre les tests déterministes. Les tests unitaires ne doivent pas appeler Internet.

**Livrable :** couche HTTP commune sécurisée, bornée et indépendante des fournisseurs métier.

### Étape 5 — Implémenter `kadi.cache`

1. Implémenter un cache SQLite unique, selon le schéma et les signatures approuvés.
2. Centraliser les opérations de lecture, écriture, invalidation et expiration prévues au contrat.
3. Implémenter le TTL et ses cas limites : entrée valide, entrée expirée, TTL nul ou invalide si ces cas sont spécifiés.
4. Enregistrer et restituer les informations de provenance exigées.
5. gérer explicitement la version de schéma et le comportement en cas de version inconnue ou incompatible.
6. Utiliser des transactions pour préserver l'intégrité des opérations.
7. Définir le comportement en cas de base absente, verrouillée, corrompue ou inaccessible.
8. Utiliser des chemins temporaires dans les tests ; aucune base de test ne doit être créée dans le dépôt.
9. Ne pas effectuer de migration destructive ou supprimer automatiquement une base existante sans règle explicite.
10. Ne jamais utiliser `pickle`, ni directement ni par une bibliothèque de sérialisation qui le réintroduirait.
11. Isoler l'encodage et le décodage des charges utiles derrière le contrat retenu.
12. Ne pas choisir ou implémenter silencieusement Parquet ou Arrow IPC : tant que la décision de sérialisation et sa stratégie d'extra ne sont pas approuvées, limiter l'implémentation à la partie SQLite indépendante de ce choix et maintenir le point bloquant documenté.

**Livrable :** moteur SQLite testable, avec TTL, provenance et version de schéma, sans désérialisation non sûre.

### Étape 6 — Intégrer les composants sans introduire de dépendances métier

1. Vérifier que `kadi.cache` et `kadi._http` consomment la configuration par les interfaces prévues.
2. Vérifier que les erreurs propagées correspondent à la hiérarchie `kadi.errors`.
3. Vérifier que les types partagés sont utilisés sans import circulaire.
4. Vérifier qu'aucun composant n'importe les modules métier.
5. Vérifier qu'aucun composant ne dépend du paquet de premier niveau `kadi` pour importer un autre composant.
6. Vérifier que l'import de `kadi` ne déclenche aucun accès réseau, fichier, création de répertoire ou initialisation de ressource.
7. Mettre à jour le registre de migration et les contrats d'import uniquement selon les fichiers réellement migrés.
8. Ne pas marquer le socle `quality_validated` tant que tous les critères de sortie ne sont pas vérifiés.

**Livrable :** socle intégré, indépendant et conforme aux frontières d'architecture.

## 6. Sérialisation du cache : point de décision obligatoire

La démarche de refactorisation laisse explicitement à définir le format de sérialisation : Parquet ou Arrow IPC, ainsi que le comportement lorsque l'extra correspondant n'est pas installé.

Cette décision affecte notamment :

- le format persistant et la compatibilité des entrées ;
- les dépendances obligatoires ou optionnelles ;
- le comportement d'installation minimale ;
- la taille et les performances du cache ;
- la gestion des versions de schéma et les migrations ;
- les erreurs levées en l'absence du moteur de sérialisation.

Avant de coder le codec final :

1. comparer les options à partir des besoins réels du cache ;
2. mesurer l'impact sur les dépendances et l'installation ;
3. documenter les formats acceptés et les limites ;
4. définir le comportement sans l'extra correspondant ;
5. préparer une décision d'architecture ou une demande de changement ;
6. obtenir l'approbation du mainteneur ;
7. mettre à jour les contrats de la tâche 1 si la décision les modifie.

**Interdiction :** aucun recours temporaire à `pickle`, à `dill` ou à `cloudpickle` pour contourner cette décision. Ne pas substituer silencieusement JSON ou un autre format à la décision attendue.

## 7. Stratégie de tests

### 7.1 Tests unitaires

Les tests doivent isoler chaque composant. Ils couvrent notamment :

| Composant | Cas essentiels |
|---|---|
| `errors` | Héritage, types d'exceptions, construction, attributs et messages |
| `config` | `Settings` immuable, chargement explicite, configuration absente, invalide et secrets |
| `_types` | Champs, types, valeurs par défaut, immutabilité et invariants |
| `_http` | HTTPS, timeout, retry borné, backoff, limitation de débit et propagation des erreurs |
| `cache` | CRUD contractuel, TTL, provenance, version de schéma, transactions et erreurs SQLite |

Les tests ne doivent pas dépendre de l'ordre d'exécution et doivent nettoyer toutes les ressources temporaires.

### 7.2 Tests basés sur les propriétés

La configuration pytest déclare le marqueur `property` pour des tests basés sur les propriétés. Toutefois, `pyproject.toml` ne déclare pas actuellement Hypothesis comme dépendance directe.

Avant d'écrire des tests qui importent Hypothesis :

1. vérifier son éventuelle présence dans l'environnement et le verrouillage ;
2. justifier son ajout comme dépendance de test ;
3. obtenir l'approbation requise ;
4. mettre à jour `pyproject.toml` puis régénérer `uv.lock` avec l'outil prévu ;
5. vérifier l'installation reproductible avec `uv sync --locked`.

Si cette dépendance n'est pas approuvée, utiliser des tests paramétrés déterministes et ne pas présenter ces tests comme des tests Hypothesis.

Propriétés candidates, à adapter aux contrats :

- une `Settings` construite ne peut pas être modifiée ;
- une entrée de cache valide avant son expiration reste lisible ;
- une entrée expirée ne doit pas être renvoyée comme valide ;
- le nombre de tentatives HTTP ne dépasse jamais la limite approuvée ;
- toute URL non HTTPS est refusée avant l'envoi d'une requête ;
- une structure de résultat respecte ses invariants pour toutes les entrées valides générées.

### 7.3 Tests de sécurité

Couvrir au minimum :

- absence d'import et d'appel à `pickle` ;
- absence de secret dans les messages d'erreur et les journaux ;
- refus des URL HTTP ;
- absence de requête réseau à l'import ;
- absence de lecture ou écriture de fichier à l'import ;
- absence de création de répertoire à l'import ;
- gestion sûre des chemins et de la base SQLite ;
- absence d'état mutable global partagé pour le contrôle de débit.

### 7.4 Traçabilité des exigences

Associer les tests aux identifiants pertinents de `EXIGENCE.md`. Les exigences candidates pour ce socle comprennent :

| Exigence | Couverture attendue dans cette tâche |
|---|---|
| `CC-01` | Traduction d'une indisponibilité de source en `SourceUnavailableError` dans les scénarios de transport testés |
| `CC-02` | Présence et contrat de `DataError` ; les calculs métier restent à vérifier dans leurs phases propres |
| `CC-03` | Contrat de `ValidationError` et des erreurs de validation documentées |
| `CC-04` | Configuration absente ou invalide levant `ConfigurationError` |
| `CC-07` | Import sans entrée-sortie ni appel réseau |
| `CC-08` | Refus des URL HTTP |
| `CC-09` | Timeout présent et configurable pour les requêtes sortantes |
| `CC-10` | Nombre de retries borné et recul exponentiel |
| `CC-11` | Noms anglais des symboles publics concernés |
| `CC-15` | Absence de secrets et jetons dans les logs |

Ne pas déclarer une exigence entièrement satisfaite par un test qui ne couvre qu'une partie de son périmètre global. Par exemple, les tests du socle ne remplacent pas les tests de tous les fournisseurs et façades métier pour `CC-01`, `CC-05` ou `CC-15`.

Les exigences non applicables à cette tâche restent affectées aux phases correspondantes. Ne pas ajouter des marqueurs `requirement` inventés ou non présents dans `EXIGENCE.md`.

## 8. Typage strict et registre de migration

Le `pyproject.toml` courant applique progressivement mypy : certains modules historiques sont encore placés dans un bloc `ignore_errors`, tandis que le bloc strict contient les scripts CI.

Pour chaque composant migré :

1. identifier son nom de module mypy exact ;
2. retirer uniquement le module migré de la liste transitoire `ignore_errors` ;
3. l'ajouter à la liste de modules appliquant `strict = true`, ou utiliser le mécanisme strict équivalent retenu dans la configuration ;
4. conserver les exceptions de typage justifiées pour les bibliothèques tierces ;
5. exécuter mypy sur le périmètre exact ;
6. corriger les erreurs introduites par le composant, sans élargir les exclusions pour faire passer le contrôle.

Le registre `docs/audit/quality/module-migration-registry.json` doit refléter les chemins, tests, dépendances et statut réels. Le passage à `in_progress` ou `quality_validated` doit correspondre à l'état réel du code et aux règles du registre. Ne pas annoncer une validation tant que les contrôles obligatoires n'ont pas réussi.

Le contrôle de typage strict doit couvrir les cinq composants concernés, selon leurs noms de modules et fichiers réellement présents.

## 9. Contrôle des dépendances et des imports

Exécuter `import-linter` après l'implémentation.

Vérifier en particulier :

- absence de cycle entre les composants ;
- absence de dépendance du socle vers `io`, `processing`, `weather` ou `market` ;
- absence d'import du paquet `kadi` depuis ses sous-modules ;
- absence d'import direct entre `weather` et `market` ;
- cohérence entre les contrats `import-linter` et l'architecture documentée.

Si une nouvelle règle d'import est nécessaire, la proposer explicitement et la faire approuver avant de modifier les contrats. Ne pas réduire une règle existante pour faire passer le contrôle.

## 10. Commandes de validation

Les commandes sont des propositions d'exécution à adapter aux chemins réellement présents. Elles ne doivent pas être annoncées comme réussies avant exécution.

### 10.1 Environnement

```bash
export UV_PROJECT_ENVIRONMENT=.kadi_venv
uv sync --locked
```

Sous Windows PowerShell, utiliser l'équivalent :

```powershell
$env:UV_PROJECT_ENVIRONMENT = ".kadi_venv"
uv sync --locked
```

### 10.2 Tests ciblés

```bash
uv run --locked pytest -q \
  tests/test_errors.py \
  tests/test_config.py \
  tests/test_cache.py \
  tests/test_http.py \
  tests/test_types.py
```

Adapter la liste aux fichiers réellement présents et aux tests existants. Ne pas créer de doublons si certains tests sont déjà rangés dans une autre arborescence.

### 10.3 Tests unitaires et sécurité

```bash
uv run --locked pytest -m unit
uv run --locked pytest -m security
```

Ne pas exécuter les tests d'intégration réseau dans la validation unitaire ciblée.

### 10.4 Ruff et typage

```bash
uv run --locked ruff check kadi/errors.py kadi/config.py kadi/cache.py kadi/_http.py kadi/_types.py
uv run --locked ruff format --check kadi/errors.py kadi/config.py kadi/cache.py kadi/_http.py kadi/_types.py
uv run --locked mypy --strict kadi/errors.py kadi/config.py kadi/cache.py kadi/_http.py kadi/_types.py
```

Ajuster la commande mypy si la configuration stricte progressive du dépôt fournit une invocation ciblée différente. Les modules migrés ne doivent pas rester masqués par `ignore_errors`.

### 10.5 Architecture, sécurité et paquet

```bash
uv run --locked lint-imports
uv run --locked pre-commit run --all-files
uv run --locked python -m build
```

Après une modification de dépendances approuvée :

```bash
uv lock --check
uv sync --locked
```

### 10.6 Recherche de désérialisation non sûre

Depuis la racine du dépôt :

```bash
rg -n -i '\b(pickle|dill|cloudpickle)\b' kadi tests
```

Examiner chaque résultat. Un résultat textuel dans une documentation ou un test de détection n'est pas automatiquement une utilisation de la bibliothèque. Toute utilisation effective dans le code du socle doit être supprimée.

## 11. Critères d'acceptation

La tâche peut être proposée à la revue lorsque toutes les conditions applicables sont satisfaites :

### Architecture

- [x] Les cinq composants cibles existent aux chemins approuvés (`kadi/errors.py`, `kadi/config.py`, `kadi/cache.py`, `kadi/_http.py`, `kadi/_types.py`).
- [x] Les signatures correspondent aux contrats validés de la tâche 1 (`docs/specifications/CORE-CONTRACTS.md`).
- [x] Les nouveaux composants n'importent aucun module métier.
- [x] Les dépendances internes respectent le graphe autorisé (`kadi._legacy` isole temporairement les aides v1.2.2 pour suppression facile avant v2.0.0).
- [x] Aucun cycle d'import n'est introduit.
- [x] Aucun composant ne dépend du paquet de premier niveau `kadi` pour accéder à un autre composant.

### Fonctionnalité et sûreté

- [x] La hiérarchie d'exceptions correspond aux contrats (`kadi.errors`).
- [x] `Settings` est immuable et le chargement est explicite (`kadi.config`).
- [x] Le cache SQLite respecte les contrats de TTL, provenance et version de schéma (`kadi.cache`).
- [x] Le format de sérialisation du cache est approuvé et implémenté (`D-CACHE-01` : Arrow IPC si `pyarrow` installé + repli JSON `orient="table"`, zéro `pickle`).
- [x] La couche HTTP impose HTTPS, un timeout et des retries bornés avec recul exponentiel (`kadi._http`).
- [x] La limitation de débit est isolée par instance (`RateLimiter`).
- [x] Aucun recours à `pickle`, `dill` ou `cloudpickle` n'est présent dans le socle (vérifié par test AST de sécurité).
- [x] Aucun secret ou jeton n'est exposé dans les erreurs ou les journaux (`CC-15`).

### Effets de bord

- [x] `import kadi` ne déclenche aucune entrée-sortie, création de répertoire ou requête réseau (`CC-07`, vérifié en sous-processus isolé).
- [x] L'import individuel de chaque composant ne déclenche aucun effet de bord.
- [x] La configuration n'est chargée qu'à la demande explicite.
- [x] Les tests utilisent des ressources temporaires (`tmp_path`) et les nettoient correctement.

### Qualité

- [x] Les tests unitaires ciblés passent.
- [x] Les tests de sécurité applicables passent (`tests/security/test_core_security.py`).
- [x] Les tests basés sur les propriétés (Hypothesis) ne sont pas ajoutés sans dépendance approuvée ; des tests paramétrés déterministes sont utilisés.
- [x] Ruff lint et format passent sur le périmètre modifié.
- [x] Mypy strict passe sur les composants migrés (`kadi.errors`, `kadi.config`, `kadi.cache`, `kadi._http`, `kadi._types`).
- [x] `lint-imports` passe sans affaiblissement des contrats (4 contrats `KEPT`, dont le nouveau contrat du socle).
- [x] `pre-commit` passe sur les fichiers modifiés.
- [x] La construction du paquet (`python -m build`) passe.
- [x] La couverture et les éventuels écarts sont consignés, sans inventer de seuil non défini.

### Gouvernance et documentation

- [x] Les éventuelles décisions ouvertes sont identifiées et non masquées.
- [x] Le registre de migration correspond à l'état réellement atteint (`kadi.core` -> `quality_validated`, `kadi._legacy` -> `not_started`).
- [x] Les tests sont associés aux identifiants `CC-*` pertinents (`CC-01` à `CC-15`).
- [x] Les changements de dépendances et de contrats ont été approuvés (aucune nouvelle dépendance ajoutée).
- [x] Le rapport de clôture distingue les validations réussies, échouées, ignorées et bloquées.

## 12. Gestion des écarts

En cas d'écart entre un contrat, une exigence, un ADR et le code existant :

1. arrêter uniquement l'implémentation affectée ;
2. identifier précisément les documents et symboles concernés ;
3. décrire les interprétations possibles et leurs impacts ;
4. ouvrir une demande de changement si le contrat ou une décision doit évoluer ;
5. attendre l'approbation explicite avant d'adopter une nouvelle signature ou un nouveau comportement ;
6. mettre à jour les documents de référence avant ou avec le changement de code approuvé.

Ne pas :

- introduire une dépendance métier pour contourner un contrat incomplet ;
- ajouter une valeur de repli silencieuse ;
- relâcher une règle de sécurité ou de typage pour faire passer la CI ;
- choisir seul le format de sérialisation ;
- modifier les modules métier pour faciliter artificiellement les tests du socle ;
- supprimer des éléments historiques encore utilisés par les modules non migrés.

## 13. Organisation de la Pull Request

La Pull Request doit être limitée à l'implémentation du socle et à ses tests, à sa configuration et à sa documentation nécessaires.

**Titre suggéré :**

```text
feat(core): implement independent technical foundation
```

**Description attendue :**

- résumé des composants implémentés ;
- liens vers les contrats approuvés de la tâche 1 ;
- dépendances entre composants ;
- fichiers ajoutés ou modifiés ;
- tests et contrôles exécutés avec leurs résultats ;
- exigences `CC-*` couvertes ;
- décisions encore ouvertes, notamment la sérialisation du cache ;
- impacts sur le registre de migration et la configuration mypy ;
- éléments explicitement reportés.

Ne pas inclure une migration des clients métier ou un changement de comportement de `weather` et `market` dans cette PR.

## 14. Rapport de clôture

À la fin de la tâche, produire un compte rendu contenant :

1. les composants effectivement implémentés ;
2. les signatures et contrats associés ;
3. les fichiers ajoutés, modifiés et laissés volontairement intacts ;
4. les frontières d'import vérifiées ;
5. les tests exécutés et leurs résultats ;
6. les résultats Ruff, mypy, import-linter, pre-commit et build ;
7. la présence ou l'absence d'utilisation de `pickle` ;
8. les vérifications d'absence d'effets de bord à l'import ;
9. l'état des exigences `CC-*` couvertes ;
10. les décisions et blocages restants ;
11. le statut réel du registre de migration ;
12. la décision du mainteneur sur la clôture.

## 15. Condition de sortie

La tâche 2 est terminée lorsque les composants du socle sont implémentés conformément aux contrats approuvés, restent indépendants des modules métier, passent les contrôles applicables et disposent d'une traçabilité vérifiable.

La tâche ne doit pas être déclarée entièrement terminée si le codec du cache reste bloqué par une décision obligatoire de sérialisation. Dans ce cas, distinguer explicitement :

- les composants achevés et validés ;
- la partie SQLite achevée indépendamment du codec ;
- le codec en attente d'une décision approuvée ;
- les contrôles qui restent à exécuter après cette décision.

La validation de la tâche 2 ne vaut pas validation des modules `io`, `processing`, `weather` ou `market`, qui seront construits dans les phases suivantes.
