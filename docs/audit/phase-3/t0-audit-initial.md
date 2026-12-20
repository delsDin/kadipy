# Rapport d'audit initial et de caractérisation (Phase 3, T0)

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 |
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| Branche d'audit | `docs/phase3-t0-audit` |
| SHA de référence | `dc302a3205ca3ec7ad870a8b695881bd43b1c01c` (`dc302a3`) |
| Date de l'audit | 2026-12-20 |
| Environnement | `.kadi_venv` (Python 3.14.4, uv 0.11.16) |
| Statut | Audit exécuté et vérifié (aucun fichier de production ni de test modifié) |

> **Règle de T0 respectée :** cet audit établit une photographie vérifiable avant toute réécriture de `kadi.io` et `kadi.processing`. Aucun fichier de `kadi/`, aucun test historique, aucune dépendance et aucun oracle de `tests/reference/` n'a été modifié ni supprimé.

---

## 1. Contexte reproductible (T0.1)

### 1.1 État Git au démarrage

- **Branche de référence :** `refactor/v2.0.0`, alignée sur `origin/refactor/v2.0.0` au commit `dc302a3205ca3ec7ad870a8b695881bd43b1c01c` (`test(core): add Hypothesis property-based tests for technical foundation invariants (#328)`).
- **Branche d'audit créée :** `docs/phase3-t0-audit` depuis `dc302a3`.
- **Dépôt distant :** `origin = git@github.com:delsDin/kadipy.git` (fraîcheur vérifiée par `git fetch origin`).
- **Fichiers préexistants non suivis au démarrage :** `docs/process/phase-3/01-plan-implementation-io-processing.md`, `docs/process/phase-3/02-plan-t0-audit-initial-et-caracterisation.md` (inclus dans la PR d'audit sur décision explicite du mainteneur) et `ANALYSE-PR.md` (note externe exclue de l'audit et du suivi Git).
- **Worktree historique :** `../kadipy-v1.2.2-baseline` sur `5dc0282` (tag `v1.2.2`), intact.

### 1.2 Outils et environnement `.kadi_venv`

| Outil | Version observée | Disponibilité |
|---|---|---|
| Python système (`python3`) | Python 3.14.4 | Disponible |
| Python projet (`.kadi_venv/bin/python`) | Python 3.14.4 | Disponible (conforme `ADR-0005`, `>=3.12`) |
| `uv` (`~/.local/bin/uv`) | `0.11.16` | Disponible |
| `pytest` (`.kadi_venv/bin/python -m pytest`) | `9.2.0` | Disponible |
| `ruff` (`.kadi_venv/bin/ruff`) | `0.17.7` | Disponible |
| `mypy` (`.kadi_venv/bin/mypy`) | `2.4.1` (compiled: yes) | Disponible |
| `import-linter` (`.kadi_venv/bin/lint-imports`) | `2.17` | Disponible |
| `rg` (ripgrep) | Absent | Non installé ; remplacé par `git grep`, `grep -rn` et inspection AST Python |

---

## 2. Inventaire des modules et interfaces historiques (T0.2)

### 2.1 Arborescence Python recensée

- `kadi/io/` : 1 fichier Python (373 lignes) : `kadi/io/__init__.py`.
- `kadi/kidas/` : 13 fichiers Python (5 866 lignes au total) + `kadi/kidas/README.md` :
  - `kadi/kidas/__init__.py` (155 L), `cache.py` (647 L), `cleaner.py` (718 L), `normalizer.py` (674 L), `pipeline.py` (880 L), `validator.py` (638 L) ;
  - `kadi/kidas/sources/__init__.py` (81 L), `base.py` (197 L), `csv_source.py` (471 L), `excel_source.py` (426 L), `json_source.py` (362 L), `netcdf_source.py` (401 L), `api_source.py` (441 L).
- `kadi/_sources/` : 6 fichiers Python (1 711 lignes au total) :
  - `kadi/_sources/__init__.py` (60 L), `chirps.py` (386 L), `exchange_client.py` (199 L), `open_meteo.py` (141 L), `soilgrids.py` (434 L), `wfp_client.py` (491 L).

### 2.2 Table d'inventaire détaillée

