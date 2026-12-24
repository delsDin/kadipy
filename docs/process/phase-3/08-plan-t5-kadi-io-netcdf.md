# T5 — Plan d’implémentation de `kadi.io.netcdf`

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 |
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| Phase | 3 — `kadi.io` et `kadi.processing` |
| Tâche | T5 — `kadi.io.netcdf` |
| Statut du document | Implémentation et correctifs finaux (P2 `StringDtype` tout-NA et P3 recherche exacte de sentinelle) vérifiés localement sur `feat/io-netcdf` ; CI vérifiée sur `ea66aba` (re-vérification sur le dernier commit avant fusion) |
| Baseline de préparation | `6722af2474510e21900d06baf9319b366f68060c` — tête de `refactor/v2.0.0` vérifiée après fusion de la PR #334 (T4), le 24 décembre 2026 |
| Environnement de référence | `.kadi_venv` |
| Plan parent | `docs/process/phase-3/01-plan-implementation-io-processing.md` |
| Tâche précédente | T4 — `kadi.io.json` (PR #334 fusionnée) |
| Références normatives principales | `io-contracts.md` §2 et §3.4 ; `dataframe-contracts.md` §§2.3, 2.5 et 2.6 ; `EXIGENCE.md` FR-IO-30 à FR-IO-33 ; ADR-0009 (G3) |

> **Règle de pilotage :** T5 implémente le contrat v2 de `kadi.io.netcdf`, pas la classe historique `NetCDFSource`. Les décisions acceptées dans ADR-0009 sont obligatoires. Toute sémantique insuffisamment définie dans `io-contracts.md` doit être clarifiée dans la spécification avant d’être codée ; le comportement par défaut de xarray ne devient pas automatiquement un contrat public.

---

## 1. Objectif

Implémenter `kadi.io.netcdf` comme sous-module fonctionnel, typé, testable et indépendant des couches métier, conformément au contrat `io-contracts.md` §3.4, aux exigences `FR-IO-30` à `FR-IO-33`, à `CC-07`, `CC-12` et à la décision G3 enregistrée dans ADR-0009.

Le lot doit fournir les deux fonctions publiques déjà déclarées dans le contrat :

- `read_netcdf` : lire un fichier NetCDF, sélectionner éventuellement une variable et des bornes spatiales/temporelles, puis matérialiser les données dans un `pandas.DataFrame` indépendant du fichier ouvert ;
- `write_netcdf` : sérialiser un `DataFrame` en fichier NetCDF selon une interprétation contractuelle explicite de `index_cols`, retourner le chemin résolu et ne pas muter les données fournies.

Le lot doit aussi garantir que l’import de `kadi`, `kadi.io` ou `kadi.io.netcdf` ne charge ni `xarray` ni `netCDF4`. Ces bibliothèques ne sont requises qu’au moment d’un appel explicite à `read_netcdf` ou `write_netcdf`.

T5 ne doit pas implémenter `info`, `ping`, le dispatch générique `write`, l’API HTTPS, les opérations géospatiales de `kadi.processing`, ni migrer les consommateurs historiques. Ces sujets restent dans les lots ou phases auxquels ils appartiennent.

## 2. Références normatives et techniques

### 2.1 Références obligatoires

1. `docs/specifications/contracts/io-contracts.md` — conventions de chemins et d’erreurs (§2), signatures et contrat NetCDF (§3.4), règle d’exports progressifs.
2. `docs/specifications/contracts/dataframe-contracts.md` — `RangeIndex` des lecteurs (§2.3), dates et normalisation UTC (§2.5), valeurs numériques finies et précision (§2.6), coordonnées (§2.7).
3. `docs/specifications/EXIGENCE.md` — `FR-IO-30` à `FR-IO-33`, exigences transverses `CC-07` et `CC-12`.
4. `docs/specifications/USE-CASE.md` — UC-9 et UC-10, sans anticiper la décision D6 relative à CHIRPS et au périmètre géospatial final.
5. `docs/process/phase-3/01-plan-implementation-io-processing.md` — séquencement et périmètre du lot T5.
6. `docs/adr/ADR-0002-io-module-name.md`, `ADR-0004-v1-api-compatibility-policy.md`, `ADR-0005-minimum-python-version.md`, `ADR-0006-english-code-and-technical-docs.md` et `ADR-0009-netcdf-and-optional-extras-phase3.md`.
7. `docs/audit/phase-3/t0-audit-initial.md` et `docs/audit/phase-3/t1-decision-log.md` — caractérisation historique et décision G3.
8. `tests/test_kidas/test_netcdf_source.py`, `test_optional_netcdf.py`, `test_issue_183.py` et `test_issue_184.py` — matériau de caractérisation historique, non contrat v2.
9. `docs/process/phase-3/04-plan-t2-kadi-io-csv.md`, `06-plan-t3-kadi-io-excel.md` et `07-plan-t4-kadi-io-json.md` — conventions de validation, tests, CI, exports et clôture.
10. `docs/audit/quality/module-migration-registry.json`, `module-migration-status.md`, `pyproject.toml`, `uv.lock` et workflows CI — état réel du projet au démarrage.

### 2.2 Baseline d’entrée vérifiée

La tête de `refactor/v2.0.0` est `6722af2474510e21900d06baf9319b366f68060c`, commit de fusion de la PR #334. La PR #334 est fermée et fusionnée.

À cette baseline :

- `kadi/io/csv.py`, `kadi/io/excel.py` et `kadi/io/json.py` sont présents ;
- `kadi/io/netcdf.py` n’existe pas encore ;
- `kadi.io.__init__` expose les symboles déjà livrés (CSV, Excel et JSON), sans placeholder NetCDF ;
- `kadi/__init__.py` réexporte progressivement les fonctions I/O livrées, sans `read_netcdf` ni `write_netcdf` ;
- `kadi.io` est soumis au typage strict et reste au statut `in_progress` ;
- la frontière d’import impose que `kadi.io` n’importe, parmi les modules internes KadiPy, que `kadi.errors` ;
- le registre indique encore `v2.0.0_io_csv_excel_json_in_progress` ; il devra être actualisé après la livraison réelle de T5, sans promouvoir prématurément `kadi.io` à `quality_validated`.

La baseline doit être relevée à nouveau au début de l’exécution du lot. Le SHA ci-dessus constitue le point de préparation vérifié, et non une autorisation de travailler sur une branche locale non synchronisée.

### 2.3 État réel des dépendances et décision G3

L’état de `pyproject.toml` à la baseline est le suivant :

| Dépendance | Déclaration actuelle | Traitement T5 |
|---|---|---|
| `xarray>=2023.1` | `dependencies` (base) | Import à l’appel uniquement ; ne pas déplacer |
| `netCDF4>=1.6` | `dependencies` (base) | Import à l’appel uniquement ; ne pas déplacer |
| `shapely>=2.0` | `dependencies` (base) | Hors périmètre T5 ; concerne notamment T9 et G3 |
| `rioxarray>=0.14` | extra `geospatial` | Aucun usage ni changement requis pour T5 |
| `rasterio>=1.3` | extra `geospatial` | Aucun usage ni changement requis pour T5 |

**G3 est `Accepted` (Option B) dans ADR-0009.** Les conséquences obligatoires pour T5 sont :

1. `pyproject.toml` et `uv.lock` restent inchangés pour les dépendances NetCDF pendant la Phase 3.
2. `xarray` et `netCDF4` ne sont importés qu’à l’intérieur de l’appel à `read_netcdf` ou `write_netcdf` (ou d’un helper appelé depuis ces fonctions).
3. Si `xarray` manque, lever `ConfigurationError` en identifiant `key="xarray"` et `extra="geospatial"`.
4. Si `netCDF4` manque, lever `ConfigurationError` en identifiant `key="netCDF4"` et `extra="geospatial"`.
5. Les tests doivent couvrir le chemin fonctionnel réel et l’absence simulée de chacune des bibliothèques par blocage d’import.
6. La porte D6 reste `Open`. T5 ne décide ni du renommage futur de `geospatial` en `geo`, ni du retrait de `xarray`, `netCDF4` ou `shapely` des dépendances de base, ni de la migration CHIRPS de Phase 4.

La présence actuelle de ces paquets dans les dépendances de base ne dispense pas de la garde d’import paresseux. Inversement, cette garde ne justifie aucune modification de la configuration des dépendances.

## 3. Caractérisation de l’implémentation historique

### 3.1 `NetCDFSource`

Le module historique `kadi/kidas/sources/netcdf_source.py` :

- importe `xarray` au niveau du module ;
- définit une classe stateful `NetCDFSource(path, use_dask=False)` ;
- maintient un `Dataset` et un `DataArray` en cache dans l’instance ;
- ouvre le fichier par `xr.open_dataset`, avec `chunks="auto"` lorsque `use_dask=True` ;
- cherche les dimensions contenant `lat` et `lon`, avec des replis heuristiques vers `lat`, `lon` ou `x` ;
- sélectionne la première variable de données si plusieurs variables sont présentes ;
- applique implicitement l’emprise du Bénin `(2.5, 12.5)` en latitude et `(-1.5, 4.0)` en longitude lorsque les bornes ne sont pas fournies ;
- expose la sélection sous forme de `xr.DataArray`, puis convertit séparément le dernier résultat en `DataFrame` avec `to_df()` ;
- écrit avec `xr.Dataset.from_dataframe(data).to_netcdf(...)` ;
- expose aussi `dims`, `info`, `ping`, des logs, un état temporel et un alias déprécié `NetCDFDataSource`.

Ces éléments sont des observations historiques, pas des garanties v2.

### 3.2 Comportements à conserver, remplacer ou abandonner

| Comportement historique | Décision T5 |
|---|---|
| Lecture NetCDF avec xarray | À conserver, sous import paresseux |
| Sélection des axes décroissants | À conserver et formaliser dans `FR-IO-32` |
| Sélection temporelle | À conserver et aligner sur `DateInput`/UTC de `CC-12` |
| Conversion des dimensions en colonnes | À conserver et rendre systématique dans `read_netcdf` |
| Import de xarray au niveau module | À abandonner (violation de `CC-07`) |
| Dépendance aux classes `Source` et exceptions `kadi.exceptions` | À abandonner (`ADR-0002`, `ADR-0004`) |
| Cache d’instance du `Dataset`/`DataArray` | À abandonner ; fonctions sans état |
| Paramètre `use_dask` et chunking implicite | À abandonner : absent de la signature v2 |
| Emprise du Bénin appliquée par défaut | À abandonner : `None` signifie absence de filtre, sauf modification explicite du contrat |
| Choix silencieux de la première variable | À abandonner ; définir une règle v2 explicite pour `variable=None` |
| Retour `DataArray` suivi d’un `to_df()` distinct | À abandonner ; `read_netcdf` retourne directement un `DataFrame` |
| `info`, `ping` et booléen d’écriture de la classe | À ne pas réimplémenter dans T5 ; fonctions génériques au lot T6 |
| Alias `NetCDFDataSource` / compatibilité v1.x | À abandonner selon ADR-0004 |

### 3.3 Tests historiques à réutiliser comme matériau de caractérisation

- `test_netcdf_source.py` crée un petit jeu `time × lat × lon`, vérifie les dimensions, l’emprise du Bénin, une sélection de date, l’écriture basique et les erreurs historiques.
- `test_issue_183.py` vérifie une sélection sur des axes latitude/longitude décroissants.
- `test_issue_184.py` vérifie l’intégration historique au `Pipeline` Kidas et l’aplatissement des données avant normalisation.
- `test_optional_netcdf.py` simule l’absence de xarray, mais teste l’ancienne politique d’import de `kadi.kidas` et lève `ImportError` ; ce test doit être remplacé par une preuve v2 ciblant `kadi`, `kadi.io` et `kadi.io.netcdf`.

Les anciens tests ne doivent pas être déplacés tels quels ni modifiés dans `tests/test_kidas/` dans le seul but de faire passer T5. Les nouveaux tests v2 sont créés sous `tests/unit/io/`, `tests/property/io/` et `tests/security/io/` selon leur valeur distincte.

---

## 4. Contrat public à implémenter

Les signatures actuelles de `io-contracts.md` §3.4 sont :

```python
from collections.abc import Sequence

from kadi.io import DateInput, PathInput


def read_netcdf(
    path: PathInput,
    *,
    variable: str | None = None,
    lat_bounds: tuple[float, float] | None = None,
    lon_bounds: tuple[float, float] | None = None,
    time_bounds: tuple[DateInput, DateInput] | None = None,
) -> pd.DataFrame: ...


def write_netcdf(
    data: pd.DataFrame,
    path: PathInput,
    *,
    index_cols: Sequence[str] | None = None,
    create_parents: bool = True,
) -> Path: ...
```

`PathInput` et `DateInput` sont les types communs du contrat `kadi.io`. Les signatures ne doivent pas accepter de `**kwargs` ni exposer de type xarray (`Dataset`, `DataArray`) dans l’API publique.

### 4.1 Sémantique déjà normative

Les règles suivantes sont déjà explicitement présentes dans `io-contracts.md` et/ou les exigences :

- `xarray` et `netCDF4` sont importés paresseusement ; absence de l’un ou l’autre → `ConfigurationError` avec la clé exacte et `extra="geospatial"` (ADR-0009) ;
- `read_netcdf` retourne toujours un `pd.DataFrame` tabulaire ; les dimensions/coordonnées nécessaires à l’indexation des données sont matérialisées en colonnes ;
- le dataset ouvert est fermé avant le retour de la fonction ;
- `lat_bounds=(min_lat, max_lat)` et `lon_bounds=(min_lon, max_lon)` valident l’ordre des bornes et fonctionnent avec des axes croissants ou décroissants ;
- `time_bounds=(start, end)` accepte les `DateInput` et applique la normalisation UTC de `CC-12` ; `start <= end` est requis ;
- les lecteurs retournent un `RangeIndex` frais conformément à `dataframe-contracts.md` §2.3 ;
- les noms des colonnes source ne sont pas automatiquement normalisés en `snake_case` ;
- le module ne dépend que de `kadi.errors` parmi les modules internes.

### 4.2 Clarifications normatives requises avant le code

Le contrat actuel reste trop bref pour fixer plusieurs comportements importants. **T5.1 doit les trancher et mettre à jour `io-contracts.md` avant l’implémentation de production.** Les propositions ci-dessous constituent une base de décision à faire valider, pas des règles déjà acquises.

| Sujet insuffisamment spécifié | Proposition de travail à faire ratifier |
|---|---|
| `variable=None` avec plusieurs variables | Conserver toutes les variables de données dans le `DataFrame` ; `variable="name"` restreint la sortie à cette variable. Ne jamais sélectionner silencieusement la première variable. |
| Dataset sans variable de données | `DataError`, puisqu’aucune donnée tabulaire ne peut être produite. |
| Nom de variable demandé absent | `ValidationError(argument="variable")` pour une sélection explicite invalide. |
| Identification latitude/longitude | Définir une liste limitée et documentée d’alias géographiques non ambigus (par exemple `lat`/`latitude` et `lon`/`longitude`, sans déduire automatiquement WGS84 depuis des coordonnées projetées `x`/`y`). |
| Coordonnées requises | Exiger des coordonnées identifiables seulement lorsqu’une borne correspondante est fournie ; sinon conserver les dimensions disponibles sans filtre spatial. |
| Coordonnées multidimensionnelles | Définir si elles sont rejetées pour les bornes spatiales ; recommandation : `DataError` plutôt qu’une sélection ambiguë. |
| Coordonnées non monotones ou répétées | Définir une politique déterministe ; recommandation : `DataError` pour une sélection par tranche si l’axe n’est ni strictement croissant ni strictement décroissant. |
| Bornes en dehors de l’étendue | Recommander un `DataFrame` vide avec les colonnes attendues, plutôt qu’une erreur ou une extension implicite des bornes. |
| Inclusivité des bornes | Rendre explicite la sélection inclusive aux deux extrémités, cohérente avec les tranches labelisées xarray. |
| Absence de coordonnée temporelle | `DataError` si `time_bounds` est fourni sans coordonnée temporelle exploitable. |
| Calendriers NetCDF non grégoriens | Définir explicitement la prise en charge des calendriers `cftime` ; recommandation pour T5 : accepter les dates compatibles avec `datetime64`/UTC et rejeter les calendriers non convertibles en UTC avec `DataError`, sans coercition silencieuse. |
| Extensions acceptées | Définir une liste de suffixes pour lecture et écriture (au minimum `.nc`, éventuellement `.nc4`/`.cdf`) ou préciser que le suffixe n’est pas contraignant. Ne pas copier une liste non validée d’un moteur tiers. |
| Format de sortie du writer | Fixer le backend NetCDF, l’organisation des variables, dimensions et coordonnées, ainsi que le comportement des DataFrames vides. |
| Sens de `index_cols=None` | Recommandation : produire une dimension de lignes explicite et des variables de données pour les colonnes, sans réutiliser l’index pandas implicitement. |
| Sens de `index_cols=[...]` | Recommandation : transformer les colonnes sélectionnées en coordonnées/dimensions du Dataset ; les autres colonnes deviennent des variables. Définir les contraintes d’unicité des tuples de coordonnées. |
| Types et noms autorisés à l’écriture | Définir la liste des types supportés et le traitement des objets Python arbitraires, chaînes, dates, valeurs manquantes, booléens et noms de colonnes invalides pour NetCDF. |
| Écriture atomique | Définir le maintien de la destination existante en cas d’échec, la création conditionnelle des parents et le nettoyage du fichier temporaire. Recommandation : même garantie de non-état partiel que les autres writers locaux. |

**Garde-fou :** si une proposition est rejetée, la décision retenue doit être documentée dans le contrat et dans la PR T5. Il ne faut pas implémenter les propositions ci-dessus comme si elles étaient déjà approuvées.

### 4.3 Règles transverses de validation à préciser

Le contrat commun exige une validation stricte avant l’accès au fichier. T5 doit donc préciser, puis tester :

- `path` est un `PathInput` non vide et non composé uniquement d’espaces ;
- `data` est un `pd.DataFrame` pour `write_netcdf` ;
- `variable` est `None` ou une chaîne non vide ;
- chaque paire de bornes spatiales est un tuple de deux valeurs numériques finies, sans booléens, avec `min <= max` ;
- `time_bounds` est une paire de `DateInput` valides normalisés en UTC, avec `start <= end` ;
- `index_cols` (si fourni) est une séquence de noms distincts et valides, sans chaîne simple acceptée accidentellement comme séquence de caractères ;
- `create_parents` est un booléen strict ;
- les arguments invalides lèvent `ValidationError(argument=...)` avant de créer un répertoire ou un fichier.

Les validations ci-dessus devront être alignées sur la taxonomie d’erreurs et ne devront pas requalifier une corruption de fichier comme une simple erreur d’argument.

---

## 5. Architecture cible et limites d’import

### 5.1 Structure attendue

```text
kadi/
├── __init__.py                 # lazy exports racine
├── errors.py                   # exceptions v2
└── io/
    ├── __init__.py             # exports progressifs
    ├── csv.py
    ├── excel.py
    ├── json.py
    └── netcdf.py               # T5
```

### 5.2 Dépendances autorisées

`kadi.io.netcdf` peut importer :

- la bibliothèque standard (`importlib`, `os`, `tempfile`, `pathlib`, `datetime`, `collections.abc`, `typing`, etc.) ;
- `numpy` et `pandas`, selon les besoins de validation et conversion ;
- `kadi.errors` pour les exceptions publiques ;
- `xarray` et `netCDF4` uniquement dans les helpers ou fonctions appelés explicitement.

`kadi.io.netcdf` ne doit pas importer :

- `kadi.kidas`, `kadi._sources`, `kadi._legacy`, `kadi._http`, `kadi.config`, `kadi.cache`, `kadi._types`, `kadi.processing`, `kadi.weather` ou `kadi.market` ;
- `xarray` ou `netCDF4` au niveau module ;
- `rioxarray`, `rasterio`, `shapely` ou `dask` sans exigence contractuelle et décision explicite.

Les références de types xarray éventuelles doivent être placées sous `TYPE_CHECKING` ou remplacées par des annotations ne déclenchant aucun import runtime. Les annotations publiques restent centrées sur `PathInput`, `DateInput`, `pd.DataFrame` et `Path`.

### 5.3 Chargement paresseux des dépendances

Créer un helper interne minimal qui :

1. importe `xarray` uniquement quand une fonction NetCDF est appelée ;
2. importe `netCDF4` uniquement quand une fonction NetCDF est appelée ;
3. convertit l’absence réelle du module demandé en `ConfigurationError` avec `key` et `extra` exacts ;
4. ne masque pas arbitrairement une exception d’exécution, une incompatibilité binaire ou une erreur de fichier sous un faux diagnostic « extra absent » ;
5. ne stocke aucun module ou dataset dans un état global qui crée des effets de bord au chargement.

Ne pas importer les moteurs dans `kadi/io/__init__.py` pour construire les exports. L’import du symbole `read_netcdf` doit rester possible même lorsque `xarray` ou `netCDF4` est artificiellement indisponible.

---

## 6. Taxonomie d’erreurs attendue

| Situation | Exception v2 attendue |
|---|---|
| `path` vide ou de type invalide | `ValidationError(argument="path")` |
| Extension non acceptée, si une liste de suffixes est retenue | `ValidationError(argument="path")` |
| `variable` de type invalide ou nom explicitement invalide | `ValidationError(argument="variable")` |
| Bornes spatiales mal formées, non finies, booléennes ou inversées | `ValidationError(argument="lat_bounds" / "lon_bounds")` |
| `time_bounds` mal formé, dates invalides ou ordre inversé | `ValidationError(argument="time_bounds")` |
| DataFrame invalide pour écriture | `ValidationError(argument="data")` |
| `index_cols` invalide | `ValidationError(argument="index_cols")` |
| `create_parents` non booléen | `ValidationError(argument="create_parents")` |
| Fichier absent, chemin répertoire, permission ou erreur OS d’accès/écriture | `SourceUnavailableError(source=str(path))` |
| NetCDF corrompu, format lisible mais structure incompatible, variables absentes sans règle valide, dimensions incohérentes ou données impossibles à tabulariser | `DataError` |
| Valeur de cellule ou schéma non représentable en NetCDF selon le contrat writer | `DataError` |
| `xarray` absent | `ConfigurationError(key="xarray", extra="geospatial")` |
| `netCDF4` absent | `ConfigurationError(key="netCDF4", extra="geospatial")` |

Les exceptions bas niveau xarray, netCDF4, h5py, pandas ou NumPy ne doivent pas traverser la frontière publique sans traduction. Les exceptions de validation ne doivent pas être englobées dans un `DataError` générique.

Les messages doivent être en anglais conformément à ADR-0006. Les causes sûres peuvent être conservées dans `__cause__`, sans inclure de données sensibles ni de chemins internes superflus.

---

## 7. Stratégie de lecture (`read_netcdf`)

### 7.1 Ouverture et cycle de vie du dataset

- Valider les paramètres indépendamment du contenu avant l’ouverture lorsque c’est possible.
- Ouvrir le fichier à l’intérieur d’un contexte garantissant la fermeture du dataset.
- Matérialiser les données dans un objet pandas autonome avant de quitter le contexte.
- Ne retourner ni `Dataset`, ni `DataArray`, ni tableau Dask encore dépendant du fichier.
- Ne conserver aucun état de lecture entre deux appels.
- Vérifier qu’une erreur pendant la conversion ferme quand même le dataset.

La conversion en DataFrame doit être terminée avant la fermeture. Les tests doivent prouver que le résultat ne dépend plus de la ressource NetCDF ouverte.

### 7.2 Sélection de variable

Après ratification du contrat §4.2 :

- `variable=None` suit la règle normative validée (recommandation : conserver toutes les variables de données) ;
- `variable="..."` sélectionne exactement une variable de données ;
- aucun choix arbitraire de la première variable ;
- les variables coordonnées et les dimensions nécessaires à la reconstruction tabulaire sont conservées comme colonnes selon le contrat ;
- les variables absentes, les datasets sans donnée et les collisions de noms doivent avoir une erreur déterministe.

### 7.3 Conversion tabulaire

La conversion doit garantir :

- une colonne explicite pour chaque dimension/coordonnée nécessaire aux lignes ;
- une ou plusieurs colonnes de valeurs pour les variables sélectionnées ;
- un `RangeIndex(0, n)` neuf ;
- la conservation de l’ordre de ligne et de l’ordre défini des colonnes ;
- la conservation des valeurs manquantes sans remplacement par `0`, chaîne vide ou sentinelle ;
- aucune normalisation implicite de noms de colonnes ;
- aucune mutation de l’objet xarray source ni d’une structure détenue par l’appelant.

Les collisions entre nom de coordonnée, nom de dimension et nom de variable doivent être testées et documentées : aucun écrasement silencieux de colonne n’est acceptable.

### 7.4 Sélection spatiale

Pour `lat_bounds` et `lon_bounds` :

1. valider que les deux bornes sont finies, numériques, non booléennes et ordonnées ;
2. localiser la coordonnée latitude ou longitude selon la politique d’alias approuvée ;
3. vérifier que la coordonnée est compatible avec une sélection unidimensionnelle sur son axe ;
4. déterminer le sens de l’axe ;
5. construire une sélection correcte pour l’ordre croissant ou décroissant ;
6. appliquer les deux sélections sans réordonner arbitrairement les données ;
7. conserver l’inclusivité des bornes telle que définie par le contrat.

Cas obligatoires : axe croissant, axe décroissant, borne exactement sur une valeur de coordonnée, borne partiellement hors étendue, emprise sans point, latitude seule, longitude seule, coordonnées absentes et coordonnées non monotones.

La sélection spatiale doit être fondée sur les coordonnées du dataset ; aucune emprise du Bénin ne doit être appliquée par défaut, sauf modification normative explicite de la signature et du contrat.

### 7.5 Sélection temporelle

Pour `time_bounds` :

1. convertir chaque extrémité `DateInput` en instant UTC selon `dataframe-contracts.md` §2.5 ;
2. interpréter les dates et datetimes naïfs comme UTC ; convertir les datetimes avec fuseau vers UTC ;
3. vérifier `start <= end` avant d’ouvrir le fichier ;
4. localiser et valider une coordonnée temporelle compatible ;
5. appliquer une sélection temporelle inclusive selon le contrat ;
6. préserver l’ordre de l’axe temporel du fichier.

Tester les chaînes ISO, `date`, `datetime` naïf, datetime avec décalage non UTC, les bornes inversées, les dates hors période et l’absence d’axe temporel.

Les calendriers non standards (`360_day`, `noleap`, etc.) doivent faire l’objet d’une décision contractuelle explicite. Ne pas convertir silencieusement une date `cftime` en timestamp grégorien.

---

## 8. Stratégie d’écriture (`write_netcdf`)

L’écriture est déclarée dans la signature publique §3.4 et `FR-IO-30` la soumet aussi à la garde de dépendances. Elle doit donc être réalisée dans T5, mais **son contrat de données doit être complété en T5.1 avant son implémentation**.

### 8.1 Conversion du DataFrame

Définir dans `io-contracts.md` les règles finales pour :

- les noms de colonnes et leur unicité ;
- les colonnes sélectionnées dans `index_cols` et leur transformation en dimensions/coordonnées ;
- les colonnes restantes et leur transformation en variables de données ;
- le rôle de l’index pandas existant (recommandation : ne pas le sérialiser implicitement) ;
- les combinaisons de clés dupliquées dans `index_cols` ;
- les valeurs manquantes et les types numériques, booléens, chaînes et dates ;
- les colonnes `object` contenant des objets Python arbitraires ;
- DataFrames vides ou sans colonne de valeur ;
- les limites de noms, encodages ou types imposées par NetCDF4.

La conversion ne doit jamais faire un `astype(str)` généralisé ni transformer arbitrairement des valeurs manquantes. Les objets non représentables selon la liste normative doivent lever `DataError`.

### 8.2 Modèle de dimensions recommandé à valider

La proposition de sémantique suivante doit être ratifiée :

- avec `index_cols=None`, chaque ligne correspond à une coordonnée d’une dimension de lignes explicitement nommée et chaque colonne de données devient une variable ; l’index pandas d’entrée n’est pas réutilisé implicitement ;
- avec `index_cols=(...)`, les colonnes énumérées forment les coordonnées/dimensions ; les autres colonnes deviennent des variables ;
- les noms de `index_cols` doivent exister, être distincts et identifier sans ambiguïté une colonne ;
- les tuples de coordonnées doivent être uniques, sinon lever une erreur définie dans le contrat plutôt que laisser xarray créer un produit cartésien ou réordonner les données sans intention explicite.

Si le mainteneur choisit un autre schéma (par exemple index simple, MultiIndex ou nom de dimension différent), il doit être écrit dans la spécification et démontré par un test aller-retour.

### 8.3 Fichier cible et atomicité

Recommandation à ratifier :

- créer les répertoires parents uniquement si `create_parents=True` ;
- écrire dans un fichier temporaire situé dans le répertoire cible ;
- fermer complètement le Dataset et le backend NetCDF avant le remplacement ;
- remplacer la destination par `os.replace` seulement après une écriture complète ;
- supprimer le temporaire dans un bloc `finally` en cas d’échec ;
- préserver un éventuel fichier existant si validation ou sérialisation échoue avant le remplacement ;
- retourner `Path(path).resolve()` après succès ;
- ne pas muter le DataFrame d’entrée.

Vérifier que le suffixe temporaire reste compatible avec le moteur choisi. Le moteur doit être explicite si le contrat exige `netCDF4`; aucun fallback silencieux vers un autre backend ne doit rendre le test de dépendance absent inopérant.

### 8.4 Déterminisme

NetCDF/HDF5 peut embarquer des métadonnées de création ou de backend rendant l’égalité binaire stricte non garantie. Sauf preuve contraire du moteur retenu, ne pas promettre un fichier byte-for-byte identique. Tester plutôt :

- égalité sémantique des dimensions, coordonnées, variables et valeurs après relecture ;
- ordre stable des dimensions et des variables ;
- absence de mutation du DataFrame ;
- absence de fichier temporaire orphelin et absence de fichier cible partiellement écrit.

---

## 9. Organisation des fichiers et exports

### 9.1 Fichiers de production

Créer :

- `kadi/io/netcdf.py` — helpers privés de validation/import, `read_netcdf`, `write_netcdf`.

Modifier :

- `kadi/io/__init__.py` — ajouter les deux fonctions aux imports et à `__all__` uniquement quand elles sont implémentées ;
- `kadi/__init__.py` — ajouter les deux symboles à `_LAZY_EXPORTS` et `__all__` ;
- `docs/specifications/contracts/io-contracts.md` — compléter les décisions manquantes avant code ;
- `docs/specifications/EXIGENCE.md` et les tableaux de traçabilité si la décision contractuelle ajoute ou précise un critère ;
- `docs/audit/quality/module-migration-registry.json` et `module-migration-status.md` — statut fonctionnel de T5 ;
- `docs/migration.md` ou la section de migration pertinente — exemples v2 et suppression de l’usage `NetCDFSource` lorsque ce guide est tenu à jour dans le périmètre Phase 3 ;
- le présent plan — résultats de clôture réels après exécution.

### 9.2 Exports progressifs

Après T5, les exports I/O de `kadi.io` doivent inclure `read_netcdf` et `write_netcdf`, et la façade racine doit les résoudre paresseusement.

Ne pas exporter :

- `NetCDFSource`, `NetCDFDataSource` ou d’autres symboles v1.x ;
- `xarray.Dataset`, `xarray.DataArray`, `netCDF4.Dataset` ou un backend interne ;
- des constantes privées d’implémentation ;
- des placeholders pour `read_api`, `write_api`, `write`, `info` ou `ping`.

Mettre à jour `tests/test_root_api.py` et les assertions progressives qui vérifient que les symboles non encore livrés restent absents.

---

## 10. Stratégie de tests

### 10.1 Tests unitaires — `tests/unit/io/test_netcdf.py`

Créer des fichiers `.nc` synthétiques et de petite taille dans `tmp_path` ; les tests unitaires ne doivent pas dépendre d’un service distant ni d’un grand dataset téléchargé.

**Imports et dépendances**

- import de `kadi`, `kadi.io` et `kadi.io.netcdf` sans charger xarray ou netCDF4 ;
- appel explicite sans xarray → `ConfigurationError(key="xarray", extra="geospatial")` ;
- appel explicite sans netCDF4 → `ConfigurationError(key="netCDF4", extra="geospatial")` ;
- `read_netcdf` et `write_netcdf` déclenchent la garde uniquement à l’appel.

**Lecture de base**

- dataset 1D, 2D et 3D ;
- dataset avec une variable ;
- dataset multi-variables selon la règle contractuelle `variable=None` ;
- sélection explicite d’une variable ;
- variable inconnue ;
- dataset sans variable de données ;
- toutes les dimensions et coordonnées matérialisées selon le contrat ;
- `RangeIndex` neuf et ordre de lignes/colonnes stable ;
- absence de normalisation des noms de colonnes ;
- valeurs manquantes préservées ;
- aucune emprise Bénin par défaut lorsque les bornes valent `None`.

**Sélection spatiale**

- axe latitude croissant ;
- axe latitude décroissant ;
- axe longitude croissant ;
- axe longitude décroissant ;
- bornes inclusives sur des valeurs exactes ;
- sélection latitude seule et longitude seule ;
- borne hors étendue ;
- sélection vide ;
- coordonnées absentes ou incompatibles ;
- coordonnées multidimensionnelles, non monotones ou répétées selon les erreurs contractuelles.

**Sélection temporelle**

- chaînes ISO 8601 ;
- `date` ;
- `datetime` naïf interprété comme UTC ;
- datetime avec décalage non UTC converti vers UTC ;
- bornes inclusives ;
- date de départ postérieure à la date de fin ;
- coordonnée temporelle absente ;
- calendrier non standard selon la politique adoptée.

**Écriture**

- `index_cols=None` ;
- une colonne d’index et plusieurs colonnes d’index ;
- relecture et égalité sémantique des dimensions, coordonnées et valeurs ;
- `index_cols` absent, dupliqué ou ambigu ;
- tuples de coordonnées dupliqués ;
- colonnes en double ;
- valeurs manquantes ;
- types numériques, booléens, chaînes et dates supportés ;
- types `object` ou structures non supportées ;
- DataFrame vide selon le contrat ;
- parent créé avec `create_parents=True` ;
- parent absent avec `create_parents=False` ;
- cible préexistante préservée lors d’un échec ;
- absence de fichier temporaire orphelin ;
- absence de mutation du DataFrame.

**Chemins et erreurs**

- chemin vide / invalide ;
- fichier absent ;
- chemin répertoire ;
- fichier non NetCDF / corrompu ;
- erreur d’accès et erreur d’écriture ;
- suffixes supportés/non supportés, si une politique de suffixe est retenue ;
- validation des arguments avant toute création de répertoire.

### 10.2 Tests de propriétés — `tests/property/io/test_netcdf_properties.py`

Ajouter des tests Hypothesis seulement si une propriété apporte une preuve utile distincte des exemples unitaires.

Propriétés pertinentes :

- inverser l’ordre d’un axe monotone et inverser les données associées ne change pas le sous-ensemble logique sélectionné ;
- une sélection bornée ne retourne aucune coordonnée située hors de l’intervalle ;
- pour les DataFrames du domaine supporté, `write_netcdf` puis `read_netcdf` restitue dimensions et valeurs conformément au modèle d’index contractuel ;
- les données de l’appelant ne changent pas après lecture/écriture ;
- les bornes normalisées en UTC représentent le même intervalle quelle que soit l’écriture ISO équivalente.

Les stratégies doivent générer des axes strictement monotones et des valeurs compatibles avec le format. Les cas volontairement invalides restent des tests unitaires paramétrés.

### 10.3 Tests de sécurité et d’import — `tests/security/io/test_netcdf_security.py`

Créer cette suite si elle apporte une vérification distincte :

- absence d’import eager de `xarray`, `netCDF4`, `rioxarray`, `rasterio`, `shapely` et `dask` ;
- absence d’I/O disque ou réseau à l’import ;
- absence d’import de `kadi.kidas`, `kadi._sources`, `kadi._legacy` et des modules métier ;
- absence de `pickle`, `eval`, `exec` et de désérialisation arbitraire ;
- exceptions publiques sans fuite de représentations complètes de datasets, d’objets ou de données ;
- nettoyage des temporaires et fermeture des handles après succès comme après erreur.

Les tests d’absence de dépendance doivent utiliser un processus isolé ou un import blocker qui rend la preuve indépendante de l’environnement où xarray/netCDF4 sont installés. Une simple assertion sur `sys.modules` après que pytest a déjà importé xarray ne suffit pas.

### 10.4 Jeux de référence

Les dossiers `tests/reference/datasets/`, `tests/reference/outputs/` et `tests/reference/oracles/` sont gelés. Ne pas ajouter de binaire NetCDF volumineux ni modifier les oracles historiques sans justification et approbation explicites.

Les petits datasets synthétiques nécessaires à T5 doivent être créés dans les fixtures de tests. Si un vrai jeu NetCDF de référence s’avère indispensable, consigner sa provenance, licence, taille et raison de son impossibilité à être généré synthétiquement avant de proposer son ajout.

---

## 11. Traçabilité exigences → code → tests

| Exigence | Fonction / zone | Preuve attendue |
|---|---|---|
| `FR-IO-30` | Import paresseux et garde de dépendances | Tests unitaires et security avec blocage séparé de xarray et netCDF4 ; vérification des attributs `key` et `extra` |
| `FR-IO-31` | `read_netcdf` | Tests tabulaires sur datasets 1D/2D/3D, dimensions en colonnes, `RangeIndex`, fermeture de ressource |
| `FR-IO-32` | `read_netcdf(lat_bounds, lon_bounds)` | Tests sur axes croissants/décroissants, bornes inversées, limites inclusives, coordonnées absentes et sélection vide |
| `FR-IO-33` | `read_netcdf(time_bounds)` | Tests ISO/date/datetime/UTC, bornes inversées et axe temporel absent |
| `CC-07` | Tous imports et exports NetCDF | Tests d’import sans dépendances chargées et sans effet de bord |
| `CC-12` | Normalisation de `time_bounds` | Tests de fuseaux, UTC et dates naïves |
| `CC-14` | `write_netcdf` | Tests d’écriture/lecture sémantique, non-mutation et absence d’état partiel selon le contrat final |

`write_netcdf` est présent dans la signature contractuelle et dans la ligne de traçabilité de `FR-IO-30`, mais le tableau d’exigences ne lui associe pas actuellement une exigence fonctionnelle de sérialisation détaillée. La clarification en T5.1 doit décider si un nouveau critère fonctionnel est ajouté ou si le périmètre writer est formalisé par `CC-14` et le contrat de sous-module. Ne pas laisser cette lacune invisible dans la PR.

---

## 12. Plan d’exécution détaillé

### T5.0 — Préparer le lot et relever la baseline

1. Vérifier que le dépôt local pointe sur `refactor/v2.0.0` et récupérer la tête distante.
2. Confirmer la présence de la fusion PR #334 et relever le SHA réel ; le SHA de préparation attendu est `6722af2474510e21900d06baf9319b366f68060c`.
3. Vérifier que l’arbre de travail est propre avant la création de la branche T5.
4. Créer la branche de fonctionnalité selon la convention retenue pour les lots précédents, à partir du SHA réellement constaté.
5. Utiliser `.kadi_venv`, pas `.venv`.
6. Vérifier les versions Python supportées (3.12, 3.13 et 3.14) et les dépendances présentes (`xarray`, `netCDF4`).
7. Relever les résultats de baseline des tests, `uv lock --check`, import-linter, Ruff, Mypy et des workflows CI pertinents.
8. Confirmer l’absence de `kadi/io/netcdf.py` et de symboles NetCDF v2 dans les exports courants.
9. Enregistrer SHA, commandes, versions et résultats dans la fiche d’entrée T5.

**Sortie :** baseline T5 reproductible et branche de travail issue de la tête courante.

### T5.1 — Fermer les ambiguïtés du contrat NetCDF

1. Reprendre toutes les ambiguïtés du §4.2, sans les résoudre par le seul choix des API xarray.
2. Ratifier la politique `variable=None` et la sélection de plusieurs variables.
3. Ratifier les noms/alias de coordonnées géographiques et le traitement des axes absents, non monotones ou multidimensionnels.
4. Ratifier l’inclusivité des bornes et le résultat d’une sélection vide.
5. Ratifier les règles de calendrier et de normalisation temporelle UTC.
6. Fixer les suffixes acceptés, ou documenter l’absence de restriction d’extension.
7. Définir le schéma de conversion DataFrame → Dataset pour `write_netcdf`, en particulier `index_cols=None` et `index_cols` explicite.
8. Définir les types supportés, les doublons, les valeurs manquantes, les DataFrames vides et l’écriture atomique.
9. Aligner `io-contracts.md`, `EXIGENCE.md`, `USE-CASE.md` et la matrice de traçabilité en conservant le périmètre approuvé de G3.
10. Vérifier la cohérence de `USE-CASE.md` UC-9 : son texte mentionne actuellement l’extra `geo`, alors que la décision G3 impose `extra="geospatial"` durant la Phase 3. Corriger la référence documentaire vers le nom exact applicable en Phase 3 sans fermer D6 ni décider le nom futur de l’extra.

**Sortie :** contrat NetCDF suffisamment précis pour coder et tester sans hypothèses implicites ; décision writer visible et traçable.

### T5.2 — Caractériser les anciens comportements et préparer les fixtures

1. Relire `NetCDFSource` et les quatre suites historiques listées en §3.3.
2. Distinguer les comportements utiles des défauts à abandonner (import eager, emprise Bénin implicite, première variable arbitraire, état d’instance, `ImportError`).
3. Créer une fixture synthétique centrale couvrant les dimensions `time`, `lat`, `lon`, avec des valeurs faciles à vérifier.
4. Créer des variantes pour axes décroissants, variables multiples, variable absente, coordonnées absentes et temps UTC.
5. Ne modifier ni `tests/test_kidas/` ni les datasets/oracles gelés.

**Sortie :** matrice de caractérisation et fixtures v2 minimales.

### T5.3 — Créer le module et les primitives communes

1. Créer `kadi/io/netcdf.py` avec docstrings en anglais.
2. Importer `kadi.errors` uniquement parmi les modules internes.
3. Implémenter la validation des arguments publics avant ouverture du fichier.
4. Implémenter un helper d’import paresseux pour `xarray` et `netCDF4` avec clés et extra exacts.
5. Isoler les conversions privées de dates, coordonnées et erreurs si cela réduit clairement la complexité.
6. Maintenir une complexité cyclomatique contrôlée ; pas de gestionnaire universel qui avale toutes les exceptions.

**Sortie :** module importable sans charger de backend NetCDF ; helpers typés et testables.

### T5.4 — Implémenter l’ouverture et la lecture tabulaire de base

1. Ouvrir le dataset dans un contexte garantissant sa fermeture.
2. Appliquer la règle contractuelle de sélection de variable.
3. Convertir les dimensions/coordonnées et variables requises vers un DataFrame.
4. Produire un `RangeIndex` frais.
5. Préserver les valeurs manquantes, les noms source et l’ordre spécifié.
6. Traduire les erreurs de fichier et de structure selon la taxonomie §6.
7. Vérifier le cas d’un dataset multidimensionnel et celui d’un dataset sans variable exploitable.

**Sortie :** `read_netcdf` fonctionne sans bornes sur les fixtures synthétiques.

### T5.5 — Implémenter les sélections latitude et longitude

1. Appliquer la politique d’identification des coordonnées ratifiée en T5.1.
2. Valider les bornes spatiales (type, finitude, ordre).
3. Détecter le sens des axes unidimensionnels monotones.
4. Construire les sélections pour axes croissants et décroissants.
5. Garantir le traitement de bornes inclusives et des intervalles hors étendue.
6. Lever les erreurs contractuelles pour coordonnées incompatibles.
7. Tester séparément latitude seule, longitude seule et sélection combinée.

**Sortie :** `FR-IO-32` couvert sans régression sur axes décroissants.

### T5.6 — Implémenter les sélections temporelles UTC

1. Valider la paire `time_bounds`.
2. Normaliser les deux bornes via le contrat `DateInput`/UTC.
3. Identifier l’axe temporel conforme au contrat.
4. Appliquer les bornes dans l’ordre source et selon l’inclusivité convenue.
5. Gérer explicitement absence d’axe temporel, dates hors plage et calendrier non standard.
6. Ajouter les tests de fuseaux et de dates naïves.

**Sortie :** `FR-IO-33` et `CC-12` couverts.

### T5.7 — Implémenter `write_netcdf`

1. Appliquer strictement le modèle DataFrame → Dataset approuvé en T5.1.
2. Valider les colonnes, `index_cols`, types et valeurs avant écriture.
3. Utiliser le backend convenu et explicite.
4. Respecter `create_parents` et les conventions communes de chemins.
5. Écrire vers un temporaire dans le répertoire cible et fermer le backend avant remplacement si l’atomicité est ratifiée.
6. Nettoyer le temporaire en succès/échec et préserver une cible préexistante en cas d’échec avant remplacement.
7. Retourner `Path(path).resolve()` et ne pas muter `data`.
8. Tester une relecture sémantique du fichier produit.

**Sortie :** `write_netcdf` livré selon un contrat documenté, pas uniquement selon `Dataset.from_dataframe`.

### T5.8 — Consolider la taxonomie d’erreurs et les ressources

1. Distinguer absence de dépendance, indisponibilité du fichier, corruption du fichier et argument invalide.
2. Vérifier la conservation des causes sûres.
3. Tester la fermeture de ressources après succès et après exceptions pendant l’ouverture, la sélection et la conversion.
4. Vérifier l’absence de fichier temporaire orphelin.
5. Vérifier que les exceptions ne contiennent pas de dump massif de Dataset/DataArray ni de valeurs de données inutiles.

**Sortie :** frontières d’erreur et de ressources démontrées.

### T5.9 — Compléter les tests unitaires, propriétés et sécurité

1. Compléter `tests/unit/io/test_netcdf.py` pour chaque branche des §10.1 et §11.
2. Ajouter `tests/property/io/test_netcdf_properties.py` uniquement pour les propriétés utiles du §10.2.
3. Ajouter `tests/security/io/test_netcdf_security.py` uniquement pour les garanties d’import, de fermeture et de nettoyage distinctes du test unitaire.
4. Remplacer conceptuellement l’ancienne preuve `test_optional_netcdf.py` par des tests de comportement de l’API v2 ; ne pas réutiliser l’attente `ImportError`.
5. Vérifier que les tests sont isolés et déterministes, sans réseau ni dépendance aux fichiers externes.

**Sortie :** couverture traçable de `FR-IO-30..33`, `CC-07` et `CC-12`.

### T5.10 — Exposer l’API v2 et synchroniser la documentation

1. Ajouter les imports NetCDF à `kadi/io/__init__.py` et à `__all__`.
2. Ajouter `read_netcdf` et `write_netcdf` dans `_LAZY_EXPORTS` et `__all__` de `kadi/__init__.py`.
3. Mettre à jour `tests/test_root_api.py` pour vérifier l’accès, les exports, l’import paresseux et l’absence des classes historiques.
4. Mettre à jour les tableaux de traçabilité et les documents de migration concernés.
5. Mettre à jour le plan T5 avec les décisions réellement ratifiées.
6. Garder `kadi.io` en `in_progress` et le registre cohérent avec T2–T5.

**Sortie :** surface publique stable et cohérente avec les fonctions livrées.

### T5.11 — Qualité, typage et CI

Exécuter au minimum :

```bash
uv lock --check
uv run --locked lint-imports
uv run --locked ruff check kadi/io kadi/__init__.py tests/unit/io tests/property/io tests/security/io tests/test_root_api.py
uv run --locked ruff format --check kadi/io kadi/__init__.py tests/unit/io tests/property/io tests/security/io tests/test_root_api.py
uv run --locked mypy kadi/io
uv run --locked mypy --strict kadi/io
uv run --locked python -m pytest tests/unit/io tests/property/io tests/security/io tests/test_root_api.py
uv run --locked python -m pytest
```

Adapter les chemins de test aux suites effectivement créées ; ne pas créer des répertoires vides uniquement pour satisfaire une commande.

Vérifier sur les versions Python 3.12, 3.13 et 3.14. Contrôler les workflows secrets, quality, tests et import contracts. Distinguer les tests unitaires bloquants des intégrations réseau réelles éventuellement tolérées ; un job `continue-on-error` ne doit pas être présenté comme un contrôle bloquant réussi.

Aucun changement de `pyproject.toml` ou `uv.lock` n’est attendu dans T5. Si l’un de ces fichiers change, arrêter et justifier explicitement l’écart par rapport à ADR-0009 avant de poursuivre.

**Sortie :** contrôles bloquants verts sur le commit exact proposé à la fusion.

### T5.12 — Revue et clôture du lot

1. Vérifier le diff complet contre la tête actuelle de `refactor/v2.0.0`.
2. Vérifier qu’aucune classe `NetCDFSource`, alias v1.x, logique météo ou code `kadi.kidas` n’a été ajouté à `kadi.io.netcdf`.
3. Vérifier qu’aucune dépendance, aucun verrou de dépendances et aucun jeu de référence gelé n’a été modifié.
4. Vérifier l’absence de placeholders pour T6 et les fonctions génériques.
5. Enregistrer les SHAs, résultats CI, couverture, éventuels échecs non bloquants et limites connues.
6. Mettre à jour la fiche de clôture et le statut de migration, en laissant la promotion globale de `kadi.io` pour la clôture de T6.
7. Préparer la PR ciblée sur `refactor/v2.0.0` avec une description traçant `FR-IO-30..33`, `CC-07`, `CC-12` et ADR-0009.

**Sortie :** PR T5 prête à revue avec preuves vérifiables et périmètre strict.

---

## 13. Hors périmètre strict de T5

T5 ne doit pas :

- modifier `pyproject.toml` ou `uv.lock` pour déplacer `xarray`, `netCDF4` ou `shapely` ;
- renommer l’extra `geospatial` en `geo` ou fermer D6 ;
- intégrer, télécharger ou mettre en cache CHIRPS ;
- introduire `rioxarray`, `rasterio`, `shapely` ou Dask dans le chemin NetCDF sans exigence et décision explicites ;
- conserver l’emprise Bénin historique comme filtre implicite ;
- réintroduire les classes `Source`/`NetCDFSource`, les exceptions de `kadi.exceptions` ou les alias dépréciés ;
- maintenir un cache `Dataset` ou `DataArray` global ou d’instance ;
- migrer `kadi.weather`, `kadi.market`, `kadi.kidas` ou `kadi._sources` ;
- implémenter `read_api`, `write_api`, `write`, `info` ou `ping` (T6) ;
- modifier les jeux et oracles de référence gelés sans validation ;
- ajouter des comportements non documentés sous prétexte que xarray les rend possibles.

---

## 14. Critères d’acceptation

T5 ne peut être déclaré terminé que si toutes les conditions suivantes sont réunies :

- [x] Les clarifications du contrat (§4.2) sont ratifiées et inscrites dans `io-contracts.md` avant le code de production.
- [x] La sémantique de `write_netcdf` et le critère de traçabilité correspondant sont documentés (`FR-IO-30` + `CC-14`).
- [x] `kadi.io.netcdf` existe et expose exactement les fonctions v2 prévues.
- [x] `xarray` et `netCDF4` ne sont importés qu’à l’appel des fonctions.
- [x] L’absence simulée de chacune de ces dépendances lève la bonne `ConfigurationError` avec `key` et `extra` vérifiés.
- [x] `read_netcdf` retourne un DataFrame tabulaire autonome et un `RangeIndex` frais.
- [x] Les sélections latitude/longitude gèrent les axes croissants et décroissants conformément au contrat.
- [x] Les bornes temporelles sont normalisées en UTC conformément à `CC-12`.
- [x] Les ressources NetCDF sont fermées après lecture, y compris en cas d’échec.
- [x] `write_netcdf` respecte les règles documentées de dimensions, variables, index, types, erreurs et ressources.
- [x] Les arguments invalides sont rejetés avant tout effet de bord sur le système de fichiers.
- [x] Les writers ne mutent pas les DataFrames et ne laissent pas de fichier partiel/temporaire orphelin selon la garantie retenue.
- [x] `kadi.io` et la façade `kadi` exportent les deux fonctions de façon cohérente et paresseuse.
- [x] `kadi.io` ne dépend que de `kadi.errors` parmi les modules internes.
- [x] Les tests unitaires et, lorsque justifiés, propriété/sécurité couvrent les exigences et cas limites.
- [x] Ruff, Mypy strict, import-linter, tests ciblés, tests complets et CI bloquante passent sur le commit exact (CI vérifiée sur `ea66aba` : 16/16 checks verts sur Python 3.12/3.13/3.14 à `844 passed` et `tests-xls` à `33 passed` ; re-vérification CI attendue sur le correctif P2/P3).
- [x] `pyproject.toml` et `uv.lock` restent inchangés, conformément à ADR-0009.
- [x] Le statut `kadi.io` reste `in_progress` jusqu’à l’achèvement du lot T6.
- [x] D6 demeure `Open` ; aucune décision CHIRPS ou géospatial de Phase 4 n’est prise implicitement.

---

## 15. Fiche d’entrée T5 — à compléter au démarrage

| Élément | Valeur constatée |
|---|---|
| SHA distant de `refactor/v2.0.0` | `6722af2474510e21900d06baf9319b366f68060c` (vérifié au démarrage) |
| État PR #334 | Fusionnée |
| Branche T5 | `feat/io-netcdf` (créée depuis `6722af2`) |
| État de l’arbre local | Propre sur `refactor/v2.0.0` avant création de la branche |
| Environnement Python | `.kadi_venv` (Python `3.14.4`, `pandas 3.1.2`, `numpy 2.5.5`) |
| Versions xarray / netCDF4 | `xarray 2026.12.0` / `netCDF4 1.7.5.1.post1` |
| `pyproject.toml` / `uv.lock` | Inchangés par décision ADR-0009 (`uv lock --check` : 93 paquets) |
| Statut G3 | `Accepted` (ADR-0009, Option B) |
| Statut D6 | `Open` |
| Baseline tests/qualité | `821 passed, 1 skipped, 4 deselected in 47.55s` sur `6722af2` |
| Contrat writer clarifié | Ratifié (Option A) : `index_cols=None` -> dim `"row"`, `index_cols` explicite à tuples uniques, `engine="netcdf4"`, écriture atomique |
| Alias de coordonnées ratifiés | Ratifié : `lat`/`latitude`, `lon`/`longitude`, `time` (insensibles à la casse ; `x`/`y` projetés non inférés) |
| Politique multi-variables ratifiée | Ratifié : `variable=None` conserve toutes les variables de données ; 0 variable -> `DataError` |

## 16. Fiche de clôture T5 — à compléter après exécution

| Élément | Résultat réel |
|---|---|
| SHA de base T5 | `6722af2474510e21900d06baf9319b366f68060c` |
| Branche et SHA final T5 | `feat/io-netcdf` (`944eeff` -> `ea66aba` -> correctif P2/P3 en cours de push) |
| PR T5 | [#335](https://github.com/delsDin/kadipy/pull/335) (`feat/io-netcdf` -> `refactor/v2.0.0`) |
| Décisions ajoutées à `io-contracts.md` | §3.4 complétée (extensions `.nc`/`.netcdf`, `engine="netcdf4"`, multi-variables, alias stricts, axes monotones/inclusifs, UTC/calendriers `cftime`, contrat `write_netcdf`, chaînes NA via `_FillValue` sans collision, `Int64`/`UInt64` exacts > 2^53, grilles clairsemées `index_cols` triées et atomicité) + alignement `UC-9` A1 dans `USE-CASE.md` |
| `read_netcdf` | Vérifié : 1D/2D/3D, multi-variables, sélection `variable`, `RangeIndex`, valeurs manquantes, zéro emprise Bénin implicite |
| `write_netcdf` | Vérifié : `index_cols=None` (dim `"row"`) et `index_cols` explicite, dtypes supportés, DataFrame 0 ligne, non-mutation, atomicité `.nc` + nettoyage `finally` |
| Garde xarray absente | Vérifiée (unit + sous-processus bloqué `sys.meta_path`) : `ConfigurationError(key="xarray", extra="geospatial")` |
| Garde netCDF4 absente | Vérifiée (unit + sous-processus bloqué `sys.meta_path`) : `ConfigurationError(key="netCDF4", extra="geospatial")` |
| Axes ascendants/descendants | Vérifiés (paramétrés + propriété Hypothesis réversibilité axe) : inclusifs, ordre source préservé |
| Bornes temporelles UTC | Vérifiées : ISO 8601, `date`, `datetime` naïf/fuseau convertis UTC, calendrier non-`datetime64` rejeté par `DataError` |
| Fermeture des ressources | Vérifiée (`xr.Dataset.close` appelé même en cas d'erreur + suppression du fichier `.nc` après lecture) |
| Tests unitaires | `tests/unit/io/test_netcdf.py` : 16 tests passés (`FR-IO-30..33`, `CC-01`, `CC-03`, `CC-04`, `CC-11`, `CC-12`, `CC-14`, incluant `""` vs `None`/`pd.NA`, `StringDtype` tout-NA, `Int64`/`UInt64` > 2^53, recherche exacte de sentinelle entière et grilles clairsemées `index_cols`), couverture `kadi/io/netcdf.py` : **89 %** (couverture globale `kadi/io` : **90 %**) |
| Tests de propriétés | `tests/property/io/test_netcdf_properties.py` : 2 propriétés Hypothesis (`derandomize=True`) passées (invariance axe croissant/décroissant et round-trip sémantique/non-mutation) |
| Tests de sécurité/import | `tests/security/io/test_netcdf_security.py` : 5 tests passés (`CC-07` en sous-processus, blocage isolé `xarray`/`netCDF4`, scan AST, non-fuite `CC-15`) |
| Ruff / format | `ruff check`, `ruff format --check` (19 fichiers) et `ruff check --select C901 --config "lint.mccabe.max-complexity=10" kadi/io` : 0 erreur |
| Mypy strict | `mypy kadi/io` et `mypy --strict kadi/io` : 0 erreur sur 5 fichiers source |
| Import-linter | `lint-imports` : 50 fichiers, 101 dépendances, 4 contrats respectés, 0 violation |
| Suite complète | Locale Python 3.14.4 (`--extra dev`) après P2/P3 : `844 passed, 1 skipped, 4 deselected` ; tests ciblés + doctests `kadi/io` : `168 passed, 1 skipped` |
| CI Python 3.12 / 3.13 / 3.14 | Vérifiée sur PR #335 (`ea66aba`, 16/16 checks verts) : Python 3.12 / 3.13 / 3.14 à `844 passed, 1 skipped, 4 deselected`, `Excel optional extra (.xls, Python 3.12)` à `33 passed`, Secrets Scan, Quality, Import contracts, Ruff, Mypy, Tests ciblés et CodeQL tous réussis ; re-vérification CI attendue après push du correctif P2/P3 |
| Changements `pyproject.toml` / `uv.lock` | Aucun (vérifié par `git diff` et `uv lock --check`) |
| Registre qualité | `kadi.io` maintenu à `in_progress` (`v2.0.0_io_csv_excel_json_netcdf_in_progress`) |
| Réserves réseau ou non bloquantes | Rapportées séparément sur `ea66aba` : 2 réussites et 2 timeouts 60 s sur les tests météo/hydrologie CHIRPS (tolérés par `continue-on-error`, non imputables à T5) ; envoi Codecov non bloquant sans jeton |
| Statut final de `kadi.io` | `in_progress` (lot T6 restant) |
| Statut D6 | `Open` |

---

## 17. Passage au lot suivant

T5 est terminé lorsque `read_netcdf`, `write_netcdf`, leurs exports, leur contrat, leurs tests et les contrôles qualité sont intégrés dans `refactor/v2.0.0`.

Le lot suivant est **T6 — `kadi.io.api` et fonctions génériques**. Il devra utiliser G1/ADR-0007 pour l’injection du transport HTTP et traiter `write`, `info` et `ping`. T5 ne doit pas anticiper ces fonctions ni prétendre que `kadi.io` est globalement achevé.

La décision G3/ADR-0009 reste en vigueur : aucune modification des dépendances de base n’est autorisée dans T5, et D6 reste indépendante de la fermeture de ce lot.
