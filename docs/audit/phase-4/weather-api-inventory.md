# Inventaire de l'API actuelle de `kadi.weather` (Phase 4 - T0)

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 (`delsDin/kadipy`) |
| Branche d'audit | `docs/phase4-t0-weather-audit` |
| SHA complet audité | `ec0af4ad459c4cd08ce191d9972d6f1e1fa05c49` (`ec0af4a`) |
| Date UTC | `2026-12-27` |
| Périmètre | `kadi/weather/` (7 modules Python + `README.md`) et exports racine dans `kadi/__init__.py` |
| Statut module | `not_started` (inchangé pendant T0) |

---

## 1. Synthèse quantitative des fichiers de `kadi/weather/`

| Fichier | Lignes | Taille (octets) | Classes | Fonctions module | Méthodes / propriétés de classe | Effets de bord identifiés |
|---|---:|---:|---|---|---:|---|
| `kadi/weather/__init__.py` | 65 | 1 756 | Aucune | `__getattr__` | 0 | Importe avidement les 6 sous-modules (charge `scipy`, `sqlite3`, `kadi._legacy`, `kadi.exceptions`) |
| `kadi/weather/location.py` | 262 | 8 851 | `Location` | Aucune | 13 (dont 5 dépréciées/alias) | Lit `kadi._legacy.config.CONFIG` à l'initialisation |
| `kadi/weather/data.py` | 807 | 30 948 | `WeatherLoader` | `__getattr__` | 22 (dont 13 dépréciées/alias) | `init_db()` dans `__init__` crée `~/.kadi/cache.db` ; lecture/écriture SQLite ; appels Open-Meteo et CHIRPS |
| `kadi/weather/phenology.py` | 620 | 24 052 | `Phenology` | Aucune | 17 (dont 9 dépréciées/alias) | Aucun I/O direct ; utilise `pd.Timestamp.now()` dans `gdd()` |
| `kadi/weather/hydrology.py` | 532 | 18 868 | `Hydrology` | Aucune | 19 (dont 11 dépréciées/alias) | Si `soil_type=None`, `__init__` appelle `fetch_soil_type()` (cache JSON `~/.kadi/soilgrids_cache.json` + API SoilGrids) |
| `kadi/weather/risk.py` | 630 | 23 404 | `Risk` | `__getattr__` | 15 (dont 8 dépréciées/alias) | Import avide de `scipy.stats` ; aucun I/O direct |
| `kadi/weather/session.py` | 614 | 20 834 | `Weather` | `__getattr__` | 25 (dont 12 dépréciées/alias) | `Weather.__init__` instancie `WeatherLoader` qui appelle `init_db()` sur disque |
| `kadi/weather/README.md` | 179 | 5 368 | Documentation | N/A | N/A | Exemples v1.2 en français ; annonce `et0_fao56_penman` hors `water_balance()` et `extreme_weather_alerts()` non implémentée |
| **Total code Python** | **3 530** | **128 713** | **6** | **4** | **111** | **58 méthodes/propriétés ou hooks sont des alias dépréciés v1.x** |

---

## 2. Exports publics et mécanismes de rétrocompatibilité (`__all__` et `__getattr__`)

### 2.1 Exports racine (`kadi/__init__.py`)

| Symbole | Mécanisme | Cible actuelle | Statut v2.0.0 cible (ADR-0004) |
|---|---|---|---|
| `kadi.Weather` | `_LAZY_EXPORTS` (PEP 562) | `kadi.weather.session.Weather` | À conserver (façade v2) |
| `kadi.WeatherSession` | `_DEPRECATED` (`__getattr__`, `DeprecationWarning`) | `kadi.Weather` | À retirer en Phase 4 |

### 2.2 Exports du package `kadi/weather/__init__.py`

- `__all__` : `["Weather", "Location", "WeatherLoader", "Phenology", "Hydrology", "Risk"]`
- `_DEPRECATED` via `__getattr__` (`DeprecationWarning` en français) :
  - `WeatherSession` -> `Weather`
  - `WeatherData` -> `WeatherLoader`
  - `RiskIndicators` -> `Risk`

### 2.3 Hooks `__getattr__` dans les sous-modules