| Ancien chemin et symbole | API historique (signature et visibilité) | Responsabilité observée | Entrées / sorties | Erreurs levées | Effets de bord observés | Dépendances | Destination provisoire | Exigences candidates | Confiance |
|---|---|---|---|---|---|---|---|---|---|
| `kadi/io/__init__.py` (`__all__`: 19 symboles) | `read_csv/excel/json/netcdf/api`, `write_csv/excel/json/netcdf/api`, `write`, `info`, `ping`, réexports `Source`, `*Source` ; tous acceptent `**kwargs` | Façade mince d'E/S déléguant 100 % à `kadi.kidas.sources.*` et dispatch par extension dans `_detect_source()` | Chemin/URL + `DataFrame` -> `DataFrame`, `bool`, `dict`, `Any` | `ValueError` (extension inconnue), `ImportError` (NetCDF absent) | Importe `kadi.kidas.sources.*` au chargement (et `xarray` via `netcdf_source` si installé) | `pandas`, `kadi.kidas.sources.*` | `kadi.io` (réécriture autonome sans `kadi.kidas`) | `FR-IO-01..52` | Confirmé (code + tests) |
| `kadi/kidas/__init__.py` | `load_clean(source, cache=True)`, réexports `*Source`, `Cleaner`, `Validator`, `Normalizer`, `Cache`, `Pipeline`, `__getattr__` (13 alias dépréciés) | Point d'entrée historique Kidas et raccourci `load_clean` | Chemin -> `DataFrame` | `AttributeError` | Importe toutes les sous-couches Kidas à l'import | `kadi.kidas.*` | Obsolète (suppression en fin de Phase 3) | `ADR-0003`, `ADR-0004` | Confirmé (code + tests) |
| `kadi/kidas/sources/base.py::Source` | Classe abstraite `Source(path, kind, encoding='utf-8')` : `read`, `write`, `info`, `ping` | Contrat orienté objet de base des sources v1 | `path`/`DataFrame` -> `DataFrame`/`bool`/`dict` | `AttributeError` (alias `DataSource`) | Aucune E/S dans `__init__` | `abc`, `pandas` | À décider en T1 (fonctions pures `kadi.io` vs classes sources) | `FR-IO-50..52` | Confirmé (code + tests) |
| `kadi/kidas/sources/csv_source.py::CSVSource` | `CSVSource(path, encoding='auto', sep='auto', decimal='auto')` : `read(n, skip)`, `write(data, index=False)`, `info()`, `ping()` | Détection encodage (`chardet`), séparateur et décimal ; lecture/écriture CSV | Fichier local <-> `DataFrame` | `ReadError`, `WriteError`, `ConnectError` (`kadi.exceptions`) | Lecture/écriture disque | `csv`, `chardet`, `pandas`, `kadi.exceptions` | `kadi.io` (`io.csv`) | `FR-IO-01..08`, `FR-IO-51..52` | Confirmé (code + tests) |
| `kadi/kidas/sources/excel_source.py::ExcelSource` | `ExcelSource(path, sheet=0, header='auto')` : `sheets()`, `sheet_info(sheet)`, `read(sheet=None)`, `write(data, sheet='Sheet1')`, `info()`, `ping()` | Lecture/écriture `.xlsx`/`.xls`, détection auto d'en-tête par feuille, cellules fusionnées | Classeur <-> `DataFrame` / `list[str]` / `dict` | `ReadError`, `WriteError`, `ConnectError` | Lecture/écriture disque | `pandas`, `openpyxl` (implicite via pandas), `kadi.exceptions` | `kadi.io` (`io.excel`) | `FR-IO-10..15` | Confirmé (code + tests) |
| `kadi/kidas/sources/json_source.py::JSONSource` | `JSONSource(file_path_or_dict)` : `flatten(obj, sep='.')`, `read(flatten=True)`, `write(data, orient='records')`, `info()`, `ping()` | Lecture fichier ou dict JSON, aplatissement notation pointée, export orienté | Fichier/dict <-> `DataFrame` | `ReadError`, `WriteError`, `ConnectError` | Lecture/écriture disque | `json`, `pandas`, `kadi.exceptions` | `kadi.io` (`io.json`) | `FR-IO-20..23` | Confirmé (code + tests) |
| `kadi/kidas/sources/netcdf_source.py::NetCDFSource` | `NetCDFSource(path, use_dask=False)` : `dims()`, `read(lat_bounds, lon_bounds, time_bounds) -> xr.DataArray`, `to_df()`, `write(data)`, `info()`, `ping()` | Extraction spatio-temporelle NetCDF (axes croissants/décroissants) et conversion tabulaire | Fichier `.nc` -> `xr.DataArray` / `DataFrame` | `ReadError`, `WriteError`, `ConnectError` | Importe `xarray` au niveau module (capture `ImportError` dans `__init__.py` parent) | `numpy`, `pandas`, `xarray`, `netCDF4` (backend), `kadi.exceptions` | `kadi.io` (`io.netcdf`, soumis à gate **G3**) | `FR-IO-30..33` | Confirmé (code + tests) |
| `kadi/kidas/sources/api_source.py::APISource` | `APISource(url, token=None, rate_limit=5.0)` : `fetch(params, retries=3, backoff=5.0)`, `read(params)`, `write(data)`, `info()`, `ping()` | Requêtes HTTP REST, extraction des clés conteneur, retries locaux avec `time.sleep` | URL + params -> `dict` / `DataFrame` | `ReadError`, `WriteError`, `ConnectError` | Appels réseau directs via `requests` (accepte `http://`, sleep direct, non branché sur `kadi._http`) | `requests`, `time`, `pandas`, `kadi.exceptions` | `kadi.io` (`io.api`, soumis à gate **G1**) | `FR-IO-40..43`, `CC-08..10`, `CC-15` | Confirmé (code + tests) |
| `kadi/kidas/cleaner.py::Cleaner` | `Cleaner(df)` : `drop_dupes`, `fill_missing`, `drop_outliers`, `parse_dates`, `norm_text`, `strip_chars`, `check_decimals`, `report()` + `**kwargs` | Nettoyage tabulaire stateful (copie `df` dans `__init__`, mute `self.df` ensuite) | `DataFrame` -> `DataFrame` (+ outliers / rapport) | `CleanError` (`kadi.exceptions`) | Logs `logging.getLogger(__name__)`, mutations internes `self.df` et `self._report` | `numpy`, `pandas`, `scipy.stats`, `kadi.exceptions` | `kadi.processing` (`processing.clean`, fonctions pures) | `FR-DA-01..11` | Confirmé (code + tests) |
| `kadi/kidas/validator.py::Validator` | `Validator(df)` : `check_schema`, `check_types`, `check_ranges`, `check_coords`, `check_unique`, `check_fk`, `quality_score`, `report()` + `**kwargs` | Contrôles qualité et score pondéré (40/35/25 %) | `DataFrame` -> `(bool, list)` / `(bool, DataFrame)` / `dict` | `ValidationError` (`kadi.exceptions`) | Logs, état interne `self._report` | `numpy`, `pandas`, `kadi.exceptions` | `kadi.processing` (`processing.validate`, fonctions pures) | `FR-DA-20..26`, `DE-1` | Confirmé (code + tests) |
| `kadi/kidas/normalizer.py::Normalizer` | `Normalizer(df)` : `norm_cols`, `convert_units`, `convert_currency`, `std_crops`, `std_markets`, `std_coords`, `mappings()` + `**kwargs` | Normalisation colonnes, unités, devises (**taux fixes codés en dur** : EUR=655.957, USD=600, GBP=750), cultures (13), marchés Bénin (10), géométrie `shapely` | `DataFrame` -> `DataFrame` / `dict` | `CleanError` (mais de nombreux cas loguent un `WARNING` silencieux au lieu de lever) | Import conditionnel de `shapely.geometry.Point` dans `std_coords` ; mutation interne `self.df` | `pandas`, `shapely` (optionnel en code, base dans `pyproject.toml`), `kadi.exceptions` | `kadi.processing` (`processing.normalize`, soumis à **G4/DE-3**) | `FR-DA-30..36` | Confirmé (code + tests) |
| `kadi/kidas/cache.py::Cache` | `Cache(cache_dir, max_age_days=365)` : `set`, `get`, `keys`, `delete`, `purge`, `size`, `clear`, `history` | Cache SQLite dédié Kidas sérialisant les `DataFrame` via **`pickle` + `zlib`** | `key` + `DataFrame` <-> `(DataFrame, meta)` | `CacheError` (`kadi.exceptions`) | Création répertoire/SQLite, **`pickle.dumps` / `pickle.loads`** | `sqlite3`, `pickle`, `zlib`, `hashlib`, `pandas`, `kadi.exceptions` | Obsolète (remplacé par `kadi.cache.CacheStore` via **G2**) | `FR-DA-44`, `D-CACHE-01`, Décision `03` | Confirmé (code + tests) |
| `kadi/kidas/pipeline.py::Pipeline` | `Pipeline()` : `add_source`/`load`, `add_step`, `clean`, `validate`, `normalize`, `run(cache=True)`, `config()`, `export()` + 7 méthodes alias dépréciées | Orchestration multi-étapes couplant sources, cleaner, validator, normalizer et `kadi.kidas.cache.Cache` | Source -> `(DataFrame, dict)` | `PipelineError`, `ReadError`, `ImportError`, `TypeError` | Écritures/lectures cache Kidas (`pickle`), export JSON | `kadi.kidas.*`, `pandas`, `kadi.exceptions` | `kadi.processing` (`processing.pipeline`, soumis à **G2**) | `FR-DA-40..44` | Confirmé (code + tests) |
| `kadi/_sources/__init__.py` | Réexports : `fetch_historical_precipitation`, `ExchangeRateClient`, `fetch_forecast`, `fetch_historical`, `fetch_soil_type`, `WFPClient` + `__getattr__` | Agrégateur interne des clients fournisseurs externes | N/A | `AttributeError` | Importe les 5 sous-modules fournisseurs au chargement | Sous-modules `kadi._sources.*` | Phases 4 et 5 (ne pas supprimer en Phase 3) | `FR-WE-10..16`, `FR-MA-*` | Confirmé (code + tests) |
| `kadi/_sources/open_meteo.py` | `fetch_forecast(lat, lon, days=7)`, `fetch_historical(lat, lon, months_back=12)` | Client API Open-Meteo (météo prévision et historique) | Coords -> `list[dict]` | `SourceError` | Appels réseau `requests` | `requests`, `kadi._legacy.config`, `kadi.exceptions` | Phase 4 (`kadi.weather`) | `FR-WE-10..11` | Confirmé (code + tests) |
| `kadi/_sources/chirps.py` | `fetch_historical_precipitation(lat, lon, start_date, end_date)` | Téléchargement/découpage rasters CHIRPS (`.tif.gz`) | Coords + dates -> `Optional[DataFrame]` | `SourceError`, `ValueError` | `urllib.request`, cache local disque, import lazy `rioxarray`/`xarray` | `urllib.request`, `gzip`, `pandas`, `rioxarray`, `xarray`, `kadi._legacy.config` | Phase 4 (`kadi.weather`, gate **D6**) | `FR-WE-12..13`, `D6` | Confirmé (code + tests) |
| `kadi/_sources/soilgrids.py` | `fetch_soil_type(lat, lon, default_soil=...)` | Requête SoilGrids + cache JSON local + repli silencieux vers `default_soil` | Coords -> `str` | `AttributeError` (alias) | Appels réseau `requests`, lecture/écriture JSON disque | `requests`, `json`, `os`, `time` | Phase 4 (`kadi.weather`) | `FR-WE-53`, `CC-01` | Confirmé (code + tests) |
| `kadi/_sources/wfp_client.py::WFPClient` | `WFPClient(api_url, app_identifier)` : `prices(market, commodity, range_, location, location_code)` | Client prix agricoles WFP / HAPI HumData | Paramètres marché -> `DataFrame` | `AttributeError` (alias) | Appels réseau `requests`, `time.sleep` | `requests`, `pandas`, `numpy`, `kadi._legacy.config` | Phase 5 (`kadi.market`) | `FR-MA-*`, `SEC-001` | Confirmé (code + tests) |
| `kadi/_sources/exchange_client.py::ExchangeRateClient` | `ExchangeRateClient(ttl_secondes, api_url)` : `get_rates() -> dict` | Client taux de change Frankfurter avec cache mémoire et repli sur `EXCHANGE_RATES` | Aucune -> `dict` | Aucune (repli silencieux) | Appels réseau `requests` | `requests`, `time`, `kadi._legacy.config` | Phase 5 (`kadi.market`) | `FR-MA-*`, `CC-01` | Confirmé (code + tests) |

