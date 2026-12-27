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
| Générateur reproductible | `scripts/generate_benin_boundary.py` (hors chemin d'exécution `kadi/`) |
| Module compilé généré | `kadi/weather/_benin_boundary.py` (`382 040` octets, `0` dépendance externe, `0` lecture fichier au runtime) |
| Parité oracle `shapely.covers()` (`OR-WE-01`) | **`0` divergence** sur `37/37` points témoins, `8 864/8 864` sommets et `1 000/1 000` points aléatoires déterministes dans l'enveloppe |
| Temps d'exécution moyen (`covers` Python pur) | **`1,66 ms/appel`** (budget contractuel `< 10 ms/appel`) |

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

> Ajustement de périmètre validé par le mainteneur (`2026-12-27`) : `kadi/weather/session.py` (façade `Weather`, constructeur zéro-I/O `FR-WE-70` et retrait de `WeatherSession`) est conservé intact à son état pré-T2 (`e201b04`) et reporté au lot **T8**. `kadi/weather/__init__.py` résout `Weather` paresseusement afin de préserver `CC-07` dès T2.

| Contrôle | Résultat observé |
|---|---|
| `ruff format --check` (fichiers T2 + socle CI) | Succès (`66 files already formatted`) |
| `ruff check` (fichiers T2 + socle CI) | `All checks passed!` (`0` erreur) |
| `ruff check --select C901 <= 10` (code T2 + générateur) | `All checks passed!` (`0` violation) |
| `mypy` (`strict = true` sur `kadi.weather`, `_benin_boundary`, `location`, `providers` + socle/io/processing) | `Success: no issues found in 20 source files` |
| `UV_PROJECT_ENVIRONMENT=.kadi_venv uv run --locked lint-imports` | `Analyzed 45 files, 88 dependencies. Contracts: 5 kept, 0 broken.` |
| `uv lock --check` | `Resolved 93 packages` (code `0`, aucune dépendance modifiée) |
| Validation configuration CI (`pre-commit validate-config`, `ISSUE_TEMPLATE`, `test_ci_quality_scope.py`) | Succès (`18 passed`) |
| Tests T2 (`unit`, `property`, `security`, `performance`, doctests `location.py`/`providers.py`) | `86 passed in 4.17s` (`216 passed` avec `test_session.py`, `test_root_api.py` et `test_deserialization_security.py`) |
| Suite complète hors ligne `pytest` + couverture globale | `1 206 passed, 1 skipped (xlrd), 4 deselected (network)` ; couverture globale `87 %` (`>= 85 %`) |
| Couverture modules migrés T2 (lignes + branches) | `kadi/weather/location.py` : **`100 %`** (`88/88` stmts, `34/34` branches) ; `kadi/weather/_benin_boundary.py` : **`100 %`** (`16/16` stmts) ; `kadi/weather/providers.py` : **`100 %`** (`20/20` stmts) ; `kadi/weather/session.py` : inchangé (reporté en T8) |
| Sous-processus isolés (`CC-07`, `FR-WE-70` partie `Location`, sans extra `geo`) | `0` lecture/écriture fichier, `0` lecture `os.environ`, `0` SQLite, `0` réseau, `0` `kadi._legacy`, `0` `kadi.weather.session`, `0` paquet `geo` |

---

## 5. Éléments maintenus ouverts après T2

- **Report explicite en T8 :** migration de la façade `kadi/weather/session.py` (`Weather.__init__` zéro-I/O `FR-WE-70`, injection constructeur, retrait de `WeatherSession` dans `kadi`, `kadi.weather` et `kadi.weather.session`).
- **Réserves antérieures inchangées :** `G4 / DE-3`, `QU-5`, `SPEC-006`, `D7`.
- **Demandes de changement ultérieures (`not_opened` / `not_applied`) :** `DC-WE-05` (avant T3), `DC-WE-03` (avant T7), `DC-WE-04` (avant T8) ; implémentation T5 de `CR-0002`/`DC-WE-02` (`season.py`).
- **Consultations externes en attente (`pending`) :** géomaticien (suivi optionnel `DE-1`), agronome/climatologue (avant T5/T7), conseiller terrain (`QU-1` post-v2.0.0), formateur (`QU-4` avant T8).
- **Registre de migration :** `kadi.weather` reste au statut `not_started` dans `docs/audit/quality/module-migration-registry.json`.
- **Adaptations transitoires documentées :** `kadi/weather/phenology.py` (lignes 93 et 158 : `in ("north", "Nord")`) et résolution paresseuse des classes legacy non encore migrées (`Weather`, `WeatherLoader`, `Phenology`, `Hydrology`, `Risk`) seront remplacées dans les lots T3 à T8.
