# Plan T4 - CHIRPS, SoilGrids et dépendances géospatiales

**Projet :** KadiPy v2.0.0
**Branche cible :** `refactor/v2.0.0`
**Phase :** Phase 4 - `kadi.weather`
**Lot :** T4
**Périmètre :** fournisseur CHIRPS, fournisseur SoilGrids, extra géospatial `geo`, dépendances et tests associés.

## 1. Objectif du lot

Compléter la couche d'accès aux données météorologiques et pédologiques de `kadi.weather` en intégrant :

1. CHIRPS v3.0 comme source pluviométrique complémentaire et explicitement optionnelle.
2. SoilGrids comme source distincte de propriétés pédologiques.
3. Un extra d'installation géospatial nommé `geo`, sans rendre ces dépendances obligatoires pour l'usage météorologique standard.
4. Une architecture de fournisseurs testable, avec imports paresseux des dépendances optionnelles et erreurs de configuration explicites.
5. Une traçabilité cohérente des sources, de leurs versions, des dates, des unités et des limites de disponibilité.

Ce lot ne doit pas transformer CHIRPS ou SoilGrids en dépendances implicites de `Weather`. Open-Meteo reste la source par défaut. CHIRPS est activé explicitement. SoilGrids demeure un service distinct, sollicité uniquement par les opérations qui ont besoin de propriétés du sol.

## 2. État de référence et décisions à respecter

### 2.1 Décisions déjà approuvées

| Sujet | Décision applicable à T4 |
|---|---|
| Source météo par défaut | Open-Meteo |
| CHIRPS | CHIRPS v3.0, source explicite et optionnelle |
| Installation CHIRPS | Dépendances géospatiales regroupées dans l'extra `geo` |
| SoilGrids | Fournisseur séparé ; ne dépend pas de l'extra `geo` pour son accès HTTP |
| Précipitations manquantes | `NaN`, jamais remplacé par `0.0` |
| Jour sec observé | `0.0 mm` |
| Interpolation | 1 à 3 jours uniquement pour les températures, entre observations valides |
| Construction de `Weather` | Aucun accès réseau ni résolution distante pendant la construction |
| Imports | Dépendances optionnelles importées paresseusement |
| Géométrie administrative du Bénin | Contrat T2 : frontière ADM0 et test de localisation en Python pur, sans dépendance à Shapely |

La décision CR-0003 / DC-WE-05 est approuvée et appliquée sur le plan normatif. T4 doit implémenter cette politique dans ses flux de données ; il ne doit pas rouvrir la décision.

### 2.2 Décisions d'architecture déjà actées

- D6-C : Open-Meteo est le fournisseur standard ; CHIRPS v3.0 est une source optionnelle, accessible derrière l'extra `geo`.
- SoilGrids reste séparé de CHIRPS et ne doit pas être rendu dépendant de `geo` pour les appels HTTP.
- ADR-0010 est accepté par le mainteneur.
- Le nom de l'extra cible est `geo`, et non `geospatial`.
- Les contrats T1 distinguent les responsabilités des fournisseurs, des séries météorologiques et de la façade `Weather`.
- Le protocole `RainForecast` de `kadi._types` doit rester indépendant de `kadi.weather`. `kadi.market` et `kadi.weather` ne doivent pas s'importer mutuellement.

### 2.3 État de référence après clôture de T3

Le lot T3 est intégré à `refactor/v2.0.0` par la fusion de la PR #358 et la synchronisation documentaire de la PR #359 :