### 2.3 Observations clés d'écarts historiques (faits observés)

1. **`Normalizer.convert_currency()`** (`kadi/kidas/normalizer.py:352-360`) applique des taux de change codés en dur (`EUR=655.957`, `USD=600.0`, `GBP=750.0`) et ignore silencieusement les paires inconnues, ce qui contredit directement `FR-DA-33` (taux fourni explicitement, erreur sans taux).
2. **`Normalizer.std_crops()`** (`kadi/kidas/normalizer.py:29-74`) mappe 13 cultures vers des libellés anglais (`"maize"`, `"cowpea"`, etc.) et non des codes numériques FAO, et la table `_FACTEURS_UNITE_KG` inclut des unités locales approximatives (`"tiya": 1.5`, `"boisseau": 27.2`) sans provenance documentée (sujet **G4** / **DE-3**).
3. **`Cleaner`, `Validator`, `Normalizer`** utilisent le modèle stateful orienté objet (copie dans `__init__`, mutation de `self.df` à chaque méthode), emploient `**kwargs` pour les alias v1 et lèvent des exceptions legacy (`kadi.exceptions.CleanError`, `kadi.exceptions.ValidationError`) au lieu de `kadi.errors.ValidationError`.
4. **`kadi/io/__init__.py`** ne possède aucune implémentation propre : toutes les classes proviennent de `kadi.kidas.sources.*`, `_detect_source()` lève `ValueError` (au lieu de `ValidationError`, `FR-IO-50`) et `ImportError` (au lieu de `ConfigurationError`, `FR-IO-30`).
5. **`kadi/kidas/sources/api_source.py`** appelle `requests` directement sans passer par `kadi._http`, accepte `http://`, et implémente sa propre boucle de retry avec `time.sleep`.

---

## 3. Carte des consommateurs et graphe de dépendances (T0.3)

### 3.1 Consommateurs en code de production et scripts