- `kadi/weather/data.py` : `WeatherData` -> `WeatherLoader`
- `kadi/weather/risk.py` : `RiskIndicators` -> `Risk`
- `kadi/weather/session.py` : `WeatherSession` -> `Weather`
- `kadi/_sources/chirps.py` : 5 anciens noms privés français (`_chirps_disponible_pour`, `_chemin_raster_cache`, `_construire_url`, `_telecharger_et_decouper_raster`, `_extraire_valeur_ponctuelle`)
- `kadi/_sources/soilgrids.py` : 5 anciens noms privés français (`_charger_cache`, `_sauvegarder_cache`, `_chercher_dans_cache`, `_traduire_classe_wrb`, `_appeler_api_soilgrids`)

---

## 3. Catalogue détaillé par module

### 3.1 `kadi/weather/location.py` (`Location`)

| Symbole | Signature observée | Retour / type réel | Exceptions levées | Écarts notables par rapport à v2.0.0 (`FR-WE-01..04`, `CC-11`) |
|---|---|---|---|---|
| `Location.__init__` | `(lat=None, lon=None, name=None, *, latitude=None, longitude=None)` | `None` (objet mutable) | `TypeError`, `kadi.exceptions.LocationError` | Mutable (violation `FR-WE-04`) ; accepte `latitude`/`longitude` dépréciés ; lève `LocationError` au lieu de `kadi.errors.ValidationError` ; bornes lues dans `CONFIG["weather"]["gps_validation_bbox"]` (`lat [2.5, 12.5]`, `lon [-1.5, 4.0]`) incompatibles avec `DE-1` et ne rejetant pas Lomé (`6.13, 1.22`) |
| `Location._detect_zone` | `()` | `str` (`"Sud"`, `"Centre"`, `"Nord"`) | Aucune | Noms de zones en français (`FR-WE-03` exige `south`, `centre`, `north`) |
| `Location._regime` | `()` | `str` (`"bimodal"`, `"unimodal"`) | Aucune | Cohérent sur les noms ; dépend de la classification `DE-2` |
| `Location.climate` | `()` | `dict` (`Tbase`, `onset_method`) | Aucune | Retourne `onset_method="hybrid"` pour `"Centre"` alors que `Phenology.onset()` exécute `"Walter-Anyadike bimodal"` |
| `Location.to_dict` | `()` | `dict` (`name`, `lat`, `lon`, `zone`, `regime`) | Aucune | Sérialisation brute non typée |
| Alias dépréciés | `detect_zone()`, `get_climate_params()`, propriétés `latitude`, `longitude`, `climate_regime` (getters + setters) | `str` / `dict` / `float` | `DeprecationWarning` | À retirer (ADR-0004) ; les setters renforcent la mutabilité |

### 3.2 `kadi/weather/data.py` (`WeatherLoader`)

