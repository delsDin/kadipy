# T3 — Plan d’implémentation de `kadi.io.excel`

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 |
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| Phase | 3 — `kadi.io` et `kadi.processing` |
| Tâche | T3 — `kadi.io.excel` |
| Statut | Implémentation, correctifs de revue et CI PR #333 (`81b077a`) vérifiés ; ajout du job CI `tests-xls` en cours de validation avant fusion |
| Environnement de référence | `.kadi_venv` |
| Plan parent | `01-plan-implementation-io-processing.md` |
| Tâche précédente | T2 — `kadi.io.csv` |
| Plan précédent | `04-plan-t2-kadi-io-csv.md` |
| Base documentaire T1 | PR [#332](https://github.com/delsDin/kadipy/pull/332), fusionnée dans `refactor/v2.0.0` — commit `313d99280651b2a990eae3250ff8db1738be989d` |
| Base d’implémentation T2 | PR [#331](https://github.com/delsDin/kadipy/pull/331), fusionnée dans `refactor/v2.0.0` — commit `863a9a3b57b2beaa5fd88058b97e689f49e54541` |

> **Règle de T3 : implémenter le contrat Excel v2, pas reproduire `ExcelSource`.** Le lot livre trois fonctions publiques indépendantes (`list_sheets`, `read_excel`, `write_excel`). La classe historique et ses comportements ne constituent ni une API à conserver ni une garantie de compatibilité.

> **Règle de gouvernance :** les clarifications Excel de la PR #332 sont normatives. Le présent plan organise leur implémentation et leurs preuves ; il ne peut pas modifier leurs sémantiques. Toute ambiguïté découverte en cours de réalisation doit être consignée et clarifiée avant d’être transformée en comportement public.

---

## 1. Objectif

Implémenter et valider `kadi.io.excel` conformément aux exigences `FR-IO-10` à `FR-IO-15`, au contrat public de `docs/specifications/contracts/io-contracts.md`, au contrat tabulaire de `docs/specifications/contracts/dataframe-contracts.md` et aux décisions de T1.

Les signatures publiques sont déjà fixées. Elles ne doivent pas être élargies avec des paramètres pandas supplémentaires ou un `**kwargs`.

```python
import os
from collections.abc import Sequence
from typing import Literal

import pandas as pd


type PathInput = str | os.PathLike[str]


def list_sheets(path: PathInput) -> tuple[str, ...]: ...


def read_excel(
    path: PathInput,
    *,
    sheet: str | int = 0,
    header: int | Literal["auto"] = "auto",
    fill_merged_cols: Sequence[str] | None = None,
) -> pd.DataFrame: ...


def write_excel(
    data: pd.DataFrame,
    path: PathInput,
    *,
    sheet: str = "Sheet1",
    index: bool = False,
    create_parents: bool = True,
) -> Path: ...
```

À la clôture de T3, un utilisateur doit pouvoir :

1. obtenir les noms des feuilles d’un classeur `.xlsx` ou `.xls` avec `list_sheets()` ;
2. lire une feuille par son nom ou son indice 0-based avec `read_excel()` ;
3. laisser le lecteur détecter automatiquement l’en-tête selon l’heuristique déterministe du contrat, ou fournir explicitement son indice ;
4. préserver les noms de colonnes bruts, y compris les noms vides, les espaces et les doublons, sans les normaliser ;
5. obtenir un `DataFrame` doté d’un nouveau `RangeIndex` et respectant les sémantiques des valeurs manquantes ;
6. propager les valeurs uniquement dans les véritables plages fusionnées `.xlsx`, sans remplissage global des cellules vides ;
7. lire `.xls` lorsque l’extra optionnel `xls` est installé, et recevoir `ConfigurationError(key="xlrd", extra="xls")` lorsqu’il manque ;
8. écrire un classeur `.xlsx` déterministe, sans mutation du DataFrame fourni, et récupérer le chemin résolu ;
9. recevoir les exceptions publiques KadiPy prévues, jamais les exceptions brutes des moteurs Excel.

Le lecteur et le writer restent indépendants des classes historiques `ExcelSource`, des consommateurs métier et de `kadi.processing`.

## 2. Références normatives

La priorité d’application est la suivante. Les documents présents dans `refactor/v2.0.0` après fusion des PR T1 et T2 prévalent sur les plans de travail et les comportements historiques.

1. `docs/specifications/EXIGENCE.md` — exigences `FR-IO-10..15` et exigences transverses concernées (`CC-01`, `CC-03`, `CC-07`, `CC-11`, `CC-14`).
2. `docs/specifications/CORE-CONTRACTS.md` — frontières d’import, hiérarchie des exceptions et exigences du socle.
3. `docs/specifications/contracts/io-contracts.md` — **source normative des signatures, formats, détection de l’en-tête, cellules fusionnées, écriture et erreurs Excel**.
4. `docs/specifications/contracts/dataframe-contracts.md` — préservation des noms de colonnes, `RangeIndex`, valeurs manquantes et non-mutation applicable aux DataFrames.
5. ADR applicables :
   - ADR-0002 — responsabilité fonctionnelle de `kadi.io` ;
   - ADR-0004 — aucune garantie de compatibilité v1.x ;
   - ADR-0006 — anglais dans le code, les docstrings, les commentaires et les messages techniques ;
   - ADR-0009 — chargement paresseux de `xlrd` et extra optionnel `xls`.
6. `docs/audit/phase-3/t0-audit-initial.md` et `docs/audit/quality/module-migration-status.md` — état historique et conventions de migration établis par T0.
7. `docs/process/phase-3/01-plan-implementation-io-processing.md`, `04-plan-t2-kadi-io-csv.md` et le présent plan — séquencement opérationnel, sans pouvoir modifier un contrat normatif.
8. `pyproject.toml`, `uv.lock`, configuration pytest/mypy/Ruff/import-linter, workflows CI et `docs/audit/quality/module-migration-registry.json` — état réel des outils et dépendances sur la branche cible.

Références de livraison :

- [PR #329 — audit T0](https://github.com/delsDin/kadipy/pull/329) ;
- [PR #330 — contrats et décisions T1](https://github.com/delsDin/kadipy/pull/330) ;
- [PR #331 — implémentation CSV T2](https://github.com/delsDin/kadipy/pull/331) ;
- [PR #332 — clarification du contrat Excel](https://github.com/delsDin/kadipy/pull/332), fusionnée avec le commit `313d99280651b2a990eae3250ff8db1738be989d`.

En cas de contradiction entre documents normatifs, ne pas choisir silencieusement : consigner l’écart et obtenir une clarification approuvée avant d’implémenter le comportement concerné.

## 3. Préconditions et portes d’entrée

T3 ne commence son implémentation de production qu’après vérification des points suivants.

### 3.1 Préconditions générales

- [x] T0 est livré par la PR #329.
- [x] T1 et ses contrats/ADR sont fusionnés dans `refactor/v2.0.0`.
- [x] T2 (`kadi.io.csv`) est fusionné par la PR #331 ; `kadi.io` expose déjà `read_csv` et `write_csv`.
- [x] La clarification Excel de T1 est fusionnée par la PR #332 ; les règles `header="auto"`, cellules fusionnées, formats et erreurs sont normatives.
- [x] Relever le SHA réel de `refactor/v2.0.0` au démarrage de T3 et vérifier qu’il contient les commits de fusion #331 et #332 ; ne pas supposer que le SHA de préparation demeure la tête de branche (`313d99280651b2a990eae3250ff8db1738be989d`).
- [x] Vérifier `git status --short`, la branche active et l’absence de modifications étrangères au lot.
- [x] Exécuter la baseline de tests et de qualité sur le SHA courant ; enregistrer les résultats réels avant toute modification. Les résultats historiques de T2 ne remplacent pas cette mesure.
- [x] Vérifier l’existence des chemins de production et de tests utilisés par T2 ; ne créer aucun répertoire vide.
- [x] Relire les signatures de la section 1 et les comparer aux signatures actuellement fusionnées de `io-contracts.md`.
- [x] Vérifier la version installée de `openpyxl` (`3.1.5`), l’extra `xls` existant et le verrouillage de `xlrd<2.0` (`1.2.0`) dans `uv.lock`.
- [x] Prévoir une validation dans deux environnements : environnement standard sans extra `xls`, puis environnement avec `--extra xls`.

### 3.2 Frontière d’architecture

La règle de T1/T2 demeure applicable : **`kadi.io` peut importer `kadi.errors`, et aucun autre module interne `kadi.*`.**

Import interne autorisé depuis `kadi.io.excel` :

- `kadi.errors` uniquement, pour `ConfigurationError`, `DataError`, `SourceUnavailableError` et `ValidationError`.

Imports internes interdits :

- `kadi._http`, `kadi.config`, `kadi.cache`, `kadi._types` ;
- `kadi.processing`, `kadi.weather`, `kadi.market` ;
- `kadi.kidas`, `kadi._sources`, `kadi._utils`, `kadi._legacy`.

Les bibliothèques externes (`pandas`, `openpyxl`, `xlrd`) peuvent être utilisées selon le format et les règles de chargement ci-dessous. Aucun moteur Excel ne doit être chargé ni aucun classeur ouvert au simple import de `kadi` ou `kadi.io`.

### 3.3 Contrat Excel à implémenter

| Sujet | Contrat obligatoire | Preuve attendue |
|---|---|---|
| `list_sheets` | Retourne `tuple[str, ...]` dans l’ordre du classeur ; prend en charge `.xlsx` et `.xls` | Tests sur les deux formats, ordre exact des feuilles |
| Formats de lecture | `.xlsx` via `openpyxl` ; `.xls` via `xlrd` chargé paresseusement | Tests positifs et négatifs, dont dépendance absente |
| Extensions | Toute extension non prise en charge lève `ValidationError(argument="path")` | Tests d’extensions invalides |
| `sheet` | Nom `str` non vide ou indice entier 0-based non négatif ; `bool` refusé ; feuille inconnue ou indice hors limites -> `ValidationError(argument="sheet")` | Tests paramétrés noms, indices, limites et types |
| `header` explicite | `"auto"` ou entier non booléen `>= 0` désignant une ligne existante ; sinon `ValidationError(argument="header")` | Tests `bool`, négatif, hors limites et valide |
| `header="auto"` | Scan indépendant par feuille sur les 15 premières lignes ; score = nombre de cellules non vides ; égalité départagée en faveur de la première ligne ; lignes précédentes ignorées ; fenêtre vide -> `DataError` | Fixtures à en-têtes décalés, égalités, fenêtre de 15 lignes et feuille vide |
| Cellule vide pour la détection | Cellule Excel vide (`None`, `XL_CELL_EMPTY`, `XL_CELL_BLANK`) ou valeur manquante de `dataframe-contracts.md` §2.4 (`None`, `NaN`, `pd.NA`, `NaT`) ; chaîne explicite `""` ou espaces = non vide | Tests distincts des cellules vides, des chaînes explicites et des espaces |
| Colonnes brutes | Préserver les labels de source verbatim : doublons, chaîne vide et espaces ; aucune normalisation `snake_case` ou déduplication implicite | Tests d’en-têtes dupliqués, vides et espacés |
| Résultat tabulaire | Nouveau `RangeIndex(0, n)` ; valeurs manquantes cohérentes avec `dataframe-contracts.md` §2.4 | Assertions exactes des labels, valeurs, dtypes lorsque déterminés et index |
| Cellules fusionnées | Seulement les véritables plages fusionnées de `.xlsx` ; propager la cellule supérieure gauche uniquement dans les cellules de cette plage ; aucun `ffill` global | Classeur fixture avec vraies fusions et cellules vides ordinaires adjacentes |
| `fill_merged_cols=None` | Traiter toutes les plages fusionnées `.xlsx` par coordonnées, même si les noms de colonnes sont dupliqués | Test avec en-têtes dupliqués et fusion réelle |
| `fill_merged_cols` explicite | Traiter exclusivement les colonnes listées ; nom absent ou correspondant à plusieurs colonnes dupliquées -> `ValidationError(argument="fill_merged_cols")` ; autres colonnes inchangées | Tests de restriction, nom absent et nom dupliqué |
| Fusions `.xls` | `None` ne déclenche aucune propagation ; toute séquence non vide déclenche `ValidationError(argument="fill_merged_cols")` | Tests avec extra `xls` installé |
| Écriture | `.xlsx` uniquement via `openpyxl` ; `.xls` et toute autre extension -> `ValidationError(argument="path")` | Tests de sortie et de rejet des extensions |
| Paramètres writer | `data` doit être un `DataFrame` ; `sheet` non vide ; `index` et `create_parents` booléens ; validations avant effet de bord | Tests des types et ordre des validations |
| Chemins writer | Création des parents si `create_parents=True` ; parent absent si `False` -> `SourceUnavailableError` ; retour `Path(path).resolve()` | Tests `tmp_path`, création/non-création et chemin résolu |
| Non-mutation | `write_excel` ne modifie pas le DataFrame fourni | Snapshot avant/après, colonnes et dtypes inchangés |
| Erreurs | Source absente/inaccessible -> `SourceUnavailableError` ; classeur illisible/corrompu ou scan d’en-tête vide -> `DataError` ; argument invalide -> `ValidationError` ; `xlrd` manquant pour `.xls` -> `ConfigurationError(key="xlrd", extra="xls")` | Tests de classe, argument/clé et `__cause__` sûr |
| Exceptions de moteur | Aucune exception brute `openpyxl`, `xlrd`, `zipfile` ou pandas ne traverse l’API publique | Tests d’erreurs simulées et classe publique attendue |

### 3.4 Dépendances et extras

L’état de `pyproject.toml` au moment de la préparation est :

- `openpyxl>=3.0` dans les dépendances de base ;
- extra optionnel `xls = ["xlrd<2.0"]` ;
- `xlrd` n’est pas une dépendance de base.

Règles de T3 :

1. Ne pas ajouter de dépendance d’exécution, d’extra ou de version sans demande de changement approuvée.
2. Ne pas déplacer `xlrd` dans les dépendances de base.
3. Ne pas modifier `uv.lock` si les dépendances verrouillées sont déjà cohérentes avec l’extra `xls`.
4. Charger `xlrd` uniquement lors de l’accès à un `.xls` (`list_sheets` ou `read_excel`).
5. Lorsque `xlrd` est absent, lever l’exception publique contractuelle avec `key="xlrd"` et `extra="xls"`, sans laisser remonter `ImportError`.
6. L’écriture `.xls` est hors périmètre, même si une autre bibliothèque de conversion est installée.

## 4. Périmètre

### 4.1 Inclus

- Création de `kadi/io/excel.py`.
- Implémentation de `list_sheets`, `read_excel` et `write_excel` selon les signatures contractuelles.
- Validation de `PathInput`, des extensions, des noms/indices de feuilles, de `header`, de `fill_merged_cols`, de `data`, de `index` et de `create_parents`.
- Lecture `.xlsx` avec `openpyxl` et `.xls` avec `xlrd` optionnel.
- Détection déterministe de l’en-tête automatique dans la fenêtre contractuelle de 15 lignes.
- Préservation exacte des noms de colonnes source et des sémantiques des valeurs manquantes.
- Traitement des plages réellement fusionnées `.xlsx` sans propagation globale.
- Écriture `.xlsx` avec `openpyxl`.
- Traduction des erreurs moteur vers la taxonomie `kadi.errors`.
- Exposition progressive des trois fonctions dans `kadi.io` et à la racine `kadi`, selon la politique acceptée en T1/T2.
- Tests unitaires, propriétés et sécurité lorsqu’ils apportent une preuve utile.
- Adaptation ciblée de `tests/test_root_api.py` pour les nouveaux exports I/O.
- Mise à jour de la documentation d’API, des traces d’exigences, du plan T3 et du registre de migration pour le périmètre réellement livré.

### 4.2 Hors périmètre

T3 ne doit pas :

- implémenter JSON, NetCDF, API HTTPS ou le dispatch générique `write`, `info`, `ping` (T4 à T6) ;
- implémenter `kadi.processing` ou modifier les portes D6/D7/G4 ;
- réintroduire `ExcelSource`, `Source`, `ExcelDataSource` ou tout shim de compatibilité v1.x ;
- supprimer `kadi.kidas`, `kadi.kidas.sources.excel_source` ou les anciens tests Kidas ;
- modifier les consommateurs `kadi.weather`, `kadi.market` ou `scripts/setup_offline_data.py` sans nécessité indépendante et approuvée ;
- convertir ou normaliser les noms de colonnes en `snake_case` ;
- imposer des types métier, unités, devises, dates ou coordonnées ;
- réécrire les datasets et oracles gelés de `tests/reference/` ;
- ajouter l’écriture `.xls` ou la propagation des cellules fusionnées `.xls` ;
- appliquer `ffill`, `bfill` ou une propagation de valeurs aux cellules hors plages fusionnées ;
- ajouter des options pandas comme `dtype`, `converters`, `parse_dates`, `index_col`, `usecols`, `engine_kwargs` ou `**kwargs` non prévues au contrat ;
- modifier les dépendances de base ou l’extra `xls` sans demande de changement approuvée.

### 4.3 Limite sur l’API publique

La surface publique livrée par T3 est limitée à :

- `list_sheets` ;
- `read_excel` ;
- `write_excel`.

Ne pas exposer les helpers privés, les moteurs, les objets workbook ou des classes de source. Ne pas annoncer dans `__all__` les fonctions prévues pour T4 à T6 tant qu’elles ne sont pas implémentées.

## 5. État historique à caractériser — sans le reproduire aveuglément

T0 identifie `kadi/kidas/sources/excel_source.py::ExcelSource` comme l’implémentation historique. Elle expose notamment la lecture et l’écriture `.xlsx`/`.xls`, la liste des feuilles, la détection automatique d’en-tête et le traitement des cellules fusionnées.

Comportements historiques utiles à examiner avant le code :

- `_MAX_HEADER_SCAN_ROWS = 15` ;
- détection d’en-tête par comptage des cellules non nulles ; le commentaire/docstring historique et l’algorithme effectif doivent être distingués ; le contrat v2 retient explicitement le score par nombre de cellules non vides et le départage par première ligne ;
- mémorisation de l’en-tête par feuille ; ce cache d’état ne doit pas être repris sans exigence ;
- `_unmerge` utilise historiquement `df.ffill(axis=0)`, ce qui peut remplir des cellules ordinaires sans lien avec une fusion ; ce comportement est interdit en v2 ;
- lecture `.xls` dépendante de `xlrd` ;
- écriture historique pouvant traiter `.xls` et renvoyer un booléen ; le contrat v2 impose `.xlsx` uniquement et retourne un `Path` ;
- exceptions historiques `ReadError`, `WriteError` et `ConnectError`, à remplacer par les exceptions de `kadi.errors`.

### 5.1 Tableau de caractérisation

| Comportement historique | Risque / écart | Cible T3 |
|---|---|---|
| Objet `ExcelSource` avec état | API orientée objet et état implicite | Fonctions publiques pures et sans état global |
| Détection automatique sur 15 lignes | La règle historique n’est pas entièrement déterministe/documentée | Score = nombre de cellules non vides ; égalité = première ligne |
| Détection mise en cache par feuille | Invalidation et état caché | Détection locale à chaque appel, sans cache global |
| `ffill(axis=0)` après lecture | Modifie des cellules non fusionnées | Propagation confinée aux plages fusionnées `.xlsx` |
| Écriture `.xls` | Dépasse le périmètre du contrat v2 | `.xlsx` seulement |
| Retour booléen du writer | Ne fournit pas le chemin écrit | `Path(path).resolve()` |
| Exceptions moteur/historiques | Couplage à l’ancienne hiérarchie | Traduction vers `kadi.errors` |

### 5.2 Résultat attendu de la caractérisation

Avant de supprimer ou de réécrire une logique, consigner dans la PR T3 :

- les méthodes et comportements de `ExcelSource` effectivement repris ;
- les comportements volontairement abandonnés car contraires au contrat v2 ;
- les tests historiques qui restent des tests de caractérisation et ceux qui ne constituent pas une exigence v2 ;
- l’absence de modification des sources et tests `kadi.kidas` hors du périmètre T3.

## 6. Architecture cible du lot

### 6.1 Responsabilités

`kadi.io.excel` porte uniquement les responsabilités suivantes :

- validation des entrées et résolution du chemin ;
- sélection du moteur en fonction de l’extension ;
- inventaire des feuilles ;
- sélection d’une feuille ;
- détermination de la ligne d’en-tête ;
- construction du DataFrame selon les invariants tabulaires ;
- propagation ciblée des cellules appartenant à de vraies plages fusionnées `.xlsx` ;
- export `.xlsx` ;
- normalisation des erreurs publiques.

Le module ne décide pas des conversions métier et ne connaît ni les pipelines ni les sources météo/marché.

### 6.2 Règles de conception

1. Garder les trois fonctions publiques au niveau module et les helpers privés préfixés `_`.
2. Éviter les classes `*Source`, les singletons, les caches globaux et les états mutables entre appels.
3. Ne pas ouvrir de classeur à l’import du module ; toutes les opérations disque ont lieu dans les fonctions appelées.
4. Ne charger `xlrd` qu’au moment où un fichier `.xls` est effectivement listé ou lu.
5. Ne pas exposer les types internes `openpyxl`/`xlrd` dans les annotations publiques.
6. Préserver les en-têtes bruts sans normalisation ni renommage automatique des doublons. Si l’API pandas choisie renomme les doublons, reconstruire explicitement le `DataFrame` à partir des valeurs et des labels bruts.
7. Appliquer la détection automatique à la feuille sélectionnée uniquement ; ne pas analyser toutes les feuilles avant sélection.
8. Garder la correspondance entre les coordonnées Excel physiques et les positions du DataFrame, notamment après suppression des lignes situées avant l’en-tête.
9. Pour `fill_merged_cols=None`, travailler par coordonnées des plages fusionnées, non par noms de colonnes, afin de traiter correctement les en-têtes dupliqués.
10. Pour `fill_merged_cols` explicite, résoudre chaque nom vers une unique colonne ; absence ou ambiguïté liée aux doublons = `ValidationError`.
11. N’écrire que des fichiers `.xlsx` avec `openpyxl`. Ne pas tenter de trouver un writer `.xls` de remplacement.
12. Valider les arguments avant de créer des répertoires ou de modifier un fichier.
13. Encapsuler les erreurs spécifiques des moteurs dans les exceptions publiques prévues, en préservant un `__cause__` sûr lorsqu’il est utile au diagnostic.

### 6.3 Frontière des moteurs

| Opération | `.xlsx` | `.xls` |
|---|---|---|
| `list_sheets` | `openpyxl` | `xlrd` (extra `xls`, import paresseux) |
| `read_excel` | `openpyxl` | `xlrd` (extra `xls`, import paresseux) |
| `fill_merged_cols=None` | Plages fusionnées réelles par coordonnées | Aucune propagation |
| `fill_merged_cols` non vide | Colonnes listées, noms uniques obligatoires | `ValidationError(argument="fill_merged_cols")` |
| `write_excel` | Écriture `openpyxl` | Extension refusée par `ValidationError(argument="path")` |

Le contrat n’autorise pas à promettre les fusions `.xls` en T3. Toute amélioration future de ce point exigerait une évolution explicite du contrat.

## 7. Déroulement détaillé

### T3.0 — Préparer le lot et relever la baseline

**Actions**

1. Vérifier la branche, `git status --short` et le SHA réel de `refactor/v2.0.0`.
2. Vérifier que les PR #331 et #332 sont fusionnées et que les contrats utilisés correspondent au contenu de la branche cible.
3. Enregistrer le SHA de base T3 dans la fiche de clôture ; la base documentaire connue est le merge commit #332 `313d992`, à confirmer contre la tête réelle.
4. Vérifier les signatures exactes dans `io-contracts.md` et les sémantiques tabulaires dans `dataframe-contracts.md`.
5. Vérifier l’état des extras `openpyxl` et `xls` dans `pyproject.toml` et `uv.lock` ; ne pas modifier ces fichiers à ce stade.
6. Relever les résultats de la suite complète, des tests ciblés et de la qualité sur la base T3 avant tout changement.
7. Confirmer les chemins de tests existants (`tests/unit/io/`, `tests/property/io/`, `tests/security/io/`) et l’absence de module `kadi/io/excel.py` déjà livré.

**Livrable**

Fiche d’entrée T3 consignée dans la PR ou dans la fiche de clôture de ce plan : SHA, versions des contrats, état des dépendances et baseline.

**Condition de sortie**

Les PR T1/T2 sont fusionnées, le contrat Excel de la branche est complet et aucune divergence bloquante n’est identifiée.

### T3.1 — Caractériser `ExcelSource` et les tests historiques

**Actions**

1. Relire `kadi/kidas/sources/excel_source.py` et les tests historiques qui couvrent les feuilles, les en-têtes, les fusions et l’écriture.
2. Relever les comportements utiles, les erreurs historiques et les défauts à ne pas reconduire.
3. Vérifier la borne de scan historique de 15 lignes et l’algorithme effectif de score ; appliquer la règle normative v2 même si le code ou la docstring historique diverge.
4. Identifier la portée exacte du `ffill` historique et préparer des cas de test qui démontrent pourquoi il est interdit.
5. Repérer les fixtures `.xlsx`/`.xls` éventuellement réutilisables sans modifier `tests/reference/`.
6. Ne pas importer `ExcelSource` dans le nouveau module et ne pas migrer ses consommateurs dans T3.

**Livrable**

Table courte de caractérisation dans la PR T3, avec les comportements conservés, remplacés et abandonnés.

**Condition de sortie**

Le comportement v2 est spécifié par les contrats ; aucun comportement historique contradictoire n’est retenu par défaut.

### T3.2 — Créer le module et les primitives de validation

**Exigences principales :** `FR-IO-10`, `FR-IO-11`, `FR-IO-12`, `CC-03`.

**Actions**

1. Créer `kadi/io/excel.py` avec docstring de module, `from __future__ import annotations`, imports typés et `__all__` limité aux trois fonctions publiques.
2. Définir localement le type `PathInput = str | os.PathLike[str]`, comme dans `kadi.io.csv`, sans importer un autre module interne `kadi.*`.
3. Définir les helpers privés de validation du chemin, de l’extension, du nom/indice de feuille, de l’indice d’en-tête et des options d’écriture.
4. Refuser les booléens lorsque le contrat attend un entier (`sheet`, `header`). Ne pas se reposer sur `isinstance(True, int)`.
5. Distinguer les erreurs d’argument (`ValidationError`) des erreurs de source (`SourceUnavailableError`) et de contenu (`DataError`).
6. Valider les extensions prises en charge avant l’appel du moteur ; ne pas convertir silencieusement un format inconnu.
7. Encapsuler les erreurs OS d’ouverture/lecture/écriture dans `SourceUnavailableError(source=str(path))`.
8. Vérifier que les fichiers sont fermés en cas de succès comme d’échec.

**Tests à écrire en même temps**

- `str`, `Path` et `os.PathLike[str]` valides ; chemin vide, type invalide et répertoire ;
- extensions `.xlsx`, `.xls` et extension inconnue ;
- `sheet` par nom, indice, chaîne vide, nom inconnu, booléen, indice négatif et hors limites ;
- `header="auto"`, entier valide, booléen, type invalide, indice négatif et indice au-delà de la dernière ligne ;
- `data` non-DataFrame, `index` et `create_parents` de type invalide.

**Condition de sortie**

La validation est indépendante des moteurs et les erreurs publiques attendues sont testées.

### T3.3 — Implémenter `list_sheets`

**Exigence principale :** `FR-IO-11`.

**Actions**

1. Retourner un tuple immuable contenant les noms des feuilles dans l’ordre du classeur.
2. Utiliser `openpyxl` pour `.xlsx` et `xlrd` pour `.xls`.
3. Charger `xlrd` à la demande uniquement pour `.xls` ; si absent, lever `ConfigurationError(key="xlrd", extra="xls")`.
4. Ne pas charger toutes les données des feuilles pour obtenir leurs noms.
5. Traduire les erreurs de fichier absent, format invalide et classeur corrompu selon la taxonomie contractuelle.
6. S’assurer qu’un appel `.xlsx` ne dépend pas de l’installation de l’extra `xls`.

**Tests déterministes**

- classeur `.xlsx` avec plusieurs feuilles et ordre connu ;
- `.xls` avec extra `xls` installé ;
- `.xls` sans `xlrd`, contrôlé dans un sous-processus ou par blocage d’import ;
- fichier absent, répertoire, classeur corrompu et extension non prise en charge ;
- tuple retourné (et non liste), noms exacts et ordre préservé.

**Condition de sortie**

`list_sheets()` fonctionne sur les deux formats contractuels et n’expose aucune exception de moteur.

### T3.4 — Implémenter la lecture et la sélection de feuille

**Exigences principales :** `FR-IO-10`, `FR-IO-12`.

**Actions**

1. Ouvrir uniquement la feuille sélectionnée, par son nom ou son indice 0-based.
2. Valider `sheet` avant la lecture ; les booléens ne sont jamais des indices.
3. Préserver les noms de colonnes bruts, y compris les doublons, les noms vides et les chaînes composées d’espaces.
4. Garantir un nouveau `RangeIndex(0, n)` sur le DataFrame retourné.
5. Conserver les valeurs vides et les valeurs textuelles selon `dataframe-contracts.md` §2.4 ; ne pas appliquer une conversion implicite qui transforme `""` ou les espaces en valeurs manquantes.
6. Ne pas normaliser les noms avec `snake_case_columns`, ne pas dédupliquer les labels et ne pas restaurer un index historique.
7. Vérifier le comportement sur `.xlsx` et `.xls` ; le second nécessite l’extra `xls`.

**Tests déterministes**

- lecture d’une feuille par nom et par indice ;
- plusieurs feuilles avec contenus distincts ;
- préservation exacte de labels dupliqués, vides et espacés ;
- `RangeIndex` neuf et index de source non restauré ;
- conservation des valeurs `None`/NA et des chaînes vides/blanches selon le contrat ;
- lecture `.xls` lorsque `xlrd` est présent ;
- erreurs normalisées pour feuille absente, classeur corrompu et source inaccessible.

**Condition de sortie**

La lecture simple est conforme aux contrats tabulaires et de format avant l’ajout de la détection automatique et des fusions.

### T3.5 — Implémenter `header="auto"` et `header` explicite

**Exigence principale :** `FR-IO-13`.

**Algorithme normatif**

1. Appliquer la détection à la feuille déjà sélectionnée, indépendamment des autres feuilles.
2. Examiner au maximum les 15 premières lignes de cette feuille (`_MAX_HEADER_SCAN_ROWS = 15`).
3. Pour chaque ligne candidate, compter les cellules non vides selon la définition du contrat : cellules Excel réellement vides et valeurs manquantes (`None`, `NaN`, `pd.NA`, `NaT`) exclues ; chaînes explicites `""` et chaînes composées d’espaces comptées comme non vides.
4. Ne pas utiliser uniquement `cell.value is None` pour décider qu’une cellule `.xlsx` est vide : avec `openpyxl`, une cellule explicitement sérialisée comme chaîne vide peut avoir `value is None` et `data_type == "inlineStr"`. Exploiter le type de cellule ou les métadonnées XML nécessaires pour distinguer ce cas d’une cellule réellement vide.
5. Sélectionner la ligne avec le plus grand nombre de cellules non vides.
6. En cas d’égalité, retenir la première ligne rencontrée.
7. Ignorer toutes les lignes précédant la ligne d’en-tête dans le DataFrame retourné.
8. Lors de la construction du DataFrame, conserver la distinction entre cellule réellement vide (`None`/NA) et chaîne explicite vide lorsque le format source la représente ; ne pas laisser un raccourci pandas convertir silencieusement `""` en NA.
9. Si la fenêtre de scan est entièrement vide, ou si la feuille est vide, lever `DataError`.
10. Pour un `header` entier explicite, utiliser exactement la ligne indiquée ; elle doit exister. Un booléen, un entier négatif, un type non admis ou un indice hors limites déclenche `ValidationError(argument="header")`.
11. Ne pas reprendre une autre heuristique historique fondée sur les types mixtes, la présence de mots-clés ou un nombre minimal de lignes.

**Tests déterministes**

- en-tête à la première ligne ;
- en-tête décalé après des lignes de titre/métadonnées ;
- deux feuilles dont les en-têtes se trouvent à des indices différents ;
- scan borné aux 15 premières lignes : une ligne plus large située après la fenêtre ne doit pas influencer la décision ;
- égalité de score : la première ligne gagnante est sélectionnée ;
- fenêtre vide et feuille vide -> `DataError` ;
- distinction entre cellule réellement vide, valeurs manquantes et texte explicite `""`/espaces ;
- header entier explicite sur une ligne existante ;
- rejet de `True`, `False`, entier négatif et indice hors limites ;
- en-têtes dupliqués, vides et espacés préservés après lecture.

**Condition de sortie**

Le choix de l’en-tête est reproductible, limité à la fenêtre contractuelle et identique aux règles documentées.

### T3.6 — Implémenter les cellules fusionnées `.xlsx`

**Exigence principale :** `FR-IO-14`.

**Actions**

1. Lire les vraies plages fusionnées du classeur `.xlsx` à partir de la structure du workbook ; ne pas tenter de déduire une fusion à partir de valeurs répétées ou de cellules vides voisines.
2. Pour chaque plage, prendre la valeur de sa cellule supérieure gauche et la propager uniquement dans les cellules vides appartenant à cette même plage.
3. Ne jamais appliquer `DataFrame.ffill()`, `bfill()` ou une propagation globale.
4. Lorsque `fill_merged_cols=None`, appliquer les fusions par coordonnées Excel, sur toutes les colonnes couvertes, y compris lorsque les labels de colonnes sont dupliqués.
5. Lorsque `fill_merged_cols` est fourni, résoudre les noms demandés vers des colonnes uniques et limiter strictement la propagation à ces colonnes ; toutes les autres colonnes restent inchangées.
6. Si un nom demandé est absent ou correspond à plusieurs colonnes dupliquées, lever `ValidationError(argument="fill_merged_cols")`.
7. Ne pas remplir les cellules vides ordinaires situées hors d’une vraie plage fusionnée.
8. Pour `.xls`, `fill_merged_cols=None` n’applique aucune propagation. Un `fill_merged_cols` non vide lève `ValidationError(argument="fill_merged_cols")` ; ne pas faire de no-op silencieux.
9. Veiller à la correspondance entre les coordonnées physiques du classeur et les positions du DataFrame après l’élimination des lignes précédant l’en-tête.

**Tests déterministes**

- fusion verticale réelle : valeur supérieure gauche propagée dans les cellules de sa plage ;
- fusion horizontale réelle, si elle est représentable dans les colonnes retournées ;
- plusieurs plages fusionnées indépendantes ;
- cellule vide ordinaire avant, après et à côté d’une plage : elle reste vide ;
- `fill_merged_cols=None` avec en-têtes dupliqués ;
- sélection explicite d’une colonne unique ;
- colonne non sélectionnée inchangée ;
- nom de colonne absent -> `ValidationError(argument="fill_merged_cols")` ;
- nom correspondant à plusieurs colonnes dupliquées -> même `ValidationError` ;
- `.xls` sans propagation automatique et rejet d’une séquence non vide ;
- fichier sans plage fusionnée : aucune valeur ne doit être propagée.

**Condition de sortie**

Seules les cellules incluses dans les plages fusionnées autorisées changent ; aucune cellule ordinaire n’est remplie.

### T3.7 — Implémenter `write_excel`

**Exigence principale :** `FR-IO-15`, `CC-14`.

**Actions**

1. Accepter uniquement les chemins dont l’extension est `.xlsx` ; `.xls` et toutes les autres extensions déclenchent `ValidationError(argument="path")`.
2. Écrire avec `openpyxl` ; ne pas utiliser `xlrd` comme writer et ne pas tenter de writer `.xls` alternatif.
3. Valider `data` comme `pd.DataFrame`, le nom de feuille comme chaîne non vide, et `index`/`create_parents` comme booléens, avant tout effet de bord.
4. Créer les répertoires parents lorsque `create_parents=True` ; si `False` et que le parent n’existe pas, lever `SourceUnavailableError`.
5. Ne pas modifier le DataFrame fourni, ses colonnes, son index ou ses dtypes.
6. Écrire la feuille demandée, avec le paramètre `index` correspondant exactement au contrat.
7. Écrire de façon déterministe au niveau des données et de la structure du classeur ; retourner `Path(path).resolve()`.
8. Traduire les erreurs d’écriture et de système de fichiers vers `SourceUnavailableError`, sans exposer les exceptions brutes d’`openpyxl`.

**Tests déterministes**

- écriture `.xlsx` puis relecture pour vérifier feuilles, valeurs, labels et index ;
- `index=False` et `index=True` ;
- nom de feuille par défaut et nom explicite ;
- création automatique des parents et refus lorsque `create_parents=False` ;
- chemin retourné résolu ;
- DataFrame inchangé après écriture ;
- répétition de la même écriture : même contenu logique à la relecture ;
- `data` invalide, nom de feuille vide, options booléennes invalides ;
- rejet explicite de `.xls`, `.csv` et d’une extension inconnue ;
- erreur OS d’écriture convertie en `SourceUnavailableError`.

**Condition de sortie**

Le writer produit un `.xlsx` relisible, retourne le chemin résolu et respecte les validations et la non-mutation.

### T3.8 — Consolider les tests unitaires et la couverture des exigences

**Actions**

1. Regrouper les tests fonctionnels Excel dans `tests/unit/io/test_excel.py`.
2. Utiliser des classeurs temporaires créés dans `tmp_path` pour les cas `.xlsx` et les plages fusionnées.
3. Utiliser un petit fixture `.xls` maintenu dans l’arborescence de tests si nécessaire ; documenter sa provenance et ne pas modifier les oracles gelés de `tests/reference/`.
4. Couvrir les chemins d’erreur et les attributs publics des exceptions, pas seulement le fait qu’une exception quelconque soit levée.
5. Ajouter les marqueurs `pytest.mark.unit`, `pytest.mark.requirement("FR-IO-...")` et `pytest.mark.use_case("UC-1")`/`UC-6` aux tests pertinents, conformément aux conventions existantes.
6. Vérifier les cas limites contractuels listés aux étapes T3.2 à T3.7 ; aucune assertion ne doit être basée uniquement sur le comportement par défaut de pandas.

**Livrable**

`tests/unit/io/test_excel.py` avec couverture traçable de `FR-IO-10..15` et des erreurs transverses pertinentes.

### T3.9 — Ajouter les tests de propriétés et de sécurité utiles

**Tests de propriétés (si utiles)**

- propriété de round-trip `.xlsx` sur un sous-ensemble de DataFrames dont les types sont compatibles avec le contrat ;
- absence de mutation du DataFrame écrit ;
- invariance de l’ordre des lignes et des labels lorsque le round-trip le permet ;
- idempotence logique lecture/écriture, sans imposer une identité binaire ZIP non spécifiée.

**Tests de sécurité/import**

- importer `kadi`, `kadi.io` et `kadi.io.excel` ne doit ouvrir aucun classeur ni effectuer de lecture disque/réseau ;
- `xlrd` ne doit pas être chargé lors d’un import ou d’un accès `.xlsx` ;
- l’absence de `xlrd` doit produire `ConfigurationError` uniquement lorsque `.xls` est demandé ;
- aucune exception/log ne doit exposer le contenu intégral du classeur ;
- aucune dépendance à `pickle`, `eval`, `exec` ou à une source historique ne doit apparaître dans le nouveau chemin Excel.

Créer `tests/property/io/` ou `tests/security/io/` seulement si le test correspondant apporte une preuve distincte et utile ; ne pas créer de répertoire vide et ne pas dupliquer sans valeur les tests CSV existants.

### T3.10 — Exposer l’API et synchroniser les traces

**Actions**

1. Ajouter les trois fonctions à `kadi/io/__init__.py` sans placeholder ni export futur non implémenté.
2. Compléter `kadi.io.__all__` avec les symboles effectivement livrés, en conservant les exports CSV de T2.
3. Ajouter les trois résolutions paresseuses correspondantes dans `kadi/__init__.py` et compléter son `__all__` conformément à la politique racine acceptée en T1/T2.
4. Adapter `tests/test_root_api.py` pour vérifier les nouveaux exports, leur résolution paresseuse et l’absence d’import eager des modules/moteurs.
5. Mettre à jour la documentation d’API, les docstrings et les exemples minimaux en anglais ; le présent plan et les documents de pilotage restent en français.
6. Mettre à jour la matrice exigence → code → tests et les éléments de suivi T3.
7. Conserver `kadi.io` au statut `in_progress` dans le registre de migration : T4, T5 et T6 n’ont pas encore livré tous les sous-modules I/O. Ne pas déclarer prématurément `quality_validated` ou `integrated`.

**Condition de sortie**

Les exports intermédiaires ne référencent que les fonctions effectivement présentes ; les tests d’API racine et les contrats d’import passent.

### T3.11 — Qualité, typage et intégration CI

**Actions**

1. Exécuter Ruff sur les fichiers Python ajoutés/modifiés et le contrôle de format.
2. Exécuter Mypy en mode strict sur `kadi/io` ; ne pas affaiblir les règles de typage pour faire passer le lot.
3. Exécuter `lint-imports` et vérifier que `kadi.io` reste limité à `kadi.errors` parmi les imports internes.
4. Exécuter les tests ciblés, les tests de l’API racine et les doctests de `kadi/io`.
5. Exécuter les tests `.xls` dans un environnement doté de `--extra xls` et les tests de dépendance manquante dans un environnement isolé où l’import `xlrd` est bloqué.
6. Exécuter la suite complète avec les trois versions Python prises en charge (3.12, 3.13, 3.14).
7. Contrôler `uv lock --check` et confirmer que les dépendances/versions n’ont pas changé sans demande approuvée.
8. Séparer les résultats unitaires/qualité des intégrations réseau réelles ; ne pas annoncer « CI entièrement verte » si des tests en échec sont simplement tolérés par `continue-on-error`.
9. Enregistrer les résultats de couverture et les éventuels échecs de service externe, en les comparant à la baseline T3.0.

**Condition de sortie**

Tous les contrôles bloquants sont verts. Les éventuelles réserves réseau préexistantes sont identifiées, comparées à la baseline et explicitement distinguées des régressions T3.

## 8. Matrice exigences → code → tests

| ID | Comportement observable | API / module | Erreur attendue | Tests prévus |
|---|---|---|---|---|
| `FR-IO-10` | Lire `.xlsx` et `.xls` si l’extra `xls` est installé | `list_sheets`, `read_excel` | `SourceUnavailableError`, `DataError`, `ConfigurationError(key="xlrd", extra="xls")` | `tests/unit/io/test_excel.py` |
| `FR-IO-11` | Lister les noms de feuilles dans l’ordre du classeur | `list_sheets` | `SourceUnavailableError`, `DataError` | `tests/unit/io/test_excel.py` |
| `FR-IO-12` | Lire une feuille par nom ou index 0-based | `read_excel` | `ValidationError(argument="sheet")` | `tests/unit/io/test_excel.py` |
| `FR-IO-13` | Détecter l’en-tête par feuille, fenêtre 15 lignes, score non-vide et tie-break stable | `read_excel(header="auto")` | `DataError`, `ValidationError(argument="header")` | `tests/unit/io/test_excel.py` |
| `FR-IO-14` | Propager uniquement les vraies plages fusionnées `.xlsx` dans les colonnes permises | `read_excel(fill_merged_cols=...)` | `ValidationError(argument="fill_merged_cols")` | `tests/unit/io/test_excel.py` |
| `FR-IO-15` | Écrire un DataFrame dans une feuille nommée `.xlsx` | `write_excel` | `ValidationError`, `SourceUnavailableError` | `tests/unit/io/test_excel.py` |
| `CC-01` | Normaliser les erreurs de source indisponible | Lecteurs et writer locaux | `SourceUnavailableError` | `tests/unit/io/test_excel.py` |
| `CC-03` | Nommer l’argument invalide dans `ValidationError` | Toutes les fonctions | `ValidationError(argument=...)` | Tests paramétrés par argument |
| `CC-07` | Aucun I/O ni chargement de l’extra à l’import | `kadi.io.excel`, `kadi.io`, `kadi` | N/A | `tests/security/io/test_excel_security.py` ou tests d’import existants |
| `CC-11` | API et labels publics sans normalisation implicite des colonnes source | `read_excel` | N/A | `tests/unit/io/test_excel.py` |
| `CC-14` | Écriture/relecture déterministe et non-mutante | `write_excel`, `read_excel` | `ValidationError`, `SourceUnavailableError` | Tests unitaires et propriété si utile |

Les marqueurs de traçabilité doivent être attachés aux tests pertinents ; la matrice ne remplace pas les assertions comportementales.

## 9. Organisation cible des fichiers

### 9.1 Production

```text
kadi/
├── __init__.py                 # exports racine paresseux mis à jour
└── io/
    ├── __init__.py             # exports CSV + Excel réellement livrés
    ├── csv.py                  # T2, inchangé sauf nécessité prouvée
    └── excel.py                # T3, nouveau module
```

### 9.2 Tests

```text
tests/
├── unit/
│   └── io/
│       ├── test_csv.py         # T2, inchangé
│       └── test_excel.py       # T3
├── property/
│   └── io/
│       └── test_excel_properties.py   # seulement si propriétés utiles
├── security/
│   └── io/
│       └── test_excel_security.py     # seulement si contrôles distincts utiles
├── fixtures/
│   └── io/
│       └── minimal.xls         # uniquement si un fixture .xls stable est nécessaire
└── test_root_api.py            # assertions d’exports progressifs à compléter
```

Ne pas créer les fichiers/répertoires property, security ou fixtures s’ils ne sont pas nécessaires. Ne pas modifier `tests/reference/`.

## 10. Commandes de validation

Toutes les commandes sont exécutées dans l’environnement `.kadi_venv` et avec le verrouillage du projet.

### 10.1 Vérifier l’environnement et l’état Git

```bash
git status --short
git branch --show-current
git rev-parse refactor/v2.0.0
uv run --locked python --version
uv run --locked python -c "import pandas, openpyxl; print(pandas.__version__, openpyxl.__version__)"
```

### 10.2 Tests unitaires Excel — environnement standard

```bash
uv run --locked python -m pytest tests/unit/io/test_excel.py -q
```

Cet environnement doit couvrir le chemin `.xls` lorsque `xlrd` est absent et vérifier l’exception `ConfigurationError`.

### 10.3 Tests avec l’extra `xls`

```bash
uv run --locked --group dev --extra xls python -m pytest tests/unit/io/test_excel.py -q
```

Cet environnement doit couvrir la lecture positive `.xls` avec `xlrd`. Les tests d’absence de l’extra doivent rester déterministes, par exemple en bloquant l’import dans un sous-processus ; ils ne doivent pas dépendre de la machine qui exécute la suite.

### 10.4 Tests ciblés et doctests

```bash
uv run --locked python -m pytest \
  tests/unit/io/ \
  tests/property/io/ \
  tests/security/io/ \
  tests/test_root_api.py \
  tests/test_ci_quality_scope.py \
  --doctest-modules kadi/io -q
```

Omettre les répertoires property/security s’ils ne sont pas créés. Ne pas réduire la commande aux seuls tests Excel si les exports racine ou les contrats transverses sont modifiés.

### 10.5 Qualité statique et architecture

```bash
uv run --locked ruff check kadi/io/excel.py kadi/io/__init__.py kadi/__init__.py tests/unit/io/test_excel.py tests/test_root_api.py
uv run --locked ruff format --check kadi/io/excel.py kadi/io/__init__.py kadi/__init__.py tests/unit/io/test_excel.py tests/test_root_api.py
uv run --locked mypy --strict kadi/io
uv run --locked lint-imports
uv lock --check
```

Ajouter les chemins property/security effectivement créés aux commandes Ruff. Ne pas ajouter d’exclusions, d’`ignore_errors` ou d’exceptions de typage globales pour contourner les erreurs de T3.

### 10.6 Suite complète et CI

```bash
uv run --locked python -m pytest -q
```

La CI doit couvrir Python 3.12, 3.13 et 3.14. Relever séparément :

- Secrets Scan ;
- Quality (détection de portée, import-linter, Ruff, Mypy et tests ciblés selon les chemins modifiés) ;
- Tests unitaires complets ;
- tests d’intégration réseau réels, s’ils sont exécutés dans le workflow.

Un job configuré `continue-on-error` ne transforme pas un test échoué en test réussi. Comparer systématiquement les échecs réseau à la baseline capturée en T3.0.

## 11. Politique de documentation et de traçabilité

- Code, annotations, docstrings, commentaires, erreurs et documentation technique d’API en anglais (`ADR-0006`).
- Plans, fiches de pilotage et journal de décision internes en français.
- `io-contracts.md` reste la source normative ; ne pas recopier une règle en la reformulant de façon contradictoire.
- Ajouter des exemples limités aux trois fonctions T3 ; ne pas documenter `write`, `info`, `ping` ou les formats non livrés.
- Mettre à jour le plan T3 avec les SHA réels, les tests effectivement ajoutés et les résultats CI vérifiés.
- Mettre à jour `docs/audit/quality/module-migration-registry.json` et `module-migration-status.md` pour refléter les fichiers Excel et les preuves acquises, tout en gardant `kadi.io` à `in_progress` tant que T4 à T6 ne sont pas achevés.
- Toute évolution du contrat doit être livrée dans une PR documentaire distincte ou explicitement séparée du code, avec approbation préalable ; le code ne doit pas créer son propre contrat.

## 12. Proposition de découpage de la PR T3

Une PR fonctionnelle unique est recommandée tant que le module Excel reste de taille maîtrisable : elle doit permettre de relire dans un même diff les fonctions, les exports, les tests et la traçabilité.

### Inclus

- `kadi/io/excel.py` ;
- exports progressifs dans `kadi/io/__init__.py` et `kadi/__init__.py` ;
- `tests/unit/io/test_excel.py` et les tests complémentaires réellement justifiés ;
- mise à jour ciblée de `tests/test_root_api.py` ;
- documentation d’API, registre de migration et fiche de clôture T3.

### Exclus

- changements sans rapport dans `kadi.kidas`, `kadi.weather`, `kadi.market` ou les sources partagées ;
- dépendances ou modifications de lock non approuvées ;
- modifications des datasets/oracles de référence ;
- implémentation des lots T4 à T6.

### Revue de PR

La revue doit vérifier en priorité :

1. conformité exacte des signatures et des extensions supportées ;
2. préservation des en-têtes bruts et de la sémantique des cellules vides ;
3. déterminisme de `header="auto"` et rejet des booléens ;
4. absence absolue de `ffill` global et traitement par coordonnées des fusions automatiques ;
5. erreurs sur noms de colonnes absents/dupliqués dans `fill_merged_cols` ;
6. chargement réellement paresseux de `xlrd` et tests avec/sans extra ;
7. écriture `.xlsx` uniquement, retour `Path` et non-mutation ;
8. exports racine et frontière d’import ;
9. absence de changement de dépendance et de régression T2.

## 13. Risques et mesures de maîtrise

| Risque | Conséquence | Mesure de maîtrise |
|---|---|---|
| pandas renomme les colonnes dupliquées | Contrat de préservation des labels violé | Lire les labels bruts et reconstruire explicitement l’index de colonnes ; tester doublons et noms vides |
| Les cellules Excel vides et les chaînes explicites sont confondues | Détection d’en-tête différente du contrat et perte de valeurs | Tester les valeurs brutes avec chaque moteur ; pour `.xlsx`, inspecter `data_type`/XML car `openpyxl` peut exposer une chaîne vide sérialisée comme `value is None` et `data_type == "inlineStr"` ; éviter les paramètres pandas qui convertissent implicitement `""` en NA |
| La détection auto reprend l’heuristique historique | Résultat non conforme/non déterministe | Appliquer strictement le score non-vide, la borne de 15 lignes et le tie-break première ligne |
| Les coordonnées Excel sont décalées après l’en-tête | Mauvaises cellules modifiées par la fusion | Conserver le décalage de ligne physique et tester des en-têtes précédés de lignes de titre |
| Un `ffill` global est réintroduit | Modification de cellules ordinaires | Tests négatifs avec cellules vides hors fusion ; recherche de `ffill` dans le chemin Excel |
| Les en-têtes dupliqués rendent la sélection explicite ambiguë | Mauvaise colonne remplie | Rejeter tout nom sélectionné qui correspond à plusieurs colonnes |
| `xlrd` est importé au chargement du package | L’extra optionnel devient implicitement obligatoire | Import paresseux et tests en sous-processus sans `xlrd` |
| `.xls` est utilisé par erreur pour écrire | API au-delà du contrat | Valider l’extension `.xlsx` avant d’appeler le moteur |
| bool accepté comme int | `True` sélectionne la feuille 1 ou l’en-tête 1 | Refus explicite des booléens et tests dédiés |
| Exceptions techniques divulguées | API instable et dépendante du moteur | Traduction centralisée et tests de chaque frontière d’erreur |
| Régression des exports CSV T2 | Rupture d’une API déjà livrée | Tests CSV existants, `test_root_api.py` et suite complète |
| CI réseau intermittente | Faux signal de régression | Capturer la baseline et distinguer les tests locaux des intégrations réseau tolérées |

## 14. Critères d’acceptation de T3

T3 est terminée lorsque tous les critères applicables sont démontrés et que les preuves sont enregistrées.

### Contrats et architecture

- [x] Les PR #329, #330, #331 et #332 sont référencées avec leurs commits de fusion réels.
- [x] Les signatures des trois fonctions sont strictement identiques à `io-contracts.md`.
- [x] `kadi.io` n’importe que `kadi.errors` parmi les modules internes ; `lint-imports` le vérifie.
- [x] `xlrd` est chargé paresseusement ; `openpyxl`/`xlrd` ne sont pas utilisés à l’import pour ouvrir un classeur.
- [x] `kadi.io.__all__` contient les symboles effectivement livrés, sans placeholders.
- [x] `kadi.__all__` et `_LAZY_EXPORTS` exposent les trois fonctions Excel sans casser les exports CSV T2.
- [x] Aucun shim `ExcelSource` ou API de compatibilité v1.x n’est ajouté.
- [x] `pyproject.toml` et `uv.lock` n’ont pas changé pour introduire une dépendance non approuvée (aucune modification de `pyproject.toml` ni de `uv.lock` dans la PR #333).

### Exigences fonctionnelles

- [x] `FR-IO-10` : `.xlsx` est lisible avec `openpyxl` ; `.xls` est lisible avec l’extra `xls` ; l’extra absent produit `ConfigurationError(key="xlrd", extra="xls")`.
- [x] `FR-IO-11` : `list_sheets()` renvoie les noms dans l’ordre du classeur, sous forme de tuple.
- [x] `FR-IO-12` : `read_excel()` sélectionne une feuille par nom ou index et rejette les valeurs invalides, booléens compris.
- [x] `FR-IO-13` : `header="auto"` respecte les 15 lignes, le score de cellules non vides, le départage par première ligne et les règles de cellule vide ; un scan entièrement vide lève `DataError`.
- [x] `FR-IO-14` : seules les vraies fusions `.xlsx` sont propagées ; aucune cellule ordinaire n’est remplie ; les sélections absentes ou ambiguës lèvent `ValidationError`.
- [x] `.xls` ne reçoit aucune propagation automatique ; un `fill_merged_cols` non vide y est rejeté.
- [x] `FR-IO-15` : `write_excel()` écrit `.xlsx` seulement, via `openpyxl`, et retourne le chemin résolu.
- [x] Les paramètres, chemins, types et erreurs publiques correspondent au contrat.
- [x] Les colonnes source (doublons, noms vides et espaces) et les valeurs manquantes sont préservées ; le lecteur retourne un `RangeIndex` neuf.
- [x] Le writer ne mute pas le DataFrame et respecte `index`/`create_parents`.

### Qualité, robustesse et sécurité

- [x] Tous les cas unitaires prévus sont couverts dans `tests/unit/io/test_excel.py`.
- [x] Les tests avec et sans extra `xls` sont exécutés et leurs résultats sont enregistrés.
- [x] Les propriétés et tests de sécurité utiles sont ajoutés sans duplication artificielle.
- [x] Le package s’importe sans accès disque/réseau et sans chargement de `xlrd` (`CC-07`).
- [x] Aucun secret ni contenu complet du classeur ne fuit dans les logs ou erreurs.
- [x] Ruff et format passent sur tous les fichiers modifiés.
- [x] Mypy strict passe sur `kadi/io`.
- [x] Import-linter passe sans violation.
- [x] Tests ciblés, `tests/test_root_api.py`, doctests et suite complète passent.
- [x] CI Python 3.12, 3.13 et 3.14 vérifiée sur PR #333 (`81b077a`, et job dédié `tests-xls` ajouté dans `.github/workflows/tests.yml`) ; les intégrations réseau sont rapportées séparément, sans assimiler une erreur tolérée à un succès.
- [x] Le registre qualité reflète l’état livré et conserve `kadi.io` à `in_progress` jusqu’à la fin des lots I/O restants.
- [x] Aucun fichier historique hors périmètre ni oracle gelé n’a été modifié.

## 15. Conditions de passage à T4 — `kadi.io.json`

T4 peut commencer lorsque :

- [ ] T3 est fusionnée dans `refactor/v2.0.0` ou son état est explicitement accepté comme base de travail ;
- [ ] `list_sheets`, `read_excel` et `write_excel` sont stables, documentées et couvertes par les tests contractuels ;
- [ ] la frontière d’import `kadi.io -> kadi.errors` est toujours respectée ;
- [ ] la politique d’exports progressifs de `kadi.io` et de la façade racine demeure cohérente ;
- [ ] les dépendances `openpyxl` et l’extra `xls` restent inchangés, sauf décision distincte approuvée ;
- [ ] les réserves identifiées pendant T3 sont fermées ou enregistrées comme non bloquantes pour JSON.

T3 ne doit pas modifier le contrat JSON ni anticiper l’implémentation de T4. La clôture de T3 ne signifie pas que l’ensemble de `kadi.io` est complet ou `quality_validated` : JSON, NetCDF et API restent à livrer.

## 16. Fiche de clôture T3 — à compléter après exécution

**Statut :** implémentation, correctifs de revue et CI PR #333 (`81b077a`) vérifiés ; job CI dédié `tests-xls` ajouté dans `.github/workflows/tests.yml` (validation CI du nouveau commit et fusion dans `refactor/v2.0.0` en attente).

| Élément | Résultat / preuve |
|---|---|
| SHA de départ réel | `313d99280651b2a990eae3250ff8db1738be989d` (tête de `refactor/v2.0.0`) |
| SHA de clôture | En attente de fusion de la PR T3 dans `refactor/v2.0.0` |
| PR #329 / commit de fusion T0 | `40e18f57cf497bd3fcd33437b1754a9a493451c6` |
| PR #330 / commit de fusion T1 | `34017a0bcb744d383931cf13c67dda8f18019cb2` |
| PR #331 / commit de fusion T2 | `863a9a3b57b2beaa5fd88058b97e689f49e54541` |
| PR #332 / commit de fusion clarification Excel | `313d99280651b2a990eae3250ff8db1738be989d` |
| Version/empreinte de `io-contracts.md` | SHA-256 `9cd7c7af9af8131730ad663dd2c06d47eb328607e0bea04276ebc72826111a41` |
| Version/empreinte de `dataframe-contracts.md` | SHA-256 `650123b537bd7523ec1d2439b08e49a07a062b5f622e1fcc0d7ad22344dbeb1e` |
| Signature `list_sheets` | `list_sheets(path: PathInput) -> tuple[str, ...]` |
| Signature `read_excel` | `read_excel(path: PathInput, *, sheet: str \| int = 0, header: int \| Literal["auto"] = "auto", fill_merged_cols: Sequence[str] \| None = None) -> pd.DataFrame` |
| Signature `write_excel` | `write_excel(data: pd.DataFrame, path: PathInput, *, sheet: str = "Sheet1", index: bool = False, create_parents: bool = True) -> Path` |
| `list_sheets` `.xlsx` | Vérifié (`tests/unit/io/test_excel.py`) : tuple immuable dans l'ordre du classeur |
| `list_sheets` `.xls` avec extra | Vérifié avec `--extra xls` (`xlrd 1.2.0`) via fixture BIFF5 pur Python : `("Markets", "Shifted")` et `DataError` sur `.xls` corrompu |
| `xlrd` absent / `ConfigurationError` | Vérifié (`key="xlrd"`, `extra="xls"`) sans `xlrd` et par blocage `sys.modules` déterministe |
| Détection `header="auto"` | Vérifié : indépendant par feuille, borne 15 lignes, score non-vide distinguant `None`/vide vs `""`/`"   "` (`openpyxl` `inlineStr`/`s`), tie-break première ligne, `DataError` si fenêtre vide |
| En-têtes bruts | Vérifié : doublons, chaînes vides et espaces préservés verbatim, nouveau `RangeIndex(0, n)` |
| Cellules fusionnées `.xlsx` | Vérifié : vraies plages fusionnées uniquement (verticales et horizontales), zéro `ffill` global, coordonnées pour `None`, rejet `ValidationError` pour noms absents/dupliqués |
| Fusions `.xls` | Vérifié : `None`/`[]` sans propagation ; séquence non vide rejetée par `ValidationError(argument="fill_merged_cols")` |
| Écriture `.xlsx` | Vérifié : `.xlsx` via `openpyxl.Workbook()`, `index=False/True`, `create_parents`, retour `Path.resolve()`, non-mutation, rejet `.xls`/extensions invalides |
| Tests unitaires | `tests/unit/io/test_excel.py` : 28 passés avec `--extra xls` (couverture `kadi/io/excel.py` : 92 % lignes+branches, incluant `IllegalCharacterError -> DataError` et cellules `XL_CELL_ERROR` `#DIV/0!`/`#VALUE!`) ; 27 passés, 1 skip attendu (`importorskip("xlrd")`) en dev standard |
| Tests property/security | `tests/property/io/test_excel_properties.py` (1 propriété Hypothesis `derandomize=True`) et `tests/security/io/test_excel_security.py` (4 tests : `CC-07` en sous-processus, absence d'import `xlrd` sur `.xlsx`, AST sans `pickle`/`eval`/`exec`/`ffill`/`bfill`, non-fuite `CC-15`) : 5/5 passés |
| Ruff / format | `ruff check`, `ruff format --check` et `ruff check --select C901 --config "lint.mccabe.max-complexity=10" kadi/io` : 0 erreur |
| Mypy strict | `mypy kadi/io` et `mypy --strict kadi/io` : 0 erreur sur 3 fichiers source |
| Import-linter | `lint-imports` : 48 fichiers, 97 dépendances, 4 contrats respectés, 0 violation |
| Tests ciblés et doctests | `tests/unit/io`, `tests/property/io`, `tests/security/io`, `tests/test_root_api.py`, `tests/test_ci_quality_scope.py`, `--doctest-modules kadi/io` : 113 passés, 1 skip attendu (`xlrd`) |
| Suite complète Python 3.12 / 3.13 / 3.14 | CI GitHub Actions sur PR #333 (`81b077a`) : Python 3.12 (`793 passed, 1 skipped, 4 deselected`), Python 3.13 (`793 passed, 1 skipped, 4 deselected`), Python 3.14 (`793 passed, 1 skipped, 4 deselected`), couverture globale **79,72 %**, Secrets Scan, Quality, Import-linter, Ruff, Mypy, Tests ciblés et CodeQL tous réussis ; job dédié `tests-xls` ajouté dans `.github/workflows/tests.yml` pour automatiser en CI le chemin `--extra xls` (33 tests vérifiés localement) |
| Résultats d’intégration réseau | Rapportés séparément sur PR #333 (`81b077a`) : 1 réussite et 3 échecs par timeout 60 s sur CHIRPS (`historical`, `phenology_and_hydrology`, `risk_indicators`), tolérés par `continue-on-error` (préexistants, non imputables à T3) ; envoi Codecov non bloquant sans jeton |
| `uv lock --check` | Réussi (93 paquets résolus, `pyproject.toml` et `uv.lock` inchangés) |
| Registre `kadi.io` | `in_progress` dans `module-migration-registry.json` (`v2.0.0_io_csv_excel_in_progress`) et `module-migration-status.md` ; ne pas passer à `quality_validated` avant T4-T6 |
| Réserves et écarts | Aucune divergence contractuelle. Réserve externe préexistante sur les timeouts réseau météo (séparée des contrôles bloquants) et envoi Codecov sans token. |

**T3 n’est clôturée qu’après revue de la PR et acceptation des preuves.** Les tests de lecture seuls ne suffisent pas : les trois fonctions, les exports, les cas d’erreur, l’extra optionnel et les règles de fusion doivent être vérifiés.
