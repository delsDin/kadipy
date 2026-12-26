# T8 — `kadi.processing.validate`

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 |
| Phase | Phase 3 — reconstruction de `kadi.processing` |
| Lot | T8 — validation tabulaire et qualité des données |
| Module cible | `kadi/processing/validate.py` |
| Branche cible | `refactor/v2.0.0` |
| Prérequis | T7 — `kadi.processing.clean` intégré |
| Exigences principales | `FR-DA-20` à `FR-DA-26`, `CC-02`, `CC-03`, `CC-11`, `CC-15` |
| Contrats de référence | `processing-contracts.md` § 3.2 ; `dataframe-contracts.md` §§ 2.2 à 2.10 |
| Cas d'utilisation | `UC-1`, `UC-10` |

---

## 1. Objectif

Livrer `kadi.processing.validate`, sous-module responsable de contrôler la conformité et la qualité de données tabulaires en mémoire.

Le sous-module doit permettre de :

- vérifier la structure d'un DataFrame et les types logiques attendus ;
- contrôler des bornes numériques ;
- contrôler des coordonnées géographiques ;
- détecter les doublons selon une clé simple ou composite ;
- vérifier l'appartenance de valeurs à des référentiels fournis ;
- calculer des indicateurs de qualité ;
- agréger plusieurs contrôles dans un rapport unique.

**Principe directeur : la validation observe et rapporte ; elle ne nettoie, ne corrige et ne transforme jamais les données.** Les fonctions de T8 ne doivent donc pas appeler les opérations de `kadi.processing.clean`.

## 2. Périmètre

### 2.1 Inclus

- Les sept fonctions publiques spécifiées en § 3.
- Les modèles de résultat `CheckResult`, `QualityScore` et `ValidationReport`.
- La validation stricte des arguments et des colonnes ciblées.
- Les rapports déterministes avec indices de lignes en positions entières.
- Le calcul de score suivant la formule contractuelle.
- Les tests unitaires, propriétés et sécurité.
- Les exports du sous-module dans `kadi.processing`.
- La documentation de l'API et la traçabilité exigences → tests.

### 2.2 Exclus

- Toute correction automatique, imputation, suppression ou normalisation des données (T7).
- La conversion implicite de types ou de valeurs.
- Le chargement automatique de référentiels de cultures ou de marchés (G4 / DE-3).
- La création de géométries (`add_geometry`, T9) et les transformations de colonnes (T9).
- L'exécution de pipelines et la gestion de cache (T10).
- Les appels réseau, accès fichiers ou dépendances géospatiales.
- Les exports des symboles T8 à la racine `kadi` ; aucun shim de compatibilité v1.x.

## 3. API publique contractuelle

Les signatures ci-dessous reprennent le contrat accepté. Toute modification nécessite une demande de changement et une approbation explicite.

### 3.1 Types et modèles de résultat

```python
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

import pandas as pd

type LogicalType = Literal["str", "int", "float", "datetime", "bool"]


@dataclass(frozen=True, slots=True)
class CheckResult:
    name: str
    passed: bool
    failing_rows: tuple[int, ...]
    messages: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class QualityScore:
    completeness: float
    consistency: float
    accuracy: float
    overall: float


@dataclass(frozen=True, slots=True)
class ValidationReport:
    ok: bool
    checks: tuple[CheckResult, ...]
    quality_score: QualityScore | None = None

    def to_dict(self) -> dict[str, object]: ...
```

Contraintes des modèles :

- Les trois modèles sont des dataclasses `frozen=True, slots=True`.
- Les collections du rapport sont des tuples ; aucun résultat de contrôle ne doit exposer une liste mutable.
- `CheckResult.failing_rows` contient des positions de lignes, pas les labels de l'index pandas.
- Les positions sont des entiers 0-based, triés par ordre croissant, sans doublons.
- `ValidationReport.to_dict()` retourne une structure JSON-sérialisable fraîche ; les tuples sont représentés par des listes.
- Les messages sont explicites, stables et en anglais. Ils ne doivent pas inclure de valeurs sensibles issues des lignes.