| Symbole | Signature observée | Retour / type réel | Exceptions levées | Écarts notables par rapport à v2.0.0 (`FR-WE-10..24`) |
|---|---|---|---|---|
| `WeatherLoader.__init__` | `(location: Location, cache_dir: str = None)` | `None` | Erreurs SQLite éventuelles | Exécute `init_db()` dès la construction (I/O disque `~/.kadi/cache.db`) ; paramètre `cache_dir` ignoré |
| `WeatherLoader.get_forecast` | `(days: int = 7, refresh: bool = False)` | `pd.DataFrame` | `kadi.exceptions.OfflineError` | Ne valide pas `days` dans `1..16` (`FR-WE-11`) ; utilise `datetime.now()` naïf ; repli silencieux sur cache expiré (`source="cached_offline"`) ; aucune provenance structurée |
| `WeatherLoader.get_historical` | `(months: int = 120, refresh: bool = False, source: str = None)` | `pd.DataFrame` | `kadi.exceptions.OfflineError` | Approxime `days = months * 30` ; vérifie le cache sans filtrer sur `source` (collision entre `openmeteo`, `chirps` et `both`) ; repli silencieux sur cache expiré |
| `WeatherLoader._from_cache` | `(start: str, end: str)` | `pd.DataFrame` | Erreurs SQLite | Dépend de `kadi._legacy.cache.get_connection` ; schéma SQLite dédié `weather_data` distinct de `kadi.cache.CacheStore` |
| `WeatherLoader._to_cache` | `(data: pd.DataFrame, kind: str)` | `None` | Erreurs SQLite | Écrit `humidity=0.0` par défaut si absente (confond donnée manquante et `0 %`) ; écrit `confidence=1.0` en dur |
| `WeatherLoader._fetch_forecast` | `(days: int = 7)` | `pd.DataFrame` | `SourceError` | Appelle `kadi._sources.fetch_forecast` + `kadi._utils.network.fetch_with_retry` (`time.sleep` fixe, pas `kadi._http`) |
| `WeatherLoader._fetch_historical` | `(days: int = 7, source: str = "both")` | `pd.DataFrame` | `SourceError` | Repli silencieux CHIRPS -> Open-Meteo en cas d'exception ou résultat vide (contredit `FR-WE-12` et `CC-01`) ; import local inutilisé `date as date_type` |
| `WeatherLoader._normalize` | `(raw: pd.DataFrame)` | `pd.DataFrame` | Aucune | Remplace les valeurs aberrantes (`[-5, 55]` et pluie `< 0`) silencieusement au lieu de lever `ValidationError` (`FR-WE-22`) ; ne réindexe pas les dates manquantes (`FR-WE-20`) ; interpole aussi `precipitation` puis remplit TOUS les `NaN` restants par `0.0`, même pour trous `> 3` jours (contredit `FR-WE-21`) ; `limit_direction="both"` extrapole aux bords |
| `WeatherLoader._unify_temp` | `(df: pd.DataFrame)` (staticmethod) | `pd.DataFrame` | Aucune | Mutate le DataFrame en place ; noms de colonnes sans unités (`temperature_min`, `temperature_max`, `temperature_mean` au lieu de `temp_min_c`, etc.) |
| Alias dépréciés | `fetch_forecast`, `fetch_historical`, `forecast_data`, `historical_data`, `data_source`, `_normalize_data`, `_get_from_cache`, `_save_to_cache`, `_fetch_forecast_data`, `_fetch_historical_data` | Divers | `DeprecationWarning` | 13 membres dépréciés à supprimer (ADR-0004) |

### 3.3 `kadi/weather/phenology.py` (`Phenology`)

| Symbole | Signature observée | Retour / type réel | Exceptions levées | Écarts notables par rapport à v2.0.0 (`FR-WE-30..44`) |
|---|---|---|---|---|
| `Phenology.__init__` | `(location, rainfall_data: pd.Series, temperature_data: pd.DataFrame)` | `None` | Aucune | Table `self.crop` instanciée et mutable par objet (5 cultures : `maize`, `rice`, `cassava`, `sorghum`, `tomato` + alias français `manioc`) au lieu d'une constante `kadi.weather.growth.CROP_PARAMS` documentée (`FR-WE-41`) |
| `Phenology.onset` | `(threshold: int = 120)` | `dict` (`onset_date`, `onset_1`, `onset_2`, `algorithm`, `zone`, `confidence`) | `kadi.exceptions.DataError` | Paramètre `threshold` non utilisé ; calcule uniquement sur la dernière année (`index[-1].year`) ; variable `annual_precip` inutilisée (L114) ; `confidence` figé (`0.85`/`0.80`) ; ne vérifie pas les 30 ans de climatologie (`reliable=False` absent, `FR-WE-36`) ; `zone` en français |
| `Phenology.cessation` | `()` | `dict` (`cessation_date`, `cessation_1`, `cessation_2`, `duration_days`, `total_rainfall`, `zone`) | `kadi.exceptions.DataError` | **0 % de couverture dans `tests/weather/`** ; ne vérifie jamais que `cessation >= onset` (`FR-WE-35`) ; `duration_days` toujours `0` pour Sud/Centre ; fenêtre S2 s'arrête au `12-15` (vs `12-31`) ; `reliable=False` absent |
| `Phenology.gdd` | `(crop: str, start, end=None)` | `dict` (`gdd_accumulated`, `crop`, `gdd_total_cycle`, `pct_cycle`, `phenology_stage`) | `CropError`, `DataError` | Lève `CropError` sans lister les cultures acceptées (contredit `FR-WE-43` qui exige `ValidationError` listant les cultures) ; `end=None` utilise `pd.Timestamp.now()` naïf ; les jours partiellement `NaN` sont comptés `0` par `.sum()` ; formule sans plafond thermique supérieur (confirmé par oracle UC-2 `2004.35` vs `1906.30`) |
| `Phenology._sivakumar` | `(search_start_date, trigger_days=3, trigger_amount=20.0, dry_spell_window=30, max_dry_spell=7)` | `Optional[pd.Timestamp]` | Aucune | Ne vérifie pas la borne de fin d'année (peut déborder sur l'année suivante si la série couvre plusieurs années, risque `FR-WE-32`) |
| `Phenology._walter_anyadike` | `(year: int, annual_precipitation: float)` | `Optional[pd.Timestamp]` | Aucune | **Code mort** (jamais appelée ; remplacée par `_walter_anyadike_bimodal`) |
| `Phenology._walter_anyadike_bimodal` | `(year: int, season: str)` | `Optional[pd.Timestamp]` | Aucune | Complexité cyclomatique `C901 = 11 > 10` ; `except Exception: return None` avale les erreurs |
| `Phenology._cessation_in_window` | `(year_data, start_date, end_date, threshold_mm=20.0)` | `Optional[pd.Timestamp]` | Aucune | 0 % de couverture en tests unitaires |
| Alias dépréciés | `growing_degree_days`, `rainfall_data`, `temperature_data`, `onset_date`, `crop_params` | Divers | `DeprecationWarning` | 9 membres dépréciés à supprimer (ADR-0004) |

