# Rapport de validation T8 - Façade `Weather`, fiche de localité, simulation isolée et cas d'utilisation

| Champ | Valeur |
|---|---|
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| SHA de fusion T8 (`refactor/v2.0.0`) | `055b7b1a69078a00e84c06961308a7788acdfd2a` (PR #371 fusionnée le `2026-12-31`, tête PR revue `6a83044228c0f500b5336e9389cca9f6985216dd`) |
| SHA de base (`refactor/v2.0.0`) | `4b7a2e081f9c850a39c659d47cf03097d2c0d8a4` (PR #370 `CR-0006` / `DC-WE-04` fusionnée le `2026-12-31`) |
| Branche de travail T8 | `feat/phase4-t8-facade-simulation` (PR #371 fusionnée) |
| Date de clôture | `2026-12-31` |
| Environnement | `.kadi_venv` (Python `3.14.4`) + environnement vierge temporaire sans `geo` + matrice CI GitHub Actions (`Python 3.12`/`3.13`/`3.14`) |
| Statut registre `kadi.weather` | `not_started` (conservé jusqu'au lot d'audit et de clôture T9) |

## 1. Périmètre livré et arbitrages mainteneur appliqués (`1A` à `5A`)

- **Porte normative préalable `CR-0006` (`DC-WE-04`) :** approuvée, appliquée et fusionnée dans `refactor/v2.0.0` via la PR #370 (`4b7a2e081f9c850a39c659d47cf03097d2c0d8a4`) avant création de `feat/phase4-t8-facade-simulation` (`1A`, `2A`).
- **`kadi/weather/session.py` (`Weather`, arbitrage `3A`, `4A`, `5A`) :**
  - Surface publique v2 pure sans aucun shim v1.x (`ADR-0004`, zéro `historical`, `gdd`, `rain_prob`, `drought_index`, `loader`, `phenology`, `risk`, `WeatherSession`) et sans paramètre `simulated` sur `Weather(...)` (`CR-0006` / `QU-4-B`).
  - Suppression de 100 % des imports legacy dans `kadi/weather/session.py` (`5A`).
  - Délégation complète et typée (`mypy --strict`, `C901 <= 10`) pour `location`, `forecast`, `history`, `onset`, `cessation`, `growing_degree_days`, `drought` (zéro appel prévision), `rain_probability` (conformité structurelle `RainForecast`, validation exclusive des 4 paramètres exposés, invariant strict `event_aligned=False`, `experimental=True`, `calibrated=False`), `water_balance`, `water_balance_report` et `locality_report`.
  - Réutilisation en mémoire des séries historiques chargées par session (`FR-WE-72`), y compris découpage de sous-plages sur `history(...)` sans rappel fournisseur et copies défensives immuables.
- **`kadi/weather/report.py` (`LocalityReport`, `locality_report`, `export_locality_report`, `UC-6` / `QU-1-A`, arbitrage `3A`) :**
  - Ajout de `3` exports publics dans `kadi/weather/__init__.py`, portant `kadi.weather.__all__` de `58` à `61` symboles triés.
  - Export strictement limité à CSV et JSON via `kadi.io.write` (import paresseux pour préserver `CC-07` ; rejet explicite des formats non supportés HTML/PDF/Excel/URL par `ValidationError`, `QU-1-A`), préservation de `simulated` et `input_provenance` (`FR-X-05`, `CC-05`, `CC-06`), dégradation partielle explicite dans `unavailable_indicators` (`UC-E6-a`, `UC-E6-b`, `CC-01`, `CC-02`) et rejet par `SourceUnavailableError` si le répertoire parent n'existe pas (`create_parents=False`, `UC-E6-c`).
- **`kadi/weather/simulation.py` (`simulated_weather`, `SyntheticWeatherProvider`, `UC-8` / `QU-4-B` / `CR-0006`, arbitrage `3A`) :**
  - Strictement exclu de `kadi.weather.__all__` et absent comme attribut de `kadi.weather`.
  - Zéro import et zéro appel de `kadi._http.HttpClient`, `kadi.cache.CacheStore`, `sqlite3`, `socket` ou des dépendances `geo`.
  - Générateur local `numpy.random.default_rng` dérivé par `(seed, kind, location, year)` via `blake2b` sans mutation de `np.random` global ; reproductibilité bit à bit pour tout `seed` entier non négatif et exposition de `provider.seed` lorsque `seed is None`.
  - Séries physiquement bornées (`FR-WE-22`) avec saisonnalité différenciée `south` (bimodal), `centre` (transitionnel) et `north` (unimodal), variables Penman bornées, provenance canonique `kadi-synthetic-weather` et drapeau viral `simulated=True` (`CC-05`, `CC-06`).
- **Pont transitoire minimal `kadi.market` (`4A`), durcissement post-revue (`6a83044`) et conservation legacy (`5A`) :**
  - Adaptation minimale de `kadi/market/logistics.py::_rain_prob` et `kadi/market/__init__.py::assess_climate_risk` pour consommer nativement `Weather.rain_probability(days=...) -> RainProbabilityResult.tomorrow` et `Weather.drought(method="spi", window_months=3) -> DroughtResult.spi.severity` tout en conservant le repli `dict` pour les mocks Phase 5 et l'indépendance stricte `kadi.weather` / `kadi.market`.
  - Durcissement post-revue (`6a83044228c0f500b5336e9389cca9f6985216dd`) : remplacement du rattrapage `try/except TypeError` autour des appels météo dans `kadi/market/logistics.py` et `kadi/market/__init__.py` par une résolution de signature préalable (`_select_matching_kwargs` via `inspect.signature(...).bind(...)`) évitant tout masquage d'une `TypeError` interne et tout double appel involontaire, ajout de `3` tests de non-régression dédiés dans `tests/test_market/test_logistics_weather_api.py` et `tests/test_market/test_market_integration.py`, et remplacement de la vérification d'URL par sous-chaîne dans `tests/integration/weather/test_weather_use_cases.py` par une vérification stricte `urlsplit` (`scheme == "https"` et `hostname`) résolvant l'alerte CodeQL #31 (`py/incomplete-url-substring-sanitization`).
  - Conservation jusqu'en T9 des 4 fichiers legacy `kadi/weather/{data,phenology,hydrology,risk}.py` et du `__getattr__` de `kadi/weather/__init__.py` ; adaptation ciblée des tests legacy impactés (`tests/test_market/test_logistics_weather_api.py`, `tests/test_market/test_market_integration.py`, `tests/weather/test_session.py`, `tests/weather/test_chirps.py`, `tests/integrations/test_weather_integration.py`).
- **Configuration `pyproject.toml` :** passage de `kadi.weather.session`, `kadi.weather.report` et `kadi.weather.simulation` dans `[[tool.mypy.overrides]] strict = true` et retrait de `kadi.weather.session` du bloc legacy `ignore_errors = true`.

## 2. Résultats des vérifications locales et CI (`.kadi_venv` Python `3.14.4`, venv sans `geo` et GitHub Actions)

| Contrôle | Résultat observé (`2026-12-31`) |
|---|---|
| `ruff check` et `ruff format --check` (ensemble exact des 27 cibles `ruff-targeted` CI) | **`All checks passed!`** ; `36 files already formatted` |
| `ruff check --select C901 <= 10` (`session.py`, `report.py`, `simulation.py`, `__init__.py`) | **`All checks passed!`** (`0` violation) |
| `uv lock --check` | **`Resolved 93 packages in 23ms`** |
| `mypy kadi` (et cibles exactes `mypy-targeted` CI avec `session`, `report`, `simulation` en `strict = true`) | **`Success: no issues found in 54 source files`** (`28 source files` en ciblé) |
| `lint-imports` | **`Analyzed 52 files, 138 dependencies. Contracts: 5 kept, 0 broken.`** |
| `pre-commit validate-config` + `pytest tests/test_ci_quality_scope.py -q` | **`21 passed in 1.19s`** |
| Doctests (`pytest --doctest-modules` sur les 10 modules v2 `kadi/weather/*.py`) | **`29 passed in 1.63s`** (`5` dans `session.py`, `report.py`, `simulation.py`) |
| Suite complète hors ligne avec `--extra geo` (`coverage run --branch -m pytest tests/` sur `7bd0815`) + vérification ciblée post-revue sur `6a83044` | **`1 504 passed, 1 skipped` (`xlrd`), `6 deselected` (`integration`) en `67,95 s`** sur `7bd0815`, puis **`46 passed`** sur les suites `test_logistics_weather_api.py`, `test_market_integration.py` (`+3` nouveaux tests ponts `kadi.market`) et `test_weather_use_cases.py` après durcissement `6a83044` (`1 507` tests hors ligne exécutés en CI sur `6a83044`) |
| Couverture lignes + branches sur les modules T8 et les 11 modules v2 `kadi/weather/` | `session.py` : **`99 %`** (`306` stmts, `2` miss, `84` branches, `2` partielles) ; `report.py` : **`99 %`** (`244` stmts, `1` miss, `84` branches, `1` partielle) ; `simulation.py` : **`97 %`** (`157` stmts, `3` miss, `38` branches, `1` partielle) ; ensemble des `11` modules v2 `kadi/weather/` : **`99 %`** (`3 180` stmts, `1 100` branches) |
| Environnement vierge temporaire **sans** `--extra geo` (commande exacte de `tests-no-geo`) | **`Base install OK: 0 geo packages installed.` ; `375 passed, 10 skipped in 16.82s`** (`0` échec) |
| Sécurité et isolation (`tests/security/weather/test_simulation_and_facade_security.py`) | Import à froid de `kadi.weather`, `session`, `report`, `simulation` vérifié en sous-processus : `0` I/O, `0` réseau, `0` chargement avide de `kadi.io`, `scipy`, `kadi._legacy`, `kadi.market` ou `geo` ; exécution complète de `simulated_weather` réussie avec `socket`, `sqlite3`, `HttpClient`, `CacheStore` et `geo` bloqués ; non-bascule vers la simulation sur `Weather(...)` en échec (`UC-E8-a`) ; contrôle AST confirmant `0` import legacy dans `session.py`/`report.py`/`simulation.py` |
| CI GitHub Actions multi-version observée sur PR #371 (`6a83044228c0f500b5336e9389cca9f6985216dd`, fusionnée à `055b7b1`) | **`17/17` contrôles bloquants verts** (`Python 3.12`, `Python 3.13`, `Python 3.14`, `Base install without geo extra (Python 3.12)`, `Excel optional extra (.xls, Python 3.12)`, `Offline integration (UC-1, UC-7, UC-10, Python 3.12)`, `Detect quality scope`, `Import contracts (blocking)`, `Ruff targeted (blocking)`, `Mypy targeted (blocking)`, `Tests targeted (blocking)`, `Global quality advisory (kadi/)`, `quality-gate`, `Gitleaks secret scan`, `CodeQL`, `Analyze (python)`, `Analyze (actions)`) + job non bloquant `Tests d'intégration (réseau réel)` terminé avec succès séparément (**`18/18` checks verts le `2026-12-31`**) |

## 3. Cas d'utilisation vérifiés de bout en bout hors ligne (`tests/integration/weather/test_weather_use_cases.py`)

- **`UC-2` :** jeu gelé Abomey 30 ans via `Weather` + `OpenMeteoProvider` simulé à la frontière HTTP (`archive_calls == 1`, `forecast_calls == 0`, `FR-WE-72`) ; `onset_1 = 2020-05-22` (`sivakumar`, `reliable=True`, `years_count=30`), `cessation_1 = 2020-10-10` (`141` jours), `GDD` exact contre `gdd_maize_2020_oracle.json` (`2004.35` sans plafond et `1906.30` avec `t_upper=30.0`), `SPI-3` OMM OND exact (`-0.650328`, `near_normal`) ; scénarios alternatifs `A1` (`walter_anyadike` bimodal), `A2` (`None` sur série sèche), `A3` (`simulated_weather`), `A4` (réutilisation session) et erreurs `UC-E2-a` à `UC-E2-e`.
- **`UC-3` :** `Weather.water_balance` et `Weather.water_balance_report` sur le jeu gelé Abomey (`ET0` Hargreaves exact `543.3461 mm` vs `water_balance_invariants_oracle.json`, conservation `reserve_mm + deficit_mm == taw_mm`, partition `etc_mm == eta_mm + unmet_etc_mm`, `archive_calls == 1`), `A1` Penman-Monteith, `A2` rapport multi-cultures (`FR-X-02`), `A3` `SoilParameters` explicite, `A4` `depletion_fraction` explicite et erreurs `UC-E3-a` à `UC-E3-d`.
- **`UC-5` (contrat météo `RainForecast`, `FR-MA-39`) :** conformité structurelle `isinstance(weather, RainForecast)` et `isinstance(result, RainProbabilityResult)` sur les prévisions gelées Open-Meteo Cotonou, invariant `event_aligned=False`, consommation par un faux consommateur logistique indépendant de `kadi.market` et par le pont transitoire `kadi.market.logistics._rain_prob`.
- **`UC-6` (`LocalityReport` et `export_locality_report`, `QU-1-A`) :** génération complète de la fiche sur données gelées, export JSON sans perte (`A1`) et CSV plat via `kadi.io.write` incluant `simulated` et `input_provenance` (`FR-X-05`), reproductibilité bit à bit (`A2`, `CC-14`, `FR-X-06`), dégradation explicite `UC-E6-a` (prévision indisponible) et `UC-E6-b` (historique insuffisant), et erreur `UC-E6-c` (répertoire d'export inexistant).
- **`UC-8` (côté météo, `CR-0006` / `DC-WE-04`) :** exécution hors réseau et hors cache via `kadi.weather.simulation.simulated_weather`, reproductibilité bit à bit à `seed` identique, provenance `kadi-synthetic-weather`, propagation virale `simulated=True` sur mélange réel + simulé (`A1`, `CC-05`) et absence de repli silencieux sur `Weather(...)` de production (`UC-E8-a`, `CC-01`). La partie `Market(..., simulated=True)` relève de la Phase 5.

## 4. Clôture T8 et réserves maintenues ouvertes

- **CI GitHub Actions multi-version et fusion PR #371 :** validées et fusionnées dans `refactor/v2.0.0` au SHA `055b7b1a69078a00e84c06961308a7788acdfd2a` (tête PR revue `6a83044228c0f500b5336e9389cca9f6985216dd`, `17/17` contrôles CI bloquants verts sur Python `3.12`/`3.13`/`3.14` + `tests-no-geo` + `quality-gate` + `Gitleaks` + `CodeQL` + job réseau non bloquant terminé avec succès séparément, `18/18` checks verts le `2026-12-31`).

Les réserves antérieures et validations externes restent explicitement ouvertes et ne sont pas clôturées par T8 :

- `DE-6` : calibration empirique des prévisions (`calibrated=False`, `experimental=True`, `event_aligned=False` sur `Weather.rain_probability`) en attente d'observations pluviométriques appariées et d'avis climatologue ;
- `G4 / DE-3` : référentiels officiels de cultures et poids des contenants ;
- `QU-5` : gouvernance des tables de référence ;
- `SPEC-006` : clarification de `CC-01`, `CC-02`, `FR-DA-30` et `FR-MA-07` ;
- `D7` et `UC-8` côté marché (`Market(..., simulated=True)`, `FR-MA-05`, `FR-MA-63`) : Phase 5 ;
- validations externes en attente (`pending`) par agronome, climatologue, pédologue/hydrologue, formateur (`QU-4`) et conseiller terrain (`QU-1` post-v2.0.0) ;
- retrait physique de `kadi/weather/{data,phenology,hydrology,risk}.py`, du `__getattr__` legacy et clôture globale de `kadi.weather` (promotion dans `module-migration-registry.json`) : différés au lot final T9.
