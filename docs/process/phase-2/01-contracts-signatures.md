# Phase 2 — Tâche 1 : Définir les contrats et signatures de chaque composant

| Champ | Valeur |
|---|---|
| Projet | KadiPy |
| Version cible | 2.0.0 |
| Branche | `refactor/v2.0.0` |
| Phase | 2 — Socle technique |
| Tâche | 1 — Définition des contrats et signatures |
| Statut | Accompli (2026-12-16) |
| Référence principale | `docs/specifications/DEMARCHE-REFACTORISATION.md`, section Phase 2 |

---

## 1. Objectif

Définir, documenter et faire approuver les contrats techniques et les signatures des cinq composants transverses de KadiPy 2.0 :

1. `kadi.errors`
2. `kadi.config`
3. `kadi.cache`
4. `kadi._http`
5. `kadi._types`

À la fin de cette tâche, chaque composant doit avoir une responsabilité délimitée, une interface explicite, des types documentés, des règles d'erreur et des invariants vérifiables. Les modules des phases 3 à 5 doivent pouvoir utiliser le socle sans dépendre de détails d'implémentation.

**Cette tâche est une tâche de conception et de spécification, pas d'implémentation.** L'implémentation ne commence qu'après approbation explicite des contrats.

## 2. Principes non négociables

- Respecter les exigences approuvées et les ADR au statut `Accepted`.
- Ne pas transformer une proposition de la démarche en décision approuvée sans validation.
- Utiliser l'anglais pour les noms, signatures, annotations, docstrings, commentaires et messages d'erreur techniques.
- Définir des signatures explicites : aucun `**kwargs` ne doit masquer les paramètres acceptés.
- Annoter les entrées, sorties et attributs des interfaces retenues.
- Garder les composants du socle indépendants de `kadi.io`, `kadi.processing`, `kadi.weather` et `kadi.market`.
- Ne prévoir aucune entrée-sortie, création de répertoire, lecture de configuration ou connexion réseau à l'import.
- Ne jamais utiliser `pickle`.
- Ne jamais exposer de jeton, mot de passe, clé ou autre secret dans une exception ou un journal.
- Toute modification d'un contrat approuvé passe par une demande de changement (DC).

## 3. Documents de référence à consulter

| Document | Partie à examiner |
|---|---|
| `docs/specifications/DEMARCHE-REFACTORISATION.md` | Périmètre et critères de sortie de la Phase 2 |
| `docs/specifications/REACTORISATION.md` | Architecture cible, responsabilités et dépendances |
| `docs/specifications/EXIGENCE.md` | Exigences transverses `CC-01` à `CC-15` |
| `docs/specifications/USE-CASE.md` | Scénarios qui consommeront le socle |
| `docs/adr/README.md` et ADR acceptés | Noms, Python minimum, langue et décisions d'architecture |
| `pyproject.toml`, `uv.lock` | Dépendances réellement déclarées |
| `docs/changes/README.md` et le modèle DC | Procédure de changement et d'approbation |

En cas de contradiction entre documents, consigner le conflit et le soumettre au mainteneur. Ne pas le résoudre par interprétation personnelle.

## 4. Périmètre

### 4.1 Composants concernés

| Composant | Responsabilité à contractualiser |
|---|---|
| `kadi.errors` | Hiérarchie d'exceptions commune et informations d'erreur garanties |
| `kadi.config` | Paramètres immuables, validation et chargement explicite |
| `kadi.cache` | Cache SQLite unique, TTL, provenance et version de schéma |
| `kadi._http` | Transport HTTP commun, HTTPS, timeout, retry, backoff et limitation par instance |
| `kadi._types` | Alias, Protocols et structures de résultats réellement partagés |

### 4.2 Hors périmètre

- Implémentation des composants et migration des anciens modules.
- Contrats détaillés de `kadi.io`, `kadi.processing`, `kadi.weather` et `kadi.market`.
- Formules agronomiques, algorithmes métier et paramètres économiques.
- Compatibilité de l'ancienne API v1.x.
- Publication sur PyPI.
- Ajout d'une dépendance ou choix de sérialisation sans analyse et approbation.

### 4.3 Frontières d'architecture à préserver

- `kadi.cache` dépend uniquement de `kadi.errors` et `kadi.config`.
- `kadi._http` dépend uniquement de `kadi.errors` et `kadi.config`.
- `kadi.processing` dépend de `kadi.io` et `kadi.errors`.
- `kadi.weather` et `kadi.market` utilisent le socle sans s'importer mutuellement.
- Aucun module ne doit importer le paquet racine `kadi`.
- Les modules préfixés par `_` restent internes et ne sont pas ré-exportés dans l'API publique.