### 3.4 `kadi/weather/hydrology.py` (`Hydrology`)

| Symbole | Signature observée | Retour / type réel | Exceptions levées | Écarts notables par rapport à v2.0.0 (`FR-WE-50..58`) |
|---|---|---|---|---|
| `Hydrology.__init__` | `(location, rainfall_data, temperature_data, soil_type=None, crop="maize")` | `None` | `ValidationError` (si sol invalide) | Si `soil_type=None`, déclenche `_resolve_soil` -> `fetch_soil_type()` (cache JSON + appels réseau SoilGrids + fallback statique `"ferrugineux"` silencieux) |
| `Hydrology.et0_hargreaves` | `(tmin: float, tmax: float, day_of_year: int)` | `float` (ou `np.ndarray` en interne) | Aucune | Accord exact à 4 décimales avec l'oracle UC-3 FAO-56 Eq. 52 (`sum=543.3461 mm`), mais signature typée `float` alors que l'implémentation accepte aussi des `np.ndarray` sans validation de bornes (`day_of_year`, `tmin > tmax`) |
| `Hydrology.et0_fao56_penman` | `(tmin, tmax, humidity, wind_speed, solar_rad)` | `float` | Aucune | **Écart scientifique P1 :** altitude figée à `z=200.0 m`, `rnl = 0.2 * solar_rad` simplifié (non conforme à FAO-56 Eq. 39), produit `3.6324 mm/j` contre `3.9 mm/j` sur l'exemple 18 FAO-56 (`-6,9 %`) ; aucune validation de `humidity` dans `[0, 100]` ni `wind_speed >= 0` (`FR-WE-52`) |
| `Hydrology.runoff_cn` | `(precipitation: float, prior_5d_rain: float = 0.0)` | `float` | Aucune | **0 % de couverture unitaire** (lignes 206-225 non couvertes ; `water_balance()` duplique la formule vectorisée) |
| `Hydrology.water_balance` | `()` | `pd.DataFrame` | `kadi.exceptions.DataError` | Colonnes en français (`pluie_eff`, `evapotransp`, `deficit_eau`, `reserve_utile`, `stress_hydrique_index`, sans unités) ; `kc` figé au stade `"mid"` sur toute la série ; `dr = 0.0` initial (réserve pleine, écart vs `initial_reserve_ratio=0.5` dans `soil_crop_params.json`) |
| `Hydrology.soil_params` | `(soil_type: str)` | `dict` (`taw`, `cn_amc2`, `ksat`) | `kadi.exceptions.ValidationError` | Noms de sols en français (`ferrugineux`, `ferrallitique`, `sableux`, `limoneux`) ; `taw` de `limoneux` vaut `150.0` vs `120.0` dans `soil_crop_params.json` ; aucune source bibliographique vérifiée |
| `Hydrology.crop_kc` | `(crop: str, stage: str)` | `float` | `kadi.exceptions.CropError` | Stade inconnu retourne silencieusement `1.0` au lieu de lever `ValidationError` (`FR-WE-57`) ; stade nommé `"ini"` au lieu de `"initial"` (`FR-WE-57`) ; `maize.end=0.35` vs `0.6` dans `soil_crop_params.json` |
| Alias dépréciés | `compute_water_balance`, `get_soil_params`, `get_crop_coefficients`, `rainfall_data`, `temperature_data`, `balance_result`, `soil_params_attr`, `_resolve_soil_type_from_cache` | Divers | `DeprecationWarning` | 11 membres dépréciés à supprimer (ADR-0004) |

