# Contrats techniques du socle KadiPy 2.0.0 (`CORE-CONTRACTS`)

| Champ | Valeur |
|---|---|
| Projet | KadiPy |
| Version cible | `2.0.0` |
| Statut | `Accepted` (approuvé par le mainteneur `@delsDin` le 2026-12-16) |
| Date de rédaction | 2026-12-16 |
| Branche | `docs/core-contracts-signatures` (PR vers `refactor/v2.0.0`) |
| Références normatives | `EXIGENCE.md` (`CC-01` à `CC-15`), `REACTORISATION.md`, `DEMARCHE-REFACTORISATION.md`, `ADR-0001` à `ADR-0006` |

> **Statut normatif :** ce document est au statut `Accepted` (approuvé explicitement par `@delsDin` le 2026-12-16). Il constitue la source de vérité pour l'implémentation du socle technique en Phase 2. Toute modification ultérieure d'un contrat approuvé passe par une demande de changement (`docs/changes/`).

---

## 1. Objectif et périmètre

Ce document définit les contrats techniques, signatures typées (`mypy --strict`, Python `>=3.12`), invariants, frontières de dépendances et points d'arbitrage des cinq composants transverses du socle de KadiPy 2.0.0 :

1. `kadi.errors` : hiérarchie commune d'exceptions et garanties de diagnostic.
2. `kadi.config` : configuration immuable `Settings` et chargement explicite via `load()`.
3. `kadi.cache` : cache SQLite unique avec TTL par appel, provenance et version de schéma.
4. `kadi._http` : transport HTTP interne (HTTPS obligatoire, timeout, retry borné, backoff exponentiel, limitation de débit par instance).
5. `kadi._types` : alias, `Protocol` et structures typées réellement partagés entre plusieurs modules.

### Hors périmètre

- Implémentation Python des cinq modules et suppression/migration du code legacy v1.2.2.
- Contrats détaillés de `kadi.io`, `kadi.processing`, `kadi.weather` et `kadi.market`.
- Compatibilité v1.x (écartée par `ADR-0004`).
- Décisions métier ouvertes `D6` (extra `geo` / CHIRPS, gate Phase 4) et `D7` (prévision des prix, gate Phase 5).

---

## 2. Schéma de dépendances et frontières architecturales

Les frontières respectent `ADR-0001` (`kadi`), `ADR-0002` (`kadi.io`), `ADR-0003` (`kadi.processing`, jamais `kadi.data`) et `ADR-0006` (noms publics en anglais) :

```text
kadi.errors        -> (stdlib uniquement)
kadi._types        -> (stdlib uniquement : dataclasses, datetime, typing)
kadi.config        -> kadi.errors
kadi.cache         -> kadi.errors, kadi.config, kadi._types
kadi._http         -> kadi.errors, kadi.config

kadi.io            -> (stdlib et tiers uniquement ; aucune dépendance interne kadi)
kadi.processing    -> kadi.io, kadi.errors, kadi._types (si nécessaire)
kadi.weather       -> kadi.io, kadi.cache, kadi._http, kadi.errors, kadi.config, kadi._types
kadi.market        -> kadi.io, kadi.cache, kadi._http, kadi.errors, kadi.config, kadi._types
                      (accès à weather uniquement via le Protocol RainForecast de kadi._types)
```

### Invariants de frontières (futurs contrats `import-linter`)

1. **Indépendance du socle :** aucun des cinq composants (`errors`, `config`, `cache`, `_http`, `_types`) ne doit importer `kadi.io`, `kadi.processing`, `kadi.weather`, `kadi.market` ni le paquet racine `kadi`.
2. **Acyclicité :** aucune dépendance circulaire entre les cinq composants (`errors` et `_types` sont des feuilles sans dépendance interne).
3. **Visibilité :** les modules préfixés par `_` (`kadi._http`, `kadi._types`) sont strictement internes et ne sont pas ré-exportés dans `kadi.__all__` (sauf les `Protocol` ou types explicitement promus si le mainteneur décide de les exposer).
4. **Absence d'effet de bord à l'import (`CC-07`) :** importer l'un des cinq modules ne doit lire aucun fichier, créer aucun répertoire, lire aucune variable d'environnement ni ouvrir aucune connexion réseau ou SQLite.

---

## 3. Contrat 1 : `kadi.errors`

### 3.1 Responsabilité et chemin d'import

- **Module :** `kadi.errors` (ré-exporté dans l'API publique `kadi` lors de l'intégration).
- **Dépendances internes :** aucune (stdlib Python uniquement).
- **Rôle :** remplacer `kadi/exceptions.py` (v1.2.2) par une hiérarchie courte, explicite, en anglais (`ADR-0006`), sans table `_DEPRECATED` ni `__getattr__` (`ADR-0004`).

### 3.2 Hiérarchie et signatures candidates

