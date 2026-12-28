# Rapport de baseline et de validation T2 - Localisation et configuration météo (`kadi.weather`)

| Champ | Valeur |
|---|---|
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| SHA d'entrée T2 | `e201b0409a6dcdd0a4f84f4a30519b346f1e62e9` (PR #354 fusionnée après PR #350/#351/#352/#353) |
| Branche de travail T2 | `feat/phase4-t2-location-config` |
| Date | `2026-12-27` |
| Environnement | `.kadi_venv` (Python `3.14.4`) |
| Statut registre `kadi.weather` | `not_started` (conservé conformément à §12 du plan T2 ; T2 ne vaut pas validation globale de `kadi.weather`) |

---

## 1. Baseline ciblée avant implémentation T2 (Étape 1, mesurée sur `e201b04`)

### 1.1 Versions des outils dans `.kadi_venv`

- Python `3.14.4`
- `pandas 3.1.2`, `numpy 2.5.5`, `requests 2.34.2`, `shapely 2.2.0`
- `pytest 9.2.0`, `pytest-cov 7.1.0`, `hypothesis 6.177.1`, `ruff 0.17.7`, `mypy 2.4.1`, `import-linter 2.17`

### 1.2 Mesures initiales (`e201b04`)

| Contrôle | Résultat observé avant T2 |
|---|---|
| `pytest tests/weather/test_location.py tests/weather/test_session.py` | `16 passed, 0 failed, 0 skipped` en `2,43 s` (nombreux `DeprecationWarning` et `ResourceWarning` SQLite non fermé) |
| `pytest tests/weather/` | `131 passed, 0 failed, 0 skipped, 164 warnings` en `1,79 s` |
| Couverture `kadi/weather/location.py` | `82 %` (`66` stmts, `13` miss, `14` branches, `1` partielle) |
| Couverture `kadi/weather/session.py` | `61 %` (`157` stmts, `60` miss, `36` branches, `14` partielles) |
| `ruff check location.py session.py` | `52` erreurs (`31 D212`, `12 UP045`, `2 D415`, `2 UP007`, `2 D200`, `2 I001`, `1 D205`) |
| `mypy --strict` isolé sur `location.py` et `session.py` | `50` erreurs (`8` dans `location.py`, `42` dans `session.py`) |
| `import-linter` | `5 kept, 0 broken` (`43` fichiers, `85` dépendances) |
| Import à froid `kadi.weather` (`CC-07`) | Chargeait `kadi._legacy`, `kadi._legacy.cache` et `kadi._legacy.config` (lectures `os.environ.get(...)` dès l'import) |
| Construction `Weather(...)` (`FR-WE-70`) | Instanciait `WeatherLoader` et créait `~/.kadi/cache.db` dès `__init__` |

---

## 2. Provenance, licence et reproductibilité du polygone ADM0 (Étapes 2 et 3)

| Attribut | Valeur vérifiée |
|---|---|
| Jeu de données officiel | HDX OCHA COD-AB Benin (`cod-ab-ben`, `https://data.humdata.org/dataset/cod-ab-ben`) |
| Source cartographique | UN SALB / FAO GAUL edge-matched |
| Archive téléchargée hors ligne | `ben_admin_boundaries.geojson.zip` (`705 251` octets, SHA-256 `d4fab6aec3e8dab25522272be97cda73325949f2616fcdd4bb1477e8bea37785`) |
| Fichier extrait | `ben_admin0.geojson` (`292 823` octets, SHA-256 `8c7e47764931a170e10803566e68ccf371a25926a01801f361201533bec3c566`) |
| Métadonnées source | `adm0_pcode="BEN"`, `version=1`, `valid_from="2023-06-01"`, `updated="2026-12-18"`, `area_sqkm=115436.09` |
| CRS et ordre des axes | `urn:ogc:def:crs:OGC:1.3:CRS84` (WGS84, ordre `(lon, lat)` dans `_benin_boundary.py` ; API `Location(lat, lon)`) |
| Licence et attribution | **CC BY 3.0 IGO** (`http://creativecommons.org/licenses/by/3.0/igo/legalcode`), attribuée dans les constantes du module |
| Géométrie | `MultiPolygon` valide, `1` partie, `0` trou, `8 864` sommets, enveloppe `(0.77457, 6.234060514000021, 3.8517, 12.408611109999981)` |
| Générateur reproductible | `scripts/generate_benin_boundary.py` (hors chemin d'exécution `kadi/` ; validation structurelle + validation topologique harmonisée `shapely`/GEOS et repli Python pur indépendant de l'orientation des anneaux : aire non nulle, simplicité des anneaux, trous strictement intérieurs et strictement disjoints sans aucun contact de frontière, et respect des règles OGC `MultiPolygon` autorisant les contacts ponctuels entre parties disjointes) |
| Module compilé généré | `kadi/weather/_benin_boundary.py` (`556 514` octets après `ruff format`, constantes immuables incluant l'index statique `BENIN_ADM0_Y_STRIPS` de `256` bandes de latitude, `0` dépendance externe, `0` lecture fichier au runtime) |
| Parité oracle `shapely.covers()` (`OR-WE-01`) | **`0` divergence** sur `37/37` points témoins, `8 864/8 864` sommets et `5 000/5 000` points aléatoires déterministes dans l'enveloppe (`BENIN_ADM0_Y_STRIPS` vs parcours complet et `shapely.covers()`) |
| Temps d'exécution médian (`covers` Python pur, `5` passes x `100` appels sur `5` points représentatifs dont la bande la plus dense) | **`0,0155 ms/appel`** sur Python `3.14.4` local (`0,1014 ms/appel` sous `sys.settrace`) ; budget `< 10 ms/appel` confirmé en CI GitHub sur Python `3.12`, `3.13` et `3.14` (`d1bdf56`, `1 206` tests passés sur chaque version ; couverture CI `87,38 %`). Note : le job non bloquant `Tests d'intégration (réseau réel)` présente des timeouts HTTP 403/CHIRPS connus et ne constitue pas une validation réseau complète. |

### Procédure de mise à jour future du polygone (hors gouvernance générale `QU-5`)

Pour régénérer `kadi/weather/_benin_boundary.py` après approbation d'une demande de changement dédiée :

```bash
.kadi_venv/bin/python scripts/generate_benin_boundary.py --input /chemin/ben_admin0.geojson --output kadi/weather/_benin_boundary.py
.kadi_venv/bin/ruff format kadi/weather/_benin_boundary.py
```

---

## 3. Classification statique et limites documentées

`Location.zone` (`"south"`, `"centre"`, `"north"`) et `Location.regime` (`"bimodal"`, `"transitional"`, `"unimodal"`) constituent une **classification latitudinale statique et déterministe** aux seuils `7.5° N` et `9.0° N` (`CR-0002` / `DC-WE-02`), totalement indépendante de la longitude et de toute série observée. Elle ne doit pas être confondue avec la détection empirique des saisons agricoles (lot T5).

---

## 4. Résultats de validation locale T2 (Étapes 4 à 7)

| Contrôle | Résultat observé |
|---|---|
| `ruff format --check` (fichiers T2 + socle CI) | Succès (`68 files already formatted`) |
| `ruff check` (fichiers T2 + socle CI) | `All checks passed!` (`0` erreur) |
| `ruff check --select C901 <= 10` (code T2 + générateur) | `All checks passed!` (`0` violation) |
| `mypy` (`strict = true` sur `kadi.weather`, `_benin_boundary`, `location`, `providers` + socle/io/processing) | `Success: no issues found in 20 source files` |
| `UV_PROJECT_ENVIRONMENT=.kadi_venv uv run --locked lint-imports` | `Analyzed 45 files, 91 dependencies. Contracts: 5 kept, 0 broken.` |
| `uv lock --check` | `Resolved 93 packages` (code `0`, aucune dépendance modifiée) |
| Validation configuration CI (`pre-commit validate-config`, `ISSUE_TEMPLATE`, `test_ci_quality_scope.py`) | Succès (`18 passed`) |
| Tests T2 (`unit`, `property`, `security`, `performance`, doctests `location.py`/`providers.py`, `test_session.py`, `test_root_api.py`, sécurité désérialisation) | `219 passed in 6.29s` (`0` échec, `0` erreur) |
| Suite complète hors ligne `pytest` + couverture globale | `1 209 passed, 1 skipped (xlrd), 4 deselected (network)` ; couverture globale `88 %` (`>= 85 %`) |
| Couverture modules migrés T2 (lignes + branches) | `kadi/weather/location.py` : **`100 %`** (`98/98` stmts, `40/40` branches) ; `kadi/weather/_benin_boundary.py` : **`100 %`** (`17/17` stmts) ; `kadi/weather/providers.py` : **`100 %`** (`20/20` stmts) ; `kadi/weather/session.py` : `76 %` (contre `61 %` avant T2 ; partie T2 couverte à `100 %`) |
| Sous-processus isolés (`CC-07`, `FR-WE-70`, sans extra `geo`) | `0` lecture/écriture fichier, `0` lecture `os.environ`, `0` SQLite, `0` réseau, `0` `kadi._legacy`, `0` paquet `geo` |
| Retrait `WeatherSession` (`ADR-0004`) | Retiré de `kadi`, `kadi.weather` et `kadi.weather.session` (`AttributeError` vérifié) |

---

## 5. Éléments maintenus ouverts après T2

- **Réserves antérieures inchangées :** `G4 / DE-3`, `QU-5`, `SPEC-006`, `D7`.
- **Demandes de changement ultérieures (`not_opened` / `not_applied`) :** `DC-WE-05` (avant T3), `DC-WE-03` (avant T7), `DC-WE-04` (avant T8) ; implémentation T5 de `CR-0002`/`DC-WE-02` (`season.py`).
- **Consultations externes en attente (`pending`) :** géomaticien (suivi optionnel `DE-1`), agronome/climatologue (avant T5/T7), conseiller terrain (`QU-1` post-v2.0.0), formateur (`QU-4` avant T8).
- **Registre de migration :** `kadi.weather` reste au statut `not_started` dans `docs/audit/quality/module-migration-registry.json`.
- **Adaptations transitoires documentées :** `kadi/weather/phenology.py` (lignes 93 et 158 : `in ("north", "Nord")`) et résolution paresseuse des classes legacy non encore migrées (`WeatherLoader`, `Phenology`, `Hydrology`, `Risk`) seront remplacées dans les lots T3 à T8.