- **PR T3 :** [#358 - feat(weather): implement Open-Meteo provider and daily weather series](https://github.com/delsDin/kadipy/pull/358) (`9a12bc43d9e7416b8e63b1adf8bb84c6c3ca2962`, tête revue `502ecd8e1af7d688989e733682631be3e6ed366b`).
- **Synchronisation clôture T3 :** PR #359 fusionnée dans `refactor/v2.0.0` au commit `50dd014` (base effective de la branche `feat/phase4-t4-chirps-soilgrids-geo`).
- **CI rapportée par les PR T3 :** Tests, Quality et Secrets Scan terminés avec succès.

Le périmètre T3 intégré comprend notamment `OpenMeteoProvider` (Forecast et ERA5 Archive), les protocoles fournisseurs, `WeatherSeries`, la validation et la construction des séries journalières, l'interpolation bornée des températures, la conservation des précipitations manquantes en `NaN`, le cache et les tests associés.

**Limite transférée à T4 :** `FR-WE-23` reste explicitement partielle. T3 fournit le contrat et la fusion préparatoire des séries, mais ne réalise pas la fusion réelle Open-Meteo + CHIRPS v3.0. Cette intégration relève de T4 et ne doit pas être présentée comme déjà implémentée.

**Porte d'entrée T4 :** le prérequis de fusion de T3 est satisfait. T4 peut commencer dans le périmètre défini par ce plan. Avant l'implémentation, vérifier le SHA effectivement présent dans la branche `refactor/v2.0.0` et l'état réel des fichiers concernés.

### 2.4 Réserves à conserver ouvertes

- `G4 / DE-3` : source et gouvernance des nomenclatures de cultures, contenants et poids de référence.
- `QU-5` : gouvernance et processus de mise à jour des tables de référence.
- `SPEC-006` : ambiguïtés CC-01, CC-02 et FR-DA-30.
- `D7` : décision relative au modèle de prévision des prix, réservée à la Phase 5.
- `DC-WE-03` et `DC-WE-04` : ne pas les considérer approuvées ou appliquées sans leur décision formelle respective.
- Consultations externes prévues (agronome/climatologue, conseiller de terrain et formateur) : ne pas les déclarer réalisées sans preuve.

Le lot T4 ne doit ni résoudre implicitement ces réserves ni modifier leur statut documentaire.

## 3. Périmètre fonctionnel

### 3.1 CHIRPS v3.0

CHIRPS doit fournir une source pluviométrique complémentaire, sélectionnée explicitement par l'appelant ou par une configuration explicite du fournisseur.

Responsabilités attendues :

- récupérer les données CHIRPS v3.0 pour une zone et une période demandées ;
- gérer les coordonnées, la résolution spatiale, les dates et les unités selon le contrat documenté ;
- extraire ou agréger les valeurs correspondant au point ou à la zone demandé(e), selon les opérations réellement prévues par les contrats ;
- convertir les résultats vers le schéma journalier commun utilisé par `WeatherSeries` ;
- préserver les valeurs manquantes sous forme de `NaN` ;
- conserver la provenance de la source et les métadonnées de récupération ;
- normaliser les erreurs réseau, HTTP, format, coordonnées et dépendances manquantes.

CHIRPS ne doit pas remplacer Open-Meteo par défaut. Il ne doit pas être sollicité automatiquement pour compléter une réponse Open-Meteo, sauf contrat explicite de fusion et stratégie de sélection documentée.

### 3.2 SoilGrids

SoilGrids v2.0 fournit la classification pédologique WRB consommée par les composants hydrologiques (`FR-WE-53`, arbitrage T4.0 `2A` / `2B-1`), et non des observations météorologiques.

Responsabilités attendues :

- isoler les appels SoilGrids dans `SoilGridsProvider` (implémentant le protocole `SoilProvider.fetch_soil_class(location, *, ttl_s=31_536_000.0) -> tuple[SoilClass, ProvenanceEntry]`) sur `GET https://rest.isric.org/soilgrids/v2.0/classification/query` ;
- valider la localisation `Location` (sans validation de profondeur arbitraire, la route `classification/query` retournant `wrb_class_name` et `wrb_class_probability` au niveau du profil WRB) ;
- normaliser le groupe WRB retourné vers l'un des 4 `SoilClass` KadiPy via la table immuable exhaustive des 32 groupes WRB `WRB_TO_SOIL_CLASS` (`Acrisol` -> `ferruginous`, `Luvisol` -> `loamy`, etc.) ;
- rejeter explicitement toute absence de classe ou groupe WRB non reconnu par `SourceUnavailableError(source="soilgrids")` sans jamais revenir silencieusement à `"ferruginous"` ;
- distinguer une erreur réseau/HTTP d'une réponse JSON mal formée ou d'un groupe WRB non mappé ;
- mettre en cache localement (TTL 365 jours, `namespace="weather.soilgrids"`, `schema_version="weather.soilgrids.v1"`) et tracer la provenance ;
- conserver la possibilité d'injecter un client HTTP factice (`HttpRequester`) ou un `SoilProvider` factice dans les tests.

SoilGrids ne doit pas être chargé lors de `Weather()` ni lors de l'import de `kadi.weather`. Il ne doit être appelé qu'au moment où une opération nécessitant la classe de sol est explicitement exécutée.

### 3.3 Dépendances géospatiales

Conformément à `ADR-0010` (`Accepted`) et à l'arbitrage T4.0 `1A`, l'extra optionnel unifié `geo` regroupe l'ensemble de la pile géospatiale et NetCDF optionnelle (`xarray>=2023.1`, `netCDF4>=1.6`, `shapely>=2.0`, `rioxarray>=0.14`, `rasterio>=1.3`), en remplacement de l'ancien extra `geospatial`. La mention historique de « T5 NetCDF » renvoyait au lot Phase 3 T5 (`kadi.io.netcdf`, déjà fusionné avec imports paresseux), distinct du lot Phase 4 T5 (phénologie / degrés-jours, sans dépendance NetCDF).

Le lot réalise notamment :

- l'inventaire complet des usages réels de `rioxarray`, `rasterio`, `shapely`, `xarray` et `netCDF4` dans le dépôt ;
- le retrait de `xarray`, `netCDF4` et `shapely` de `[project.dependencies]` (réduction d'environ `47,5 MiB` sur l'installation de base) ;
- le renommage de `geospatial` en `geo` dans `pyproject.toml`, `uv.lock`, `kadi/io/netcdf.py`, `kadi/processing/normalize.py`, `kadi/weather/providers.py`, les workflows CI et la documentation d'installation ;
- le basculement du statut d'`ADR-0009` à `Superseded by ADR-0010` ;
- la conservation de `SoilGridsProvider` hors de l'extra `geo` (HTTP JSON pur) ;
- la synchronisation de `pyproject.toml` et `uv.lock` dans le même changement ;
- l'ajout d'un job CI bloquant `tests-no-geo` validant l'installation minimale sans `geo`.

**Point de vigilance :** la frontière administrative ADM0 du Bénin (contrat T2) reste en Python pur sans Shapely ; `shapely` reste disponible uniquement via `kadipy[geo]` pour `kadi.processing.add_geometry` (`FR-DA-36`).

## 4. Architecture cible et responsabilités

L'architecture doit prolonger les abstractions T3 sans créer de dépendance circulaire.

### 4.1 Fournisseurs

| Composant logique | Responsabilité | Dépendance |
|---|---|---|
| `OpenMeteoProvider` | Source météo standard | HTTP |
| `ChirpsProvider` | Source pluviométrique optionnelle | HTTP + extra `geo` si nécessaire au décodage raster |
| `SoilGridsProvider` | Propriétés pédologiques | HTTP |
| `WeatherProvider` / protocoles associés | Contrats d'accès aux sources | Aucun couplage à une implémentation concrète |

Les noms définitifs des modules et classes doivent respecter les contrats T1/T3 et les conventions du dépôt. Toute nouvelle API publique doit être documentée et approuvée avant d'être figée.

### 4.2 Flux CHIRPS

Flux attendu, à adapter aux contrats effectivement approuvés :

1. L'appelant choisit explicitement CHIRPS.
2. Le fournisseur valide la période, les coordonnées et les paramètres.
3. Le fournisseur vérifie la disponibilité de l'extra `geo` avant de lancer le traitement raster.
4. La ressource CHIRPS v3.0 est récupérée via la couche HTTP commune du dépôt.
5. Le contenu est décodé et les valeurs spatiales sont extraites selon le contrat.
6. Les données sont converties en série journalière normalisée.
7. Les jours indisponibles restent `NaN`.
8. La provenance et les métadonnées de la source sont conservées.
9. Les erreurs sont converties vers les exceptions KadiPy prévues par le contrat.

Ne pas télécharger une archive ou une grille globale complète si le contrat et le service permettent un accès ciblé plus léger. Toute stratégie de lecture partielle doit être testée avec des fixtures représentatives.

### 4.3 Flux SoilGrids

1. Une opération hydrologique demande explicitement la classe de sol via `SoilGridsProvider.fetch_soil_class(location)`.
2. Le fournisseur valide la localisation `Location` et le paramètre `ttl_s`, puis consulte le cache (`namespace="weather.soilgrids"`, TTL 365 jours).
3. En cas de cache miss, il interroge `GET https://rest.isric.org/soilgrids/v2.0/classification/query?lon=...&lat=...` via `kadi._http`.
4. La réponse JSON est validée et le groupe WRB (`wrb_class_name`, avec repli ordonné sur `wrb_class_probability` si nécessaire) est normalisé vers un `SoilClass` via `WRB_TO_SOIL_CLASS`.
5. Le couple `(SoilClass, ProvenanceEntry)` est mis en cache et transmis au composant appelant.
6. Une absence de données ou un groupe WRB non mappé lève `SourceUnavailableError(source="soilgrids")` ; aucun repli silencieux vers `"ferruginous"` n'est autorisé.

Ne pas coupler SoilGrids au chargement de CHIRPS, à l'extra `geo` ou à l'initialisation de la façade `Weather`.

### 4.4 Couche HTTP et erreurs

- Réutiliser `kadi._http` et les mécanismes de réseau communs déjà établis ; ne pas créer un second client HTTP ad hoc.
- Respecter les timeouts, retries, limites de taille et règles de journalisation déjà définis.
- Ne jamais journaliser de secrets ou de données sensibles.
- Distinguer erreurs de transport, réponses HTTP non valides, données mal formées, coordonnées invalides et dépendance optionnelle absente.
- Utiliser les exceptions KadiPy prévues par les contrats. Une dépendance optionnelle absente doit produire une erreur de configuration/action explicite, et non un `ImportError` brut.

## 5. Plan d'exécution détaillé

### T4.0 - Vérification des prérequis et inventaire

**Objectif :** établir le point de départ réel avant toute modification.

Tâches :

- [x] Vérifier la fusion de T3 : PR #358 intégrée par le commit `9a12bc43d9e7416b8e63b1adf8bb84c6c3ca2962` et synchronisation PR #359 (`50dd014`) sur `refactor/v2.0.0`.
- [x] Vérifier les contrats T1/T3 et les décisions D6-C, ADR-0010 et CR-0003.
- [x] Inventorier les fichiers de `kadi/_sources/`, `kadi/weather/` et `kadi/_http`.
- [x] Inventorier tous les imports et usages de `rioxarray`, `rasterio`, `shapely`, `xarray` et `netCDF4`.
- [x] Identifier les dépendances réellement nécessaires à CHIRPS, SoilGrids et NetCDF/géométrie (`ADR-0010`, arbitrage `1A`).
- [x] Relever les tests existants de CHIRPS et SoilGrids, notamment ceux de `tests/weather/`.
- [x] Définir les fixtures et jeux de données de test locaux, reproductibles et de petite taille (GeoTIFF synthétiques en mémoire via `rasterio.io.MemoryFile` et charges JSON SoilGrids déterministes).
- [x] Produire une matrice dépendance -> module -> extra -> tests -> justification (`docs/audit/phase-4/t4-chirps-soilgrids-geo-validation.md`).

**Livrables :** inventaire des usages, matrice des dépendances, état de référence des tests.

**Critère de sortie :** aucun déplacement ou retrait de dépendance n'est effectué sans justification par les usages du dépôt.

### T4.1 - Contrats CHIRPS

**Objectif :** figer le contrat d'accès à CHIRPS v3.0.

Tâches :

- [x] Confirmer le produit CHIRPS v3.0 et les ressources officielles à utiliser (`final/rnl` GeoTIFF journalier `CHIRPS_V3_DAILY_RNL_URL`, arbitrage `3A`).
- [x] Définir les paramètres de requête : période (`start_date`, `end_date`), point `Location`, latence de publication (`availability_lag_days=21`), gardes `max_days_per_request=92` et `max_response_bytes=64 MiB`.
- [x] Définir précisément la sémantique des coordonnées et du système de référence (WGS84 `EPSG:4326`, rejet si hors emprise raster).
- [x] Définir la conversion des unités vers `precip_mm`.
- [x] Définir la représentation des jours absents (`unpublished_dates` / 404), des valeurs invalides (NoData / `<0.0` -> `NaN`) et des valeurs mesurées à zéro (`0.0 mm` conservé).
- [x] Définir le comportement pour les coordonnées hors couverture (`DataError`) et les périodes non disponibles (`unpublished_dates` dans `metadata`).
- [x] Définir les métadonnées de provenance minimales : source, produit/version, période, coordonnées, date de récupération UTC, `cache_hit`, `unpublished_dates`.
- [x] Définir les limites de téléchargement (`64 MiB`), de mémoire (décodage en mémoire `MemoryFile`, zéro `.tif` sur disque), de cache (JSON journalier `weather.chirps.v1`, TTL 365 j) et de fenêtre (`92` jours).
- [x] Ajouter ou mettre à jour les contrats et la matrice exigences/tests avant l'implémentation (`docs/specifications/contracts/weather-contracts.md`, `weather-requirements-tests-matrix.csv`).

**Livrable :** contrat CHIRPS documenté et traçable vers les exigences `FR-WE-10..16` et `FR-WE-20..24` concernées.

**Critère de sortie :** les entrées, sorties, unités, erreurs et règles de données manquantes sont non ambiguës.

### T4.2 - Conception du fournisseur CHIRPS

**Objectif :** isoler le transport, le décodage raster et la normalisation.

Tâches :

- [x] Définir le protocole ou l'interface concrète compatible avec les abstractions T3 (`WeatherProvider.fetch_history` + `fetch_merged_history` pour `FR-WE-23`).
- [x] Définir la séparation entre client HTTP (`_BaseHttpCachedProvider` / `kadi._http`), lecteur raster (`rasterio.io.MemoryFile`) et conversion en série journalière (`build_weather_series`).
- [x] Prévoir l'injection du transport (`client: HttpRequester`) et des ressources de test (`today_utc`, `cache`).
- [x] Charger les bibliothèques géospatiales uniquement au moment où le traitement concerné est demandé (`_import_rasterio()`).
- [x] Vérifier l'absence d'import géospatial obligatoire lors de `import kadi` et `import kadi.weather`.
- [x] Prévoir une erreur explicite et documentée si l'extra `geo` est absent (`ConfigurationError(key="rasterio", extra="geo")` avant tout appel HTTP).
- [x] Éviter tout couplage direct entre `ChirpsProvider` et `SoilGridsProvider`.

**Livrable :** conception technique du fournisseur, validée avant codage.

### T4.3 - Implémentation CHIRPS v3.0

**Objectif :** rendre CHIRPS utilisable comme source explicitement sélectionnée.

Tâches :

- [x] Implémenter la récupération via la couche HTTP commune (`kadi._http.HttpClient`).
- [x] Implémenter le décodage des ressources prévues par le contrat (GeoTIFF en mémoire via `rasterio.io.MemoryFile`).
- [x] Implémenter l'extraction spatiale pour le type de localisation retenu (`Location` WGS84 avec vérification d'emprise).
- [x] Normaliser les observations vers le schéma commun de série journalière (`WeatherSeries`, `source="chirps"`).
- [x] Convertir les unités et contrôler les valeurs admissibles (`precip_mm`, rejet valeurs non finies/négatives -> `NaN`).
- [x] Préserver les précipitations manquantes sous forme de `NaN`.
- [x] Préserver les jours secs mesurés à `0.0 mm`.
- [x] Renseigner les métadonnées de provenance (`ProvenanceEntry` + `unpublished_dates`).
- [x] Normaliser les erreurs HTTP, raster, coordonnées, période et dépendances (`ConfigurationError`, `ValidationError`, `SourceUnavailableError`, `DataError`).
- [x] Garantir que CHIRPS n'est pas activé par défaut et n'est pas appelé implicitement comme fallback Open-Meteo.

