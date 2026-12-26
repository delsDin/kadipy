# T7 — Plan d’implémentation de `kadi.processing.clean`

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 |
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| Phase | 3 — I/O et préparation des données |
| Lot | T7 — `kadi.processing.clean` |
| Statut du document | Fusionné dans `refactor/v2.0.0` (PR #338, commit `983974d`) |
| Référence de travail examinée | Tête de la PR #336 : `ea1af123bb242d9b2fe8046ad52721ce924d1082` |
| Référence T6 | PR #336, `feat/io-api` -> `refactor/v2.0.0` ; fusionnée au commit `44e9fb3a4a0f9d2e913e45e62886aa820e23b043` (correctif PR #337 `ce5ae50`) |
| Environnement de développement | `.kadi_venv` |
| Plan parent | `docs/process/phase-3/01-plan-implementation-io-processing.md` |
| Contrat public | `docs/specifications/contracts/processing-contracts.md` §3.1 |
| Contrat DataFrame | `docs/specifications/contracts/dataframe-contracts.md` |

> **Règle de pilotage :** ce document planifie T7. Il ne constate aucune implémentation ni aucun test exécuté pour `kadi.processing.clean`. La référence `ea1af123` correspond à la tête de la PR T6, pas à la branche cible. Avant de créer la branche T7, relever le SHA réel de `refactor/v2.0.0` et vérifier la situation de fusion de la PR #336. Ne pas baser T7 sur la branche `feat/io-api` simplement parce que son état a servi à préparer ce plan.

---

## 1. Objectif

Remplacer les fonctionnalités de nettoyage tabulaire de l’ancien `kadi.kidas.cleaner` par un module fonctionnel, public, pur et non mutant :

```text
kadi.processing.clean
```

Le lot doit livrer les six opérations publiques définies par le contrat — `drop_duplicates`, `impute`, `drop_outliers`, `parse_dates`, `normalize_text` et `strip_chars` — ainsi que l’orchestrateur `clean` et les modèles de résultat associés.

Le résultat attendu est une API de fonctions indépendantes : chaque appel reçoit un `DataFrame`, valide ses arguments, produit un nouveau résultat et ne modifie jamais l’objet fourni par l’appelant. Le rapport de nettoyage doit être déterministe, structuré et exploitable sans dépendre d’un état interne de classe.

T7 ne reconstruit pas l’ensemble de `kadi.processing`. Il pose le premier sous-module du package. `validate`, `normalize`, `crops` et `pipeline` restent les lots suivants.

## 2. Périmètre

### 2.1 Inclus

- Création du package `kadi.processing` et du module `kadi.processing.clean`.
- Implémentation des fonctions publiques et modèles définis au §3.
- Validation stricte des DataFrames, colonnes, stratégies, seuils et options.
- Respect des contrats de valeurs manquantes, d’index, d’ordre des lignes, de types et de non-mutation.
- Rapport `CleaningReport` et résultat `OutlierResult`.
- Tests unitaires, tests de propriétés Hypothesis, tests de sécurité et doctests ciblés.
- Exports du sous-ensemble effectivement livré par T7, sans faux exports des sous-modules futurs.
- Enregistrement de `kadi.processing` dans le registre de migration et adaptation du détecteur de portée CI si nécessaire.
- Actualisation de la matrice exigences/tests et de la fiche de clôture T7.

### 2.2 Exclus

- `kadi.processing.validate` : T8.
- `kadi.processing.normalize` et `kadi.processing.crops` : T9.
- `kadi.processing.pipeline`, `PipelineCachePort`, adaptateur concret et intégration du cache : T10 / ADR-0008.
- Toute lecture, écriture ou inspection de fichier/API. Ces responsabilités appartiennent à `kadi.io`.
- Tout accès au réseau, à la configuration, au cache partagé ou à un stockage persistant.
- Référentiels de cultures ou de marchés, conversion d’unités, conversion de devises et géométrie.
- Migration de `kadi.weather` ou `kadi.market`.
- Suppression de `kadi.kidas`, de `tests/test_kidas/` ou de `kadi/_sources/`.
- Compatibilité v1.x, classes `Cleaner`, alias historiques, `**kwargs` de rétrocompatibilité ou `DeprecationWarning` de transition.
- Reconstruction des notebooks et exemples historiques.

### 2.3 Livrables attendus

1. `kadi/processing/__init__.py` — exports des symboles réellement livrés.
2. `kadi/processing/clean.py` — fonctions, types et rapport du nettoyage.
3. `tests/unit/processing/test_clean.py`.
4. `tests/property/processing/test_clean_properties.py`.
5. `tests/security/processing/test_clean_security.py`.
6. Mise à jour de `docs/audit/quality/module-migration-registry.json` et `module-migration-status.md`.
7. Mise à jour de `scripts/ci_detect_quality_scope.py` et de ses tests uniquement si la vérification confirme un défaut de détection des chemins retenus.
8. Fiche de clôture T7 remplie dans ce document ou dans la version intégrée au dépôt.

---

## 3. Références normatives et décisions applicables

### 3.1 Documents de référence

1. `docs/process/phase-3/01-plan-implementation-io-processing.md` — périmètre global et séquence des lots.
2. `docs/process/phase-3/03-plan-t1-contrats-publics-et-decisions-architecture.md` — validation de G5 et préparation des contrats.
3. `docs/specifications/contracts/processing-contracts.md` — API et résultats publics de `kadi.processing`, notamment §1, §2 et §3.1.
4. `docs/specifications/contracts/dataframe-contracts.md` — invariants communs de DataFrame, index, valeurs manquantes, dates, non-mutation et DataFrames vides.
5. `docs/specifications/EXIGENCE.md` — exigences `FR-DA-01` à `FR-DA-11` et contrats communs applicables.
6. `docs/specifications/REACTORISATION.md` — architecture cible et séparation des responsabilités.
7. `docs/specifications/USE-CASE.md` — scénarios consommateurs, en particulier UC-1 et UC-10 ; leur intégration complète n’est pas un critère propre à T7.
8. `docs/adr/ADR-0003-data-module-name.md` — choix du nom `kadi.processing` et périmètre de transformation en mémoire.
9. `docs/adr/ADR-0004-v1-api-compatibility-policy.md` — absence de garantie de compatibilité v1.x.
10. `docs/adr/ADR-0006-english-code-and-technical-docs.md` — anglais pour l’API, le code, les docstrings et la documentation technique.
11. `docs/adr/ADR-0008-processing-pipeline-cache-port.md` — décision de cache réservée au lot Pipeline ; T7 ne crée aucun cache.
12. `kadi/kidas/cleaner.py`, `kadi/kidas/README.md` et `tests/test_kidas/test_processing.py` — matériaux de caractérisation de l’implémentation historique, non contractuels pour v2.

### 3.2 Décisions déjà acceptées

- **ADR-0003 :** le module s’appelle `kadi.processing`, jamais `kadi.data`. Il réalise le nettoyage, la validation et la normalisation en mémoire.
- **G5 :** les contrats DataFrame sont acceptés pour les opérations couvertes par T7. Les règles approuvées de valeurs manquantes, d’index, de dates, d’ordre des lignes et de non-mutation ne doivent pas être réinterprétées pour reproduire l’ancien code.
- **ADR-0004 :** aucun alias ou shim destiné à conserver `Cleaner`, `fill_missing`, `drop_dupes`, les anciens noms de méthodes ou `kadi.kidas` ne doit être ajouté à l’API v2.
- **ADR-0006 :** tout symbole public, docstring et commentaire nouveau est en anglais. Le présent plan interne reste en français.
- **ADR-0008 :** le cache de Pipeline est injecté ultérieurement par `PipelineCachePort`. Le sous-module `clean` n’a ni cache propre ni accès direct au cache partagé.

### 3.3 Frontière d’import

Le contrat de `kadi.processing` autorise uniquement les imports internes suivants :

```text
kadi.io       (API publique uniquement)
kadi.errors
```

`clean.py` n’a aucune raison d’importer `kadi.io` ; il doit donc s’appuyer sur les bibliothèques nécessaires au traitement en mémoire et sur `kadi.errors` pour la taxonomie d’erreurs.

Imports interdits, notamment :

- `kadi.kidas`, `kadi._legacy`, `kadi._sources`, `kadi._utils` ;
- `kadi.cache`, `kadi.config`, `kadi._types`, `kadi._http` ;
- `kadi.weather`, `kadi.market` ;
- toute dépendance à un fichier, à une API distante ou à un cache.

Ne pas ajouter de dépendance tierce à `pyproject.toml` pour T7 sans justification et approbation. `pandas` et `numpy` suffisent aux transformations définies ici ; l’utilisation éventuelle d’une dépendance supplémentaire doit être justifiée au regard des dépendances déjà déclarées.

---

## 4. API publique à implémenter

Les signatures suivantes reprennent le contrat accepté de `processing-contracts.md` §3.1. Toute modification de signature exige une décision documentée ; elle ne doit pas être glissée dans l’implémentation.

```python
from collections.abc import Sequence
from typing import Literal

import pandas as pd


def drop_duplicates(
    df: pd.DataFrame,
    *,
    subset: Sequence[str] | None = None,
    keep: Literal["first", "last", False] = "first",
) -> tuple[pd.DataFrame, int]: ...


def impute(
    df: pd.DataFrame,
    *,
    strategy: Literal["mean", "median", "ffill", "drop"] = "median",
    columns: Sequence[str] | None = None,
) -> tuple[pd.DataFrame, int]: ...


def drop_outliers(
    df: pd.DataFrame,
    *,
    columns: Sequence[str] | None = None,
    method: Literal["iqr", "zscore", "mad"] = "iqr",
    threshold: float | None = None,
) -> OutlierResult: ...


def parse_dates(
    df: pd.DataFrame,
    *,
    columns: Sequence[str],
    date_format: str | None = None,
) -> pd.DataFrame: ...


def normalize_text(
    df: pd.DataFrame,
    *,
    columns: Sequence[str],
    case: Literal["lower", "upper", "title"] = "lower",
    strip_accents: bool = True,
) -> pd.DataFrame: ...


def strip_chars(
    df: pd.DataFrame,
    *,
    columns: Sequence[str],
    keep: str = "",
) -> pd.DataFrame: ...


def clean(
    df: pd.DataFrame,
    *,
    deduplicate: bool = True,
    deduplicate_subset: Sequence[str] | None = None,
    impute_strategy: Literal["mean", "median", "ffill", "drop"] | None = None,
    impute_columns: Sequence[str] | None = None,
    outlier_method: Literal["iqr", "zscore", "mad"] | None = None,
    outlier_columns: Sequence[str] | None = None,
    outlier_threshold: float | None = None,
    date_columns: Sequence[str] | None = None,
    text_columns: Sequence[str] | None = None,
    text_case: Literal["lower", "upper", "title"] = "lower",
) -> tuple[pd.DataFrame, CleaningReport]: ...
```

### 4.1 Modèles de résultat

Les modèles sont des dataclasses `frozen=True, slots=True`. Le gel de la dataclass protège les champs, pas le contenu mutable d’un `DataFrame` ; les fonctions doivent donc créer des DataFrames indépendants et ne pas réutiliser un objet d’entrée mutable.

```python
@dataclass(frozen=True, slots=True)
class CleaningReport:
    input_rows: int
    output_rows: int
    duplicates_removed: int
    values_imputed: int
    outliers_removed: int
    dates_parsed: int
    text_columns_normalized: tuple[str, ...]
    steps_applied: tuple[str, ...]

    def to_dict(self) -> dict[str, object]: ...


@dataclass(frozen=True, slots=True)
class OutlierResult:
    cleaned: pd.DataFrame
    excluded: pd.DataFrame
    method: Literal["iqr", "zscore", "mad"]
    threshold: float
```

`to_dict()` retourne un nouveau dictionnaire sérialisable, avec des valeurs primitives ou des listes pour les tuples. Il ne doit pas exposer l’état interne du rapport ni inclure le contenu des données nettoyées.

### 4.2 Exports T7

`kadi.processing.__init__` expose uniquement les symboles livrés par T7. Ensemble minimal attendu à ce stade :

```python
__all__ = [
    "CleaningReport",
    "OutlierResult",
    "clean",
    "drop_duplicates",
    "drop_outliers",
    "impute",
    "normalize_text",
    "parse_dates",
    "strip_chars",
]
```

La liste publique finale de `kadi.processing` définie dans le contrat global sera atteinte progressivement avec T8, T9 et T10. Ne pas créer de fonctions vides, de `NotImplementedError`, de réexports anticipés ou de symboles factices pour faire apparaître prématurément les API futures.

Aucun réexport à la racine `kadi` n’est ajouté par défaut : le contrat public de T7 porte sur `kadi.processing`. Toute demande de réexport racine devra être justifiée par le contrat public et soumise à validation.

---

## 5. Sémantique fonctionnelle et invariants

Cette section transforme les contrats acceptés en comportements à tester. Les points insuffisamment spécifiés sont isolés au §6 et doivent être clarifiés avant l’implémentation de la fonction concernée.

### 5.1 `drop_duplicates` — FR-DA-01 et FR-DA-02

- Supprime les doublons sur toutes les colonnes lorsque `subset=None`, ou sur le sous-ensemble de colonnes fourni.
- Respecte les valeurs autorisées pour `keep` : `"first"`, `"last"` et `False`.
- Conserve la première occurrence par défaut.
- Retourne `(new_df, removed_count)` ; `removed_count` est le nombre de lignes effectivement retirées.
- Préserve les labels d’index d’origine et l’ordre relatif des lignes conservées.
- Une colonne inconnue dans `subset` provoque `ValidationError(argument="subset")`.
- Ne modifie pas le DataFrame d’origine, son index, ses dtypes ou l’ordre de ses colonnes.
- Sur un DataFrame vide, valide tout de même les arguments et retourne une copie vide indépendante ainsi que `0`.

La sémantique de `keep=False` doit être testée explicitement : toutes les lignes appartenant à un groupe dupliqué sont exclues, et pas uniquement les occurrences suivantes.

### 5.2 `impute` — FR-DA-03 et FR-DA-04

Stratégies permises :

- `mean` : remplacement des valeurs manquantes par la moyenne de la colonne numérique.
- `median` : remplacement par la médiane.
- `ffill` : propagation de la dernière valeur connue vers les lignes suivantes dans l’ordre courant du DataFrame.
- `drop` : suppression des lignes contenant une valeur manquante dans les colonnes sélectionnées.

Contraintes :

- `mean` et `median` ne doivent pas convertir implicitement une colonne texte en nombre.
- Si une colonne explicitement demandée pour `mean` ou `median` n’est pas numérique, lever `ValidationError(argument="columns")`.
- Les booléens ne sont pas des entiers pour les validations de type numérique.
- `ffill` ne doit pas effectuer de `bfill` de secours : une valeur manquante antérieure à la première valeur connue reste manquante.
- `ffill` respecte l’ordre des lignes tel que fourni ; aucun tri chronologique implicite.
- Pour les opérations qui conservent les lignes, préserver exactement l’index et l’ordre d’origine.
- Pour `drop`, préserver les labels d’index des lignes restantes.
- Le compteur retourné distingue les valeurs effectivement imputées des lignes supprimées ; son unité doit être définie conformément au point de décision D1 (§6).
- Sur un DataFrame vide, valider les arguments et retourner une copie vide ainsi que `0`.

Aucune stratégie ne doit remplacer silencieusement `None`, `NaN`, `pd.NA` ou `pd.NaT` par des sentinelles arbitraires. Les chaînes `""` et `"   "`, ainsi que les sentinelles métier telles que `-999`, `"N/A"` ou `"unknown"`, ne sont pas des valeurs manquantes sans opération explicite.

### 5.3 `drop_outliers` — FR-DA-05 à FR-DA-07

Méthodes permises et seuils par défaut du contrat :

| Méthode | Référence | Seuil par défaut |
|---|---|---:|
| `iqr` | Règle de Tukey, intervalle interquartile | `1.5` |
| `zscore` | Score z absolu | `3.0` |
| `mad` | Déviation absolue médiane | `3.5` |

Comportements obligatoires :

- Retourner un `OutlierResult` contenant les lignes conservées et exclues, la méthode et le seuil effectivement appliqué.
- Préserver les index et l’ordre relatifs des deux partitions.
- Garantir `len(result.cleaned) + len(result.excluded) == len(df)`.
- Ne jamais classer une valeur manquante comme aberrante ; les valeurs manquantes restent représentées dans les lignes conservées au titre de la colonne concernée.
- Respecter le contrat DataFrame pour les infinis : `+inf` et `-inf` ne participent pas aux statistiques de distribution et leur classement suit la règle déterministe de `dataframe-contracts.md` §2.6.
- Ne jamais modifier le DataFrame d’origine.
- Sur un DataFrame vide, valider les arguments et retourner deux copies vides indépendantes avec la méthode et le seuil effectif.

Les règles d’agrégation multicolonne, de dispersion nulle et de seuil sont à figer selon D2 (§6) avant l’implémentation. Ne pas recopier mécaniquement les branches de l’ancien `Cleaner`.

### 5.4 `parse_dates` — FR-DA-08 et CC-12

- Convertit uniquement les colonnes nommées dans `columns`.
- Les résultats sont des dates Pandas timezone-aware en UTC (`datetime64[ns, UTC]` ou dtype UTC équivalent).
- Les dates naïves sont interprétées comme UTC ; les dates avec fuseau sont converties en UTC.
- Les valeurs impossibles à parser deviennent `pd.NaT`, sans arrêter le traitement de la colonne.
- `date_format`, lorsqu’il est fourni, est utilisé explicitement ; il ne doit pas provoquer une inférence silencieuse incompatible avec le format demandé.
- Les valeurs déjà manquantes restent manquantes.
- L’index et l’ordre des lignes sont préservés.
- Les colonnes demandées, y compris sur un DataFrame vide, sont validées avant de retourner une copie.

La définition du compteur `dates_parsed` dans le rapport est à figer au §6 : compter les valeurs non manquantes réellement converties, et non simplement le nombre de valeurs non nulles après conversion.

### 5.5 `normalize_text` — FR-DA-09

- Retire les espaces de début et de fin.
- Lorsque `strip_accents=True`, décompose Unicode et retire les marques diacritiques combinantes ; ne supprime pas arbitrairement tous les caractères non ASCII.
- Applique exactement une des casses suivantes : `lower`, `upper` ou `title`.
- Préserve `None`, `NaN`, `pd.NA` et les autres valeurs manquantes sans les transformer en chaînes telles que `"nan"` ou `"<NA>"`.
- Préserve l’index, l’ordre des lignes, l’ordre des colonnes et les colonnes non sélectionnées.
- Aucune conversion implicite de colonnes numériques en chaînes sans clarification du contrat ; voir D4 (§6).

### 5.6 `strip_chars` — FR-DA-10

- Retire les caractères qui ne sont ni alphanumériques ni explicitement listés dans `keep`.
- Préserve les valeurs manquantes.
- Préserve les colonnes non sélectionnées, l’index et l’ordre des lignes.
- La sélection de colonnes est validée ; une colonne inconnue ne doit pas être ignorée silencieusement.
- Les règles de traitement des caractères Unicode et des espaces doivent suivre la clarification D5 (§6). Le comportement historique fondé sur `[a-zA-Z0-9]` ne doit pas être considéré comme la norme.

### 5.7 `clean` — FR-DA-11

`clean` orchestre les opérations activées dans l’ordre fixe contractuel :

1. `normalize_text` ;
2. `parse_dates` ;
3. `drop_duplicates` ;
4. `impute` ;
5. `drop_outliers`.

- L’ordre est fixe et documenté ; aucune permutation en fonction des arguments.
- Une étape non activée est omise. Les paramètres `None` désactivent les étapes d’imputation, de détection d’outliers, de dates et de texte selon la signature.
- `deduplicate=True` active par défaut la suppression des doublons ; `False` la désactive.
- `strip_chars` est une fonction autonome et n’est pas appelée implicitement par `clean`, car la signature contractuelle de `clean` ne propose pas d’option correspondante.
- Les arguments de toutes les étapes doivent être validés avant l’exécution de transformations partielles, autant que possible. Un mauvais argument ne doit pas laisser un objet d’entrée partiellement transformé — le DataFrame d’entrée reste de toute façon inchangé.
- Le rapport agrège les comptes de chaque étape dans un `CleaningReport` immuable.
- `input_rows` est le nombre de lignes initial ; `output_rows` celui du résultat final.
- `steps_applied` reflète les étapes effectivement activées, dans l’ordre d’exécution.
- `text_columns_normalized` conserve les noms de colonnes réellement ciblés, dans un ordre stable.
- Le compteur des valeurs imputées, des lignes supprimées par imputation et des dates parsées doit suivre les décisions D1 et D6 (§6).

---

## 6. Clarifications à fermer avant le code

Le contrat de T1 est accepté. Cette liste ne permet pas de changer arbitrairement le contrat : elle isole les détails qui ne sont pas assez explicites pour produire des résultats interopérables. Une clarification qui change une signature ou la structure d’un résultat passe par une demande de changement et une approbation avant d’être codée.

| ID | Sujet insuffisamment spécifié | Proposition de travail | Condition |
|---|---|---|---|
| D1 | Compteur de `impute(strategy="drop")` et champ `CleaningReport.values_imputed` | Distinguer les cellules réellement remplies des lignes supprimées. Proposition : ajouter `rows_dropped_by_imputation` à `CleaningReport`, et faire retourner à `impute` le nombre de cellules remplies pour les stratégies de remplissage, le nombre de lignes pour `drop` (unité documentée). | DC obligatoire si le modèle public accepté est modifié ; ne pas confondre ces unités silencieusement. |
| D2 | `drop_outliers` sur plusieurs colonnes, seuils et dispersion nulle | Proposition : exclure une ligne si au moins une valeur non manquante sélectionnée est aberrante ; seuil explicite fini et strictement positif ; score z avec écart-type de population (`ddof=0`) ; MAD normalisée par `1.4826`; documenter le cas MAD nul et le cas colonne constante. | Ratification dans le contrat avant les tests de référence. |
| D3 | Colonnes sélectionnées par défaut dans `impute` et `drop_outliers` | Proposition : `mean`/`median` sans `columns` cible les colonnes numériques ; `ffill`/`drop` sans `columns` cible toutes les colonnes ; `drop_outliers` sans `columns` cible les colonnes numériques seulement. Les colonnes explicites sont strictement vérifiées. | Clarification contractuelle sans élargir la signature. |
| D4 | Colonnes non textuelles passées à `normalize_text` | Proposition : les colonnes explicitement ciblées doivent être de type chaîne ou contenir uniquement des chaînes et des valeurs manquantes ; lever `ValidationError(argument="columns")` pour les colonnes incompatibles, sans `astype(str)` caché. | Ratification avant implémentation. |
| D5 | Unicode et espaces dans `strip_chars` | Proposition : conserver les caractères pour lesquels `str.isalnum()` est vrai et les caractères présents dans `keep`; un espace n’est conservé que s’il figure dans `keep`. Les chaînes vides demeurent des chaînes vides. | Ratification et tests sur accents, scripts non latins, espaces et ponctuation. |
| D6 | Comptage de `dates_parsed` | Proposition : compter les valeurs non manquantes de la colonne source qui produisent un datetime valide ; les valeurs invalides deviennent `NaT` et ne sont pas comptées. Définir si une valeur déjà datetime est comptée comme valide ou comme déjà parsée. | Clarification dans `processing-contracts.md`. |
| D7 | Colonnes absentes, colonnes dupliquées et séquences de colonnes | Proposition : rejeter les colonnes demandées qui n’existent pas, les noms non-string, les doublons dans les listes et les séquences `str`/`bytes` utilisées à la place d’une séquence de noms. | Aligner les arguments et noms `ValidationError.argument` avant les tests. |

### 6.1 Règle de résolution

1. Comparer chaque point D1–D7 au texte complet de `processing-contracts.md`, `dataframe-contracts.md` et `EXIGENCE.md` avant de rédiger une modification.
2. Si le comportement est déjà entièrement couvert par un contrat accepté, l’appliquer sans réouvrir la décision.
3. Si une ambiguïté affecte uniquement un détail d’implémentation sans changer le résultat public, consigner la résolution technique dans le plan de clôture et les tests.
4. Si une ambiguïté change un résultat, un compteur, un type, un seuil public ou un champ de dataclass, rédiger une DC, mettre à jour les documents normatifs après approbation, puis seulement implémenter.
5. Ne pas utiliser les tests legacy comme arbitrage lorsque leur comportement contredit les contrats v2.

---

## 7. Audit de l’implémentation historique

Le code historique est un matériau de caractérisation, pas une base à conserver. Les points suivants ont été observés dans `kadi/kidas/cleaner.py` et `tests/test_kidas/test_processing.py`.

| Ancien élément | Comportement historique observé | Traitement T7 |
|---|---|---|
| `Cleaner(df)` | Classe à état ; copie initiale dans `self.df`, puis mutation successive de l’état. | Remplacer par des fonctions pures qui retournent de nouveaux DataFrames. |
| `drop_dupes()` | Modifie `self.df`, retourne uniquement le DataFrame et accumule un compteur dans un dictionnaire français. | Implémenter `drop_duplicates(df, ...) -> (DataFrame, count)`. |
| `fill_missing()` | Accepte `forward_fill`; le code applique `.ffill().bfill()`, ce qui remplit aussi les valeurs initiales sans valeur précédente. | Utiliser le nom contractuel `ffill`; ne pas faire de backfill implicite. |
| `drop_outliers()` | Dépend de `scipy.stats.zscore`; cas MAD nul traité en conservant tout ; accepte des alias via `**kwargs`; état modifié. | Respecter les seuils du contrat, gérer les valeurs non finies, clarifier le cas de dispersion nulle, retourner `OutlierResult`. |
| `parse_dates()` | Peut ignorer silencieusement une colonne absente ; produit des dates naïves ; capture trop largement des exceptions. | Produire des datetime UTC, `NaT` sur valeur invalide et valider les colonnes explicitement. |
| `norm_text()` | Convertit les colonnes non chaîne en chaînes ; encode en ASCII et peut supprimer des lettres non latines qui ne sont pas des accents. | Appliquer le contrat Unicode et ne pas convertir implicitement des types incompatibles. |
| `strip_chars()` | Regex limitée à `[a-zA-Z0-9]`, conserve implicitement les espaces, ignore certaines colonnes absentes. | Appliquer la règle Unicode ratifiée en D5 et valider strictement les colonnes. |
| `check_decimals()` | Détecte le mélange de séparateurs décimaux. | Hors API `clean` approuvée ; ne pas le migrer dans T7. Réévaluer uniquement si une exigence dédiée est approuvée. |
| `report()` | Retourne un dictionnaire mutable avec clés françaises et historique d’opérations. | Remplacer par `CleaningReport` figé et `to_dict()` stable. |
| `__getattr__` et aliases | Maintiennent des anciens noms et avertissements de dépréciation. | Ne pas porter ces aliases dans v2, conformément à ADR-0004. |

### 7.1 Tests legacy à examiner

- `tests/test_kidas/test_processing.py` : tests groupés pour Cleaner, Validator, Normalizer et Pipeline. Extraire uniquement les cas Cleaner utiles à la caractérisation.
- `tests/test_kidas/conftest.py` : identifier les fixtures réutilisables conceptuellement ; ne pas importer les fixtures ou helpers du package legacy dans les tests v2.
- `tests/test_kidas/test_pipeline_cleaning_diagnostics.py` : vérifier si des attentes portent sur le rapport de nettoyage ; la migration des contrats Pipeline appartient à T10.
- Les tests `tests/test_kidas/test_issue_*.py` restent dans leur dossier historique tant qu’une correspondance précise avec `FR-DA-01..11` n’a pas été établie.

Aucun test historique ne doit être supprimé ou modifié simplement pour rendre les nouveaux tests verts. Les tests v2 sont écrits indépendamment dans `tests/*/processing/`.

---

## 8. Organisation du code et des tests

```text
kadi/
└── processing/
    ├── __init__.py
    └── clean.py

tests/
├── unit/
│   └── processing/
│       └── test_clean.py
├── property/
│   └── processing/
│       └── test_clean_properties.py
└── security/
    └── processing/
        └── test_clean_security.py
```

Règles :

- Conserver la convention `unit/`, `property/`, `security/` au singulier, conformément à l’arborescence existante.
- Créer les dossiers uniquement avec des tests réels ; ne pas déposer de répertoires vides.
- Garder les fixtures propres à `processing` dans `tests/unit/processing/conftest.py` ou dans un `conftest.py` commun si plusieurs catégories les partagent réellement.
- Ne pas importer `Cleaner` ni les fixtures de `tests/test_kidas`.
- Ne pas créer un module `_common.py` tant qu’une responsabilité partagée par au moins deux sous-modules n’est pas démontrée.
- Les tests traversant `io` et `processing` sont des tests d’intégration (`tests/integrations/io_processing/`) et ne sont pas nécessaires pour valider les fonctions pures de T7. Ils seront écrits lorsque le flux complet UC-1 sera implémenté.

### 8.1 Détecteur de portée CI

Le script `scripts/ci_detect_quality_scope.py` reconnaît actuellement les préfixes `tests/unit/`, `tests/property/`, `tests/security/` et `tests/integration/` (singulier), tandis que le plan de Phase 3 utilise `tests/integrations/` (pluriel) pour les scénarios intégrés.

T7 doit :

1. vérifier que les tests sous `tests/unit/processing/`, `tests/property/processing/` et `tests/security/processing/` déclenchent les vérifications attendues ;
2. ajouter une reconnaissance de `tests/integrations/` en conservant temporairement l’ancien préfixe si les tests historiques en dépendent ;
3. ajouter des tests unitaires au détecteur pour les deux conventions, ou migrer explicitement l’ancien chemin si cela est approuvé ;
4. confirmer que le module `kadi.processing` nouvellement enregistré dans le registre fournit les cibles Mypy, Ruff et tests pertinentes.

Ne pas modifier le workflow CI pour contourner le détecteur ; corriger le mapping et ses tests.

---

## 9. Stratégie de tests

Chaque exigence T7 doit être reliée à au moins un test portant `@pytest.mark.requirement("FR-DA-xx")`. Les tests doivent vérifier le résultat, pas seulement l’absence d’exception.

### 9.1 Tests unitaires

| Fonction / type | Cas minimum à couvrir | Exigence |
|---|---|---|
| `drop_duplicates` | `subset=None`, subset valide, subset absent, `keep=first`, `last`, `False`, lignes toutes identiques, index non consécutif, DataFrame vide, argument invalide, non-mutation. | FR-DA-01, FR-DA-02 |
| `impute` | Moyenne, médiane, `ffill`, `drop`, plusieurs colonnes, colonnes explicites non numériques, colonnes absentes, aucune valeur manquante, colonne entièrement manquante, première valeur manquante, index préservé, DataFrame vide, compteurs. | FR-DA-03, FR-DA-04 |
| `drop_outliers` | IQR, z-score, MAD, seuil par défaut et explicite, ligne normale, outlier connu, plusieurs colonnes, valeurs manquantes, `±inf`, colonne constante, MAD nul, aucune colonne numérique, DataFrame vide, partition sans perte, non-mutation. | FR-DA-05, FR-DA-06, FR-DA-07 |
| `parse_dates` | ISO date, datetime sans fuseau, datetime avec offset, conversion UTC, format explicite, valeur invalide vers `NaT`, valeur manquante, colonne absente, colonne invalide, DataFrame vide, index préservé. | FR-DA-08, CC-12 |
| `normalize_text` | Trim, casse lower/upper/title, accents, caractère non latin, chaîne vide, valeurs manquantes, colonnes multiples, options invalides, colonne incompatible, DataFrame vide. | FR-DA-09 |
| `strip_chars` | Ponctuation, chiffres, lettres, caractère autorisé par `keep`, accents, Unicode, espaces selon D5, chaînes vides, valeurs manquantes, colonnes absentes, DataFrame vide. | FR-DA-10 |
| `clean` | Étapes seules et combinées, ordre fixe, options désactivées, déduplication par défaut, compteurs, colonnes communes entre étapes, erreur de configuration, DataFrame vide, rapport figé, `to_dict()`. | FR-DA-11 |

### 9.2 Tests de propriétés Hypothesis

Les propriétés doivent rester bornées et reproductibles. Elles ne doivent pas générer des DataFrames démesurés ni dépendre du réseau, de l’heure réelle ou d’un fichier externe.

Propriétés minimales :

- `drop_duplicates` ne crée jamais de ligne et son compteur égale exactement `len(input) - len(output)`.
- `drop_duplicates` respecte `keep` et conserve l’ordre relatif des lignes conservées.
- `impute` ne modifie jamais les cellules non manquantes des colonnes ciblées, sauf transformation explicitement prévue ; les résultats des stratégies mean/median sont reproductibles.
- `ffill` ne remplit jamais une valeur manquante avant la première valeur non manquante de sa colonne.
- `drop_outliers` partitionne exactement les lignes d’entrée, sans perte ni duplication ; les index des deux sorties permettent de retrouver les lignes sources.
- Une valeur manquante ne déclenche jamais, à elle seule, une exclusion comme outlier (`FR-DA-07`).
- Le DataFrame d’entrée reste égal à sa copie témoin après chaque fonction, y compris pour les DataFrames avec index non trivial, dtypes nullable et objets imbriqués utilisés dans les tests.
- `parse_dates` produit des datetime UTC pour les valeurs parseables et `NaT` pour les valeurs invalides.
- `normalize_text` conserve la nullité et est idempotente pour une configuration donnée (`fn(fn(df)) == fn(df)` sur les colonnes concernées).
- `strip_chars` ne produit que des caractères autorisés par la règle approuvée en D5.
- `clean` est déterministe : mêmes entrées et mêmes paramètres donnent mêmes données et même rapport.

### 9.3 Tests de sécurité et d’architecture

- Importer `kadi.processing` et `kadi.processing.clean` dans un sous-processus propre sans lecture de fichier, écriture, accès réseau ou initialisation de configuration.
- Vérifier par AST ou import-linter que `clean.py` ne dépend d’aucun module interne interdit (`kadi.kidas`, `kadi.cache`, `kadi.config`, `kadi._http`, `kadi._types`, etc.).
- Vérifier l’absence de `pickle`, `eval`, `exec`, `marshal` ou mécanisme de désérialisation non approuvé dans le nouveau module.
- Vérifier que les journaux n’exposent ni valeurs de cellules, ni DataFrames entiers, ni contenu sensible fourni par l’appelant.
- Vérifier qu’aucun alias v1.x ni `__getattr__` de compatibilité n’est introduit.
- Vérifier les exports `__all__` exacts du sous-ensemble T7.

### 9.4 Non-mutation approfondie

`DataFrame.copy(deep=True)` ne duplique pas nécessairement les objets Python mutables contenus dans des cellules `object`. Les tests ne doivent donc pas se limiter à `df.equals(snapshot)` : ils doivent inclure au moins une colonne objet contenant une liste ou un dictionnaire, puis vérifier que les objets imbriqués de l’entrée n’ont pas été modifiés ni mutés par alias dans le résultat.

Si une fonction ne modifie pas les objets imbriqués, elle peut en conserver une référence lorsque le contrat le permet ; si elle les transforme, elle doit construire des objets indépendants. Ne pas entreprendre une copie profonde générale coûteuse sans démontrer qu’elle est nécessaire et compatible avec les types DataFrame pris en charge.

---

## 10. Gestion des erreurs, logs et validation

- Utiliser les exceptions v2 de `kadi.errors`, principalement `ValidationError` pour les arguments et `DataError` lorsqu’un contenu de données est incompatible avec l’opération.
- Ne pas importer `CleanError` depuis `kadi.exceptions`.
- Nommer précisément `ValidationError.argument` (`df`, `subset`, `columns`, `keep`, `strategy`, `method`, `threshold`, `date_format`, `case`, `strip_accents`, `keep` selon les arguments concernés et le contrat ratifié).
- Refuser les valeurs booléennes là où un nombre réel est attendu, notamment les seuils.
- Les seuils numériques doivent être finis ; les valeurs `NaN`, `+inf` et `-inf` ne doivent pas être acceptées comme paramètres.
- Valider les colonnes avant transformation : type des noms, présence, absence de doublons dans la sélection et compatibilité avec l’opération.
- Ne pas laisser une colonne incompatible être silencieusement ignorée.
- Ne pas intercepter `Exception` de manière large pour convertir une erreur de programmation en résultat partiel.
- Les valeurs de DataFrame ne doivent pas être incorporées dans les messages d’erreur ni dans les logs.
- Les fonctions de nettoyage sont déterministes et ne doivent pas utiliser d’horloge, d’aléatoire non injecté ou de réseau.

---

## 11. Séquence d’exécution

### T7.0 — Préparation de la branche et activation qualité

1. Vérifier le statut de la PR #336 et relever le SHA réel de `refactor/v2.0.0`.
2. Ne pas prendre `ea1af123` comme SHA de base : il s’agit de la tête de la branche de la PR T6 au moment de la préparation.
3. Créer une branche T7 depuis le HEAD effectif de `refactor/v2.0.0` (nom proposé : `feat/processing-clean`).
4. Vérifier les décisions G5 et le statut accepté des contrats `processing-contracts.md` et `dataframe-contracts.md`.
5. Exécuter les tests de baseline nécessaires ; enregistrer les résultats et les éventuelles défaillances préexistantes.
6. Ajouter `kadi.processing` au registre avec ses chemins de production, les dépendances autorisées, ses cibles Mypy et ses tests ; le statut passe à `in_progress` selon le schéma du registre.
7. Laisser `kadi.kidas` présent et classé comme module legacy en migration ; ne pas le déclarer supprimé ni intégré.
8. Vérifier et corriger le détecteur de portée CI pour les nouveaux chemins de test.

**Sortie :** branche et baseline identifiées, module enregistré, portée CI testée, aucun changement fonctionnel.

### T7.1 — Package et modèles

1. Créer `kadi/processing/` et son `__init__.py`.
2. Créer `clean.py` avec imports minimaux, docstring de module, `__all__` local et fonctions publiques prévues.
3. Définir `CleaningReport` et `OutlierResult` comme dataclasses `frozen=True, slots=True`.
4. Implémenter `CleaningReport.to_dict()` avec un nouveau dictionnaire et des valeurs sérialisables.
5. Mettre en place les helpers privés de validation seulement si plusieurs fonctions en ont réellement besoin.
6. Ne pas importer `kadi.io` dans `clean.py` et ne pas introduire d’infrastructure de cache ou de pipeline.

**Sortie :** package importable sans effet de bord, modèles typés, exports T7 exacts.

### T7.2 — Suppression des doublons

1. Implémenter `drop_duplicates`.
2. Valider le DataFrame, `subset` et `keep`.
3. Préserver l’index, l’ordre, les dtypes et le DataFrame d’entrée.
4. Retourner le DataFrame transformé et le compte exact de lignes retirées.
5. Traiter les cas vides et `keep=False`.
6. Ajouter tests unitaires, propriétés et marqueurs FR-DA-01/02.

**Sortie :** FR-DA-01 et FR-DA-02 couverts.

### T7.3 — Imputation

1. Implémenter `impute` avec les quatre stratégies contractuelles.
2. Valider les colonnes et les types numériques avant l’opération.
3. Appliquer `ffill` uniquement vers l’avant, sans `bfill`.
4. Préserver l’index pour les stratégies qui conservent les lignes ; préserver les labels des lignes restantes pour `drop`.
5. Définir les compteurs selon la décision D1.
6. Couvrir les colonnes entièrement nulles, les colonnes non numériques et les DataFrames vides.
7. Ajouter tests unitaires et propriétés FR-DA-03/04.

**Sortie :** FR-DA-03 et FR-DA-04 couverts, sans conversion implicite.

### T7.4 — Détection et partition des outliers

1. Ratifier D2 et les règles liées aux valeurs infinies avant de figer les fixtures.
2. Implémenter les méthodes IQR, z-score et MAD selon les formules ratifiées.
3. Calculer un masque déterministe et partitionner le DataFrame sans perte.
4. Préserver les valeurs manquantes conformément à FR-DA-07.
5. Retourner des DataFrames indépendants dans `OutlierResult`.
6. Ajouter des tests numériques aux seuils exacts, cas de dispersion nulle, valeurs non finies et colonnes multiples.
7. Ajouter tests Hypothesis pour l’invariant de partition et la conservation des valeurs manquantes.

**Sortie :** FR-DA-05, FR-DA-06 et FR-DA-07 couverts.

### T7.5 — Conversion des dates

1. Ratifier le comptage D6 et les règles de validation des colonnes.
2. Implémenter `parse_dates` avec conversion UTC.
3. Utiliser `pd.NaT` pour les valeurs invalides ; préserver les valeurs manquantes.
4. Préserver l’index et les colonnes non ciblées.
5. Tester les dates naïves, timezone-aware, offsets et formats explicites.
6. Ajouter tests FR-DA-08 et CC-12.

**Sortie :** FR-DA-08 couvert et aucun datetime naïf en sortie.

### T7.6 — Normalisation du texte et suppression de caractères

1. Ratifier D4 et D5.
2. Implémenter `normalize_text` sans conversion arbitraire des colonnes non textuelles et sans perte de caractères non latins.
3. Implémenter `strip_chars` selon l’ensemble de caractères autorisés.
4. Préserver toutes les représentations de valeurs manquantes.
5. Tester l’idempotence, l’Unicode, les accents, les espaces, les chaînes vides et `keep`.
6. Ajouter tests FR-DA-09 et FR-DA-10.

**Sortie :** FR-DA-09 et FR-DA-10 couverts.

### T7.7 — Orchestration `clean` et rapport

1. Implémenter l’orchestration en réutilisant les fonctions publiques/pures ; ne pas dupliquer leur logique.
2. Respecter strictement l’ordre contractuel.
3. Valider les options avant le début des transformations.
4. Construire un `CleaningReport` complet à partir des retours de chaque étape.
5. Tester les étapes isolées, toutes les étapes combinées et les options désactivées.
6. Vérifier la cohérence des compteurs entre opérations unitaires et rapport agrégé.
7. Ajouter doctests et tests FR-DA-11.

**Sortie :** `clean` est déterministe, non mutant, ordonné et traçable.

### T7.8 — Qualité, documentation et clôture

1. Compléter la matrice exigence/test pour FR-DA-01 à FR-DA-11.
2. Exécuter les tests unitaires, propriétés, sécurité et doctests de T7.
3. Exécuter Ruff lint, Ruff format, Mypy strict et import-linter.
4. Vérifier les imports interdits et l’absence d’effets de bord.
5. Atteindre au moins 90 % de couverture lignes et branches sur `kadi.processing.clean`.
6. Exécuter la suite pertinente sur Python 3.12, 3.13 et 3.14 en CI.
7. Vérifier que les changements de test et de code déclenchent les bons contrôles incrémentaux.
8. Mettre à jour le registre et le rapport de migration avec les résultats réels ; promouvoir le module uniquement après revue et CI réussies.
9. Remplir la fiche de clôture T7 et documenter les réserves restantes.

**Sortie :** T7 peut être soumis à revue. La fermeture de T7 n’emporte pas celle de T8, T9, T10 ni de la Phase 3.

---

## 12. Traçabilité exigences / tests

| Exigence | Fonction | Preuve attendue |
|---|---|---|
| FR-DA-01 | `drop_duplicates` | Cas `subset`, `keep`, conservation de l’ordre et des index. |
| FR-DA-02 | `drop_duplicates` | Compteur exact du nombre de lignes supprimées. |
| FR-DA-03 | `impute` | Tests pour mean, median, ffill et drop. |
| FR-DA-04 | `impute` | Colonne non numérique explicitement demandée rejetée pour mean/median. |
| FR-DA-05 | `drop_outliers` | Valeurs de référence pour IQR, z-score et MAD. |
| FR-DA-06 | `drop_outliers` | Partition des lignes conservées/exclues sans perte ni réordonnancement. |
| FR-DA-07 | `drop_outliers` | Valeurs manquantes jamais classées comme outliers ; propriété Hypothesis. |
| FR-DA-08 | `parse_dates` | UTC, format mixte/explicite et invalides convertis en `NaT`. |
| FR-DA-09 | `normalize_text` | Trim, accents Unicode, casse et préservation des nulls. |
| FR-DA-10 | `strip_chars` | Conservation des caractères autorisés par la règle ratifiée. |
| FR-DA-11 | `clean` | Ordre fixe, options activées, compteurs et rapport. |
| CC-02 | Toutes | Comportement des DataFrames vides, validation avant retour. |
| CC-03 | Toutes | Arguments invalides et nom de l’argument dans `ValidationError`. |
| CC-11 / CC-13 | Interface | Les transformations de nettoyage ne normalisent pas spontanément les noms de colonnes ou les unités ; elles préservent les noms reçus. |
| CC-12 | `parse_dates` | UTC pour dates naïves et dates avec fuseau. |

Aucune exigence ne doit être marquée « couverte » sur la seule présence d’un test portant son marqueur. La preuve doit vérifier effectivement le comportement attendu.

---

## 13. Contrôles de qualité et critères d’acceptation T7

### 13.1 Fonctionnel

- [ ] Les sept fonctions publiques de nettoyage sont implémentées selon les signatures acceptées.
- [ ] `CleaningReport` et `OutlierResult` sont conformes aux dataclasses du contrat.
- [ ] L’ordre de `clean` est fixe et les opérations optionnelles sont correctement activées/désactivées.
- [ ] Les décisions D1–D7 applicables sont ratifiées et documentées.
- [ ] Les erreurs de validation utilisent `kadi.errors`, sans `CleanError` v1.
- [ ] Les DataFrames vides sont traités comme décrit dans `dataframe-contracts.md` §2.9.

### 13.2 Qualité des données

- [ ] Aucune fonction ne mute son DataFrame d’entrée.
- [ ] Index, ordre des lignes, dtypes et colonnes non ciblées sont préservés selon le contrat.
- [ ] Les valeurs manquantes ne sont pas remplacées ou interprétées implicitement.
- [ ] Les valeurs manquantes ne deviennent jamais des outliers.
- [ ] Les sorties de dates sont timezone-aware UTC.
- [ ] Les transformations Unicode n’effacent pas des caractères non visés.
- [ ] Les rapports sont cohérents avec les transformations réellement appliquées.

### 13.3 Architecture et sécurité

- [ ] `kadi.processing` n’importe que les modules internes autorisés.
- [ ] Aucun import de `kadi.kidas`, de `kadi.cache`, de `kadi._http` ou de `kadi._types` dans `clean.py`.
- [ ] Aucun I/O, réseau, cache ou chargement de configuration à l’import ou à l’exécution des fonctions de nettoyage.
- [ ] Aucun pickle, mécanisme de désérialisation ou alias de compatibilité v1.x.
- [ ] Aucun contenu de DataFrame dans les logs ou les erreurs.

### 13.4 Tests et outillage

- [ ] Tous les marqueurs FR-DA-01 à FR-DA-11 ont une couverture probante.
- [ ] Tests unitaires, propriétés, sécurité et doctests passent.
- [ ] Couverture lignes et branches de `kadi.processing.clean` ≥ 90 %.
- [ ] Ruff lint et format passent sans nouvelle exception de configuration.
- [ ] Mypy strict passe sur le module et les tests typés concernés.
- [ ] Import-linter passe sans relâcher les contrats de couches.
- [ ] Tests CI Python 3.12, 3.13 et 3.14 réussis.
- [ ] Le détecteur de portée CI couvre les chemins de tests réellement utilisés.
- [ ] Le registre qualité indique le statut réel et les cibles de test/Mypy sont exactes.

### 13.5 Gouvernance

- [ ] Aucun fichier de référence gelé `tests/reference/` n’a été modifié.
- [ ] Aucun fichier legacy n’a été supprimé ou réécrit pour faire passer les tests T7.
- [ ] `kadi.kidas` et ses tests restent présents jusqu’à la migration complète et validée.
- [ ] Toute évolution d’un contrat accepté dispose d’une DC approuvée.
- [ ] La PR T7 a été revue ; aucun contrôle bloquant n’a été ignoré.

---

## 14. Risques et mesures de maîtrise

| Risque | Conséquence | Mesure |
|---|---|---|
| Reproduire l’état mutable de `Cleaner` | Résultats dépendants de l’ordre d’appel et effets de bord | API fonctionnelle ; tests de non-mutation et d’idempotence. |
| Reproduire `ffill().bfill()` | Création artificielle de valeurs initiales | Ffill strict vers l’avant, test de tête de série manquante. |
| Perdre des caractères Unicode | Corruption des noms de cultures, marchés ou localités | Décomposition Unicode et suppression uniquement des marques diacritiques ; tests non latins. |
| Calcul statistique instable | Faux positifs d’outliers, erreurs sur colonnes constantes ou infinies | Formules et cas limites ratifiés, tests numériques et propriétés. |
| Rapport incomplet ou incohérent | Audit impossible des opérations | Distinguer cellules imputées, lignes supprimées et dates parsées ; fermer D1/D6. |
| Index réinitialisé lors d’un filtrage | Perte de traçabilité des lignes exclues | Préserver les labels d’origine ; tests index non trivial et dupliqué. |
| `copy(deep=True)` utilisé comme garantie universelle | Mutation indirecte d’objets imbriqués | Tests spécifiques aux objets `object` et stratégie de copie adaptée. |
| Détecteur CI ignorant les tests d’intégration au pluriel | Contrôles incrémentaux incomplets | Corriger le préfixe, conserver la compatibilité nécessaire et tester le détecteur. |
| Migration prématurée de `kadi.kidas` | Régression des consommateurs legacy | Limiter T7 au nouveau module et garder tous les anciens fichiers. |

---

## 15. Passage au lot suivant

Lorsque T7 est validé :

- `kadi.processing.clean` est disponible et peut être utilisé par les lots suivants ;
- `kadi.processing.validate` relève de T8 ;
- `kadi.processing.normalize` et `kadi.processing.crops` relèvent de T9, avec la partie tables natives toujours soumise à G4 / DE-3 ;
- `kadi.processing.pipeline` et son port de cache relèvent de T10, conformément à ADR-0008 ;
- la suppression de `kadi.kidas` reste réservée à la migration complète, après inventaire des consommateurs et validation des remplaçants.

T7 seul ne valide pas UC-1 de bout en bout, UC-7, UC-10, la couverture globale de `kadi.processing` ni la clôture de la Phase 3.

---

## 16. Fiche de clôture T7 (fusionné dans `refactor/v2.0.0`, PR #338)

**Statut :** Fusionné dans `refactor/v2.0.0` (PR #338, commit `983974d88dea7ea0bfe08f8fe8f67ea099de941a`).

| Élément | Résultat / preuve |
|---|---|
| SHA réel de départ `refactor/v2.0.0` | `ce5ae50c7d4b60f173cf9bd14afa1eb6e4df2e5f` (merge PR #337 après PR #336 `44e9fb3`) |
| État de fusion T6 / PR #336 | Fusionnée (`44e9fb3`) ; PR #337 également fusionnée (`ce5ae50`) |
| Branche T7 et SHA initial | `feat/processing-clean` depuis `ce5ae50` (`1f36998` -> `0d2efdc` -> correctif chevauchement `date_columns`) |
| PR T7 | PR #338 (`https://github.com/delsDin/kadipy/pull/338`, `feat/processing-clean` -> `refactor/v2.0.0`) |
| Décisions D1–D7 | Ratifiées par le mainteneur (D1 Option B `rows_dropped_by_imputation: int = 0` ; D2–D7 Option A) et inscrites dans `docs/specifications/contracts/processing-contracts.md` §§2 et 3.1 |
| `drop_duplicates` / FR-DA-01/02 | Livré dans `kadi/processing/clean.py`, index/ordre préservés, isolation profonde de tous objets mutables imbriqués (y compris `tuple` contenant `list`/`dict`) vérifiée |
| `impute` / FR-DA-03/04 | Livré (`mean`, `median`, `ffill` strict sans `bfill`, `drop`), élargissement sûr de `Int64` vers `Float64`, préservation des labels de colonnes non-`str`, rejet explicite non-numérique/booléen |
| `drop_outliers` / FR-DA-05/06/07 | Livré (`iqr`, `zscore` `ddof=0`, `mad` `1.4826`, `±inf` conforme `dataframe-contracts.md` §2.6, préservation des labels de colonnes non-`str`, nulls jamais exclus vérifié par Hypothesis) |
| `parse_dates` / FR-DA-08 | Livré (UTC timezone-aware, formats mixtes + explicites, invalides vers `NaT`) |
| `normalize_text` / FR-DA-09 | Livré (`NFKD` sans perte non-latine, titre Unicode idempotent `_unicode_title` vérifié sur 24 576 cas dont `İ`, `ǰ`, `¸`, rejet colonnes non-texte) |
| `strip_chars` / FR-DA-10 | Livré (`isalnum()` Unicode + `keep`, espaces retirés sauf si dans `keep`) |
| `clean` / `CleaningReport` / FR-DA-11 | Livré (validation préalable complète incluant types numériques et rejet des chevauchements `date_columns` avec `impute_columns`/`outlier_columns` avant toute étape, ordre fixe 5 étapes, `CleaningReport` figé/slotted avec `rows_dropped_by_imputation` et `to_dict()` JSON-safe) |
| Tests unitaires | `tests/unit/processing/test_clean.py` (20 tests) |
| Tests Hypothesis | `tests/property/processing/test_clean_properties.py` (7 propriétés) |
| Tests sécurité / import-linter | `tests/security/processing/test_clean_security.py` (3 tests : sous-processus, AST, non-fuite) + `lint-imports` 5/5 contrats (53 fichiers, 107 dépendances) |
| Doctests | 7 doctests dans `kadi/processing/clean.py` passés |
| Ruff / format | `ruff check`, `ruff format --check` (7 fichiers) et `C901 <= 10` : 0 erreur |
| Mypy strict | `mypy kadi/processing` et `mypy --strict kadi/processing` (2 fichiers) : 0 erreur |
| Couverture lignes + branches `kadi.processing.clean` | **99 %** (`kadi/processing/__init__.py` 100 %, `clean.py` 99 %, 400 instructions, 158 branches) |
| Tests ciblés + suite complète | Ciblés + doctests + scope CI : `53 passed in 2.17s` ; suite complète `.kadi_venv` (Python 3.14.4) : `990 passed, 1 skipped, 4 deselected in 43.80s` (+31 tests) |
| CI Python 3.12 / 3.13 / 3.14 | Sur `0d2efdc` : 16/16 check runs `completed` / `success` (`CodeQL`, `Analyze (python)`, `Analyze (actions)`, `Gitleaks`, `quality-gate`, Python 3.12/3.13/3.14, `.xls`) ; nouveau run déclenché sur le commit final |
| Détecteur de portée CI | `tests/integrations/` ajouté dans `scripts/ci_detect_quality_scope.py` ; `tests/test_ci_quality_scope.py` : `16 passed` |
| Registre de migration | `kadi.processing` enregistré au statut `in_progress` dans `module-migration-registry.json` (`internal_dependencies: ["kadi.core"]` effectif en T7) et `module-migration-status.md` (T8-T10 restants) |
| Réserves restantes / DC | Aucune nouvelle dépendance (`uv.lock` inchangé, `uv lock --check` OK) ; `kadi.kidas` et `tests/reference/` intacts |
| Approbation du mainteneur | Décisions D1-D7 et outillage approuvées ; PR #338 fusionnée dans `refactor/v2.0.0` (`983974d`) |

**T7 ne peut être déclaré terminé qu’après vérification des critères du §13, revue du code et validation des contrôles CI applicables.**

---

## 17. Première séquence opérationnelle

1. Vérifier l’état de PR #336 et relever le HEAD de `refactor/v2.0.0` ; ne pas supposer que `ea1af123` est intégré.
2. Créer `feat/processing-clean` depuis le HEAD réel de la branche cible.
3. Relire les §§2.3, 2.4, 2.5, 2.8 et 2.9 de `dataframe-contracts.md` ainsi que le §3.1 de `processing-contracts.md`.
4. Fermer D1 à D7 et obtenir une approbation pour toute évolution du contrat public.
5. Mettre à jour le registre de migration et vérifier la portée CI.
6. Implémenter les fonctions primitives une par une, puis l’orchestrateur `clean`.
7. Ajouter les tests unitaires, propriétés et sécurité avec leurs marqueurs d’exigences.
8. Exécuter les contrôles qualité localement, ouvrir la PR T7, puis compléter la fiche de clôture à partir des résultats réels.

**Aucune suppression de `kadi.kidas`, aucune modification de `tests/test_kidas/` et aucune migration de `kadi/_sources/` ne doivent être engagées dans T7.**
