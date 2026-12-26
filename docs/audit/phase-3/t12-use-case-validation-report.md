# Rapport de validation des cas d'utilisation Phase 3 (Lot T12)

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 |
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| Branche de travail | `test/phase3-t12-use-case-validation` ([PR #345](https://github.com/delsDin/kadipy/pull/345)) |
| SHA de référence fonctionnel (fusion T11, PR #343) | `3f9718c5963a15761b7ff6ecb46b41f3ac9eeb2b` (`3f9718c`) |
| SHA de branchement réel (après clôture doc T11, PR #344) | `1ce1e95` |
| SHA de code/tests vérifié en CI (PR #345) | `9613edc` (contrôles bloquants également confirmés verts sur le commit documentaire `aaecc97`) |
| Environnement local vérifié | `.kadi_venv` (Python 3.14.4, `uv.lock` 93 paquets) |
| Statut | CI bloquante verte sur `9613edc` et `aaecc97` (0 P1) ; résultats réseau réels de `9613edc` consignés ; approbation du mainteneur en attente |

---

## T12-0 : Inventaire initial et état des tests existants

Avant les ajouts de T12 (base `3f9718c` / `1ce1e95`), la couverture hors ligne des cas d'utilisation Phase 3 reposait sur 4 fichiers totalisant 9 tests :

| Fichier existant (état d'entrée `3f9718c`, déplacé en T12 sous `tests/integration/io_processing/`) | Tests | Couverture initiale | Lacunes relevées pour T12 |
|---|---:|---|---|
| `tests/integrations/io_processing/test_uc1_uc10_e2e.py` (-> `tests/integration/io_processing/test_uc1_uc10_e2e.py`) | 2 | UC-1 CSV (sans `validate`, sans Excel, sans erreurs) ; UC-10 JSON nominal | `validate` + clé métier UC-1, Excel multi-feuilles/en-tête/cellules fusionnées (A1/A2), validation négative (A3), erreurs `UC-E1-a..e`, confrontation à l'oracle gelé UC-1 ; streaming `info(csv)`, `A1`, `UC-E10-a..b`, DataFrame vide |
| `tests/integrations/io_processing/test_uc7_pipeline_cache.py` (-> `tests/integration/io_processing/test_uc7_pipeline_cache.py`) | 3 | Cache froid/chaud/invalidation/TTL, isolation multi-feuilles Excel, récupération cache corrompu + `on_error="continue"` | Round-trip `Pipeline.to_dict()` / `Pipeline.from_dict()` avec équivalence d'exécution, source HTTPS simulée via `HttpClient` (`FR-IO-43`, `CC-08`, `CC-09`, `CC-10`, `CC-15`), `UC-E7-a..d`, rejet `schema_version` / clés inconnues |
| `tests/integration/processing/test_normalize_uc1.py` | 1 | UC-1 CSV complet avec `validate` et clé métier | Sans export `write`, sans Excel/A1/A2/A3/erreurs, sans oracle gelé |
| `tests/integration/processing/test_validate_uc10.py` | 3 | UC-10 CSV avec anomalies (coordonnées inversées, doublons, plage, référence), JSON avec nulls, CSV propre | Sans preuve streaming `info(csv)`, sans `A1` court-circuit de lecture, sans `UC-E10-a..b`, sans DataFrame vide |

Conformément aux décisions ratifiées pour T12 (et après consolidation de `io_processing/` sous `tests/integration/io_processing/` afin que `tests/integrations/` ne conserve que `test_weather_integration.py` réseau réel), les 4 fichiers existants sont conservés sans rupture, et les scénarios v2.0.0 complets sont isolés dans le dossier dédié `tests/integration/io_processing/v2/` (`__init__.py`, `test_uc1_price_survey.py`, `test_uc7_pipeline_cache.py`, `test_uc10_file_quality.py`), portant le total des tests d'intégration hors ligne de 9 à **24 tests**.

---

## T12-1 : Préparation des jeux de données, fixtures et oracles

- **Fixtures synthétiques déterministes :** générées dans `tmp_path` pour chaque test (CSV UTF-8 avec séparateur `;` ou `,`, classeurs `.xlsx` multi-feuilles `openpyxl` avec lignes de préambule et cellules fusionnées, fichiers JSON tabulaires et scalaires, bases SQLite locales avec horloge injectée).
- **Mappings métier isolés en fixtures :** les dictionnaires `_TEST_CROP_FIXTURE` et `_TEST_MARKET_FIXTURE` dans `test_uc1_price_survey.py` sont explicitement déclarés comme données de test isolées ; ils ne constituent pas des référentiels officiels KadiPy (`G4`/`DE-3` et `QU-5` restent ouverts).
- **Transports simulés hors ligne :** les tests HTTPS de UC-7 injectent un `_StubTransport` déterministe dans le vrai `kadi._http.HttpClient` avec `sleep=lambda _: None` (zéro requête réseau réelle, zéro délai réel).
- **Jeu de référence et oracle gelés en lecture seule :**
  - `tests/reference/datasets/v1.0.0/uc1/price_survey_dirty.csv` (12 435 lignes x 172 colonnes) ;
  - `tests/reference/oracles/uc1/price_survey_invariants_oracle.json` ;
  - vérification explicite des empreintes SHA-256 avant et après test et contrôle `git diff tests/reference/` vide.

---

## T12-2 : Résultats UC-1 (`tests/integration/io_processing/v2/test_uc1_price_survey.py`)

5 tests ajoutés et passés (`5/5`) :

| Test | Scénario / alternatives / erreurs vérifiés | Résultat local |
|---|---|---|
| `test_uc1_csv_end_to_end_clean_normalize_validate_and_export` | CSV auto-détecté -> `clean` (doublons, IQR, dates UTC, texte) -> `snake_case_columns`, `convert_units`, `convert_currency` (taux explicite), `to_crop_code`, `to_market` -> `validate` (schéma, plages, coordonnées, clé composite) -> `write` idempotent (`CC-14`) -> relecture ; non-mutation (`CC-13`) ; absence `kadi.kidas` | PASS |
| `test_uc1_excel_multisheet_auto_header_merged_cells_and_export` | Alternatives A1 et A2 : `list_sheets`, sélection par nom et index, détection indépendante d'en-tête (`FR-IO-13`), propagation ciblée des cellules fusionnées (`FR-IO-14`), imputation médiane sur `NaN` numérique natif Excel, export `write_excel` (`FR-IO-15`) | PASS |
| `test_uc1_negative_validation_reports_failures_without_blocking_export` | Alternative A3 : `ok=False`, rapport détaillé sur plages et doublons de clé, export laissé au choix de l'acteur | PASS |
| `test_uc1_error_paths_cover_uc_e1_a_through_e` | `UC-E1-a` (`SourceUnavailableError`), `UC-E1-b` (`ValidationError(argument="encoding")`), `UC-E1-c` (colonne obligatoire absente), `UC-E1-d` (unité inconnue listant les unités acceptées), `UC-E1-e` (culture inconnue sans conversion silencieuse et sans fuite de valeur brute) | PASS |
| `test_uc1_frozen_reference_dataset_matches_independent_oracle_readonly` | Rejeu en lecture seule sur `price_survey_dirty.csv` (12 435 x 172) et vérification exacte contre `price_survey_invariants_oracle.json`, reproductibilité `FR-X-06`, non-mutation et intégrité SHA-256 | PASS |

### Confrontation exacte à l'oracle gelé UC-1

| Invariant (`price_survey_invariants_oracle.json`) | Valeur oracle | Valeur v2.0.0 observée | Statut |
|---|---:|---:|---|
| `raw_rows` | 12 435 | 12 435 | Exact |
| `raw_cols` (capture v1.2.2) | 172 | 172 | Exact |
| `duplicates_removed` | 5 | 5 | Exact |
| `outliers_removed` (`c_maize`, IQR 1.5) | 368 | 368 | Exact |
| `rows_after_cleaning` | 12 062 | 12 062 | Exact |
| `c_maize_nulls_after_cleaning` | 0 | 0 | Exact |
| Bornes IQR `c_maize` `[56.6425, 290.4025]` | min >= 56.6425, max <= 290.4025 | min = 65.17, max = 290.33 | Exact |
| `duplicate_key_rows_mkt_date` (`mkt_name`, `price_date`) | 4 | 4 (`(0, 11, 12, 242)`) | Exact |

---

## T12-3 : Résultats UC-7 (`tests/integration/io_processing/v2/test_uc7_pipeline_cache.py`)

5 tests ajoutés et passés (`5/5`) :

| Test | Scénario / alternatives / erreurs vérifiés | Résultat local |
|---|---|---|
| `test_uc7_pipeline_roundtrip_serialization_cache_hit_invalidation_and_ttl` | `Pipeline.to_dict()` / `from_dict()` versionné (`schema_version="2.0.0"`), égalité structurelle et fonctionnelle, cache froid -> cache chaud sans relecture via `CacheStorePipelineAdapter` (`ADR-0008`), invalidation SHA-256 après modification du fichier, expiration TTL sur horloge déterministe | PASS |
| `test_uc7_config_rejects_bad_schema_unknown_keys_non_json_and_secret_params` | Rejet des clés inconnues, versions non prises en charge (`"1.0.0"`), paramètres non JSON et clés secrètes (`token`) dans les paramètres d'étape | PASS |
| `test_uc7_https_source_auth_header_retries_and_zero_secret_leakage` | `UC-E7-c` (HTTP refusé par `ConfigurationError` sans envoi réseau, `CC-08`), alternatives A3/A4 (HTTPS via réel `HttpClient`, en-tête `Authorization: Bearer ...`, timeout explicite `CC-09`, cache chaud sans second appel), preuve `CC-15` d'absence totale du jeton dans `to_dict()`, `report`, `fingerprint`, `repr`, `caplog` et base SQLite, et `UC-E7-d` (retries bornés sur HTTP 503 puis `SourceUnavailableError`, `CC-10`) | PASS |
| `test_uc7_error_policies_stop_vs_continue_and_unknown_extension` | `UC-E7-a` (arrêt sur erreur par défaut), A2 (`on_error="continue"` consignant l'échec dans `StepReport` tout en poursuivant), `UC-E7-b` (extension `.parquet` refusée par `ValidationError`) | PASS |
| `test_uc7_multisheet_excel_isolation_corrupted_cache_and_non_mutation` | Isolation des clés de cache entre feuilles Excel distinctes, récupération propre sur payload SQLite corrompu sans exécution `pickle`, non-mutation d'un DataFrame en mémoire (`CC-13`) | PASS |

---

## T12-4 : Résultats UC-10 (`tests/integration/io_processing/v2/test_uc10_file_quality.py`)

5 tests ajoutés et passés (`5/5`) :

| Test | Scénario / alternatives / erreurs vérifiés | Résultat local |
|---|---|---|
| `test_uc10_streaming_info_ping_read_score_and_validate_anomalies` | Preuve du contrat streaming `FR-IO-51` (`info(csv)` interdit `pandas.read_csv`), `ping` (`FR-IO-52`), `drop_duplicates` (`FR-DA-02`), `score` pondéré 40/35/25 sur CSV et sur JSON avec nulls natifs (`FR-DA-25`), `validate` avec coordonnées inversées (`A2`), doublons (`FR-DA-23`), plages, références, sérialisation JSON du rapport et non-mutation (`CC-13`) | PASS |
| `test_uc10_inaccessible_source_returns_ping_false_and_skips_read` | Alternative A1 : `ping` retourne `False` sans lever d'exception et la lecture n'est pas déclenchée (compteur d'appels = 0) | PASS |
| `test_uc10_error_paths_unknown_extension_and_non_tabular_json` | `UC-E10-a` (`info` sur `.xyz` lève `ValidationError`), `UC-E10-b` (racine JSON scalaire lève `ValidationError`) | PASS |
| `test_uc10_empty_dataframe_quality_score_and_validation_contract` | Contrat DataFrame vide : `score(empty_df)` lève `DataError` (`CC-02`), `validate(empty_df, ..., compute_score=True)` retourne `ok=True` avec `quality_score=None` (aucun score artificiel) | PASS |
| `test_uc10_clean_source_passes_quality_gate_and_hands_off_to_pipeline` | Source conforme : `ping`, `info`, `validate` (`ok=True`, `overall=1.0`), puis enchaînement vers `Pipeline.run()` produisant un `PipelineReport` (`FR-DA-41`) | PASS |

---

## T12-5 : Matrice exigences / tests / preuves

L'analyse AST des marqueurs `@pytest.mark.requirement(...)` et `@pytest.mark.use_case(...)` sur l'ensemble de `tests/` après ajout des 15 tests v2 confirme :

- **UC-1 :** 12 tests marqués (`tests/integration/io_processing/v2/test_uc1_price_survey.py` + tests existants `test_uc1_uc10_e2e.py`, `test_normalize_uc1.py`, `test_excel.py`, `test_json.py`).
- **UC-7 :** 8 tests marqués (`tests/integration/io_processing/v2/test_uc7_pipeline_cache.py` + `test_uc7_pipeline_cache.py`).
- **UC-10 :** 10 tests marqués (`tests/integration/io_processing/v2/test_uc10_file_quality.py` + `test_uc1_uc10_e2e.py`, `test_validate_uc10.py`, `test_dispatch.py`).
- **Exigences Phase 3 confirmées sans porte ouverte :** toutes les exigences `FR-IO-*` (sauf `FR-IO-30` liée à `D6`), `FR-DA-*` (sauf `FR-DA-30` `clarification_required`, `FR-DA-31`/`FR-DA-34` liées à `DE-3`, `FR-DA-35` liée à `QU-5`, `FR-DA-36` liée à `D6`), `FR-X-03`, et les transverses socle/Phase 3 (`CC-03`, `CC-04`, `CC-07` à `CC-15`) disposent de tests exécutés et réussis localement.

Mise à jour appliquée dans `docs/audit/specifications/traceability-matrix.csv` (règle stricte Option 4A, après validation de la CI bloquante PR #345 sur `9613edc`) :

- **Actualisées au statut `vérifié (CI PR #345, 9613edc)` :** 65 exigences confirmées sans porte ouverte (`CC-03`, `CC-04`, `CC-07` à `CC-15`, `FR-IO-01` à `FR-IO-08`, `FR-IO-10` à `FR-IO-15`, `FR-IO-20` à `FR-IO-23`, `FR-IO-31` à `FR-IO-33`, `FR-IO-40` à `FR-IO-43`, `FR-IO-50` à `FR-IO-52`, `FR-DA-01` à `FR-DA-11`, `FR-DA-20` à `FR-DA-26`, `FR-DA-32`, `FR-DA-33`, `FR-DA-40` à `FR-DA-44`, `FR-X-03`).
- **Actualisée au statut `partiel (UC-7 reproductibilité config/exécution vérifiée en CI ; provenance complète et UC-6/UC-8/UC-9 en attente)` :** `FR-X-06` (colonne `use_case_id` normative `UC-6;UC-7;UC-8;UC-9` strictement préservée ; `UC-7` vérifie en CI la reconstruction de la configuration du pipeline `to_dict`/`from_dict` et l'équivalence des résultats pour les mêmes entrées, couvrant la reproductibilité de l'exécution sans démontrer à elle seule la reconstruction complète d'un résultat à partir d'un artefact de provenance indépendant ; le test oracle `UC-1` apporte une vérification complémentaire de déterminisme du nettoyage sans modifier la colonne `use_case_id`).
- **Volontairement non modifiées :**
  - `clarification_required` (`CC-01`, `CC-02`, `FR-DA-30`, `FR-MA-07`) ;
  - portes ouvertes `G4`/`DE-3`, `QU-5` et `D6` (`FR-DA-31`, `FR-DA-34`, `FR-DA-35`, `FR-IO-30`, `FR-DA-36`) ;
  - exigences Phases 4 et 5 (`kadi.weather`, `kadi.market`, `CC-05`, `CC-06`, `FR-X-01`, `FR-X-02`, `FR-X-04`, `FR-X-05`, `FR-X-07`).

---

## T12-6 : Résultats CI hors ligne et réseau

### Modification CI (`.github/workflows/tests.yml`)

Ajout du job **bloquant** `offline-integration` (Python 3.12, sans `continue-on-error`) exécutant :

```bash
uv run --locked python -m pytest \
  tests/integration/io_processing/ \
  tests/integration/processing/ \
  -v --tb=short \
  -o "addopts=-ra --strict-markers" \
  -m "not network"
```

Le job `integration` (vrais appels réseau Open-Meteo, WFP, OSRM, CHIRPS) reste strictement séparé et toléré (`continue-on-error: true`).

### Contrôles locaux vérifiés sur `.kadi_venv` (Python 3.14.4)

| Contrôle | Résultat local vérifié |
|---|---|
| `uv lock --check` | 93 paquets résolus, verrou cohérent |
| `ruff check` (périmètre migré + v2 + scripts CI) | 0 erreur |
| `ruff format --check` (55 fichiers) | 55/55 conformes |
| `mypy kadi/io kadi/processing` (`strict = true`) | 0 erreur (11 fichiers source) |
| `lint-imports` | 5/5 contrats tenus (43 fichiers, 85 dépendances) |
| `pytest tests/test_ci_quality_scope.py` | `18 passed` |
| `pytest --doctest-modules kadi/io kadi/processing` | `36 passed` |
| `pytest tests/security` (incluant scanner AST global 117 tests) | `167 passed` |
| `pytest tests/integration/io_processing/ tests/integration/processing/ -o "addopts=-ra --strict-markers" -m "not network"` | `24 passed` |
| Suite complète hors ligne `pytest -m "not integration" --cov=kadi --cov-branch` | `1127 passed, 1 skipped, 4 deselected` (1 skip `xlrd` absent en env standard) |
| Couverture lignes + branches `kadi.io` | **90 %** (1 840 stmts / 179 miss, 776 branches / 61 partielles ; seuil >= 90 %) |
| Couverture lignes + branches `kadi.processing` | **96 %** (1 897 stmts / 52 miss, 816 branches / 43 partielles ; seuil >= 90 %) |
| Couverture lignes + branches globale `kadi/` | **87 %** (7 580 stmts / 912 miss, 2 652 branches / 290 partielles ; seuil >= 85 %) |
| Intégrité `tests/reference/` | `git diff tests/reference/` vide |

### Résultats CI distants vérifiés sur PR #345 (`9613edc` et `aaecc97`)

| Job CI | Nature | Résultat vérifié |
|---|---|---|
| `Offline integration (UC-1, UC-7, UC-10, Python 3.12)` | Bloquant (sans `continue-on-error`) | **Réussi** sur `9613edc` (`24 passed, 1 warning in 4.67s`) et `aaecc97` (`24 passed, 1 warning in 3.30s` ; `DtypeWarning` pandas non bloquant sur `price_survey_dirty.csv`) |
| `Python 3.12` | Bloquant | **Réussi** sur `9613edc` et `aaecc97` (`1127 passed, 1 skipped, 4 deselected`) |
| `Python 3.13` | Bloquant | **Réussi** sur `9613edc` et `aaecc97` (`1127 passed, 1 skipped, 4 deselected`) |
| `Python 3.14` | Bloquant | **Réussi** sur `9613edc` et `aaecc97` (`1127 passed, 1 skipped, 4 deselected`) |
| `Excel optional extra (.xls, Python 3.12)` | Bloquant | **Réussi** sur `9613edc` et `aaecc97` |
| `Quality` (7 jobs : scope, Ruff, Mypy, Tests targeted, Import Contracts, Quality Gate, global advisory) | Bloquant (`quality-gate`) | **7/7 réussis** sur `9613edc` et `aaecc97` |
| `Secrets Scan` (`Gitleaks`) | Bloquant | **Réussi** sur `9613edc` et `aaecc97` |
| Envoi Codecov (étape optionnelle `Python 3.12`) | Non bloquant (`fail_ci_if_error: false`) | Avertissement `Token required - not valid tokenless upload` ; artefact `coverage.xml` bien sauvegardé (conservé tel quel hors périmètre T12) |
| `Tests d'intégration (réseau réel)` (`tests/integrations/test_weather_integration.py`) | Non bloquant (`continue-on-error: true`) | Terminé sur `9613edc` le 2026-12-26 à 21:34 UTC (`2 passed, 2 failed`, détail ci-dessous ; exécution du commit documentaire `aaecc97` en cours lors de la revue) |

#### Détail des 4 tests du job réseau réel sur `9613edc` (non bloquant, distinct des 24 tests hors ligne)

| Test réseau réel (`tests/integrations/test_weather_integration.py`) | Résultat (`9613edc`) | Diagnostic |
|---|---|---|
| `test_forecast_integration` | `PASS` | Appel Open-Meteo réussi |
| `test_historical_integration` | `PASS` | Récupération historique réussie |
| `test_phenology_and_hydrology_integration` | `FAIL` | Timeout pytest > 60 s, avec avertissements d'indisponibilité externe CHIRPS (`HTTP 403`) |
| `test_risk_indicators_integration` | `FAIL` | Timeout pytest > 60 s, avec avertissements d'indisponibilité externe CHIRPS (`HTTP 403`) |

Ces deux échecs sont exclusivement liés aux appels réseau externes météo (`continue-on-error: true`) et ne concernent aucun des 24 scénarios hors ligne `UC-1`, `UC-7` et `UC-10`.

---

## T12-7 : Écarts, anomalies et décision de clôture

### Écarts documentés entre v2.0.0 et la capture historique v1.2.2 (UC-1)

Aucune anomalie de production n'a été découverte lors de la validation UC-1, UC-7 et UC-10. Trois différences contractuelles attendues par rapport à la capture `tests/reference/outputs/v1.2.2/uc1/result.json` sont enregistrées :

1. **Nombre de colonnes après normalisation (172 en v2.0.0 vs 174 en v1.2.2) :** en v1.2.2, `Normalizer.std_markets()` ajoutait automatiquement `market_lat` et `market_lon` via une table intégrée. En v2.0.0 (`ADR-0004`, portes `G4`/`DE-3` et `QU-5`), `to_market()` exige un paramètre `reference` explicite et n'embarque aucune table officielle non ratifiée.
2. **Politique CSV `keep_default_na=False` (`io-contracts.md`) :** `kadi.io.read_csv` conserve les chaînes vides CSV en `""` (pour éviter la conversion silencieuse de codes tels que `"NA"` en `NaN`). Par conséquent, la complétude calculée sur un CSV brut reflète les seuls `NaN` réels, tandis que les valeurs nulles natives de JSON et Excel sont directement mesurées comme manquantes (vérifié dans `test_uc1_excel_*` et `test_uc10_streaming_*`).
3. **Calcul de `consistency` dans `QualityScore` (`processing-contracts.md`) :** sur `price_survey_dirty.csv`, `v1.2.2` rapportait `consistency = 1.0` malgré `bad_unique_count = 4`, alors que v2.0.0 déduit explicitement les 4 lignes en violation d'unicité (`1 - 4/12062 = 0.999668...`), conformément au contrat de validation v2.

### Réserves conservées ouvertes

- `G4` / `DE-3` (référentiels de cultures et `crops.py`) : restent ouverts.
- `QU-5` (gouvernance des tables de référence) : reste ouvert.
- `D6` (intégration CHIRPS / renommage extra `geo`) : reste ouvert.
- `kadi.processing` demeure au statut `in_progress` dans `module-migration-registry.json` jusqu'à résolution des portes transversales.
- `kadi/_legacy/`, `kadi/_sources/` et `kadi.exceptions` sont préservés intacts pour les Phases 4 et 5.
- Sensibilité réseau externe du job `integration` (`continue-on-error: true`, appels réels CHIRPS / Open-Meteo / WFP / OSRM), strictement séparé du job bloquant `offline-integration`.

### Décision de clôture

Tous les contrôles CI bloquants de la PR #345 sont verts sur `9613edc` et `aaecc97` (0 défaut P1), les résultats individuels du job réseau réel sur `9613edc` (`2 passed, 2 failed` par timeouts CHIRPS > 60 s) sont consignés séparément, et la portée partielle de `FR-X-06` est exactement délimitée. T12 est prêt pour approbation finale du mainteneur et fusion de la PR #345 dans `refactor/v2.0.0`.