### 3.2 `check_schema`

```python
def check_schema(
    df: pd.DataFrame,
    schema: Mapping[str, LogicalType],
    *,
    allow_extra_columns: bool = True,
) -> CheckResult: ...
```

Responsabilités :

- vérifier la présence de chaque colonne déclarée dans `schema` ;
- vérifier le type logique attendu sans conversion ;
- lorsque `allow_extra_columns=False`, signaler également les colonnes non déclarées ;
- retourner `CheckResult(name="schema", ...)`.

Types logiques stricts :

| Type logique | Types pandas acceptés |
|---|---|
| `str` | `object` contenant exclusivement des chaînes ou valeurs manquantes ; `StringDtype` ; Arrow string |
| `int` | entiers NumPy signés/non signés et entiers pandas nullable ; jamais `bool` |
| `float` | flottants NumPy et pandas nullable ; les entiers ne sont pas acceptés |
| `datetime` | datetime pandas naïf ou timezone-aware |
| `bool` | bool NumPy ou pandas nullable `boolean` |

Cas particuliers :

- Une colonne `object` entièrement nulle est acceptée pour `str` seulement.
- Une colonne entièrement nulle ne satisfait les autres types que si son dtype pandas correspond réellement au type déclaré.
- Les booléens ne sont jamais assimilés à des entiers.
- Les chaînes numériques ne sont pas converties.
- Les colonnes supplémentaires sont tolérées par défaut.

### 3.3 `check_ranges`

```python
def check_ranges(
    df: pd.DataFrame,
    bounds: Mapping[str, tuple[float | None, float | None]],
) -> CheckResult: ...
```

Responsabilités :

- vérifier que chaque colonne ciblée existe ;
- vérifier les valeurs selon des intervalles fermés `[low, high]` ;
- accepter une borne ouverte représentée par `None` ;
- considérer les valeurs égales aux bornes comme valides ;
- ignorer les valeurs manquantes ;
- signaler les valeurs hors intervalle, y compris `+inf` ou `-inf` lorsqu'une borne finie les exclut ;
- retourner `CheckResult(name="ranges", ...)`.

**À ratifier avant implémentation :** le contrat exige des contrôles de bornes, mais ne détaille pas encore la politique exacte pour les dtypes non numériques, les bornes infinies, les intervalles inversés et les sélections vides. Proposition de base : colonnes numériques non booléennes, bornes numériques finies (ou `None`), `low <= high`, et aucun cast implicite. Toute autre politique doit être inscrite dans le contrat et testée.

### 3.4 `check_coordinates`

```python
def check_coordinates(
    df: pd.DataFrame,
    *,
    lat_col: str,
    lon_col: str,
    lat_bounds: tuple[float, float] = (6.0, 12.5),
    lon_bounds: tuple[float, float] = (0.7, 3.9),
) -> CheckResult: ...
```

Responsabilités :

- vérifier la présence et le type numérique non booléen des deux colonnes ;
- appliquer les bornes géographiques globales WGS84 : latitude `[-90, 90]`, longitude `[-180, 180]` ;
- appliquer les bornes de la zone d'étude configurées par `lat_bounds` et `lon_bounds` ;
- identifier les lignes dont les coordonnées semblent inversées : `(lat, lon)` est hors zone alors que `(lon, lat)` tomberait dans la zone ;
- signaler explicitement les inversions probables dans `messages` ;
- retourner `CheckResult(name="coordinates", ...)`.

Les bornes par défaut du Bénin sont paramétrées et ne doivent pas être dupliquées sous forme de constantes cachées dans plusieurs fonctions. Les bornes doivent être validées avant le contrôle. **À ratifier avant implémentation :** le contrat dataframe fixe les bornes WGS84 et les bornes d'étude, mais ne précise pas complètement le traitement des coordonnées manquantes ou non finies. Proposition : les valeurs manquantes sont ignorées par le contrôle de position ; les valeurs non finies sont signalées. Aucune valeur n'est imputée.

### 3.5 `check_unique`