**Livrable :** `ChirpsProvider` opérationnel conformément au contrat.

### T4.4 - Contrats SoilGrids

**Objectif :** préciser les données pédologiques consommées par les composants hydrologiques.

Tâches :

- [x] Inventorier les usages actuels de `kadi._sources.soilgrids`.
- [x] Identifier les données SoilGrids nécessaires aux exigences hydrologiques (`FR-WE-53` : classification WRB via `classification/query`, arbitrage `2A` / `2B-1`).
- [x] Définir la table exhaustive et immuable de correspondance des 32 groupes WRB vers les 4 `SoilClass` KadiPy (`WRB_TO_SOIL_CLASS`).
- [x] Définir les règles de validation des coordonnées (`Location`) et des paramètres (`ttl_s`).
- [x] Définir les cas de classification indisponible ou groupe WRB non mappé (`SourceUnavailableError(source="soilgrids")`, zéro repli silencieux vers `"ferruginous"`).
- [x] Définir les erreurs réseau, HTTP et de réponse invalide (`SourceUnavailableError`, `DataError`).
- [x] Définir la provenance minimale et la date de récupération UTC (`ProvenanceEntry`, `wrb_class_name`).
- [x] Clarifier le comportement hors ligne et la politique de cache (TTL 365 jours, `namespace="weather.soilgrids"`, `schema_version="weather.soilgrids.v1"`, zéro `pickle`).
- [x] Synchroniser les contrats et la matrice exigences/tests (`weather-contracts.md`, `weather-requirements-tests-matrix.csv`).