### 3.5 `kadi/weather/risk.py` (`Risk`)

| Symbole | Signature observée | Retour / type réel | Exceptions levées | Écarts notables par rapport à v2.0.0 (`FR-WE-60..67`, `FR-MA-39`) |
|---|---|---|---|---|
| `Risk.__init__` | `(location, rainfall_historical: pd.Series, forecast_data: pd.DataFrame)` | `None` | Aucune | Attribue des données mutables sans copie |
| `Risk.drought` | `(method="spi", window=3, window_months=None)` | `dict` | `ValidationError`, `DataError` | Paramètre déprécié `window_months` ; retour `dict` dynamique non typé |
| `Risk.spi` | `(window=3, window_months=None)` | `float` | `DataError` | Approxime `days = window * 30` (rolling journalier au lieu d'agrégation mensuelle calendaire : écart `0.0457` vs oracle McKee 3m sur Abomey `-0.5043` vs `-0.55`) ; ne valide pas `window >= 1` |
| `Risk.markov` | `(thresh: float = 1.0)` | `dict` (`p_dry_dry`, `p_dry_wet`, `p_wet_dry`, `p_wet_wet`) | `DataError` | Ignore correctement les paires avec `NaN` (`test_issue_198`, `FR-WE-64`) ; arrondit à 2 décimales (la somme d'une ligne peut diverger légèrement de `1.0` sur des valeurs exactes) |
| `Risk.hurst` | `(window: int = 1095)` | `float` dans `[0.01, 0.99]` | `DataError` (`< 100` jours) | Ne filtre pas les `NaN` dans `self.rainfall.values` (`np.std`/`np.mean` propagent `NaN`) ; retourne `0.5` si `< 3` fenêtres ; complexité temps élevée (`229.8 ms` sur 30 ans) |
| `Risk.rain_prob` | `(days: int = 1, min_mm: float = 1.0)` | `dict` (`tomorrow`, `N_days`, `message`, `recommendation`) | `ValidationError`, `DataError` | Complexité `C901 = 11 > 10` ; messages en français ; repli silencieux `p_wet_if_wet=0.5` si Markov échoue ; pondération `70/30` non validée (`DE-6`) ; **ne retourne pas `RainProbabilityResult` et ne satisfait pas le Protocol `RainForecast`** (`FR-MA-39`) |
| `Risk._severity` | `(spi: float)` | `str` | Aucune | **Anomalie scientifique P1 (`SPEC-004` / `DE-2` / `FR-WE-62`) :** retourne `"mild"` pour `-1.0 <= spi <= 1.0` (conditions normales), `"no_drought"` pour `spi > 1.0`, et omet la catégorie `"extreme"` (`SPI < -2.0`) de l'agrégation en 5 catégories inspirée de McKee et al. (1993) |
| Alias dépréciés | `drought_index`, `markov_transition`, `hurst_exponent`, `rain_probability`, `rainfall_historical`, `forecast_data` | Divers | `DeprecationWarning` | 8 membres dépréciés à supprimer (ADR-0004) ; noter que la méthode v2 cible s'appellera `rain_probability` (`FR-WE-71`, `RainForecast`) |

### 3.6 `kadi/weather/session.py` (`Weather`)

| Symbole | Signature observée | Retour / type réel | Exceptions levées | Écarts notables par rapport à v2.0.0 (`FR-WE-70..74`, `CC-05`, `CC-07`) |
|---|---|---|---|---|
| `Weather.__init__` | `(lat=None, lon=None, name=None, cache=None, latitude=None, longitude=None, cache_dir=None)` | `None` | `TypeError`, `LocationError` | **Violation `FR-WE-70` :** instancie `WeatherLoader` qui appelle `init_db()` et crée `~/.kadi/cache.db` (mesuré : `789 ms` en sous-processus) ; aucun paramètre `simulated: bool = False` (`FR-WE-73`, `QU-4`) |
| `Weather.forecast` | `(days: int = None)` | `dict` (`location`, `data`, `source`, `last_updated`) | `OfflineError` | Plafonne silencieusement `days > max_forecast_days` (`15`) au lieu de lever `ValidationError` au-delà de `16` (`FR-WE-11`) ; horodatage `pd.Timestamp.now()` naïf ; retour `dict` brut |
| `Weather.historical` | `(metric="all", months=120, source=None, months_back=None)` | `pd.DataFrame` | `OfflineError` | Nom cible v2 : `history` (`FR-WE-71`) ; invalide tous les composants paresseux à chaque appel |
| `Weather.gdd` / `growing_degree_days` | `(crop, start, end=None)` | `dict` | `CropError`, `DataError` | Nom cible v2 : `growing_degree_days` (`FR-WE-71`), actuellement marqué déprécié au profit de `gdd` (inversion à clarifier selon `EXIGENCE.md`) |
| `Weather.onset` / `cessation` | `()` | `dict` | `DataError` | Retours `dict` bruts sans `input_provenance` ni `simulated` (`FR-WE-74`) |
| `Weather.drought` / `drought_index` | `(method="spi", window=3, window_months=None)` | `dict` | `ValidationError`, `DataError` | Charge aussi les prévisions via `_init_component("risk")` même pour `method="spi"` (appel réseau forecast inutile pour le SPI !) |
| `Weather.rain_prob` / `rain_probability` | `(days=1, min_mm=1.0, ...)` | `dict` | `ValidationError`, `DataError` | Ne satisfait pas `RainForecast.rain_probability(days: int = 1) -> RainProbabilityResult` (`FR-MA-39`, `FR-WE-71`) |
| `Weather.water_balance` | `(crop="maize", soil_type=None)` | `pd.DataFrame` | `DataError`, `ValidationError`, `CropError` | Mute temporairement `self.hydrology.crop` (non restauré) et `soil_type` (restauré dans `finally`) ; déclenche SoilGrids au premier appel même si `soil_type` est fourni explicitement ! |
| `Weather.et0_hargreaves` | `(tmin, tmax, day_of_year)` | `float` | `OfflineError` | **Défaut P2 :** appelle `_init_component("hydrology")` -> télécharge 120 mois d'historique + SoilGrids juste pour calculer une formule pure scalaire de 3 flottants ! |
| Alias dépréciés | `_ensure_data`, `_ensure_components`, `growing_degree_days`, `drought_index`, `rain_probability`, `_init_all_components`, `cache_dir`, `weather_data`, `risk_indicators` | Divers | `DeprecationWarning` | 12 membres dépréciés à aligner/supprimer selon contrats T1 |

---

## 4. Points de nommage à trancher en T1

Une inversion existe entre les noms v1.2.2 et les noms cibles `FR-WE-71` / `kadi._types.RainForecast` :
- `Weather.historical` (v1.2) vs `Weather.history` (`FR-WE-71`) ;
- `Weather.gdd` (v1.2, `growing_degree_days` déprécié) vs `Weather.growing_degree_days` (`FR-WE-71`, `FR-WE-40`) ;
- `Weather.rain_prob` (v1.2, `rain_probability` déprécié) vs `Weather.rain_probability` (`FR-WE-71`, `kadi._types.RainForecast`, `FR-MA-39`).

Ces signatures seront figées formellement lors du lot T1 avant toute implémentation.