```python
def check_unique(
    df: pd.DataFrame,
    *,
    subset: Sequence[str],
) -> CheckResult: ...
```

Responsabilités :

- exiger une sélection non vide de colonnes ;
- accepter une clé composite ;
- détecter les groupes de doublons sur les colonnes sélectionnées ;
- signaler **toutes** les lignes appartenant à un groupe dupliqué, y compris la première occurrence ;
- retourner `CheckResult(name="unique", ...)`.

Le contrat impose de signaler toutes les lignes appartenant à un groupe dupliqué. **À ratifier avant implémentation :** préciser explicitement la sémantique des valeurs manquantes dans une clé. Proposition : suivre `pandas.DataFrame.duplicated`. L'ordre du DataFrame est préservé et aucun index n'est réinitialisé.

### 3.6 `check_reference`

```python
def check_reference(
    df: pd.DataFrame,
    *,
    column: str,
    allowed_values: Collection[object],
) -> CheckResult: ...
```

Responsabilités :

- vérifier l'existence de `column` ;
- signaler les valeurs non nulles absentes de `allowed_values` ;
- ignorer les valeurs manquantes ;
- avec un référentiel vide, signaler toutes les valeurs non nulles ;
- ne jamais charger implicitement un référentiel intégré ;
- retourner `CheckResult(name="reference", ...)`.

**À ratifier avant implémentation :** le contrat impose la comparaison au référentiel sans définir tous les cas d'égalité (types mixtes, valeurs pandas particulières). Proposition : aucune normalisation ni conversion implicite ; comparaison selon l'égalité Python/pandas, explicitée par des tests.

### 3.7 `score`

```python
def score(
    df: pd.DataFrame,
    *,
    checks: Sequence[CheckResult] | None = None,
) -> QualityScore: ...
```

Responsabilités :

- calculer `completeness`, `consistency`, `accuracy` et `overall` ;
- garantir que chaque composante est dans `[0.0, 1.0]` ;
- appliquer les formules déterministes du contrat `dataframe-contracts.md` § 2.10 ;
- lever `DataError` si `df` est vide (`len(df) == 0` ou `len(df.columns) == 0`) ;
- ne pas fabriquer de score pour un jeu sans observations.

Formules :

**Complétude**

```text
completeness = non_null_cells / (row_count * column_count)
```

**Cohérence**

- Si `checks` est fourni :
  - `0.0` si un contrôle `schema` a échoué ;
  - sinon `1 - (nombre de positions en échec distinctes des contrôles unique/reference / row_count)`.
- Si `checks is None` :
  - `1 - (nombre de lignes dupliquées selon df.duplicated() / row_count)`.

**Précision**

- Si `checks` est fourni :
  - `1 - (nombre de positions en échec distinctes des contrôles ranges/coordinates / row_count)`.
- Si `checks is None` :
  - `1 - (nombre de cellules numériques non finies / nombre total de cellules numériques)`, ou `1.0` si aucune colonne numérique n'existe.

**Score global**

```text
overall = clamp(
    0.40 * completeness
  + 0.35 * consistency
  + 0.25 * accuracy,
  0.0,
  1.0,
)
```

Les unions de positions évitent de compter plusieurs fois une ligne signalée par plusieurs contrôles d'une même catégorie.

### 3.8 `validate`

```python
def validate(
    df: pd.DataFrame,
    *,
    schema: Mapping[str, LogicalType] | None = None,
    ranges: Mapping[str, tuple[float | None, float | None]] | None = None,
    coordinates: tuple[str, str] | None = None,
    unique_subset: Sequence[str] | None = None,
    references: Mapping[str, Collection[object]] | None = None,
    compute_score: bool = True,
) -> tuple[bool, ValidationReport]: ...
```

Responsabilités :

- exécuter uniquement les contrôles explicitement demandés ;
- agréger leurs `CheckResult` dans un tuple ordonné et déterministe ;
- calculer le score lorsque `compute_score=True` ;
- retourner `(report.ok, report)` ;
- définir `report.ok` comme `all(check.passed for check in report.checks)` ;
- ne pas lever `DataError` pour un DataFrame vide uniquement parce que le score est demandé : dans ce cas `quality_score=None`, tandis que les contrôles de structure continuent normalement ;
- lorsque `compute_score=False`, retourner `quality_score=None`.