**Livrable :** contrat SoilGrids traçable vers les exigences hydrologiques concernées (`FR-WE-53`).

**Critère de sortie :** aucune correspondance ou valeur par défaut n'est supposée sans source documentaire et arbitrage explicite.

### T4.5 - Implémentation SoilGrids

**Objectif :** fournir un accès pédologique isolé et injectable.

Tâches :

- [x] Implémenter `SoilGridsProvider` conformément au protocole `SoilProvider`.
- [x] Réutiliser la couche HTTP commune (`kadi._http`).
- [x] Ajouter la validation des paramètres et de la réponse JSON.
- [x] Normaliser la classe WRB vers `SoilClass` via `WRB_TO_SOIL_CLASS`.
- [x] Gérer explicitement l'absence de résultat (`SourceUnavailableError(source="soilgrids")`).
- [x] Préserver la provenance (`ProvenanceEntry`).
- [x] Rendre l'appel paresseux : aucun accès SoilGrids à l'import ou à la construction de `Weather`.
- [x] Prévoir l'injection d'un transport ou d'un fournisseur factice pour les tests hydrologiques.
- [x] Vérifier que SoilGrids fonctionne sans installer l'extra `geo` (prouvé en environnement virtuel vierge sans `geo`).

**Livrable :** fournisseur SoilGrids opérationnel, séparé de CHIRPS.

