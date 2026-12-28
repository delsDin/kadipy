# Rapport de baseline et de validation T3 - Fournisseurs Open-Meteo et séries météo (`kadi.weather`)

| Champ | Valeur |
|---|---|
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| SHA d'entrée T3 | `3606709b0bef99627e45a6ad522e8fdc905889d1` (PR #357 `CR-0003` / `DC-WE-05` fusionnée après T2 PR #354/#355/#356) |
| Branche de travail T3 | `feat/phase4-t3-open-meteo-series` |
| Date | `2026-12-28` |
| Environnement | `.kadi_venv` (Python `3.14.4`) |
| Statut registre `kadi.weather` | `not_started` (conservé conformément au §18 du plan T3 ; T3 ne vaut pas validation globale de `kadi.weather`) |

---

## 1. Baseline ciblée avant implémentation T3 (Étape 1, mesurée sur `3606709`)

### 1.1 Versions des outils dans `.kadi_venv`

- Python `3.14.4`
- `pandas 3.1.2`, `numpy 2.5.5`, `requests 2.34.2`
- `pytest 9.2.0`, `hypothesis 6.177.1`, `ruff`, `mypy`, `import-linter`

### 1.2 Mesures initiales (`3606709`, distinctes des baselines T0 et T2)

| Contrôle | Résultat observé avant T3 |
|---|---|
| `pytest tests/weather/test_data.py tests/weather/test_session.py` | `16 passed, 7 warnings` en `1,56 s` |
| `pytest tests/weather/ --cov=kadi/weather --cov-branch` | `122 passed, 36 warnings` en `4,21 s` ; couverture `kadi/weather/` : `67 %` (`data.py` `68 %`, `providers.py` `100 %`, `session.py` `72 %`) |
| Couverture `kadi/_sources/open_meteo.py` sous `tests/weather/` | `0 %` (module jamais importé hors ligne, appels mockés) |
| Suite v2 T2 (`tests/unit/weather/`, `tests/property/weather/`, `tests/security/test_weather_initialization.py`, `tests/performance/weather/`) | `88 passed` en `0,99 s` |
| Suite complète hors ligne (`pytest -q`) | `1 209 passed, 1 skipped` (`xlrd`), `4 deselected` (`integration`), `86 warnings` en `47,62 s` |
| `ruff check` legacy T3 | `75` erreurs (`data.py` : `32`, `session.py` : `27`, `_sources/open_meteo.py` : `16`) ; `providers.py` : `0` |
| `ruff format --check` et `mypy` strict (4 fichiers T2) | `4 files already formatted` ; `Success: no issues found in 4 source files` |
| `lint-imports` | `Analyzed 45 files, 91 dependencies. Contracts: 5 kept, 0 broken.` |

### 1.3 Jeux de référence Open-Meteo gelés exploités (`tests/reference/`)

| Fichier gelé | Étendue | Fuseau / élévation | Variables |
|---|---|---|---|
| `tests/reference/datasets/v1.0.0/uc2/open_meteo_era5_abomey_1991_2020_raw.json` | `10 958` jours (`1991-01-01` à `2020-12-31`, 8 années bissextiles, 0 nul) | `Africa/Porto-Novo` (`UTC+1`), `342,0 m` | `temperature_2m_min/max/mean`, `precipitation_sum`, `relative_humidity_2m_mean`, `wind_speed_10m_mean` (`km/h`), `shortwave_radiation_sum` (`MJ/m²`) |
| `tests/reference/datasets/v1.0.0/uc5/open_meteo_forecast_cotonou_raw.json` | `7` jours (`2026-12-13` à `2026-12-19`, 0 nul) | `Africa/Porto-Novo` (`UTC+1`), `5,0 m` | `temperature_2m_min/max`, `precipitation_sum`, `precipitation_probability_max` (`%`) |
| `tests/reference/datasets/v1.0.0/uc5/open_meteo_forecast_parakou_raw.json` | `7` jours (`2026-12-13` à `2026-12-19`, 0 nul) | `Africa/Porto-Novo` (`UTC+1`), `368,0 m` | `temperature_2m_min/max`, `precipitation_sum`, `precipitation_probability_max` (`%`) |

---

## 2. Décisions de conception T3 validées par le mainteneur (`2026-12-28`)