**Ordre proposé à ratifier :** le contrat demande un rapport agrégé mais ne fixe pas l'ordre des contrôles. Pour obtenir un résultat stable, retenir :

1. `schema`
2. `ranges`
3. `coordinates`
4. `unique`
5. `reference` (dans l'ordre d'insertion de la mapping fournie)

Aucun contrôle n'est exécuté pour un argument laissé à `None`. **À ratifier :** proposition pour une configuration sans contrôle explicite : rapport sans checks et `ok=True` par vacuité.

## 4. Points à ratifier avant implémentation

Les signatures et les grandes règles de validation sont déjà définies dans les contrats acceptés. Les détails suivants ne sont toutefois pas tous spécifiés au même niveau. Ils doivent être tranchés avant d'écrire les tests de référence ; une proposition de comportement figure dans les sous-sections concernées.

| Sujet | Point à préciser | Proposition de travail |
|---|---|---|
| `check_ranges` | Dtypes acceptés, bornes infinies, intervalle inversé, mapping vide | Colonnes numériques non booléennes ; bornes finies ou `None` ; refuser `low > high` ; mapping vide valide |
| `check_coordinates` | Valeurs manquantes, `NaN` et infinis, priorité entre limites globales et zone d'étude | Ignorer les coordonnées manquantes ; signaler les non-finies et les valeurs hors limites ; signaler les inversions probables séparément |
| `check_unique` | Traitement des clés contenant `None`, `NaN` ou `pd.NA` | Aligner explicitement les tests sur `DataFrame.duplicated` |
| `check_reference` | Égalité entre types mixtes et valeurs pandas particulières | Aucune coercition ; égalité Python/pandas ; documenter les cas limites |
| `validate` | Ordre des contrôles, mapping `references`, absence totale de contrôles | Ordre stable schema → ranges → coordinates → unique → references ; préserver l'ordre d'insertion des références ; rapport vide valide |
| Colonnes dupliquées | Portée du rejet : global ou uniquement sur colonnes ciblées | Rejeter lorsqu'une sélection devient ambiguë ; ne pas étendre le rejet au DataFrame entier sans justification contractuelle |

Ces propositions ne doivent pas être présentées comme des exigences déjà ratifiées. Si une proposition est retenue, mettre à jour le contrat concerné avant ou dans la même PR que son implémentation.

---

## 5. Règles communes et gestion des erreurs

### 4.1 Validation des entrées

Toutes les fonctions publiques doivent :

- vérifier que `df` est un `pandas.DataFrame` ;
- rejeter les labels de colonnes dupliqués lorsqu'ils rendent la sélection ambiguë ;
- vérifier l'existence des colonnes demandées ;
- rejeter les arguments de sélection invalides (chaîne isolée au lieu d'une séquence, sélection vide lorsqu'elle est interdite, noms dupliqués) ;
- refuser les booléens là où un nombre est attendu ;
- lever `ValidationError` avec le nom de l'argument fautif ;
- valider les paramètres avant de commencer les calculs.

Les erreurs de validation ne doivent pas contenir les données brutes des lignes.

### 4.2 Exceptions

- `ValidationError` : argument invalide, colonne absente, type logique incompatible, bornes invalides ou configuration de contrôle incohérente.
- `DataError` : uniquement pour `score()` lorsque le DataFrame ne contient aucune observation exploitable (`CC-02`).
- Aucun `SourceUnavailableError` ni `ConfigurationError` n'est attendu : T8 ne réalise aucun accès externe.

### 4.3 Pureté et déterminisme

- Aucune fonction ne modifie le DataFrame reçu.
- Aucun tri, réindexage, cast ou nettoyage implicite.
- Les positions de lignes se réfèrent à la position d'entrée, jamais aux labels d'index.
- Les résultats doivent être déterministes pour des entrées identiques.
- Aucun accès fichier ou réseau, aucune lecture de variable d'environnement.
- Aucun secret ni contenu sensible dans les logs (`CC-15`).

