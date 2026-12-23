# Registre des décisions et matrice de traçabilité T1 (Phase 3)

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 |
| Branche de travail T1 | `docs/phase3-t1-contracts` (cible `refactor/v2.0.0`) |
| SHA d'entrée T1 | `40e18f57cf497bd3fcd33437b1754a9a493451c6` (PR #329 fusionnée, clôture T0) |
| Rapport T0 de référence | [t0-audit-initial.md](./t0-audit-initial.md) (accepté via PR #329) |
| Date de validation mainteneur | 2026-12-20 |
| Statut | Contrats T1 rédigés, soumis à revue de PR avant démarrage des lots T2 à T10 |

---

## 1. Registre des décisions T1 (`G1` à `G5`) et portes ouvertes (`D6`, `D7`, `DE-1`, `DE-3`)

| ID | Sujet | Constat / exigence | Option retenue | Décideur | Statut | Preuve / ADR | Lots débloqués / bloqués |
|---|---|---|---|---|---|---|---|
| `G1` | Transport HTTP dans `kadi.io` | `FR-IO-40..43`, `CC-08..10`, `CC-15` exigent HTTPS, timeout, retries et protection des secrets, tandis que `kadi.io` ne doit pas importer `kadi._http`. | **Option A :** protocoles locaux `HttpRequester` et `HttpResponseLike` dans `kadi.io.api`, satisfaits structurellement par `kadi._http.HttpClient`. | Mainteneur | `Accepted` (2026-12-20) | [ADR-0007](../../adr/ADR-0007-io-http-requester-protocol.md), [io-contracts.md](../../specifications/contracts/io-contracts.md) | Débloque `T6` et `UC-7` (API). |
| `G2` | Cache et provenance de `Pipeline` | `FR-DA-44` impose un cache reproductible et invalidé sans réintroduire `pickle` ni créer un second cache ; `kadi.processing` ne doit pas importer `kadi.cache`. | **Option A :** port local `PipelineCachePort` dans `kadi.processing.pipeline`, satisfait par un adaptateur mince dans `kadi.cache` au-dessus de `CacheStore` (`D-CACHE-01` inchangée). | Mainteneur | `Accepted` (2026-12-20) | [ADR-0008](../../adr/ADR-0008-processing-pipeline-cache-port.md), [processing-contracts.md](../../specifications/contracts/processing-contracts.md) | Débloque `T10` et `UC-7` (cache). |
| `G3` | NetCDF, géométrie et extras optionnels | `FR-IO-10`, `FR-IO-30`, `FR-DA-36` exigent des imports paresseux et `ConfigurationError` sans échec à l'import ; `pyproject.toml` conserve `xarray`, `netCDF4`, `shapely` dans les dépendances de base en attendant `D6`. | **Option B :** conserver `pyproject.toml` et `uv.lock` inchangés en Phase 3 (`D6` ouverte) tout en imposant les imports paresseux et `ConfigurationError(key=..., extra="geospatial" \| "xls")` à l'appel, vérifiés par tests de blocage d'import. | Mainteneur | `Accepted` (2026-12-20) | [ADR-0009](../../adr/ADR-0009-netcdf-and-optional-extras-phase3.md), [io-contracts.md](../../specifications/contracts/io-contracts.md) | Débloque `T3` (`.xls`), `T5` (NetCDF) et `T9` (`add_geometry`). |
| `G4` / `DE-3` | Référentiels cultures, marchés et unités locales | `FR-DA-31..35` couvrent unités de masse, devises et référentiels cultures/marchés ; les dictionnaires historiques contiennent des valeurs non sourcées (`tiya=1.5`, taux de change codés en dur). | **Option A :** figer immédiatement les unités SI/masse exactes (`FR-DA-31`) et la conversion monétaire à taux explicite (`FR-DA-33`) ; maintenir les tables intégrées de cultures (`to_crop_code`) et de marchés (`to_market`) explicitement bloquées tant que source, version et licence ne sont pas validées. | Mainteneur (expert attendu pour tables) | `Open` (partiel : unités/devises `Accepted`, référentiels `Open`) | [units-and-currencies.md](../../specifications/contracts/units-and-currencies.md) | Débloque `T2` à `T8` et la partie générique de `T9` (`snake_case_columns`, `convert_units`, `convert_currency`, `add_geometry`, fonctions `to_crop_code`/`to_market` avec table injectée). **Bloque uniquement** l'intégration des tables natives cultures/marchés dans `T9`. |
| `G5` | Contrats d'API fonctionnelle et contrats tabulaires `DataFrame` | `ADR-0004`, `FR-IO-*`, `FR-DA-*`, `CC-02`, `CC-11..14` exigent une API explicite, pure, typée et sans shim v1.x. | API purement fonctionnelle dans `kadi.io` (`IOInfo`, zéro classe `*Source` v1.x) et `kadi.processing` (non-mutation, dates UTC, dataclasses figés, `validate()` retournant `(ok, ValidationReport)`). | Mainteneur | `Accepted` (2026-12-20) | [io-contracts.md](../../specifications/contracts/io-contracts.md), [processing-contracts.md](../../specifications/contracts/processing-contracts.md), [dataframe-contracts.md](../../specifications/contracts/dataframe-contracts.md) | Débloque `T2` à `T10` selon matrice section 4. |
| `D6` | Intégration CHIRPS derrière l'extra `geo` | Gate Phase 4 (`docs/adr/README.md`). | Maintenue ouverte ; aucune décision CHIRPS ni modification de `pyproject.toml` prise en T1. | Mainteneur + Agronome | `Open` | [docs/adr/README.md](../../adr/README.md), [ADR-0009](../../adr/ADR-0009-netcdf-and-optional-extras-phase3.md) | Bloque la Phase 4 (`kadi.weather`), sans bloquer la Phase 3. |
| `D7` | Statut expérimental de la prévision des prix | Gate Phase 5 (`docs/adr/README.md`). | Maintenue ouverte ; hors périmètre Phase 3. | Mainteneur + Responsable coopérative | `Open` | [docs/adr/README.md](../../adr/README.md) | Bloque la Phase 5 (`kadi.market`), sans bloquer la Phase 3. |
| `DE-1` | Bornes exactes de la zone d'étude (Bénin) | `EXIGENCE.md` section 1 et `FR-DA-22`. | Bornes par défaut `(6.0, 12.5)` et `(0.7, 3.9)` exposées comme paramètres explicites de `check_coordinates` pour éviter tout verrouillage avant validation experte. | Mainteneur + Agronome | `Open` (paramétré en Phase 3) | [processing-contracts.md](../../specifications/contracts/processing-contracts.md), [dataframe-contracts.md](../../specifications/contracts/dataframe-contracts.md) | Ne bloque pas `T8` ; validation finale attendue avant Phase 4. |

### Note de gouvernance sur `module-migration-registry.json`

Conformément au constat T0 (`tests/test_ci_quality_scope.py::test_real_registry_loads_and_covers_all_kadi_python_files` vérifie l'égalité exacte entre les modules détectés sous `kadi/` et `docs/audit/quality/module-migration-registry.json`, et le statut `in_progress` déclenche `mypy --strict`), le registre `module-migration-registry.json` n'est volontairement pas modifié en T1 :

- `kadi.io` passera à `in_progress` au démarrage du lot **T2** (première PR réécrivant `kadi/io/`).
- `kadi.processing` sera ajouté au statut `in_progress` au démarrage du lot **T7** (première PR créant `kadi/processing/__init__.py`).
- Aucun module n'est déclaré `quality_validated` ou `integrated` à l'issue de T1.

### Clarification contractuelle Excel pré-T3 (`2026-12-23`, approuvée par le mainteneur)

Afin de lever toute ambiguïté d'implémentation avant le démarrage du lot `T3` (`kadi.io.excel`), sans modifier ni les signatures publiques ni les dépendances (`pyproject.toml` / `uv.lock`), les règles normatives suivantes ont été précisées dans [io-contracts.md](../../specifications/contracts/io-contracts.md) (section 3.2) à partir de [05-description-modification-contrat-excel-t1.md](../../process/phase-3/05-description-modification-contrat-excel-t1.md) :

1. **`header="auto"` (`FR-IO-13`) :** scan indépendant par feuille limité aux 15 premières lignes (`_MAX_HEADER_SCAN_ROWS = 15`), choix de la ligne ayant le plus grand nombre de cellules non vides (première ligne en cas d'égalité), lignes précédentes ignorées, `DataError` si la fenêtre de 15 lignes est vide ; une cellule est vide si elle est une cellule Excel vide (`None` sous `openpyxl`, `XL_CELL_EMPTY` / `XL_CELL_BLANK` sous `xlrd`) ou une valeur manquante selon `dataframe-contracts.md` section 2.4 (`None`, `NaN`, `pd.NA`, `NaT`), les chaînes textuelles explicites (`""`, espaces) n'étant pas manquantes ; un `header` explicite doit être un entier non booléen `>= 0` désignant une ligne existante de la feuille (`ValidationError(argument="header")` sinon).
2. **Cellules fusionnées (`FR-IO-14`) :** propagation stricte de la cellule supérieure gauche uniquement dans les cellules vides des véritables plages fusionnées d'un fichier `.xlsx` (zéro `ffill` global ; les cellules vides ordinaires restent vides). `fill_merged_cols=None` couvre les plages fusionnées `.xlsx` par coordonnées ; une séquence explicite restreint le traitement aux colonnes nommées et lève `ValidationError(argument="fill_merged_cols")` si un nom demandé est absent ou correspond à plusieurs colonnes dupliquées (zéro ambiguïté positionnelle). Périmètre limité à `.xlsx` en T3 : sur `.xls`, `fill_merged_cols=None` ne propage aucune fusion et un `fill_merged_cols` non vide lève `ValidationError(argument="fill_merged_cols")` afin d'éviter tout no-op silencieux.
3. **Périmètre d'écriture (`FR-IO-15`) :** `write_excel()` écrit exclusivement `.xlsx` via `openpyxl` en T3 ; toute autre extension (dont `.xls`) lève `ValidationError(argument="path")`, `xlrd` / extra `xls` étant strictement en lecture seule.
4. **Validation des paramètres et erreurs :** `sheet` (`str` non vide ou `int >= 0` non booléen) et `header` refusent explicitement `bool` ; la traduction d'erreurs vers `SourceUnavailableError`, `DataError`, `ValidationError` et `ConfigurationError(key="xlrd", extra="xls")` masque toute exception technique des moteurs Excel.

---

## 2. Architecture des couches, ports/adaptateurs et règles `import-linter`

### 2.1 Graphe de dépendances cible

```text
                    +-------------------+
                    |    kadi.errors    |  (feuille, 0 import interne)
                    +-------------------+
                      ^       ^       ^
                      |       |       |
          +-----------+       |       +-------------------+
          |                   |                           |
  +---------------+   +---------------+           +---------------+
  |    kadi.io    |   |  kadi.cache   |           |  kadi._http   |
  | (HttpRequester|   | (CacheStore + |           | (HttpClient)  |
  |   Protocol)   |   |  adaptateur   |           +---------------+
  +---------------+   |  Pipeline)    |                   .
          ^           +---------------+                   . satisfait
          |                   .                           . structurellement
          |                   . satisfait                 . HttpRequester
          |                   . structurellement          . (sans import
  +-------------------+       . PipelineCachePort         . depuis kadi.io)
  |  kadi.processing  | . . . .                           .
  | (PipelineCachePort|
  |     Protocol)     |
  +-------------------+
```

### 2.2 Matrice des imports autorisés et interdits

| Couche source | Imports internes `kadi.*` autorisés | Imports internes `kadi.*` interdits | Lieu des adaptateurs |
|---|---|---|---|
| `kadi.errors` | Aucun | Tous les autres modules `kadi.*` | N/A |
| `kadi.io` | `kadi.errors` | `kadi._http`, `kadi.cache`, `kadi.config`, `kadi._types`, `kadi.processing`, `kadi.weather`, `kadi.market`, `kadi.kidas`, `kadi._sources`, `kadi._utils`, `kadi._legacy` | `kadi._http.HttpClient` satisfait structurellement `kadi.io.api.HttpRequester` sans adaptateur intermédiaire (`ADR-0007`). |
| `kadi.processing` | `kadi.io` (API publique), `kadi.errors` | `kadi.cache`, `kadi._http`, `kadi.config`, `kadi._types`, `kadi.weather`, `kadi.market`, `kadi.kidas`, `kadi._sources`, `kadi._utils`, `kadi._legacy` | L'adaptateur `PipelineCacheAdapter` (ou fonction fabrique associée) réside dans `kadi.cache` au-dessus de `CacheStore`, sans importer `kadi.processing` (`ADR-0008`, typage structurel). |
| `kadi.cache` / `kadi._http` / `kadi.config` / `kadi._types` | Socle autorisé (`kadi.errors`, `kadi.config` selon contrats Phase 2) | `kadi.io`, `kadi.processing`, `kadi.weather`, `kadi.market`, `kadi.kidas`, `kadi._legacy` | Maintient les 4 contrats `import-linter` existants acycliques. |

### 2.3 Évolutions prévues de `import-linter` (à appliquer en lots T2 et T7)

`pyproject.toml` n'est pas modifié en T1 (hors périmètre tant que les modules cibles ne sont pas réécrits). Les contrats `import-linter` suivants seront ajoutés lors des lots d'implémentation :

- **Lot T2 (`kadi.io`) :** étendre `io-must-not-import-domain-modules` pour interdire explicitement à `kadi.io` d'importer `kadi._http`, `kadi.cache`, `kadi.config`, `kadi._types`, `kadi.kidas`, `kadi._sources`, `kadi._utils`, `kadi._legacy` (ne laissant que `kadi.errors`).
- **Lot T7 (`kadi.processing`) :** ajouter le contrat `processing-allowed-dependencies` interdisant à `kadi.processing` d'importer `kadi.cache`, `kadi._http`, `kadi.config`, `kadi._types`, `kadi.weather`, `kadi.market`, `kadi.kidas`, `kadi._sources`, `kadi._utils`, `kadi._legacy`, et ajouter `kadi.processing` dans `forbidden_modules` de `core-foundation-must-not-import-domain-modules` et `io-must-not-import-domain-modules`.
- **Suivi outillage CI (constat T0) :** lors du premier ajout de tests sous `tests/integrations/io_processing/`, aligner `_V2_TEST_PREFIXES` dans `scripts/ci_detect_quality_scope.py` (actuellement `"tests/integration/"` au singulier) avec l'arborescence retenue `tests/integrations/`.

---

## 3. Matrice exigences -> contrats -> tests (`FR-IO-*`, `FR-DA-*`, `CC-*`, `FR-X-*`)

Organisation cible des tests (catégorie puis module, sans créer de répertoires vides en T1) :

- `tests/unit/io/` et `tests/unit/processing/`
- `tests/property/io/` et `tests/property/processing/`
- `tests/security/io/` et `tests/security/processing/`
- `tests/integrations/io_processing/` (pour `UC-1`, `UC-7`, `UC-10`)
- `tests/reference/` (jeux et oracles gelés, intouchés)

Marqueurs pytest existants dans `pyproject.toml` : `unit`, `property`, `security`, `integration`, `system`, `performance`, `requirement("<ID>")`, `use_case("<UC>")`.

### 3.1 Module `kadi.io` (`FR-IO-01` à `FR-IO-52`)

| ID exigence | Comportement observable | Contrat / symbole public | Erreurs attendues | Décision / UC | Type et chemin de test prévu | Lot |
|---|---|---|---|---|---|---|
| `FR-IO-01` | Lit un CSV et retourne un `DataFrame` | `kadi.io.read_csv` | `SourceUnavailableError`, `DataError` | `G5`, `UC-1` | `unit` : `tests/unit/io/test_csv.py` | T2 |
| `FR-IO-02` | Détecte UTF-8, Latin-1 et CP1252 si `encoding="auto"` | `kadi.io.read_csv` | `DataError` si illisible | `G5`, `UC-1` | `unit` : `tests/unit/io/test_csv.py` | T2 |
| `FR-IO-03` | Détecte `,`, `;`, `\t`, `\|` si `sep="auto"` | `kadi.io.read_csv` | `ValidationError` | `G5`, `UC-1` | `unit` (paramétré) : `tests/unit/io/test_csv.py` | T2 |
| `FR-IO-04` | Parse décimal `.` et `,` en `float` | `kadi.io.read_csv` | `ValidationError` si `decimal` invalide | `G5` | `unit` + `property` : `tests/unit/io/test_csv.py` | T2 |
| `FR-IO-05` | Fichier absent lève `SourceUnavailableError` | `kadi.io.read_csv` (et lecteurs locaux) | `SourceUnavailableError` | `CC-01`, `UC-1` | `unit` : `tests/unit/io/test_csv.py` | T2 |
| `FR-IO-06` | Encodage inconnu lève `ValidationError(argument="encoding")` | `kadi.io.read_csv` | `ValidationError` | `CC-03`, `UC-1` | `unit` : `tests/unit/io/test_csv.py` | T2 |
| `FR-IO-07` | Supporte `nrows` et `skip_rows` | `kadi.io.read_csv` | `ValidationError` si négatif | `G5` | `unit` : `tests/unit/io/test_csv.py` | T2 |
| `FR-IO-08` | Écrit un `DataFrame` en CSV UTF-8, avec/sans index, idempotent | `kadi.io.write_csv` | `ValidationError`, `SourceUnavailableError` | `CC-14`, `UC-6` | `unit` + `property` : `tests/unit/io/test_csv.py`, `tests/property/io/test_io_properties.py` | T2 |
| `FR-IO-10` | Lit `.xlsx` (`openpyxl`) et `.xls` (`xlrd`, extra `xls`) | `kadi.io.read_excel` | `ConfigurationError(extra="xls")`, `SourceUnavailableError` | `G3` (`ADR-0009`), `UC-1` | `unit` : `tests/unit/io/test_excel.py` | T3 |
| `FR-IO-11` | Liste les noms de feuilles du classeur | `kadi.io.list_sheets` | `SourceUnavailableError`, `DataError` | `G5` | `unit` : `tests/unit/io/test_excel.py` | T3 |
| `FR-IO-12` | Sélectionne une feuille par nom ou index | `kadi.io.read_excel` | `ValidationError(argument="sheet")` | `G5`, `UC-1` | `unit` (paramétré) : `tests/unit/io/test_excel.py` | T3 |
| `FR-IO-13` | Détecte l'en-tête indépendamment par feuille (`header="auto"`) | `kadi.io.read_excel` | `ValidationError` si `header < 0` | `G5`, `UC-1` | `unit` : `tests/unit/io/test_excel.py` | T3 |
| `FR-IO-14` | Propage la valeur des cellules fusionnées dans `fill_merged_cols` | `kadi.io.read_excel` | `ValidationError` | `G5`, `UC-1` | `unit` : `tests/unit/io/test_excel.py` | T3 |
| `FR-IO-15` | Écrit un `DataFrame` dans une feuille nommée | `kadi.io.write_excel` | `ValidationError(argument="sheet")` | `CC-14`, `UC-1`, `UC-6` | `unit` : `tests/unit/io/test_excel.py` | T3 |
| `FR-IO-20` | Lit un JSON (liste d'objets ou objet unique) en `DataFrame` | `kadi.io.read_json` | `SourceUnavailableError`, `DataError` | `G5` | `unit` : `tests/unit/io/test_json.py` | T4 |
| `FR-IO-21` | Aplatit les objets imbriqués en notation pointée (`location.lat`) | `kadi.io.read_json` | `DataError` | `G5` | `unit` : `tests/unit/io/test_json.py` | T4 |
| `FR-IO-22` | Écrit un JSON selon `orient` (`records`, `index`, `columns`, `values`) | `kadi.io.write_json` | `ValidationError(argument="orient")` | `CC-14` | `unit` (paramétré) : `tests/unit/io/test_json.py` | T4 |
| `FR-IO-23` | Refuse racine JSON scalaire avec `ValidationError` | `kadi.io.read_json` | `ValidationError` | `CC-03` | `unit` : `tests/unit/io/test_json.py` | T4 |
| `FR-IO-30` | Import paresseux `xarray`/`netCDF4`, lève `ConfigurationError(extra="geospatial")` si absent | `kadi.io.read_netcdf`, `write_netcdf` | `ConfigurationError` | `G3` (`ADR-0009`), `UC-9` | `unit` + `security` : `tests/unit/io/test_netcdf.py`, `tests/security/io/test_io_security.py` | T5 |
| `FR-IO-31` | Lit un NetCDF en `DataFrame` tabulaire (dimensions en colonnes) | `kadi.io.read_netcdf` | `SourceUnavailableError`, `DataError` | `G3`, `G5` | `unit` : `tests/unit/io/test_netcdf.py` | T5 |
| `FR-IO-32` | Sous-ensemble spatial par `lat_bounds`/`lon_bounds` (axes croissants et décroissants) | `kadi.io.read_netcdf` | `ValidationError` si `min > max` | `G3`, `G5` | `unit` : `tests/unit/io/test_netcdf.py` | T5 |
| `FR-IO-33` | Sous-ensemble temporel par `time_bounds` (UTC) | `kadi.io.read_netcdf` | `ValidationError` si `start > end` | `CC-12`, `G3` | `unit` : `tests/unit/io/test_netcdf.py` | T5 |
| `FR-IO-40` | Lit une réponse JSON HTTPS via `HttpRequester` en `DataFrame` | `kadi.io.read_api` | `ConfigurationError` (HTTP), `SourceUnavailableError` | `G1` (`ADR-0007`), `UC-7` | `unit` (transport simulé) : `tests/unit/io/test_api.py` | T6 |
| `FR-IO-41` | Reconnaît `data`, `results`, `items`, `records`, `features` | `kadi.io.read_api` | `DataError` / `ValidationError` | `G1` | `unit` (paramétré) : `tests/unit/io/test_api.py` | T6 |
| `FR-IO-42` | Réponse non-JSON lève `SourceUnavailableError` avec `Content-Type` | `kadi.io.read_api` | `SourceUnavailableError` | `G1`, `CC-01` | `unit` : `tests/unit/io/test_api.py` | T6 |
| `FR-IO-43` | Jeton envoyé uniquement dans `Authorization`, jamais dans logs/erreurs | `kadi.io.read_api`, `write_api`, `ping` | `ValidationError` si vide | `G1`, `CC-15`, `UC-7` | `security` : `tests/security/io/test_io_security.py` | T6 |
| `FR-IO-50` | `write` choisit le format par extension et refuse extension inconnue | `kadi.io.write` | `ValidationError` | `G5`, `UC-7` | `unit` (paramétré) : `tests/unit/io/test_dispatch.py` | T6 |
| `FR-IO-51` | `info` retourne `IOInfo` sans charger un CSV entier en mémoire | `kadi.io.info` | `ValidationError`, `SourceUnavailableError` | `G5`, `UC-7`, `UC-10` | `unit` + `performance` : `tests/unit/io/test_dispatch.py` | T6 |
| `FR-IO-52` | `ping` retourne `True`/`False` sans lever sur source absente/injoignable | `kadi.io.ping` | Aucune pour absence/indisponibilité (`ValidationError` si URL sans `client`) | `G1`, `CC-01`, `UC-7`, `UC-10` | `unit` : `tests/unit/io/test_dispatch.py` | T6 |

### 3.2 Module `kadi.processing` (`FR-DA-01` à `FR-DA-44`)

| ID exigence | Comportement observable | Contrat / symbole public | Erreurs attendues | Décision / UC | Type et chemin de test prévu | Lot |
|---|---|---|---|---|---|---|
| `FR-DA-01` | Supprime doublons globaux ou sur `subset` (`first`/`last`/`False`) | `kadi.processing.drop_duplicates` | `ValidationError(argument="subset" \| "keep")` | `G5`, `UC-1` | `unit` : `tests/unit/processing/test_clean.py` | T7 |
| `FR-DA-02` | Retourne `(df, removed_count)` | `kadi.processing.drop_duplicates` | `ValidationError` | `G5`, `UC-10` | `unit` : `tests/unit/processing/test_clean.py` | T7 |
| `FR-DA-03` | Impute par `mean`, `median`, `ffill` ou `drop` | `kadi.processing.impute` | `ValidationError` | `G5`, `UC-1` | `unit` (paramétré) : `tests/unit/processing/test_clean.py` | T7 |
| `FR-DA-04` | `mean`/`median` sur colonne non numérique lève `ValidationError` | `kadi.processing.impute` | `ValidationError(argument="columns")` | `CC-03` | `unit` : `tests/unit/processing/test_clean.py` | T7 |
| `FR-DA-05` | Détecte aberrants par `iqr`, `zscore`, `mad` | `kadi.processing.drop_outliers` | `ValidationError` | `G5`, `UC-1` | `unit` : `tests/unit/processing/test_clean.py` | T7 |
| `FR-DA-06` | Retourne `OutlierResult(cleaned, excluded)` sans perte (`len` conservée) | `kadi.processing.drop_outliers` | `ValidationError` | `G5` | `unit` + `property` : `tests/property/processing/test_processing_properties.py` | T7 |
| `FR-DA-07` | Valeurs manquantes jamais classées aberrantes | `kadi.processing.drop_outliers` | Aucune | `G5` | `property` (Hypothesis) : `tests/property/processing/test_processing_properties.py` | T7 |
| `FR-DA-08` | Convertit dates en UTC, valeurs invalides -> `NaT` sans lever | `kadi.processing.parse_dates` | `ValidationError` si colonne absente | `CC-12`, `UC-1` | `unit` : `tests/unit/processing/test_clean.py` | T7 |
| `FR-DA-09` | Trim, retrait accents et casse (`lower`/`upper`/`title`) | `kadi.processing.normalize_text` | `ValidationError` | `G5`, `UC-1` | `unit` : `tests/unit/processing/test_clean.py` | T7 |
| `FR-DA-10` | Supprime caractères non alphanumériques hors `keep` | `kadi.processing.strip_chars` | `ValidationError` | `G5` | `unit` : `tests/unit/processing/test_clean.py` | T7 |
| `FR-DA-11` | Enchaîne les opérations dans un ordre fixe et retourne `CleaningReport` | `kadi.processing.clean` | `ValidationError` | `G5`, `UC-1` | `unit` : `tests/unit/processing/test_clean.py` | T7 |
| `FR-DA-20` | Vérifie présence et type logique (`str`, `int`, `float`, `datetime`, `bool`) | `kadi.processing.check_schema` | `ValidationError` sur schéma malformé | `G5`, `UC-1`, `UC-10` | `unit` : `tests/unit/processing/test_validate.py` | T8 |
| `FR-DA-21` | Signale valeurs hors intervalle fermé, ignore nulls | `kadi.processing.check_ranges` | `ValidationError` si `low > high` | `G5`, `UC-1` | `unit` : `tests/unit/processing/test_validate.py` | T8 |
| `FR-DA-22` | Signale points hors zone et coordonnées probablement inversées | `kadi.processing.check_coordinates` | `ValidationError` | `G5`, `DE-1` (paramétré), `UC-10` | `unit` : `tests/unit/processing/test_validate.py` | T8 |
| `FR-DA-23` | Signale toutes les lignes d'un groupe de doublons sur `subset` | `kadi.processing.check_unique` | `ValidationError` | `G5`, `UC-10` | `unit` : `tests/unit/processing/test_validate.py` | T8 |
| `FR-DA-24` | Signale valeurs non nulles absentes de `allowed_values` | `kadi.processing.check_reference` | `ValidationError` | `G5` | `unit` : `tests/unit/processing/test_validate.py` | T8 |
| `FR-DA-25` | Calcule `QualityScore` pondéré (40 % / 35 % / 25 %) dans `[0, 1]` | `kadi.processing.score` | `DataError` si `df` vide (`CC-02`) | `G5`, `UC-10` | `unit` + `property` : `tests/unit/processing/test_validate.py`, `tests/property/processing/test_processing_properties.py` | T8 |
| `FR-DA-26` | Agrège contrôles et retourne `(ok, ValidationReport)` | `kadi.processing.validate` | `ValidationError` | `G5`, `UC-1` | `unit` : `tests/unit/processing/test_validate.py` | T8 |
| `FR-DA-30` | Convertit colonnes en `snake_case` ASCII et détecte collisions | `kadi.processing.snake_case_columns` | `ValidationError` si collision ou nom vide | `G5`, `UC-1` | `unit` : `tests/unit/processing/test_normalize.py` | T9 |
| `FR-DA-31` | Convertit les unités de masse vers `kg` selon table exacte | `kadi.processing.convert_units` | `ValidationError` | `G4` (partie SI/masse acceptée), `UC-1` | `unit` + `property` : `tests/unit/processing/test_normalize.py`, `tests/property/processing/test_processing_properties.py` | T9 |
| `FR-DA-32` | Unité inconnue lève `ValidationError` listant les unités acceptées | `kadi.processing.convert_units` | `ValidationError` | `G4`, `CC-03` | `unit` : `tests/unit/processing/test_normalize.py` | T9 |
| `FR-DA-33` | Conversion `XOF`/`EUR`/`USD` uniquement avec taux explicite `> 0` | `kadi.processing.convert_currency` | `ValidationError(argument="rate")` | `G4` (accepté), `CC-03` | `unit` : `tests/unit/processing/test_normalize.py` | T9 |
| `FR-DA-34` | Associe culture -> code FAO, lève `ValidationError` si inconnue | `kadi.processing.to_crop_code` | `ValidationError`, `ConfigurationError` si table native absente | **Bloqué partiellement par `G4`/`DE-3`** (fonction générique testable avec `mapping`, table native bloquée), `UC-1` | `unit` : `tests/unit/processing/test_normalize.py` | T9 (table native après `G4`) |
| `FR-DA-35` | Associe marché -> nom normalisé + coords, `NaN` + warning si inconnu | `kadi.processing.to_market` | `ConfigurationError` si table native absente | **Bloqué partiellement par `G4`/`DE-3`** (fonction générique testable avec `reference`, table native bloquée), `UC-1` | `unit` : `tests/unit/processing/test_normalize.py` | T9 (table native après `G4`) |
| `FR-DA-36` | Crée colonne `Point(lon, lat)` (`None` si incomplet), import paresseux | `kadi.processing.add_geometry` | `ConfigurationError(extra="geospatial")` si `shapely` absent | `G3` (`ADR-0009`), `UC-9` | `unit` + `security` : `tests/unit/processing/test_normalize.py` | T9 |
| `FR-DA-40` | Déclare et exécute étapes ordonnées `clean`/`validate`/`normalize` | `kadi.processing.Pipeline` | `ValidationError` | `G2`, `UC-7` | `unit` + `integration` : `tests/unit/processing/test_pipeline.py`, `tests/integrations/io_processing/test_uc7_pipeline.py` | T10 |
| `FR-DA-41` | Produit `PipelineReport` (lignes in/out, étapes, contrôles, provenance) | `kadi.processing.PipelineReport` | N/A | `G2`, `UC-7`, `UC-10` | `unit` : `tests/unit/processing/test_pipeline.py` | T10 |
| `FR-DA-42` | Sérialise/reconstruit la configuration en dictionnaire sans `pickle` | `Pipeline.to_dict`, `Pipeline.from_dict` | `ValidationError` si étape inconnue | `G2`, `UC-7` | `unit` + `property` + `security` : `tests/unit/processing/test_pipeline.py`, `tests/security/processing/test_processing_security.py` | T10 |
| `FR-DA-43` | Arrêt par défaut (`raise`) ou poursuite consignée (`on_error="continue"`) | `PipelineStep`, `Pipeline.run` | Exception propagée en mode `raise` | `G2`, `UC-7` | `unit` : `tests/unit/processing/test_pipeline.py` | T10 |
| `FR-DA-44` | Cache hit via `PipelineCachePort` et invalidation si fichier source modifié | `Pipeline.run`, `PipelineCachePort` | `ConfigurationError` (Arrow sans `pyarrow`), `DataError` | `G2` (`ADR-0008`), `D-CACHE-01`, `UC-7` | `unit` + `integration` : `tests/unit/processing/test_pipeline.py`, `tests/integrations/io_processing/test_uc7_pipeline.py` | T10 |

### 3.3 Exigences transverses (`CC-*`) et complémentaires (`FR-X-*`) applicables en Phase 3

| ID | Exigence dans le périmètre Phase 3 | Vérification prévue | Lots |
|---|---|---|---|
| `CC-01`, `CC-02`, `CC-03`, `CC-04` | Taxonomie d'exceptions (`SourceUnavailableError`, `DataError`, `ValidationError`, `ConfigurationError`) sans repli silencieux | `tests/unit/io/`, `tests/unit/processing/` | T2 à T10 |
| `CC-07` | Zéro I/O disque/réseau/env et zéro chargement de `xarray`/`netCDF4`/`xlrd`/`shapely` à l'import | `tests/security/io/test_io_security.py`, `tests/security/processing/test_processing_security.py` | T2, T5, T7, T9 |
| `CC-08`, `CC-09`, `CC-10` | HTTPS strict, timeout configurable, retries bornés sur `read_api` / `Pipeline` distant | `tests/unit/io/test_api.py`, `tests/integrations/io_processing/test_uc7_pipeline.py` | T6, T10 |
| `CC-11`, `CC-13` | Noms publics en anglais et unités explicites dans les colonnes | `tests/unit/io/`, `tests/unit/processing/` | T2 à T10 |
| `CC-12` | Dates ISO 8601 / `date` / `datetime` normalisées en UTC | `tests/unit/io/test_netcdf.py`, `tests/unit/processing/test_clean.py` | T5, T7 |
| `CC-14` | Idempotence lecture/écriture de fichiers | `tests/unit/io/`, `tests/property/io/test_io_properties.py` | T2, T3, T4, T6 |
| `CC-15` | Logger `kadi` uniquement et absence de jetons/secrets dans logs, erreurs, rapports et empreintes | `tests/security/io/test_io_security.py`, `tests/security/processing/test_processing_security.py` | T6, T10 |
| `FR-X-03`, `FR-X-06` | Flux complet d'enquête de prix (`UC-1`) et reproductibilité par provenance (`UC-7`) | `tests/integrations/io_processing/test_uc1_price_survey.py`, `test_uc7_pipeline.py`, `test_uc10_quality.py` | T10 (et clôture Phase 3) |

---

## 4. État de préparation des lots `T2` à `T10`

| Lot | Périmètre | Statut à la clôture de T1 | Dépendances / réserves |
|---|---|---|---|
| `T2` | `kadi.io.csv` (`read_csv`, `write_csv`) + transition `kadi.io` -> `in_progress` | **Autorisé après fusion PR T1** | Aucune porte ouverte bloquante. |
| `T3` | `kadi.io.excel` (`list_sheets`, `read_excel`, `write_excel`, extra `xls`) | **Autorisé après fusion PR T1** | `ADR-0009` (`G3`) acceptée. |
| `T4` | `kadi.io.json` (`read_json`, `write_json`) | **Autorisé après fusion PR T1** | Aucune porte ouverte bloquante. |
| `T5` | `kadi.io.netcdf` (`read_netcdf`, `write_netcdf`) | **Autorisé après fusion PR T1** | `ADR-0009` (`G3`) acceptée (`D6` reste ouverte pour Phase 4). |
| `T6` | `kadi.io.api` (`HttpRequester`, `read_api`, `write_api`) + `write`, `info`, `ping` | **Autorisé après fusion PR T1** | `ADR-0007` (`G1`) acceptée. |
| `T7` | `kadi.processing.clean` + création `kadi/processing/__init__.py` | **Autorisé après fusion PR T1** | `G5` acceptée. |
| `T8` | `kadi.processing.validate` (`check_*`, `score`, `validate`) | **Autorisé après fusion PR T1** | `DE-1` paramétrée dans `check_coordinates`. |
| `T9` (partie générique) | `snake_case_columns`, `convert_units`, `convert_currency`, `add_geometry`, `to_crop_code`/`to_market` avec tables injectées | **Autorisé après fusion PR T1** | `G4` Option A + `ADR-0009` acceptées. |
| `T9` (tables natives cultures/marchés) | Datasets embarqués FAO/INSAE et marchés dans `kadi/processing/crops.py` | **Bloqué sur `G4` / `DE-3`** | Nécessite fiche de provenance complète, source primaire et licence validées par mainteneur + expert. |
| `T10` | `kadi.processing.pipeline` + adaptateur `kadi.cache` + tests d'intégration `UC-1`/`UC-7`/`UC-10` | **Autorisé après fusion PR T1** (et après lots T2-T9 requis) | `ADR-0008` (`G2`) acceptée ; aligner `tests/integrations/` dans `scripts/ci_detect_quality_scope.py`. |
