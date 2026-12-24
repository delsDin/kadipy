# ADR-0007 - Injection du transport HTTP dans `kadi.io` par protocole local (G1)

- **Statut :** Accepted
- **Date :** 2026-12-20
- **Décision liée :** G1 (Phase 3, T1)
- **Décideur(s) :** Mainteneur (`@delsDin`)
- **Exigences / UC concernés :** `FR-IO-40`, `FR-IO-41`, `FR-IO-42`, `FR-IO-43`, `FR-IO-52`, `CC-08`, `CC-09`, `CC-10`, `CC-15`, `UC-7`

## Contexte

Le module `kadi.io` doit fournir `read_api`, `write_api` et `ping` sur des URL HTTPS (`FR-IO-40` à `FR-IO-43`, `FR-IO-52`) avec respect strict de HTTPS (`CC-08`), timeout par appel (`CC-09`), retries bornés (`CC-10`) et non-exposition des secrets (`CC-15`).

En parallèle, la matrice d'architecture (`ADR-0002`, `REACTORISATION.md`, `EXIGENCE.md` section 3) impose que `kadi.io` reste indépendant des autres couches internes (hors hiérarchie feuille `kadi.errors`), tandis que le socle technique `kadi._http` implémente déjà l'ensemble de ces garanties de transport.

## Problème à résoudre

Comment permettre à `kadi.io` d'exécuter des requêtes HTTPS sécurisées en réutilisant `kadi._http.HttpClient`, sans dupliquer la logique HTTP ni introduire une dépendance directe de `kadi.io` vers `kadi._http` ou `kadi.config` ?

## Options examinées

1. **Option A (retenue) : Injection d'un `Protocol` local à `kadi.io`**
   - Avantages : préserve strictement l'indépendance de `kadi.io` (seul `kadi.errors` est importé parmi les modules internes) ; `kadi._http.HttpClient` satisfait structurellement le `Protocol` sans import croisé ; tests unitaires 100 % déterministes par simple double conforme au `Protocol`.
   - Inconvénients : l'appelant de `read_api`, `write_api` ou `ping` (sur URL) doit passer explicitement `client=...`.
2. **Option B : Dépendance directe `kadi.io -> kadi._http` et `kadi.config`**
   - Avantages : permet d'appeler `read_api(url)` sans passer `client=`.
   - Inconvénients : modifie la matrice des couches approuvée et couple `kadi.io` au cycle de vie de `kadi.config` / `kadi._http`.
3. **Option C : Transport HTTP indépendant dans `kadi.io`**
   - Avantages : aucun import interne.
   - Inconvénients : duplique timeout, retries, redirections RFC 9110, politique cookies et redaction des secrets ; risque élevé de divergence de sécurité.

## Décision

**Décision acceptée :** Option A.

`kadi.io` définit localement deux protocoles structurels minimaux (`HttpResponseLike` et `HttpRequester`) :

```python
from collections.abc import Mapping, Sequence
from typing import Protocol

type _JsonValue = (
    Mapping[str, _JsonValue]
    | Sequence[_JsonValue]
    | bool
    | float
    | int
    | str
    | None
)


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
        json_body: _JsonValue = None,
        timeout_s: float | None = None,
        expected_content_type: str | None = None,
    ) -> HttpResponseLike: ...
```

- L'alias récursif privé `_JsonValue` (défini localement dans `kadi.io.api` sur le même domaine de valeurs que `kadi._http.JsonValue`, sans aucun import de `kadi._http`) garantit la compatibilité structurelle contravariante entre `kadi._http.HttpClient.post` et `HttpRequester.post` sous `mypy --strict` (synchronisation de typage approuvée au lot T6, 2026-12-24, sans modifier le statut `Accepted` ni l'Option A).
- `kadi._http.HttpClient` satisfait `HttpRequester` structurellement (duck typing vérifié par `mypy --strict` et un test d'intégration de conformité) sans aucun import de `kadi._http` dans `kadi.io`.
- `read_api(url, *, client: HttpRequester, ...)` et `write_api(data, url, *, client: HttpRequester, ...)` exigent `client` (keyword-only).
- `ping(source, *, client: HttpRequester | None = None, timeout_s: float | None = None, token: str | None = None) -> bool` retourne `False` pour une URL distante inaccessible ou en erreur réseau, et lève `ValidationError(argument="client")` si une URL distante est fournie avec `client=None`.
- Le jeton `token` est transmis exclusivement via l'en-tête `Authorization: Bearer <token>`, jamais dans les URL, les logs ou les exceptions (`FR-IO-43`, `CC-15`).

## Justification

Cette décision concilie trois exigences fortes : zéro duplication du transport sécurisé de Phase 2 (`kadi._http`), respect strict de la frontière d'architecture de `kadi.io`, et testabilité déterministe sans mock de fonctions privées.

## Conséquences positives

- Aucune duplication de la logique HTTPS, redirections, retries, backoff ou masquage des secrets.
- `kadi.io` ne dépend que de `kadi.errors` (module feuille sans dépendance interne), de la stdlib et des bibliothèques tierces autorisées.
- Substitution immédiate du client dans les tests unitaires `tests/unit/io/test_api.py`.

## Conséquences négatives et compromis

- Les appelants d'opérations HTTP dans `kadi.io` doivent fournir explicitement un `client` (ex. `HttpClient(kadi.config.load())`), ce qui rend toutefois la configuration réseau et le cycle de vie explicites (`CC-07`).

## Impacts sur l'API, la configuration et la migration

- **API publique :** `HttpRequester` et `HttpResponseLike` exportés dans `kadi.io.__all__` ; paramètre `client` explicite sur `read_api`, `write_api`, et optionnel (requis pour URL) sur `ping`/`write`.
- **Contrats d'import (`import-linter`) :** interdire explicitement à `kadi.io` d'importer `kadi._http`, `kadi.config`, `kadi.cache`, `kadi._types`, `kadi.processing`, `kadi.weather`, `kadi.market` et `kadi.kidas` (ajout au lot T2/T6).
- **Dépendances (`pyproject.toml`, `uv.lock`) :** aucun changement.
- **Guide de migration (`docs/migration.md`) :** documenter le passage de `APISource(url, token=...)` à `read_api(url, client=HttpClient(settings), token=...)`.

## Actions de suivi

- Implémenter `HttpRequester`, `HttpResponseLike`, `read_api`, `write_api` et `ping` dans le lot T6 (`kadi/io/api.py`).
- Ajouter un test de conformité statique et d'exécution confirmant que `kadi._http.HttpClient` satisfait `kadi.io.HttpRequester`.

## Références

- [ADR-0002](./ADR-0002-io-module-name.md)
- [CORE-CONTRACTS.md](../specifications/CORE-CONTRACTS.md)
- [io-contracts.md](../specifications/contracts/io-contracts.md)
- [t0-audit-initial.md](../audit/phase-3/t0-audit-initial.md)