## 6. Architecture et fichiers concernés

### 5.1 Fichiers à créer ou modifier

```text
kadi/
└── processing/
    ├── __init__.py              # Ajouter les exports T8
    ├── clean.py                 # Aucun changement fonctionnel attendu
    └── validate.py              # Nouveau sous-module

tests/
├── unit/
│   └── processing/
│       ├── test_clean.py        # Existant, non modifié sauf besoin justifié
│       └── test_validate.py     # Nouveau
├── property/
│   └── processing/
│       └── test_validate_properties.py
└── security/
    └── processing/
        └── test_validate_security.py

docs/
├── specifications/
│   └── contracts/
│       └── processing-contracts.md
└── audit/
    └── quality/
        ├── module-migration-registry.json
        └── module-migration-status.md
```

Mettre à jour `docs/specifications/contracts/processing-contracts.md` uniquement si une correction contractuelle est approuvée. Le contrat existant est la référence, pas une invitation à réinterpréter les signatures.

### 5.2 Dépendances internes

- Autorisées : `kadi.errors` ; `kadi.io` est permis par l'ADR-0003, mais n'est pas nécessaire à T8.
- Interdites : `kadi.cache`, `kadi._http`, `kadi.config`, `kadi._types`, `kadi.weather`, `kadi.market`, `kadi.kidas`, `kadi._sources`, `kadi._utils`, `kadi._legacy`.
- Ne pas importer `kadi.processing.clean` pour effectuer des transformations.
- Ne pas ajouter de dépendance tierce.

Le contrat `processing-must-import-only-io-and-errors` doit rester valide.

## 7. Stratégie de tests

Tous les tests doivent porter les marqueurs de traçabilité `@pytest.mark.requirement("FR-DA-XX")` correspondants. Les tests transverses portent également les marqueurs `CC` pertinents.

### 6.1 Tests unitaires

**`check_schema` — `FR-DA-20`**

- colonne requise présente/absente ;
- chaque type logique accepté ;
- dtype incompatible pour chaque type ;
- booléen rejeté comme entier ;
- entier rejeté comme float ;
- `object` mixte rejeté comme chaîne ;
- colonne tout-null selon son dtype ;
- colonnes supplémentaires acceptées/refusées selon `allow_extra_columns` ;
- aucune coercition et aucune mutation.

**`check_ranges` — `FR-DA-21`**

- bornes incluses et valeurs strictement hors bornes ;
- borne inférieure ou supérieure à `None` ;
- valeurs manquantes ignorées ;
- `+inf` et `-inf` avec bornes finies ;
- colonnes absentes et colonnes non numériques ;
- bornes invalides, inversées ou non finies ;
- plusieurs colonnes : union des positions fautives.

**`check_coordinates` — `FR-DA-22`**

- point valide dans la zone d'étude ;
- limites globales WGS84 et limites d'étude ;
- latitude et longitude hors limites ;
- coordonnées probablement inversées ;
- valeurs manquantes ;
- colonnes absentes, dtypes booléens ou non numériques ;
- bornes personnalisées et bornes invalides ;
- message d'inversion explicite et positions correctes.

**`check_unique` — `FR-DA-23`**

- unicité sur une colonne ;
- clé composite ;
- toutes les lignes d'un groupe dupliqué signalées ;
- plusieurs groupes dupliqués ;
- absence de doublons ;
- valeurs manquantes conformément à `DataFrame.duplicated` ;
- ordre et index d'origine préservés.

**`check_reference` — `FR-DA-24`**

- valeurs autorisées et non autorisées ;
- valeurs manquantes ignorées ;
- référentiel vide ;
- colonne absente ;
- collection de référence explicite ;
- absence de normalisation ou de conversion implicite.

**`score` — `FR-DA-25`, `CC-02`**

