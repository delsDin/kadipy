# T6 — Plan d’implémentation de `kadi.io.api` et des fonctions génériques

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 |
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| Branche de travail proposée | `feat/io-api` |
| Phase | 3 — `kadi.io` et `kadi.processing` |
| Tâche | T6 — `kadi.io.api` et façade générique de `kadi.io` |
| Statut du document | Fusionné dans `refactor/v2.0.0` (PR #336, commit `44e9fb3` ; 16/16 check runs sur `48cf48e` ; correctif PR #337 `ce5ae50`) |
| Baseline de préparation | `061cfc34d9d4b07c8ba39bd1a96d30351f505f70` — commit de fusion de la PR #335 dans `refactor/v2.0.0`, le 24 décembre 2026 |
| Environnement de référence | `.kadi_venv` |
| Plan parent | `docs/process/phase-3/01-plan-implementation-io-processing.md` |
| Tâche précédente | T5 — `kadi.io.netcdf` (PR #335 fusionnée) |
| Références normatives principales | `io-contracts.md` §§1, 2, 3.5 et 3.6 ; `EXIGENCE.md` FR-IO-40 à FR-IO-43 et FR-IO-50 à FR-IO-52 ; ADR-0002, ADR-0004, ADR-0006 et ADR-0007 |

> **Règle de pilotage :** T6 termine la surface publique de `kadi.io` sans réintroduire les classes historiques `APISource` ou un transport HTTP propre au module. Le transport est injecté par un `Protocol` local conformément à ADR-0007. Les fonctions génériques délèguent aux lecteurs et writers déjà livrés ; elles ne réimplémentent pas leurs formats.

---

## 1. Objectif

Achever `kadi.io` en livrant deux ensembles complémentaires :

1. **`kadi.io.api`** : un lecteur et un writer HTTP/JSON fonctionnels, testables et indépendants du transport concret, avec injection obligatoire du client HTTP pour les opérations distantes ;
2. **les fonctions transverses de `kadi.io`** : `write`, `info` et `ping`, qui fournissent un point d’entrée cohérent pour les formats locaux et les API HTTPS.

À la fin de T6, la surface prévue par `io-contracts.md` §1.2 doit être implémentée et exportée :

- protocoles `HttpResponseLike` et `HttpRequester` ;
- fonctions `read_api` et `write_api` ;
- types publics `IOFormat` et `IOInfo` ;
- fonctions génériques `write`, `info` et `ping` ;
- synchronisation des exports progressifs de `kadi.io` et de la façade racine `kadi`.

T6 clôt le périmètre technique de `kadi.io`. Il ne clôt pas la Phase 3 : `kadi.processing` reste à implémenter dans les lots suivants. Le registre de migration pourra promouvoir `kadi.io` à `quality_validated` lorsque toutes les preuves de T6 seront acquises ; il ne devra pas le promouvoir à `integrated` uniquement parce que T6 est terminé.

## 2. Références normatives et techniques

### 2.1 Références obligatoires

1. `docs/specifications/contracts/io-contracts.md` : frontière architecturale (§1), types communs et erreurs (§2), API HTTPS (§3.5), dispatch générique (§3.6), politique d’exports progressifs (§1.2).
2. `docs/specifications/contracts/dataframe-contracts.md` : contrat des valeurs manquantes, types de données et conventions tabulaires applicables au payload JSON.
3. `docs/specifications/EXIGENCE.md` : `FR-IO-40` à `FR-IO-43`, `FR-IO-50` à `FR-IO-52`, ainsi que `CC-03`, `CC-07`, `CC-08`, `CC-09`, `CC-10`, `CC-11` et `CC-15`.
4. `docs/specifications/USE-CASE.md` : `UC-7` et les cas d’utilisation qui consomment `kadi.io` ; ne pas étendre T6 aux fournisseurs métier météo ou marché.
5. `docs/adr/ADR-0002-io-module-name.md` : nom et indépendance de `kadi.io`.
6. `docs/adr/ADR-0004-v1-api-compatibility-policy.md` : absence de shims et d’alias v1.x.
7. `docs/adr/ADR-0006-english-code-and-technical-docs.md` : anglais dans le code, les commentaires, les docstrings, les erreurs et la documentation technique du dépôt.
8. `docs/adr/ADR-0007-io-http-requester-protocol.md` : injection du transport HTTP par protocoles structurels locaux (G1, accepté).
9. `docs/specifications/CORE-CONTRACTS.md` et `kadi/_http.py` : contrat et comportement du client HTTPS interne déjà livré en Phase 2.
10. `docs/audit/phase-3/t0-audit-initial.md` et `docs/audit/phase-3/t1-decision-log.md` : caractérisation historique, frontière d’import et décision G1.
11. `docs/process/phase-3/04-plan-t2-kadi-io-csv.md`, `06-plan-t3-kadi-io-excel.md`, `07-plan-t4-kadi-io-json.md` et `08-plan-t5-kadi-io-netcdf.md` : conventions de migration, tests, CI et clôture.
12. `docs/audit/quality/module-migration-registry.json`, `module-migration-status.md`, `scripts/ci_detect_quality_scope.py`, `pyproject.toml` et les workflows CI : périmètre qualité réel à la baseline.
13. `kadi/kidas/sources/api_source.py`, `tests/test_kidas/test_issue_181.py` et les tests historiques API de `tests/test_kidas/` : matériau de caractérisation, jamais contrat v2.

### 2.2 Baseline d’entrée vérifiée

La PR #335 a été fusionnée dans `refactor/v2.0.0`. Le commit de fusion vérifié est `061cfc34d9d4b07c8ba39bd1a96d30351f505f70` ; le commit final de la branche de travail T5 était `8d7162ff62a72546894bb918db9feef4f6880dc6`.

À la baseline de préparation :

- `kadi/io/csv.py`, `excel.py`, `json.py` et `netcdf.py` sont présents et livrés ;
- `kadi/io/api.py` n’existe pas encore ;
- `kadi.io.__init__` expose les fonctions CSV, Excel, JSON et NetCDF, mais pas encore `HttpRequester`, `HttpResponseLike`, `IOFormat`, `IOInfo`, `read_api`, `write_api`, `write`, `info` ou `ping` ;
- `kadi/__init__.py` réexporte paresseusement les fonctions I/O déjà livrées, mais pas les cinq fonctions de T6 ;
- les exports historiques `*Source` ne font pas partie de `kadi.io` et ne doivent pas y revenir ;
- `kadi.io` est enregistré `in_progress` et ses contrôles Ruff / Mypy strict sont déjà bloquants ;
- `kadi.io` doit continuer à dépendre uniquement de `kadi.errors` parmi les modules internes KadiPy ;
- l’import-linter de `pyproject.toml` interdit déjà à `kadi.io` d’importer `kadi._http`, `kadi.config`, `kadi.cache`, `kadi._types`, `kadi.kidas`, `kadi._sources`, `kadi.weather` et `kadi.market` ;
- `pyproject.toml` et `uv.lock` ne nécessitent aucune nouvelle dépendance pour T6 : le transport `requests` et `kadi._http` existent déjà dans le socle.

La matrice CI de la PR #335 a vérifié les suites bloquantes sur Python 3.12, 3.13 et 3.14 (`844 passed, 1 skipped, 4 deselected` par version) et le lot `.xls` (`33 passed`). Cette information est une référence d’entrée, pas un résultat de T6. Les commandes de baseline doivent être relancées sur le commit réellement utilisé pour créer la branche T6.

### 2.3 État précis des fichiers à la baseline

| Élément | État constaté | Conséquence T6 |
|---|---|---|
| `kadi/io/api.py` | Absent | À créer ; aucun placeholder ne doit être exporté avant implémentation complète. |
| `kadi/io/__init__.py` | Réexporte CSV, Excel, JSON, NetCDF | Ajouter les types et fonctions génériques prévus, sans y déplacer les implémentations des lecteurs existants. |
| `kadi/__init__.py` | Façade PEP 562 avec exports I/O progressifs | Ajouter les fonctions publiques T6 dans `_LAZY_EXPORTS` et `__all__`, sans importer `kadi.io` au chargement du paquet. |
| `kadi/_http.py` | Client HTTPS complet avec `get`, `post`, timeout, retries GET, redirections et masquage | Le réutiliser uniquement par injection depuis l’appelant ; aucun import de ce module dans `kadi.io`. |
| `kadi/config.py` | `Settings` immuable et `load()` explicite | Reste du ressort de l’appelant qui construit le client ; `kadi.io` ne charge aucune configuration. |
| `kadi/kidas/sources/api_source.py` | Classe historique `APISource` basée directement sur `requests` | Caractériser les comportements utiles, mais ne pas conserver classe, alias, état, retries ou transport propre. |
| `tests/test_root_api.py` | Vérifie la surface progressive CSV / Excel / JSON / NetCDF | Actualiser les assertions pour la surface publique finale T6 et les fonctions de dispatch. |
| `docs/audit/quality/module-migration-registry.json` | `kadi.io` `in_progress`, tests unit / property / security listés | Ajouter les nouvelles suites de tests ; ne promouvoir le statut qu’après validation de tout le lot. |

### 2.4 Décision d’architecture G1 déjà acquise

G1 n’est plus une question ouverte : ADR-0007 est au statut `Accepted` depuis le 20 décembre 2026. T6 doit appliquer l’Option A sans rouvrir le choix du transport :

- définir `HttpResponseLike` et `HttpRequester` localement dans `kadi.io.api` ;
- accepter `kadi._http.HttpClient` par compatibilité structurelle ;
- exiger `client=` dans `read_api` et `write_api` ;
- exiger également un client lorsqu’un `ping` distant HTTPS est demandé ;
- ne jamais instancier `HttpClient`, appeler `kadi.config.load()` ou importer `kadi._http` depuis `kadi.io`.

Le consommateur construit explicitement son client, par exemple avec `HttpClient(settings)`, puis le transmet à `kadi.io`. La responsabilité de configuration et du cycle de vie du client reste hors de `kadi.io`.

---

## 3. Caractérisation historique et disposition v2

### 3.1 `APISource`

L’implémentation historique `kadi/kidas/sources/api_source.py` :

- expose une classe stateful `APISource(url, token=None, rate_limit=5.0)` héritant de `Source` ;
- importe `requests` au niveau du module et appelle directement `requests.get`, `requests.post` et `requests.head` ;
- construit des en-têtes `Authorization: Bearer ...` et `Content-Type: application/json` ;
- implémente un throttling d’instance, des retries et un backoff dans la classe ;
- accepte les listes JSON et les objets contenant `data`, `results`, `items`, `records` ou `features`, dans cet ordre ;
- utilise `pandas.json_normalize` pour construire le `DataFrame` ;
- envoie les données avec `data.to_dict(orient="records")` en POST ;
- expose un `info()` d’instance et un `ping()` basé sur HEAD ;
- journalise des URL et conserve un état de dernière requête ;
- fournit l’ancien alias `APIDataSource` via `__getattr__`.

Cette implémentation contient des comportements utiles à caractériser, mais elle ne doit pas être transplantée telle quelle : elle contourne `kadi._http`, duplique son transport et ses politiques, expose un objet à état et conserve les anciennes exceptions.

### 3.2 Décisions de conservation / remplacement

| Comportement historique | Décision T6 |
|---|---|
| Lecture GET d’une réponse JSON en DataFrame | À conserver dans une fonction pure `read_api`. |
| Priorité des clés `data`, `results`, `items`, `records`, `features` | À formaliser et conserver dans cet ordre exact. |
| Aplatissement des objets JSON imbriqués | À conserver sous contrôle du paramètre `flatten`. |
| Envoi POST d’une liste de lignes | À conserver comme payload JSON `records`, après définition stricte des valeurs sérialisables. |
| Token Bearer | À conserver exclusivement dans l’en-tête `Authorization`. |
| HTTPS, timeout, retries GET, backoff, redirections et redaction | À déléguer à `kadi._http.HttpClient` par le `Protocol` ; aucune duplication. |
| Throttling propre à `APISource` | À abandonner ; la limitation éventuelle appartient au client configuré et à son instance. |
| `Source` parent, exceptions v1, cache et horodatage d’instance | À abandonner selon ADR-0002 et ADR-0004. |
| `ping()` basé sur HEAD | À remplacer par GET via `HttpRequester`, car le `Protocol` accepté ne définit que `get` et `post`. |
| `info()` d’instance API | À abandonner ; `info(path)` est un inspecteur de fichiers locaux, pas une introspection d’objet API. |
| `APIDataSource`, `APISource` dans `kadi.io` | À ne pas exposer ; aucun shim ni alias v1.x. |

---

## 4. Contrat public à livrer

Les signatures ci-dessous sont celles de `io-contracts.md` §§3.5 et 3.6. Toute clarification normative nécessaire à leur implémentation doit être inscrite dans le contrat avant le code de production.

### 4.1 Protocoles HTTP et API distante

```python
from collections.abc import Mapping
from typing import Protocol


class HttpResponseLike(Protocol):
    @property
    def status_code(self) -> int: ...

    @property
    def url(self) -> str: ...

    @property
    def headers(self) -> Mapping[str, str]: ...

    @property
    def content_type(self) -> str | None: ...

    def json(self) -> object: ...


class HttpRequester(Protocol):
    def get(
        self,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = None,
    ) -> HttpResponseLike: ...

    def post(
        self,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        json_body: object = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = None,
    ) -> HttpResponseLike: ...


def read_api(
    url: str,
    *,
    client: HttpRequester,
    params: Mapping[str, str] | None = None,
    token: str | None = None,
    timeout_s: float | None = None,
    flatten: bool = True,
) -> pd.DataFrame: ...


def write_api(
    data: pd.DataFrame,
    url: str,
    *,
    client: HttpRequester,
    token: str | None = None,
    timeout_s: float | None = None,
) -> bool: ...
```

### 4.2 Fonctions génériques et types communs

```python
from dataclasses import dataclass
from typing import Literal

IOFormat = Literal["csv", "excel", "json", "netcdf", "api"]


@dataclass(frozen=True, slots=True)
class IOInfo:
    format: IOFormat
    path: str
    size_bytes: int | None
    n_rows: int | None
    n_cols: int | None
    columns: tuple[str, ...] | None = None
    sheets: tuple[str, ...] | None = None
    encoding: str | None = None


def write(
    data: pd.DataFrame,
    target: PathInput,
    *,
    format: IOFormat | None = None,
    index: bool = False,
    client: HttpRequester | None = None,
    token: str | None = None,
    timeout_s: float | None = None,
) -> Path | bool: ...


def info(
    path: PathInput,
    *,
    sheet: str | int = 0,
) -> IOInfo: ...


def ping(
    source: PathInput,
    *,
    client: HttpRequester | None = None,
    token: str | None = None,
    timeout_s: float | None = None,
) -> bool: ...
```

### 4.3 Clarifications normatives à inscrire avant l’implémentation

Le texte actuel de §3.5 et §3.6 fixe les signatures et quelques règles, mais ne couvre pas toutes les décisions nécessaires à des implémentations et tests non ambigus. La sous-tâche T6.1 doit compléter `io-contracts.md`. Les choix ci-dessous sont les propositions de travail ; ils ne doivent pas être présentés comme des règles déjà ratifiées avant leur inscription dans le contrat.

| Sujet | Proposition à ratifier |
|---|---|
| Compatibilité statique de `HttpRequester.post` | Le `Protocol` d’ADR-0007 déclare `json_body: object`, alors que `kadi._http.HttpClient.post` accepte le type plus restreint `JsonValue`. Cette différence peut empêcher la compatibilité structurelle stricte. Définir un alias récursif JSON local à `kadi.io.api` (même domaine de valeurs que `kadi._http.JsonValue`) et l’utiliser dans le `Protocol`, puis synchroniser ADR-0007 et `io-contracts.md`. Ne pas importer `kadi._http.JsonValue`. La preuve finale est `mypy --strict` avec `HttpClient` passé comme `HttpRequester`. |
| Validation URL | Une URL vide ou mal formée → `ValidationError(argument="url")`. Une URL non HTTPS ou sans hôte → `ConfigurationError(key="url")`. L’URL ne doit jamais être normalisée de façon à perdre son chemin ou ses paramètres. |
| `params` | Exiger un `Mapping[str, str]` (clés et valeurs chaînes) ; ne pas modifier la structure fournie ; laisser le transport gérer l’encodage de la query string. Aucun token n’est accepté dans `params` par effet implicite. |
| `timeout_s` | `None` délègue la valeur par défaut au client ; sinon, exiger un nombre réel fini strictement positif et rejeter `bool`, zéro, valeur négative, `NaN` ou infini avec `ValidationError(argument="timeout_s")`. |
| Réponse GET | Exiger un statut `2xx`. Le client reçoit `expected_content_type="application/json"`. Accepter `application/json` et les médias `application/*+json` ; un type absent ou non JSON produit `SourceUnavailableError` en mentionnant le `Content-Type` reçu, sans exposer l’URL complète ni de secret. |
| JSON reçu | Une liste de dictionnaires est une collection d’enregistrements. Pour un objet, sélectionner la première clé présente parmi `data`, `results`, `items`, `records`, `features`. Si aucune clé n’est présente, traiter l’objet entier comme un seul enregistrement. Un conteneur qui contient un dictionnaire représente un enregistrement ; une liste doit contenir uniquement des objets. Une racine scalaire, une liste contenant des scalaires ou une structure non tabulaire → `DataError`. Une liste vide produit un DataFrame vide. |
| Priorité des conteneurs | Si plusieurs clés conteneur sont présentes, appliquer strictement l’ordre `data` → `results` → `items` → `records` → `features`; ne pas fusionner les conteneurs et ne pas choisir une clé en fonction de sa taille. |
| `flatten` | Valider un booléen strict. `True` aplatit récursivement les dictionnaires imbriqués avec `.` comme séparateur, sans exploser les listes ; `False` conserve les objets imbriqués comme valeurs de cellules. Les collisions de noms après aplatissement → `DataError`, jamais d’écrasement silencieux. |
| Erreur de lecture | Erreur réseau, statut HTTP non `2xx`, corps non JSON ou `Content-Type` incompatible → `SourceUnavailableError`. JSON valide mais structure non tabulaire → `DataError`. Ne jamais exposer le token, les en-têtes sensibles ou l’URL complète dans le message d’erreur ou les logs. |
| Payload POST | Sérialiser le DataFrame comme tableau JSON `records`, sans index. `None`, `NaN`, `pd.NA` et `NaT` deviennent `null`; les valeurs JSON natives, scalaires NumPy compatibles et dates/datetimes documentées sont normalisées explicitement ; les flottants non finis, colonnes dupliquées ou objets Python arbitraires non sérialisables → `DataError`. Ne jamais envoyer de représentation texte implicite d’un objet inconnu. |
| Réponse POST | `write_api` retourne `True` pour un statut `2xx`. Un statut hors `2xx` ou un échec réseau produit `SourceUnavailableError`. Aucun contenu de DataFrame n’est journalisé. Le writer ne prétend pas que le serveur a persisté les données au-delà de la réponse HTTP réussie. |
| Token | `None` signifie absence d’authentification. Un token fourni doit être une chaîne non blanche ; sinon `ValidationError(argument="token")`. Le token est transmis uniquement dans `headers={"Authorization": "Bearer …"}` ; jamais dans URL, params, payload, logs ou exceptions. |
| `write` — format | `format` doit être `None` ou l’une des valeurs `csv`, `excel`, `json`, `netcdf`, `api`. Si `None`, déduire le format des suffixes documentés. Un format explicite en contradiction avec un suffixe connu → `ValidationError(argument="format")`. Une cible sans format identifiable et sans `format` explicite → `ValidationError(argument="target")`. |
| `write` — `.xls` | `.xls` est reconnu comme un format Excel en lecture, mais `write_excel` ne prend en charge que `.xlsx`. Le dispatch ne doit pas laisser croire qu’une écriture `.xls` est disponible ; documenter l’erreur exacte et la préserver au travers de `write`. |
| `write` — `index` | `index` est strictement booléen et ne s’applique qu’aux writers CSV et Excel. Pour JSON, NetCDF et API, `index=True` doit être rejeté (`ValidationError(argument="index")`) plutôt qu’ignoré silencieusement ; `False` conserve les valeurs par défaut propres à chaque writer. |
| `write` — paramètres API | `format="api"` exige une URL HTTPS et `client`. `token` et `timeout_s` ne sont utilisés que pour l’API ; les fournir pour une cible locale doit produire une validation explicite au lieu d’être ignoré. `client=None` pour API → `ValidationError(argument="client")`. |
| `info` — périmètre | `info` inspecte les fichiers locaux uniquement. `IOFormat` contient `api` parce que `write` peut écrire vers une API ; `info` ne doit pas effectuer de requête distante et rejette une URL avec `ValidationError(argument="path")`. |
| `IOInfo.path` | Retourner le chemin absolu résolu (`str(Path(path).resolve())`) ; ne jamais y inclure de secret ni de token. `size_bytes` est la taille du fichier lue par `stat`. |
| `info` — CSV | Détecter l’encodage et le séparateur selon les règles CSV déjà ratifiées ; retourner les colonnes, le nombre de colonnes et le nombre d’enregistrements de données sans matérialiser le DataFrame complet. Compter les enregistrements CSV logiques (respect des champs cités multilignes), pas simplement les lignes physiques. `encoding` contient l’encodage effectivement choisi. |
| `info` — Excel | `format="excel"`, `sheets` contient les noms de feuilles dans l’ordre du classeur ; `sheet` sélectionne la feuille dont les `columns`, `n_rows` et `n_cols` sont décrits. `.xls` requiert `xlrd` et respecte `ConfigurationError(key="xlrd", extra="xls")`. |
| `info` — JSON | Parser le fichier avec les règles de `read_json` ; `columns`, `n_rows` et `n_cols` décrivent le DataFrame obtenu selon le flattening par défaut. `encoding="utf-8"`. |
| `info` — NetCDF | Lire les métadonnées sans matérialiser toutes les variables en mémoire ; `columns` contient les coordonnées/dimensions matérialisées puis les variables de données, `n_rows` représente le nombre de lignes tabulaires selon le produit des dimensions, et `n_cols` la longueur de `columns`. Les dépendances NetCDF restent paresseuses et leur absence produit les `ConfigurationError` déjà prévues par ADR-0009. |
| `info` — `sheet` | Le paramètre n’est pertinent que pour Excel. Il est validé dans tous les cas ; une valeur non par défaut pour un autre format produit `ValidationError(argument="sheet")` plutôt qu’un paramètre ignoré. |
| `ping` — fichier local | Pour un fichier local, retourner `True` s’il s’agit d’un fichier lisible et `False` si le chemin est absent, est un dossier ou n’est pas lisible. N’avaler aucune erreur pour les autres fonctions I/O ; cette sémantique non levante est spécifique à `ping`. |
| `ping` — HTTP | Pour HTTPS, exiger `client`, appeler `client.get` sans `expected_content_type` (le ping n’inspecte pas le corps), retourner `True` sur `2xx` et `False` sur `SourceUnavailableError`. Pour tout schéma URL non HTTPS, notamment `http://`, retourner `False` sans appel réseau. Le token suit la même règle d’en-tête que `read_api`. |
| `IOInfo` | Dataclass `frozen=True`, `slots=True`; `format`, `path`, `size_bytes`, `n_rows`, `n_cols`, `columns`, `sheets`, `encoding` ont exactement les types du contrat. Les champs non pertinents valent `None`. |

**Point de contrôle :** toute divergence par rapport à ces propositions doit être explicitement arbitrée dans `io-contracts.md` avant d’être codée. Le code de `kadi._http` ne devient pas une spécification implicite pour `kadi.io` : seule l’interface du `Protocol` et les règles approuvées sont visibles de ce dernier.

---

## 5. Architecture cible et frontières d’import

### 5.1 Dépendances autorisées

```text
                         utilisateur / application
                                    |
                      Settings + HttpClient construits
                                    |
                                    v
kadi._http.HttpClient  -------->  HttpRequester (Protocol local)
                                         ^
                                         |
                            kadi.io.api.read_api / write_api
                                         |
                                         v
                              kadi.errors (erreurs)

kadi.io.__init__ : write / info / ping / IOInfo / IOFormat
       |                |                  |
       v                v                  v
   io.csv           io.excel            io.json / io.netcdf / io.api
```

Le diagramme représente une compatibilité structurelle, pas une dépendance d’import de `kadi.io` vers `kadi._http`.

### 5.2 Règles non négociables

- `kadi.io.api` importe uniquement la bibliothèque standard, les bibliothèques tierces explicitement nécessaires (notamment `pandas`) et `kadi.errors` parmi les modules internes.
- Aucun `import requests`, `from kadi._http import ...`, `from kadi.config import ...` ou import de `kadi._types` dans `kadi.io`.
- Ne pas instancier de `HttpClient` et ne pas charger de `Settings` dans `kadi.io`.
- Le transport concret reste substituable par un double conforme au `Protocol`.
- Aucun accès réseau, lecture d’environnement ou accès disque à l’import de `kadi.io` ou `kadi.io.api` (`CC-07`).
- Ne pas journaliser le corps des réponses, les DataFrames, le token, les headers d’authentification ni les URLs complètes potentiellement porteuses de secrets (`CC-15`).
- Ne pas dupliquer les politiques HTTPS, retries, redirections, cookies, backoff, rate limiting ou redaction déjà centralisées dans `kadi._http`.
- Tous les noms publics, docstrings, commentaires, messages d’erreur et noms de variables de code restent en anglais (`ADR-0006`).

### 5.3 Conformité de `HttpClient`

ADR-0007 exige que `kadi._http.HttpClient` satisfasse `HttpRequester` structurellement. Cette exigence doit être démontrée par :

1. un contrôle `mypy --strict` où une instance de `HttpClient` est utilisée comme `HttpRequester` sans cast ni `Any` ;
2. un test d’intégration déterministe qui construit `HttpClient` avec un faux `HttpTransport`, puis l’utilise réellement avec `read_api` et/ou `write_api` ;
3. l’absence totale d’import de `kadi._http` depuis le code de production `kadi.io`.

Ne pas ajouter `@runtime_checkable` uniquement pour faire un `isinstance` : le contrat est structurel et la preuve utile est l’acceptation statique ainsi que l’échange réel entre les deux composants.

---

## 6. Structure cible des fichiers

```text
kadi/
├── io/
│   ├── __init__.py       # IOFormat, IOInfo, write, info, ping et exports publics
│   ├── api.py            # HttpResponseLike, HttpRequester, read_api, write_api
│   ├── csv.py            # inchangé sauf correction contractuelle démontrée
│   ├── excel.py          # inchangé sauf correction contractuelle démontrée
│   ├── json.py           # inchangé sauf réutilisation publique nécessaire
│   └── netcdf.py         # inchangé sauf correction contractuelle démontrée
│
├── __init__.py           # nouveaux exports racine paresseux
│
 tests/
 ├── unit/
 │   └── io/
 │       ├── test_api.py
 │       ├── test_api_client_conformance.py
 │       └── test_dispatch.py
 ├── property/
 │   └── io/
 │       ├── test_api_properties.py
 │       └── test_dispatch_properties.py
 ├── security/
 │   └── io/
 │       ├── test_api_security.py
 │       └── test_dispatch_security.py
 └── test_root_api.py     # assertions de façade mises à jour

docs/
├── migration.md          # à créer : migration de APISource vers le client injecté
├── specifications/
│   └── contracts/io-contracts.md
├── adr/
│   └── ADR-0007-io-http-requester-protocol.md  # synchronisation du type JSON si nécessaire
├── audit/quality/
│   ├── module-migration-registry.json
│   └── module-migration-status.md
└── process/phase-3/
    └── 09-plan-t6-kadi-io-api.md
```

Cette structure est une cible : adapter les noms exacts aux conventions présentes, mais conserver la séparation entre tests unitaires, propriétés et sécurité. Ne pas créer de répertoires vides ni déplacer les anciens tests `tests/test_kidas/` uniquement pour les faire passer dans les suites v2.

---

## 7. Déroulement détaillé des sous-tâches

### T6.0 — Initialisation et vérification de la baseline

1. Vérifier que `refactor/v2.0.0` pointe toujours sur `061cfc34d9d4b07c8ba39bd1a96d30351f505f70` ou relever explicitement le nouveau SHA si la branche a avancé.
2. Créer `feat/io-api` depuis la tête réelle de `refactor/v2.0.0`, après vérification que l’arbre de travail local est propre.
3. Vérifier que la PR #335 est bien fusionnée et que `kadi/io/netcdf.py`, ses tests et sa fiche de clôture sont présents dans la branche cible.
4. Relever l’environnement `.kadi_venv`, versions Python et dépendances, puis lancer la suite de baseline requise.
5. Vérifier l’absence de `kadi/io/api.py` et l’état des exports afin de distinguer clairement les modifications T6 des livraisons T2 à T5.
6. Capturer les résultats de `ruff`, `mypy`, `lint-imports`, tests ciblés, tests complets et CI de base.

**Sortie :** branche T6 créée depuis une baseline traçable et état initial reproductible.

### T6.1 — Compléter et ratifier le contrat API / dispatch

Avant le code de production :

1. compléter `io-contracts.md` §3.5 sur la forme exacte des réponses JSON, les règles de `flatten`, la validation, les statuts HTTP, la sérialisation POST et les exceptions ;
2. compléter §3.6 sur la dispatch des formats, l’usage de `index`, les cas `.xls`, les champs `IOInfo` par format et les règles de `ping` ;
3. résoudre la différence `json_body: object` (ADR-0007) / `json_body: JsonValue` (`kadi._http.HttpClient.post`) par un alias JSON local compatible, sans importer le transport interne ;
4. synchroniser ADR-0007 si son exemple de signature est modifié ; conserver son statut `Accepted` et l’Option A ;
5. vérifier que les signatures restent strictement identiques à celles de `io-contracts.md` après les clarifications ;
6. associer chaque exigence à au moins un test identifié avant l’implémentation.

**Sortie :** contrat suffisamment précis pour implémenter sans dépendre des comportements implicites de pandas, requests ou du client HTTP.

### T6.2 — Implémenter `kadi.io.api`

Créer `kadi/io/api.py` avec les responsabilités suivantes :

1. définir le type JSON récursif local si la correction de variance le requiert ;
2. définir `HttpResponseLike` et `HttpRequester` à l’identique du contrat ratifié ;
3. valider les arguments publics avant le premier appel HTTP ;
4. valider l’URL HTTPS indépendamment du client injecté, puisque le `Protocol` peut être implémenté par un double et que `kadi.io` ne doit pas compter sur une validation cachée du client ;
5. construire les headers d’authentification uniquement lorsque `token` est fourni ;
6. implémenter `read_api` : appel `GET`, `expected_content_type="application/json"`, contrôle de la réponse, extraction des enregistrements, aplatissage demandé, `RangeIndex` frais ;
7. implémenter `write_api` : validation du DataFrame, préparation du payload `records`, appel `POST`, interprétation du statut et retour booléen ;
8. traduire les erreurs selon `kadi.errors` sans exposer les secrets ;
9. conserver les objets d’entrée inchangés et ne pas maintenir d’état entre les appels.

**Sortie :** `read_api` et `write_api` fonctionnels avec un simple faux client conforme au `Protocol`, sans import du transport interne.

### T6.3 — Prouver la conformité `HttpClient` / `HttpRequester`

1. ajouter une vérification de typage strict où `kadi._http.HttpClient` est accepté comme `HttpRequester` ;
2. créer un faux `HttpTransport` utilisant `kadi._http.HttpResponse` pour contrôler le contenu, le statut et les headers sans réseau réel ;
3. instancier `HttpClient` avec des `Settings` explicites et le transport simulé ;
4. appeler `read_api` et/ou `write_api` avec cette instance réelle de `HttpClient` ;
5. vérifier que le timeout, les headers et `expected_content_type` traversent bien l’interface ;
6. vérifier que les échecs normalisés par `kadi._http` sont traduits ou propagés conformément au contrat `kadi.io` ;
7. s’assurer que ce test ne dépend d’aucun endpoint externe et ne nécessite aucun secret.

**Sortie :** preuve statique et comportementale de la compatibilité structurelle prescrite par ADR-0007.

### T6.4 — Implémenter les types communs et le dispatch `write`

Dans `kadi/io/__init__.py`, définir ou exposer `IOFormat` et `IOInfo`, puis implémenter `write` comme une fonction de délégation :

1. valider `data`, `target`, `format`, `index` et les paramètres propres à l’API avant toute écriture ou requête ;
2. déterminer le format par les suffixes autorisés quand `format is None` ;
3. traiter `format="api"` uniquement avec URL HTTPS et client injecté ;
4. refuser les contradictions entre un format explicite et une extension connue ;
5. déléguer sans réimplémenter la sérialisation aux writers déjà livrés : `write_csv`, `write_excel`, `write_json`, `write_netcdf`, ou `write_api` ;
6. transmettre `index` seulement aux formats CSV / Excel ; appliquer la politique ratifiée pour `index=True` sur les autres formats ;
7. préserver les erreurs publiques du writer appelé, sans les remplacer par une erreur générique ;
8. retourner exactement le type de résultat du writer cible (`Path` local ou booléen API).

**Sortie :** un dispatch déterministe, testable et sans duplication de logique de format.

### T6.5 — Implémenter `info` et `IOInfo`

`IOInfo` doit être une dataclass immuable (`frozen=True`, `slots=True`) conforme à §2.1 du contrat. `info` doit :

1. valider le chemin, son existence, son type et son extension ;
2. obtenir la taille par `stat` sans charger le fichier intégralement ;
3. reconnaître CSV, Excel, JSON et NetCDF ;
4. renseigner `format`, le chemin résolu, `size_bytes`, `n_rows`, `n_cols`, `columns`, `sheets` et `encoding` selon les règles ratifiées ;
5. utiliser une lecture CSV en flux, mémoire bornée, avec les règles de détection CSV existantes ;
6. lire les métadonnées Excel de la feuille demandée et, si possible, éviter de matérialiser le classeur entier ;
7. appliquer les mêmes règles de structure que `read_json` pour les métadonnées JSON ;
8. inspecter les dimensions, coordonnées et variables NetCDF sans charger tous les tableaux de données ;
9. respecter les imports optionnels paresseux (`xlrd`, `xarray`, `netCDF4`) et les erreurs de configuration déjà contractuelles ;
10. ne jamais effectuer de requête API : une URL distante n’est pas une source valide pour `info`.

**Sortie :** métadonnées locales cohérentes par format, avec un traitement CSV explicitement économe en mémoire.

### T6.6 — Implémenter `ping`

`ping` doit distinguer deux familles de sources :

- **Chemin local :** tester l’existence et la lisibilité réelle d’un fichier ; retourner `False` pour chemin absent, dossier ou fichier illisible, sans lever d’exception dans ces cas.
- **URL :** reconnaître les URL HTTPS, exiger le client, appeler `GET` via `HttpRequester`, et renvoyer `True` pour un statut `2xx` ; une `SourceUnavailableError` donne `False`. Les URL non HTTPS, dont `http://`, donnent `False` sans aucun appel réseau.

Autres contraintes :

1. ne pas utiliser HEAD, car le `Protocol` n’expose que GET et POST ;
2. ne pas valider un `Content-Type` particulier pendant le ping ;
3. valider et transmettre le token uniquement en header ;
4. transmettre `timeout_s` au client ;
5. ne pas attraper les erreurs de programmation ou les erreurs de validation d’arguments de manière globale ;
6. ne pas journaliser d’URL complète ou de secret.

**Sortie :** diagnostic local / HTTPS non levant pour les sources indisponibles, conforme à FR-IO-52.

### T6.7 — Finaliser les exports `kadi.io` et `kadi`

1. Ajouter dans `kadi.io.__init__` les exports des protocoles, types, fonctions API et fonctions génériques réellement implémentés.
2. Synchroniser `kadi.io.__all__` avec la liste finale exacte prévue par `io-contracts.md` §1.2 :

```python
__all__ = [
    "HttpRequester",
    "HttpResponseLike",
    "IOFormat",
    "IOInfo",
    "JsonOrient",
    "info",
    "list_sheets",
    "ping",
    "read_api",
    "read_csv",
    "read_excel",
    "read_json",
    "read_netcdf",
    "write",
    "write_api",
    "write_csv",
    "write_excel",
    "write_json",
    "write_netcdf",
]
```

3. Ajouter `read_api`, `write_api`, `write`, `info` et `ping` dans `_LAZY_EXPORTS` et `__all__` de `kadi/__init__.py` conformément à la politique de façade racine.
4. Ne pas réexporter `HttpRequester`, `HttpResponseLike`, `IOFormat` ou `IOInfo` dans `kadi.__all__` sauf modification explicitement ratifiée de la politique publique ; le contrat actuel les rend publics via `kadi.io`.
5. Maintenir la résolution paresseuse PEP 562 ; `import kadi` ne doit pas importer le transport, effectuer une requête ou charger une configuration.
6. Mettre à jour `tests/test_root_api.py` : surface exacte de `kadi.io.__all__`, identité des fonctions racine, et absence des anciens alias I/O.

**Sortie :** façade `kadi.io` complète et façade racine synchronisée, sans placeholder.

### T6.8 — Tests fonctionnels, propriétés et sécurité

Créer les tests v2 ci-dessous en fonction des comportements effectivement livrés. Tous les tests pertinents portent un marqueur `@pytest.mark.requirement("FR-…")` ou `@pytest.mark.requirement("CC-…")`.

#### Tests unitaires `tests/unit/io/`

`test_api.py` :
- validation des URL vides, HTTP, HTTPS mal formées et des paramètres invalides ;
- injection d’un faux client et vérification des arguments transmis à `get` / `post` ;
- token dans le seul header `Authorization`, y compris absence du token dans URL et params ;
- timeout `None`, valide et invalide ;
- réponses JSON sous forme de liste, objet simple et objet à clé conteneur ;
- ordre de priorité déterministe des cinq clés conteneur ;
- `flatten=True` / `False`, objets imbriqués, listes imbriquées et collisions ;
- racines scalaires, valeurs de conteneur non tabulaires et JSON invalide ;
- `Content-Type` absent, incorrect, `application/json` et média `+json` ;
- statut non `2xx`, erreur réseau et exceptions du `client` ;
- POST des lignes `records`, DataFrame vide, valeurs manquantes, dates, types JSON pris en charge et objets non sérialisables ;
- réussite `2xx` et échecs POST ;
- absence de mutation du DataFrame transmis.

`test_api_client_conformance.py` :
- conformité de typage de `HttpClient` avec le `Protocol` local ;
- échange `read_api` / `write_api` avec un `HttpClient` réel configuré sur un `HttpTransport` en mémoire ;
- aucune connexion réseau externe.

`test_dispatch.py` :
- dispatch par chaque extension prise en charge ;
- dispatch par `format` explicite, extension inconnue, extension absente et conflit format / extension ;
- comportement `.xls` en écriture ;
- délégation des paramètres et propagation du résultat (`Path` ou booléen) ;
- validation `index` et des paramètres API selon le format ;
- `info` par format, champs optionnels, chemin résolu et taille ;
- `info` CSV sur grand fichier, avec comptage logique et mémoire bornée ;
- `info` Excel sur feuille par nom et par index, noms de feuilles et extra `.xls` ;
- `info` JSON et NetCDF, erreurs de fichiers absents ou corrompus ;
- `ping` sur fichier lisible, fichier absent, dossier, fichier illisible, HTTPS joignable et HTTPS indisponible ;
- `ping` sans client, avec token, URL non HTTPS et vérification qu’aucune requête n’est émise pour un schéma interdit.

#### Tests de propriétés `tests/property/io/`

- propriétés de déterminisme du dispatch pour les suffixes pris en charge ;
- propriétés de non-mutation des DataFrames lors de `write` et `write_api` ;
- propriété que `ping` local ne lève pas pour les chemins arbitraires non lisibles ou absents ;
- propriétés de conversion JSON des valeurs manquantes vers `null` lorsque le contrat ratifié le permet ;
- invariants de `IOInfo` : types, immutabilité, et cohérence `n_cols == len(columns)` lorsque `columns` est renseigné.

Ne pas introduire Hypothesis pour des cas purement exemples qui sont déjà couverts plus clairement par des tests paramétrés.

#### Tests de sécurité `tests/security/io/`

- import de `kadi`, `kadi.io` et `kadi.io.api` sans import de `kadi._http`, `kadi.config`, `requests` ou lecture de variables d’environnement ;
- aucune activité disque / réseau à l’import ;
- scan AST ou garde équivalente empêchant l’import de modules internes interdits dans `kadi.io` ;
- absence du token dans logs, `str(exception)`, `repr(exception)`, URL finale, query string et payload ;
- aucun corps de réponse ou DataFrame sensible dans les logs ;
- aucun secret dans les erreurs de type HTTP, JSON invalide ou Content-Type incorrect ;
- aucun appel réseau lorsqu’un `ping` reçoit un schéma non HTTPS.

### T6.9 — Documentation et migration

1. Mettre à jour `io-contracts.md` §§1.2, 3.5 et 3.6 avec les clarifications ratifiées, sans modifier les signatures approuvées hors demande de changement.
2. Mettre à jour ADR-0007 uniquement pour synchroniser le type JSON de `post` et la preuve de conformité si cette correction est nécessaire ; conserver le statut `Accepted` et l’Option A.
3. Créer `docs/migration.md` (absent à la baseline) ou le chemin de guide de migration explicitement choisi par le mainteneur.
4. Documenter le passage de `APISource(url, token=...)` à une fonction sans état : construction explicite de `Settings` / `HttpClient` par l’appelant, injection avec `client=`, passage du token, puis appel à `read_api` ou `write_api`.
5. Documenter les différences : HTTPS obligatoire, absence de transport implicite, pas de classe `APISource` v2, exceptions `kadi.errors`, POST `records`, `ping` GET et absence de `info()` d’instance.
6. Ajouter des exemples qui n’impriment jamais de token et n’incluent pas de secret en dur.
7. Actualiser `docs/audit/quality/module-migration-status.md` et `module-migration-registry.json` avec les nouvelles suites et les résultats réellement obtenus.

**Sortie :** guide de migration actionnable et documentation contractuelle alignée sur les comportements testés.

### T6.10 — Qualité, CI et validation finale

Contrôles locaux attendus depuis la racine du dépôt :

```bash
uv lock --check
uv run --locked lint-imports
uv run --locked ruff check kadi/io kadi/__init__.py tests/unit/io tests/property/io tests/security/io tests/test_root_api.py
uv run --locked ruff format --check kadi/io kadi/__init__.py tests/unit/io tests/property/io tests/security/io tests/test_root_api.py
uv run --locked mypy kadi/io
uv run --locked mypy --strict kadi/io
uv run --locked python -m pytest tests/unit/io tests/property/io tests/security/io tests/test_root_api.py tests/test_ci_quality_scope.py --doctest-modules kadi/io
uv run --locked python -m pytest
```

Compléter par le contrôle `lint-imports` et les tests de sécurité d’import. La commande de couverture doit mesurer `kadi.io` avec couverture de branches ; la cible de module est **au moins 90 %** en fin de lot, sous réserve de la convention de couverture appliquée à tous les sous-modules.

CI à vérifier sur le SHA exact proposé à la fusion :

- Secrets Scan / Gitleaks ;
- Quality et `quality-gate` ;
- Import contracts ;
- Ruff targeted ;
- Mypy targeted ;
- Tests targeted ;
- CodeQL ;
- matrice Python 3.12, 3.13 et 3.14 ;
- tests `.xls` optionnels (33 tests de baseline à préserver).

Distinguer explicitement les contrôles bloquants des tests d’intégration réseau réels tolérés par `continue-on-error`. Les timeouts externes préexistants ne doivent pas être attribués à T6 ; inversement, un job toléré ne peut pas être comptabilisé comme preuve d’un contrôle bloquant réussi.

Aucun changement de dépendance n’est attendu : `pyproject.toml` et `uv.lock` doivent rester sans ajout de paquet. Les seuls changements éventuels de `pyproject.toml` doivent être limités à une correction de configuration de qualité explicitement justifiée ; l’import-linter contient déjà l’interdiction de dépendance `kadi.io -> kadi._http`.

**Sortie :** contrôles bloquants verts et preuves de test sur le commit exact.

### T6.11 — Revue et clôture du lot

1. Vérifier le diff complet contre la tête actuelle de `refactor/v2.0.0`.
2. Vérifier que `kadi.io.api` n’importe ni `requests`, ni `kadi._http`, ni `kadi.config`, ni `kadi.kidas`.
3. Vérifier la compatibilité structurelle statique de `HttpClient` sans cast, `Any` ou import interdit.
4. Vérifier que les fonctions génériques délèguent aux writers existants et ne contiennent pas une deuxième implémentation CSV / Excel / JSON / NetCDF.
5. Vérifier la liste finale exacte de `kadi.io.__all__` et la synchronisation de la façade racine.
6. Vérifier qu’aucun alias `APISource`, `APIDataSource` ou autre shim v1.x n’a été introduit.
7. Vérifier qu’aucun token, secret, payload sensible ou URL complète sensible ne figure dans les logs, exceptions, tests ou exemples.
8. Vérifier que les jeux de référence gelés `tests/reference/` sont inchangés.
9. Vérifier l’absence de dépendance ajoutée et l’intégrité de `uv.lock`.
10. Enregistrer SHA de base, branche, SHA final, PR, résultats CI, compte de tests, couverture, exceptions non bloquantes et limites connues.
11. Promouvoir `kadi.io` à `quality_validated` uniquement après succès de tous les contrôles bloquants et approbation ; ne pas le passer directement à `integrated`.
12. Actualiser la fiche de clôture et le registre de migration dans la même PR.

**Sortie :** PR T6 prête à revue, avec la totalité de `kadi.io` livrée et vérifiée.

---

## 8. Matrice de traçabilité exigences / tests

| Exigence | Comportement attendu | Suite de test principale |
|---|---|---|
| `FR-IO-40` | Lecture d’une réponse JSON HTTPS vers `DataFrame` | `tests/unit/io/test_api.py` |
| `FR-IO-41` | Clés conteneur et ordre de priorité documenté | `tests/unit/io/test_api.py` |
| `FR-IO-42` | JSON invalide / Content-Type inattendu → `SourceUnavailableError` | `tests/unit/io/test_api.py`, `tests/security/io/test_api_security.py` |
| `FR-IO-43` | Bearer token dans le seul header et aucune fuite | `tests/unit/io/test_api.py`, `tests/security/io/test_api_security.py` |
| `FR-IO-50` | Dispatch `write` par format / extension | `tests/unit/io/test_dispatch.py` |
| `FR-IO-51` | `IOInfo` et inspection économe en mémoire des CSV | `tests/unit/io/test_dispatch.py`, test mémoire ciblé si justifié |
| `FR-IO-52` | Ping local et HTTPS sans exception pour source indisponible | `tests/unit/io/test_dispatch.py`, `tests/property/io/test_dispatch_properties.py` |
| `CC-03` | Validation explicite des arguments publics | Tests unitaires paramétrés API / dispatch |
| `CC-07` | Aucun effet de bord à l’import | `tests/security/io/test_api_security.py` et tests existants d’import |
| `CC-08` | HTTPS obligatoire pour les requêtes sortantes | Tests API et ping, plus contrat du client HTTP |
| `CC-09` | Timeout transmis à chaque appel HTTP | Tests API / ping avec faux client |
| `CC-10` | Retries bornés délégués à `kadi._http` ; pas de deuxième mécanisme dans `kadi.io` | Test de conformité `HttpClient` et tests existants du socle |
| `CC-11` | Noms publics anglais | Test de surface de `kadi.io.__all__` |
| `CC-15` | Aucun secret dans URL, logs, erreurs ou payload | `tests/security/io/test_api_security.py` |
| `ADR-0007` | `HttpClient` conforme au `Protocol` local | `test_api_client_conformance.py` + Mypy strict |
| `ADR-0002` | `kadi.io` n’importe que `kadi.errors` parmi les modules internes | `lint-imports` + tests d’import |
| `ADR-0004` | Aucun shim `APISource` / `APIDataSource` dans v2 | `tests/test_root_api.py` et test d’exports |

Toute exigence applicable doit avoir au moins un test portant son marqueur `requirement`. Les tests d’intégration de conformité restent déterministes et sans service externe.

---

## 9. Risques et points de vigilance

| Risque | Niveau | Mesure de maîtrise |
|---|---|---|
| Incompatibilité de type entre `HttpRequester.post` et `HttpClient.post` (`object` vs `JsonValue`) | Bloquant avant implémentation | Corriger l’alias dans le contrat / ADR puis prouver la compatibilité par Mypy strict. |
| Dépendance accidentelle de `kadi.io.api` à `kadi._http` ou `requests` | Bloquant architectural | Import-linter, tests sous-processus et inspection des imports. |
| Fuite de token par query string, URL d’erreur ou logs | Critique sécurité | Header unique, logs minimaux, tests avec token sentinelle recherché dans toutes les sorties. |
| Réponses API JSON polymorphes | Élevé | Formaliser les conteneurs, les valeurs acceptées et les erreurs avant le code. |
| `write_api` et types pandas non JSON | Élevé | Définir l’encodeur JSON et les types pris en charge ; refuser les objets arbitraires sans conversion silencieuse. |
| `write` ignore des arguments non pertinents (`index`, `token`, `client`) | Moyen | Valider les paramètres selon le format et documenter les cas rejetés. |
| `info` charge un CSV complet en mémoire | Élevé | Analyse en flux avec compteur d’enregistrements et tests sur fichier volumineux. |
| `info` NetCDF matérialise toutes les données | Élevé | Inspecter les métadonnées et dimensions sans `.load()` des variables. |
| `.xls` interprété comme inscriptible par le dispatch | Moyen | Documenter explicitement le format Excel read-only `.xls` et tester l’erreur. |
| Ping utilise HEAD alors que le Protocol ne définit que GET / POST | Moyen | Implémenter GET conformément à ADR-0007, sans ajouter HEAD au Protocol sans décision de changement. |
| Promotion qualité prématurée | Élevé | `kadi.io` reste `in_progress` jusqu’à la réussite de toute la matrice T6 ; promotion dans la PR de clôture. |

### 9.1 Hors périmètre strict

T6 ne doit pas :

- importer `kadi._http` ou `kadi.config` dans `kadi.io` ;
- créer un `HttpClient` global, singleton ou implicite ;
- importer `requests` ou implémenter un transport HTTP dans `kadi.io` ;
- dupliquer les retries, le backoff, les redirections HTTPS ou la redaction du socle ;
- reprendre la classe `APISource`, l’alias `APIDataSource` ou la hiérarchie `kadi.kidas` ;
- réintroduire les anciennes exceptions `ReadError`, `WriteError` ou `ConnectError` ;
- ajouter du cache, un état d’instance ou une pagination automatique non contractuelle ;
- créer un mécanisme de connexion implicite à une API fournisseur météo, CHIRPS, SoilGrids ou WFP ;
- migrer `kadi.weather`, `kadi.market`, `kadi.kidas` ou `kadi._sources` ;
- modifier les dépendances de base ou `uv.lock` ;
- modifier les données gelées `tests/reference/` ;
- promouvoir `kadi.io` à `integrated` avant les tests d’intégration des consommateurs de Phase 3.

---

## 10. Critères d’acceptation

T6 ne peut être déclaré terminé que si toutes les conditions suivantes sont réunies :

- [ ] Les clarifications normatives de §4.3 sont ratifiées et inscrites dans `io-contracts.md` avant le code de production.
- [ ] Le décalage de type `json_body` entre ADR-0007 et `kadi._http.HttpClient.post` est résolu et la compatibilité structurelle est prouvée sans import interdit.
- [ ] `kadi.io.api` existe et expose exactement `HttpResponseLike`, `HttpRequester`, `read_api` et `write_api`.
- [ ] `read_api` respecte HTTPS, le client injecté, les paramètres, le timeout, le Content-Type, les clés conteneur et `flatten`.
- [ ] `write_api` envoie un payload JSON `records`, retourne `True` sur `2xx` et traduit les échecs sans fuite de secret.
- [ ] Les URL, paramètres, tokens et timeouts invalides sont rejetés avant tout appel HTTP.
- [ ] Le token ne passe jamais dans l’URL, les params, le payload, les logs ou les exceptions.
- [ ] `kadi.io` n’importe ni `kadi._http`, ni `kadi.config`, ni `requests`, ni une autre couche interne interdite.
- [ ] `HttpClient` satisfait `HttpRequester` par Mypy strict et par un test d’intégration déterministe avec un transport en mémoire.
- [ ] `IOFormat` et `IOInfo` sont conformes à la définition normative et exportés depuis `kadi.io`.
- [ ] `write` dispatch correctement tous les formats contractuels et rejette les contradictions et arguments non applicables.
- [ ] `info` fonctionne sur les formats locaux pris en charge ; le comptage CSV est en flux et ne matérialise pas le DataFrame complet.
- [ ] `info` n’effectue aucun appel réseau et n’importe les extras optionnels qu’à l’appel pertinent.
- [ ] `ping` retourne le résultat contractuel pour fichiers locaux, URL HTTPS et schémas non HTTPS ; il utilise GET pour le distant.
- [ ] `kadi.io.__all__` correspond exactement à la liste finale du contrat et ne contient aucun placeholder.
- [ ] `kadi/__init__.py` expose les nouvelles fonctions de façon paresseuse ; les exports non I/O restent inchangés.
- [ ] Aucun alias de compatibilité I/O v1.x n’est réintroduit.
- [ ] `tests/unit/io`, `tests/property/io`, `tests/security/io`, tests de façade et tests du périmètre qualité couvrent les exigences avec les marqueurs de traçabilité.
- [ ] Couverture de branches `kadi.io` ≥ 90 % ou justification formelle des lignes non couvrables.
- [ ] Ruff, format, Mypy strict, import-linter, tests ciblés, tests complets et CI bloquante passent sur le SHA exact.
- [ ] Secrets Scan, Quality, Import contracts, Tests targeted, Ruff, Mypy et CodeQL sont terminés avec succès.
- [ ] Les matrices Python 3.12 / 3.13 / 3.14 sont vertes ; les tests `.xls` continuent de passer.
- [ ] Aucun changement de dépendance ou de `uv.lock` n’est introduit.
- [ ] `module-migration-registry.json` et `module-migration-status.md` sont synchronisés ; `kadi.io` est promu à `quality_validated` uniquement après validation complète.
- [ ] Le guide `docs/migration.md` décrit la migration depuis `APISource` et les nouvelles exigences d’injection du client.
- [ ] La fiche de clôture T6 enregistre les SHA, PR, nombres de tests, couverture et éventuelles réserves réseau non bloquantes.

---

## 11. Fiche d’entrée T6 (relevée au démarrage)

| Élément | Valeur constatée |
|---|---|
| SHA de préparation `refactor/v2.0.0` | `061cfc34d9d4b07c8ba39bd1a96d30351f505f70` (merge PR #335) |
| État PR #335 | Fusionnée le 24 décembre 2026 |
| Branche T6 | `feat/io-api` (créée depuis `061cfc34d9d4b07c8ba39bd1a96d30351f505f70`) |
| État de l’arbre local | Propre (hors `ANALYSE-PR.md` externe non suivi et présent plan) |
| Environnement Python | `.kadi_venv` (`Python 3.14.4`, `--extra dev`) |
| Baseline locale vérifiée | `uv lock --check` (93 paquets), `lint-imports` (50 fichiers, 4/4 contrats), `ruff`, `mypy --strict kadi/io` (5 fichiers), `153 passed, 1 skipped` (ciblés `kadi/io` + doctests) |
| `kadi/io/api.py` | Absent à la baseline |
| Exports `kadi.io` | 10 symboles CSV, Excel, JSON, NetCDF présents ; API et fonctions génériques absentes |
| G1 / ADR-0007 | `Accepted` (Option A, Protocol local injecté) |
| Import-linter | Règle `io-must-not-import-domain-modules` déjà active |
| Statut `kadi.io` à l’entrée | `in_progress` |
| `pyproject.toml` / `uv.lock` | Inchangés |

---

## 12. Fiche de clôture T6 (résultats vérifiés)

| Élément | Résultat réel |
|---|---|
| SHA de base T6 | `061cfc34d9d4b07c8ba39bd1a96d30351f505f70` (`refactor/v2.0.0`) |
| Branche et SHA de code vérifié | `feat/io-api` : `34acc87` (implémentation initiale) -> `18f451c` (3 correctifs de revue) -> `48cf48e` (retrait `UnicodeEncodeError` redondant), suivi du présent commit de synchronisation documentaire |
| PR T6 | PR #336 (`https://github.com/delsDin/kadipy/pull/336`, `feat/io-api` -> `refactor/v2.0.0`, fusionnée au commit `44e9fb3a4a0f9d2e913e45e62886aa820e23b043`) |
| Clarifications de `io-contracts.md` | Ratifiées et inscrites dans §§3.5 et 3.6 (incluant la validation explicite de `client` fourni dans `ping` quel que soit le type de source) |
| ADR-0007 | Synchronisé avec `_JsonValue` sur `HttpRequester.post` (statut `Accepted` et Option A conservés) |
| `read_api` / `write_api` | Livrés dans `kadi/io/api.py` (`__all__` strict à 4 symboles, import interne limité à `kadi.errors` et `kadi.io.json`, normalisation `Content-Type` sur JSON invalide y compris `HttpResponse.json()`, garde `urlsplit` `ValueError -> ValidationError`) |
| Conformité `HttpClient` / `HttpRequester` | Vérifiée par `mypy --strict tests/unit/io/test_api_client_conformance.py` (0 erreur) et 5 tests runtime sur transport en mémoire (incluant corps JSON invalide avec `Content-Type` conservé) |
| `write` | Livré dans `kadi/io/__init__.py` (dispatch par extension / URL HTTPS, rejet contradictions, `.xls` read-only préservé, rejet `index=True` hors CSV/Excel et options API sur local) |
| `info` | Livré dans `kadi/io/__init__.py` (`IOInfo` `frozen=True, slots=True`, streaming CSV à mémoire bornée vérifié via `tracemalloc`, `.xlsx` read-only, `.xls` paresseux, NetCDF sans `.load()`) |
| `ping` | Livré dans `kadi/io/__init__.py` (local non levant, validation systématique de `client` si fourni pour tout type de source, HTTPS via `GET` sans `expected_content_type`, URL malformée et non-HTTPS retournant `False` sans requête réseau) |
| Exports `kadi.io` | 19 symboles exacts conformes à `io-contracts.md` §1.2 |
| Exports racine `kadi` | 14 fonctions I/O en résolution paresseuse PEP 562 (ajout de `info`, `ping`, `read_api`, `write`, `write_api`) |
| Tests unitaires | `test_api.py` (85), `test_api_client_conformance.py` (5), `test_dispatch.py` (11) |
| Tests de propriétés | `test_api_properties.py` (2), `test_dispatch_properties.py` (3) |
| Tests de sécurité / import | `test_api_security.py` (3), `test_dispatch_security.py` (6) |
| Tests ciblés + doctests | `288 passed, 1 skipped in 10.19s` (`tests/unit/io`, `tests/property/io`, `tests/security/io`, `tests/test_root_api.py`, `tests/test_ci_quality_scope.py`, `--doctest-modules kadi/io`) |
| Suite complète | `959 passed, 1 skipped, 4 deselected in 43.72s` (`.kadi_venv`, Python `3.14.4`, +115 tests) |
| Couverture `kadi.io` | 90 % lignes + branches (`api.py` 94 %, `__init__.py` 89 %, `csv.py` 93 %, `excel.py` 82 %, `json.py` 96 %, `netcdf.py` 90 %) |
| Ruff / format | `ruff check`, `ruff format --check` (27 fichiers) et `C901 <= 10` : 0 erreur |
| Mypy strict | `mypy kadi/io`, `mypy --strict kadi/io` (6 fichiers) et `mypy --strict tests/unit/io/test_api_client_conformance.py` (1 fichier) : 0 erreur |
| Import-linter | 51 fichiers analysés, 105 dépendances, 4/4 contrats conservés |
| CI Python 3.12 / 3.13 / 3.14 | Vérifiée sur `48cf48e` (`completed` / `success` sur Python 3.12, 3.13, 3.14 et `Excel optional extra (.xls, Python 3.12)` ; `959 passed, 1 skipped, 4 deselected` et `33 passed` sur `.xls` relevés sur `18f451c`, code identique hors retrait de `UnicodeEncodeError` redondant) |
| Secrets Scan / Quality / CodeQL | Vérifiés 16/16 `completed` / `success` sur `48cf48e` (`Gitleaks secret scan`, `Detect quality scope`, `Import contracts`, `Ruff targeted`, `Mypy targeted`, `Tests targeted`, `quality-gate`, `CodeQL`, `Analyze (python)`, `Analyze (actions)`) |
| `pyproject.toml` / `uv.lock` | Inchangés (`uv lock --check` : 93 paquets) |
| Registre qualité | `kadi.io` promu à `quality_validated` (approuvé par le mainteneur ; jamais `integrated` par simple clôture T6) |
| Réserves réseau / non bloquantes | `Global quality advisory (kadi/)` et `Tests d'intégration (réseau réel)` distingués séparément (`continue-on-error` ; timeouts/403 CHIRPS préexistants hors périmètre T6) ; tests `.xls` skippés localement sans extra `xls` mais vérifiés par le job CI dédié `tests-xls` |
| Statut final de `kadi.io` | `quality_validated` |

---

## 13. Passage au lot suivant

T6 est terminé lorsque `kadi.io.api`, `write`, `info`, `ping`, les types communs, les exports et leurs contrats / tests / contrôles qualité sont intégrés dans `refactor/v2.0.0`.

À cette échéance, `kadi.io` peut être marqué `quality_validated`. Le statut global de la Phase 3 reste ouvert tant que `kadi.processing` et les intégrations de bout en bout prévues dans le plan parent ne sont pas livrés.

Le lot suivant doit reprendre la chaîne de traitement des données sous `kadi.processing`, conformément à ADR-0003. Il ne doit pas réintroduire `kadi.kidas` dans la frontière de `kadi.io` ni ajouter une dépendance de `kadi.io` vers le transport HTTP interne.