### T4.6 - Refonte des dépendances et extra `geo`

**Objectif :** rendre l'installation minimale cohérente avec l'architecture.

Tâches :

- [x] Renommer l'extra `geospatial` en `geo`, conformément à `ADR-0010` et à l'arbitrage `1A`.
- [x] Déterminer les dépendances réellement requises par CHIRPS, NetCDF et `add_geometry`.
- [x] Regrouper les 5 paquets géospatiaux/NetCDF (`xarray`, `netCDF4`, `shapely`, `rioxarray`, `rasterio`) dans l'extra unifié `geo` et retirer `xarray`, `netCDF4`, `shapely` des dépendances de base.
- [x] Vérifier les usages de `shapely` dans l'ensemble du dépôt (`kadi/processing/normalize.py` uniquement, en import paresseux).
- [x] Vérifier séparément les usages de `xarray` et `netCDF4` (`kadi/io/netcdf.py`, déjà en import paresseux depuis Phase 3 T5).
- [x] Confirmer que leurs imports restent strictement paresseux avec `ConfigurationError(..., extra="geo")` et que `ADR-0009` est marqué `Superseded by ADR-0010`.
- [x] Conserver SoilGrids hors de l'extra `geo`.
- [x] Mettre à jour `pyproject.toml` et régénérer `uv.lock` dans le même changement logique.
- [x] Vérifier l'installation de base sans `geo` (venv vierge : `205 passed, 9 skipped`).
- [x] Vérifier l'installation avec `geo` (`1 330 passed, 1 skipped, 6 deselected`).
- [x] Vérifier que l'import du package ne charge pas les bibliothèques optionnelles.
- [x] Mettre à jour la documentation d'installation (`CONTRIBUTING.md`, `README.md`, `docs/README.EN.md`, `docs/migration.md`, contrats) et les messages d'erreur (`kadi/io/netcdf.py`, `kadi/processing/normalize.py`, `kadi/weather/providers.py`).

**Livrables :** `pyproject.toml`, `uv.lock`, documentation des extras et matrice des dépendances.

**Critère de sortie :** installation minimale fonctionnelle ; installation `geo` complète pour CHIRPS ; aucun extra inutile ni dépendance optionnelle importée prématurément.

### T4.7 - Intégration contrôlée avec les composants météo

**Objectif :** brancher les fournisseurs sans déstabiliser les contrats T3.

Tâches :

- [x] Intégrer la sélection explicite de CHIRPS et de la fusion multi-source (`ChirpsProvider`, `fetch_merged_history`, `_resolve_chirps_provider`, `_resolve_soil_provider` sur `Weather`).
- [x] Conserver Open-Meteo comme valeur par défaut.
- [x] Ne pas changer la signature publique de `Weather.__init__` sans décision et documentation.
- [x] Ne pas ajouter de fallback automatique entre fournisseurs sans contrat explicite.
- [x] Vérifier l'uniformité des séries produites et de leurs métadonnées (`WeatherSeries`).
- [x] Vérifier que la fusion des sources (`fetch_merged_history` -> `merge_precipitation_series`) respecte la règle `NaN` / `0.0 mm` et le comptage des jours interpolés.
- [x] Préserver l'indépendance entre `kadi.market` et `kadi.weather` (`import-linter` : 5 contrats respectés, 0 violation).
- [x] Préserver le caractère paresseux de la récupération réseau et de l'initialisation hydrologique.

**Livrable :** intégration fournisseur conforme aux contrats, sans modification non approuvée de la façade.

### T4.8 - Tests unitaires, propriétés et sécurité

**Objectif :** prouver les contrats sans dépendre des services distants.

Créer les tests dans l'arborescence actuelle et conforme au dépôt, notamment `tests/unit/weather/` et les sous-dossiers spécialisés déjà établis. Ne pas supprimer globalement `tests/weather/` : les tests historiques doivent être migrés progressivement, après inventaire et preuve de couverture équivalente.

#### Tests CHIRPS