- formule de complétude calculée à la main ;
- cohérence avec et sans `checks` ;
- précision avec et sans `checks` ;
- unions de lignes en échec sans double comptage ;
- échec du contrôle `schema` donnant une cohérence nulle ;
- absence de colonnes numériques ;
- `NaN`, `+inf`, `-inf` ;
- bornes `[0, 1]` et formule pondérée exacte ;
- DataFrame sans lignes ou sans colonnes levant `DataError`.

**`validate` — `FR-DA-26`**

- chaque contrôle isolément ;
- combinaison de plusieurs contrôles ;
- ordre déterministe des résultats ;
- `ok=True` si tous les contrôles passent ;
- `ok=False` dès qu'un contrôle échoue ;
- `compute_score=True/False` ;
- DataFrame vide : checks exécutés et score absent ;
- aucune option activée : rapport vide valide ;
- sérialisation de `ValidationReport.to_dict()`.

### 6.2 Tests de propriétés

Avec Hypothesis, vérifier notamment :

- `failing_rows` est toujours trié, unique et dans `[0, len(df))` ;
- un DataFrame sans anomalie respecte chaque contrôle correspondant ;
- ajouter une ligne dupliquée fait signaler toutes les positions de son groupe ;
- élargir un intervalle ne peut pas augmenter l'ensemble des lignes hors bornes ;
- ajouter des valeurs autorisées ne crée pas d'échec de référence ;
- les scores restent dans `[0, 1]` ;
- la formule globale respecte exactement les pondérations contractuelles ;
- l'exécution de chaque contrôle ne modifie ni valeurs, ni dtypes, ni colonnes, ni index du DataFrame initial.

### 6.3 Tests de sécurité

- aucune mutation du DataFrame initial, y compris sur des colonnes `object` contenant des objets Python ;
- aucun accès réseau ou fichier ;
- aucune fuite de valeurs de lignes dans les messages d'erreur ou journaux ;
- rejet des arguments malformés et des sélections de colonnes ambiguës ;
- aucune exécution dynamique, aucun `eval`, aucune désérialisation ;
- absence d'import de modules interdits.

### 6.4 Tests d'intégration

Ajouter des scénarios couvrant UC-10 :

1. charger un DataFrame représentatif d'un fichier tabulaire ;
2. appeler `score(df)` ;
3. appeler `validate(df, schema=..., coordinates=(...), unique_subset=...)` ;
4. vérifier les scores, les contrôles et les positions signalées ;
5. vérifier qu'aucune donnée n'a été modifiée.

Ne pas rendre ces tests dépendants d'un service externe : les DataFrames de test sont construits localement.

## 8. Traçabilité des exigences

| Exigence | Fonction / élément | Vérification minimale |
|---|---|---|
| `FR-DA-20` | `check_schema` | présence, types logiques, types incompatibles |
| `FR-DA-21` | `check_ranges` | bornes fermées, valeurs manquantes ignorées |
| `FR-DA-22` | `check_coordinates` | limites WGS84, zone d'étude, inversion probable |
| `FR-DA-23` | `check_unique` | toutes les lignes des groupes dupliqués |
| `FR-DA-24` | `check_reference` | valeurs absentes du référentiel |
| `FR-DA-25` | `score` | trois métriques et formule pondérée |
| `FR-DA-26` | `validate` | agrégation et booléen `ok` |
| `CC-02` | `score`, `validate` | `DataError` pour score vide, rapport partiel dans `validate` |
| `CC-03` | toutes les fonctions | `ValidationError` avec argument explicite |
| `CC-11` | API publique | noms publics en anglais |
| `CC-15` | messages/logs | aucune valeur sensible divulguée |

Aucune exigence ne peut être considérée comme couverte par un simple test générique : chaque ligne doit avoir au moins un test explicitement marqué.

## 9. Qualité et CI

Exécuter les contrôles ciblés sur les versions Python supportées : 3.12, 3.13 et 3.14.

```bash
uv lock --check
uv run --locked lint-imports
uv run --locked ruff check kadi/processing tests/unit/processing tests/property/processing tests/security/processing
uv run --locked ruff format --check kadi/processing tests/unit/processing tests/property/processing tests/security/processing
uv run --locked mypy kadi/processing
uv run --locked python -m pytest \
  tests/unit/processing/test_validate.py \
  tests/property/processing/test_validate_properties.py \
  tests/security/processing/test_validate_security.py \
  --doctest-modules kadi/processing
uv run --locked python -m pytest tests/ -q
```

