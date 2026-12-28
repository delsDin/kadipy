# Rapport de baseline et de validation T4 - CHIRPS v3.0, SoilGrids et extra `geo` (`kadi.weather`)

| Champ | Valeur |
|---|---|
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| SHA d'entrée T4 | `50dd014` (PR #359 clôture T3 fusionnée après PR #358 `9a12bc4` et PR #357 `3606709`) |
| Branche de travail T4 | `feat/phase4-t4-chirps-soilgrids-geo` (fusionnée via PR #360) |
| PR et SHA de fusion | PR #360 fusionnée dans `refactor/v2.0.0` au commit `b4433b64a2c14741f12686fcb3c1e94f7d45f44c` (tête revue `52928aa9bbe10a55f9baaccf7a87a3b53181a36b`) |
| Date | `2026-12-28` |
| Environnement | `.kadi_venv` (Python `3.14.4`) + environnement vierge sans `geo` vérifié |
| Statut registre `kadi.weather` | `not_started` (conservé conformément au plan Phase 4 ; T4 ne vaut pas validation globale de `kadi.weather`) |

---

## 1. Inventaire T4.0 des dépendances et baseline initiale (`50dd014`)

### 1.1 Matrice dépendance -> module -> extra -> tests -> justification (`ADR-0010`, Option `1A`)

| Dépendance | Consommateurs production (`kadi/`) | Groupe avant T4 | Groupe cible T4 (`ADR-0010`) | Import paresseux | Erreur si absente | Tests de garde |
|---|---|---|---|---|---|---|
| `xarray>=2023.1` | `kadi/io/netcdf.py` (Phase 3 T5 déjà fusionné) ; legacy `kadi/_sources/chirps.py` | Base (`dependencies`) | `extra="geo"` | Oui (`CC-07`) | `ConfigurationError(key="xarray", extra="geo")` | `tests/unit/io/test_netcdf.py`, `tests/security/io/test_netcdf_security.py`, `tests/security/weather/test_weather_io.py` |
| `netCDF4>=1.6` | `kadi/io/netcdf.py` | Base (`dependencies`) | `extra="geo"` | Oui (`CC-07`) | `ConfigurationError(key="netCDF4", extra="geo")` | `tests/unit/io/test_netcdf.py`, `tests/security/io/test_netcdf_security.py` |
| `shapely>=2.0` | `kadi/processing/normalize.py::add_geometry` (Phase 3 T9) ; 0 usage runtime dans `kadi.weather` | Base (`dependencies`) | `extra="geo"` | Oui (`CC-07`) | `ConfigurationError(key="shapely", extra="geo")` | `tests/unit/processing/test_normalize.py`, `tests/security/processing/test_normalize_security.py`, `tests/security/weather/test_weather_io.py` |
| `rioxarray>=0.14` | Legacy `kadi/_sources/chirps.py` | `extra="geospatial"` | `extra="geo"` | Oui (`CC-07`) | Conservé dans `geo` (`ADR-0010`) | `tests/security/weather/test_weather_io.py` |
| `rasterio>=1.3` | `kadi/weather/providers.py::ChirpsProvider` (décodage `MemoryFile`) ; legacy `kadi/_sources/chirps.py` | `extra="geospatial"` | `extra="geo"` | Oui (`CC-07`) | `ConfigurationError(key="rasterio", extra="geo")` | `tests/unit/weather/test_chirps_provider.py`, `tests/security/weather/test_weather_io.py` |
| `requests` (via `kadi._http`) | `OpenMeteoProvider`, `ChirpsProvider`, `SoilGridsProvider` | Base (`dependencies`) | Base (`0` extra `geo` pour SoilGrids) | Lazy via `kadi._http` | `SourceUnavailableError` | `tests/unit/weather/test_soilgrids_provider.py`, `tests/security/weather/test_weather_io.py` |

### 1.2 Baseline tests legacy avant implémentation T4 (`50dd014`)

- `pytest tests/weather/test_chirps.py tests/weather/test_soilgrids.py tests/weather/test_session_detected_soil.py` : **`57 passed, 8 warnings in 1.19s`**.
- `ADR-0009` basculé vers `Superseded by ADR-0010` lors de l'application de la bascule `geospatial` -> `geo`.

---

## 2. Arbitrages mainteneur T4 validés (`2026-12-28`)

| Point | Arbitrage validé | Mise en œuvre |
|---|---|---|
| `1A` | Bascule complète `ADR-0010` des 5 paquets (`xarray`, `netCDF4`, `shapely`, `rioxarray`, `rasterio`) vers `[project.optional-dependencies] geo` | `pyproject.toml`, `uv.lock`, `kadi/io/netcdf.py`, `kadi/processing/normalize.py`, tests Phase 3, `.github/workflows/{quality,tests}.yml` (job bloquant `tests-no-geo` ajouté), `ADR-0009` marqué `Superseded by ADR-0010`. |
| `2A` | Conserver le protocole `SoilProvider.fetch_soil_class(location, *, ttl_s=31_536_000.0) -> tuple[SoilClass, ProvenanceEntry]` sur `/classification/query` | `SoilGridsProvider` implémenté dans `kadi/weather/providers.py` sur `kadi._http` + `CacheStore`, 0 dépendance `geo`, zéro repli silencieux `"ferruginous"`. |
| `2B-1` | Table explicite `WRB_TO_SOIL_CLASS` (32 groupes FAO/IUSS alignés ORSTOM/IRD Bénin, singulier/pluriel et qualificatifs, rejet `SourceUnavailableError` hors table) | `MappingProxyType` immuable `WRB_TO_SOIL_CLASS` dans `kadi/weather/providers.py`, testé sur 32 groupes + Hypothesis. |
| `3A` | `ChirpsProvider` sur CHIRPS v3.0 quotidien `final/rnl` (`.tif`) via `kadi._http` + `rasterio.io.MemoryFile` + cache scalaire `CacheStore` + `availability_lag_days=21` + garde-fous `max_days_per_request=92` / `max_response_bytes=64 MiB` + NoData/`<0` -> `NaN` | `ChirpsProvider` implémenté dans `kadi/weather/providers.py` sans `.tif` disque ni `pickle` ; `unpublished_dates` exclues et signalées (`FR-WE-12`). |
| `4` | Noms publics `ChirpsProvider`, `SoilGridsProvider`, `CHIRPS_V3_DAILY_RNL_URL`, `CHIRPS_DEFAULT_AVAILABILITY_LAG_DAYS`, `SOILGRIDS_CLASSIFICATION_URL`, `WRB_TO_SOIL_CLASS`, `fetch_merged_history` + résolveurs paresseux sur `Weather` + plan T4 synchronisé | Réexportés dans `kadi/weather/__init__.py` ; `_resolve_chirps_provider` / `_resolve_soil_provider` ajoutés sans I/O dans `kadi/weather/session.py` ; `05-plan-t4-...md` aligné. |

---

## 3. Résultats de validation locale T4 (`.kadi_venv` avec `geo` et venv vierge sans `geo`)

| Contrôle | Résultat observé |
|---|---|
| `ruff format --check` (modules migrés + tests T4/NetCDF/normalize) | **`26 files already formatted`** (`0` écart) |
| `ruff check` (modules migrés + tests T2/T3/T4/NetCDF/normalize) | **`All checks passed!`** (`0` erreur) |
| `ruff check --select C901 <= 10` (`kadi/weather/{__init__,_benin_boundary,location,providers,series}.py`) | **`All checks passed!`** (`0` violation) |
| `uv lock --check` | **`Resolved 93 packages`** (`pyproject.toml` et `uv.lock` synchronisés) |
| `pre-commit validate-config` & validation YAML `.github/workflows/{quality,tests}.yml` | **`WORKFLOWS YAML OK`** (`0` erreur) |
| `uv run --locked lint-imports` | **`Analyzed 46 files, 100 dependencies. Contracts: 5 kept, 0 broken.`** |
| `uv run --locked mypy` (configuration globale incluant `kadi.weather.providers` strict) | **`Success: no issues found in 48 source files`** |
| Suite météo v2 (`tests/{unit,property,security,integration}/weather/`) avec couverture branches (`--cov=kadi.weather`) | **`206 passed`** en `10,69 s` (`0` échec) ; `providers.py` : **`98 %`** (`586` stmts, `202` branches, `100 %` sur la validation CRS et la transformation de coordonnées), `series.py` : **`99 %`**, `location.py` : **`100 %`**, `_benin_boundary.py` : **`100 %`** |
| Doctests (`pytest --doctest-modules kadi/weather/{location,providers,series}.py`) | **`8 passed`** en `0,43 s` (rapportés séparément de `pytest tests/`) |
| Suite complète hors ligne avec `--extra geo` (`uv run --locked --no-sync python -m pytest tests/ -q`, identique à `.github/workflows/tests.yml`) | **`1 331 passed, 1 skipped` (`xlrd`), `6 deselected` (`integration`)** en `53,42 s` |
| Environnement vierge **sans** `--extra geo` (`uv sync --locked --group dev`, vérification `0` paquet `xarray`/`netCDF4`/`shapely`/`rioxarray`/`rasterio` installé + suite `tests-no-geo` incluant `tests/integration/weather/`) | **`ZERO-GEO VENV IMPORT CHECK OK` ; `205 passed, 10 skipped` en `8,50 s`** (`0` échec ; tests rasterio/shapely/xarray ignorés proprement ; `SoilGridsProvider` et son transport HTTP passent sans `geo` ; `ChirpsProvider`, `read_netcdf`, `add_geometry` lèvent `ConfigurationError(..., extra="geo")`) |

---

## 4. Résultats CI GitHub Actions et fusion PR #360 (`52928aa9bbe10a55f9baaccf7a87a3b53181a36b`)

- **PR #360 fusionnée dans `refactor/v2.0.0` :** `b4433b64a2c14741f12686fcb3c1e94f7d45f44c` (`2` commits : `12bc9d7` implémentation T4 + `52928aa` validation stricte des CRS CHIRPS et transformation via `rasterio.warp.transform`).
- **Tests (`run 52368781714`) :** `Python 3.12` (`success`), `Python 3.13` (`success`), `Python 3.14` (`success`), `Base install without geo extra (Python 3.12)` (`success`), `Excel optional extra (.xls, Python 3.12)` (`success`), `Offline integration (UC-1, UC-7, UC-10, Python 3.12)` (`success`).
- **Quality (`run 52368781747`) :** `quality-gate` (`Detect quality scope`, `Ruff targeted`, `Mypy targeted`, `Tests targeted`, `Import contracts`) (`success`), `Global quality advisory (kadi/)` (`success`).
- **Sécurité :** `Gitleaks secret scan` (`run 52368781622`, `success`), `CodeQL`, `Analyze (python)` et `Analyze (actions)` (`run 52368770226`, `success`).
- **Intégration réseau réel (rapportée séparément, non bloquante `continue-on-error: true`) :** `Tests d'intégration (réseau réel)` (`run 52368781714`, `job 161980274221`) terminé (`success`) ; conformément à la politique CI, ce job non bloquant reste toujours évalué séparément des suites déterministes hors ligne.

---

## 5. Réserves et étapes suivantes maintenues ouvertes

- **Clôture T4 effectuée :** PR #360 fusionnée (`b4433b6`) avec `17/17` contrôles CI bloquants verts sur `52928aa`.
- **Lot T5 non démarré :** phénologie (`season.py` : Sivakumar / Walter-Anyadike / cessation) et degrés-jours (`growth.py`).
- **Lot T6 non démarré :** `soil_parameters()` et hydrologie (`FR-WE-53` reste partiel côté table hydrologique jusqu'à T6).
- **Réserves antérieures inchangées :** `G4 / DE-3`, `QU-5`, `SPEC-006`, `D7`.
- **Demandes de changement ultérieures (`not_opened` / `not_applied`) :** `DC-WE-03` (avant T7), `DC-WE-04` (avant T8).
- **Consultations externes en attente (`pending`) :** agronome/climatologue (suivi complémentaire CHIRPS v3.0, phénologie/SPI/calibration avant T5/T7), géomaticien (suivi optionnel `DE-1`), conseiller terrain (`QU-1`), formateur (`QU-4` avant T8).
- **Registre de migration :** `kadi.weather` demeure au statut `not_started` dans `docs/audit/quality/module-migration-registry.json`.
