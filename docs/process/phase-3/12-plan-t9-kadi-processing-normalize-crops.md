# T9 - Plan d'implémentation de `kadi.processing.normalize` et du référentiel `crops`

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 |
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| Phase | Phase 3 - I/O et préparation des données |
| Lot | T9 - Normalisation et référentiels de cultures |
| Statut du document | Fusionné dans `refactor/v2.0.0` (PR #340, commit `f30bbcd` ; périmètre générique `normalize.py`) |
| Environnement de développement | `.kadi_venv` |
| Prérequis | T7 `kadi.processing.clean` et T8 `kadi.processing.validate` intégrés |
| Référence T8 | PR #339 fusionnée le 2026-12-26 ; merge commit `98d94f8db028e78f78e7c8a76244e90015d9f673` |
| Module principal | `kadi/processing/normalize.py` |
| Module de données cible | `kadi/processing/crops.py`, uniquement si un contenu réel et approuvé est disponible |
| Plan parent | `docs/process/phase-3/01-plan-implementation-io-processing.md` |
| Contrat public | `docs/specifications/contracts/processing-contracts.md` § 3.3 |
| Contrat DataFrame | `docs/specifications/contracts/dataframe-contracts.md` §§ 2.1, 2.3, 2.6 et 2.7 |
| Contrat unités et références | `docs/specifications/contracts/units-and-currencies.md` §§ 1 à 4 |
| Exigences principales | `FR-DA-30` à `FR-DA-36`, `CC-02`, `CC-03`, `CC-07`, `CC-11`, `CC-13`, `CC-15` |
| Décisions structurantes | `ADR-0003`, `ADR-0004`, `ADR-0006`, `ADR-0009` |
| Portes de gouvernance | `G4` / `DE-3` pour les tables de référence ; `QU-5` pour leur maintenance |

> **Règle de pilotage :** le périmètre générique de T9 (`kadi/processing/normalize.py`) a été implémenté sur la branche dédiée `feat/processing-normalize` (PR #340, base `98d94f8`) et validé en CI sur le commit `99cd5d3`. Le module `kadi/processing/crops.py` reste différé tant que `G4` / `DE-3` et `QU-5` sont ouverts. Ne pas modifier la branche cible `refactor/v2.0.0` directement.

---

## 1. Objectif

Livrer la couche de normalisation tabulaire de KadiPy 2.0.0 dans `kadi.processing.normalize`, en complément des sous-modules `clean` et `validate`.

Le lot doit fournir des fonctions pures et non mutantes pour :

- normaliser les noms de colonnes en ASCII `snake_case` ;
- convertir des masses entre les unités contractuelles, en prenant le kilogramme comme base exacte ;
- convertir des montants entre XOF, EUR et USD à partir d'un taux fourni explicitement par l'appelant ;
- convertir des noms de cultures en codes de référence à partir d'un mapping explicite ;
- normaliser des noms de marchés et leurs coordonnées à partir d'un référentiel explicite ;
- construire des géométries ponctuelles WGS84 lorsque l'extra requis est disponible.

Le lot doit également préserver la place architecturale du futur référentiel `kadi.processing.crops`, sans intégrer de données agricoles non sourcées ou dont la redistribution n'est pas autorisée.

**Principe directeur :** la normalisation transforme les données déjà présentes en mémoire. Elle ne recherche aucune information, ne consulte aucun taux de change, n'invente aucune correspondance, ne lit aucun fichier et n'appelle aucun service réseau.

## 2. État d'entrée et périmètre

### 2.1 État d'entrée vérifié

- T7 `kadi.processing.clean` est intégré dans `refactor/v2.0.0`.
- T8 `kadi.processing.validate` est intégré par la PR #339 ; le merge commit relevé est `98d94f8db028e78f78e7c8a76244e90015d9f673`.
- Le package `kadi.processing` expose actuellement les symboles livrés par `clean` et `validate`. Les symboles T9 ne doivent être exportés qu'après implémentation et validation.
- `kadi/processing/normalize.py` et `kadi/processing/crops.py` ne figurent pas encore dans l'inventaire du package à la référence examinée.
- Le contrat `processing-contracts.md` contient déjà les signatures cibles de T9.
- `units-and-currencies.md` accepte les facteurs d'unités standard et la conversion monétaire à taux explicite, mais maintient les référentiels de cultures et de marchés derrière G4 / DE-3.
- `ADR-0009` impose le chargement paresseux de Shapely dans `add_geometry`, sans modification des dépendances `pyproject.toml` ou de `uv.lock` en Phase 3.

Avant tout travail, confirmer ces éléments sur la tête réelle de la branche cible. Si un commit ultérieur a déjà introduit un fichier ou modifié un contrat, réconcilier le plan avec cet état au lieu de remplacer le travail existant.

### 2.2 Inclus dans T9

- Création de `kadi/processing/normalize.py`.
- Implémentation des six fonctions publiques définies en § 4.
- Validation stricte des DataFrames, colonnes, types, unités, devises, taux et références.
- Copie des DataFrames et préservation de leur index, de l'ordre des lignes et des colonnes non ciblées.
- Application des conversions aux valeurs non manquantes sans coercition implicite de chaînes ou de booléens.
- Gestion explicite des valeurs manquantes selon `dataframe-contracts.md` § 2.4.
- Import paresseux de Shapely pour `add_geometry` conformément à ADR-0009.
- Implémentation du comportement générique de `to_crop_code` et `to_market` lorsque le consommateur fournit respectivement `mapping` ou `reference`.
- Comportement explicite et documenté lorsque les référentiels intégrés ne sont pas disponibles.
- Tests unitaires, tests de propriétés, tests de sécurité et tests d'intégration hors ligne utiles à UC-1.
- Exports des symboles effectivement livrés depuis `kadi.processing`.
- Mise à jour de la traçabilité exigences/tests, du registre de migration et de la documentation.

### 2.3 Inclus sous condition de G4 / DE-3

Le fichier `kadi/processing/crops.py` peut contenir le référentiel intégré uniquement après approbation des sources, de la licence et du processus de maintenance.

Si G4 / DE-3 reste ouvert au démarrage ou à la clôture de T9 :

- ne pas embarquer de table d'alias de cultures vers des codes FAO ;
- ne pas embarquer de table de marchés, d'alias ou de coordonnées ;
- ne pas embarquer de poids de contenants locaux dépendant de la culture ;
- ne pas créer un fichier `crops.py` vide ou un faux référentiel provisoire ;
- conserver les fonctions génériques fondées sur les mappings explicites fournis par l'appelant ;
- faire lever `ConfigurationError` lorsqu'un appel requiert un référentiel intégré absent ;
- consigner la partie données comme différée par G4 / DE-3 et ne pas prétendre que le dataset est livré.

La fermeture du périmètre générique de T9 ne vaut donc pas approbation automatique des tables de données. La livraison des tables intégrées reste soumise aux conditions du § 7.

### 2.4 Exclus

- L'exécution déclarative des étapes et la gestion du cache : T10 `kadi.processing.pipeline` / ADR-0008.
- Les fonctions de nettoyage et de validation déjà livrées par T7 et T8.
- La lecture ou l'écriture de fichiers, de bases de données ou d'API : responsabilité de `kadi.io`.
- Les appels à Frankfurter ou à toute autre API de change.
- Les taux de change codés en dur, y compris les approximations historiques v1.2.2.
- Les mesures locales non vérifiées (`tiya`, `boisseau`, `tine`, `caisse`) et les poids de sacs non documentés par produit.
- La migration de `kadi.market`, `kadi.weather`, `kadi.kidas` ou de leurs consommateurs historiques.
- La suppression de `kadi.kidas`, de `tests/test_kidas/`, de `kadi/_sources/` ou des tables legacy avant la migration de leurs consommateurs.
- Les alias, shims, classes `Normalizer`, `DeprecationWarning` ou garanties de compatibilité v1.x.
- Les réexports des symboles T9 à la racine `kadi`.

## 3. Références normatives et décisions applicables

### 3.1 Documents à respecter

1. `docs/process/phase-3/01-plan-implementation-io-processing.md` - séquence et périmètre global de la Phase 3.
2. `docs/process/phase-3/03-plan-t1-contrats-publics-et-decisions-architecture.md` - contrats et décisions de gouvernance T1.
3. `docs/process/phase-3/10-plan-t7-kadi-processing-clean.md` - conventions de reconstruction, de tests et d'exports.
4. `docs/process/phase-3/11-plan-t8-kadi-processing-validate.md` - conventions de validation, qualité et clôture du module.
5. `docs/specifications/EXIGENCE.md` - `FR-DA-30` à `FR-DA-36` et contrats communs.
6. `docs/specifications/REACTORISATION.md` - architecture cible de `kadi.processing`.
7. `docs/specifications/USE-CASE.md` - UC-1, UC-7 et UC-10.
8. `docs/specifications/contracts/processing-contracts.md` - signatures et comportements de § 3.3.
9. `docs/specifications/contracts/dataframe-contracts.md` - noms de colonnes, index, types, valeurs manquantes, précision et géométrie.
10. `docs/specifications/contracts/units-and-currencies.md` - facteurs exacts, devises et règles G4 / DE-3.
11. `docs/specifications/CORE-CONTRACTS.md` - taxonomie et construction des exceptions.
12. `docs/adr/ADR-0003-data-module-name.md` - périmètre de `kadi.processing`.
13. `docs/adr/ADR-0004-v1-api-compatibility-policy.md` - absence de compatibilité v1.x garantie.
14. `docs/adr/ADR-0006-english-code-and-technical-docs.md` - langue du code et de la documentation technique.
15. `docs/adr/ADR-0009-netcdf-and-optional-extras-phase3.md` - import paresseux de Shapely et absence de changement prématuré des extras.
16. `docs/audit/specifications/decision-register.md` - état de DE-3 et QU-5.
17. `docs/audit/quality/module-migration-registry.json` et `module-migration-status.md` - périmètre et statut de qualité.
18. `kadi/kidas/normalizer.py` et `kadi/market/_normalization.py` - matériaux de caractérisation uniquement, jamais source normative pour les données ou les signatures v2.

### 3.2 Décisions déjà acceptées

- **ADR-0003 :** `kadi.processing` réalise des transformations en mémoire. Il regroupe `clean`, `validate`, `normalize`, `crops` et `pipeline`.
- **ADR-0004 :** aucune compatibilité générale avec les anciennes classes, méthodes, paramètres ou alias `kadi.kidas` n'est exigée.
- **ADR-0006 :** noms d'API, identifiants, code, commentaires, docstrings, messages et documentation technique sont en anglais. Les plans internes restent en français.
- **ADR-0009 :** `shapely.geometry.Point` est importé uniquement à l'appel de `add_geometry`. L'absence simulée de Shapely doit produire une `ConfigurationError` indiquant `key="shapely"` et `extra="geospatial"`. Ne pas modifier les dépendances de base, les extras ou `uv.lock` dans T9.
- **G4 Option A :** les unités de masse standard et la conversion monétaire à taux explicite sont prêtes à être implémentées. Les tables intégrées de cultures et de marchés restent bloquées tant que les données, leur licence et leur provenance ne sont pas approuvées.
- **ADR-0008 :** le cache et le pipeline appartiennent à T10. T9 ne crée aucun cache.

### 3.3 Frontière d'import

Le sous-module `kadi.processing.normalize` n'a besoin que des exceptions de `kadi.errors` et des bibliothèques nécessaires aux calculs en mémoire.

Imports internes autorisés par la frontière de `kadi.processing` :

```text
kadi.errors
kadi.io (API publique, uniquement si un besoin contractuel réel apparaît)
```

Pour T9, `normalize.py` n'a pas besoin d'importer `kadi.io`.

Imports internes interdits, notamment :

- `kadi.kidas`, `kadi._legacy`, `kadi._sources`, `kadi._utils` ;
- `kadi.cache`, `kadi.config`, `kadi._http`, `kadi._types` ;
- `kadi.market`, `kadi.weather` ;
- tout ancien normaliseur ou dictionnaire de référence du code legacy.

Ne pas ajouter de dépendance tierce. NumPy et pandas sont déjà présents dans les dépendances du projet. Shapely est déjà déclaré dans les dépendances de base, mais son import d'exécution doit rester paresseux en conformité avec ADR-0009.

## 4. API publique à implémenter

Les signatures ci-dessous sont celles de `processing-contracts.md` § 3.3. Elles ne doivent pas être changées sans demande de changement approuvée.

```python
from collections.abc import Mapping
from typing import Literal

import pandas as pd


def snake_case_columns(df: pd.DataFrame) -> pd.DataFrame: ...


def convert_units(
    df: pd.DataFrame,
    *,
    column: str,
    from_unit: str,
    to_unit: str = "kg",
    output_column: str | None = None,
) -> pd.DataFrame: ...


def convert_currency(
    df: pd.DataFrame,
    *,
    column: str,
    from_currency: Literal["XOF", "EUR", "USD"],
    to_currency: Literal["XOF", "EUR", "USD"],
    rate: float,
    output_column: str | None = None,
) -> pd.DataFrame: ...


def to_crop_code(
    df: pd.DataFrame,
    *,
    column: str,
    output_column: str | None = None,
    mapping: Mapping[str, str] | None = None,
) -> pd.DataFrame: ...


def to_market(
    df: pd.DataFrame,
    *,
    column: str,
    output_column: str | None = None,
    reference: Mapping[str, Mapping[str, object]] | None = None,
) -> pd.DataFrame: ...


def add_geometry(
    df: pd.DataFrame,
    *,
    lat_col: str,
    lon_col: str,
    geometry_col: str = "geometry",
) -> pd.DataFrame: ...
```

### 4.1 Règles communes de transformation

Toutes les fonctions doivent :

- vérifier que `df` est un `pandas.DataFrame` et lever `ValidationError(argument="df")` sinon ;
- rejeter les colonnes dupliquées lorsqu'elles rendent la sélection ciblée ambiguë ;
- vérifier que chaque colonne demandée existe et que son nom est conforme au type d'argument attendu ;
- ne jamais modifier le DataFrame reçu ;
- préserver l'index exact, l'ordre des lignes et les colonnes non ciblées ;
- ne jamais trier, filtrer ou réindexer implicitement les observations ;
- préserver les valeurs manquantes conformément à `dataframe-contracts.md` § 2.4 ;
- ne pas convertir silencieusement les chaînes numériques, booléens ou objets non numériques ;
- éviter les mutations imbriquées : les fonctions ajoutent ou remplacent des colonnes, sans modifier les objets contenus dans les autres colonnes ;
- utiliser des messages d'erreur déterministes en anglais, sans inclure les valeurs brutes des cellules ;
- rester déterministes et sans accès fichier, réseau, environnement ou cache.

Les règles de copie profonde des objets contenus dans les cellules doivent être testées explicitement. Même si l'opération ne modifie pas ces objets, le résultat ne doit pas introduire d'alias mutable évitable lorsqu'une nouvelle colonne ou une nouvelle structure de sortie est construite.

### 4.2 `snake_case_columns` (`FR-DA-30`)

Comportement contractuel de `dataframe-contracts.md` § 2.1 :

1. Normaliser les noms Unicode par décomposition NFKD.
2. Convertir en ASCII en supprimant les caractères combinatoires et les caractères non représentables.
3. Remplacer toute suite de caractères non alphanumériques par un underscore.
4. Supprimer les underscores en début et fin, réduire les séparateurs répétés et appliquer les minuscules.
5. Rejeter un nom résultant vide.
6. Détecter les collisions après normalisation et lever `ValidationError(argument="df")` (exemple : `Prix` et `prix` deviennent tous deux `prix`).
7. Rejeter les labels de colonnes dupliqués en entrée.

Ne pas utiliser de normalisation linguistique ou de traduction des noms. La fonction transforme uniquement les conventions de nommage.

**Point à figer avant implémentation :** déterminer le comportement contractuel des labels de colonnes qui ne sont pas des chaînes (`int`, tuple, autres objets). La conversion automatique par `str()` ne doit pas être introduite implicitement. Proposition par défaut : les rejeter avec `ValidationError(argument="df")` et documenter ce choix.

### 4.3 `convert_units` (`FR-DA-31`, `FR-DA-32`)

La conversion s'effectue en passant par le facteur exact vers le kilogramme :

\[
value_{to} = value_{from} \times \frac{factor_{kg}(from\_unit)}{factor_{kg}(to\_unit)}
\]

Table contractuelle :

| Clé canonique | Alias acceptés après `strip()` et `lower()` | Facteur exact vers kg |
|---|---|---:|
| `kg` | `kilogram`, `kilograms`, `kilogramme`, `kilogrammes` | 1.0 |
| `g` | `gram`, `grams`, `gramme`, `grammes` | 0.001 |
| `t` | `tonne`, `tonnes`, `metric_ton`, `metric_tons`, `mt` | 1000.0 |
| `quintal` | `q`, `quintaux` | 100.0 |
| `lb` | `pound`, `pounds`, `livre`, `livres` | 0.45359237 |
| `sac_50kg` | `bag_50kg`, `sac50`, `sac_50` | 50.0 |
| `sac_80kg` | `bag_80kg`, `sac80`, `sac_80` | 80.0 |
| `sac_100kg` | `bag_100kg`, `sac100`, `sac_100` | 100.0 |

Règles :

- Les unités sont normalisées par suppression des espaces périphériques et passage en minuscules.
- Les alias sont convertis vers une clé canonique avant le calcul.
- Une unité absente de la table lève `ValidationError(argument="from_unit" ou "to_unit")` et le message énumère les unités canoniques acceptées.
- `column` doit désigner une colonne numérique de type logique entier ou flottant ; rejeter booléens et complexes.
- Les valeurs manquantes restent manquantes.
- L'appel calcule la conversion entre deux unités quelconques de la table, pas uniquement vers kg ; `to_unit` vaut `"kg"` par défaut.
- Si `output_column is None`, les valeurs converties remplacent la colonne source dans la copie retournée.
- Aucun facteur local non vérifié (`tiya`, `boisseau`, `tine`, `caisse`, `sac` générique) ne doit être ajouté.
- Aucun arrondi métier ne doit être ajouté sans modification explicite du contrat. Respecter la précision numérique de `dataframe-contracts.md` § 2.6.

**Point à figer avant implémentation :** documenter la règle lorsqu'un `output_column` explicite existe déjà et qu'il est différent de `column`. Proposition : rejeter l'écrasement accidentel avec `ValidationError(argument="output_column")`, sauf si la règle contractuelle approuvée autorise explicitement ce remplacement.

### 4.4 `convert_currency` (`FR-DA-33`)

Devises acceptées : `XOF`, `EUR`, `USD`.

Règles :

- `from_currency` et `to_currency` doivent appartenir strictement à cet ensemble ; rejeter les autres codes.
- `rate` est obligatoire, fini et strictement positif ; rejeter `None`, `NaN`, `+/-inf`, zéro, les valeurs négatives et les booléens.
- Le taux exprime toujours `1 from_currency = rate to_currency`.
- Calcul : `value_to = value_from * rate`.
- Lorsque la devise source et la devise cible sont identiques, imposer `rate == 1.0`.
- `column` doit être numérique, sans coercition silencieuse.
- Les valeurs manquantes restent manquantes.
- Si `output_column is None`, remplacer la colonne source dans la copie retournée.
- Aucun taux par défaut, aucun taux historique codé en dur, aucun appel réseau, aucune dépendance à `kadi.market.fx`.
- Ne pas réintroduire les taux approximatifs v1.2.2 (`USD=600`, `GBP=750`) ni coder la parité XOF/EUR dans `kadi.processing`.

Le comportement d'une collision avec un `output_column` déjà existant doit suivre la décision commune du § 4.3.

### 4.5 `to_crop_code` (`FR-DA-34`) et `kadi.processing.crops`

La fonction accepte un mapping explicite fourni par l'appelant :

```python
mapping: Mapping[str, str] | None
```

Règles lorsque `mapping` est fourni :

- valider que les clés et les codes sont des chaînes non vides ;
- normaliser les clés de manière déterministe avant la recherche, selon une règle à inscrire dans le contrat ;
- appliquer exactement la même normalisation aux valeurs de la colonne ciblée ;
- ne pas faire de fuzzy matching, de traduction ou de correction approximative ;
- conserver les valeurs manquantes ;
- lever `ValidationError` pour tout nom de culture non manquant absent du mapping ;
- détecter et refuser les collisions entre clés après normalisation ;
- ne jamais modifier le mapping de l'appelant.

**Décision de normalisation à confirmer avant code :** reprendre un normaliseur de chaînes limité et déterministe (suppression des espaces périphériques, `casefold`, décomposition Unicode et suppression des signes diacritiques). Toute normalisation supplémentaire des tirets, apostrophes ou séparateurs doit être écrite et testée dans le contrat. Ne pas reprendre automatiquement toutes les heuristiques de `kadi.kidas.normalizer`.

Règles lorsque `mapping is None` :

- tant que G4 / DE-3 n'est pas approuvé, lever `ConfigurationError` indiquant que le référentiel intégré de cultures n'est pas disponible ;
- ne pas utiliser `_CULTURE_ALIASES`, `CROP_NAME_MAPPING` ni une copie de ces dictionnaires legacy ;
- ne pas retourner la valeur d'origine en guise de succès.

**`crops.py` et données intégrées :**

- Le module est réservé aux données de cultures approuvées et à leurs métadonnées de provenance.
- Ne pas créer de squelette vide ou de constante de mapping vide présentée comme dataset.
- Après approbation G4 / DE-3, le contenu doit être déterministe, versionné, immuable à l'exécution et couvert par une fiche de provenance complète.
- Les codes doivent être reliés à une nomenclature de référence explicitement choisie. La décision FAO, INSAE ou table mixte ne doit pas être devinée par l'implémenteur.

### 4.6 `to_market` (`FR-DA-35`)

La fonction accepte un référentiel explicite :

```python
reference: Mapping[str, Mapping[str, object]] | None
```

Règles lorsque `reference` est fourni :

- normaliser les clés et les valeurs d'entrée selon la même règle de nommage contractuelle, sans fuzzy matching ;
- retrouver le nom canonique et les coordonnées du marché à partir de l'enregistrement de référence ;
- pour un marché inconnu, conserver la ligne, produire une valeur manquante dans les champs de sortie et émettre un message `WARNING` via le logger `kadi` ;
- conserver les valeurs manquantes d'entrée sans produire un avertissement par cellule manquante ;
- vérifier les champs obligatoires de chaque enregistrement, les types et les coordonnées avant d'appliquer le référentiel ;
- ne pas modifier le référentiel fourni par l'appelant.

Règles lorsque `reference is None` :

- tant que G4 / DE-3 reste ouvert, lever `ConfigurationError` indiquant que le référentiel intégré de marchés n'est pas disponible ;
- ne pas reprendre `_MARCHE_COORDS`, `MARKET_NAME_MAPPING` ou des coordonnées héritées du code v1.2.2.

**Clarification contractuelle obligatoire avant implémentation :** la signature fixe `output_column` pour la colonne du nom normalisé, mais FR-DA-35 implique également des coordonnées. Le contrat doit préciser :

1. le schéma exact d'un enregistrement `reference` (nom canonique, latitude, longitude et éventuels champs complémentaires) ;
2. les noms exacts des colonnes de coordonnées de sortie ;
3. le comportement lorsque ces colonnes existent déjà ;
4. les bornes et le type des coordonnées ;
5. la représentation des valeurs inconnues (`None`, `NaN` ou `pd.NA`) pour chaque colonne.

Les noms `market_lat` et `market_lon` présents dans l'ancien normaliseur sont un indice de caractérisation, pas une décision v2.0.0. Ne pas les imposer sans validation du contrat.

### 4.7 `add_geometry` (`FR-DA-36`, `ADR-0009`)

Règles contractuelles :

- exiger deux colonnes distinctes `lat_col` et `lon_col` existant dans le DataFrame ;
- vérifier les types numériques non booléens et les valeurs de coordonnées selon le contrat WGS84 ;
- utiliser l'ordre géospatial correct `Point(lon, lat)`, soit `x=longitude`, `y=latitude`, CRS `EPSG:4326` ;
- pour toute ligne avec une coordonnée manquante, placer `None` dans `geometry_col` ;
- créer ou remplacer `geometry_col` dans la copie retournée, selon la règle de collision à ratifier ;
- importer `shapely.geometry.Point` uniquement à l'intérieur de la fonction ;
- si Shapely est indisponible, lever `ConfigurationError(key="shapely", extra="geospatial")` avec la cause d'import conservée ;
- ne pas modifier `pyproject.toml` ou `uv.lock`.

**Point à figer avant implémentation :** le traitement contractuel des coordonnées infinies, hors plage WGS84 et des colonnes dont le dtype est `object` doit être explicite. Proposition : accepter uniquement des colonnes numériques réelles ; les coordonnées non manquantes non finies ou hors limites lèvent `ValidationError`, tandis qu'une paire incomplète produit `None`.

## 5. Organisation du code et des tests

### 5.1 Structure de production

```text
kadi/
└── processing/
    ├── __init__.py
    ├── clean.py
    ├── validate.py
    ├── normalize.py
    ├── crops.py        # uniquement si données approuvées et contenu réel
    └── pipeline.py     # T10
```

Règles :

- `normalize.py` contient les transformations et helpers privés nécessaires.
- `crops.py` ne doit pas devenir un second normaliseur générique ni contenir des tables non sourcées.
- Les fonctions publiques restent indépendantes ; ne pas créer une classe d'état `Normalizer`.
- Les constantes d'unités sont regroupées de manière privée et typée dans le module de normalisation, sauf si une décision explicite approuve un module partagé distinct.
- Ne pas dupliquer les mappings de cultures ou de marchés dans `normalize.py`, `crops.py` et `kadi.market`.
- Les symboles T9 sont exportés de `kadi.processing.__init__` uniquement une fois leur implémentation disponible et validée.

### 5.2 Organisation des tests

Respecter la convention du dépôt : catégorie de test, puis module.

```text
tests/
├── unit/
│   └── processing/
│       └── test_normalize.py
├── property/
│   └── processing/
│       └── test_normalize_properties.py
├── security/
│   └── processing/
│       └── test_normalize_security.py
└── integration/
    └── processing/
        └── test_normalize_uc1.py
```

Ne pas créer de répertoires vides. Si le test d'intégration UC-1 n'est pas prêt à être exécuté dans T9, documenter le report plutôt que créer un fichier vide.

### 5.3 Tests unitaires obligatoires

**`snake_case_columns`**

- accents, caractères Unicode, espaces, ponctuation, tirets, parenthèses et underscores répétés ;
- noms déjà normalisés ;
- noms produisant une chaîne vide ;
- collision après normalisation (`Prix` / `prix`, `Prix (€)` / `prix`) ;
- colonnes dupliquées en entrée ;
- labels non textuels selon le choix contractuel ;
- index et ordre des lignes préservés ;
- absence de mutation de l'entrée.

**`convert_units`**

- chaque clé canonique et chaque alias de la table ;
- conversions source vers kg et entre unités non kg ;
- facteurs exacts, dont `lb = 0.45359237` ;
- espaces et casse sur les clés d'unité ;
- unités inconnues en source et en cible, avec liste des unités acceptées ;
- colonne absente, colonne texte, booléenne ou complexe ;
- types entiers et flottants, y compris dtypes pandas nullable ;
- valeurs manquantes conservées ;
- output column par défaut et destination explicite ;
- collision de nom de sortie ;
- index, ordre, colonnes non ciblées et non-mutation.

**`convert_currency`**

- les devises XOF, EUR et USD dans chaque sens avec un taux injecté ;
- direction du taux (`1 from_currency = rate to_currency`) ;
- même devise avec `rate=1.0` et rejet d'un autre taux ;
- taux manquant, booléen, nul, négatif, `NaN`, `+inf` et `-inf` ;
- codes de devise invalides et casse incorrecte ;
- colonne absente, non numérique ou booléenne ;
- valeurs manquantes préservées ;
- absence d'appel réseau et de taux codé en dur ;
- output column, index et non-mutation.

**`to_crop_code`**

- mapping explicite valide ;
- correspondances accentuées/non accentuées et variations de casse conformément à la règle adoptée ;
- mapping vide ;
- clé dupliquée après normalisation ;
- code vide ou non textuel ;
- culture inconnue : `ValidationError` ;
- valeur manquante : conservée ;
- mapping absent sous G4 ouvert : `ConfigurationError` ;
- aucune dépendance aux dictionnaires historiques.

**`to_market`**

- référentiel explicite et marché connu ;
- marché inconnu : colonnes de sortie manquantes + un avertissement déterministe ;
- valeur d'entrée manquante : pas d'avertissement ;
- référence vide, champs manquants, types invalides, coordonnées invalides ;
- collisions de clés après normalisation ;
- référentiel absent sous G4 ouvert : `ConfigurationError` ;
- colonnes de sortie et collisions selon le contrat ratifié ;
- index, ordre et non-mutation.

**`add_geometry`**

- point connu et ordre `(lon, lat)` vérifié ;
- lignes avec latitude ou longitude manquante ;
- bornes WGS84, coordonnées infinies et valeurs hors limites ;
- colonnes absentes ou identiques ;
- colonne géométrique existante ;
- absence simulée de Shapely : `ConfigurationError` avec `key="shapely"` et `extra="geospatial"` ;
- absence d'import Shapely au simple import de `kadi.processing` et `kadi.processing.normalize` ;
- absence de mutation du DataFrame source.

### 5.4 Tests de propriétés Hypothesis

Prévoir des propriétés indépendantes des données de référence :

1. **Non-mutation :** toute fonction appelée sur un DataFrame généré conserve le DataFrame source.
2. **Index et ordre :** toute transformation conserve exactement l'index et l'ordre des observations.
3. **Snake case :** les noms produits sont non vides, ASCII, minuscules et composés de segments séparés par un seul underscore ; les collisions sont rejetées.
4. **Conversion de masse :** convertir `x -> y -> x` retrouve la valeur initiale dans une tolérance flottante justifiée ; la conversion vers la même unité est l'identité.
5. **Conversion monétaire :** un taux positif et son inverse (calculé explicitement par l'appelant) produisent un aller-retour dans la tolérance numérique ; le code ne calcule aucun taux lui-même.
6. **Missingness :** les valeurs manquantes restent manquantes pour les fonctions de conversion.
7. **Mapping :** une valeur présente dans le mapping explicite donne toujours le code associé ; une valeur non présente ne devient jamais une correspondance approximative.
8. **Géométrie :** les coordonnées créées respectent `x=lon`, `y=lat`.

Éviter les propriétés qui valident seulement l'absence d'exception ; chaque propriété doit affirmer un invariant observable.

### 5.5 Tests de sécurité

- import de `kadi.processing.normalize` sans accès disque, réseau ou environnement ;
- absence d'import eager de Shapely ;
- absence d'import de `kadi.kidas`, `kadi.market`, `kadi.weather`, `kadi._sources` et `kadi._legacy` ;
- absence de mutation des DataFrames et mappings fournis ;
- aucun message ou log contenant les valeurs brutes des cellules ;
- aucun `eval`, `exec`, pickle, appel réseau ou lecture de fichier ;
- imports bloqués pour Shapely afin de tester le chemin `ConfigurationError` ;
- absence de secrets ou de données sensibles dans les messages d'erreur.

### 5.6 Test d'intégration UC-1

Quand les contrats de `to_crop_code` et `to_market` sont ratifiés, ajouter un scénario hors ligne qui compose les transformations réellement livrées :

1. recevoir un DataFrame déjà chargé par `kadi.io` ;
2. normaliser les noms de colonnes ;
3. convertir une colonne de masse avec une unité connue ;
4. convertir une colonne monétaire avec un taux explicite ;
5. appliquer des références de cultures et de marchés injectées par le test, sans table intégrée non approuvée ;
6. ajouter une géométrie si les colonnes de coordonnées sont présentes ;
7. vérifier les invariants de sortie et l'absence de mutation.

Le test doit utiliser des mappings de fixture explicites et déterministes. Il ne doit pas dépendre du réseau, d'une table non approuvée ou de l'état du poste développeur. Marquer le test avec `use_case("UC-1")` et les identifiants `requirement(...)` réellement couverts.

## 6. Décisions et clarifications à fermer avant le code

Les éléments ci-dessous sont des points contractuels. Ils ne doivent pas être décidés implicitement pendant l'implémentation.

| ID | Sujet | Proposition de travail | Condition |
|---|---|---|---|
| T9-C1 | Labels de colonnes non textuels dans `snake_case_columns` | Les rejeter avec `ValidationError(argument="df")` plutôt que les convertir par `str()` | Ratification avant implémentation |
| T9-C2 | Normalisation des clés de cultures et marchés | `strip`, `casefold`, NFKD et retrait des diacritiques ; pas de fuzzy matching | Inscrire l'algorithme exact dans le contrat |
| T9-C3 | Collisions de `output_column` | Rejeter l'écrasement d'une autre colonne existante ; autoriser le remplacement de la colonne source lorsque `output_column is None` | Ratification commune aux transformations |
| T9-C4 | Schéma du mapping crop | `Mapping[str, str]`, clés alias, valeurs codes de référence non vides | Définir la validation et le comportement des clés équivalentes |
| T9-C5 | Schéma `to_market.reference` | Définir le nom canonique, `lat`, `lon` et les champs facultatifs | Ratifier les champs et leurs types |
| T9-C6 | Colonnes de coordonnées de `to_market` | Ne pas reprendre automatiquement `market_lat` / `market_lon` du legacy | Ratifier noms et comportement de collision |
| T9-C7 | Valeurs invalides dans `add_geometry` | Colonnes numériques réelles ; non-fini et hors WGS84 rejetés ; paire incomplète -> `None` | Aligner `processing-contracts.md` et `dataframe-contracts.md` |
| T9-C8 | Référentiel intégré absent | `ConfigurationError` pour `mapping=None` ou `reference=None` tant que G4 reste ouvert | Vérifier les attributs exacts de l'exception existante |
| T9-C9 | Table unique de cultures | Source FAO, INSAE ou mixte avec provenance par ligne | Bloqué par DE-3 / G4 |
| T9-C10 | Procédure de mise à jour | Ajouter un cas de maintenance dédié (proposition UC-11) | Bloqué par QU-5 |

### 6.1 G4 / DE-3 : provenance obligatoire des jeux de référence

Aucune table intégrée ne peut être ajoutée sans une fiche de provenance contenant au minimum :

| Champ | Contenu attendu |
|---|---|
| `dataset_id` | Identifiant unique et stable, par exemple `fao_cpc_crops_v1` ou `benin_markets_v1` |
| `primary_source` | Organisme officiel éditeur des données |
| `source_url_or_citation` | URL canonique ou référence bibliographique vérifiable |
| `publication_version_or_date` | Version précise ou date de publication |
| `license` | Licence autorisant explicitement la redistribution dans KadiPy, compatible MIT |
| `geographic_coverage` | Pays/région couverts ; CRS `EPSG:4326` pour les coordonnées |
| `conflict_resolution_rule` | Règle déterministe en cas de divergence entre sources, avec provenance par ligne |
| `ambiguity_policy` | Traitement déterministe des alias ambigus, sans sélection arbitraire |
| `unknown_value_policy` | Culture inconnue : `ValidationError` ; marché inconnu : valeurs manquantes et `WARNING` |
| `review_and_update_process` | Validation par le mainteneur et un expert métier, procédure de mise à jour |

La décision DE-3 est enregistrée comme `open` dans le registre consulté. QU-5, consacré à la mise à jour des référentiels, est également ouvert. Aucun des deux ne peut être considéré comme clôturé par le seul fait que les fonctions génériques sont codées.

## 7. Découpage opérationnel

### T9.0 - Baseline et inventaire

1. Relever le SHA actuel de `refactor/v2.0.0` après fusion de T8.
2. Vérifier que `kadi.processing.clean` et `kadi.processing.validate` sont présents et que leur CI est verte.
3. Vérifier les fichiers réellement existants dans `kadi/processing`, `tests/*/processing`, `docs/specifications/contracts` et le registre de migration.
4. Identifier les consommateurs de `kadi.kidas.normalizer`, `_CULTURE_ALIASES`, `_MARCHE_COORDS`, `CROP_NAME_MAPPING` et `CONTAINER_WEIGHTS_KG`.
5. Ne pas modifier ces consommateurs dans T9 ; consigner les migrations ultérieures nécessaires pour `kadi.market`.

**Livrable :** baseline T9 dans la PR et liste des consommateurs historiques.

**Condition de sortie :** base et périmètre exacts identifiés, aucun travail de normalisation existant écrasé.

### T9.1 - Ratifier les clarifications contractuelles

1. Fermer T9-C1 à T9-C8 avant d'implémenter les fonctions concernées.
2. Mettre à jour `processing-contracts.md` § 3.3 si les schémas, les colonnes de sortie ou les erreurs nécessitent une précision.
3. Vérifier la cohérence avec `dataframe-contracts.md` §§ 2.1, 2.3, 2.6 et 2.7.
4. Confirmer le comportement `ConfigurationError` des références intégrées absentes.
5. Maintenir G4 / DE-3 et QU-5 ouverts tant qu'ils n'ont pas fait l'objet d'une décision distincte.

**Livrable :** contrats cohérents et décisions T9 consignées.

**Condition de sortie :** aucune signature ou colonne de sortie ambiguë n'est laissée à l'interprétation du codeur.

### T9.2 - Construire `snake_case_columns`

1. Implémenter la normalisation NFKD vers ASCII.
2. Définir le remplacement de ponctuation et la normalisation des underscores.
3. Détecter les noms vides et les collisions.
4. Valider les labels de colonnes et les duplications en entrée.
5. Ajouter les tests unitaires, de propriétés et de non-mutation.

**Livrable :** `snake_case_columns` validée par FR-DA-30.

### T9.3 - Construire `convert_units`

1. Déclarer la table canonique et les alias autorisés à partir de `units-and-currencies.md`.
2. Implémenter la normalisation des clés d'unité.
3. Valider les colonnes numériques et les unités source/cible.
4. Appliquer la formule passant par le kilogramme, sans arrondi implicite.
5. Préserver les valeurs manquantes, l'index et les colonnes non ciblées.
6. Couvrir toutes les unités, aliases, erreurs et conversions aller-retour.

**Livrable :** `convert_units` validée par FR-DA-31 et FR-DA-32.

### T9.4 - Construire `convert_currency`

1. Valider les devises source et cible.
2. Valider un taux explicite, fini, positif et cohérent lorsque les devises sont identiques.
3. Implémenter `value_to = value_from * rate`.
4. Refuser les conversions qui nécessiteraient un taux implicite.
5. Tester l'absence de réseau, de constantes cachées et de dépendance à `kadi.market`.

**Livrable :** `convert_currency` validée par FR-DA-33.

### T9.5 - Construire `to_crop_code` et préparer `crops`

1. Implémenter le chemin générique avec mapping explicite.
2. Valider le mapping, les clés normalisées et les codes de sortie.
3. Préserver les valeurs manquantes et rejeter toute culture inconnue.
4. Faire lever `ConfigurationError` si le mapping intégré est demandé mais non disponible.
5. Ne créer `crops.py` avec un dataset que si G4 / DE-3 est approuvé et la fiche de provenance complète.
6. Si le gate reste ouvert, documenter le report des tables et ne pas ajouter de fichier placeholder.

**Livrable :** `to_crop_code` générique conforme à FR-DA-34 ; dataset intégré explicitement livré ou différé selon G4.

### T9.6 - Construire `to_market`

1. Implémenter le chemin générique à partir du `reference` injecté.
2. Ratifier le schéma du référentiel et les colonnes canoniques de sortie.
3. Implémenter la gestion des marchés inconnus (valeurs manquantes et `WARNING`).
4. Faire lever `ConfigurationError` lorsque le référentiel intégré est absent.
5. Ne pas embarquer les coordonnées historiques non sourcées.

**Livrable :** comportement générique conforme à FR-DA-35 ; référentiel intégré différé si G4 reste ouvert.

### T9.7 - Construire `add_geometry`

1. Valider les colonnes de latitude et longitude.
2. Importer Shapely uniquement dans la fonction.
3. Construire les points avec `Point(lon, lat)`.
4. Produire `None` pour les lignes avec coordonnées manquantes.
5. Traduire l'absence de Shapely en `ConfigurationError` conforme à ADR-0009.
6. Tester la non-importation eager, les bornes, les coordonnées invalides et l'absence simulée de la dépendance.

**Livrable :** `add_geometry` validée par FR-DA-36.

### T9.8 - Exports, traçabilité et documentation

1. Ajouter les symboles T9 implémentés dans `kadi.processing.__init__` et `__all__`.
2. Ne pas annoncer de symboles pour une table ou une API non livrée.
3. Ajouter la documentation publique et les exemples anglais.
4. Mettre à jour `docs/audit/quality/module-migration-registry.json` et `module-migration-status.md` sans promouvoir prématurément `kadi.processing` à `quality_validated`.
5. Mettre à jour la matrice exigences/tests.
6. Mettre à jour `docs/migration.md` seulement pour les correspondances v1 vers v2 effectivement pertinentes, sans promettre de compatibilité.
7. Mettre à jour ce plan avec les SHA, résultats locaux, couverture et résultats CI observés.

**Livrable :** surface publique, documentation et suivi qualité cohérents avec le code livré.

## 8. Critères d'acceptation de T9

### 8.1 Fonctionnels

- [ ] `snake_case_columns` applique exactement les règles NFKD/ASCII/underscore, refuse les noms vides et détecte les collisions.
- [ ] `convert_units` accepte uniquement les unités canoniques et alias contractuels ; chaque facteur correspond exactement à `units-and-currencies.md`.
- [ ] `convert_units` convertit entre unités via le facteur kilogramme, préserve les valeurs manquantes et ne fait pas d'arrondi non documenté.
- [ ] `convert_currency` accepte uniquement XOF/EUR/USD et exige un taux explicite fini et positif.
- [ ] `convert_currency` applique le sens du taux contractuel et impose `rate=1.0` lorsque source et cible sont identiques.
- [ ] `to_crop_code` traite correctement un mapping explicite, conserve les valeurs manquantes et lève `ValidationError` sur une culture inconnue.
- [ ] L'absence de mapping intégré de cultures produit le comportement `ConfigurationError` documenté tant que G4 reste ouvert.
- [ ] `to_market` traite correctement un référentiel explicite, les marchés inconnus, les valeurs manquantes et les avertissements.
- [ ] L'absence de référentiel intégré de marchés produit le comportement `ConfigurationError` documenté tant que G4 reste ouvert.
- [ ] `add_geometry` utilise `Point(lon, lat)`, respecte WGS84 et renvoie `None` pour les lignes incomplètes.
- [ ] Les fonctions préservent le DataFrame d'entrée, son index et l'ordre des lignes.

### 8.2 Architecture et sécurité

- [ ] Aucun import de `kadi.kidas`, `kadi.market`, `kadi.weather`, `kadi._sources` ou `kadi._legacy`.
- [ ] Aucun import runtime de Shapely au chargement de `kadi.processing` ou `kadi.processing.normalize`.
- [ ] L'absence de Shapely est traduite en `ConfigurationError(key="shapely", extra="geospatial")`.
- [ ] Aucun accès fichier, réseau, environnement ou cache dans les fonctions de normalisation.
- [ ] Aucun mapping ou taux non approuvé copié depuis le code legacy.
- [ ] Aucune dépendance tierce ajoutée et aucun changement de `uv.lock` sans décision approuvée.
- [ ] Aucun symbole placeholder ou shim v1.x n'est exporté.

### 8.3 Qualité

- [ ] Ruff lint et format : 0 erreur sur les fichiers T9 ciblés.
- [ ] `mypy kadi/processing` et `mypy --strict kadi/processing` : aucune erreur.
- [ ] `ruff check --select C901` respecte `max-complexity=10`.
- [ ] Tests unitaires, propriétés, sécurité et intégration hors ligne réussis.
- [ ] Couverture lignes et branches de `kadi.processing` mesurée et rapportée ; viser au moins 90 % selon les seuils globaux de la Phase 3.
- [ ] `lint-imports` reste conforme, sans relâcher de contrat.
- [ ] CI bloquante verte sur Python 3.12, 3.13 et 3.14.
- [ ] Suite complète réussie ; les tests réseau non bloquants sont rapportés séparément et ne sont pas présentés comme une réussite de leurs assertions si des timeouts sont survenus.

### 8.4 Gouvernance des données

- [ ] G4 / DE-3 est soit fermé par une décision approuvée avec provenance et licence, soit explicitement maintenu ouvert.
- [ ] Aucun dataset intégré n'est ajouté sans fiche de provenance complète.
- [ ] QU-5 n'est pas déclaré terminé sans procédure de mise à jour approuvée.
- [ ] Les données de référence absentes ne sont jamais remplacées par les valeurs approximatives du legacy.

## 9. Matrice de traçabilité exigences -> implémentation -> tests

| Exigence | Fonction | Tests principaux | Dépendance / gate |
|---|---|---|---|
| `FR-DA-30` | `snake_case_columns` | `tests/unit/processing/test_normalize.py`, tests Hypothesis | Aucune |
| `FR-DA-31` | `convert_units` | tests paramétrés sur toutes les unités/aliases et formules | Table standard acceptée |
| `FR-DA-32` | `convert_units` | unités inconnues, arguments d'erreur | Table standard acceptée |
| `FR-DA-33` | `convert_currency` | taux explicite, devises, bornes, aller-retour, absence réseau | Aucun service externe |
| `FR-DA-34` | `to_crop_code`, futur `crops.py` | mapping injecté, valeurs inconnues, mapping absent | G4 / DE-3 pour le dataset intégré |
| `FR-DA-35` | `to_market` | référence injectée, warning et valeurs manquantes | G4 / DE-3 pour le dataset intégré |
| `FR-DA-36` | `add_geometry` | géométrie WGS84, lignes incomplètes, import absent | ADR-0009 ; Shapely import paresseux |
| `CC-02` | transformations | comportement déterministe et données vides | Contrats communs |
| `CC-03` | transformations | validation des types et arguments | `kadi.errors` |
| `CC-07` | `add_geometry` et imports package | import sans effet de bord, Shapely absent | ADR-0009 |
| `CC-11` | `snake_case_columns` | noms ASCII `snake_case` | `dataframe-contracts.md` § 2.1 |
| `CC-13` | unités et devises | noms de colonnes et unités explicites | `dataframe-contracts.md` § 2.6 |
| `CC-15` | toutes | messages déterministes, non-fuite | Contrat commun |

Les tests doivent porter les marqueurs `requirement("FR-DA-XX")` appropriés. Les tests de scénario utilisent `use_case("UC-1")` lorsqu'ils couvrent réellement une étape du scénario.

## 10. Risques et mesures de maîtrise

| Risque | Conséquence | Mesure de maîtrise |
|---|---|---|
| Réutilisation directe des mappings legacy | Codes et coordonnées non vérifiés, licences inconnues | G4 / DE-3 ; mappings explicites jusqu'à approbation |
| Ambiguïté entre nom de marché, coordonnées et colonnes produites | API difficile à utiliser et résultats incompatibles | Fermer T9-C5 et T9-C6 dans les contrats avant le code |
| Conversion de type silencieuse | Perte de précision ou interprétation incorrecte de données | Types numériques stricts, tests sur pandas nullable et booléens |
| Arrondis implicites | Écarts entre résultats scientifiques et financiers | Aucune règle d'arrondi sans décision contractuelle |
| Taux de change implicite | Résultats non reproductibles et données périmées | Taux obligatoire, aucun appel réseau |
| Import eager de Shapely | Effets de bord et dépendance lourde à l'import | Import local dans `add_geometry`, test par blocage d'import |
| Écrasement d'une colonne de sortie | Perte de données de l'appelant | Contrat commun de collision pour `output_column` et `geometry_col` |
| Duplication des tables dans `kadi.market` | Divergence des codes, alias et coordonnées | Centraliser uniquement après décision G4 et planifier la migration des consommateurs |
| `crops.py` créé vide en attendant G4 | API trompeuse et dette technique | Ne créer le fichier qu'avec un contenu réel et approuvé |
| Scope T9 trop large | Retard sur les transformations sans dépendance métier | Fermer les fonctions génériques indépendamment de la livraison des datasets bloqués |

## 11. Découpage recommandé de la PR T9

Une PR dédiée `feat/processing-normalize` est recommandée depuis la tête validée de `refactor/v2.0.0`.

### Inclus

- `kadi/processing/normalize.py` et ses exports ;
- tests unitaires, propriétés, sécurité et intégration hors ligne ;
- précisions contractuelles ratifiées pour `normalize` ;
- mise à jour de la migration et de la traçabilité ;
- `kadi/processing/crops.py` et ses tests uniquement si G4 / DE-3 est approuvé avant la fusion.

### Exclus

- migration des appels de `kadi.market` ou `kadi.weather` ;
- suppression du normaliseur historique ;
- intégration de données de cultures, marchés ou contenants non sourcées ;
- ajout d'une API réseau de taux de change ;
- pipeline et cache T10 ;
- changement des extras et dépendances NetCDF/géospatiales.

### Revue de la PR

Les reviewers doivent vérifier :

1. que les signatures correspondent exactement à `processing-contracts.md` ;
2. que les facteurs et aliases correspondent à `units-and-currencies.md` ;
3. que la conversion monétaire ne contient aucun taux implicite ;
4. que les DataFrames entrants ne sont jamais mutés ;
5. que `to_crop_code` et `to_market` n'utilisent pas de données intégrées sans validation G4 ;
6. que la fiche de provenance et la licence couvrent chaque dataset ajouté ;
7. que `add_geometry` respecte ADR-0009 ;
8. que l'import-linter, Ruff, mypy strict et les tests de toutes les versions Python ciblées passent ;
9. que le registre indique `kadi.processing` comme `in_progress` jusqu'à la livraison de T10 et la validation globale du module.

## 12. Clôture du lot

T9 peut être déclaré terminé pour son périmètre générique lorsque les six fonctions sont livrées conformément aux contrats, que les tests et contrôles qualité passent et que les références intégrées non approuvées sont explicitement bloquées par `ConfigurationError`.

Si G4 / DE-3 reste ouvert, la clôture doit indiquer séparément :

- `normalize.py` : implémenté et validé ;
- `to_crop_code` / `to_market` : chemins génériques avec références injectées implémentés ; références intégrées indisponibles par décision de gouvernance ;
- `crops.py` : différé, aucun fichier vide ou dataset non vérifié ajouté ;
- G4 / DE-3 et QU-5 : toujours ouverts.

La livraison des fonctions T9 ne permet pas de promouvoir `kadi.processing` à `quality_validated` tant que T10 et les validations d'intégration requises ne sont pas achevés.

### Bilan d'exécution T9

Bilan local relevé sur `feat/processing-normalize` (`.kadi_venv`, Python 3.14.4, `pandas 3.1.2` verrouillé dans `uv.lock`, `shapely 2.2.0`) :

| Contrôle | Résultat | Référence / preuve |
|---|---|---|
| SHA d'entrée de T9 | `98d94f8db028e78f78e7c8a76244e90015d9f673` | Merge PR #339 sur `refactor/v2.0.0` |
| SHA de validation du code | `99cd5d3fe9eac29029c05f37eae2be52efa4254e` | Branche `feat/processing-normalize`, PR #340 (aucun changement de code ni de tests après ce commit) |
| `uv lock --check` | Réussi (`Resolved 93 packages`) | `uv.lock` et `pyproject.toml` inchangés |
| `lint-imports` | Réussi (`5 kept, 0 broken`) | `55 files, 111 dependencies` |
| Ruff lint / format | Réussi (0 erreur, 15 fichiers conformes) | `kadi/processing`, `tests/*/processing` |
| Ruff complexité C901 | Réussi (0 erreur, `max-complexity=10`) | `kadi/processing` |
| Mypy ciblé / strict | Réussi (`0 issues in 4 source files`) | `mypy` et `mypy --strict` sur `kadi/processing` |
| Tests unitaires | Réussi (56 tests dans `test_normalize.py`) | `FR-DA-30` à `FR-DA-36`, `CC-02/03/04/11/13/15` |
| Tests de propriétés | Réussi (5 propriétés Hypothesis) | `tests/property/processing/test_normalize_properties.py` |
| Tests de sécurité | Réussi (4 tests : sous-processus, AST, non-fuite, isolation) | `tests/security/processing/test_normalize_security.py` |
| Tests d'intégration UC-1 hors ligne | Réussi (1 scénario bout-en-bout hors ligne) | `tests/integration/processing/test_normalize_uc1.py` |
| Doctests `kadi.processing` | Réussi (6 doctests dans `normalize.py`, 185 ciblés passés en `3.19s`) | `--doctest-modules kadi/processing` |
| Suite complète Python 3.12 | Réussi en CI (`1 109 passed, 1 skipped, 4 deselected`) | Workflow `Tests` sur `99cd5d3` (PR #340) |
| Suite complète Python 3.13 | Réussi en CI (`1 109 passed, 1 skipped, 4 deselected`) | Workflow `Tests` sur `99cd5d3` (PR #340) |
| Suite complète Python 3.14 | Réussi localement (`53.40s`) et en CI (`1 109 passed, 1 skipped, 4 deselected`) | +66 tests vs baseline `98d94f8` (`1 043`) |
| Couverture lignes / branches | `97%` sur `kadi.processing` (`normalize.py` `95%`, `validate.py` `98%`, `clean.py` `99%`, `__init__.py` `100%`) | 1 244 instructions, 520 branches |
| CI GitHub Actions | `16/16` check runs terminés en `success` sur `99cd5d3` | Tous contrôles bloquants verts (`quality-gate`, Python 3.12/3.13/3.14, `.xls`, `Gitleaks`, `CodeQL`) ; le job non bloquant `Tests d'intégration (réseau réel)` a eu 2 timeouts CHIRPS externes sous `continue-on-error: true`, hors T9 |
| État G4 / DE-3 | `open` (`crops.py` différé, aucun placeholder créé ; `ConfigurationError` sur `mapping=None` / `reference=None`) | `decision-register.md` |
| État QU-5 | `open` | `decision-register.md` |
| Décision de clôture | Fusionné dans `refactor/v2.0.0` (PR #340, commit `f30bbcd0b520f07503bea212037a89553a475cec`) | `crops.py` différé par `G4`/`DE-3` ; `kadi.processing` reste `in_progress` jusqu'à T10 |

---

## Annexe A - Correspondances historiques à traiter avec prudence

L'ancien `kadi.kidas.normalizer` contient notamment :

- `_CULTURE_ALIASES` pour les cultures ;
- `_MARCHE_COORDS` pour les marchés ;
- `_FACTEURS_UNITE_KG` avec des mesures non vérifiées ;
- des taux de change codés en dur ;
- une classe `Normalizer` avec état interne et mappings de suivi ;
- des méthodes `norm_cols`, `convert_units`, `convert_currency`, `std_crops`, `std_markets` et `std_coords`.

`kadi/market/_normalization.py` contient d'autres mappings de cultures, de marchés et de poids de contenants. Certains alias associent des produits transformés, des noms locaux ou des cultures distinctes à un même code sans preuve de nomenclature.

Ces fichiers sont des matériaux d'audit seulement. Ils servent à identifier les consommateurs historiques et les cas à revalider. Ils ne constituent ni une source officielle, ni un oracle de tests, ni une autorisation de redistribution.

## Annexe B - Décisions de données à ne pas anticiper

- `DE-3` : choix de la source de référence des cultures et des poids des contenants ; statut `open` à la référence consultée.
- `QU-5` : procédure de mise à jour des référentiels ; statut `open` à la référence consultée. La création d'un UC-11 dédié est une proposition de gouvernance, pas une fonctionnalité T9 implicitement approuvée.
- Les coordonnées de marchés doivent être vérifiables et exprimées en WGS84 `EPSG:4326`.
- Toute table mixte doit conserver la provenance de chaque entrée et une règle déterministe de résolution des conflits.

Aucune décision de cette annexe ne peut être remplacée par une valeur approximative issue du code v1.2.2.