Portes qualité :

- Ruff : 0 erreur.
- Ruff format : 0 fichier à reformater.
- Mypy strict : 0 erreur.
- Import-linter : 0 contrat cassé.
- Complexité cyclomatique : ≤ 10 par fonction.
- Docstrings publiques : 100 %.
- Couverture `kadi.processing` : viser ≥ 90 % lignes **et** branches ; conserver ou améliorer le niveau atteint par T7.
- Couverture globale : ≥ 85 %.
- Tests verts sur Python 3.12, 3.13 et 3.14.
- Aucun test d'intégration réseau n'est requis pour T8.

Ne pas modifier les seuils globaux ou les tests de référence pour faire passer artificiellement le lot.

## 10. Séquence d'exécution recommandée

1. **Préparer la branche** : partir du dernier commit intégré dans `refactor/v2.0.0`, après vérification de l'intégration de T7 ; ne pas supposer que l'ancien SHA de base est encore courant.
2. **Relire les contrats** : confirmer les signatures et les règles des §§ 2.2–2.10 de `dataframe-contracts.md` et § 3.2 de `processing-contracts.md`.
3. **Définir les primitives internes** : validation du DataFrame, sélection de colonnes, calcul des positions fautives, normalisation des résultats et validation des bornes.
4. **Créer les modèles** : `CheckResult`, `QualityScore`, `ValidationReport`.
5. **Implémenter les contrôles simples** : `check_schema`, `check_ranges`, `check_unique`, `check_reference`.
6. **Implémenter le contrôle spatial** : `check_coordinates`, avec détection explicite des inversions.
7. **Implémenter le score** : formules de `dataframe-contracts.md` § 2.10, gestion des données vides.
8. **Implémenter l'agrégateur** : `validate`, ordre stable, score facultatif et rapport partiel sur DataFrame vide.
9. **Ajouter les tests** : unitaires, propriétés, sécurité et intégration UC-10 ; chaque exigence doit être marquée.
10. **Exporter l'API** : ajouter uniquement les symboles T8 livrés à `kadi.processing.__init__` et à `__all__`.
11. **Mettre à jour le suivi** : registre de migration et tableau de statut ; `kadi.processing` reste `in_progress` tant que T9 et T10 ne sont pas terminés.
12. **Vérifier la CI et documenter** : exécuter les contrôles, relever les résultats réels et préparer le bilan du lot.

## 11. Critères de clôture

T8 est clôturé uniquement si :

- [ ] Les sept fonctions publiques respectent exactement les signatures contractuelles.
- [ ] Les trois modèles de résultat sont immuables et documentés.
- [ ] `FR-DA-20` à `FR-DA-26` sont couverts par des tests marqués.
- [ ] Les exigences transverses applicables (`CC-02`, `CC-03`, `CC-11`, `CC-15`) sont vérifiées.
- [ ] Les contrôles n'effectuent aucune mutation ni conversion implicite.
- [ ] Les positions fautives sont des indices positionnels 0-based, triés et uniques.
- [ ] Les scores suivent exactement les formules acceptées.
- [ ] Le cas DataFrame vide distingue le calcul individuel (`score` → `DataError`) du rapport agrégé (`validate` → score absent).
- [ ] Les tests unitaires, propriétés, sécurité, doctests et intégration UC-10 passent.
- [ ] Ruff, format, mypy strict et import-linter passent.
- [ ] La CI est verte sur Python 3.12, 3.13 et 3.14.
- [ ] Les seuils de couverture sont atteints sans affaiblir les contrôles.
- [ ] `__all__`, docstrings, registre et statut de migration sont cohérents.
- [ ] Aucun changement non approuvé n'a été apporté aux contrats, aux références gelées ou au code T7.
- [ ] Le bilan de clôture indique le SHA final, les commandes exécutées et leurs résultats observés.