- [x] Construction du fournisseur sans accès réseau.
- [x] Sélection explicite de CHIRPS.
- [x] Open-Meteo reste la source par défaut.
- [x] Dépendance `geo` absente : erreur explicite (`ConfigurationError(key="rasterio", extra="geo")` avant HTTP).
- [x] Réponse HTTP valide, vide, invalide et erreur HTTP (`404`, `500`, `403`, réponse tronquée).
- [x] Décodage raster nominal et données spatiales hors emprise (`DataError`).
- [x] Conversion des unités et des dates.
- [x] Jour sec `0.0 mm` distinct d'une donnée manquante `NaN`.
- [x] Périodes partielles et jours absents (`availability_lag_days`, `unpublished_dates`).
- [x] Provenance complète.
- [x] Limites de taille (`max_response_bytes`), fenêtre (`max_days_per_request`), timeouts et retries (via `HttpClient` en intégration transport).
- [x] Aucun import géospatial au simple import de `kadi.weather`.

#### Tests SoilGrids

- [x] Construction du fournisseur sans accès réseau.
- [x] Requête nominale et validation des coordonnées.
- [x] Normalisation WRB (`WRB_TO_SOIL_CLASS`, 32 groupes, singulier/pluriel, qualifiants) et rejet explicite des groupes inconnus.
- [x] Réponse sans classification disponible (`SourceUnavailableError(source="soilgrids")`, zéro repli `"ferruginous"`).
- [x] Structure JSON et probabilités WRB validées (`wrb_class_name` / `wrb_class_probability`).
- [x] Erreurs HTTP, réseau et réponse mal formée.
- [x] Provenance et cache 365 j.
- [x] Appel différé jusqu'à l'opération hydrologique qui en a besoin.
- [x] Fonctionnement du chemin HTTP sans extra `geo`.

#### Tests d'architecture et de dépendances

- [x] `import kadi` sans extra `geo`.
- [x] `import kadi.weather` sans extra `geo`.
- [x] Aucun accès réseau à l'import ou à la construction de `Weather`.
- [x] Aucun import circulaire `kadi.market` <-> `kadi.weather`.
- [x] Aucun import optionnel exécuté prématurément.
- [x] Installation de base et installation `geo` vérifiées dans des environnements propres.
- [x] Contrats d'import et de dépendances mis à jour.

### T4.9 - Tests d'intégration réseau contrôlés

**Objectif :** vérifier la compatibilité réelle avec les services, sans rendre la suite ordinaire dépendante du réseau.

- [x] Séparer clairement les tests unitaires offline des tests d'intégration réseau (`tests/integration/weather/test_chirps_soilgrids_transport.py` offline vs `tests/integrations/test_weather_integration.py` réseau).
- [x] Marquer les tests réseau avec les marqueurs du dépôt (`@pytest.mark.integration` et `@pytest.mark.network`).
- [x] Limiter les requêtes, les périodes (1 jour historique CHIRPS) et les zones testées (1 point au Bénin).
- [x] Utiliser des timeouts explicites (`timeout_s=20.0` / `30.0`).
- [x] Ne pas faire dépendre les tests unitaires de CHIRPS ou SoilGrids.
- [x] Documenter les restrictions, indisponibilités ou erreurs HTTP observées (politique de rapport explicite dans `t4-chirps-soilgrids-geo-validation.md`).
- [x] Appliquer la politique CI existante aux jobs réseau non bloquants ; ne pas présenter un job `continue-on-error` comme une preuve que toutes les requêtes réseau ont réussi.

Les erreurs 403, limitations de service et timeouts doivent être rapportés distinctement des échecs fonctionnels hors ligne.

### T4.10 - Documentation, traçabilité et migration

**Objectif :** synchroniser le code, les contrats et les preuves.

- [x] Mettre à jour la documentation des fournisseurs et de leur sélection (`docs/specifications/contracts/weather-contracts.md`).
- [x] Documenter les extras d'installation `geo` (`CONTRIBUTING.md`, `README.md`, `docs/README.EN.md`, contrats `io`, `processing`, `weather`).
- [x] Documenter les erreurs liées à l'absence de dépendances optionnelles (`ConfigurationError(extra="geo")`).
- [x] Mettre à jour les exigences `FR-WE` concernées dans les matrices de suivi.
- [x] Mettre à jour la matrice exigences -> décisions -> modules -> tests -> preuves (`weather-requirements-tests-matrix.csv`, `traceability-matrix.csv`, `t4-chirps-soilgrids-geo-validation.md`).
- [x] Mettre à jour le registre des décisions et ADR uniquement pour les décisions formellement prises (`ADR-0009` -> `Superseded by ADR-0010`, `docs/adr/README.md`).
- [x] Identifier les tests historiques de `tests/weather/` (`test_chirps.py`, `test_soilgrids.py`) et leurs équivalents v2 (documentés dans `t4-chirps-soilgrids-geo-validation.md`, les 122 tests historiques restant verts).
- [x] Ne supprimer aucun test historique prématurément (`tests/weather/` intact).
- [x] Mettre à jour les notes de migration (`docs/migration.md` : extra `geo` et `ADR-0010` ; `CHANGELOG.md` absent du dépôt à ce stade).

### T4.11 - Revue qualité et intégration CI

**Objectif :** valider le lot sur le commit exact destiné à la fusion.

Contrôles à exécuter dans `.kadi_venv`, avec les commandes et scripts réellement définis par le dépôt :

```bash
uv sync --locked --group dev --extra geo
uv run --locked --no-sync ruff check kadi/weather/__init__.py kadi/weather/providers.py kadi/weather/session.py kadi/io/netcdf.py kadi/processing/normalize.py
uv run --locked --no-sync mypy
uv run --locked --no-sync lint-imports
uv run --locked --no-sync pytest
uv lock --check
```

