# Cartographie des dépendances de `kadi.weather` (Phase 4 - T0)

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 (`delsDin/kadipy`) |
| Branche d'audit | `docs/phase4-t0-weather-audit` |
| SHA complet audité | `ec0af4ad459c4cd08ce191d9972d6f1e1fa05c49` (`ec0af4a`) |
| Date UTC | `2026-12-27` |
| Contrats `import-linter` vérifiés | 5/5 `KEPT` (43 fichiers analysés, 85 dépendances) |

---

## 1. Graphe réel des dépendances (état audité sur `ec0af4a`)

```mermaid
flowchart TD
    root["kadi.__init__ (PEP 562 lazy)"] -. "lazy Weather / WeatherSession" .-> ws["kadi.weather.session"]
    winit["kadi.weather.__init__ (eager)"] --> ws
    winit --> wloc["kadi.weather.location"]
    winit --> wdata["kadi.weather.data"]
    winit --> wphen["kadi.weather.phenology"]
    winit --> whyd["kadi.weather.hydrology"]
    winit --> wrisk["kadi.weather.risk"]

    ws --> wloc
    ws --> wdata
    ws --> wphen
    ws --> whyd
    ws --> wrisk
    ws --> lcfg["kadi._legacy.config"]

    wloc --> lcfg
    wloc --> kexc["kadi.exceptions"]

    wdata --> wloc
    wdata --> lcfg
    wdata --> lcache["kadi._legacy.cache"]
    wdata --> kexc
    wdata -. "lazy _fetch_forecast" .-> s_om["kadi._sources.open_meteo"]
    wdata -. "lazy _fetch_historical" .-> s_ch["kadi._sources.chirps"]
    wdata -. "lazy _fetch_*" .-> u_net["kadi._utils.network"]

    wphen --> wloc
    wphen --> kexc

    whyd --> wloc
    whyd --> kexc
    whyd -. "lazy _resolve_soil" .-> s_sg["kadi._sources.soilgrids"]

    wrisk --> wloc
    wrisk --> kexc

    s_om --> lcfg
    s_om --> kexc
    s_ch --> lcfg
    s_ch --> kexc
    u_net --> kexc
    lcache --> lcfg
    lcache --> kexc

    mkt["kadi.market (duck typing)"] -. "runtime attr rain_prob / drought" .-> ws
    mkt --> lcfg
    mkt --> s_wfp["kadi._sources.wfp_client"]
    mkt --> s_fx["kadi._sources.exchange_client"]
```

---

## 2. Classification des dépendances internes de `kadi.weather`