La décision acceptée `ADR-0003` impose `kadi.processing`. Une ancienne représentation utilisant `kadi.data` ne doit pas être réintroduite.

## 5. Démarche

### Étape 1 — Établir la traçabilité

Créer une matrice reliant chaque contrat à sa responsabilité, ses consommateurs, les exigences `CC-*`, les tests prévus et les décisions encore ouvertes.

Distinguer explicitement :
- les exigences obligatoires déjà approuvées ;
- les choix techniques qui restent à proposer ;
- les décisions qui nécessitent une DC ou un ADR.

### Étape 2 — Définir les interfaces

Pour chaque composant, identifier :
- les classes, fonctions, méthodes, Protocols et structures nécessaires ;
- les noms et chemins d'import autorisés ;
- les paramètres obligatoires et optionnels ;
- les types acceptés et les valeurs de retour ;
- les exceptions possibles ;
- les effets de bord autorisés et leur moment d'exécution ;
- les éléments internes qui ne doivent pas être exposés.

Rédiger les signatures en syntaxe Python et les vérifier avec les règles de typage strict. Une signature candidate n'est pas approuvée tant qu'elle n'a pas été validée.

### Étape 3 — Définir les invariants

Documenter les propriétés qui doivent rester vraies, quelle que soit l'implémentation :
- immutabilité de `Settings` ;
- absence d'effets de bord à l'import ;
- absence de `pickle` ;
- transport HTTPS uniquement ;
- timeout effectif sur chaque requête sortante ;
- nombre de tentatives borné et backoff exponentiel ;
- limitation de débit portée par une instance, sans état global mutable ;
- expiration cohérente des entrées de cache ;
- provenance et version de schéma conservées avec les entrées de cache ;
- absence de secrets dans les exceptions et les journaux.

### Étape 4 — Instruire les choix non spécifiés

Comparer les options lorsque les documents ne fixent pas le choix. Décrire pour chaque option les conséquences sur les dépendances, la taille de l'installation, la portabilité, la sécurité, les performances, la testabilité et la migration.

Les sujets à instruire au minimum sont :
- Parquet ou Arrow IPC pour les charges utiles du cache ;
- comportement du cache si la dépendance de sérialisation est absente ;
- sérialisation des types non tabulaires ;
- valeurs par défaut et unités des timeouts, retries et délais de backoff ;
- méthodes HTTP et catégories d'erreurs pouvant déclencher un retry ;
- priorités de chargement et noms des variables de configuration ;
- expiration, corruption et migration du cache.

Ne pas retenir arbitrairement une option. Obtenir l'approbation du mainteneur et, si le choix modifie l'architecture ou le périmètre, appliquer la procédure DC/ADR.

### Étape 5 — Revue et approbation

Faire relire le contrat complet pour vérifier la cohérence entre hiérarchie d'erreurs, configuration, cache, transport et types partagés. Enregistrer les approbations, réserves et décisions reportées.

Les contrats non approuvés restent au statut `Proposed` et ne peuvent pas servir de base à l'implémentation.

## 6. Contrats à définir par composant

### 6.1 `kadi.errors`

**Responsabilité :** fournir une hiérarchie cohérente permettant de distinguer indisponibilité de source, données insuffisantes, entrée invalide et configuration invalide.

| Élément | Contrat attendu |
|---|---|
| `KadiError` | Classe de base commune |
| `SourceUnavailableError` | Indisponibilité d'une source, sans valeur de repli silencieuse |
| `DataError` | Données insuffisantes ; communiquer le nombre d'observations manquantes lorsque cela s'applique (`CC-02`) |
| `ValidationError` | Argument ou donnée invalide ; le nom de l'argument doit figurer dans le message (`CC-03`) |
| `ConfigurationError` | Configuration absente ou invalide (`CC-04`) |

Pour chaque classe, définir la classe parente, le constructeur, les paramètres nommés, les attributs garantis, le contenu minimal du message, la propagation de la cause et les informations à masquer.

Ne pas présumer le nom exact d'un attribut comme `missing_count` ou `argument`. Le choisir et le faire approuver dans le contrat.

**Vérifications prévues :** hiérarchie, distinction des classes, nombre manquant de `DataError`, nom de l'argument de `ValidationError`, propagation de cause et absence de secrets dans `str(error)` et les journaux.