**Statut : implémenté et validé localement (CI GitHub Actions en attente de commit/push/PR).** Le lot ne sera déclaré clôturé qu'après exécution verte de la CI bloquante sur Python 3.12, 3.13 et 3.14 et fusion de la PR dans `refactor/v2.0.0`.

## 12. Bilan d'exécution locale (`feat/processing-validate`)

- **Branche de travail :** `feat/processing-validate` créée depuis `refactor/v2.0.0` (`983974d`).
- **Décisions ratifiées par le mainteneur avant implémentation :**
  - `check_schema` : Option A (colonnes absentes, types invalides et colonnes supplémentaires interdites rapportés dans `CheckResult(name="schema", passed=False, failing_rows=(), messages=...)` ; `ValidationError` réservé aux arguments invalides et aux colonnes dupliquées ambiguës dans `df`).
  - Précisions contractuelles §4 inscrites dans `docs/specifications/contracts/processing-contracts.md` §3.2 (`check_ranges`, `check_coordinates`, `check_unique` avec rejet déterministe des valeurs non hachables, `check_reference` avec séparation stricte `bool` vs `int`/`float`, `validate` Option 2A appelant `score(df, checks=None)` lorsqu'aucun contrôle n'est activé, colonnes dupliquées rejetées uniquement sur sélections ambiguës).
  - Tests `UC-10` : Option A (`tests/integration/processing/test_validate_uc10.py`, hors ligne, marqué `use_case("UC-10")` et `requirement(...)` sans `@pytest.mark.integration` afin d'être exécuté dans la CI bloquante, et ajouté à `kadi.processing.tests` dans `module-migration-registry.json`).
- **Livrables vérifiés localement (`.kadi_venv`, Python 3.14.4) :**
  - `uv lock --check` : `Resolved 93 packages` (`uv.lock` inchangé, zéro dépendance tierce ajoutée).
  - `lint-imports` : `Analyzed 54 files, 109 dependencies. Contracts: 5 kept, 0 broken.`
  - `ruff check` et `ruff format --check` (10 fichiers `kadi/processing` et `tests/*/processing`) : 0 erreur, 10 fichiers conformes.
  - `ruff check --select C901` (`max-complexity=10`) `kadi/processing` : 0 erreur.
  - `mypy kadi/processing` et `mypy --strict kadi/processing` : `Success: no issues found in 3 source files`.
  - Tests ciblés + doctests + `UC-10` + portée CI (`tests/unit/processing`, `tests/property/processing`, `tests/security/processing`, `tests/integration/processing`, `tests/test_ci_quality_scope.py`, `--doctest-modules kadi/processing`) : `111 passed in 3.40s` (+51 tests : 39 unitaires, 5 propriétés Hypothesis, 4 sécurité, 3 intégration hors ligne `UC-10`, plus 7 doctests dans `validate.py`).
  - Couverture `kadi.processing` (lignes + branches) : `98%` au total (`__init__.py` 100 %, `clean.py` 99 %, `validate.py` 97 %, 927 instructions, 386 branches).
  - Suite complète (`pytest tests/ -q`) : `1041 passed, 1 skipped, 4 deselected in 55.76s` (+51 tests par rapport à la baseline `983974d` à `990`).
  - CI GitHub Actions : 16/16 check runs terminés en `success` sur `e6ddfd8` (exécutée sur `pandas 3.1.2` verrouillé dans `uv.lock` sur Python 3.12, 3.13 et 3.14 ; `quality-gate`, `Import contracts`, `Ruff targeted`, `Mypy targeted`, `Tests targeted`, `Excel optional extra .xls`, `Gitleaks`, `CodeQL` verts ; le job non bloquant `Tests d'intégration (réseau réel)` a signalé des timeouts météo externes en `continue-on-error: true`, sans lien avec T8) ; nouvelle exécution CI déclenchée après l'alignement contractuel, la généralisation des valeurs manquantes dans les tableaux (`np.nan`/`pd.NaT`/`pd.NA`/`None`) et le bucketing hachable de `_count_duplicated_rows_by_value`.