Contrôles complémentaires :

- [x] Tests unitaires ciblés CHIRPS (`tests/unit/weather/test_chirps_provider.py`).
- [x] Tests unitaires ciblés SoilGrids (`tests/unit/weather/test_soilgrids_provider.py`).
- [x] Tests d'architecture et d'import (`lint-imports`, `tests/security/weather/test_weather_io.py`, `tests/security/io/test_netcdf_security.py`).
- [x] Tests d'installation sans `geo` (venv vierge local : `205 passed, 10 skipped` ; job CI bloquant `tests-no-geo` vert sur `52928aa`) et avec `geo` (`1 331 passed, 1 skipped (xlrd), 6 deselected` sur `pytest tests/`, `8 passed` séparément sur `--doctest-modules`).
- [x] Tests d'intégration offline (`tests/integration/weather/test_chirps_soilgrids_transport.py`, exécutés en CI bloquante avec et sans `geo`).
- [x] Tests d'intégration réseau selon la politique CI (`Tests d'intégration (réseau réel)`, `run 52368781714`, terminé en `continue-on-error: true`, rapporté séparément des suites hors ligne).
- [x] Vérification des dépendances et de `uv.lock` (`uv lock --check` OK).
- [x] Vérification des workflows Python 3.12, 3.13 et 3.14 (et `tests-no-geo`, `tests-xls`, `offline-integration`, `quality-gate`, `Gitleaks`, `CodeQL`) sur GitHub Actions (`52928aa`, `17/17` contrôles bloquants verts).
- [x] Vérification des rapports Ruff (`0` erreur, complexité `C901 <= 10`) et mypy (`0` erreur sur `48` fichiers) ciblés.
- [x] Vérification des secrets et de l'absence de données sensibles dans les logs (tests de rédaction `test_weather_io.py` + `gitleaks` via pre-commit et CI `run 52368781622`).
- [x] Vérification du statut exact des jobs non bloquants (`Tests d'intégration (réseau réel)`, `Global quality advisory`) et du statut Codecov sur GitHub Actions.

Ne pas conclure à la réussite d'un contrôle sur la seule base du résumé global du workflow : inspecter les jobs et leurs logs pertinents.

### T4.12 - Revue finale et clôture