### 6.2 `kadi.config`

**Responsabilité :** centraliser les paramètres nécessaires aux composants dans une structure immuable, validée et chargée explicitement.

| Élément | Contrat attendu |
|---|---|
| `Settings` | `dataclass` immuable ; champs, types, unités, défauts et validations explicites |
| `load()` | Chargement explicite retournant un `Settings` valide |
| Sources de configuration | Sources autorisées et ordre de priorité documentés |
| Validation | Valeur absente ou invalide traitée avec `ConfigurationError` |
| Secrets | Valeurs sensibles masquées dans `repr`, exceptions et logs |

Définir les paramètres réellement nécessaires à `cache` et `_http`, le type et l'unité de chaque champ, les valeurs par défaut justifiées, les sources autorisées et leur priorité, le comportement face aux chaînes vides et valeurs mal formées, ainsi que les moyens de tester le chargement.

**Invariants :**
- `Settings` ne peut pas être modifié après construction.
- Importer `kadi.config` ne lit aucun fichier et ne crée aucun répertoire.
- `load()` est l'action explicite qui déclenche le chargement.
- Une configuration absente ou invalide produit `ConfigurationError`.

Ne pas ajouter de paramètres sans consommateur identifié.

### 6.3 `kadi.cache`

**Responsabilité :** remplacer les caches SQLite concurrents par un mécanisme partagé intégrant expiration, provenance et version de schéma.

Contractualiser :
- les opérations supportées (lecture, écriture, invalidation, suppression, inspection) et leurs signatures ;
- la construction, la normalisation et l'unicité des clés ;
- les types de charges utiles et le format de sérialisation ;
- l'unité du TTL, son point de départ et le comportement à expiration ;
- les métadonnées de provenance ;
- la version de schéma et son évolution ;
- l'emplacement SQLite, le cycle de vie des connexions et la concurrence ;
- le traitement d'une base corrompue, inaccessible ou d'une charge invalide.

**Décision à instruire :** la démarche autorise Parquet ou Arrow IPC, mais ne tranche ni le format ni le comportement sans l'extra correspondante. Comparer les options, leurs dépendances, leur empreinte d'installation et la compatibilité des données persistées. Faire approuver la décision avant implémentation.

**Invariants :**
- aucune utilisation de `pickle` ;
- aucune entrée expirée n'est présentée comme valide ;
- provenance et version de schéma vérifiables ;
- aucun accès fichier déclenché par l'import ;
- pas de corruption silencieuse en accès concurrent.

Ne pas figer les noms de méthodes ou la structure SQL avant d'avoir établi les cas d'usage des consommateurs.

### 6.4 `kadi._http`

**Responsabilité :** fournir un transport HTTP commun garantissant une politique cohérente de sécurité et de résilience.

Contractualiser :
- la forme de l'interface : client, fonctions ou combinaison ;
- les signatures de requête et méthodes HTTP autorisées ;
- les paramètres, en-têtes, corps et types de réponse ;
- le refus de toute URL non HTTPS avec `ConfigurationError` (`CC-08`) ;
- le timeout effectif par requête, surchargeable par appel et doté d'un défaut (`CC-09`) ;
- le nombre maximal de tentatives et la formule du backoff exponentiel (`CC-10`) ;
- les erreurs et statuts qui déclenchent un retry ;
- les méthodes pour lesquelles le retry est autorisé ;
- le comportement des redirections, notamment HTTPS vers HTTP ;
- la limitation de débit portée par une instance ;
- le cycle de vie du client et des ressources ;
- la correspondance entre erreurs réseau/HTTP et exceptions KadiPy ;
- le masquage des en-têtes sensibles dans logs et exceptions (`CC-15`) ;
- l'injection d'un transport ou mécanisme équivalent pour tester à la frontière réseau.

**Invariants :**
- toute requête sortante utilise HTTPS ;
- chaque requête possède un timeout effectif ;
- les retries sont bornés et utilisent un backoff exponentiel ;
- la limitation de débit n'utilise aucun état global mutable ;
- aucune requête réseau à l'import ;
- aucun secret journalisé.

### 6.5 `kadi._types`

**Responsabilité :** regrouper uniquement les alias, Protocols et structures typées réellement partagés.

Examiner les alias nécessaires, les structures de résultats communes, les Protocols d'intégration, la provenance et les types de transport/cache. Chaque type doit avoir un propriétaire logique et des consommateurs identifiés.

