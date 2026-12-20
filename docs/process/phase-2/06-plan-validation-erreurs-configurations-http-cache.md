# Étape 6 — Tester les erreurs, les configurations absentes ou invalides, les délais, les retries et les réponses malformées

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 |
| Phase | Phase 2 — Socle technique |
| Branche cible | `refactor/v2.0.0` |
| Exigences principales | `CC-01` à `CC-04`, `CC-08` à `CC-10`, `CC-15` |
| Statut | Clôturée (2026-12-20, PR #327 validée en CI Python 3.12 / 3.13 / 3.14) |
| Environnement de développement | `.kadi_venv` |

## 1. Objectif

Vérifier, par des tests déterministes, que les cinq composants du socle technique réagissent correctement aux erreurs, aux configurations absentes ou invalides, aux délais, aux tentatives répétées et aux réponses HTTP malformées.

Cette étape complète les tests unitaires déjà présents. Elle ne consiste pas à réécrire les suites existantes : les nouveaux cas doivent être ajoutés aux fichiers de tests concernés, en conservant les tests valides et leur traçabilité.

Les tests doivent démontrer les comportements contractuels suivants :

- les exceptions KadiPy exposent les informations de diagnostic attendues sans divulguer de secrets ;
- une configuration absente, illisible ou invalide produit une erreur explicite ;
- le cache rejette les paramètres invalides et traite correctement les erreurs de stockage et les données corrompues ;
- le client HTTP applique les délais, les retries et le backoff prévus ;
- les réponses HTTP non conformes sont rejetées sans erreur ambiguë ni fuite d'informations sensibles.

## 2. Principes d'exécution

1. **Compléter avant de remplacer.** Conserver les tests existants et ajouter uniquement les cas manquants. Une suppression ou une réorganisation importante doit être justifiée par un défaut constaté.
2. **Tester les contrats, pas les détails privés.** Préférer les interfaces publiques et les résultats observables. L'injection de transport, d'horloge et de fonction `sleep` est autorisée lorsqu'elle est prévue par le composant.
3. **Rendre les tests déterministes.** Aucun appel réseau réel, aucun délai réel et aucune dépendance à l'heure du système ne doivent être nécessaires pour les tests unitaires.
4. **Vérifier les exceptions complètes.** Tester la classe, les attributs structurés (`key`, `extra`, `source`, `status_code`, `argument`) et, lorsque prévu, la chaîne de causes `__cause__`.
5. **Ne pas masquer les erreurs.** Ne pas élargir inutilement les exceptions capturées, affaiblir les assertions ou transformer un échec en simple avertissement pour faire passer la suite.
6. **Protéger les secrets.** Les messages d'erreur et les journaux ne doivent pas révéler les jetons, mots de passe, identifiants d'API ou en-têtes sensibles.
7. **Respecter le périmètre de migration.** Ne pas modifier les tests de `tests/test_kidas/` ni les composants legacy destinés à être remplacés en Phase 3. Les exemples et notebooks restent exclus de cette étape.

## 3. Documents et éléments de référence

Consulter avant toute modification :

- `docs/specifications/EXIGENCE.md` — exigences `CC-01` à `CC-04`, `CC-08` à `CC-10` et `CC-15` ;
- `docs/specifications/CORE-CONTRACTS.md` — contrats des exceptions, de `kadi.config`, de `kadi.cache` et de `kadi._http` ;
- `docs/specifications/DEMARCHE-REFACTORISATION.md` — périmètre et critères de sortie de la Phase 2 ;
- `docs/adr/ADR-0004-v1-api-compatibility-policy.md` — absence de garantie de compatibilité avec v1.x ;
- `docs/adr/ADR-0006-english-code-and-technical-docs.md` — langue du code, des tests, des messages et de la documentation technique ;
- `tests/unit/test_errors.py` ;
- `tests/unit/test_config_v2.py` ;
- `tests/unit/test_cache_v2.py` ;
- `tests/unit/test_http.py` ;
- `tests/unit/test_types.py`.

Les contrats approuvés dans `CORE-CONTRACTS.md` restent la référence. Si un test révèle une contradiction entre le comportement souhaité et un contrat accepté, ne pas modifier silencieusement ce contrat : documenter l'écart et obtenir une décision avant de changer le comportement.

## 4. État initial de la couverture

L'inventaire effectué sur la révision `2e7b06c5368abac95edb74beb29f44cd11e5d925` de la branche `fix/import-side-effects` a identifié les tests suivants :

| Domaine | Fichier existant | Couverture déjà présente | Compléments à examiner |
|---|---|---|---|
| Exceptions | `tests/unit/test_errors.py` | Hiérarchie, attributs, calcul de `missing_count`, argument vide, clé et extra | Chaînage de cause réellement produit par les appels ; cas limites des diagnostics |
| Configuration | `tests/unit/test_config_v2.py` | Valeurs par défaut, immuabilité, priorité des sources, valeurs d'environnement invalides, clés inconnues, masquage HAPI | Fichier absent, TOML malformé ou illisible, valeurs invalides via `overrides`, types invalides |
| Cache | `tests/unit/test_cache_v2.py` | Initialisation différée, aller-retour JSON/DataFrame, TTL, version de schéma, corruption, absence de `pyarrow`, TTL nul et namespace vide | Autres paramètres invalides, erreur de connexion ou d'opération SQLite, limites du comportement en cas d'erreur |
| HTTP | `tests/unit/test_http.py` | HTTPS, redirections, timeout par défaut et surchargé, retries GET sur 503, absence de retry POST/404, timeout réseau, Content-Type, limitation de débit et secrets | `ConnectionError`, matrice des statuts retryables, `Retry-After`, retries désactivés, délais non finis, JSON malformé et UTF-8 invalide |
| Types | `tests/unit/test_types.py` | Provenance, normalisation UTC, immuabilité, bornes de probabilité et `Protocol` | Aucun ajout prévu sauf défaut découvert |

**Important :** cet inventaire décrit la couverture constatée dans les fichiers au commit indiqué. Il ne constitue pas un résultat d'exécution local de cette étape.

## 5. Périmètre des modifications

### Inclus

- Les cinq modules techniques : `kadi.errors`, `kadi.config`, `kadi.cache`, `kadi._http` et `kadi._types`.
- Les fichiers de tests unitaires correspondants sous `tests/unit/`.
- Les ajustements ciblés des modules de production uniquement lorsqu'un test met en évidence une anomalie réelle par rapport à un contrat approuvé.
- La traçabilité des tests avec les marqueurs `@pytest.mark.requirement(...)` appropriés.

### Exclus

- La réécriture des modules `kadi.kidas`, `kadi.io` et `kadi.processing`, qui relève de la Phase 3.
- La réécriture ou la migration des tests de `tests/test_kidas/`.
- La suppression anticipée de fichiers destinés à être remplacés en Phase 3.
- La modification des exemples et notebooks, réservée à la phase finale.
- Les tests d'intégration dépendant d'API externes comme substituts aux tests unitaires déterministes.
- Toute modification des décisions ouvertes `D6` et `D7`.

## 6. Travaux à réaliser

### 6.1 Compléter les tests des exceptions

**Fichier :** `tests/unit/test_errors.py`

Conserver les tests de hiérarchie et de garanties déjà présents.

Ajouter ou compléter les vérifications suivantes :

- vérifier le chaînage `raise ... from exc` à partir d'une opération qui produit effectivement l'exception, au lieu d'affecter manuellement `err.__cause__` ;
- vérifier que `SourceUnavailableError` conserve `source` et `status_code` lorsqu'ils sont fournis ;
- vérifier qu'une cause technique n'entraîne pas la présence de secrets dans `str(error)` ;
- vérifier les cas où `missing_count` est fourni explicitement, déduit des deux compteurs ou absent ;
- vérifier que `ValidationError` refuse un nom d'argument vide ou composé d'espaces et ne conserve pas la valeur brute fautive ;
- vérifier que `ConfigurationError` peut représenter une erreur de configuration sans `key` ni `extra`, ainsi qu'une dépendance optionnelle manquante avec ces attributs renseignés.

Ne pas ajouter des règles de validation qui ne figurent pas dans les contrats acceptés.

### 6.2 Compléter les tests de configuration

**Fichier :** `tests/unit/test_config_v2.py`

Les tests actuels couvrent déjà les valeurs par défaut, la priorité `overrides > env > config_file > defaults`, l'immuabilité et plusieurs valeurs d'environnement invalides.

Ajouter des tests pour :

- un chemin `config_file` explicitement fourni mais inexistant ;
- un fichier TOML dont la syntaxe est invalide ;
- un fichier TOML impossible à lire, simulé de manière déterministe si nécessaire ;
- des valeurs invalides fournies par `overrides` : nombre non fini, valeur négative, entier hors plage, niveau de journalisation inconnu, chaîne vide ou mauvais type ;
- les valeurs invalides de configuration directement pertinentes pour chaque champ, sans dupliquer inutilement les cas déjà couverts via l'environnement ;
- la présence de `key="config_file"` ou du nom du réglage concerné dans les erreurs attendues ;
- la conservation de la cause initiale (`__cause__`) pour les erreurs de lecture ou d'analyse TOML lorsqu'elle est prévue.

Les tests doivent distinguer trois situations :

1. aucune configuration externe fournie : les valeurs par défaut s'appliquent ;
2. une source de configuration explicitement demandée est absente ou illisible : une `ConfigurationError` est levée ;
3. une valeur fournie est invalide : une `ConfigurationError` identifie le réglage concerné.

### 6.3 Compléter les tests du cache

**Fichier :** `tests/unit/test_cache_v2.py`

Conserver les tests de TTL, de version de schéma, de provenance et de récupération après corruption.

Ajouter des tests ciblés pour :

- les namespaces, clés et versions de schéma vides ou composés d'espaces ;
- les TTL négatifs, nuls, non finis et booléens, selon les règles de validation effectivement définies ;
- les erreurs de connexion SQLite lors de l'initialisation ;
- les erreurs SQLite sur une opération de lecture ou d'écriture, avec des doubles ou monkeypatchs déterministes ;
- la classe d'exception attendue, les attributs de diagnostic et la conservation de la cause initiale ;
- la fermeture du cache et le comportement prévu lors d'une fermeture répétée, uniquement si ce comportement est défini par l'API actuelle.

Les tests d'erreurs de stockage ne doivent pas dépendre des permissions du système de fichiers réel : ces scénarios sont variables selon le système d'exploitation et l'utilisateur exécutant les tests. Utiliser de préférence un monkeypatch de `sqlite3.connect` ou un double contrôlé pour produire l'erreur.

Pour les cas de corruption, conserver la règle contractuelle : une entrée illisible est journalisée sans exposer son contenu sensible, supprimée si prévu et traitée comme un cache miss. Ne pas confondre la corruption d'une entrée avec l'indisponibilité de la base entière.

### 6.4 Compléter les tests HTTP : délais et validation des arguments

**Fichier :** `tests/unit/test_http.py`

Les tests actuels vérifient le timeout par défaut et le remplacement par appel. Ajouter une couverture paramétrée des valeurs invalides :

- `0` et une valeur négative ;
- `float("nan")` ;
- `float("inf")` et `float("-inf")` ;
- `True` et `False`.

Vérifier que chacune produit `ValidationError(argument="timeout_s")` avant tout appel au transport.

Vérifier aussi le comportement de la configuration `http_max_retries = 0` : une seule tentative et aucun délai de backoff.

Les tests doivent confirmer que le timeout effectif transmis au transport est exactement celui des paramètres de configuration, sauf surcharge explicite par appel.

### 6.5 Compléter les tests HTTP : retries et backoff

**Fichier :** `tests/unit/test_http.py`

Le transport simulé `_StubTransport` et le paramètre `sleep` injectable doivent être réutilisés. Aucun véritable appel HTTP ou `sleep` ne doit être effectué.

Couvrir les cas suivants :

- `requests.ConnectionError` sur GET, suivi d'une réponse valide ;
- les statuts retryables `429`, `500`, `502`, `503` et `504` ;
- le nombre maximal de tentatives, égal à `1 + http_max_retries` ;
- le non-retry des statuts non éligibles, par exemple `400`, `401` et `404` ;
- le non-retry automatique de POST, même sur un statut temporaire ;
- `Retry-After` numérique valide sur `429` et `503` ;
- `Retry-After` supérieur au plafond, borné à 60 secondes ;
- `Retry-After` négatif, non numérique ou non fini, qui doit retomber sur le backoff exponentiel défini ;
- la séquence de délais exponentiels, par exemple `1`, `2`, `4` secondes pour une base de `1` seconde.

Utiliser `pytest.mark.parametrize` pour couvrir la matrice des statuts sans recopier cinq tests presque identiques. Les assertions doivent porter sur le nombre d'appels, les délais demandés à `sleep` et l'exception finale.

### 6.6 Compléter les tests HTTP : réponses malformées

**Fichier :** `tests/unit/test_http.py`

Distinguer le contrôle du statut HTTP, la validation du `Content-Type` et le décodage du corps.

Ajouter les scénarios suivants :

- réponse `200` avec `Content-Type: application/json` et corps JSON syntaxiquement invalide ;
- réponse `200` avec des octets qui ne constituent pas du UTF-8 valide ;
- réponse `200` dont le `Content-Type` est absent alors qu'un type attendu est demandé ;
- réponse avec `application/jsonp` lorsqu'un `application/json` est attendu ; le cas est déjà partiellement couvert et doit être conservé ;
- vérification de `SourceUnavailableError`, de `source`, de `status_code` et de `__cause__` pour le décodage JSON invalide ;
- vérification que le message d'erreur ne contient ni identifiants intégrés à l'URL ni jetons transmis dans les paramètres de requête.

Vérifier séparément `HttpResponse.json()` et le comportement de `HttpClient.get(..., expected_content_type=...)` : une réponse avec un JSON malformé peut respecter le `Content-Type` tout en échouant au décodage.

### 6.7 Vérifier les types partagés

**Fichier :** `tests/unit/test_types.py`

Aucun élargissement de la suite n'est prévu par défaut. Conserver les tests actuels sur :

- la source de provenance non vide ;
- l'horodatage obligatoirement timezone-aware et sa normalisation UTC ;
- l'immuabilité des structures ;
- les bornes de `RainProbabilityResult` ;
- le contrat structurel `RainForecast`.

Ajouter un test uniquement si l'examen du code ou un échec révèle un invariant non couvert par `CORE-CONTRACTS.md`.

## 7. Ordre d'exécution recommandé

1. `test_errors.py` : consolider les garanties des exceptions et les causes.
2. `test_config_v2.py` : couvrir les sources absentes, illisibles et les `overrides` invalides.
3. `test_cache_v2.py` : couvrir les paramètres invalides et les erreurs SQLite simulées.
4. `test_http.py` : compléter les arguments de délai, les retries, `Retry-After` et les corps malformés.
5. `test_types.py` : vérifier que la suite existante reste suffisante.
6. Exécuter la suite ciblée puis la suite complète et contrôler la traçabilité des exigences.

Ne modifier le code de production qu'après avoir obtenu un test qui reproduit un défaut. Chaque correction doit être limitée au module concerné et accompagnée d'un test de non-régression.

## 8. Critères d'acceptation

L'étape est considérée comme terminée lorsque tous les critères applicables sont satisfaits :

- [x] Les exceptions respectent les contrats `CC-01` à `CC-04`, y compris leurs attributs structurés et les causes d'origine lorsque pertinentes.
- [x] Les fichiers de configuration explicitement demandés mais absents, illisibles ou malformés produisent une `ConfigurationError` explicite.
- [x] Les valeurs invalides issues de l'environnement, du TOML et des `overrides` sont rejetées de façon cohérente.
- [x] Le cache rejette les paramètres invalides et distingue les entrées corrompues d'une base SQLite indisponible.
- [x] Les erreurs SQLite sont converties dans la classe d'exception prévue et conservent leur cause lorsque le contrat le demande.
- [x] Les délais HTTP sont validés avant tout envoi et le timeout effectif est transmis au transport.
- [x] Les retries sont limités au nombre configuré, aux méthodes éligibles et aux statuts/erreurs prévus.
- [x] Le backoff exponentiel et le traitement de `Retry-After` respectent les plafonds contractuels.
- [x] Les réponses JSON malformées ou non décodables déclenchent une erreur explicite avec les attributs attendus.
- [x] Les messages et journaux ne divulguent aucune donnée sensible.
- [x] Les tests unitaires sont déterministes et n'effectuent ni appels réseau réels ni attentes temporelles réelles.
- [x] Tous les tests ciblés passent sous Python 3.12, 3.13 et 3.14 dans la CI.
- [x] La suite complète et les contrôles de qualité passent sans régression.

## 9. Commandes de vérification

Depuis la racine du dépôt, avec l'environnement `.kadi_venv` :

### Tests ciblés

```bash
. .kadi_venv/bin/activate

python -m pytest tests/unit/test_errors.py -q
python -m pytest tests/unit/test_config_v2.py -q
python -m pytest tests/unit/test_cache_v2.py -q
python -m pytest tests/unit/test_http.py -q
python -m pytest tests/unit/test_types.py -q
```

### Suite complète

```bash
python -m pytest -q
```

### Contrôles de qualité

```bash
uv lock --check
uv run --locked lint-imports
uv run --locked ruff check kadi/errors.py kadi/config.py kadi/cache.py kadi/_http.py kadi/_types.py tests/unit/test_errors.py tests/unit/test_config_v2.py tests/unit/test_cache_v2.py tests/unit/test_http.py tests/unit/test_types.py
uv run --locked ruff format --check kadi/errors.py kadi/config.py kadi/cache.py kadi/_http.py kadi/_types.py tests/unit/test_errors.py tests/unit/test_config_v2.py tests/unit/test_cache_v2.py tests/unit/test_http.py tests/unit/test_types.py
uv run --locked mypy kadi/errors.py kadi/config.py kadi/cache.py kadi/_http.py kadi/_types.py
```

Les tests de la matrice Python 3.12, 3.13 et 3.14 doivent être validés dans GitHub Actions. Les tests d'intégration marqués `integration` restent exécutés dans leur job dédié ; ils ne remplacent pas les tests unitaires déterministes de cette étape.

## 10. Gestion des écarts

Si un test met en évidence un comportement inattendu :

1. vérifier d'abord que le test exprime un contrat déjà accepté ;
2. isoler le cas avec un transport, une horloge ou un double déterministe ;
3. déterminer si l'écart provient du test, du contrat ou de l'implémentation ;
4. corriger uniquement le composant propriétaire du comportement ;
5. ajouter une assertion de non-régression ;
6. exécuter de nouveau les tests ciblés et la suite complète.

Si la correction nécessite de modifier un contrat accepté, arrêter cette partie du travail et produire une demande de changement documentée. Ne pas modifier les autres modules pour contourner le problème.

## 11. Livrables

- Tests complétés dans les fichiers `tests/unit/test_errors.py`, `tests/unit/test_config_v2.py`, `tests/unit/test_cache_v2.py` et `tests/unit/test_http.py` ;
- `tests/unit/test_types.py` conservé, sauf ajout motivé par un invariant manquant ;
- corrections ciblées du code de production uniquement si des défauts sont démontrés ;
- résultats des tests ciblés, de la suite complète et des contrôles de qualité ;
- rapport de clôture indiquant les tests ajoutés, les défauts éventuellement corrigés, les commandes exécutées et les résultats CI.

## 12. Rapport de clôture

| Élément | Résultat |
|---|---|
| Exceptions et chaînage des causes | Validé (`tests/unit/test_errors.py` : 14 passed ; chaînage réel depuis `CacheStore`, `HttpClient` et `kadi.config.load`, cas `missing_count` explicite/dérivé/absent, `ValidationError` et `ConfigurationError`) |
| Configuration absente / TOML invalide | Validé (`tests/unit/test_config_v2.py` : fichier absent, TOML malformé avec cause `TOMLDecodeError`, erreur de lecture `PermissionError`, section `kadi` non-table) |
| `overrides` invalides | Validé (`tests/unit/test_config_v2.py` : 43 passed, dont 24 cas paramétrés sur tous les champs avec vérification de `key`) |
| Erreurs SQLite et paramètres du cache | Validé (`tests/unit/test_cache_v2.py` : 21 passed ; `ttl_s` invalides, clés/namespaces/schémas/chemins vides, erreurs SQLite init/lecture/écriture avec `SourceUnavailableError` + `__cause__`, `close()` idempotent) |
| Timeout et validation des délais HTTP | Validé (`tests/unit/test_http.py` : `timeout_s` invalides rejetés avant tout appel transport, `http_max_retries=0`, timeout par défaut et surchargé) |
| Retries, statuts et backoff | Validé (`tests/unit/test_http.py` : `ConnectionError` sur `GET`, matrice `429`/`500`/`502`/`503`/`504` avec backoff `1.0`/`2.0`/`4.0` s et `1 + max_retries` tentatives, non-retry `400`/`401`/`404` et `POST`) |
| `Retry-After` | Validé (`tests/unit/test_http.py` : numérique valide sur `429`/`503`, plafond `60.0` s, repli exponentiel sur valeurs négatives, non numériques ou non finies) |
| Réponses JSON malformées / UTF-8 invalide | Validé (`tests/unit/test_http.py` : 49 passed ; `JSONDecodeError`, `UnicodeDecodeError`, `Content-Type` absent, `application/jsonp` rejeté) |
| Protection des secrets | Validé (aucune fuite de secrets `userinfo`, query params ou tokens de cause technique dans `str(error)` ou les journaux) |
| Tests unitaires ciblés | Réussi : 129 passed (`test_errors.py` : 14, `test_config_v2.py` : 43, `test_cache_v2.py` : 21, `test_http.py` : 49, `test_types.py` : 2) |
| Suite complète | Réussi : 710 passed, 4 deselected (`-m "not integration"`, exécutés séparément dans le job CI `integration`) |
| Ruff, mypy et import-linter | Réussis : `uv lock --check` (91 paquets), `ruff check` & `ruff format --check` (10 fichiers conformes), `mypy` (0 issue sur les 5 modules), `lint-imports` (4 kept, 0 broken) |
| CI Python 3.12 / 3.13 / 3.14 | Réussi sur la PR #327 (`6a26ab9`) : `Python 3.12`, `Python 3.13`, `Python 3.14`, `Tests d'intégration (réseau réel)`, `quality-gate`, `Ruff targeted (blocking)`, `Tests targeted (blocking)`, `Import contracts (blocking)`, `Gitleaks secret scan` et `CodeQL` tous verts (`Mypy targeted` sauté car aucun module de `kadi/` n'a été modifié) |
| Verdict | Clôturée (2026-12-20, branche `test/core-error-http-cache-validation`, PR #327) |

### Fichiers modifiés

- `tests/unit/test_errors.py`
- `tests/unit/test_config_v2.py`
- `tests/unit/test_cache_v2.py`
- `tests/unit/test_http.py`
- `docs/process/phase-2/06-plan-validation-erreurs-configurations-http-cache.md`

*(Aucun défaut n'a été relevé dans les modules de production du socle technique ; `tests/unit/test_types.py` a été vérifié et conservé sans modification.)*
