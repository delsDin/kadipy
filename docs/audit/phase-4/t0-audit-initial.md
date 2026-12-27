# Rapport d'audit initial et de caractérisation de `kadi.weather` (Phase 4 - T0)

## 1. Métadonnées, branche, SHA et environnement

| Champ | Valeur vérifiée |
|---|---|
| Dépôt | `git@github.com:delsDin/kadipy.git` (`delsDin/kadipy`) |
| Branche cible | `refactor/v2.0.0` (tête PR #349 : `ec0af4ad459c4cd08ce191d9972d6f1e1fa05c49`) |
| Branche d'audit | `docs/phase4-t0-weather-audit` |
| SHA complet audité | `ec0af4ad459c4cd08ce191d9972d6f1e1fa05c49` (`ec0af4a`) |
| Date UTC d'exécution | `2026-12-27T02:26:33Z` (sonde réseau : `2026-12-27T02:28:30Z`) |
| Système d'exploitation | `Linux Dels 7.0.0-48-generic #48-Ubuntu SMP PREEMPT_DYNAMIC x86_64` |
| Environnement Python | `.kadi_venv` (`Python 3.14.4`) |
| Versions des outils | `uv 0.11.16` (`uv lock --check` : 93 paquets résolus en 21 ms), `pytest 9.2.0`, `ruff 0.17.7`, `mypy 2.4.1`, `import-linter 2.17`, `coverage.py 7.18.0` |
| Livrables complémentaires T0 | `docs/audit/phase-4/weather-api-inventory.md`, `docs/audit/phase-4/weather-dependency-map.md`, `docs/audit/phase-4/weather-requirements-tests-matrix.csv` |

Aucune variable d'environnement sensible, clé ou jeton n'a été lu ni consigné. Aucun fichier de code, de test, de dépendance (`pyproject.toml`, `uv.lock`), de registre (`module-migration-registry.json`) ou de référence gelée (`tests/reference/`) n'a été modifié.

---

## 2. Résumé exécutif et avis sur l'état de préparation

**Avis T0 : `kadi.weather` n'est pas prêt pour une réécriture directe avant arbitrage des portes `D6`, `DE-1`, `DE-2`, `DE-6`, `QU-1` et `QU-4` (lot T1).**

Constat synthétique vérifié sur `ec0af4a` :

1. **Suite historique verte mais couverture et contrats v2 très incomplets :** `131 passed` en `2,13 s` dans `tests/weather/`, mais **0** marqueur `@pytest.mark.requirement`, **0 %** de couverture sur `Phenology.cessation()` et `Hydrology.runoff_cn()`, **`15,69 %`** sur `kadi/_sources/open_meteo.py`, et **`68,18 %`** combiné lignes+branches sur `kadi/weather/` (seuil cible : `>= 90,00 %`).
2. **Défauts critiques (`P1`) directement démontrés :**
   - **CHIRPS inaccessible (`D6`) :** toutes les requêtes sur l'URL configurée `https://data.chc.ucsb.edu/products/CHIRPS-2.0/africa_daily/tifs/p05/...` retournent `HTTP 404` lors de la sonde T0 (en plus des `HTTP 403` et timeouts `> 60 s` déjà observés en CI sur `9613edc`), et le connecteur réalise un schéma N+1 d'un appel HTTP par jour (`3 600` appels séquentiels sur 10 ans) avec repli silencieux vers Open-Meteo ;
   - **Effet de bord disque au constructeur (`FR-WE-70`) :** `Weather(lat, lon)` instancie `WeatherLoader` (`session.py:96`) qui appelle `init_db()` (`data.py:85`) et crée `~/.kadi/cache.db` sur disque dès l'initialisation (`789 ms` en sous-processus) ; ce constat est distinct de `CC-07` (import du paquet sans I/O, respecté par `import kadi` et sans I/O disque/réseau sur `import kadi.weather`, bien que ce dernier charge avidement `scipy`/`sqlite3`/`_legacy`) ;
   - **Anomalie scientifique FAO-56 Penman-Monteith (`FR-WE-51`) :** `et0_fao56_penman()` fige `z=200 m` et approxime `rnl = 0.2 * solar_rad`, donnant **`3,6324 mm/j`** contre **`3,9 mm/j`** sur l'exemple 18 FAO-56 (`-6,9 %`) ;
   - **Anomalie scientifique classes SPI (`FR-WE-62` / `SPEC-004` / `DE-2`) :** `_severity()` classe `-1,0 <= SPI <= 1,0` en `"mild"` au lieu de `"normal"` et omet la catégorie `"extreme"` (`SPI < -2,0`) ;
   - **Bbox géographique `DE-1` :** la bbox actuelle (`lat [2,5 ; 12,5]`, `lon [-1,5 ; 4,0]`) et même la bbox rectangulaire proposée en `DE-1` (`lat [6,0 ; 12,5]`, `lon [0,7 ; 3,9]`) acceptent toutes deux Lomé (`6,13° N, 1,22° E`), ce qui contredit le test prévu par `FR-WE-02`.
3. **Dette de migration v1.2.2 -> v2.0.0 :** 58 membres dépréciés v1.x, 155 erreurs Ruff dans `kadi/weather/` (83 dans `_sources`/`_utils`), 7/7 fichiers météo à reformater, 76 erreurs `mypy` strictes dans `kadi/weather/` (18 dans les dépendances legacy), aucun usage du socle v2 (`kadi.errors`, `kadi.config`, `kadi.cache`, `kadi._http`, `kadi._types`), et rupture de contrat `RainForecast` (`dict` v1 vs `RainProbabilityResult`).

---

## 3. Périmètre et méthode de l'audit

L'audit a couvert en lecture seule :
- les 7 modules Python et `README.md` de `kadi/weather/` (`3 530` lignes de code) ;
- les connecteurs et utilitaires partagés (`kadi/_sources/{open_meteo,chirps,soilgrids}.py`, `kadi/_utils/{network,coordinates}.py`, `kadi/_legacy/{config,cache}.py`, `kadi/exceptions.py`) ;
- les consommateurs dans `kadi/__init__.py`, `kadi/market/` et `examples/weather/` ;
- les 12 fichiers de tests historiques `tests/weather/` et `tests/integrations/test_weather_integration.py` ;
- les jeux de données et oracles gelés `tests/reference/datasets/v1.0.0/{uc2,uc3}/` et `tests/reference/oracles/{uc2,uc3}/` (lecture seule stricte) ;
- les spécifications normatives (`EXIGENCE.md`, `USE-CASE.md`, `traceability-matrix.csv`, `decision-register.md`, `ADR-0001` à `ADR-0009`).

---

## 4. État du dépôt et réserves héritées de la Phase 3

- La Phase 3 est clôturée sous réserves explicites (PR #348 `44c89e5` et synchronisation PR #349 `ec0af4a`).
- Statuts actuels dans `docs/audit/quality/module-migration-registry.json` (strictement inchangés en T0) : `kadi.core` = `quality_validated`, `kadi.io` = `quality_validated`, `kadi.processing` = `in_progress`, `kadi.weather` = `not_started`, `kadi.market` = `not_started`, `kadi._legacy` / `kadi._sources` / `kadi._utils` / `kadi.root` = `not_started`.

### Réserves transférées de la Phase 3 (maintenues explicitement ouvertes)

| Réserve | Sujet | Statut | Règle de suivi en Phase 4 |
|---|---|---|---|
| `G4` / `DE-3` | Référentiel officiel des cultures (`kadi.processing.crops`) et poids des contenants (`FR-DA-31`, `FR-DA-34`) | `open` | Non clos. Ne pas confondre `kadi.weather.growth.CROP_PARAMS` (paramètres thermiques GDD) avec le référentiel de `kadi.processing`. |
| `QU-5` | Gouvernance de mise à jour des tables de référence cultures, marchés et contenants (`FR-DA-35`) | `open` | Non clos. À traiter de manière transverse avant clôture globale. |
| `SPEC-006` | Exigences non atomiques `à clarifier` (`CC-01`, `CC-02`, `FR-DA-30` ; `FR-MA-07` en Phase 5) | `open` | Non clos. `CC-01` et `CC-02` impactent directement la gestion d'erreurs météo (`SourceUnavailableError` / `DataError`). |
| `D6` | Intégration CHIRPS et extra géospatial `geo` (`FR-IO-30`, `FR-DA-36`, `FR-WE-12`, `FR-WE-13`) | `open` | Porte d'entrée bloquante avant toute réécriture fonctionnelle de la Phase 4 (dossier préparé en section 13.1). |
| `D7` | Prévision expérimentale des prix (`kadi.market`) | `open` | Hors périmètre Phase 4 (porte d'entrée Phase 5). |

**Règle de gouvernance rappelée :** la clôture sous réserves de la Phase 3 ne clôt aucune de ces réserves. Aucune ne sera considérée comme close sans décision documentée et preuves suffisantes.

---

## 5. Inventaire du code et de l'API publique

L'inventaire exhaustif classe par classe, méthode par méthode et alias par alias figure dans [weather-api-inventory.md](./weather-api-inventory.md).

Points saillants :
- `kadi/weather/` représente **3 530 lignes** réparties sur 7 fichiers, 6 classes (`Location`, `WeatherLoader`, `Phenology`, `Hydrology`, `Risk`, `Weather`), 111 méthodes/propriétés dont **58** sont des alias ou propriétés dépréciés v1.x (plus 4 hooks `__getattr__` de module).
- Trois noms publics v1.2.2 sont inversés par rapport aux noms cibles v2 (`FR-WE-71`, `kadi._types.RainForecast`) : `historical` vs `history`, `gdd` vs `growing_degree_days`, `rain_prob` vs `rain_probability`.
- `Phenology._walter_anyadike()` (L378-417) est du code mort non appelé ; `Phenology.onset()` ignore son paramètre `threshold` et calcule une variable `annual_precip` inutilisée (L114).
- `kadi/weather/README.md` est en français, référence des méthodes v1 (`gdd`, `rain_prob`, `historical`), des colonnes françaises (`deficit_eau`, `reserve_utile`) et mentionne une fonctionnalité `extreme_weather_alerts()` inexistante.

---

## 6. Dépendances internes, externes et consommateurs

La cartographie complète (diagramme Mermaid, matrice par fichier, tailles de paquets et consommateurs) figure dans [weather-dependency-map.md](./weather-dependency-map.md).

Points clés pour l'architecture :
- **Couplages legacy à éliminer dans `kadi.weather` :** `kadi._legacy.config`, `kadi._legacy.cache`, `kadi.exceptions`, `kadi._sources.{open_meteo,chirps,soilgrids}`, `kadi._utils.network`.
- **Composants partagés à préserver jusqu'en Phase 5 :** `kadi._legacy.config` (utilisé par 7 fichiers `market` et `_sources`, y compris `CONFIG["weather"]["gps_validation_bbox"]` lu dans `kadi/market/__init__.py:38`), `kadi._sources.{wfp_client,exchange_client}`, `kadi/exceptions.py`.
- **Code orphelin identifié :** `kadi/_utils/coordinates.py` (`BENIN_CITIES`, `normalize_location`) n'a 0 appelant en production et 0 % de couverture.
- **Couplage `kadi.market` <-> `kadi.weather` :** aucun import direct (`import-linter` `KEPT`), mais `kadi/market/__init__.py` (L626-645) et `kadi/market/logistics.py` (L98-110) consomment par duck typing `weather.rain_prob(days=...)` / `rain_probability(...)` et `weather.drought(...)` en attendant un `dict` v1. La migration de `Weather.rain_probability()` vers `RainProbabilityResult` (`kadi._types.RainForecast`) devra être coordonnée pour ne pas casser `tests/test_market/test_market_integration.py` tant que la Phase 5 n'est pas migrée.
- **Empreinte géospatiale mesurée dans `.kadi_venv` :** `xarray` (`7,1 MiB`), `netCDF4` (`33,0 MiB`), `shapely` (`7,4 MiB`) en base (`~47,5 MiB`) + `rioxarray` (`0,3 MiB`), `rasterio` (`115,4 MiB`), `pyproj` (`33,1 MiB`) en extra `geospatial` (`~148,8 MiB`) = **`~196,3 MiB`** au total.

---

## 7. Comportements caractérisés par domaine fonctionnel

### 7.1 Localisation et zone agroclimatique (`kadi/weather/location.py`)

| Point testé (caractérisation du code actuel) | Coordonnées (`lat`, `lon`) | Comportement observé v1.2.2 | Comportement cible `FR-WE-01..04` / `DE-1` / `DE-2` |
|---|---|---|---|
| Cotonou (Sud) | `(6.37, 2.42)` | Valide ; `zone="Sud"`, `regime="bimodal"` | `zone="south"`, `regime="bimodal"` |
| Seuil Sud/Centre exact | `(7.5, 2.0)` | Valide ; `zone="Centre"`, `regime="bimodal"` (`7.5 <= lat < 9.0`) | À confirmer en `DE-2` (`zone="centre"`) |
| Seuil Centre/Nord exact | `(9.0, 2.0)` | Valide ; `zone="Nord"`, `regime="unimodal"` (`lat >= 9.0`) | À confirmer en `DE-2` (`zone="north"`) |
| Parakou (Nord) | `(9.33, 2.63)` | Valide ; `zone="Nord"`, `regime="unimodal"` | `zone="north"`, `regime="unimodal"` |
| Lomé (Togo, hors Bénin) | `(6.13, 1.22)` | **Accepté** (dans `[2.5, 12.5] x [-1.5, 4.0]`) | `FR-WE-02` exige le **rejet** avec `ValidationError` (attention : une bbox rectangulaire `[6.0, 12.5] x [0.7, 3.9]` l'accepte aussi !) |
| Golfe de Guinée (océan) | `(2.5, -1.5)` | **Accepté** (`test_bbox_frontiere_valide`) | Hors zone d'étude Bénin (`DE-1`) |
| Paris (hors zone) | `(48.85, 2.35)` | Rejeté avec `kadi.exceptions.LocationError` | Rejeté avec `kadi.errors.ValidationError` nommant la zone |
| Mutation `loc.lat = 8.0` | Post-init | **Autorisée** (objet mutable + setters) | `FrozenInstanceError` (`FR-WE-04`) |

### 7.2 Fournisseurs, cache et séries (`kadi/weather/data.py`, `kadi/_sources/`)

- **Open-Meteo (`open_meteo.py`) :** `requests.get` direct (`timeout=10s` forecast, `15s` archive), `timezone="auto"`, `end_date = today - 2d` pour archive, `months_back * 30` jours. Retourne `[]` si clé `daily` absente (ne lève pas `SourceUnavailableError`). Couverture hors ligne : `15,69 %`.
- **CHIRPS (`chirps.py`) :** `urllib.request.urlopen` direct (`timeout=30s`), 1 téléchargement `.tif.gz` par jour, découpage `rioxarray.rio.clip_box` via bbox legacy, écriture dans `~/.kadi/chirps/<YYYY>/`, pas de fermeture explicite `with xr.open_dataset(...)`, `precip < 0` (nodata `-9999`) remis à `0.0` (confond nodata et jour sec), `ImportError` transformé en `SourceError` au lieu de `ConfigurationError`.
- **Fusion et repli (`WeatherLoader._fetch_historical`) :** si CHIRPS lève ou retourne `None`/vide, repli silencieux (avec `logger.warning`) sur Open-Meteo. En mode `both`, les jours non couverts par CHIRPS sont remplis par Open-Meteo avec colonne `data_source`.
- **Cache (`WeatherLoader._from_cache` / `_to_cache`) :** SQLite legacy `~/.kadi/cache.db` (table `weather_data`), initialisé dans `__init__`. `_from_cache` filtre par `(location_id, date, latitude, longitude)` mais **ignore le paramètre `source`** (une requête `source="chirps"` peut recevoir des données Open-Meteo en cache). En cas d'échec réseau, repli silencieux sur cache expiré (`source="cached_offline"`). `humidity` absente est stockée comme `0.0`.
- **Normalisation (`WeatherLoader._normalize`) :** ne réindexe pas les trous de dates (`FR-WE-20`) ; remplace silencieusement `T < -5` ou `T > 55` par `NaN` et `precip < 0` par `0.0` (écart à `FR-WE-22`) ; interpole `precipitation` avec `limit=3, limit_direction="both"` puis remplit tous les `NaN` restants de pluie par `0.0` même au-delà de 3 jours (écart à `FR-WE-21`).

### 7.3 Phénologie et croissance (`kadi/weather/phenology.py`)

- **Sivakumar (Nord) :** fenêtre à partir du `1er mai` de la dernière année uniquement (`index[-1].year`), `>= 20 mm` sur 3 jours consécutifs sans épisode sec `> 7` jours (`< 1 mm`) dans les 30 jours suivants. Pas de borne de fin d'année (peut glisser sur l'année suivante si série multi-annuelle).
- **Walter-Anyadike bimodal (Sud et Centre) :** S1 (`01-01` à `07-31`), S2 (`08-01` à `12-31`), moyenne des jours de l'année de Walter (`>= 50,8 mm/mois`) et Anyadike (`>= 8,3 %` du cumul saisonnier). `confidence` codée en dur (`0.85` Nord, `0.80` Sud/Centre), aucun indicateur `reliable=False` sous 30 ans (`FR-WE-36`).
- **Cessation :** 0 % de couverture unitaire ; aucun invariant `cessation >= onset` (`FR-WE-35`) ; `duration_days=0` en zone bimodale.
- **GDD :** `max(0, (Tmax + Tmin)/2 - Tbase)` sans plafond thermique supérieur ; 5 cultures dans `self.crop` (`maize`, `rice`, `cassava`, `sorghum`, `tomato` + alias français `manioc`) sans source documentée.

### 7.4 Hydrologie et sols (`kadi/weather/hydrology.py`, `kadi/_sources/soilgrids.py`)

- **ET0 Hargreaves-Samani :** conforme à 4 décimales à FAO-56 Eq. 52 (oracle UC-3).
- **ET0 Penman-Monteith :** `z=200 m` figé et `rnl = 0,2 * solar_rad` au lieu de FAO-56 Eq. 39 ; erreur de `-6,9 %` sur l'exemple 18 FAO-56 ; aucune validation `humidity` / `wind_speed` (`FR-WE-52`).
- **SCS-CN et bilan hydrique :** `runoff_cn()` non testée unitairement (`0 %`) ; `water_balance()` vectorise SCS-CN + `dr = min(taw, max(0, dr - pluie_eff + etc))` avec `kc` figé sur le stade `"mid"` uniquement et `dr_init = 0.0`.
- **Sols et SoilGrids :** si `soil_type=None`, `Hydrology.__init__` appelle `fetch_soil_type()` qui lit/écrit `~/.kadi/soilgrids_cache.json` (ajout en append sans déduplication si le même point est appelé après miss), appelle `rest.isric.org` (`3` essais, backoff exponentiel, `timeout=20s`), puis bascule silencieusement sur `"ferrugineux"` sans aucun drapeau de provenance ni d'incertitude.

### 7.5 Sécheresse et probabilité de pluie (`kadi/weather/risk.py`)

- **SPI :** fenêtre glissante journalière `window * 30` (`min_periods=days//2`), ajustement Gamma `floc=0`, correction masse nulle `q_zero`, transformation normale inverse `norm.ppf` clippée dans `[1e-6, 1-1e-6]`. Écart de `0,0457` contre l'oracle mensuel calendaire UC-2 (tolérance cible `FR-WE-60` : `0,01`).
- **Classes SPI (`_severity`) :** anomalie `P1` (`mild` sur `[-1,0 ; 1,0]`, `no_drought` pour `> 1,0`, absence de `extreme < -2,0`).
- **Markov :** ignore les paires contenant `NaN` (`test_issue_198`), arrondit à 2 décimales.
- **Hurst :** R/S sur fenêtres `w` de `10` à `min(window, n//2)` (facteur `1,5`), ne filtre pas les `NaN`, retourne `0,5` si `< 3` tailles.
- **Probabilité de pluie (`rain_prob`) :** `0,7 * prob_api + 0,3 * prob_markov` avec `prob_api = min(1.0, precip / (min_mm * 5))` (divisé par 2 si `< min_mm`), propagation séquentielle `current_p_wet = prob_combined`, repli silencieux `0,5/0,5` si Markov échoue, retour `dict` français incompatible avec `RainForecast`.

### 7.6 Façade `Weather` (`kadi/weather/session.py`)

- `Weather.__init__` crée `~/.kadi/cache.db` via `WeatherLoader.__init__` (`FR-WE-70` non respectée).
- Chargement paresseux des composants (`phenology`, `hydrology`, `risk`) mais couplages inutiles : `drought(method="spi")` charge les prévisions ; `et0_hargreaves(tmin, tmax, doy)` charge 120 mois d'historique et SoilGrids ; `water_balance(soil_type="sableux")` résout d'abord SoilGrids au premier appel.
- Aucun mode `simulated=True` (`FR-WE-73`, `QU-4`), aucune provenance `ProvenanceEntry`, aucun dataclass typé (`FR-WE-74`).

---

## 8. Résultats fournisseurs, cache et réseau (séparés des tests hors ligne)

### 8.1 Sonde réseau contrôlée T0 (`2026-12-27T02:28:30Z`, 1 requête par URL, timeout borné, 0 secret)

| Fournisseur | Endpoint public sondé | Statut HTTP | Durée | Taille | Constat factuel |
|---|---|---:|---:|---:|---|
| Open-Meteo forecast | `https://api.open-meteo.com/v1/forecast` (`lat=9.33, lon=2.63, days=3`) | **200** | `1 012,2 ms` | `472 B` | JSON valide (`latitude`, `longitude`, `timezone`, etc.) |
| Open-Meteo archive | `https://archive-api.open-meteo.com/v1/archive` (`2024-06-01..05`) | **200** | `800,8 ms` | `527 B` | JSON valide |
| CHIRPS (`africa_daily` v2.0) | `https://data.chc.ucsb.edu/products/CHIRPS-2.0/africa_daily/tifs/p05/2024/chirps-v2.0.2024.06.15.tif.gz` (GET) + `2023-06-15.tif.gz`, `2024-06-15.tif`, `p05/`, `p05/2024/` (HEAD) | **404** (5/5 URLs) | `796,8` à `1 592,9 ms` | `153 B` | **Chemin configuré introuvable sur le serveur distant** (URL `CHIRPS_BASE_URL` obsolète ou réorganisée côté CHC) |
| SoilGrids v2.0 (ISRIC) | `https://rest.isric.org/soilgrids/v2.0/classification/query` (`lon=2.63, lat=9.33`) | **200** | **`9 151,6 ms`** | `198 B` | JSON valide (`wrb_class_name`, `wrb_class_value`), mais latence élevée (~9,2 s pour un seul point) |

### 8.2 Rappel des résultats du job CI réseau réel non bloquant (`continue-on-error: true`, `tests/integrations/test_weather_integration.py`)

Sur le SHA de code vérifié `9613edc` (PR #345, terminé le `2026-12-26` à `21:34 UTC`) :
- `test_forecast_integration` : `PASS`
- `test_historical_integration` : `PASS`
- `test_phenology_and_hydrology_integration` : `FAIL` (timeout pytest `> 60 s` et avertissements CHIRPS `HTTP 403`)
- `test_risk_indicators_integration` : `FAIL` (timeout pytest `> 60 s` et avertissements CHIRPS `HTTP 403`)

Note : dans `tests/integrations/test_weather_integration.py`, les tests 3 et 4 capturent `DataError` avec `pytest.skip(...)` et utilisent les anciens arguments dépréciés (`latitude`, `longitude`, `months_back`, `growing_degree_days`, `rain_probability`). Ces échecs réseau sont strictement distincts des 131 tests hors ligne.

---

## 9. Résultats scientifiques et qualité des oracles

| Calcul / cas | Oracle ou référence disponible | Résultat v1.2.2 observé | Écart / diagnostic |
|---|---|---|---|
| GDD maïs 2020 (UC-2) | `tests/reference/oracles/uc2/gdd_maize_2020_oracle.json` (McMaster & Wilhelm 1997, 120 j) | `2004.3` vs `2004.35` (sans plafond) / `1906.3` (plafond 30 °C) | Accord sur formule simple sans plafond (`0,05` d'arrondi). Politique de plafond thermique à confirmer en T1. |
| SPI-3 Abomey 1991-2020 (UC-2) | `tests/reference/oracles/uc2/spi_3m_oracle.json` (McKee 1993, 358 fenêtres mensuelles) | `-0.55` vs `-0.5043` | Écart absolu **`0,0457`** (`<= 0,05` historique mais **`> 0,01`** tolérance `FR-WE-60`), dû à la fenêtre glissante `window * 30` jours au lieu d'une agrégation mensuelle. |
| Classes SPI (`FR-WE-62`) | McKee et al. (1993) / `SPEC-004` | `SPI=-0.55` -> `"mild"` | **Défaut P1 :** `"mild"` au lieu de `"normal"`, absence de `"extreme"` (`<-2.0`). |
| ET0 Hargreaves (UC-3) | `tests/reference/oracles/uc3/water_balance_invariants_oracle.json` (FAO-56 Eq. 52, 120 j) | `sum=543.3461`, `mean=4.5279`, `min=2.1067`, `max=6.1974` | **Accord exact à 4 décimales.** |
| ET0 Penman-Monteith (`FR-WE-51`) | FAO-56 Exemple 18 (`Tmin=12.3, Tmax=21.5, RH=73.5, u2=2.078, Rs=22.07` -> `3.9 mm/j`) | **`3.6324 mm/j`** | **Défaut P1 (`-6,9 %`) :** `z=200 m` figé et `rnl = 0,2 * Rs` au lieu de FAO-56 Eq. 39. |
| Bilan hydrique invariants (UC-3) | `water_balance_invariants_oracle.json` (`taw=150.0` limoneux) | `max(|reserve + deficit - 150|) = 0.0` | Invariant de conservation respecté, mais `soil_crop_params.json` indique `available_water_capacity_mm=120.0`, `initial_reserve_ratio=0.5` et `kc.late=0.6` (vs `taw=150.0`, `dr_init=0.0`, `kc.end=0.35`, et `water_balance()` fige `kc="mid"`). |
| Onset / Cessation (UC-2) | **Aucun oracle indépendant synthétique gelé** (`spi_3m_oracle.json` conserve uniquement la capture v1.2.2) | Capture v1.2.2 : onset `2020-05-22`, cessation `2020-10-10` | Oracles synthétiques Sivakumar / Walter-Anyadike / cessation à construire et faire approuver en T1/T5. |
| Markov / Hurst / `rain_prob` | **Aucun oracle scientifique indépendant gelé** | Tests unitaires de bornes et de signe uniquement | Séries synthétiques de référence (bruit blanc `H ~ 0.5`, matrice Markov analytique) à créer en T7. |

Les fichiers gelés de `tests/reference/` n'ont subi aucune modification.

---

## 10. Inventaire des tests et matrice de traçabilité

### 10.1 Suite historique `tests/weather/` (12 fichiers, `131` tests collectés, `131 passed, 193 warnings in 2,13 s`)

| Fichier | Lignes | Tests collectés | Mocks | Marqueurs `requirement` / `use_case` | Qualité / lacunes majeures |
|---|---:|---:|:---:|:---:|---|
| `tests/weather/test_chirps.py` | 621 | 25 | Oui | 0 | Bonne couverture unitaire de `chirps.py` (`86,99 %`), mais aucun test d'absence de l'extra géospatial ni de `ConfigurationError` |
| `tests/weather/test_data.py` | 224 | 9 | Oui | 0 | Importe l'alias déprécié `WeatherData` ; ne teste pas le TTL, l'expiration cache ni `open_meteo.py` directement |
| `tests/weather/test_hydrology.py` | 154 | 8 | Oui | 0 | Assertions faibles sur ET0 (`>= 0`, plage `[2, 10]`) ; 0 test sur `runoff_cn()`, 0 test `FR-WE-52` |
| `tests/weather/test_issue_186.py` | 15 | 1 | Non | 0 | Test ciblé `crop_kc` (casse/espaces + `CropError`) |
| `tests/weather/test_issue_198.py` | 20 | 3 | Non | 0 | Test paramétré `markov` états manquants |
| `tests/weather/test_location.py` | 59 | 9 | Non | 0 | Valide la bbox legacy `[2.5..12.5 x -1.5..4.0]` ; ne teste pas `+/-90`, `+/-180`, `NaN`, immutabilité ni Lomé |
| `tests/weather/test_performance.py` | 113 | 4 | Oui | 0 | Seuils larges `< 1 s` sur 10 ans (hors budgets cibles `< 0,5 s` / `< 0,2 s`) |
| `tests/weather/test_phenology.py` | 197 | 11 | Non | 0 | **0 test sur `cessation()`** ; onset vérifie seulement présence non nulle sans date attendue |
| `tests/weather/test_risk.py` | 249 | 22 | Non | 0 | Importe l'alias déprécié `RiskIndicators` ; SPI vérifie seulement signe/float sans oracle ; `_severity` non testée aux bornes |
| `tests/weather/test_session.py` | 146 | 7 | Oui | 0 | Importe `WeatherSession` ; pas de test d'absence d'I/O au constructeur ni de comptage d'appels fournisseur |
| `tests/weather/test_session_detected_soil.py` | 24 | 1 | Oui | 0 | Vérifie non-écrasement du sol détecté après appel ponctuel |
| `tests/weather/test_soilgrids.py` | 337 | 31 | Oui | 0 | Couverture élevée (`93,33 %`), mais valide le fallback silencieux `"ferrugineux"` |
| **Total** | **2 159** | **131** | **6/12** | **0** | **193 warnings** (`DeprecationWarning` + `ResourceWarning: unclosed sqlite3.Connection`) |

### 10.2 Synthèse de la matrice `weather-requirements-tests-matrix.csv` (70 exigences auditées)

| Périmètre | Total | `verified` | `partial` | `missing` | `ambiguous` | `blocked` |
|---|---:|---:|---:|---:|---:|---:|
| `FR-WE-*` (`kadi.weather`) | 50 | 0 | 27 | 13 | 3 | 7 |
| `FR-MA-39` (contrat `RainForecast`) | 1 | 0 | 0 | 1 | 0 | 0 |
| `CC-*` (transverses applicables) | 13 | 0 | 2 | 8 | 2 | 1 |
| `FR-X-*` (système météo) | 6 | 0 | 1 | 4 | 0 | 1 |
| **Total matrice T0** | **70** | **0** | **30** | **26** | **5** | **9** |

### 10.3 Répartition cible proposée des tests v2 (à créer lors des lots T2 à T9)

- `tests/unit/weather/` (`test_location.py`, `test_open_meteo.py`, `test_chirps.py`, `test_soilgrids.py`, `test_series.py`, `test_season.py`, `test_growth.py`, `test_water.py`, `test_drought.py`, `test_session.py`) ;
- `tests/property/weather/` (invariants `cessation >= onset`, `reserve + deficit = taw`, bornes SPI/Markov/rain_prob) ;
- `tests/security/weather/` (absence d'I/O à l'import `CC-07`, séparément absence d'I/O lors de la construction de `Weather` `FR-WE-70`, HTTPS strict `CC-08`, absence d'extra `FR-WE-13`, non-fuite de logs `CC-15`, cache sûr) ;
- `tests/integration/weather/` (UC-2, UC-3, UC-6, UC-8 hors ligne avec transports simulés + contrat `RainForecast` sans import `kadi.market`) ;
- `tests/integrations/test_weather_integration.py` conservé séparément pour le job réseau réel non bloquant.

---

## 11. Baseline qualité technique (mesurée sur `ec0af4a`)

### 11.1 Ruff lint, formatage et complexité cyclomatique

- **`ruff check kadi/weather` :** **155 erreurs** (`138` auto-corrigibles) : `session.py` (40), `data.py` (32), `phenology.py` (27), `hydrology.py` (21), `risk.py` (19), `location.py` (12), `__init__.py` (4). Codes dominants : `D212` (91), `UP045` (31), `D415` (7), `I001` (7), `UP007` (6), `D205` (4), `F401` (3), `B904` (2), `D200` (2), `F841` (1), `B007` (1).
- **`ruff check kadi/_sources kadi/_utils` :** **83 erreurs** (`wfp_client.py` 19, `open_meteo.py` 16, `network.py` 11, `coordinates.py` 10, `chirps.py` 9, `exchange_client.py` 9, `soilgrids.py` 5, `_sources/__init__.py` 4). Total combiné : **238 erreurs**.
- **`ruff format --check kadi/weather kadi/_sources kadi/_utils` :** **15 fichiers à reformater**, 1 seul déjà formaté (`kadi/_utils/__init__.py`) ; **7/7** fichiers de `kadi/weather/` à reformater.
- **Complexité cyclomatique (`C901 > 10`) :** 4 dépassements relevés :
  - `kadi/weather/phenology.py:419` `_walter_anyadike_bimodal` (`11 > 10`) ;
  - `kadi/weather/risk.py:334` `rain_prob` (`11 > 10`) ;
  - `kadi/_sources/chirps.py:219` `fetch_historical_precipitation` (`11 > 10`) ;
  - `kadi/_sources/soilgrids.py:230` `_call_api` (`13 > 10`).

### 11.2 Mypy (configuration dépôt vs audit strict temporaire hors dépôt)

| Exécution | Configuration | Résultat | Détail |
|---|---|---|---|
| Configuration actuelle (`pyproject.toml`) | `mypy --no-incremental kadi/weather` (`ignore_errors = true` sur `kadi.weather.*`) | `0` erreur (faux positif de conformité) | Masqué par le bloc transitoire legacy |
| Audit strict isolé (`/tmp`, `follow_imports = silent`) | `python_version = 3.12`, `strict = True`, `ignore_missing_imports = True` | **`76` erreurs** dans `kadi/weather/` | `session.py` (42), `location.py` (8), `phenology.py` (8), `risk.py` (8), `hydrology.py` (5), `data.py` (4), `__init__.py` (1). Codes : `type-arg` (27), `assignment` (20), `union-attr` (16), `index` (8), `no-untyped-def` (4), `return-value` (1) |
| Audit strict avec dépendances (`/tmp`, `follow_imports = normal`) | Idem avec suivi des imports internes | **`94` erreurs** (`76` `kadi/weather` + **`18`** legacy) | `exchange_client.py` (4), `soilgrids.py` (4), `wfp_client.py` (3), `open_meteo.py` (2), `network.py` (2), `_sources/__init__.py` (1), `chirps.py` (1), `exceptions.py` (1) |

### 11.3 Tests hors réseau, couverture lignes/branches et `import-linter`

- **Suite météo ciblée (`pytest tests/weather -q`) :** `131 passed, 193 warnings in 2,13 s`.
- **Suite hors ligne complète (`pytest -m "not integration" -q`) :** `1130 passed, 1 skipped, 4 deselected, 219 warnings in 61,53 s`.
- **Contrats `import-linter` :** `5 kept, 0 broken` (43 fichiers, 85 dépendances).

| Fichier / périmètre | Stmts | Miss | Lignes seules | Branch | BrPart | Combiné lignes + branches | Écart vs seuil (`>= 90 %` / `>= 85 %`) |
|---|---:|---:|---:|---:|---:|---:|---|
| `kadi/weather/__init__.py` | 15 | 5 | 66,67 % | 2 | 0 | 58,82 % | `-31,18 pts` |
| `kadi/weather/data.py` | 244 | 71 | 70,90 % | 66 | 14 | 68,06 % | `-21,94 pts` |
| `kadi/weather/hydrology.py` | 154 | 38 | 75,32 % | 20 | 1 | 72,99 % | `-17,01 pts` |
| `kadi/weather/location.py` | 66 | 13 | 80,30 % | 14 | 1 | 82,50 % | `-7,50 pts` |
| `kadi/weather/phenology.py` | 233 | 100 | 57,08 % | 74 | 14 | 53,75 % | `-36,25 pts` |
| `kadi/weather/risk.py` | 199 | 39 | 80,40 % | 62 | 16 | 77,39 % | `-12,61 pts` |
| `kadi/weather/session.py` | 157 | 47 | 70,06 % | 36 | 10 | 69,43 % | `-20,57 pts` |
| **Total `kadi/weather/` (ciblé et global identiques)** | **1 068** | **313** | **70,69 %** | **274** | **56** | **68,18 %** | **`-21,82 pts` sous `90,00 %`** |
| `kadi/_sources/open_meteo.py` | 45 | 37 | 17,78 % | 6 | 0 | 15,69 % | Quasi non testé hors ligne |
| `kadi/_sources/chirps.py` | 124 | 16 | 87,10 % | 22 | 3 | 86,99 % | Correct (hors absence extra) |
| `kadi/_sources/soilgrids.py` | 123 | 9 | 92,68 % | 42 | 2 | 93,33 % | Élevé (mais teste fallback silencieux) |
| `kadi/_utils/network.py` | 17 | 7 | 58,82 % | 4 | 1 | 52,38 % | À remplacer par `kadi._http` |
| **Global `kadi/` (43 fichiers)** | **7 581** | **902** | **88,10 %** | **2 650** | **287** | **87,23 %** | `+2,23 pts` au-dessus de `85,00 %` |

---

## 12. Sécurité, effets de bord, performance et mémoire

### 12.1 Effets de bord mesurés en sous-processus isolé

- `import kadi` : **`45,13 ms`**, 0 module météo/legacy chargé (`CC-07` respecté à la racine).
- `import kadi.weather` : **`1 402,38 ms`** ; charge avidement `scipy`, `sqlite3`, `kadi._legacy`, `kadi._legacy.config`, `kadi._legacy.cache` et `kadi.exceptions` (mais ne charge pas `xarray`, `netCDF4`, `rioxarray`, `rasterio`, `shapely` ni `requests`).
- `Weather(lat=9.33, lon=2.63, name="Parakou")` avec `HOME` temporaire isolé : **`789,16 ms`** et **crée sur disque `~/.kadi` et `~/.kadi/cache.db`** (violation directe de `FR-WE-70`).

### 12.2 Points de sécurité relevés

- **Transport HTTP hors `kadi._http` (`CC-08` à `CC-10`) :** `open_meteo.py` et `soilgrids.py` utilisent `requests.get`, `chirps.py` utilise `urllib.request.urlopen` ; les URLs `OPENMETEO_API_URL` et `CHIRPS_BASE_URL` sont lues depuis l'environnement sans validation `https://`.
- **Désérialisation :** 0 usage de `pickle` dans `kadi/weather/` ni dans `kadi/_sources/` (déjà garanti par le scanner AST global `tests/security/test_deserialization_security.py`).
- **Journalisation et cache (`CC-15`, `CC-14`) :** `chirps.py` journalise les URLs et exceptions brutes ; `soilgrids.py` écrit un fichier JSON dans `~/.kadi/soilgrids_cache.json` en ajoutant sans déduplication et avale les erreurs de lecture/écriture.

### 12.3 Performance et mémoire (5 exécutions, jeux gelés 10 ans / 30 ans en lecture seule)

| Opération (jeu de données gelé) | Médiane | Min / Max | Pic mémoire (`tracemalloc`) | Budget spécifié / constat |
|---|---:|---:|---:|---|
| `onset` (30 ans, Nord/Sivakumar, `climate_daily_abomey_1991_2020.csv`) | `2,67 ms` | `2,23 / 3,49 ms` | `296,4 KiB` | `< 200 ms` : OK (attention : ne calcule que la dernière année) |
| `cessation` (30 ans, Nord) | `5,98 ms` | `4,53 / 7,48 ms` | `81,9 KiB` | `< 200 ms` : OK |
| `onset` (30 ans, Sud/Walter-Anyadike) | `6,88 ms` | `4,92 / 8,18 ms` | `45,8 KiB` | `< 200 ms` : OK |
| `cessation` (30 ans, Sud) | `3,92 ms` | `3,27 / 5,01 ms` | `63,5 KiB` | `< 200 ms` : OK |
| `gdd` (maïs 2020, 120 j) | `2,81 ms` | `2,00 / 3,91 ms` | `29,8 KiB` | Très rapide |
| `et0_hargreaves` (scalaire) | `0,04 ms` | `0,03 / 0,11 ms` | `1,8 KiB` | Négligeable |
| `et0_fao56_penman` (scalaire) | `0,02 ms` | `0,01 / 0,02 ms` | `0,3 KiB` | Négligeable |
| `water_balance` (10 ans, 3 650 j, `water_balance_daily_3650d_2011_2020.csv`) | `32,05 ms` | `31,55 / 38,04 ms` | `914,1 KiB` | `< 500 ms` : OK (marge `15x`) |
| `spi` (30 ans, fenêtre 3 mois) | `2,10 ms` | `1,51 / 2,51 ms` | `445,8 KiB` | Très rapide |
| `markov` (30 ans) | `6,49 ms` | `4,56 / 8,07 ms` | `1 075,4 KiB` | Très rapide |
| `hurst` (30 ans) | **`229,79 ms`** | `223,90 / 230,44 ms` | `36,1 KiB` | Opération la plus lente (boucles Python sur segments) |
| `rain_prob` (7 j, 30 ans hist) | `6,87 ms` | `5,32 / 8,02 ms` | `984,0 KiB` | Très rapide |

---

## 13. Dossiers de décisions ouvertes à trancher en T1

### 13.1 Porte d'architecture `D6` - CHIRPS et extra géospatial (statut : `open`)

**Faits mesurés en T0 :**
- L'URL configurée `https://data.chc.ucsb.edu/products/CHIRPS-2.0/africa_daily/tifs/p05` a retourné `HTTP 404` sur 5/5 sondes (`2024`, `2023`, `.tif.gz`, `.tif`, répertoires `p05/` et `p05/2024/`), et le job CI réseau `9613edc` a échoué par timeouts `> 60 s` et `HTTP 403`.
- L'implémentation actuelle télécharge 1 GeoTIFF par jour (jusqu'à `3 600` à `10 950` requêtes HTTP séquentielles pour 10 à 30 ans).
- La pile géospatiale représente **`~196,3 MiB`** (`~47,5 MiB` en base `xarray`/`netCDF4`/`shapely` + `~148,8 MiB` en extra `geospatial` `rioxarray`/`rasterio`/`pyproj`).

**Options comparées pour arbitrage (Mainteneur + Agronome) :**

| Option | Description | Avantages | Risques / inconvénients |
|---|---|---|---|
| **Option D6-A** | Conserver CHIRPS derrière un extra unifié `geo` (`xarray`, `netCDF4`, `shapely`, `rioxarray`, `rasterio`), mettre à jour l'endpoint CHC (ou fichiers annuels NetCDF CHIRPS au lieu de GeoTIFF journaliers N+1), imports paresseux + `ConfigurationError(extra="geo")` | Réduit l'installation de base de `~47,5 MiB` ; résout l'incohérence `geospatial` vs `geo` (`FR-IO-30`, `FR-DA-36`, `FR-WE-13`) ; préserve la précision satellite CHIRPS si une URL/format annuel fiable est vérifié | Coût de maintenance d'un serveur tiers sujet aux 403/404 ; nécessite de vérifier l'URL officielle CHIRPS 2.0/3.0 et de mettre à jour `extra="geospatial"` -> `"geo"` dans `kadi.io.netcdf` et `kadi.processing.normalize` (via DC) |
| **Option D6-B** | Retirer CHIRPS de v2.0.0 et s'appuyer exclusivement sur Open-Meteo Archive (`ERA5`) pour les précipitations, tout en déplaçant `xarray`, `netCDF4` et `shapely` vers un extra `geo` (sans `rioxarray`/`rasterio`) | Supprime totalement la dépendance raster lourde (`148,8 MiB`) et le risque 403/404/N+1 ; simplifie la fusion de séries | Perte de la source pluviométrique satellitaire calibrée station (CHIRPS) pour l'Afrique de l'Ouest ; nécessite DC sur `FR-WE-12`, `FR-WE-13`, `FR-WE-23` |
| **Option D6-C** | Maintenir Open-Meteo comme source par défaut en v2.0.0 et isoler CHIRPS en fournisseur optionnel activé uniquement explicitement (`source="chirps"` + extra `geo`) avec format annuel/mensuel et sans repli silencieux | Préserve le contrat `FR-WE-12`/`FR-WE-13` sans pénaliser les appels standards ni les utilisateurs sans extra `geo` | Même besoin de vérifier l'URL/format CHC et de maintenir la matrice CI avec/sans `geo` |

### 13.2 Décisions scientifiques et métier (`DE-1`, `DE-2`, `DE-6`, `QU-1`, `QU-4`)

| ID | Décideur + expert | Constat T0 et point critique à trancher | Statut T0 |
|---|---|---|---|
| `DE-1` | Mainteneur + Agronome/géomaticien | La bbox actuelle (`[2,5..12,5] x [-1,5..4,0]`) et même la bbox rectangulaire proposée (`[6,0..12,5] x [0,7..3,9]`) acceptent Lomé (`6,13° N, 1,22° E`). Arbitrer entre un polygone simplifié IGN/GADM du Bénin ou une bbox rectangulaire assumée avec ajustement du test `FR-WE-02`. | `open` |
| `DE-2` | Mainteneur + Expert climat/agronome | Confirmer les seuils `7,5° N` et `9,0° N`, la classification `"Centre"` (`bimodal` vs `hybrid` dans `Location.climate()`), et valider l'agrégation en cinq catégories du projet, inspirée de McKee et al. (1993) : la classification originale de McKee distingue sept catégories (trois niveaux humides, une catégorie proche de la normale et trois niveaux secs), alors que `FR-WE-62` regroupe les trois niveaux humides dans `wet` (`SPI >= 1,0`) et propose des bornes semi-ouvertes `normal` (`-1,0 <= SPI < 1,0`), `moderate` (`-1,5 <= SPI < -1,0`), `severe` (`-2,0 <= SPI < -1,5`) et `extreme` (`SPI < -2,0`) ; décision scientifique maintenue ouverte jusqu'à validation en T1 (sans modifier `FR-WE-62` en T0). | `open` |
| `DE-6` | Mainteneur + Expert climat/agronome | La formule actuelle `rain_prob` combine `0,7 * min(1, precip/(5*min_mm)) + 0,3 * markov` (avec propagation récursive). Justifier 70/30 ou calibrer par horizon J+1..J+7 et préciser le lien avec `precipitation_probability` natif d'Open-Meteo. | `open` |
| `QU-1` | Mainteneur + Conseiller de terrain | Confirmer CSV + JSON uniquement pour la fiche de localité UC-6 (`FR-X-01`, `FR-X-05`) ou ajouter un rendu Markdown/HTML imprimable hors ligne. | `open` |
| `QU-4` | Mainteneur + Formateur | Confirmer l'exposition de `Weather(..., simulated=True, seed=...)` (`FR-WE-73`, `CC-05`) et les règles de propagation obligatoire dans chaque dataclass de résultat. | `open` |

---

## 14. Écarts, anomalies classées et risques

| ID | Sévérité | Catégorie | Constat vérifié (fichier/ligne) | Impact | Action recommandée |
|---|---|---|---|---|---|
| `W-01` | **P1** | Dépendance externe / `D6` | `kadi/_sources/chirps.py` + `CHIRPS_BASE_URL` : `HTTP 404` (5/5 sondes T0), `HTTP 403`/timeouts CI, schéma N+1 requêtes/jour, repli silencieux | Acquisition CHIRPS cassée en production et latence extrême | Trancher `D6` en T1 avant toute migration CHIRPS |
| `W-02` | **P1** | Scientifique | `kadi/weather/hydrology.py:124-184` `et0_fao56_penman` : `z=200 m` figé, `rnl=0,2*Rs`, écart `-6,9 %` sur FAO-56 Ex. 18 (`3,6324` vs `3,9 mm/j`), 0 validation `humidity`/`wind_speed` | Calcul FAO-56 Penman-Monteith inexact | Réimplémenter FAO-56 Eq. 6-39 complète + validation `FR-WE-51`/`FR-WE-52` en T6 |
| `W-03` | **P1** | Scientifique | `kadi/weather/risk.py:438-460` `_severity` : `-1,0..1,0` -> `"mild"`, absence de `"extreme"` (`<-2,0`) | Interprétation agronomique erronée des conditions normales et sécheresses extrêmes | Corriger selon la classification validée en `DE-2` (agrégation en cinq catégories du projet inspirée de McKee et al., 1993) en T7 |
| `W-04` | **P1** | Architecture / Sécurité | `kadi/weather/session.py:96` -> `data.py:85` (`init_db()`) crée `~/.kadi/cache.db` dès `Weather()` (`FR-WE-70`, distinct de `CC-07` qui concerne l'import) ; séparément, l'accès SoilGrids est différé jusqu'à `Weather._init_component("hydrology")` (`session.py:160-168`), qui appelle alors `Hydrology.__init__` (`hydrology.py:59` -> `:76-77`) | Effet de bord disque à la construction de `Weather()` (`FR-WE-70`) et appel SoilGrids/disque dès l'initialisation différée de `Hydrology` si `soil_type=None` | Supprimer tout I/O dans `Weather.__init__` (`FR-WE-70`) et dans `Hydrology.__init__` en T2/T3/T6/T8 |
| `W-05` | **P1** | Contrat intermodules | `Weather.rain_prob` retourne un `dict` français au lieu de `RainProbabilityResult` (`kadi._types.RainForecast`) ; `kadi/market` attend ce `dict` | Non-conformité `FR-MA-39` / `FR-WE-71` / `FR-WE-74` | Implémenter `RainForecast` en T7/T8 et coordonner la transition des tests `market` |
| `W-06` | **P1** | Données / Provenance | Replis silencieux non tracés : CHIRPS -> Open-Meteo (`data.py:440`), cache expiré (`data.py:122,188`), SoilGrids -> `"ferrugineux"` (`soilgrids.py:404`), `precip` manquante -> `0.0` (`data.py:553`), Markov -> `0.5` (`risk.py:385`) | Masquage d'erreurs réelles et confusion observation/fallback (`CC-01`, `FR-WE-12`, `FR-WE-21`) | Supprimer tout fallback silencieux et tracer `ProvenanceEntry` |
| `W-07` | **P2** | Géographie / `DE-1` | `location.py:76` : bbox `[2,5..12,5] x [-1,5..4,0]` et même `[6,0..12,5] x [0,7..3,9]` acceptent Lomé (`6,13, 1,22`) ; `Location` mutable et zones françaises | Rejet frontalier `FR-WE-02` non satisfait ; `FR-WE-04` et `CC-11` violés | Trancher `DE-1` en T1 et migrer vers `dataclass(frozen=True)` en T2 |
| `W-08` | **P2** | Qualité / Couverture | `kadi/weather/` à `68,18 %` combiné (`phenology.py` `53,75 %`, `cessation()` `0 %`, `runoff_cn()` `0 %`, `open_meteo.py` `15,69 %`) ; 0 marqueur `requirement` | Risque élevé de régressions non détectées | Créer les suites v2 (`unit`, `property`, `security`, `integration`) >= 90 % |
| `W-09` | **P2** | Scientifique | `spi` utilise `window * 30` jours (écart `0,0457 > 0,01` sur UC-2) ; `water_balance` fige `kc="mid"` et `dr_init=0` ; divergence `soil_crop_params.json` (`taw=120` vs `150`, `kc.late=0,6` vs `0,35`) | Incohérence entre code, oracles et tolérances | Aligner les formules et paramètres sourcés en T1/T6/T7 |
| `W-10` | **P2** | Ergonomie / Performance | `Weather.et0_hargreaves()` charge 120 mois d'historique + SoilGrids ; `Weather.drought("spi")` charge `forecast` ; `WeatherLoader._from_cache` ignore `source` | Appels réseau inutiles et collision de cache entre sources | Corriger l'orchestration paresseuse et les clés `CacheStore` en T3/T8 |
| `W-11` | **P2** | Sécurité réseau | `open_meteo.py`, `chirps.py`, `soilgrids.py` et `_utils/network.py` contournent `kadi._http` (pas de HTTPS strict, timeouts figés, sleep constant) ; `ResourceWarning` SQLite non fermé | Violation `CC-08`, `CC-09`, `CC-10` et fuites de descripteurs | Migrer tous les connecteurs météo sur `kadi._http` et `kadi.cache.CacheStore` |
| `W-12` | **P3** | Dette / Maintenance | 155 erreurs Ruff, 7/7 fichiers non formatés, 76 erreurs mypy strict, 4 fonctions `C901 > 10`, 58 alias dépréciés, code mort `_walter_anyadike` et `_utils/coordinates.py` | Maintenance coûteuse et non-conformité `ADR-0004` / `ADR-0006` | Éliminer lors de la réécriture v2 T2-T9 |

---

## 15. Proposition de découpage des lots post-T0

Afin d'harmoniser le plan directeur (`00-phase-4-kadi-weather-plan.md`) et le plan T0 (`01-plan-t0-audit-initial-kadi-weather.md`), le découpage progressif suivant est proposé pour approbation en T1 :

| Lot | Périmètre | Prérequis / gates bloquantes |
|---|---|---|
| **T1** | Arbitrage `D6` (ADR dédié), `DE-1`, `DE-2`, `DE-6`, `QU-1`, `QU-4` ; contrats météo (`weather-contracts.md`), noms publics v2 (`history`, `growing_degree_days`, `rain_probability`), types résultats immuables et sources des paramètres culturaux/sols | Approbation T0 |
| **T2** | `kadi.weather.location` (`Location` frozen, validation `DE-1`, zones anglaises `DE-2`, `kadi.errors`, `kadi.config`) | `DE-1`, `DE-2`, contrats T1 |
| **T3** | `kadi.weather.providers.open_meteo` (sur `kadi._http`, `CacheStore` TTL surchargeable, horloge injectable) + `kadi.weather.series` (continuité journalière, trous `<= 3j`, `ValidationError` bornes, provenance) | Contrats T1 |
| **T4** | `kadi.weather.providers.chirps` (uniquement si maintenu par `D6`, extra `geo` + `ConfigurationError`) et `kadi.weather.providers.soilgrids` (sur `kadi._http` + `CacheStore`, sans fallback silencieux) | **`D6` tranchée** |
| **T5** | `kadi.weather.season` (Sivakumar, Walter-Anyadike bimodal, cessation `>= onset`, `reliable=False < 30 ans`, oracles synthétiques) + `kadi.weather.growth` (`CROP_PARAMS` sourcé, GDD) | `DE-2`, oracles synthétiques T1 |
| **T6** | `kadi.weather.water` (`et0_hargreaves`, `et0_penman_monteith` FAO-56 Eq. 6-39 complet, `runoff` SCS-CN AMC I-III, `soil_parameters`, `crop_coefficient`, `water_balance` avec invariants Hypothesis) | Contrats et paramètres sols/Kc T1 |
| **T7** | `kadi.weather.drought` (`spi` mensuel calendaire `<= 0,01`, agrégation SPI en 5 catégories inspirée de McKee et al. 1993 validée en `DE-2`, `markov_transitions`, `hurst_exponent`, `rain_probability` conforme `DE-6` et `RainProbabilityResult`) | `DE-2`, `DE-6` |
| **T8** | Façade `kadi.weather.Weather` (0 I/O au constructeur, `RainForecast`, `simulated=True` si `QU-4`, provenance, dataclasses typés, retrait `WeatherSession` de `kadi/__init__.py`) + intégration hors ligne UC-2 / UC-3 / UC-6 / UC-8 | `QU-1`, `QU-4`, lots T2-T7 |
| **T9** | Qualité, tests de mutation (`>= 70 %` sur `water`, `drought`, `season`, `growth`), couverture `>= 90 %`, matrice `traceability-matrix.csv`, promotion `module-migration-registry.json` et clôture Phase 4 | Lots T2-T8 + CI Python 3.12/3.13/3.14 |

---

## 16. Critères d'acceptation T0 et validation du mainteneur

Tous les critères techniques d'audit et de caractérisation de la section 13 de `docs/process/phase-4/01-plan-t0-audit-initial-kadi-weather.md` ont été exécutés et vérifiés sur `ec0af4ad459c4cd08ce191d9972d6f1e1fa05c49` (sans aucune modification de code, de dépendance, de registre ou d'oracle gelé).

**Validation attendue :** revue du mainteneur sur ce rapport T0 et ses 3 annexes (`weather-api-inventory.md`, `weather-dependency-map.md`, `weather-requirements-tests-matrix.csv`), puis ouverture du lot **T1** pour trancher formellement `D6`, `DE-1`, `DE-2`, `DE-6`, `QU-1` et `QU-4` avant tout lot de code Phase 4.