Vérifier notamment, si leur partage est confirmé :
- `RainProbabilityResult` et le Protocol `RainForecast`, dont la méthode est `rain_probability(days: int = 1) -> RainProbabilityResult` et le champ `tomorrow` appartient à `[0.0, 1.0]` ;
- les champs `simulated`, `input_provenance` et `confidence` pour les résultats de décision concernés ;
- `experimental` pour les résultats expérimentaux concernés.

Ne pas déplacer automatiquement les structures propres à `weather` ou `market` dans `_types`. Un type à usage unique reste dans son module propriétaire, sauf justification approuvée.

Pour chaque type retenu, documenter ses champs, annotations, unités, bornes, nullabilité, immutabilité éventuelle et niveau de stabilité (interne ou API publique).

## 7. Matrice initiale de traçabilité

| Exigence | Composant(s) concernés | Vérification attendue |
|---|---|---|
| `CC-01` | `errors`, `_http` | Indisponibilité : `SourceUnavailableError`, sans fallback ; exception documentée pour `ping` |
| `CC-02` | `errors`, `_types` | `DataError` avec nombre manquant ; résultat partiel documenté pour un agrégat |
| `CC-03` | `errors` | `ValidationError` avec nom de l'argument |
| `CC-04` | `errors`, `config` | `ConfigurationError` pour configuration absente/invalide |
| `CC-05` | `_types` et consommateurs | Résultat mixte réel/simulé marqué `simulated=True` |
| `CC-06` | `_types` et consommateurs | Résultats de décision avec `simulated`, `input_provenance`, `confidence` |
| `CC-07` | Tous | Aucun effet d'entrée-sortie à l'import |
| `CC-08` | `_http` | Refus des URL HTTP |
| `CC-09` | `config`, `_http` | Timeout par défaut et surcharge par appel |
| `CC-10` | `config`, `_http` | Retry borné et backoff exponentiel |
| `CC-11` | Tous | Noms publics en anglais |
| `CC-12` | `_types` et consommateurs | Entrées date acceptées et normalisation UTC |
| `CC-13` | `_types` et consommateurs | Unités explicites dans les noms des champs |
| `CC-15` | `errors`, `config`, `cache`, `_http` | Aucun secret dans les journaux |

`CC-14` (idempotence des opérations de fichiers) relève principalement de `kadi.io`. Ne pas l'attribuer artificiellement à un composant du socle qui ne réalise pas ces opérations.

## 8. Livrables

1. **Contrat du socle technique** : document réunissant les cinq interfaces, signatures, types, erreurs, invariants et exemples.
2. **Matrice de traçabilité** : composants ↔ signatures ↔ exigences `CC-*` ↔ tests prévus.
3. **Registre des décisions** : choix approuvés et sujets ouverts, avec DC/ADR le cas échéant.
4. **Schéma de dépendances** : dépendances autorisées entre les cinq composants et leurs consommateurs.
5. **Rapport de revue** : approbations, réserves, décisions reportées et blocages.

Emplacement proposé : `docs/specifications/CORE-CONTRACTS.md`. Vérifier d'abord qu'aucun document existant ne remplit déjà ce rôle et faire approuver le chemin avant création.

## 9. Critères d'acceptation

- [x] Les cinq composants ont une responsabilité et une frontière explicites (`docs/specifications/CORE-CONTRACTS.md`).
- [x] Chaque fonction, méthode, classe et structure retenue possède une signature ou un schéma de champs documenté.
- [x] Paramètres obligatoires, paramètres optionnels, défauts, unités et types de retour sont explicites.
- [x] Les exceptions possibles sont documentées.
- [x] Les cinq classes d'erreur possèdent un contrat cohérent (`kadi.errors`).
- [x] `Settings` est spécifié comme immuable et chargé explicitement via `load()` (`kadi.config`).
- [x] Le contrat du cache définit clé, valeur, TTL, provenance, version de schéma et comportement d'échec (`kadi.cache`).
- [x] Parquet/Arrow et le comportement sans dépendance optionnelle sont approuvés (`D-CACHE-01` : Arrow IPC si `pyarrow` installé + repli JSON `orient="table"`, zéro `pickle`).
- [x] Le contrat HTTP couvre HTTPS, timeout, retry borné, backoff, limitation par instance, erreurs et secrets (`kadi._http`).
- [x] Chaque type partagé a un propriétaire et des consommateurs identifiés (`D-TYPES-01` : 4 types dans `kadi._types`, `DecisionMetadata` dans `kadi.market`).
- [x] Aucune dépendance circulaire ou dépendance vers un module métier n'est introduite.
- [x] Les exigences transverses applicables (`CC-01` à `CC-15`, hors `CC-14` propre à `kadi.io`) sont reliées à des tests prévus.
- [x] Les choix non spécifiés (`D-CACHE-01`, `D-HTTP-01`, `D-HTTP-02`, `D-CFG-01`, `D-CACHE-02`, `D-TYPES-01`) sont approuvés.
- [x] Le mainteneur (`@delsDin`) a explicitement approuvé le contrat le 2026-12-16.
- [x] Aucune implémentation n'a été engagée sur la base d'un contrat non approuvé.