| Point | Décision approuvée | Mise en œuvre |
|---|---|---|
| `1A` | Aligner `build_daily_series` avec `location: Location` (2e paramètre) et `unpublished_dates: tuple[date, ...] = ()` | Implémenté dans `kadi/weather/series.py` et synchronisé dans `docs/specifications/contracts/weather-contracts.md` (§2.4). |
| `2A` | Compter `WeatherSeries.filled_temp_gap_days` en **jours calendaires distincts** ayant au moins une température interpolée (`0 <= filled_temp_gap_days <= len(df)`) | Implémenté dans `kadi/weather/series.py`, testé par `hypothesis` et documenté dans `weather-contracts.md` (§8) et `04-plan-t3-...md` (§7.4). |
| `3A` | Conserver `kadi._types.ProvenanceEntry` intact (3 champs `quality_validated`) | `ProvenanceEntry(source="open-meteo", simulated=False, fetched_at_utc=<UTC>)` ; endpoint et paramètres sanitaires (sans secret) tracés dans les clés `CacheStore` et les logs `kadi.weather` / `kadi._http`. |
| `3B` | Conserver `WeatherProvider` inchangé et exposer `include_penman_vars: bool = False` (keyword-only) sur `OpenMeteoProvider.fetch_history(...)` | Variables Penman optionnelles uniquement demandées quand `include_penman_vars=True` ; conversion explicite `wind_speed_10m_mean` (`km/h` ou `m/s` à 10 m) vers `wind_speed_m_s` à 2 m via FAO-56 Eq. 47 (Allen et al., 1998). |
| `4a` | Livrer le contrat pur `merge_precipitation_series` sans CHIRPS en T3 | Implémenté dans `kadi/weather/series.py` et testé ; `FR-WE-23` maintenu **partiel** jusqu'à la fusion réelle CHIRPS v3.0 / Open-Meteo en T4. |
| `4b` | Alignement minimal de `kadi/weather/session.py` | Méthodes transitoires `Weather` préservées intactes (zéro régression sur les 122 tests `tests/weather/`) ; résolveurs paresseux sans I/O ajoutés (`_resolve_cache`, `_resolve_http_client`, `_resolve_history_provider`, `_resolve_forecast_provider`) en préservant `FR-WE-70`. |
| `4c` | Tests d'intégration transport simulé dans `tests/integration/weather/test_open_meteo_transport.py` | Sans marqueur `@pytest.mark.integration` afin d'être bloquants par défaut en CI (`tests/integrations/` reste réservé aux tests réseau réels). |

---

## 3. Synthèse technique Open-Meteo, licence, cache et politique des lacunes

