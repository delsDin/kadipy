# ADR-0008 - Injection du cache partagé dans `kadi.processing` par port local (G2)

- **Statut :** Accepted
- **Date :** 2026-12-20
- **Décision liée :** G2 (Phase 3, T1)
- **Décideur(s) :** Mainteneur (`@delsDin`)
- **Exigences / UC concernés :** `FR-DA-40`, `FR-DA-41`, `FR-DA-42`, `FR-DA-43`, `FR-DA-44`, `D-CACHE-01`, `D-CACHE-02`, `UC-7`

## Contexte

L'exigence `FR-DA-44` et le scénario `UC-7` imposent qu'un `Pipeline` puisse réutiliser le cache partagé pour éviter de relire et recalculer une source inchangée, et invalider automatiquement l'entrée lorsque la source ou la configuration change.

L'ancien `kadi.kidas.cache.Cache` reposait sur un second cache SQLite sérialisé par `pickle` et doit être supprimé en Phase 3 (décision `03`). En parallèle, la matrice d'architecture limite les dépendances internes de `kadi.processing` à `kadi.io` et `kadi.errors`.

## Problème à résoudre

Comment brancher `kadi.processing.Pipeline` sur le cache partagé `kadi.cache.CacheStore` (sans recréer un second cache ni réintroduire `pickle`) tout en préservant l'indépendance d'import de `kadi.processing` vis-à-vis de `kadi.cache` et `kadi._types` ?

## Options examinées

1. **Option A (retenue) : Port de cache local (`PipelineCachePort`) injecté dans `Pipeline.run`**
   - Avantages : préserve strictement la matrice des couches (`kadi.processing` n'importe que `kadi.io` et `kadi.errors`) ; supprime toute tentation de cache parallèle ; permet de tester `Pipeline` avec un cache en mémoire déterministe et de le relier à `kadi.cache.CacheStore` via un adaptateur léger.
   - Inconvénients : nécessite un adaptateur mince pour relier `PipelineCachePort` à `CacheStore` + `ProvenanceEntry`.
2. **Option B : Dépendance directe `kadi.processing -> kadi.cache` et `kadi._types`**
   - Avantages : appel direct à `CacheStore` sans adaptateur.
   - Inconvénients : élargit la matrice des couches de `kadi.processing` et crée un couplage fort avec le schéma interne du socle.
3. **Option C : Cache propre à `kadi.processing`**
   - Rejetée : duplique le stockage, viole l'objectif d'unicité du cache SQLite et fragilise la politique zéro `pickle`.

## Décision

**Décision acceptée :** Option A.

`kadi.processing` définit un port minimal `PipelineCachePort` (protocole structurel) et une structure immuable `CachedPipelinePayload` / contrat de stockage sans `pickle` :

```python
from datetime import datetime
from typing import Protocol

import pandas as pd


class PipelineCachePort(Protocol):
    def get_dataframe(
        self,
        namespace: str,
        key: str,
        *,
        expected_schema_version: str,
    ) -> tuple[pd.DataFrame, dict[str, object]] | None: ...

    def set_dataframe(
        self,
        namespace: str,
        key: str,
        df: pd.DataFrame,
        metadata: dict[str, object],
        *,
        schema_version: str,
        source: str,
        simulated: bool,
        fetched_at_utc: datetime,
        ttl_s: float | None,
    ) -> None: ...
```

- `Pipeline.run(source, *, cache: PipelineCachePort | None = None, cache_ttl_s: float | None = None, ...)` reste purement déterministe sans cache lorsque `cache=None`, et utilise le port injecté lorsqu'un cache est fourni.
- L'adaptateur concret `CacheStorePipelineAdapter` (construit au-dessus de `kadi.cache.CacheStore` et `kadi._types.ProvenanceEntry`) vit côté socle (`kadi.cache`) afin que le sens de dépendance reste strictement acyclique (`kadi.cache` n'importe pas `kadi.processing`, et `kadi.processing` n'importe pas `kadi.cache`).
- La décision `D-CACHE-01` (Arrow IPC si `pyarrow` installé, repli JSON `orient="table"`, zéro `pickle`, `ConfigurationError` sans suppression si Arrow IPC lu sans `pyarrow`) s'applique intégralement sans être rouverte.
- Le fingerprint de cache inclut : le chemin/identifiant normalisé de source, l'empreinte SHA-256 du contenu du fichier local (ou clé explicite pour source distante), les paramètres d'ingestion (dont la feuille Excel `sheet` pour préserver l'isolation multi-feuilles), la configuration canonique des étapes et la version de schéma du pipeline. Aucun secret (`token`, en-tête sensible) n'entre dans le fingerprint ni dans les métadonnées persistées.

## Justification

L'Option A préserve l'architecture en couches définie dans `DEMARCHE-REFACTORISATION.md`, élimine définitivement tout cache parallèle ou `pickle`, et rend la reproductibilité et l'invalidation de `Pipeline` trivialement testables.

## Conséquences positives

- Respect intégral de la matrice des dépendances (`kadi.processing` -> `kadi.io`, `kadi.errors` uniquement).
- Un seul magasin SQLite partagé (`kadi.cache.CacheStore`), zéro `pickle`.
- Invalidation fiable par contenu de fichier et séparation garantie des feuilles Excel.

## Conséquences négatives et compromis

- Exige une classe adaptatrice légère dans `kadi.cache` (ou au point de composition) pour brancher `CacheStore` sur `Pipeline.run(..., cache=...)`.

## Impacts sur l'API, la configuration et la migration

- **API publique :** `PipelineCachePort` exposé dans `kadi.processing` ; paramètre `cache: PipelineCachePort | None = None` sur `Pipeline.run(...)`.
- **Contrats d'import (`import-linter`) :** interdire à `kadi.processing` d'importer `kadi.cache`, `kadi._http`, `kadi.config`, `kadi.weather`, `kadi.market`, `kadi.kidas` et `kadi._legacy`.
- **Dépendances (`pyproject.toml`, `uv.lock`) :** aucun changement.
- **Guide de migration (`docs/migration.md`) :** documenter la suppression de `kadi.kidas.Cache` et l'absence de reprise des anciens caches `pickle` (`ADR-0004`, décision `03`).

## Actions de suivi

- Implémenter `PipelineCachePort` et `Pipeline` dans le lot T10 (`kadi/processing/pipeline.py`).
- Ajouter l'adaptateur `CacheStore` et les tests d'intégration `UC-7` dans `tests/integrations/io_processing/test_uc7_pipeline_cache.py`.

## Références

- [ADR-0003](./ADR-0003-data-module-name.md)
- [CORE-CONTRACTS.md](../specifications/CORE-CONTRACTS.md)
- [processing-contracts.md](../specifications/contracts/processing-contracts.md)
- [03-decision-report-de-la-deserialisation-pickle.md](../process/phase-2/03-decision-report-de-la-deserialisation-pickle.md)