## 10. Contrôles à exécuter

Depuis la racine du dépôt :

```bash
source .kadi_venv/bin/activate

git status --short
git diff --check

uv run --locked lint-imports
uv run --locked mypy --strict kadi/
uv run --locked ruff check kadi/
uv run --locked ruff format --check kadi/
uv run --locked pytest -q
```

Ces commandes contrôlent l'état existant du dépôt. Elles ne prouvent pas le bon fonctionnement de contrats qui ne sont pas encore implémentés.

Après approbation, les tests de la tâche d'implémentation devront couvrir les erreurs, l'immuabilité et le chargement de `Settings`, les TTL/provenances/schémas du cache, HTTPS/timeouts/retries/backoff/limitation de débit, les types partagés et l'absence d'effets de bord à l'import.

## 11. Gestion des écarts et décisions

| Situation | Action |
|---|---|
| Exigence ambiguë ou contradictoire | Consigner l'écart et demander une décision du mainteneur |
| Signature incompatible avec une exigence | Ouvrir une DC avant de modifier le contrat |
| Choix modifiant architecture ou dépendances | Comparer les options et proposer un ADR si nécessaire |
| Besoin métier découvert | Le renvoyer au module propriétaire |
| Type partagé avec un seul consommateur | Le conserver dans son module propriétaire sauf justification approuvée |
| Sérialisation non tranchée | Maintenir un gate ; ne pas implémenter un format non approuvé |
| Signature approuvée à modifier | DC, analyse d'impact, mise à jour du contrat et des tests |

## 12. Rapport de clôture

Le rapport final indique :
- les cinq composants examinés ;
- les signatures et structures approuvées ;
- les exigences transverses couvertes ;
- les décisions approuvées et les liens vers les ADR ;
- les DC créées ou mises à jour ;
- les choix laissés ouverts et leurs raisons ;
- les validations exécutées ;
- les réserves et blocages ;
- la confirmation explicite du mainteneur.

**Règle de clôture :** la tâche est terminée lorsque le contrat du socle est approuvé. La tâche d'implémentation suivante prend ce document comme source de vérité.

---

## 13. Rapport de clôture (2026-12-16)

- **Branche :** `docs/core-contracts-signatures` (PR vers `refactor/v2.0.0`).
- **Livrable approuvé :** `docs/specifications/CORE-CONTRACTS.md` (statut `Accepted` le 2026-12-16 par `@delsDin`).
- **Composants contractualisés :** `kadi.errors`, `kadi.config`, `kadi.cache`, `kadi._http`, `kadi._types`.
- **Exigences transverses couvertes :** `CC-01` à `CC-13` et `CC-15` (`CC-14` réservée à `kadi.io`).
- **Décisions approuvées :** `D-CACHE-01` (Arrow IPC + repli JSON `orient="table"`), `D-HTTP-01` (`30.0s` / `3` retries / `1.0s` base, `Retry-After <= 60.0s`), `D-HTTP-02` (`GET` uniquement sur erreurs transitoires), `D-CFG-01` (`KADI_*` + `HAPI_APP_IDENTIFIER` + `KADI_FUEL_PRICE_XOF_L`, priorité `overrides > env > config_file > defaults`), `D-CACHE-02` (entrée corrompue -> miss + warning ; base inaccessible -> exception), `D-TYPES-01` (4 types partagés dans `kadi._types`, `DecisionMetadata` dans `kadi.market`).
- **Validations exécutées :** `git diff --check`, `uv lock --check`, `lint-imports` (`3 kept, 0 broken`), `pre-commit` sur les fichiers créés/modifiés, `pytest tests/test_ci_quality_scope.py tests/test_validate_commit_msg.py` (`43 passed`), baseline `v1.2.2` intacte.
- **Réserves / blocages :** aucun blocage ; la tâche d'implémentation suivante peut démarrer après fusion de cette PR dans `refactor/v2.0.0`.
