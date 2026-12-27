# ADR-0010 - CHIRPS optional provider and unified `geo` extra (`D6`)

- **Statut :** Accepted
- **Date :** 2026-12-27
- **Décision liée :** `D6` (Gate Phase 4 ; succède à la politique transitoire Phase 3 de [ADR-0009](./ADR-0009-netcdf-and-optional-extras-phase3.md) lors des lots d'implémentation post-T1)
- **Décideur(s) :** Mainteneur (`@delsDin`)
- **Experts / consultations :** Avis agronome complémentaire à consigner si le mode d'accès CHIRPS v3.0 (COG quotidien `rnl` vs pentadaire/mensuel) est affiné avant T4
- **Exigences / UC concernés :** `FR-WE-12`, `FR-WE-13`, `FR-WE-23`, `FR-IO-30`, `FR-DA-36`, `CC-01`, `CC-04`, `CC-07`, `CC-08`, `CC-09`, `CC-10`, `UC-2`, `UC-9`

## Contexte

L'audit T0 (`docs/audit/phase-4/t0-audit-initial.md`, SHA `ec0af4a`) et les sondes en direct T1.1 (`2026-12-27T11:01-11:02Z`, `.kadi_venv`, Python `3.14.4`) ont établi les faits vérifiés suivants :

1. **Réorganisation CHC/UCSB et fin de CHIRPS v2.0 :**
   - L'URL legacy `https://data.chc.ucsb.edu/products/CHIRPS-2.0/africa_daily/tifs/p05` retourne `HTTP 404`.
   - L'arborescence officielle active est `https://data.chc.ucsb.edu/products/CHIRPS/` (`v2.0/` et `v3.0/`, `HTTP 200`).
   - La production de CHIRPS v2.0 s'achève fin décembre 2026 au profit de **CHIRPS v3.0** (publiée depuis `2025-01-01`, `60°N-60°S`).
   - En CHIRPS v3.0, aucun sous-ensemble `africa_daily` n'existe : les produits quotidiens (`v3.0/daily/final/rnl/` et `sat/`) sont uniquement globaux (`13,48 MiB`/jour en GeoTIFF, `18,43 MiB`/jour en COG `Accept-Ranges: bytes`, `3 457,45 MiB`/an en NetCDF `byYear`).
   - Le `README-CHIRPSv3.0.txt` officiel fixe la disponibilité des données **Final** à la **troisième semaine du mois suivant** (`~21 jours`, et non `15 jours`), et `v3.0/daily/readme.txt` rappelle que les valeurs quotidiennes `rnl` combinent les totaux pentadaires CHIRPS avec la désagrégation temporelle journalière ERA5.
2. **Contraste avec Open-Meteo Archive (`ERA5`) :**
   - Une série quotidienne complète de 10 ans (`2015-01-01` au `2024-12-31`, `3 653` jours, `Tmin` + `Tmax` + `precip`) est récupérée en **1 requête HTTP**, **`5,19 s`** et **`102,99 KiB`** (`0,10 MiB`).
   - Licence Open-Meteo : données ERA5 sous CC BY 4.0, mais le tier hébergé gratuit est réservé aux usages non commerciaux (abonnement commercial ou auto-hébergement AGPLv3 requis pour un usage commercial). CHIRPS est dans le domaine public / CC BY 4.0.
3. **Empreinte des dépendances géospatiales mesurée dans `.kadi_venv` :**
   - `xarray` (`7,1 MiB`), `netCDF4` (`33,0 MiB`), `shapely` (`7,4 MiB`) sont encore dans `dependencies` de base (`~47,5 MiB`) malgré leur import paresseux (`ADR-0009`).
   - `rioxarray` (`0,3 MiB`), `rasterio` (`115,4 MiB`) et son transitif `pyproj` (`33,1 MiB`) (`~148,8 MiB`) ne sont utilisés que par `kadi/_sources/chirps.py` et figurent actuellement sous l'extra `geospatial`.
4. **Indépendance de SoilGrids :**
   - L'API ISRIC SoilGrids v2.0 (`https://rest.isric.org/soilgrids/v2.0/classification/query`, CC BY 4.0) renvoie un JSON léger (`198 B`, latence mesurée `9,15 s`) sans aucune dépendance géospatiale.

## Problème à résoudre

Quelle place donner à CHIRPS, à SoilGrids et aux dépendances géospatiales (`xarray`, `netCDF4`, `shapely`, `rioxarray`, `rasterio`) dans KadiPy v2.0.0 afin de préserver une installation de base légère, fiable hors ligne et conforme aux exigences `FR-WE-12`, `FR-WE-13`, `FR-WE-23`, `FR-IO-30`, `FR-DA-36`, `CC-01` et `CC-07` ?

## Options examinées

1. **Option `D6-A` :** Conserver CHIRPS v3.0 comme source historique principale/mixte par défaut derrière l'extra `geo`.
   - *Rejetée :* impose un coût réseau disproportionné sur les parcours standards (`3 650` accès ou plusieurs gigaoctets sur 10 ans) et expose tous les utilisateurs par défaut aux indisponibilités CHC.
2. **Option `D6-B` :** Retirer complètement le connecteur CHIRPS en ligne de KadiPy v2.0.0 et alléger l'extra `geo` à `xarray`, `netCDF4` et `shapely`.
   - *Non retenue :* supprime la source satellitaire calibrée station CHIRPS et imposerait une demande de changement retirant `FR-WE-12`, `FR-WE-13` et `FR-WE-23`.
3. **Option `D6-C` (retenue) :** Faire d'**Open-Meteo** la source météo par défaut en v2.0.0, et isoler **CHIRPS v3.0** comme fournisseur strictement optionnel (activé uniquement sur demande explicite) derrière un extra unifié **`geo`**, sans aucun repli silencieux ; séparer strictement **SoilGrids** hors de l'extra `geo`.

## Décision

**Décision acceptée :** Option **`D6-C`**, nom d'extra unifié **`geo`**, séparation stricte de **SoilGrids**.

1. **Source par défaut (`kadi.weather`) :** Open-Meteo est la source par défaut pour les prévisions et l'historique quotidien en KadiPy v2.0.0. Les parcours standards ne nécessitent ni l'extra `geo` ni aucun appel CHIRPS.
2. **Fournisseur CHIRPS optionnel (`FR-WE-12`, `FR-WE-13`, `FR-WE-23`) :**
   - CHIRPS (ciblant CHIRPS v3.0 officiel `https://data.chc.ucsb.edu/products/CHIRPS/v3.0/`) est activé uniquement lorsque l'utilisateur le demande explicitement (ex. `source="chirps"` ou fusion explicite documentée dans `weather-contracts.md`).
   - Les dates non publiées selon le délai officiel Final (troisième semaine du mois suivant) sont **exclues et signalées** dans le résultat/rapport, jamais comblées par zéro ni remplacées silencieusement par Open-Meteo.
   - En cas d'indisponibilité CHIRPS sur une demande explicite `source="chirps"`, lever `SourceUnavailableError` sans repli silencieux (`CC-01`). En mode fusion explicite, la source retenue est tracée jour par jour (`FR-WE-23`) et les dates non publiées/absentes sont signalées explicitement.
3. **Extra optionnel unifié `geo` :**
   - L'extra optionnel unique est nommé **`geo`** (remplaçant `geospatial` lors des lots d'implémentation post-T1, en cohérence avec `FR-IO-30`, `FR-DA-36` et `FR-WE-13`).
   - Périmètre de `kadipy[geo]` : `xarray>=2023.1`, `netCDF4>=1.6`, `shapely>=2.0`, `rioxarray>=0.14`, `rasterio>=1.3` (à retirer de `[project.dependencies]` uniquement lors du lot d'implémentation autorisé post-T1, jamais pendant T1).
   - Tous ces paquets restent **strictement importés paresseusement** (`CC-07`). En cas d'absence à l'appel, lever `ConfigurationError(..., key=<pkg>, extra="geo")`.
4. **Séparation stricte de SoilGrids :**
   - SoilGrids ne dépend d'aucun paquet de l'extra `geo`. Il repose exclusivement sur `kadi._http` (`CC-08` à `CC-10`) et `kadi.cache.CacheStore`.
   - Aucun fallback silencieux vers `"ferrugineux"` n'est autorisé en cas d'indisponibilité SoilGrids (`CC-01`) ; toute valeur de sol explicite ou par défaut doit être demandée et tracée dans la provenance.
5. **Transition contrôlée depuis `ADR-0009` :**
   - Aucun changement n'est appliqué à `pyproject.toml`, `uv.lock`, `kadi/io/netcdf.py` ou `kadi/processing/normalize.py` durant T1.
   - La bascule effective de `geospatial` vers `geo` (dans `pyproject.toml`, `kadi/io/netcdf.py`, `kadi/processing/normalize.py`, CI et leurs tests) sera réalisée dans un lot d'implémentation dédié post-T1, moment auquel `ADR-0009` portera la mention `Superseded by ADR-0010`.

## Matrice cible des extras (à appliquer post-T1)

| Dépendance | Groupe cible | Fonctionnalité consommatrice | Import paresseux | Erreur si absente | Tests requis |
|---|---|---|---|---|---|
| `xarray`, `netCDF4` | `extra="geo"` | `kadi.io.read_netcdf`, `write_netcdf`, lecture NetCDF CHIRPS | Oui (`CC-07`) | `ConfigurationError(key="xarray" \| "netCDF4", extra="geo")` | Avec `geo` + blocage d'import sans `geo` |
| `shapely` | `extra="geo"` | `kadi.processing.add_geometry` (validation `DE-1` réalisée en Python pur sans `shapely`) | Oui (`CC-07`) | `ConfigurationError(key="shapely", extra="geo")` | Avec `geo` + blocage d'import sans `geo` |
| `rioxarray`, `rasterio` | `extra="geo"` | `kadi.weather.providers.chirps` (rasters/COGs CHIRPS) | Oui (`CC-07`) | `ConfigurationError(key="rioxarray" \| "rasterio", extra="geo")` | Avec `geo` + blocage d'import sans `geo` |
| `xlrd<2.0` | `extra="xls"` | `kadi.io.read_excel` (`.xls` uniquement, inchangé) | Oui (`CC-07`) | `ConfigurationError(key="xlrd", extra="xls")` | Job CI `Excel optional extra` |
| SoilGrids (`kadi._http`) | Base (0 extra) | `kadi.weather.providers.soilgrids` | Oui (`CC-07`) | `SourceUnavailableError` si indisponible (`CC-01`) | Transport simulé + cache `CacheStore` |

## Conséquences

### Positives
- Allègement de l'installation de base d'environ **`47,5 MiB`** (`xarray`, `netCDF4`, `shapely` déplacés vers `geo`) tout en gardant `rioxarray`/`rasterio` (`~148,8 MiB`) hors de la base.
- Parcours météo standards rapides (`~5,2 s` / `103 KiB` sur 10 ans via Open-Meteo), 100 % sur `kadi._http`, sans dépendre de CHIRPS.
- Conformité conservée avec `FR-WE-12`, `FR-WE-13`, `FR-WE-23`, `FR-IO-30` et `FR-DA-36` sans réécriture d'`EXIGENCE.md`.
- SoilGrids découplé de la pile géospatiale et débarrassé de son fallback silencieux.

### Négatives et compromis
- L'extra `geo` reste lourd (`~196,3 MiB`) tant qu'il inclut `rioxarray`/`rasterio` pour CHIRPS.
- L'implémentation de CHIRPS v3.0 en T4 devra gérer proprement le coût réseau des produits globaux (plages bornées, cache local et éventuellement COG/HTTP Range ou fichiers mensuels/pentadaires) et documenter le mode de transport par rapport à `kadi._http`.
- La documentation utilisateur devra mentionner explicitement la limite non commerciale du tier hébergé gratuit d'Open-Meteo (et l'option d'auto-hébergement / clé commerciale).

## Impacts sur les lots et la CI

- **T1 :** `D6` est acceptée par le mainteneur (`2026-12-27`, avec suivi agronome maintenu ouvert sur le mode d'accès CHIRPS v3.0 avant T4). Les lots fonctionnels restent conditionnés par la fusion de T1, par l'ouverture, l'approbation formelle et l'application effective dans les documents normatifs des demandes de changement requises par chaque lot (`DC-WE-01` à `DC-WE-05`, actuellement `not_opened` / `not_applied`), ainsi que par les suivis d'experts des lots concernés.
- **Post-T1 (T4 / migration `geo`) :** mise à jour coordonnée de `pyproject.toml`, `uv.lock`, `kadi/io/netcdf.py`, `kadi/processing/normalize.py`, `.github/workflows/tests.yml` (matrice avec et sans `kadipy[geo]`) et tests associés.

## Références

- `docs/audit/phase-4/t0-audit-initial.md`
- `docs/audit/phase-4/weather-dependency-map.md`
- `docs/audit/phase-4/t1-decisions-and-contracts-review.md`
- `docs/adr/ADR-0009-netcdf-and-optional-extras-phase3.md`
- CHC/UCSB CHIRPS v3.0 official documentation: `https://data.chc.ucsb.edu/products/CHIRPS/v3.0/README-CHIRPSv3.0.txt` and `https://data.chc.ucsb.edu/products/CHIRPS/v3.0/daily/readme.txt` (verified `2026-12-27T11:02Z`)
- Funk, C., Peterson, P., Landsfeld, M., et al. (2015). *The climate hazards infrared precipitation with stations - a new environmental record for monitoring extremes*. Scientific Data, 2, 150066.
- CHIRPS3 Data Repository: `doi:10.15780/G2JQ0P` (2025).
- ISRIC SoilGrids v2.0 (CC BY 4.0): `https://rest.isric.org/soilgrids/v2.0/docs`