```python
from __future__ import annotations


class KadiError(Exception):
    """Base exception for all KadiPy-specific errors."""

    def __init__(self, message: str) -> None: ...


class SourceUnavailableError(KadiError):
    """Raised when an external API, network endpoint, or file source cannot be reached."""

    source: str | None
    status_code: int | None

    def __init__(
        self,
        message: str,
        *,
        source: str | None = None,
        status_code: int | None = None,
    ) -> None: ...


class DataError(KadiError):
    """Raised when available data is missing or insufficient for a computation."""

    missing_count: int | None
    required_count: int | None
    available_count: int | None

    def __init__(
        self,
        message: str,
        *,
        missing_count: int | None = None,
        required_count: int | None = None,
        available_count: int | None = None,
    ) -> None: ...


class ValidationError(KadiError):
    """Raised when a caller-supplied argument or input dataset fails validation."""

    argument: str

    def __init__(
        self,
        message: str,
        *,
        argument: str,
    ) -> None: ...


class ConfigurationError(KadiError):
    """Raised when required configuration or an optional extra is missing or invalid."""

    key: str | None
    extra: str | None

    def __init__(
        self,
        message: str,
        *,
        key: str | None = None,
        extra: str | None = None,
    ) -> None: ...
```

### 3.3 Contrats de comportement et invariants

1. **Aucune signature à `**kwargs` :** tous les paramètres structurels sont nommés (`*`) et typés explicitement.
2. **Garantie `CC-02` sur `DataError` :**
   - Si `required_count` et `available_count` sont fournis sans `missing_count`, `missing_count` est calculé automatiquement (`max(0, required_count - available_count)`).
   - Lorsque `missing_count is not None`, le message formaté (`str(err)`) garantit l'inclusion de ce nombre d'observations manquantes (s'il n'y figure pas déjà).
   - `DataError` hérite directement de `KadiError` (et **non** de `ValidationError`, contrairement à la v1.2.2) afin de distinguer clairement un argument invalide d'une insuffisance de données.
3. **Garantie `CC-03` sur `ValidationError` :**
   - `argument` est obligatoire et non vide (sinon `ValueError` à la construction).
   - Si le nom `argument` ne figure pas déjà dans `message`, le constructeur le préfixe explicitement (`f"Invalid argument '{argument}': {message}"`).
   - La valeur fautive brute n'est **pas** stockée ni formatée aveuglément afin d'éviter toute fuite de secret (`CC-15`).
4. **Garantie `CC-04` et extras optionnels sur `ConfigurationError` :**
   - `key` identifie le paramètre ou la variable d'environnement en cause (ex. `"HAPI_APP_IDENTIFIER"`, `"KADI_FUEL_PRICE_XOF_L"`), **jamais** sa valeur secrète.
   - `extra` identifie l'extra optionnel manquant lorsque pertinent (ex. `"geo"`, `"xls"`, `"cache"`), permettant un message guidant l'installation (`FR-IO-30`, `FR-WE-13`).
5. **Propagation de cause :** les appelants utilisent systématiquement `raise ... from exc` pour préserver `__cause__` sans avaler la trace d'origine.
6. **Sécurité (`CC-15`) :** aucune classe d'exception ne doit inclure un jeton, mot de passe, clé API ou en-tête `Authorization` dans `str(err)` ou `repr(err)`.

---

## 4. Contrat 2 : `kadi.config`

### 4.1 Responsabilité et chemin d'import

- **Module :** `kadi.config`.
- **Dépendances internes :** `kadi.errors` uniquement.
- **Rôle :** remplacer les variables globales mutables et la création de répertoires à l'import de `kadi/config.py` (v1.2.2) par une dataclass figée `Settings` et une fonction explicite `load()`.

### 4.2 Signatures candidates

```python
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


@dataclass(frozen=True, slots=True)
class Settings:
    """Immutable runtime settings for KadiPy core components."""

    cache_dir: Path
    cache_db_path: Path
    http_timeout_s: float = 30.0
    http_max_retries: int = 3
    http_backoff_base_s: float = 1.0
    http_rate_limit_per_s: float | None = None
    log_level: LogLevel = "WARNING"
    hapi_app_identifier: str | None = None
    fuel_price_xof_l: float | None = None

    def __repr__(self) -> str: ...


def load(
    *,
    env: Mapping[str, str] | None = None,
    config_file: Path | str | None = None,
    overrides: Mapping[str, object] | None = None,
) -> Settings:
    """Explicitly load and validate KadiPy settings without import-time side effects."""
    ...
```