| Consommateur | Import / symbole utilisé | Mode d'accès | Usage effectif vérifié | Phase de migration | Risque si supprimé en Phase 3 |
|---|---|---|---|---|---|
| `kadi/__init__.py` (L45-69) | `Cleaner`, `Validator`, `Normalizer`, `Cache`, `Pipeline` depuis `kadi.kidas` ; 19 symboles depuis `kadi.io` | Résolution paresseuse PEP 562 (`importlib.import_module` dans `__getattr__`) | Façade publique racine (`kadi.read_csv`, `kadi.Cleaner`, etc.) | Phase 3 (rebrancher vers `kadi.io` et `kadi.processing`) | Critique : rupture de l'API racine si `kadi.kidas` supprimé avant mise à jour de `_LAZY_EXPORTS` |
| `kadi/io/__init__.py` (L33-43) | `Source`, `CSVSource`, `ExcelSource`, `JSONSource`, `APISource`, `NetCDFSource` depuis `kadi.kidas.sources.*` | Import direct au chargement (conditionnel pour `NetCDFSource`) | 100 % des fonctions `read_*`, `write_*`, `write`, `info`, `ping` | Phase 3 (découplage prioritaire avant suppression de `kadi.kidas`) | Critique : `kadi.io` cesse entièrement de fonctionner |
| `kadi/market/__init__.py` (L22) et `kadi/market/data_ingestion.py` (L11, L14) | `WFPClient`, `ExchangeRateClient` depuis `kadi._sources` | Import direct + réexport | Ingestion des prix WFP et taux de change dans `kadi.market` | Phase 5 (`kadi.market`) | **Élevé (hors périmètre Phase 3) :** casse `kadi.market` ; **ne pas supprimer `kadi._sources` en Phase 3** |
| `kadi/weather/data.py` (L371, L411, L432) | `fetch_forecast`, `fetch_historical`, `fetch_historical_precipitation` depuis `kadi._sources` | Imports locaux dans les méthodes (`_fetch_*`) | Chargement météo Open-Meteo et CHIRPS | Phase 4 (`kadi.weather`) | **Élevé (hors périmètre Phase 3) :** casse `kadi.weather` ; **ne pas supprimer `kadi._sources` en Phase 3** |
| `kadi/weather/hydrology.py` (L76) | `fetch_soil_type` depuis `kadi._sources.soilgrids` | Import local dans une fonction | Détection automatique du type de sol SoilGrids | Phase 4 (`kadi.weather`) | **Élevé (hors périmètre Phase 3) :** casse `kadi.weather.hydrology` ; **ne pas supprimer `kadi._sources` en Phase 3** |
| `scripts/setup_offline_data.py` (L54) | Symboles depuis `kadi._sources.chirps` | Import local dans fonction | Script utilitaire de préchargement hors ligne CHIRPS | Phase 4 (selon décision **D6**) | Moyen : casse le script hors ligne si `kadi._sources.chirps` supprimé |

**Constat clé de découplage :**
- **Aucun** module de `kadi.weather`, `kadi.market`, `kadi._sources` ou `kadi._utils` n'importe `kadi.kidas` ni `kadi.io`.
- Les **seuls** consommateurs en production de `kadi.kidas` sont `kadi/io/__init__.py` et `kadi/__init__.py`.
- Inversement, `kadi._sources` est activement consommé par `kadi.weather`, `kadi.market` et `scripts/setup_offline_data.py` : **`kadi._sources` doit être intégralement préservé pendant toute la Phase 3**.

### 3.2 Limites de détection statique

- Les recherches par `git grep` et AST couvrent l'ensemble des fichiers `.py` suivis dans `kadi/`, `tests/` et `scripts/`.
- Les seuls imports dynamiques (`importlib.import_module`) dans `kadi/` se trouvent dans `kadi/__init__.py` (L193, L198) ; aucun `__import__` n'est présent dans le code de production `kadi/`.
- Les notebooks (`examples/`) et la documentation utilisateur (`docs/`) contiennent des exemples historiques de `kadi.kidas`, explicitement exclus de la Phase 3.

---

## 4. Caractérisation des tests historiques (T0.4)

### 4.1 Inventaire et classification des suites pertinentes

| Fichier / répertoire de tests | Portée observée | Classification T0 | Justification et remarques |
|---|---|---|---|
| `tests/test_kidas/conftest.py` | Fixtures communes Kidas (DataFrames synthétiques, fichiers temporaires) | `caractérisation` | À analyser lors de la création des nouvelles fixtures `tests/unit/io/` et `tests/unit/processing/` |
| `tests/test_kidas/test_csv_source.py` | Tests unitaires `CSVSource` (encodage, séparateur, décimal, alias `CSVDataSource`) | `caractérisation` + `à réécrire` | Comportements `FR-IO-01..08` réutilisables en contrat v2, mais couplés aux classes v1 et alias dépréciés |
| `tests/test_kidas/test_sources.py` | Tests `ExcelSource`, `JSONSource`, `APISource`, `Cache` (Kidas) | `caractérisation` + `à réécrire` | Couvre `FR-IO-10..23`, `FR-IO-40..43`, mais couple le cache `pickle` Kidas et les exceptions `kadi.exceptions` |
| `tests/test_kidas/test_netcdf_source.py`, `test_optional_netcdf.py`, `test_issue_183.py`, `test_issue_184.py` | NetCDF, absence de `xarray`, axes décroissants, intégration tabulaire | `contrat v2 réutilisable` (après adaptation API) | Scénarios directs de `FR-IO-30..33` (dépendant de gate **G3**) |
| `tests/test_kidas/test_processing.py` | Tests unitaires `Cleaner`, `Validator`, `Normalizer`, `Pipeline` | `caractérisation` + `à réécrire` | Teste l'API stateful v1 (`Cleaner(df).drop_dupes()`), les taux fixes et les alias v1 |
| `tests/test_kidas/test_issue_177.py`, `test_issue_179.py`, `test_issue_180.py`, `test_issue_181.py`, `test_issue_182.py`, `test_issue_185.py`, `test_issue_202.py`, `test_issue_203.py`, `test_issue_204.py`, `test_issue_205.py`, `test_issue_206.py`, `test_issue_208.py`, `test_issue_65.py` | 13 tests de non-régression ciblés (NaN dans outliers, géocodage marchés, retries réseau, en-têtes Excel multifeuilles, indépendance des rapports, provenance `Pipeline.run`, comptage doublons, résolutions datetime pandas, unicité, rapport cache) | `caractérisation` (comportements métier à préserver dans de nouveaux tests de contrat v2) | Chaque comportement utile doit être reporté dans `tests/unit/io/` ou `tests/unit/processing/` avant suppression de `tests/test_kidas/` |
| `tests/test_kidas/test_pipeline_excel_cache.py`, `test_pipeline_cleaning_diagnostics.py`, `test_pipeline_normalization_report.py`, `test_pipeline_normalization_routes.py`, `test_pipeline_validation.py` | 5 suites de régression `Pipeline` (isolation des clés de cache par feuille Excel, rapports nettoyage/validation/normalisation) | `caractérisation` + `à réécrire` sur `kadi.processing.pipeline` | Le comportement d'isolation des clés par feuille Excel est explicitement requis par la décision `03` |
| `tests/test_root_api.py` | Exports racine `kadi`, `kadi.io`, `write`/`info`/`ping`, alias dépréciés | `à conserver temporairement` puis `à réécrire` | Protège `kadi/__init__.py` et `kadi.io` ; teste encore les alias `_DEPRECATED` v1 (à retirer selon `ADR-0004`) |
| `tests/weather/` (11 fichiers, dont `test_chirps.py`, `test_data.py`, `test_soilgrids.py`) | Consommateurs de `kadi._sources` côté météo | `hors périmètre Phase 3` (`à conserver temporairement`) | Protège `kadi.weather` et `kadi._sources` jusqu'à la Phase 4 |
| `tests/test_market/` (16 fichiers, dont `test_wfp_client.py`, `test_exchange_client.py`) | Consommateurs de `kadi._sources` côté marché | `hors périmètre Phase 3` (`à conserver temporairement`) | Protège `kadi.market` et `kadi._sources` jusqu'à la Phase 5 |
| `tests/unit/`, `tests/property/`, `tests/security/` | Socle technique v2.0.0 (`kadi.core`) | `contrat v2 réutilisable` | Déjà alignés v2.0.0 (129 unitaires + 11 propriétés + 10 sécurité) |
| `tests/integrations/test_weather_integration.py` | 4 tests marqués `@pytest.mark.integration` (réseau réel) | `hors périmètre Phase 3` | Exclus par défaut via `addopts = '-ra --strict-markers -m "not integration"'` |