| Dépendance interne | Fichier(s) appelant(s) dans `weather` | Moment du chargement | Partagée avec `kadi.market` ? | Rôle actuel | Action cible (post-T0) |
|---|---|---|---|---|---|
| `kadi._legacy.config` | `location.py`, `data.py`, `session.py` (+ transitivement `open_meteo.py`, `chirps.py`, `_legacy/cache.py`) | **Import** (`top-level`) | **Oui** (`market/__init__.py`, `data_ingestion.py`, `decision_support.py`, `logistics.py`, `pricing.py`, `_cache.py`, `wfp_client.py`, `exchange_client.py`) | `CONFIG["weather"]`, URLs Open-Meteo et CHIRPS | Remplacer dans `kadi.weather` par `kadi.config.Settings` ; **préserver `kadi._legacy` jusqu'en Phase 5** |
| `kadi._legacy.cache` | `data.py` (`get_connection`, `init_db`) | **Import** (`top-level`), exécuté dans `WeatherLoader.__init__` | Indirecte (tests `test_cache.py`, `_legacy` partagé) | SQLite global `~/.kadi/cache.db` (table `weather_data` + `cache_metadata`) | Remplacer dans `kadi.weather` par `kadi.cache.CacheStore` (TTL par appel, sérialisation sûre) ; **préserver `kadi._legacy` jusqu'en Phase 5** |
| `kadi.exceptions` | `location.py`, `data.py`, `phenology.py`, `hydrology.py`, `risk.py` (+ `_sources`, `_utils`) | **Import** (`top-level`) | **Oui** (tout `kadi.market` et `_sources`) | `LocationError`, `OfflineError`, `DataError`, `CropError`, `ValidationError`, `SourceError` | Migrer `kadi.weather` vers `kadi.errors` (`ValidationError`, `DataError`, `SourceUnavailableError`, `ConfigurationError`) ; **préserver `kadi/exceptions.py` jusqu'en Phase 5** |
| `kadi._sources.open_meteo` | `data.py` (`_fetch_forecast`, `_fetch_historical`) | **Paresseux** (à l'appel) | Non (météo uniquement) | Appels `requests.get` Open-Meteo forecast/archive | Remplacer par `kadi.weather.providers.open_meteo` sur `kadi._http.HttpClient` |
| `kadi._sources.chirps` | `data.py` (`_fetch_historical`) | **Paresseux** (à l'appel) | Non (météo uniquement) | Téléchargement `urllib.request.urlopen` `.tif.gz` + `rioxarray`/`rasterio`/`xarray` | Soumis à la **porte `D6`** ; si conservé, migrer vers `kadi.weather.providers.chirps` + `kadi._http` + extra géospatial |
| `kadi._sources.soilgrids` | `hydrology.py` (`_resolve_soil`) | **Paresseux** (mais appelé dans `Hydrology.__init__` si `soil_type=None`) | Non (météo uniquement) | Appels `requests.get` SoilGrids + cache JSON `~/.kadi/soilgrids_cache.json` + fallback statique `"ferrugineux"` | Auditer et migrer vers `kadi.weather.providers.soilgrids` sur `kadi._http` + `kadi.cache.CacheStore`, sans fallback silencieux |
| `kadi._utils.network` | `data.py` (`_fetch_forecast`, `_fetch_historical`) | **Paresseux** (à l'appel) | Non (aucun consommateur `market` ; `wfp_client`/`soilgrids` ont leur propre boucle retry) | `fetch_with_retry` (`time.sleep` constant, sans backoff exponentiel ni HTTPS strict) | Remplacer par `kadi._http.HttpClient` (`CC-08`, `CC-09`, `CC-10`) |
| `kadi._utils.coordinates` | Aucun appelant dans `kadi/` | Jamais importé | Non (0 consommateur en production, 0 % couvert) | `BENIN_CITIES`, `normalize_location` | Conserver intact en T0 ; candidat au retrait coordonné après vérification des tests/exemples |
| `kadi.config`, `kadi.cache`, `kadi._http`, `kadi.errors`, `kadi._types` | **Aucun import actuel dans `kadi/weather/`** | Non utilisés | N/A (socle v2 `quality_validated`) | Socle v2 prêt (`Settings`, `CacheStore`, `HttpClient`, `KadiError`, `ProvenanceEntry`, `RainForecast`, `RainProbabilityResult`) | Cible d'intégration obligatoire pour `kadi.weather` v2.0.0 |

---

## 3. Consommateurs externes à `kadi.weather`

| Consommateur | Fichier et lignes | Type de couplage | Point d'attention pour Phase 4 |
|---|---|---|---|
| API racine `kadi` | `kadi/__init__.py` (L46, L136) | Export paresseux `Weather` + alias transitoire `WeatherSession` | Conserver `Weather` en lazy export (`CC-07`) ; retirer `WeatherSession` lors de la migration Phase 4 (ADR-0004) |
| `kadi.market` (façade) | `kadi/market/__init__.py` (L137, L220, L242, L610-645) | Duck typing (aucun import statique ; contrat `import-linter` `weather-and-market-independence` = `KEPT`) | Appelle `weather.rain_prob(days=ahead, min_mm=1.0)` (ou repli `rain_probability(days_ahead=...)`) et `weather.drought(...)` (ou `drought_index(...)`) ; s'attend à un `dict` en v1.2 -> **coordination requise** avec `RainForecast` (`RainProbabilityResult`) et tests `tests/test_market/test_market_integration.py` (L466-518) |
| `kadi.market.logistics` | `kadi/market/logistics.py` (L98-110, L188, L291) | Duck typing (`_rain_prob(self.weather)`) | Appelle `rain_prob(days=days_ahead)` puis lit `resultat["tomorrow"]` (avec repli silencieux en cas d'erreur) ; devra consommer `RainForecast` en Phase 5 (`FR-MA-39`) |
| `kadi.market` (config bbox) | `kadi/market/__init__.py` (L35-38) | Lit `CONFIG["weather"]["gps_validation_bbox"]` | Ne pas supprimer cette clé de `kadi._legacy.config` tant que `kadi.market` n'est pas migré en Phase 5 |
| Notebooks d'exemples | `examples/weather/{00_session,01_data,02_hydrology,03_location,05_phenology,06_risk}.ipynb` | Imports directs (`kadi.weather.*`, `kadi.exceptions.LocationError`) | Hors périmètre Phase 4 (reconstruction planifiée en Phase 6) |
| Tests sécurité transverses | `tests/security/test_core_security.py`, `tests/security/{io,processing}/*` | Vérifient que `kadi`, `core`, `io`, `processing` n'importent jamais `kadi.weather` | À maintenir verts |

---

## 4. Cartographie des dépendances externes (liées à `kadi.weather` et à `D6`)

Mesure effectuée dans `.kadi_venv` (Python `3.14.4`, `uv.lock` résolu à 93 paquets) :

| Paquet | Déclaration `pyproject.toml` | Version verrouillée `.kadi_venv` | Taille installée approx. | Importé par `weather` / `_sources` ? | Moment de l'import | Fonctionnalité concernée | Impact sur l'installation minimale (`D6`) |
|---|---|---|---:|---|---|---|---|
| `pandas` | `dependencies` (base) | `3.1.2` | `41,8 MiB` | Oui (`data`, `phenology`, `hydrology`, `risk`, `session`, `chirps`) | Import | Séries temporelles et tableaux | Cœur obligatoire |
| `numpy` | `dependencies` (base) | `2.5.5` | `50,3 MiB` | Oui (`data`, `phenology`, `hydrology`, `risk`) | Import | Calculs vectorisés | Cœur obligatoire |
| `scipy` | `dependencies` (base) | `1.18.1` | `106,7 MiB` | Oui (`risk.py` -> `scipy.stats`) | **Import** (`risk.py` L12) | SPI (`gamma.fit`, `gamma.cdf`, `norm.ppf`) | Cœur (également utilisé en `processing` / `market`) ; à charger paresseusement si souhaité pour accélérer l'import |
| `requests` | `dependencies` (base) | `2.34.2` | `0,2 MiB` | Oui (`open_meteo.py`, `soilgrids.py`) | Paresseux (via `_sources`) | Transport HTTP legacy | Remplacé par `kadi._http` (basé sur `requests`) |
| `xarray` | `dependencies` (base) | `2026.12.0` | `7,1 MiB` | Oui (`chirps.py` L154, L189) | Paresseux | Ouverture/découpage rasters CHIRPS (+ `kadi.io.netcdf`) | **Candidat extra `geo` (`D6`)** ; déjà gardé paresseusement dans `kadi.io.netcdf` (`ADR-0009`) |
| `netCDF4` | `dependencies` (base) | `1.7.5.1.post1` | `33,0 MiB` | Non utilisé par `weather` (uniquement `kadi.io.netcdf`) | Paresseux (`kadi.io.netcdf`) | Backend NetCDF | **Candidat extra `geo` (`D6`)** |
| `shapely` | `dependencies` (base) | `2.2.0` | `7,4 MiB` | Non utilisé par `weather` (uniquement `kadi.processing.normalize.add_geometry`) | Paresseux (`normalize.py`) | Points géométriques WGS84 | **Candidat extra `geo` (`D6`)** |
| `rioxarray` | `optional-dependencies.geospatial` | `0.25.2` | `0,3 MiB` | Oui (`chirps.py` L108) | Paresseux | Accessor `.rio.clip_box()` et `.rio.to_raster()` CHIRPS | Déjà optionnel (`geospatial`) ; lève `SourceError` au lieu de `ConfigurationError` (`FR-WE-13`) |
| `rasterio` | `optional-dependencies.geospatial` | `1.5.2` | `115,4 MiB` | Oui (`chirps.py` via `engine="rasterio"`) | Paresseux | Backend GDAL/GeoTIFF CHIRPS | Déjà optionnel (`geospatial`), plus gros binaire natif (`115,4 MiB` + `pyproj` `33,1 MiB` transitif) |
| `pyproj` | Transitif (`rioxarray`/`rasterio`) | `3.8.0` | `33,1 MiB` | Transitif CHIRPS | Paresseux | Projections CRS pour `rioxarray` | Retiré de la base avec l'extra géospatial |

**Empreinte géospatiale cumulée mesurée :**
- Paquets actuellement dans `dependencies` de base candidats à l'extra `geo` (`xarray` + `netCDF4` + `shapely`) : **~47,5 MiB**.
- Paquets actuellement dans l'extra `geospatial` (`rioxarray` + `rasterio` + `pyproj` transitif) : **~148,8 MiB**.
- Total pile géospatiale complète : **~196,3 MiB**.

---

## 5. Architecture cible de dépendances (rappel des contrats `import-linter`)

À l'issue de la Phase 4 (sans modification des contrats en T0) :
- `kadi.weather` importera exclusivement parmi les modules internes : `kadi.errors`, `kadi.config`, `kadi.cache`, `kadi._http`, `kadi._types` (et `kadi.io` uniquement si requis par un export/lecture explicite).
- `kadi.weather` n'importera plus aucun module de `kadi._legacy`, `kadi.exceptions`, `kadi._sources` ni `kadi._utils`.
- L'indépendance bidirectionnelle `kadi.weather <-> kadi.market` (`import-linter` contrat 2) reste stricte via `kadi._types.RainForecast`.
- Les fichiers `kadi/_legacy/`, `kadi/_sources/{wfp_client,exchange_client}.py` et `kadi/exceptions.py` restent en place jusqu'à la migration de `kadi.market` en Phase 5.