- **Endpoints HTTPS centralisés (`kadi/weather/providers.py`, `CC-08`) :**
  - Prévision : `OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"` (`days` strictement dans `[1, 16]`, `ValidationError(argument="days")` avant cache et HTTP).
  - Historique (Archive ERA5) : `OPEN_METEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"` (intervalle inclusif `[start, end]`).
  - Fuseau civil demandé : `BENIN_TIMEZONE = "Africa/Porto-Novo"` (`UTC+1`, sans changement d'heure) ; timestamps de provenance normalisés en `UTC` (`CC-12`).
- **Licence et conditions d'utilisation :**
  - Données de réanalyse ERA5 (ECMWF / Copernicus Climate Change Service) : licence **CC BY 4.0**.
  - Service hébergé Open-Meteo gratuit : réservé à un **usage non commercial**. Tout déploiement commercial nécessite un abonnement Open-Meteo commercial officiel ou un hébergement autonome conforme à la licence AGPLv3.
- **Signification de `precip_prob_pct` :**
  - Issu de `precipitation_probability_max`, ce champ représente le maximum journalier des probabilités horaires qu'une heure reçoive `> 0,1 mm`. Il ne s'agit pas d'une probabilité de cumul journalier et ne doit pas être présenté ni consommé comme telle.
- **Politique des lacunes (`FR-WE-21`, `CR-0003` / `DC-WE-05`) :**
  - Températures (`temp_min_c`, `temp_max_c`) : interpolation linéaire uniquement sur les lacunes intérieures consécutives de `1` à `3` jours (`max_gap_days=3`) encadrées par deux observations valides ; les lacunes de `4` jours ou plus (en totalité, sans remplissage partiel) et les lacunes en début/fin de série restent à `NaN`.
  - Précipitations (`precip_mm`) : aucune imputation automatique ; toute valeur manquante reste `NaN` (jamais remplacée par `0,0`), toute mesure `0,0 mm` est conservée, et les manquants sont comptés dans `missing_precip_days`.
  - `precip_prob_pct` : aucune imputation implicite ; `temp_mean_c = (temp_min_c + temp_max_c) / 2.0` calculée après traitement des lacunes sans arrondi prématuré (`FR-WE-24`).
- **Cache et provenance (`FR-WE-14`, `FR-WE-15`, `ADR-0008`) :**
  - Stockage exclusivement via `kadi.cache.CacheStore` (zéro `pickle`, zéro cache `_legacy`), 1 enregistrement JSON RFC 8259 atomique par requête dans les namespaces `"weather.open_meteo.forecast"` et `"weather.open_meteo.history"` (`schema_version="weather.open_meteo.v1"`).
  - Clés SHA-256 déterministes distinguant `endpoint`, `lat`, `lon`, `days` ou `(start, end)`, `variables` et `timezone`, sans aucun secret dans les clés, les logs (`kadi.weather`), les exceptions ou la provenance.
  - TTL par défaut : `86 400 s` (24 h, prévision) et `31 536 000 s` (365 j, historique), surchargeables par `ttl_s` et testés par horloge injectable. Les erreurs HTTP, schémas invalides et valeurs physiques impossibles ne sont jamais mis en cache.

---

## 4. Résultats de validation locale T3 (Étapes 2 à 9 locales)

| Contrôle | Résultat observé |
|---|---|
| `ruff format --check` (fichiers T3 + socle migré) | Succès (`21` fichiers production + `12` fichiers tests déjà formatés) |
| `ruff check` (fichiers T3 + socle migré + tests T2/T3) | `All checks passed!` (`0` erreur) |
| `ruff check --select C901 <= 10` (`__init__.py`, `providers.py`, `series.py`) | `All checks passed!` (`0` violation) |
| `ruff check --select D` (docstrings Google) | `All checks passed!` (`0` violation ; `14/14` symboles publics vérifiés) |
| `mypy` (`strict = true` incluant `kadi.weather.series` + `providers` + socle/io/processing) | `Success: no issues found in 21 source files` |
| `uv lock --check` | `Resolved 93 packages in 2ms` (aucune dépendance modifiée) |
| `UV_PROJECT_ENVIRONMENT=.kadi_venv uv run --locked lint-imports` | `Analyzed 46 files, 100 dependencies. Contracts: 5 kept, 0 broken.` |
| Validation configuration CI (`pre-commit validate-config`, `ISSUE_TEMPLATE` YAML, `test_ci_quality_scope.py`) | Succès (`0` erreur) |
| Tests sécurité désérialisation + API racine + suite legacy `tests/weather/` | `263 passed` (`122` tests legacy `tests/weather/` tous verts, aucune régression) |
| Doctests (`location.py`, `providers.py`, `series.py`) + tests T2/T3 (`unit`, `property`, `security`, `performance`, `integration` simulée) | **`171 passed in 5.31s`** (`0` échec, `0` warning) |
| Suite complète hors ligne `pytest --cov=kadi --cov-branch` | **`1 286 passed, 1 skipped` (`xlrd`), `4 deselected` (`integration`)** en `58,70 s` ; couverture globale **`88 %`** (`>= 85 %`) |
| Couverture modules T2/T3 (lignes + branches) | `kadi/weather/series.py` : **`99 %`** (`323/323` stmts, `153/154` branches) ; `kadi/weather/providers.py` : **`99 %`** (`294/294` stmts, `99/100` branches) ; `kadi/weather/location.py` : **`100 %`** ; `kadi/weather/_benin_boundary.py` : **`100 %`** ; `kadi/weather/session.py` : `80 %` (`100 %` sur la partie T2/T3) |
| Isolation sécurité sous-processus (`tests/security/weather/test_weather_initialization.py`, `tests/security/weather/test_weather_io.py`) | `0` lecture/écriture fichier, `0` SQLite, `0` réseau, `0` `requests`/`certifi` à l'import, `0` `kadi._legacy`/`kadi._sources`, `0` paquet `geo` (y compris en exécution Open-Meteo), `0` fuite de jeton dans logs/erreurs/provenance/SQLite |

### Inventaire des tests historiques vs nouveaux tests v2

- **Conservés intacts en T3 :** `tests/weather/test_data.py`, `tests/weather/test_session.py`, `tests/weather/test_chirps.py` (retrait progressif prévu en T4/T8) et `tests/integrations/test_weather_integration.py` (réseau réel non bloquant).
- **Ajoutés en T3 :**
  - `tests/unit/weather/test_providers.py`
  - `tests/unit/weather/test_open_meteo_provider.py`
  - `tests/unit/weather/test_weather_series.py`
  - `tests/unit/weather/test_series.py`
  - `tests/property/weather/test_series_properties.py`
  - `tests/property/weather/test_gap_filling_properties.py`
  - `tests/security/weather/test_weather_io.py` (regroupé avec `tests/security/weather/test_weather_initialization.py` déplacé depuis `tests/security/` pour symétrie avec `tests/security/io/` et `tests/security/processing/`, conformément à `weather-contracts.md` §18)
  - `tests/integration/weather/test_open_meteo_transport.py`

---

## 5. Réserves et étapes suivantes maintenues ouvertes

- **CI multi-version et revue PR :** la validation CI GitHub (Python `3.12`, `3.13`, `3.14`) et la qualification éventuelle du job réseau réel non bloquant restent à observer après ouverture de la PR T3.
- **Lot T4 non démarré :** `ChirpsProvider`, `SoilGridsProvider`, fusion effective CHIRPS / Open-Meteo (`FR-WE-23` maintenu **partiel**), et bascule coordonnée de l'extra `geo` dans `pyproject.toml` / `uv.lock` (`ADR-0010`).
- **Réserves antérieures inchangées :** `G4 / DE-3`, `QU-5`, `SPEC-006`, `D7`.
- **Demandes de changement ultérieures (`not_opened` / `not_applied`) :** `DC-WE-03` (avant T7), `DC-WE-04` (avant T8).
- **Consultations externes en attente (`pending`) :** agronome/climatologue (mode d'accès CHIRPS v3.0 avant T4, phénologie/SPI/calibration avant T5/T7), géomaticien (suivi optionnel `DE-1`), conseiller terrain (`QU-1`), formateur (`QU-4` avant T8).
- **Registre de migration :** `kadi.weather` demeure au statut `not_started` dans `docs/audit/quality/module-migration-registry.json`.