### 4.2 Couverture v2 absente dans les tests historiques (écarts identifiés)

Les exigences v2 suivantes n'ont pas encore de test de contrat v2 correspondant :
- `FR-IO-05`, `FR-IO-06`, `FR-IO-23`, `FR-IO-50` : levée des exceptions v2 (`SourceUnavailableError`, `ValidationError`) et rejet d'un JSON scalaire racine ;
- `FR-IO-30` : levée de `ConfigurationError` (avec nom d'extra exact) en l'absence de `xarray` ;
- `FR-IO-40..43` : HTTPS strict, utilisation du client injecté (G1) et non-exposition du jeton `Authorization` ;
- `FR-IO-51` : mesure mémoire de `info()` sur CSV sans chargement complet en mémoire ;
- `FR-DA-04`, `FR-DA-07` : rejet `ValidationError` sur colonne non numérique pour `mean`/`median`, et propriété Hypothesis sur NaN dans `drop_outliers` ;
- `FR-DA-30` : détection de collision de noms en `snake_case_columns` (`ValidationError`) ;
- `FR-DA-32`, `FR-DA-33`, `FR-DA-34` : `ValidationError` sur unité inconnue (avec liste des unités), absence de taux de change implicite, rejet strict des cultures inconnues ;
- `FR-DA-42`, `FR-DA-43`, `FR-DA-44` : sérialisation/reconstruction de `Pipeline`, mode `on_error="continue"`, invalidation du cache par empreinte de fichier via `CacheStore` ;
- `CC-14` : idempotence lecture/écriture des fichiers ;
- Scénarios d'intégration `UC-1`, `UC-7` et `UC-10` sur `kadi.io` + `kadi.processing`.

---

## 5. Inventaire exhaustif de `pickle` et des désérialisations (T0.5)

### 5.1 Résultats des scans sur l'ensemble de `kadi/`

| Chemin et ligne | Symbole / code | Opération | Données et origine | Déclenchable en production ? | Consommateur | Traitement prévu |
|---|---|---|---|---|---|---|
| `kadi/kidas/cache.py:15` | `import pickle` | Import direct | Module stdlib | Oui (à l'import de `kadi.kidas.cache`) | `kadi.kidas.cache.Cache`, `kadi.kidas.pipeline.Pipeline` | Supprimer avec le paquet `kadi.kidas` en fin de Phase 3 (décision `03`) |
| `kadi/kidas/cache.py:242` | `pickle.dumps(data, protocol=pickle.HIGHEST_PROTOCOL)` dans `Cache._pack` | Sérialisation `pickle` (+ `zlib`) | `pd.DataFrame` vers BLOB SQLite local | Oui (via `Cache.set` / `Pipeline.run(cache=True)`) | `kadi.kidas.pipeline.Pipeline` | Supprimer avec `kadi.kidas` ; remplacer le cache pipeline par `kadi.cache.CacheStore` (Arrow IPC / JSON) selon **G2** |
| `kadi/kidas/cache.py:270` | `pickle.loads(donnees_pickle)` dans `Cache._unpack` | **Désérialisation `pickle` directe** | BLOB SQLite local (`~/.kadi` ou `cache_dir`) | Oui (via `Cache.get` / `Pipeline.run(cache=True)`) | `kadi.kidas.pipeline.Pipeline` | **Supprimer avec `kadi.kidas`** ; aucune lecture des anciens BLOB `pickle` (`ADR-0004`, décision `03`) |

### 5.2 Autres mécanismes de désérialisation inspectés dans `kadi/`

- **`dill`, `cloudpickle`, `_pickle`, `joblib.load`/`dump`, `read_pickle`, `to_pickle`, `shelve`, `marshal`, `torch.load`, `yaml.load` :** **0 occurrence** dans l'ensemble de `kadi/`.
- **Appels `json.load` / `json.loads` et `tomllib.loads` recensés (sûrs, sans exécution de code) :**
  - `kadi/_http.py:197` (`json.loads`), `kadi/cache.py:157` (`json.loads`), `kadi/config.py:192` (`tomllib.loads`) ;
  - `kadi/kidas/cache.py:419` (`json.loads` métadonnées), `kadi/kidas/pipeline.py:485` (`json.loads`), `kadi/kidas/sources/json_source.py:152` (`json.load`) ;
  - `kadi/_sources/soilgrids.py:132` (`json.load`), `kadi/market/data_ingestion.py:213` (`json.load`), `kadi/market/logistics.py:266` (`json.load`).
- **Occurrences dans les tests :** aucune utilisation de `pickle` dans `tests/unit/`, `tests/property/` ni `tests/security/`.

**Conclusion T0.5 :** `kadi/kidas/cache.py` (lignes 15, 242, 270) est l'**unique** foyer de sérialisation/désérialisation `pickle` dans tout le code de production `kadi/`. Sa suppression avec `kadi.kidas` en fin de Phase 3 permettra d'étendre `test_no_unsafe_serialization_in_core_modules` à l'intégralité des fichiers Python de `kadi/`.

---

## 6. Audit des dépendances, extras et configuration CI (T0.6)

### 6.1 Dépendances des modules historiques vs `pyproject.toml`

| Module / fonction | Dépendance | Déclarée dans `pyproject.toml` | Import en code | Comportement si absente | Exigence / extra concerné |
|---|---|---|---|---|---|
| `kadi/io`, `kadi/kidas/*`, `kadi/_sources/*` | `pandas>=1.3` | Base (`dependencies`) | Obligatoire (top-level) | `ModuleNotFoundError` | Base |
| `kadi/kidas/cleaner`, `validator`, `netcdf_source`, `wfp_client` | `numpy>=1.21` | Base (`dependencies`) | Obligatoire (top-level) | `ModuleNotFoundError` | Base |
| `kadi/kidas/sources/csv_source.py` | `chardet>=5.0` | Base (`dependencies`) | Obligatoire (top-level) | `ModuleNotFoundError` | `FR-IO-02` |
| `kadi/kidas/sources/excel_source.py` | `openpyxl>=3.0` | Base (`dependencies`) | Indirect via `pandas.read_excel` / `to_excel` | Erreur pandas `ImportError` | `FR-IO-10` (`.xlsx`) |
| `kadi/kidas/sources/excel_source.py` | `xlrd<2.0` | Extra `xls` | Indirect via `pandas` (`.xls`) | Erreur pandas `ImportError` | `FR-IO-10` (extra `xls`) |
| `kadi/kidas/sources/netcdf_source.py` | `xarray>=2023.1`, `netCDF4>=1.6` | **Base (`dependencies`)** | Obligatoire dans `netcdf_source.py` ; capturé par `except ImportError` dans `__init__.py` (`NetCDFSource = None`) | `ImportError` à l'usage dans `kadi/io/__init__.py:265` | **Écart G3 :** `FR-IO-30` exige `ConfigurationError` + extra `geo`, mais `xarray`/`netCDF4` sont actuellement en dépendances de base |
| `kadi/kidas/sources/api_source.py`, `kadi/_sources/*` | `requests>=2.25` | Base (`dependencies`) | Obligatoire (top-level) | `ModuleNotFoundError` | Base (remplacé par `kadi._http` ou protocole **G1**) |
| `kadi/kidas/cleaner.py` | `scipy>=1.9` (`scipy.stats`) | Base (`dependencies`) | Obligatoire (top-level) | `ModuleNotFoundError` | `FR-DA-05` (`zscore` ; calculable en `numpy` pur si souhaité) |
| `kadi/kidas/normalizer.py` (`std_coords`) | `shapely>=2.0` | **Base (`dependencies`)** | Conditionnel (import local L571 + `except ImportError`) | Lève `CleanError` | **Écart G3/D6 :** `FR-DA-36` prévoit l'extra `geo`, mais `shapely` est en dépendance de base |
| `kadi/_sources/chirps.py` | `rioxarray>=0.14`, `rasterio>=1.3` | Extra `geospatial` | Conditionnel (import local L109 + `except ImportError`) | Lève `SourceError` | Gate **D6** (Phase 4) |

### 6.2 Configuration pytest, CI et périmètre de qualité

- **Pytest (`pyproject.toml:130-150`) :** `testpaths = ["tests"]`, `addopts = '-ra --strict-markers -m "not integration"'`, `timeout = 30`. Marqueurs déclarés : `unit`, `property`, `integration`, `system`, `security`, `performance`, `slow`, `network`, `requirement(id)`, `use_case(id)`.
- **CI (`.github/workflows/`) :**
  - `tests.yml` : matrice Python `3.12`, `3.13`, `3.14` (suite par défaut `-m "not integration"`) + job séparé `integration` (`tests/integrations/ -m integration --timeout=60`).
  - `quality.yml` : détection de périmètre via `scripts/ci_detect_quality_scope.py` + `docs/audit/quality/module-migration-registry.json`, contrôles bloquants `lint-imports`, `ruff-targeted`, `mypy-targeted`, `tests-targeted`, `quality-gate` + job consultatif `quality-global-advisory` (`continue-on-error: true`).
  - `secrets-scan.yml` : Gitleaks.
- **Périmètre `tests/` dans `ci_detect_quality_scope.py` :** les répertoires `tests/unit/`, `tests/security/`, `tests/property/`, `tests/integration/`, `tests/system/` sont déjà reconnus comme suites v2 strictes (Ruff bloquant). Attention : `tests/integrations/` (au pluriel, utilisé dans le dépôt) n'est pas dans `_V2_TEST_PREFIXES` (`tests/integration/` au singulier y figure) : point à surveiller lors de l'ajout de `tests/integrations/io_processing/` en Phase 3.

---

## 7. Baseline des tests et de la qualité (T0.7)

Toutes les commandes ci-dessous ont été exécutées à la racine du dépôt sur le commit `dc302a3` (branche `docs/phase3-t0-audit`), avec `.kadi_venv` (Python 3.14.4), sans appel réseau réel ni secret externe.

### 7.1 Baseline `pytest`

| Commande exécutée | Code retour | Résultat observé | Durée | Classification |
|---|---|---|---|---|
| `.kadi_venv/bin/python -m pytest tests/test_kidas -q` | `0` | **151 passed** | 2,54 s | Baseline verte |
| `.kadi_venv/bin/python -m pytest tests/test_root_api.py -q` | `0` | **7 passed** | 1,71 s | Baseline verte |
| `.kadi_venv/bin/python -m pytest tests/weather -q` | `0` | **131 passed**, 164 warnings (dépréciations v1/pandas) | 1,76 s | Baseline verte |
| `.kadi_venv/bin/python -m pytest tests/test_market -q` | `0` | **178 passed**, 54 warnings (dépréciations v1) | 30,86 s | Baseline verte |
| `.kadi_venv/bin/python -m pytest -q` (suite générale, `-m "not integration"`) | `0` | **712 passed, 4 deselected**, 218 warnings | 36,92 s | Baseline verte (4 tests `integration` exclus par `pyproject.toml`, exécutés en CI dans le job dédié) |

### 7.2 Baseline statique (`ruff`, `mypy`, `lint-imports`)

| Commande exécutée | Code retour | Résultat observé | Commentaire |
|---|---|---|---|
| `.kadi_venv/bin/ruff check kadi/io kadi/kidas kadi/_sources --statistics` | `1` | **281 erreurs** (`kadi/io`: 17 ; `kadi/kidas`: 202 ; `kadi/_sources`: 62 ; 233 auto-corrigibles) | Préexistant (modules `not_started`) |
| `.kadi_venv/bin/ruff format --check kadi/io kadi/kidas kadi/_sources` | `1` | **20 fichiers à reformater**, 1 conforme (`kadi/io`: 1 ; `kadi/kidas`: 13/14 ; `kadi/_sources`: 6/6) | Préexistant (modules `not_started`) |
| `.kadi_venv/bin/mypy kadi/io kadi/kidas kadi/_sources` (config projet) | `0` | `Success: no issues found in 20 source files` | Masqué par `ignore_errors = true` dans `pyproject.toml` pour les modules `not_started` |
| `.kadi_venv/bin/mypy --config-file /dev/null --strict --ignore-missing-imports <dir>` | `1` | `kadi/io`: 132 erreurs (incluant imports `kadi.kidas`) ; `kadi/kidas`: 115 erreurs ; `kadi/_sources`: 16 erreurs | Baseline réelle en mode strict |
| `.kadi_venv/bin/mypy kadi/errors.py kadi/config.py kadi/cache.py kadi/_http.py kadi/_types.py` | `0` | `Success: no issues found in 5 source files` | Socle Phase 2 strict conforme |
| `.kadi_venv/bin/lint-imports` | `0` | **4 contrats respectés, 0 brisé** (`46 files, 99 dependencies`) | Contrats d'architecture conformes |

---

## 8. Matrice de traçabilité ancien -> cible (T0.8)

| Élément historique | Fichier / symbole | Consommateurs | Tests de caractérisation | Exigences v2 | Cible proposée | Action / décision |
|---|---|---|---|---|---|---|
| Lecture/écriture CSV | `kadi/io/__init__.py` (`read_csv`, `write_csv`) + `kadi/kidas/sources/csv_source.py::CSVSource` | `kadi/__init__.py`, `kadi/io`, `kadi/kidas/pipeline` | `test_csv_source.py`, `test_root_api.py` | `FR-IO-01..08`, `CC-01`, `CC-03`, `CC-14` | `kadi.io` (`io.csv`) | Réécrire selon le contrat v2 (exceptions `kadi.errors`, pas de `**kwargs` caché) |
| Lecture/écriture Excel | `kadi/io/__init__.py` (`read_excel`, `write_excel`) + `kadi/kidas/sources/excel_source.py::ExcelSource` | `kadi/__init__.py`, `kadi/io`, `kadi/kidas/pipeline` | `test_sources.py`, `test_issue_182.py`, `test_issue_208.py`, `test_pipeline_excel_cache.py` | `FR-IO-10..15`, `CC-14` | `kadi.io` (`io.excel`) | Reprendre les comportements (en-tête auto par feuille, cellules fusionnées, extra `xls`) après alignement sur contrat v2 |
| Lecture/écriture JSON | `kadi/io/__init__.py` (`read_json`, `write_json`) + `kadi/kidas/sources/json_source.py::JSONSource` | `kadi/__init__.py`, `kadi/io`, `kadi/kidas/pipeline` | `test_sources.py`, `test_root_api.py` | `FR-IO-20..23`, `CC-03`, `CC-14` | `kadi.io` (`io.json`) | Réécrire selon contrat v2 (ajouter rejet racine scalaire `FR-IO-23`) |
| Lecture/écriture NetCDF | `kadi/io/__init__.py` (`read_netcdf`, `write_netcdf`) + `kadi/kidas/sources/netcdf_source.py::NetCDFSource` | `kadi/__init__.py`, `kadi/io`, `kadi/kidas/pipeline` | `test_netcdf_source.py`, `test_optional_netcdf.py`, `test_issue_183.py`, `test_issue_184.py` | `FR-IO-30..33` | `kadi.io` (`io.netcdf`) | Réécrire après résolution du gate **G3** (retour `DataFrame` tabulaire + `ConfigurationError` sans `xarray`) |
| Lecture/écriture API REST | `kadi/io/__init__.py` (`read_api`, `write_api`) + `kadi/kidas/sources/api_source.py::APISource` | `kadi/__init__.py`, `kadi/io`, `kadi/kidas/pipeline` | `test_sources.py`, `test_issue_181.py` | `FR-IO-40..43`, `CC-08..10`, `CC-15` | `kadi.io` (`io.api`) | Réécrire après résolution du gate **G1** (client HTTP injecté / protocole, HTTPS strict, masquage `Authorization`) |
| Dispatch générique `write`, `info`, `ping` | `kadi/io/__init__.py` (`write`, `info`, `ping`, `_detect_source`) | `kadi/__init__.py`, `tests/test_root_api.py` | `test_root_api.py` | `FR-IO-50..52` | `kadi.io` | Réécrire (`ValidationError` sur extension inconnue, `info` économe en mémoire sur CSV, `ping` sans exception) |
| Nettoyage tabulaire | `kadi/kidas/cleaner.py::Cleaner` | `kadi/__init__.py`, `kadi/kidas/pipeline` | `test_processing.py`, `test_issue_177.py`, `test_issue_204.py`, `test_issue_205.py`, `test_pipeline_cleaning_diagnostics.py` | `FR-DA-01..11` | `kadi.processing` (`processing.clean`) | Réécrire en fonctions pures sans mutation en place (`drop_duplicates`, `impute`, `drop_outliers`, `parse_dates`, `normalize_text`, `strip_chars`, `clean`) |
| Validation et score qualité | `kadi/kidas/validator.py::Validator` | `kadi/__init__.py`, `kadi/kidas/pipeline` | `test_processing.py`, `test_issue_206.py`, `test_pipeline_validation.py` | `FR-DA-20..26`, `DE-1` | `kadi.processing` (`processing.validate`) | Réécrire en fonctions pures (`check_schema`, `check_ranges`, `check_coordinates`, `check_unique`, `check_reference`, `score`, `validate`) |
| Normalisation colonnes, unités, devises, cultures, marchés, géométrie | `kadi/kidas/normalizer.py::Normalizer` | `kadi/__init__.py`, `kadi/kidas/pipeline` | `test_processing.py`, `test_issue_179.py`, `test_issue_180.py`, `test_issue_185.py`, `test_pipeline_normalization_*.py` | `FR-DA-30..36` | `kadi.processing` (`processing.normalize`, `processing.crops`) | Réécrire en fonctions pures après **G4/DE-3** (supprimer taux de change implicites, ajouter détection collision `snake_case`, rejet strict cultures/unités inconnues) |
| Pipeline multi-étapes | `kadi/kidas/pipeline.py::Pipeline` | `kadi/__init__.py`, `kadi/kidas/__init__.py` | `test_processing.py`, `test_issue_65.py`, `test_issue_202.py`, `test_issue_203.py`, `test_pipeline_*.py` | `FR-DA-40..44` | `kadi.processing` (`processing.pipeline`) | Réécrire après **G2** (sérialisation config, `on_error="continue"`, cache via `CacheStore` et empreinte source) |
| Cache Kidas SQLite + `pickle` | `kadi/kidas/cache.py::Cache` | `kadi/__init__.py`, `kadi/kidas/pipeline` | `test_sources.py`, `test_issue_65.py`, `test_pipeline_excel_cache.py` | `FR-DA-44`, `D-CACHE-01`, Décision `03` | Obsolète / aucune reprise (`kadi.cache.CacheStore`) | Supprimer avec `kadi.kidas` après migration du pipeline et rebranchement de `kadi/__init__.py` |
| Raccourci `load_clean` et alias dépréciés v1 (`DataCleaner`, `CSVDataSource`, etc.) | `kadi/kidas/__init__.py`, `kadi/kidas/*/__getattr__`, `kadi/__init__.py::_DEPRECATED` | `tests/test_root_api.py`, `tests/test_kidas/*` | `test_root_api.py`, `test_csv_source.py`, `test_netcdf_source.py`, `test_sources.py` | `ADR-0004` | Obsolète / aucune reprise | Supprimer en fin de Phase 3 (après preuve d'absence de consommateur) et documenter dans `docs/migration.md` |
| Clients fournisseurs météo (`open_meteo`, `chirps`, `soilgrids`) | `kadi/_sources/{open_meteo,chirps,soilgrids}.py` | `kadi/weather/data.py`, `kadi/weather/hydrology.py`, `scripts/setup_offline_data.py` | `tests/weather/test_chirps.py`, `test_data.py`, `test_soilgrids.py` | `FR-WE-10..16`, `FR-WE-53`, `D6` | Phase 4 (`kadi.weather`) | **Ne pas migrer ni supprimer en Phase 3** ; conserver temporairement |
| Clients fournisseurs marché (`wfp_client`, `exchange_client`) | `kadi/_sources/{wfp_client,exchange_client}.py` | `kadi/market/__init__.py`, `kadi/market/data_ingestion.py` | `tests/test_market/test_wfp_client.py`, `test_exchange_client.py` | `FR-MA-*`, `D7` | Phase 5 (`kadi.market`) | **Ne pas migrer ni supprimer en Phase 3** ; conserver temporairement |

---

## 9. Risques, écarts documentaires et état des gates (G1 à G5, D6, D7)

### 9.1 État des gates de conception Phase 3 et des décisions ouvertes

| Gate / Décision | Statut | Lots bloqués | Information manquante / écart constaté | Décision attendue |
|---|---|---|---|---|
| **G1** (Client HTTP dans `kadi.io`) | `open` | Lot `kadi.io.api` et `ping` URL | Conflit entre « `kadi.io` sans dépendance `kadi.*` » et réutilisation de `kadi._http` (`FR-IO-40..43`) | Trancher en T1 : `Protocol` de client injecté dans `kadi.io` (recommandé) ou demande de changement de la matrice d'architecture |
| **G2** (Cache et provenance dans `kadi.processing`) | `open` | Lot `kadi.processing.pipeline` | `FR-DA-44` exige le cache partagé et `CORE-CONTRACTS.md` cite `ProvenanceEntry` pour `kadi.processing`, alors que la matrice limite `processing` à `io` et `errors` | Trancher en T1 : port de cache injecté dans `Pipeline` ou demande de changement autorisant `kadi.cache` et `kadi._types` |
| **G3** (Dépendances NetCDF et extras) | `open` | Lot `kadi.io.netcdf` et `FR-DA-36` | `xarray`, `netCDF4` et `shapely` sont actuellement dans `dependencies` (base) de `pyproject.toml`, alors que `FR-IO-30` et `FR-DA-36` prévoient un extra `geo` et une `ConfigurationError` si absent | Trancher en T1 : rendre réellement optionnel (et nom d'extra exact `geospatial` vs `geo` sans fermer D6) ou aligner `FR-IO-30` |
| **G4 / DE-3 / QU-5** (Référentiel cultures, unités, marchés) | `open` | Lot `kadi.processing.normalize` / `crops` | Source faisant autorité (FAO vs INSAE), format exact du « code FAO » (numérique vs code anglais), provenance de `tiya = 1.5 kg` et des 10 marchés Bénin (`_MARCHE_COORDS`) non figés | Arbitrage métier du mainteneur avant l'implémentation de `normalize`/`crops` |
| **G5** (Contrats des `DataFrame`) | `open` | Tous les lots d'implémentation `io` et `processing` | Schémas exacts (colonnes, types, unités, NaN, UTC, index, arrondis) à formaliser avant le code | Formaliser dans les contrats publics de T1 |
| **D6** (CHIRPS / extra `geo`) | `open` | Phase 4 (`kadi.weather`) | Hors périmètre Phase 3 ; ne pas fermer D6 dans le cadre de G3 | Décision avant Phase 4 |
| **D7** (Prévision des prix) | `open` | Phase 5 (`kadi.market`) | Hors périmètre Phase 3 | Décision avant Phase 5 |
| **DE-1** (Bornes zone d'étude Bénin) | `open` | `processing.validate.check_coordinates` (`FR-DA-22`) et Phase 4 | Bornes `6,0°..12,5° N`, `0,7°..3,9° E` en attente de confirmation géomatique | Confirmer ou rendre les bornes paramétrables avec défaut documenté en T1 |

### 9.2 Autres risques techniques identifiés par T0

- **Périmètre `tests/integrations/` dans `ci_detect_quality_scope.py` :** `_V2_TEST_PREFIXES` liste `"tests/integration/"` (singulier) alors que la convention du dépôt est `tests/integrations/` (pluriel). À aligner si des tests d'intégration v2 `io_processing` sont ajoutés dans `tests/integrations/` afin qu'ils bénéficient de `ruff-targeted`.
- **Risque d'import résiduel lors de la suppression de `kadi.kidas` :** `kadi/__init__.py` référence encore `kadi.kidas` dans `_LAZY_EXPORTS` et `kadi/io/__init__.py` l'importe directement. La suppression de `kadi.kidas` ne pourra intervenir qu'en toute fin de Phase 3 après rebranchement complet et vérification de la suite globale.

---

## 10. Suivi de migration (T0.9, Option A approuvée)

Conformément à la décision **Option A** approuvée par le mainteneur le 2026-12-20 :

- **`docs/audit/quality/module-migration-registry.json` reste volontairement inchangé durant T0** :
  1. `module-migration-registry.json` est un déclencheur de configuration (`config_trigger_paths`) dans `scripts/ci_detect_quality_scope.py`, et le statut `in_progress` fait partie de `mypy_enforced_statuses`. Passer `kadi.io` à `in_progress` alors que T0 interdit de modifier `kadi/io/` (17 erreurs Ruff, 1 fichier non formaté, 132 erreurs mypy strict) ferait échouer `quality-gate` en CI.
  2. `tests/test_ci_quality_scope.py::test_real_registry_loads_and_covers_all_kadi_python_files` impose `len(detected_modules) == len(reg.modules)`. Ajouter `kadi.processing` avant la création du premier fichier `kadi/processing/*.py` (interdite en T0) ferait échouer ce test.
- **`kadi.io` passera à `in_progress`** dans le premier lot qui réécrit `kadi/io/`, et **`kadi.processing` sera enregistré** dans le premier lot qui crée `kadi/processing/__init__.py`.
- **`kadi.kidas` reste enregistré en `not_started`** (module historique en cours de remplacement).
- **`docs/audit/quality/module-migration-status.md`** est mis à jour dans la présente PR T0 pour refléter la clôture de la Phase 2 (`721` tests + doctests sur `dc302a3`) et le démarrage de l'audit Phase 3 (T0).