> **Note sur les secrets :** `hapi_app_identifier` est marqué `repr=False` (ou masqué en `"***"` dans `__repr__` lorsqu'il est non `None`). Aucune valeur par défaut n'est fournie (`None` par défaut ; `kadi.market` lève `ConfigurationError(key="HAPI_APP_IDENTIFIER")` lors de l'appel WFP/HAPI si la valeur est `None`, éliminant définitivement `SEC-001` conformément à `FR-MA-02`). De même, `fuel_price_xof_l` vaut `None` par défaut (`FR-MA-34`, `FR-MA-35`).

### 4.3 Paramètres, unités, consommateurs et validation

| Champ `Settings` | Type | Unité | Défaut candidat | Variable d'environnement | Consommateur(s) | Règle de validation (`ConfigurationError` sinon) |
|---|---|---|---|---|---|---|
| `cache_dir` | `Path` | chemin | `Path.home() / ".kadi"` | `KADI_CACHE_DIR` | `kadi.cache` | Chaîne non vide si fournie |
| `cache_db_path` | `Path` | chemin | `cache_dir / "cache.db"` | `KADI_CACHE_DB_PATH` | `kadi.cache` | Chaîne non vide si fournie |
| `http_timeout_s` | `float` | secondes | `30.0` | `KADI_HTTP_TIMEOUT_S` | `kadi._http` | Nombre fini strictement positif (`> 0.0`) |
| `http_max_retries` | `int` | tentatives | `3` | `KADI_HTTP_MAX_RETRIES` | `kadi._http` | Entier `>= 0` et `<= 10` |
| `http_backoff_base_s` | `float` | secondes | `1.0` | `KADI_HTTP_BACKOFF_BASE_S` | `kadi._http` | Nombre fini `>= 0.0` |
| `http_rate_limit_per_s` | `float \| None` | req/s | `None` (illimité) | `KADI_HTTP_RATE_LIMIT_PER_S` | `kadi._http` | `None` ou nombre fini `> 0.0` |
| `log_level` | `LogLevel` | niveau | `"WARNING"` | `KADI_LOG_LEVEL` | logger `kadi` | Un parmi `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `hapi_app_identifier` | `str \| None` | identifiant | `None` (aucun défaut) | `HAPI_APP_IDENTIFIER` | `kadi.market` (`FR-MA-02`) | `None` ou chaîne non vide après `.strip()` |
| `fuel_price_xof_l` | `float \| None` | XOF/L | `None` (aucun défaut) | `KADI_FUEL_PRICE_XOF_L` | `kadi.market` (`FR-MA-34`, `FR-MA-35`) | `None` ou nombre fini `> 0.0` |

### 4.4 Ordre de priorité des sources (soumis à arbitrage en section 8)

Du plus prioritaire au moins prioritaire :

1. `overrides` passés explicitement à `load(overrides=...)` (utile pour les tests et appels programmatiques) ;
2. variables d'environnement (`env` si fourni, sinon `os.environ`) ;
3. fichier local optionnel `config_file` (TOML lu via `tomllib` de la stdlib, sans lecture distante) ;
4. valeurs par défaut documentées de `Settings`.

### 4.5 Invariants

- `Settings` est strictement immuable (`frozen=True, slots=True`) : toute tentative de réaffectation lève `FrozenInstanceError`.
- Importer `kadi.config` ne lit ni `os.environ`, ni aucun fichier, et ne crée aucun répertoire (`CC-07`).
- `load()` ne crée aucun répertoire sur disque (la création paresseuse du répertoire de cache relève de `kadi.cache` au premier accès écriture).
- Une chaîne vide ou composée d'espaces pour une variable d'environnement configurée (ex. `KADI_HTTP_TIMEOUT_S=""` ou `HAPI_APP_IDENTIFIER="   "`) lève `ConfigurationError` (`CC-04`), sans repli silencieux.
- Toute clé inconnue dans `overrides` ou `config_file` lève `ConfigurationError`.
- `repr(settings)` masque `hapi_app_identifier` (`"***"`) lorsqu'il est renseigné (`CC-15`).

---

## 5. Contrat 3 : `kadi.cache`

### 5.1 Responsabilité et chemin d'import

- **Module :** `kadi.cache`.
- **Dépendances internes :** `kadi.errors`, `kadi.config`, `kadi._types`.
- **Rôle :** remplacer les trois caches concurrents de la v1.2.2 (`kadi/cache.py`, `kadi/market/_cache.py`, `kadi/kidas/cache.py`) par un cache SQLite clé-valeur unique, sans `pickle`, avec TTL par appel, provenance et version de schéma.

### 5.2 Signatures candidates

```python
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

import pandas as pd

from kadi._types import ProvenanceEntry

PayloadKind = Literal["dataframe", "json"]
JsonScalar = str | int | float | bool | None
JsonValue = JsonScalar | list["JsonValue"] | dict[str, "JsonValue"]
CachePayload = pd.DataFrame | JsonValue


@dataclass(frozen=True, slots=True)
class CacheEntry:
    """Metadata and deserialized payload returned by a cache lookup."""

    key: str
    payload: CachePayload
    payload_kind: PayloadKind
    schema_version: str
    provenance: ProvenanceEntry
    created_at_utc: datetime
    expires_at_utc: datetime | None


@dataclass(frozen=True, slots=True)
class CacheStats:
    """Read-only diagnostic summary of a cache store."""

    db_path: Path
    total_entries: int
    expired_entries: int
    size_bytes: int


class CacheStore:
    """SQLite-backed key-value cache with per-call TTL, provenance, and schema versioning."""

    def __init__(
        self,
        db_path: Path | str,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None: ...

    def get(
        self,
        namespace: str,
        key: str,
        *,
        expected_schema_version: str,
    ) -> CacheEntry | None: ...

    def set(
        self,
        namespace: str,
        key: str,
        payload: CachePayload,
        *,
        schema_version: str,
        provenance: ProvenanceEntry,
        ttl_s: float | None,
    ) -> CacheEntry: ...

    def delete(self, namespace: str, key: str) -> bool: ...

    def invalidate_namespace(self, namespace: str) -> int: ...

    def purge_expired(self) -> int: ...

    def stats(self) -> CacheStats: ...

    def close(self) -> None: ...

    def __enter__(self) -> CacheStore: ...

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None: ...


def build_cache_key(
    namespace: str,
    parts: dict[str, str | int | float | bool | None],
) -> str:
    """Build a deterministic, normalized SHA-256 key from canonicalized parameters."""
    ...
```

### 5.3 Contrats de comportement et invariants

1. **Clés déterministes :** `namespace` (ex. `"weather.open_meteo"`, `"market.wfp"`, `"processing.pipeline"`) et `key` sont normalisés (`strip`, non vides, sinon `ValidationError`). `build_cache_key` trie les clés du dictionnaire, sérialise en JSON canonique UTF-8 et retourne un empreinte hexadécimale SHA-256 stable.
2. **TTL par appel (`FR-WE-14`, `FR-WE-15`, `FR-MA-20`, `FR-MA-32`) :**
   - Exprimé en **secondes** (`ttl_s: float | None`), mesuré à partir de `created_at_utc` fourni par `clock()` (UTC, défaut `datetime.now(UTC)` ; injectable pour les tests déterministes sans `sleep`).
   - `ttl_s = None` : entrée persistante sans expiration temporelle (ex. distances routières `FR-MA-32`).
   - `ttl_s <= 0` : rejeté avec `ValidationError(argument="ttl_s")`.
   - À la lecture (`get`), une entrée dont `expires_at_utc is not None and clock() >= expires_at_utc` est considérée expirée : `get` retourne `None` (et peut la purger paresseusement).
3. **Version de schéma :**
   - Chaque écriture stocke `schema_version: str` (non vide).
   - Lors d'un `get(..., expected_schema_version=...)`, si la version stockée diffère de `expected_schema_version`, l'entrée est traitée comme un **cache miss** (`None`) et invalidée.
4. **Provenance :** chaque entrée conserve `provenance.source`, `provenance.simulated` et `provenance.fetched_at_utc` afin de garantir la traçabilité (`CC-05`, `CC-06`, `FR-X-06`).
5. **Zéro `pickle` :** `pickle`, `marshal`, `shelve` et `eval` sont strictement interdits. Les charges utiles non tabulaires utilisent exclusivement JSON UTF-8 canonique ; le format binaire pour `pd.DataFrame` (Parquet vs Arrow IPC et comportement sans `pyarrow`) fait l'objet du **gate de décision D-CACHE-01** en section 8.
6. **Cycle de vie, concurrence et corruption :**
   - La création du répertoire parent et du fichier SQLite n'a lieu qu'au premier appel opérationnel (`get`/`set`/`stats`), jamais à l'import (`CC-07`) ni dans `__init__`.
   - Mode SQLite WAL (`PRAGMA journal_mode=WAL`) et `busy_timeout` configuré pour tolérer les accès concurrents sans corruption silencieuse.
   - Si la charge utile stockée est corrompue ou illisible, l'entrée fautive est journalisée en `WARNING` sur le logger `kadi` (sans données sensibles) et traitée comme un **cache miss** (ou erreur explicite `KadiError` si la base entière est inaccessible en écriture / permissions refusées : point soumis à arbitrage en section 8.5).

---

## 6. Contrat 4 : `kadi._http`

### 6.1 Responsabilité et chemin d'import

- **Module :** `kadi._http` (interne, non ré-exporté dans `kadi.__all__`).
- **Dépendances internes :** `kadi.errors`, `kadi.config`.
- **Rôle :** unifier tous les appels HTTP sortants de KadiPy (Open-Meteo, CHIRPS, SoilGrids, WFP/HAPI, Frankfurter, OSRM/Nominatim) autour d'une politique unique de sécurité, timeout, retry exponentiel et limitation de débit par instance.

### 6.2 Signatures candidates

```python
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Protocol

from kadi.config import Settings

REDACT_HEADERS: frozenset[str] = frozenset(
    {"authorization", "x-api-key", "api-key", "cookie", "set-cookie", "proxy-authorization"}
)


@dataclass(frozen=True, slots=True)
class HttpResponse:
    """Normalized HTTP response returned by kadi._http."""

    status_code: int
    url: str
    headers: Mapping[str, str]
    content: bytes
    content_type: str | None

    def json(self) -> object: ...
    def text(self, encoding: str = "utf-8") -> str: ...


class HttpTransport(Protocol):
    """Low-level transport boundary injectable in tests (without mocking private functions)."""

    def send(
        self,
        method: str,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        json_body: object | None = None,
        timeout_s: float,
        allow_redirects: bool = False,
    ) -> HttpResponse: ...


class RateLimiter:
    """Per-instance token/interval rate limiter without mutable global state."""

    def __init__(
        self,
        max_requests_per_s: float,
        *,
        monotonic: Callable[[], float] | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> None: ...

    def acquire(self) -> float:
        """Wait if needed to respect rate limit; return actual slept seconds."""
        ...


class HttpClient:
    """Reusable HTTPS-only client with timeout, bounded exponential retry, and rate limiting."""

    def __init__(
        self,
        settings: Settings,
        *,
        rate_limiter: RateLimiter | None = None,
        transport: HttpTransport | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> None: ...

    def get(
        self,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = None,
    ) -> HttpResponse: ...

    def post(
        self,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        json_body: object | None = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = None,
    ) -> HttpResponse: ...

    def close(self) -> None: ...

    def __enter__(self) -> HttpClient: ...

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None: ...


def get(
    url: str,
    *,
    settings: Settings,
    params: Mapping[str, str] | None = None,
    headers: Mapping[str, str] | None = None,
    timeout_s: float | None = None,
    expected_content_type: str | None = None,
) -> HttpResponse:
    """Convenience one-shot HTTPS GET using an explicit Settings instance."""
    ...


def post(
    url: str,
    *,
    settings: Settings,
    params: Mapping[str, str] | None = None,
    headers: Mapping[str, str] | None = None,
    json_body: object | None = None,
    timeout_s: float | None = None,
    expected_content_type: str | None = None,
) -> HttpResponse:
    """Convenience one-shot HTTPS POST using an explicit Settings instance."""
    ...
```

### 6.3 Contrats de comportement et invariants

1. **HTTPS strict (`CC-08`) :**
   - Toute URL dont le schéma n'est pas `https` (ex. `http://`, `file://`, `ftp://`, schéma absent) est refusée **avant tout appel réseau** avec `ConfigurationError(key="url")`.
   - **Redirections :** les redirections (`301`, `302`, `303`, `307`, `308`) sont gérées explicitement (maximum 5 sauts) ; toute redirection vers une cible non HTTPS (`HTTPS -> HTTP`) est immédiatement bloquée avec `ConfigurationError`.
   - **Sémantique des redirections `POST` (RFC 9110) :** toute redirection inter-origines d'une requête non `GET` (notamment `POST`) est refusée (`SourceUnavailableError`). Sur même origine, `301`, `302` et `303` basculent `POST` vers `GET` en abandonnant le corps JSON et les en-têtes standard liés au contenu et au transfert du corps (comparaison insensible à la casse) : `Content-Type`, `Content-Length`, `Content-Encoding`, `Transfer-Encoding`, `Content-Language`, `Content-Location`, `Content-Range`, `Content-MD5`, `Content-Digest`, `Repr-Digest`, `Expect` et `Trailer`. `Content-MD5` est un champ HTTP historique, désormais obsolète (RFC 9110, section 18.4) ; il reste inclus dans `_BODY_HEADERS` à des fins de nettoyage défensif et de compatibilité avec d'anciens clients, tandis que `Content-Digest` et `Repr-Digest` (RFC 9530) constituent les champs modernes de vérification d'intégrité. Les en-têtes généraux pertinents pour `GET` (ex. `Accept`, `User-Agent`, `X-Trace`) sont conservés, et le traitement d'éventuels en-têtes personnalisés propres à un corps applicatif reste à la charge de l'appelant. Sur même origine, `307` et `308` conservent la méthode `POST`, le corps JSON et l'ensemble des en-têtes associés au corps.
2. **Timeout obligatoire (`CC-09`) :**
   - Chaque appel applique `effective_timeout_s = timeout_s if timeout_s is not None else settings.http_timeout_s`.
   - Si `timeout_s is not None and timeout_s <= 0`, `ValidationError(argument="timeout_s")` est levée.
3. **Retry borné et backoff exponentiel (`CC-10`) :**
   - Nombre maximal de tentatives totales : `1 + settings.http_max_retries` (ex. défaut `max_retries = 3` -> jusqu'à 4 appels maximum).
   - Formule de recul exponentiel avant la tentative `attempt` (`1 <= attempt <= max_retries`) : `delay_s = settings.http_backoff_base_s * (2 ** (attempt - 1))` (respect de l'en-tête `Retry-After` numérique sur HTTP `429`/`503` borné à un plafond raisonnable).
   - **Méthodes éligibles au retry (soumis à arbitrage section 8.3) :** `GET` (idempotente) déclenche les retries sur erreurs réseau transitoires (`Timeout`, `ConnectionError`) et statuts HTTP `429`, `500`, `502`, `503`, `504`. `POST` ne déclenche **aucun retry automatique** par défaut (non idempotente).
4. **Vérification du `Content-Type` (`REACTORISATION.md` section 3.11) :**
   - Lorsque `expected_content_type` est fourni (ex. `"application/json"`), une réponse dont le `Content-Type` est incompatible lève `SourceUnavailableError` avant l'analyse du corps.
5. **Correspondance des exceptions :**
   - Schéma non HTTPS ou redirection vers HTTP -> `ConfigurationError` (`CC-08`).
   - Argument invalide (`timeout_s <= 0`, URL vide) -> `ValidationError` (`CC-03`).
   - Échec réseau, timeout, HTTP `4xx`/`5xx` après épuisement des retries, ou `Content-Type` invalide -> `SourceUnavailableError(source=host, status_code=...)` (`CC-01`), sans valeur de repli silencieuse.
6. **Limitation de débit sans état global :**
   - `RateLimiter` détient son propre verrou (`threading.Lock`) et son horodatage d'instance. Aucune variable globale mutable (remplace définitivement `_derniere_requete_nominatim`).
7. **Masquage des secrets (`CC-15`) :**
   - Les journaux sur le logger `kadi` et les messages d'erreur masquent systématiquement tous les en-têtes de `REDACT_HEADERS`, les identifiants intégrés dans les URL (`userinfo`) et les paramètres de requête sensibles (`app_identifier`, `api_key`, `token`, `key`, `secret`, `password`).
8. **Politique des cookies (`CC-15`) :**
   - Le client HTTP par défaut ne conserve pas les cookies reçus dans les en-têtes `Set-Cookie` et ne les renvoie pas automatiquement. L'état des cookies d'une requête est donc indépendant des réponses précédentes.
   - Les en-têtes `Cookie` fournis explicitement par l'appelant sont autorisés sur la requête initiale. Ils restent soumis à la politique de sécurité des redirections du client : les en-têtes sensibles ne doivent jamais être transmis vers une autre origine.

---

## 7. Contrat 5 : `kadi._types`

### 7.1 Responsabilité et règle anti-gonflement

- **Module :** `kadi._types` (interne).
- **Dépendances internes :** aucune (stdlib Python uniquement).
- **Règle stricte :** ne contient **que** les types ayant au moins deux modules consommateurs identifiés. Tout type propre à `weather` seul ou `market` seul reste dans son module propriétaire.

### 7.2 Inventaire des types partagés retenus

| Type | Propriétaire logique | Consommateurs identifiés | Fondement | Stabilité |
|---|---|---|---|---|
| `DateInput` (`TypeAlias`) | `kadi._types` | `kadi.processing`, `kadi.weather`, `kadi.market` | `CC-12` (chaîne ISO 8601, `date`, `datetime` -> UTC) | Interne (annoté dans les signatures publiques) |
| `ProvenanceEntry` (`dataclass(frozen=True)`) | `kadi._types` | `kadi.cache`, `kadi.processing`, `kadi.weather`, `kadi.market` | `CC-05`, `CC-06`, `FR-DA-41`, `FR-MA-42`, `FR-X-05`, `FR-X-06` | Publique (exposé dans les champs `input_provenance`) |
| `RainProbabilityResult` (`dataclass(frozen=True)`) | `kadi._types` (pont météo -> marché) | `kadi.weather` (producteur), `kadi.market` (consommateur) | `FR-MA-39`, `FR-MA-62` | Publique |
| `RainForecast` (`Protocol`) | `kadi._types` (interface structurelle) | `kadi.weather.Weather` (l'implémente), `kadi.market` (l'accepte sans importer `weather`) | `REACTORISATION.md` section 3.3, `FR-MA-39`, `FR-MA-62` | Publique (vérifiable à l'exécution via `@runtime_checkable`) |

*(Conformément à la décision `D-TYPES-01` acceptée, `DecisionMetadata` et les champs spécifiques à `kadi.market` restent dans leur module propriétaire `kadi.market`.)*

### 7.3 Signatures candidates

```python
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol, TypeAlias, runtime_checkable

DateInput: TypeAlias = str | date | datetime


@dataclass(frozen=True, slots=True)
class ProvenanceEntry:
    """Immutable provenance record identifying a data source and simulation status."""

    source: str
    simulated: bool
    fetched_at_utc: datetime


@dataclass(frozen=True, slots=True)
class RainProbabilityResult:
    """Typed rain probability summary exchanged across weather and market modules."""

    tomorrow: float
    days: int
    simulated: bool
    input_provenance: tuple[ProvenanceEntry, ...]


@runtime_checkable
class RainForecast(Protocol):
    """Structural interface decoupling kadi.market from kadi.weather."""

    def rain_probability(self, days: int = 1) -> RainProbabilityResult: ...
```

### 7.4 Invariants de `kadi._types`

- `ProvenanceEntry.fetched_at_utc` doit être conscient du fuseau horaire en UTC (`tzinfo is not None`).
- `RainProbabilityResult.tomorrow` doit appartenir à `[0.0, 1.0]` et `days >= 1` (`FR-MA-39`, `FR-MA-62`).
- `RainForecast` est `@runtime_checkable` afin que `Market` puisse valider l'objet météo reçu à la construction et lever `ValidationError(argument="weather")` en cas de non-conformité (`FR-MA-62`), sans jamais importer `kadi.weather`.
- Les champs `simulated`, `input_provenance`, `confidence` (`0.0 <= confidence <= 1.0`) et `experimental` (pour `forecast`, `FR-MA-53`) conservent des noms anglais explicites (`CC-11`, `CC-13`).

---

## 8. Registre des décisions techniques tranchées (Étape 4)

Les 6 décisions ci-dessous ont été explicitement approuvées par le mainteneur (`@delsDin`) le 2026-12-16 (statut **`Accepted`**).

### 8.1 `D-CACHE-01` : Format binaire pour `DataFrame` dans `kadi.cache` et comportement sans `pyarrow` (`Accepted`)

| Option | Dépendance ajoutée | Empreinte installation | Performance / Fidélité dtypes | Comportement sans extra |
|---|---|---|---|---|
| **Option A : Parquet (`pyarrow`, extra optionnel `cache`)** | `pyarrow` en extra optionnel | ~40-60 Mo si extra installé ; 0 Mo en base | Très compact, standard écosystème Pandas | Si `pyarrow` absent : repli JSON `orient="table"` (sans `pickle`) **ou** `ConfigurationError(extra="cache")` |
| **Option B : Arrow IPC / Feather v2 (`pyarrow`, extra optionnel `cache`)** | `pyarrow` en extra optionnel | ~40-60 Mo si extra installé ; 0 Mo en base | Lecture/écriture locale plus rapide que Parquet, fidélité exacte des dtypes Arrow | Même choix de repli que Option A |
| **Option C : JSON `orient="table"` en base + format binaire automatique si `pyarrow` installé** | Aucune en base (`pyarrow` optionnel) | 0 Mo en base | Fonctionne out-of-the-box partout sans `pickle`, accéléré si `pyarrow` est présent (format stocké dans une colonne `serialization_format`) | Aucune erreur en installation minimale |

- **Décision acceptée (`2026-12-16`) :** **Option B (Arrow IPC) lorsque `pyarrow` est installé, avec repli automatique en JSON `orient="table"` (Option C) lorsque `pyarrow` est absent.** Zéro `pickle` ; la colonne `serialization_format` (`"arrow_ipc"` ou `"json_table"` pour `DataFrame`, `"json"` pour les charges non tabulaires) garantit la relecture déterministe. L'ajout éventuel d'un extra `pyarrow` dans `pyproject.toml` fera l'objet d'une approbation dédiée au moment de l'implémentation si souhaité.

### 8.2 `D-HTTP-01` : Défauts de timeout, retries et backoff de `kadi._http` (`Accepted`)

- **Décision acceptée (`2026-12-16`) :** `http_timeout_s = 30.0`, `http_max_retries = 3`, `http_backoff_base_s = 1.0` (délais `1s`, `2s`, `4s` = 7s d'attente cumulée max), plafond `Retry-After` à `60.0s`.

### 8.3 `D-HTTP-02` : Méthodes HTTP et erreurs déclenchant un retry (`Accepted`)

- **Décision acceptée (`2026-12-16`) :** retry uniquement sur `GET` (méthode idempotente) pour `Timeout`, `ConnectionError` et HTTP `429`, `500`, `502`, `503`, `504`. Aucun retry automatique sur `POST` ni sur `400`/`401`/`403`/`404`.

### 8.4 `D-CFG-01` : Noms des variables d'environnement et priorité des sources de `kadi.config.load()` (`Accepted`)

- **Décision acceptée (`2026-12-16`) :** préfixe uniforme `KADI_*` pour les nouveaux paramètres + `HAPI_APP_IDENTIFIER` (imposé par `FR-MA-02`) et `KADI_FUEL_PRICE_XOF_L` (imposé par `FR-MA-34`), avec priorité `overrides > env > config_file (TOML) > defaults`.

### 8.5 `D-CACHE-02` : Politique en cas de base SQLite corrompue ou inaccessible (`Accepted`)

- **Décision acceptée (`2026-12-16`) :**
  - Entrée individuelle corrompue (charge JSON/binaire illisible) : log `WARNING` sur `kadi`, suppression de la ligne corrompue et retour `None` (cache miss non fatal).
  - Base SQLite entière corrompue ou inaccessible en lecture/écriture (permissions, disque plein) : lever `SourceUnavailableError` ou `ConfigurationError` (selon la cause, jamais d'échec silencieux en écriture).

### 8.6 `D-TYPES-01` : Emplacement de `DecisionMetadata` (`kadi._types` vs `kadi.market`) (`Accepted`)

- **Décision acceptée (`2026-12-16`) :** conserver `DecisionMetadata` (et les champs spécifiques à `market`) dans `kadi.market`, et ne garder dans `kadi._types` que les 4 types réellement partagés : `DateInput`, `ProvenanceEntry`, `RainProbabilityResult` et `RainForecast`.

---

## 9. Matrice de traçabilité (`CC-01` à `CC-15` et consommateurs)

| Exigence | Composant(s) | Signatures / éléments couvrants | Catégories de tests prévues (Phase 2) |
|---|---|---|---|
| `CC-01` | `errors`, `_http` | `SourceUnavailableError`, `HttpClient.get`/`post` | `tests/unit/`, `tests/integration/` (injection de fautes) |
| `CC-02` | `errors` | `DataError(missing_count, required_count, available_count)` | `tests/unit/`, `tests/property/` |
| `CC-03` | `errors` | `ValidationError(argument=...)` | `tests/unit/` (paramétré) |
| `CC-04` | `errors`, `config` | `ConfigurationError(key, extra)`, `load()` | `tests/unit/`, `tests/security/` |
| `CC-05` | `_types`, `cache` | `ProvenanceEntry.simulated`, `CacheEntry.provenance` | `tests/unit/`, `tests/integration/` |
| `CC-06` | `_types` | `ProvenanceEntry` (et champs décision dans `market`) | `tests/unit/` |
| `CC-07` | Tous (socle) | Aucun I/O, création dossier ou appel réseau à l'import | `tests/unit/` (sous-processus isolé) + `tests/security/` |
| `CC-08` | `_http`, `errors` | Refus URL non HTTPS et redirections `HTTPS -> HTTP` avec `ConfigurationError` | `tests/unit/`, `tests/security/` |
| `CC-09` | `config`, `_http` | `Settings.http_timeout_s`, surcharge `timeout_s` par appel | `tests/unit/` (transport injecté) |
| `CC-10` | `config`, `_http` | `http_max_retries`, `http_backoff_base_s`, backoff exponentiel | `tests/unit/` (`sleep` injecté) |
| `CC-11` | Tous | Tous noms publics et messages en anglais (`ADR-0006`) | `tests/unit/` + `ruff` |
| `CC-12` | `_types` | `DateInput`, `ProvenanceEntry.fetched_at_utc` (UTC) | `tests/unit/`, `tests/property/` |
| `CC-13` | `config`, `cache`, `_http` | Suffixes explicites `_s`, `_xof_l`, `_bytes`, `_utc` | Revue de contrat + `tests/unit/` |
| `CC-14` | *(Hors socle)* | Relève de `kadi.io` (Phase 3) | Non attribué au socle |
| `CC-15` | `errors`, `config`, `cache`, `_http` | Masquage `REDACT_HEADERS`, `Settings.__repr__`, logger `kadi` | `tests/security/` |

---

## 10. Rapport de revue et approbation du mainteneur

- **Statut actuel :** `Accepted` (approuvé le 2026-12-16).
- **Mainteneur :** `@delsDin`
- **Décisions enregistrées :**
  - [x] Validation des signatures de `kadi.errors`, `kadi.config`, `kadi.cache`, `kadi._http` et `kadi._types` (sections 3 à 7).
  - [x] Arbitrage sur `D-CACHE-01` : Arrow IPC (`pyarrow` si installé) + repli JSON `orient="table"` (Option B + Option C, zéro `pickle`).
  - [x] Arbitrage sur `D-HTTP-01` et `D-HTTP-02` : défauts `30.0s` / `3` retries / `1.0s` base, plafond `Retry-After = 60.0s`, retry sur `GET` uniquement.
  - [x] Arbitrage sur `D-CFG-01` : préfixe `KADI_*` + `HAPI_APP_IDENTIFIER` + `KADI_FUEL_PRICE_XOF_L`, priorité `overrides > env > config_file (TOML) > defaults`.
  - [x] Arbitrage sur `D-CACHE-02` : entrée corrompue -> log `WARNING` + suppression + cache miss (`None`) ; base inaccessible -> exception explicite.
  - [x] Arbitrage sur `D-TYPES-01` : `DecisionMetadata` conservé dans `kadi.market` ; 4 types seulement dans `kadi._types`.
- **Date d'approbation :** 2026-12-16
- **Réserves / conditions :** aucune réserve bloquante ; l'ajout éventuel d'un extra `pyarrow` dans `pyproject.toml` fera l'objet d'une validation dédiée si retenu lors de l'implémentation de `kadi.cache`.