- [x] Revoir le diff complet et le SHA exact (`52928aa9bbe10a55f9baaccf7a87a3b53181a36b`, fusionné dans `refactor/v2.0.0` au commit `b4433b64a2c14741f12686fcb3c1e94f7d45f44c`).
- [x] Vérifier les API publiques ajoutées ou modifiées (`ChirpsProvider`, `SoilGridsProvider`, `CHIRPS_V3_DAILY_RNL_URL`, `CHIRPS_DEFAULT_AVAILABILITY_LAG_DAYS`, `SOILGRIDS_CLASSIFICATION_URL`, `WRB_TO_SOIL_CLASS`, `fetch_merged_history`).
- [x] Vérifier que les décisions approuvées sont respectées (`ADR-0010`, `CR-0003`/`DC-WE-05`, arbitrages T4.0 `1A`, `2A`, `2B-1`, `3A`, `4`, correctif CRS `52928aa`).
- [x] Vérifier que les réserves non concernées restent ouvertes (`G4 / DE-3`, `QU-5`, `SPEC-006`, `D7`, `DC-WE-03`, `DC-WE-04`, consultations externes, `kadi.weather` conservé à `not_started`).
- [x] Vérifier que les tests historiques n'ont pas été supprimés prématurément (`tests/weather/` intact).
- [x] Vérifier la cohérence entre code, documentation, matrice et registre de décisions.
- [x] Obtenir une revue finale indépendante avant fusion (PR #360 revue, correctif CRS `52928aa` vérifié puis fusionnée par le mainteneur le `2026-12-28`).
- [x] Mettre à jour le statut T4 uniquement après preuves et fusion (clôture enregistrée après fusion `b4433b64a2c14741f12686fcb3c1e94f7d45f44c`).

**Livrable final :** fournisseurs CHIRPS et SoilGrids intégrés conformément à leurs contrats, extra `geo` cohérent, dépendances justifiées, tests et CI documentés, traçabilité synchronisée.

## 6. Matrice de traçabilité indicative

La correspondance exacte doit être confirmée avec le registre des exigences à T4. Les lignes ci-dessous donnent le périmètre de vérification, pas une déclaration anticipée de conformité.

| Domaine | Exigences à examiner | Composants / preuves attendus |
|---|---|---|
| Fournisseurs météo | `FR-WE-10..16` | Open-Meteo, CHIRPS, erreurs, sélection, cache/TTL selon contrat |
| Séries journalières | `FR-WE-20..24` | Normalisation, dates, lacunes, provenance, précipitations manquantes |
| Hydrologie / sol | `FR-WE-50..58` | SoilGrids, propriétés, unités, profondeurs, erreurs |
| Façade météo | `FR-WE-70..74` | Aucun I/O à la construction, chargement paresseux, injection |
| Import et architecture | `CC-07` et contrats d'import concernés | Import sans I/O, absence de dépendance circulaire |
| Provenance | `CC-12` | Horodatages UTC et métadonnées des sources |
| Secrets et journaux | `CC-15` | Absence de secrets et de données sensibles dans les logs |

## 7. Critères d'acceptation T4

T4 pourra être proposé à la clôture lorsque toutes les conditions applicables suivantes seront démontrées :

- [x] CHIRPS v3.0 fonctionne comme source explicitement sélectionnée.
- [x] Open-Meteo reste la source par défaut.
- [x] Le traitement CHIRPS utilise l'extra `geo` et échoue avec une erreur explicite si les dépendances nécessaires sont absentes.
- [x] SoilGrids est un fournisseur distinct et ne dépend pas de l'extra `geo` pour son chemin HTTP.
- [x] Aucun accès réseau n'est déclenché à l'import ou à la construction de `Weather`.
- [x] Les dépendances de base et optionnelles sont justifiées par un inventaire des usages.
- [x] `pyproject.toml` et `uv.lock` sont cohérents.
- [x] Les données manquantes de précipitations restent `NaN` ; les jours secs observés restent `0.0 mm`.
- [x] Les unités, classes WRB, dates, coordonnées et métadonnées sont validées selon les contrats.
- [x] Les erreurs réseau, HTTP, format et dépendances optionnelles sont normalisées.
- [x] Les tests offline couvrent les comportements nominaux et les cas limites.
- [x] Les tests réseau sont isolés et leurs résultats sont rapportés sans masquer les échecs.
- [x] Les imports optionnels restent paresseux.
- [x] Aucun couplage circulaire `kadi.market` / `kadi.weather` n'est introduit.
- [x] Les tests historiques de `tests/weather/` sont conservés et restent verts.
- [x] La matrice exigences/tests et la documentation sont synchronisées.
- [x] Les workflows CI requis passent sur le SHA exact (`52928aa9bbe10a55f9baaccf7a87a3b53181a36b`, `17/17` contrôles bloquants verts, PR #360 fusionnée au commit `b4433b64a2c14741f12686fcb3c1e94f7d45f44c`).
- [x] Les réserves `G4 / DE-3`, `QU-5`, `SPEC-006`, `D7`, `DC-WE-03`, `DC-WE-04` et les consultations externes conservent leur statut réel.

## 8. Hors périmètre explicite

Ne pas inclure dans T4, sauf décision distincte :

- la clôture globale de `kadi.weather` ;
- les travaux de Phase 4 T5 (`season` / `growth`), distincts du lot Phase 3 T5 NetCDF déjà intégré ;
- les décisions scientifiques encore ouvertes `DC-WE-03` et `DC-WE-04` ;
- la résolution de `G4 / DE-3`, `QU-5` ou `SPEC-006` ;
- le modèle de prévision des prix (`D7`) ;
- l'implémentation des lots saison, croissance, eau et sécheresse au-delà des adaptations strictement nécessaires aux fournisseurs ;
- la suppression globale de `tests/weather/` ;
- le remplacement automatique d'Open-Meteo par CHIRPS ;
- l'utilisation de Shapely pour la frontière administrative ADM0, déjà définie en Python pur ;
- toute modification de contrat public non documentée et non approuvée.

## 9. Règles de réalisation

- Environnement : `.kadi_venv`.
- Gestion des dépendances : `uv`.
- Tests : `pytest`.
- Qualité : Ruff et mypy strict sur les modules déclarés stricts.
- Noms de classes, fonctions et variables : anglais.
- Docstrings techniques : anglais, conformément à ADR-0006.
- Documentation de planification : français.
- Réutiliser les abstractions HTTP, erreurs, types et conventions déjà présentes.
- Ne pas introduire `pickle`.
- Ne pas transformer une donnée indisponible en zéro.
- Ne pas ajouter de dépendance obligatoire sans justification.
- Ne pas déclarer une décision, une consultation, un test ou une migration terminés sans preuve.

## 10. Définition de terminé (DoD)

Le lot T4 est terminé lorsque :

1. Les contrats CHIRPS et SoilGrids sont approuvés et implémentés.
2. Les deux fournisseurs sont isolés, injectables et testés hors ligne.
3. CHIRPS est explicitement optionnel via `geo`.
4. SoilGrids reste indépendant de l'extra `geo` pour son accès HTTP.
5. Les dépendances sont justifiées, minimisées et verrouillées.
6. Les règles de données manquantes, unités et provenance sont respectées.
7. L'architecture et les tests d'import prouvent l'absence d'I/O prématuré et de couplage circulaire.
8. Les tests requis et les contrôles CI sont vérifiés sur le SHA final.
9. Les documents, exigences, décisions et preuves sont synchronisés.
10. Les réserves hors périmètre restent ouvertes et explicitement suivies.

**Règle de clôture :** T4 ne peut pas être déclaré terminé sur la seule base de la présence du fournisseur ou du passage des tests unitaires. La revue du diff, les preuves CI, la traçabilité et la fusion du commit validé sont nécessaires.

**Statut de clôture T4 :** clôturé et fusionné dans `refactor/v2.0.0` le `2026-12-28` via la PR [#360](https://github.com/delsDin/kadipy/pull/360) (commit de fusion `b4433b64a2c14741f12686fcb3c1e94f7d45f44c`, tête revue `52928aa9bbe10a55f9baaccf7a87a3b53181a36b`, `17/17` contrôles CI bloquants verts sur Python `3.12`/`3.13`/`3.14` + `tests-no-geo` + `quality-gate` + `Gitleaks` + `CodeQL`, job réseau non bloquant terminé séparément). Les réserves hors périmètre (`G4 / DE-3`, `QU-5`, `SPEC-006`, `D7`, `DC-WE-03`, `DC-WE-04`, consultations externes, `FR-WE-53` hydrologie en T6, `UC-9` release et statut `not_started` de `kadi.weather`) restent explicitement ouvertes.
