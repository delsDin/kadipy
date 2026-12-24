# T4 — Plan d’implémentation de `kadi.io.json`

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 |
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| Phase | 3 — `kadi.io` et `kadi.processing` |
| Tâche | T4 — `kadi.io.json` |
| Statut du document | Implémentation et correctif UTF-8 atomique vérifiés localement sur `feat/io-json` ; re-vérification CI du commit de correctif et fusion en attente |
| Baseline de préparation | `a30d76140af02a1706fa4d762197ae502727ab26` — fusion de la PR #333 (T3), le 24 décembre 2026 |
| Environnement de référence | `.kadi_venv` |
| Plan parent | `01-plan-implementation-io-processing.md` |
| Tâche précédente | T3 — `kadi.io.excel` (PR #333 fusionnée) |
| Références normatives principales | `io-contracts.md` §2 et §3.3 ; `dataframe-contracts.md` §2.4 ; `EXIGENCE.md` FR-IO-20 à FR-IO-23 |

> **Règle de pilotage :** ce document prépare le lot T4. Il ne constate aucune implémentation ni aucun test T4 exécuté. Il ne modifie aucun fichier du dépôt. Toute clarification du contrat public doit être validée et inscrite dans la spécification avant d’être considérée comme un comportement normatif.

---

## 1. Objectif

Implémenter `kadi.io.json`, sous-module fonctionnel de lecture et d’écriture de fichiers JSON vers et depuis des `pandas.DataFrame`, conformément au contrat `io-contracts.md` §3.3 et aux exigences `FR-IO-20` à `FR-IO-23`.

Le lot doit fournir deux fonctions publiques :

- `read_json` : lire une racine JSON constituée d’un objet ou d’une liste d’objets, produire un `DataFrame` et, par défaut, aplatir récursivement les objets imbriqués en noms de colonnes séparés par `sep` ;
- `write_json` : sérialiser un `DataFrame` en JSON selon l’une des quatre orientations contractuelles (`records`, `index`, `columns`, `values`) et retourner le chemin absolu résolu du fichier écrit.

T4 prolonge les lots CSV (T2) et Excel (T3). Il ne doit ni réintroduire les classes historiques `JSONSource` / `JSONDataSource`, ni anticiper le dispatch générique `write`, `info` ou `ping` qui relève d’un lot transversal ultérieur.

## 2. Références normatives et techniques

### 2.1 Références obligatoires

1. `docs/specifications/contracts/io-contracts.md` — frontière d’architecture, conventions de chemins, taxonomie d’erreurs, contrat `kadi.io.json` (§3.3) et politique d’exports progressifs.
2. `docs/specifications/contracts/dataframe-contracts.md` — sémantique des valeurs manquantes (§2.4), index, colonnes et non-mutation des données.
3. `docs/specifications/EXIGENCE.md` — `FR-IO-20`, `FR-IO-21`, `FR-IO-22`, `FR-IO-23` et exigences transverses applicables (`CC-03`, `CC-07`, `CC-11`, `CC-14`, `CC-15`).
4. `docs/specifications/USE-CASE.md` — UC-1, UC-6, UC-9 et UC-10 ; en particulier l’export JSON et la préservation des listes/sous-objets dans UC-6.
5. `docs/specifications/DEMARCHE-REFACTORISATION.md` et `docs/process/phase-3/01-plan-implementation-io-processing.md` — séquencement et limites de la Phase 3.
6. ADR-0002, ADR-0004, ADR-0005, ADR-0006 et ADR-0009 — responsabilités de `kadi.io`, absence de compatibilité v1.x, Python cible, langue et politique des dépendances optionnelles.
7. `docs/process/phase-3/04-plan-t2-kadi-io-csv.md` et `06-plan-t3-kadi-io-excel.md` — conventions de validation, de tests, de traçabilité, de CI et de clôture des lots précédents.
8. `docs/audit/quality/module-migration-registry.json` et `module-migration-status.md` — statut qualité du module `kadi.io`.

### 2.2 Baseline réelle d’entrée

La PR #333 (T3) a été fusionnée dans `refactor/v2.0.0` le 24 décembre 2026. Le commit de fusion vérifié est `a30d76140af02a1706fa4d762197ae502727ab26`.

À cette baseline :

- `kadi/io/csv.py` et `kadi/io/excel.py` sont présents et leurs fonctions publiques sont exposées progressivement ;
- la fiche T3 `06-plan-t3-kadi-io-excel.md` indique encore « prêt pour fusion » dans son en-tête, alors que la PR #333 est fusionnée ; cette petite synchronisation documentaire T3 doit être faite séparément et ne doit pas être confondue avec l’implémentation T4 ;
- `kadi.io` reste `in_progress` et soumis au typage strict ;
- `kadi.io` ne dépend directement, parmi les modules internes, que de `kadi.errors` ;
- la matrice standard Python 3.12, 3.13 et 3.14 passe ; le job CI dédié à l’extra `xls` passe également ;
- `kadi/io/json.py` n’est pas encore livré à cette baseline ;
- `pyproject.toml` dispose déjà de `pandas` et de la bibliothèque standard nécessaires au lot. Aucun extra JSON n’est prévu.

Avant de commencer le code, relever à nouveau le SHA de la branche cible et vérifier que la PR T3 est bien intégrée. Ne pas travailler sur une ancienne branche de fonctionnalité T2/T3.

## 3. Préconditions et portes d’entrée

### 3.1 Préconditions générales

- [x] T2 — `kadi.io.csv` est intégré à `refactor/v2.0.0`.
- [x] T3 — `kadi.io.excel` est intégré à `refactor/v2.0.0` via la PR #333.
- [x] La branche locale `refactor/v2.0.0` est synchronisée avec le dépôt distant et propre avant création de la branche T4 (`a30d76140af02a1706fa4d762197ae502727ab26`).
- [x] La baseline complète des tests est exécutée et enregistrée avant toute modification (`793 passed, 1 skipped, 4 deselected`).
- [x] Les contrats `io-contracts.md` et `dataframe-contracts.md` sont relus à leur version présente sur la branche cible, pas depuis une branche de travail antérieure.
- [x] Les exigences `FR-IO-20` à `FR-IO-23` sont présentes dans la matrice de traçabilité et disposent d’un test cible identifiable.

### 3.2 Frontière d’architecture

Le sous-module doit respecter strictement les règles déjà établies :

- import interne autorisé : `kadi.errors` uniquement ;
- imports internes interdits : `kadi._http`, `kadi.config`, `kadi.cache`, `kadi._types`, `kadi._sources`, `kadi._legacy`, `kadi.kidas`, `kadi.processing`, `kadi.weather`, `kadi.market` et `kadi._utils` ;
- bibliothèque standard pour le parsing JSON (`json`, `pathlib`, `tempfile`, etc.) et `pandas` pour l’interface `DataFrame` ;
- aucun accès disque, réseau, environnement ou import optionnel à l’import du module ;
- aucune classe de source, état mutable global, cache ou compatibilité implicite v1.x.

### 3.3 Contrat public déjà fixé

Les signatures à livrer sont exactement :

```python
from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import pandas as pd

type PathInput = str | os.PathLike[str]
type JsonOrient = Literal["records", "index", "columns", "values"]


def read_json(
    path: PathInput,
    *,
    flatten: bool = True,
    sep: str = ".",
) -> pd.DataFrame: ...


def write_json(
    data: pd.DataFrame,
    path: PathInput,
    *,
    orient: JsonOrient = "records",
    indent: int | None = 2,
    create_parents: bool = True,
) -> Path: ...
```

Le bloc est indicatif pour les annotations : conserver les alias partagés déjà définis par le contrat lorsqu’ils existent. Ne pas ajouter de paramètres (`encoding`, `lines`, `date_format`, `default_handler`, `**kwargs`, etc.) sans décision de changement de contrat.

### 3.4 Clarifications à verrouiller avant l’implémentation

Le contrat est explicite sur les deux signatures, les formes de racine acceptées, l’aplatissement des dictionnaires et les quatre orientations. Il demande également de documenter plusieurs cas limites. Les règles ci-dessous sont les **propositions de travail recommandées** pour éviter les pertes silencieuses ; elles doivent être confirmées dans la spécification avant de devenir des critères normatifs.

| Sujet | Proposition à confirmer | Justification / test attendu |
|---|---|---|
| Objet racine unique | Traiter l’objet comme un enregistrement et retourner un `DataFrame` d’une ligne. | Respecte le contrat ; vérifier l’objet non vide et `{}`. |
| Liste racine vide | Retourner un `DataFrame` vide, zéro ligne et zéro colonne, avec `RangeIndex`. | Évite de confondre une liste vide valide avec un JSON malformé. |
| Objet racine vide | Retourner un `DataFrame` d’une ligne et zéro colonne. | Préserve la sémantique « un objet = un enregistrement ». |
| Liste d’enregistrements | Chaque élément doit être un objet JSON. Un élément scalaire ou une liste à la place d’un objet produit `DataError`. | La racine est une liste, mais son contenu ne correspond pas à une liste d’enregistrements tabulaires. |
| Clés absentes entre enregistrements | Construire l’union des colonnes dans l’ordre de première apparition ; une clé absente devient une valeur manquante dans le `DataFrame`. | Résultat déterministe sans suppression de ligne ou de colonne. |
| Valeurs JSON `null` | Les convertir en valeurs manquantes du `DataFrame`, conformément à `dataframe-contracts.md` §2.4. | Ne pas distinguer artificiellement `null` d’une clé absente après tabularisation. |
| Chaînes vides et sentinelles | Préserver `""`, les espaces, `"N/A"`, `"unknown"` et les autres chaînes textuelles. | Le contrat DataFrame interdit les conversions implicites en valeurs manquantes. |
| Listes imbriquées | Conserver chaque liste comme valeur de cellule ; ne pas créer de colonnes `items.0`, `items.1` et ne pas exploser les lignes. Les dictionnaires contenus dans une liste restent eux aussi dans cette liste. | Le contrat précise que les listes imbriquées restent des valeurs, sauf si elles constituent la liste racine d’enregistrements. |
| Dictionnaires imbriqués | Avec `flatten=True`, aplatir récursivement les dictionnaires en chemins séparés par `sep`. Avec `flatten=False`, conserver les objets imbriqués dans des cellules. | Correspond au paramètre public et évite de transformer les listes. |
| Dictionnaire imbriqué vide | Préserver `{}` comme valeur de cellule au lieu de le supprimer faute de feuille scalaire. | Évite une perte silencieuse d’information. |
| Séparateur `sep` | Exiger une chaîne non vide ; accepter une chaîne de plusieurs caractères ; ne pas modifier les clés sources. | Le type public est `str`, sans restriction à un caractère dans le contrat. |
| Collision d’aplatissement | Si deux chemins distincts produisent le même nom aplati, lever `DataError` plutôt que d’écraser une valeur. | Exemple : clé littérale `"a.b"` et chemin imbriqué `a -> b`. Aucun écrasement silencieux. |
| Clés JSON dupliquées | Décider si elles sont rejetées par `DataError` pendant le parsing, au lieu d’accepter implicitement la dernière valeur. | Le comportement du parseur standard peut masquer une donnée source ambiguë ; ajouter un test dédié si la règle est retenue. |
| JSON non UTF-8 | Lire en UTF-8 strict ; une séquence invalide produit `DataError`, sans décodage `errors="replace"`. | Pas de corruption silencieuse des caractères. |
| Labels d’orientation | `index` et `columns` utilisent des clés JSON textuelles : documenter la conversion des labels et rejeter les collisions qui entraîneraient la perte d’une ligne ou d’une colonne. | Ex. labels distincts `1` et `"1"` susceptibles de produire la même clé JSON. |
| Labels dupliqués | Définir les combinaisons `orient` / index / colonnes qui ne peuvent pas être représentées sans ambiguïté ; les rejeter explicitement avant écriture. | Un JSON objet ne peut pas représenter sans ambiguïté des champs dupliqués. `values` n’encode pas les labels. |
| Valeurs non JSON natives | Définir les types Pandas/NumPy/date effectivement pris en charge par `DataFrame.to_json` et le traitement des types non sérialisables ; ne pas ajouter de `default_handler` permissif. | Empêcher les conversions ad hoc et les pertes non documentées. |

Aucune décision ci-dessus ne doit être glissée dans le code sans être reflétée dans la spécification ou dans une décision écrite de lot. Si une proposition modifie le contrat accepté, ouvrir/consigner la demande de changement correspondante avant de poursuivre le point concerné.

## 4. Périmètre

### 4.1 Inclus

- Création de `kadi/io/json.py`.
- Validation des chemins et de l’extension `.json` selon les conventions partagées.
- Lecture UTF-8 stricte et parsing JSON déterministe.
- Validation de la racine : objet ou liste d’objets uniquement.
- Conversion en `DataFrame`, y compris les racines objet unique et liste vide selon la politique confirmée.
- Aplatissement récursif des dictionnaires avec `flatten=True` et séparateur `sep` configurable.
- Préservation des listes imbriquées et des valeurs textuelles ; traitement cohérent des `null` et des clés absentes.
- Écriture des orientations `records`, `index`, `columns`, `values`, avec `indent` et `create_parents`.
- Traduction des erreurs vers `ValidationError`, `SourceUnavailableError` et `DataError`.
- Tests unitaires, property tests et tests de sécurité pertinents.
- Exports progressifs de `read_json`, `write_json` et du type public `JsonOrient` selon la politique d’exports du contrat.
- Synchronisation de `kadi.__all__`, `_LAZY_EXPORTS`, `kadi.io.__all__`, tests de l’API racine, registre qualité et documentation technique.

### 4.2 Hors périmètre

- Lecture de dictionnaires Python en mémoire ou d’objets arbitraires : l’API publique reçoit un `PathInput`.
- Lecture d’URL ou de réponses HTTP : le JSON API appartient à `kadi.io.api` (T6 ou lot API défini par le plan parent).
- Écriture ou lecture JSON Lines / NDJSON (`lines=True`).
- Dispatch générique `write`, inspection `info` et vérification `ping`.
- Normalisation métier, nettoyage, validation de schéma, conversion d’unités ou enrichissement de données.
- Construction de classes `JSONSource`, `JSONDataSource`, alias, wrappers historiques ou compatibilité v1.x.
- Ajout d’une dépendance optionnelle ou modification de `uv.lock`.
- Changement des contrats CSV ou Excel, sauf correction distincte justifiée et approuvée.

### 4.3 Limite de responsabilité

`kadi.io.json` transforme un fichier JSON en structure tabulaire et inversement. Il ne décide pas si les champs correspondent à un schéma métier, à une culture, à un marché, à une localité ou à une unité particulière. Ces contrôles appartiennent à `kadi.processing`.

Le module ne doit pas utiliser `kadi.io.csv`, `kadi.io.excel`, `kadi.processing` ou les sources historiques pour réutiliser leur logique. La seule dépendance interne autorisée demeure `kadi.errors`.

## 5. État historique à caractériser — sans le reproduire aveuglément

### 5.1 Comportements de `JSONSource`

L’ancien `kadi.kidas.sources.json_source.JSONSource` :

- accepte soit un chemin, soit un dictionnaire Python fourni directement ;
- lit les fichiers en UTF-8 avec `errors="replace"` ;
- accepte une racine objet (convertie en liste d’un élément) ou une liste ;
- rejette les racines scalaires avec une ancienne `ReadError` ;
- possède une méthode `flatten` récursive qui aplatit les dictionnaires **et les listes**, en créant des chemins indicés (`items.0.name`) ;
- utilise `pandas.json_normalize` dans le chemin historique `flatten=False` ;
- écrit avec `DataFrame.to_json`, `force_ascii=False`, `indent=2` et les orientations transmises ;
- retourne un booléen à l’écriture, journalise et maintient un état `last_read` ;
- expose `info()`, `ping()`, une classe `Source` parente et l’ancien alias `JSONDataSource`.

### 5.2 Décision de migration

| Comportement historique | Décision T4 |
|---|---|
| Chemin ou dictionnaire Python à la construction | Abandonné : `read_json` reçoit un chemin de fichier uniquement. |
| Objet racine converti en un enregistrement | Conservé et formalisé par le contrat v2. |
| Liste d’enregistrements | Conservée, avec validation explicite des éléments. |
| Aplatissement des listes en colonnes indexées | Abandonné : les listes imbriquées restent des valeurs selon le contrat v2. |
| `flatten=False` via `pd.json_normalize` | À remplacer par une conservation explicite des objets imbriqués en cellules. |
| UTF-8 avec remplacement des octets invalides | Abandonné : décodage strict et `DataError` en cas d’encodage invalide. |
| `ReadError`, `WriteError`, `ConnectError` | Remplacées par les exceptions `kadi.errors` du contrat v2. |
| Retour booléen, état `last_read`, `info`, `ping` dans la classe | Abandonnés pour ce lot : fonctions pures, retour `Path` pour l’écriture. |
| Alias `JSONDataSource` / classe `JSONSource` | Supprimés de la surface v2 conformément à ADR-0004. |

### 5.3 Résultat de la caractérisation

Avant l’implémentation, relever les tests historiques et les consommateurs de `JSONSource` dans le dépôt. Pour chaque comportement, attribuer une disposition explicite : conservé, modifié par contrat, abandonné ou non applicable. Ne pas déplacer mécaniquement les anciens tests : écrire de nouveaux tests sur les contrats v2.

## 6. Architecture cible du lot

### 6.1 Responsabilités du module

`kadi/io/json.py` contient uniquement :

1. les types et constantes privés nécessaires au format JSON ;
2. la validation des arguments et du chemin ;
3. le chargement/parsing strict du document ;
4. la validation de la structure racine ;
5. l’aplatissement des dictionnaires, limité aux règles confirmées ;
6. la conversion des enregistrements vers `DataFrame` ;
7. la validation des orientations et la sérialisation du `DataFrame` ;
8. la création des répertoires, l’écriture UTF-8 et la traduction des erreurs.

Pas de classe de source, de cache, de registre global mutable, de lecture réseau ou de traitement métier.

### 6.2 Règles de conception

- Valider les arguments avant l’accès au système de fichiers.
- Distinguer un JSON syntaxiquement malformé d’un JSON valide dont la structure n’est pas tabulaire.
- Ne pas transformer les listes imbriquées en colonnes ou en lignes.
- Ne pas perdre de clé ou de valeur en cas de collision de chemins aplatis ou de labels ambigus.
- Préserver l’ordre des enregistrements et un ordre de colonnes déterministe.
- Ne pas appliquer de `strip`, conversion de casse, normalisation de texte ou remplacement de sentinelles.
- Ne pas muter le `DataFrame` reçu par `write_json`.
- Préparer la sérialisation avant d’ouvrir ou de remplacer le fichier cible, afin qu’une erreur de validation/sérialisation ne laisse pas un fichier partiel.
- Si une écriture atomique est implémentée, créer le fichier temporaire dans le répertoire de destination, le fermer avant remplacement et le nettoyer en cas d’échec.
- Ne pas exposer dans les exceptions ou les logs le contenu complet du JSON ou les valeurs des enregistrements (`CC-15`).

### 6.3 Orientations de sérialisation — sémantique à documenter

| `orient` | Structure JSON conceptuelle | Informations non représentées comme labels |
|---|---|---|
| `records` | Liste d’objets, un objet par ligne | L’index du `DataFrame` est omis. |
| `index` | Objet dont les clés sont les labels d’index ; valeurs = objets de ligne | Les labels d’index deviennent des clés JSON textuelles. |
| `columns` | Objet dont les clés sont les labels de colonnes ; valeurs = objets indexés | Les labels de colonnes et d’index deviennent des clés JSON textuelles. |
| `values` | Liste de listes de valeurs, par ligne | Index et noms de colonnes sont omis. |

La relecture ne garantit pas la conservation de tous les types, des labels non textuels ou des labels d’index. Les tests doivent vérifier la structure JSON attendue et les valeurs représentables ; ils ne doivent pas exiger une égalité parfaite du `DataFrame` pour les orientations qui omettent ou convertissent les labels.

### 6.4 Frontière du système de fichiers

- Le chemin doit être un `str` ou `os.PathLike[str]` non blanc.
- `read_json` lit un fichier existant ; chemin absent, répertoire ou erreur OS de lecture : `SourceUnavailableError(source=str(path))`.
- `write_json` cible un fichier `.json` ; extension non supportée : `ValidationError(argument="path")`.
- `create_parents=True` crée les répertoires parents ; `False` et parent absent : `SourceUnavailableError`.
- Le chemin retourné par `write_json` est `Path(path).resolve()`.
- L’écriture est UTF-8 sans BOM ; ne pas faire de conversion implicite d’encodage.

## 7. Déroulement détaillé

### T4.0 — Préparer le lot et relever la baseline

1. Vérifier `git status`, la branche cible et le SHA de départ (fusion T3 `a30d761...` ou descendant direct).
2. Vérifier que la PR #333 est fusionnée et que `kadi/io/csv.py`, `kadi/io/excel.py` et leurs tests sont présents.
3. Créer une branche T4 depuis la branche cible synchronisée.
4. Exécuter la suite de tests de référence et enregistrer les résultats, sans retoucher les tests historiques.
5. Confirmer que `.kadi_venv` est l’environnement utilisé.
6. Noter les versions effectives de Python, pandas et des outils qualité ; ne pas modifier le lockfile pour ce lot.

**Sortie :** baseline T4 datée, SHA enregistré, branche de travail propre.

### T4.1 — Caractériser les usages JSON historiques

1. Relire `kadi/kidas/sources/json_source.py` et sa classe parente pour identifier les comportements réellement hérités.
2. Rechercher les imports et instanciations de `JSONSource` / `JSONDataSource` dans `kadi/`, `tests/`, `examples/`, `scripts/` et la documentation.
3. Examiner les tests historiques portant sur les racines objet/liste, `flatten`, `flatten=False`, les listes imbriquées et les orientations.
4. Distinguer les comportements historiques des garanties désormais imposées par `io-contracts.md`.
5. Vérifier qu’aucun consommateur v2 ne dépend d’un dictionnaire en mémoire ou du retour booléen historique.

**Sortie :** tableau de caractérisation complété et liste des tests v2 à créer.

### T4.2 — Fermer les ambiguïtés du contrat JSON

1. Faire valider les règles de la section 3.4 : racines vides, membres non objets d’une liste, clés absentes, `null`, listes imbriquées et dictionnaires vides.
2. Faire valider le comportement de `sep`, les collisions d’aplatissement et les clés contenant le séparateur.
3. Décider explicitement le traitement des clés JSON dupliquées.
4. Définir les labels dupliqués ou dont la conversion en clé JSON crée une collision pour chaque orientation.
5. Définir les valeurs Pandas/NumPy/date prises en charge par l’écriture et les erreurs pour les objets non sérialisables.
6. Mettre à jour `io-contracts.md` dans la même PR si une clarification normative est nécessaire. Si le contrat n’est pas modifié, joindre une décision de lot approuvée et vérifier qu’elle ne le contredit pas.

**Sortie :** contrat JSON exécutable, sans décision implicite reportée dans le code.

### T4.3 — Créer `kadi.io.json` et ses primitives de validation

1. Créer `kadi/io/json.py` avec docstring de module en anglais.
2. Définir les annotations `PathInput` et `JsonOrient` au bon niveau de visibilité conformément au contrat partagé.
3. Implémenter les validations privées de `path`, extension, `flatten`, `sep`, `orient`, `indent`, `create_parents` et `data`.
4. Rejeter explicitement les booléens là où un entier est attendu (`indent`).
5. Garantir que les arguments invalides échouent avant toute création de répertoire ou ouverture de fichier.
6. Ne pas ajouter de fonction publique autre que `read_json` et `write_json` dans ce lot.

**Sortie :** surface interne stable et tests de validation d’arguments.

### T4.4 — Implémenter le parsing et la validation de la racine

1. Ouvrir le fichier avec un encodage UTF-8 strict et un context manager.
2. Traduire un JSON syntaxiquement invalide en `DataError`, sans exposer le contenu brut.
3. Traduire les erreurs de décodage UTF-8 en `DataError`.
4. Accepter un objet racine unique et une liste racine d’objets.
5. Rejeter une racine scalaire (`int`, `float`, `str`, `bool`, `null`) avec `ValidationError(argument="path")` conformément à `FR-IO-23`.
6. Appliquer la décision approuvée pour les listes contenant des valeurs qui ne sont pas des objets.
7. Appliquer la politique approuvée sur les objets vides, la liste vide et les clés JSON dupliquées.
8. Ne pas utiliser `errors="replace"`, de fallback d’encodage ou de conversion de racine non documentée.

**Sortie :** représentation interne d’enregistrements validés, avant aplatissement.

### T4.5 — Implémenter l’aplatissement

1. Implémenter une fonction privée récursive ou itérative qui parcourt les dictionnaires, sans modifier l’objet source.
2. Construire les noms de colonnes en joignant les clés avec `sep`.
3. Préserver les scalaires, les valeurs `null`, les chaînes vides et les sentinelles.
4. Préserver les listes comme valeurs atomiques, y compris les listes de dictionnaires.
5. Préserver les dictionnaires imbriqués vides conformément à la décision validée.
6. Avec `flatten=False`, conserver les dictionnaires imbriqués comme objets de cellule, sans `json_normalize` qui les transformerait implicitement.
7. Détecter les collisions entre chemins aplatis et appliquer l’erreur approuvée ; ne jamais écraser une valeur silencieusement.
8. Vérifier le comportement des clés contenant `sep`, des clés vides et des profondeurs importantes.

**Sortie :** lignes tabulaires prêtes à être assemblées en `DataFrame`.

### T4.6 — Implémenter `read_json`

1. Assembler les enregistrements dans un `DataFrame` sans réordonner les enregistrements.
2. Déterminer les colonnes selon la règle de première apparition approuvée.
3. Représenter les clés absentes et `null` conformément à `dataframe-contracts.md` §2.4.
4. Retourner un `RangeIndex` frais ; ne pas inventer de colonne d’index.
5. Vérifier les cas racine objet, liste d’objets, listes vides, objets vides, clés absentes et listes imbriquées.
6. Ne pas modifier le fichier source, ni conserver un état entre deux appels.

**Sortie :** `read_json(path, *, flatten=True, sep=".") -> pd.DataFrame` conforme.

### T4.7 — Implémenter `write_json`

1. Valider `data`, `path`, `orient`, `indent` et `create_parents` avant toute opération destructive.
2. Définir et tester les contraintes de représentabilité des labels selon l’orientation.
3. Sérialiser les quatre orientations uniquement ; toute autre valeur d’orientation lève `ValidationError(argument="orient")`.
4. Produire du JSON UTF-8 sans BOM, avec `force_ascii=False` si cette option est utilisée, et appliquer exactement `indent` (`2` par défaut, `None` pour la sortie compacte).
5. Convertir les valeurs manquantes selon la représentation JSON décidée (normalement `null`) ; ne pas remplacer les chaînes vides ou les sentinelles.
6. Préserver les listes et dictionnaires présents dans les cellules comme structures JSON imbriquées lorsque les valeurs sont sérialisables.
7. Garantir la non-mutation du `DataFrame`.
8. Préparer le document sérialisé avant d’ouvrir la cible ; privilégier un remplacement atomique pour ne pas laisser un document tronqué en cas d’échec.
9. Créer les répertoires parents seulement si `create_parents=True`.
10. Retourner `Path(path).resolve()` et vérifier l’idempotence logique/byte lorsque les options et les données sont identiques.

**Sortie :** `write_json(...) -> Path` conforme aux quatre orientations et aux conventions de fichier.

### T4.8 — Traduire les erreurs et sécuriser les messages

| Situation | Exception publique attendue |
|---|---|
| Type de chemin invalide, chemin blanc, extension invalide | `ValidationError(argument="path")` |
| Racine JSON scalaire | `ValidationError(argument="path")` |
| `flatten` / `sep` invalides | `ValidationError(argument="flatten" ou "sep")` |
| Orientation inconnue | `ValidationError(argument="orient")` |
| `indent` invalide ou booléen | `ValidationError(argument="indent")` |
| Objet autre qu’un `DataFrame` à écrire | `ValidationError(argument="data")` |
| Fichier absent, répertoire, permission ou erreur OS | `SourceUnavailableError(source=str(path))` |
| JSON malformé, UTF-8 invalide, structure non tabulaire ou collision de données décidée comme fatale | `DataError` |
| Échec de sérialisation non lié à un argument invalide | `DataError` |

Les exceptions Pandas et celles de la bibliothèque standard ne doivent pas fuir lorsqu’elles font partie des cas couverts par le contrat. Préserver une cause sûre via `raise ... from exc`. Ne jamais inclure le contenu JSON, des lignes complètes de données ou des secrets dans le message ou le journal (`CC-15`).

### T4.9 — Ajouter les tests unitaires

Créer `tests/unit/io/test_json.py`, organisé par exigence et comportement :

- présence, signatures et types des fonctions publiques ;
- lecture d’une liste d’objets et d’un objet unique ;
- racine scalaire pour `int`, `float`, chaîne, booléen et `null` ;
- JSON malformé, fichier vide, UTF-8 invalide, fichier absent, répertoire et erreur de permission ;
- aplatissement simple et profond, séparateur personnalisé, `flatten=False` ;
- listes imbriquées conservées, listes de dictionnaires conservées, dictionnaire imbriqué vide ;
- clés absentes, `null`, chaînes vides, espaces et sentinelles ;
- liste racine vide et objet racine vide ;
- collisions de chemins aplatis, clés contenant `sep` et clés dupliquées selon la décision de contrat ;
- écriture des quatre orientations et vérification du contenu via `json.loads` ;
- `indent=2`, `indent=None`, `create_parents=True/False` et retour `Path.resolve()` ;
- orientations invalides, `indent` invalide, booléens, type `data` invalide, extension invalide ;
- labels dupliqués ou convertis en clés ambiguës ;
- non-mutation du `DataFrame`, écritures répétées et erreurs de sérialisation.

Chaque test fonctionnel doit porter le marqueur `@pytest.mark.unit` et le marqueur `@pytest.mark.requirement("FR-IO-2x")` correspondant. N’ajouter un marqueur `use_case` que lorsqu’un scénario précis est réellement exercé.

### T4.10 — Ajouter les tests de propriétés et de sécurité

**Propriétés (`tests/property/io/test_json_properties.py`)**, uniquement si elles apportent une couverture indépendante :

- aplatissement déterministe pour des dictionnaires JSON générés sans collision ;
- aucune mutation de l’objet JSON utilisé par le helper de flattening ;
- préservation des listes comme valeurs atomiques ;
- pour des `DataFrame` générés dans le sous-ensemble JSON-compatible et des labels compatibles, écriture/relecture logique selon les orientations qui préservent les informations testées ;
- sérialisation reproductible pour les mêmes données et paramètres.

Ne pas générer sans restriction des valeurs Pandas non sérialisables puis exiger une égalité de round-trip. Restreindre le domaine Hypothesis aux types JSON explicitement pris en charge et documenter les pertes d’orientation.

**Sécurité (`tests/security/io/test_json_security.py`) :**

- import de `kadi.io.json` sans I/O ni chargement de module métier ;
- absence d’appel réseau et de lecture de variables d’environnement à l’import ;
- absence de `pickle`, `eval`, `exec` ou désérialiseur d’objets arbitraires ;
- parsing de JSON comme données uniquement, sans instanciation de classes provenant du document ;
- erreurs et logs ne révélant pas les valeurs sensibles du document ;
- absence de mutation de la source et du `DataFrame` ;
- gestion déterministe des documents profondément imbriqués ou invalides, sans fuite d’exception brute.

Ne pas ajouter de tests property/security purement décoratifs. Chaque test doit cibler un invariant ou un risque identifié.

### T4.11 — Exposer l’API et synchroniser la traçabilité

1. Ajouter `read_json`, `write_json` et `JsonOrient` à `kadi.io` selon la surface effectivement livrée et le contrat d’exports progressifs.
2. Ajouter `read_json` et `write_json` à `_LAZY_EXPORTS` et `__all__` de `kadi` ; ne pas exposer de classe `JSONSource` ni d’alias de compatibilité.
3. Mettre à jour `tests/test_root_api.py` : présence, `__all__`, résolution paresseuse, import sans effets de bord et absence des anciens exports JSON.
4. Mettre à jour les docstrings et la documentation d’usage API (anglais, ADR-0006) avec des exemples de lecture, flatten, `flatten=False` et des quatre orientations.
5. Mettre à jour la matrice de migration : `kadi.io` reste `in_progress`, les chemins de tests incluent JSON et l’état fonctionnel devient `v2.0.0_io_csv_excel_json_in_progress` (ou la convention effective retenue dans le registre).
6. Mettre à jour `module-migration-status.md` dans la même PR.
7. Mettre à jour les références normatives si les clarifications de T4 ont été approuvées.
8. Ne promouvoir ni `kadi.io` à `quality_validated`, ni `kadi.root` à un statut qui ne lui est pas encore applicable.

**Sortie :** fonctions JSON disponibles publiquement, tests racine cohérents et registre conforme.

### T4.12 — Qualité, typage, documentation et intégration CI

- Ruff lint et formatage sans nouvelle exception locale.
- `mypy kadi/io` et `mypy --strict kadi/io` sans erreur.
- `lint-imports` sans violation ; aucun import interne interdit ajouté.
- Tous les doctests et tests ciblés passent.
- La matrice de tests Python 3.12, 3.13 et 3.14 passe.
- Aucun extra JSON n’est créé ; `pyproject.toml` et `uv.lock` restent inchangés, sauf nécessité démontrée et approbation explicite.
- Vérifier les seuils de complexité configurés dans le dépôt et la couverture du sous-module.
- Les tests unitaires restent hors réseau ; aucun test T4 ne dépend d’un service externe.
- Le rapport de PR distingue les jobs bloquants des intégrations éventuellement tolérées par `continue-on-error`.

## 8. Matrice exigences → code → tests

| Exigence | Comportement à démontrer | Code cible | Tests principaux |
|---|---|---|---|
| `FR-IO-20` | Liste d’objets JSON convertie en `DataFrame` ; objet unique accepté selon le contrat §3.3 | `read_json`, validation racine, conversion records | `tests/unit/io/test_json.py` : liste, objet, liste vide, objet vide, membres invalides |
| `FR-IO-21` | Dictionnaires imbriqués convertis en colonnes à notation pointée | helper privé de flattening, `read_json` | tests unitaires flatten simple/profond, `sep`, listes imbriquées, collisions |
| `FR-IO-22` | Écriture des orientations `records`, `index`, `columns`, `values` | `write_json` | tests paramétrés : structure JSON, nulls, labels, indent, relecture logique |
| `FR-IO-23` | Racine scalaire refusée avec `ValidationError` | validation de racine dans `read_json` | tests paramétrés `int`, `float`, `str`, `bool`, `null` |
| `CC-03` | Validation stricte des arguments, sans accepter `bool` comme entier | validateurs privés | tests valeurs valides, types invalides, bornes |
| `CC-07` | Import sans I/O ni effet de bord | module et exports | tests security en sous-processus si nécessaire |
| `CC-11` | API et documentation technique en anglais | signatures, docstrings, messages, docs | revue API/docstrings et tests de signature |
| `CC-14` | Écriture reproductible et non mutante | `write_json` | tests répétition, snapshot DataFrame, comparaison des sorties |
| `CC-15` | Pas de contenu sensible dans erreurs/logs | traduction d’erreurs et logging | tests security de non-fuite |

Les tests doivent utiliser les identifiants de requirements exacts présents dans `EXIGENCE.md`. Une exigence ne doit pas être considérée couverte par le seul fait qu’un test appelle la fonction correspondante.

## 9. Organisation cible des fichiers

### 9.1 Production

```text
kadi/
├── __init__.py              # read_json / write_json via PEP 562
└── io/
    ├── __init__.py          # exports progressifs
    └── json.py              # read_json, write_json, JsonOrient
```

Le lot ne doit pas déplacer ou modifier les implémentations CSV et Excel.

### 9.2 Tests

```text
tests/
├── unit/
│   └── io/
│       └── test_json.py
├── property/
│   └── io/
│       └── test_json_properties.py       # si invariants utiles
├── security/
│   └── io/
│       └── test_json_security.py         # si risques dédiés utiles
└── test_root_api.py                      # exports et résolution paresseuse
```

Ne créer aucun dossier ou fichier vide. Les tests d’intégration intermodules restent dans `tests/integrations/io_processing/` et ne sont ajoutés que si T4 réalise réellement un scénario traversant plusieurs modules. Les tests du sous-module JSON restent dans `tests/unit/io`, `tests/property/io` et `tests/security/io`.

## 10. Commandes de validation

Toutes les commandes sont exécutées depuis la racine du dépôt avec `.kadi_venv` et `uv --locked`.

### 10.1 Vérifier l’environnement et la branche

```bash
git status --short --branch
git rev-parse HEAD
git log -1 --oneline
uv lock --check
uv run --locked python --version
uv run --locked python -c "import pandas as pd; print(pd.__version__)"
```

### 10.2 Tests unitaires JSON

```bash
uv run --locked python -m pytest tests/unit/io/test_json.py -v --tb=short
```

### 10.3 Tests property et security

```bash
uv run --locked python -m pytest tests/property/io/test_json_properties.py -v --tb=short
uv run --locked python -m pytest tests/security/io/test_json_security.py -v --tb=short
```

Adapter ces commandes si l’un des deux fichiers n’est pas justifié ; ne pas créer un fichier vide pour faire passer une commande.

### 10.4 Tests I/O, API racine et doctests

```bash
uv run --locked python -m pytest \
  tests/unit/io \
  tests/property/io \
  tests/security/io \
  tests/test_root_api.py \
  --doctest-modules kadi/io \
  -v --tb=short
```

### 10.5 Qualité statique et architecture

```bash
uv run --locked ruff check kadi/io kadi/__init__.py tests/unit/io tests/property/io tests/security/io tests/test_root_api.py
uv run --locked ruff format --check kadi/io kadi/__init__.py tests/unit/io tests/property/io tests/security/io tests/test_root_api.py
uv run --locked ruff check --select C901 --config "lint.mccabe.max-complexity=10" kadi/io
uv run --locked mypy kadi/io
uv run --locked mypy --strict kadi/io
uv run --locked lint-imports
```

### 10.6 Suite complète et CI

```bash
uv run --locked python -m pytest tests/ -v --tb=short \
  --cov=kadi --cov-report=term-missing --cov-report=xml --cov-fail-under=70
```

Contrôles attendus dans GitHub Actions :

- Secrets Scan réussi ;
- Quality : import contracts, Ruff, Mypy et tests ciblés réussis ;
- tests complets Python 3.12, 3.13 et 3.14 réussis ;
- intégrations réseau rapportées séparément et non assimilées à un succès si le job est toléré ;
- aucune étape obligatoire ignorée ou exécutée avec `continue-on-error`.

Aucun job `xls` supplémentaire n’est requis pour T4 : le job créé en T3 doit continuer à passer et ne doit pas être supprimé.

## 11. Politique de documentation et de traçabilité

- Code, API publique, annotations, docstrings, commentaires, messages d’erreur et documentation technique en anglais (ADR-0006).
- Le présent plan de pilotage peut rester en français.
- Documenter les signatures et exemples des deux fonctions publiques.
- Décrire les quatre orientations avec des exemples JSON compacts et lisibles.
- Documenter explicitement les pertes de représentation : index omis par `records`/`values`, colonnes et index omis par `values`, labels textuels dans les orientations objet, valeurs manquantes représentées en JSON `null`.
- Documenter la distinction entre objet racine (un enregistrement) et liste racine (plusieurs enregistrements).
- Documenter que les listes imbriquées sont des valeurs et ne sont pas aplaties.
- Documenter les erreurs publiques avec leurs arguments `ValidationError` et les conditions `DataError` / `SourceUnavailableError`.
- Mettre à jour `module-migration-registry.json` et `module-migration-status.md` sans promouvoir prématurément `kadi.io`.
- Relier chaque test à `FR-IO-20` à `FR-IO-23` et aux exigences transverses réellement exercées.
- Ne pas modifier `tests/reference/` ni les oracles gelés.

## 12. Proposition de découpage de la PR T4

### Inclus

- `kadi/io/json.py` ;
- exports `kadi/io/__init__.py` et `kadi/__init__.py` ;
- tests unitaires JSON et tests property/security justifiés ;
- tests API racine ;
- clarification normative approuvée de `io-contracts.md`, si nécessaire ;
- documentation technique du JSON ;
- registre et état de migration qualité ;
- ce plan, avec fiche de clôture complétée après validation.

### Exclus

- refonte des modules CSV ou Excel ;
- implémentation de NetCDF, API distante ou dispatch générique ;
- migration de `kadi.kidas` ou des consommateurs météo/marché ;
- changement des dépendances de production, de `pyproject.toml` ou de `uv.lock` sans justification ;
- nettoyage global de la documentation historique hors des références nécessaires à T4.

### Revue de PR

La revue doit vérifier en priorité :

1. la conformité exacte des signatures et des racines JSON acceptées ;
2. l’absence de perte silencieuse pendant l’aplatissement (listes, clés absentes, collisions, objets vides) ;
3. les différences de représentation entre les quatre orientations ;
4. la traduction de toutes les erreurs du parseur et du sérialiseur ;
5. la non-mutation, l’encodage UTF-8 et la reproductibilité ;
6. l’absence de dépendance interne interdite et d’effets de bord à l’import ;
7. la synchronisation des exports racine, tests, exigences et registre qualité.

## 13. Risques et mesures de maîtrise

| Risque | Conséquence | Mesure de maîtrise |
|---|---|---|
| Contrat ambigu sur les racines vides ou les listes non homogènes | Résultats Pandas imprévisibles ou incompatibles | Décider et documenter avant le code ; tests explicites. |
| Aplatissement des tableaux imbriqués | Multiplication de colonnes artificielles et perte de structure | Conserver les listes comme valeurs atomiques conformément au contrat. |
| Collision entre clé littérale et chemin aplati | Écrasement silencieux d’une valeur | Détecter les collisions et lever l’erreur approuvée. |
| Clés JSON dupliquées | Perte d’une valeur à la lecture | Décider une politique stricte et la tester. |
| Conversion silencieuse UTF-8 | Corruption de caractères | Décodage strict et `DataError`. |
| Orientations objet avec labels ambigus | Clés JSON dupliquées ou perte de ligne/colonne | Validation des labels selon l’orientation. |
| Différences entre types Pandas et types JSON | Round-trip non fidèle | Sous-ensemble de types documenté ; tests sur la structure JSON réelle. |
| Exceptions brutes de `json`/Pandas | API instable et fuite de détails | Frontière d’erreur `kadi.errors`, causes sûres et tests d’erreur. |
| Écriture interrompue | Fichier cible incomplet | Sérialiser avant ouverture et privilégier un remplacement atomique. |
| Régression des exports progressifs | Import racine cassé ou symbole fantôme | Tests de signature, `__all__`, PEP 562 et absence des anciens aliases. |
| Dégradation de la frontière des couches | Couplage avec sources ou modules métier | `lint-imports` bloquant et test d’import indépendant. |

## 14. Critères d’acceptation de T4

### 14.1 Contrat et architecture

- [x] Les signatures publiques sont exactement celles du §3.3.
- [x] Toutes les ambiguïtés pertinentes de la section 3.4 sont décidées et documentées (`io-contracts.md` §3.3).
- [x] `kadi.io.json` n’importe aucun module interne autre que `kadi.errors`.
- [x] Le module n’effectue aucune I/O ni import coûteux à l’import.
- [x] Aucun shim, alias ou classe historique JSON n’est réintroduit.
- [x] `JsonOrient`, `read_json` et `write_json` sont exportés selon la politique progressive approuvée.

### 14.2 Exigences fonctionnelles

- [x] `FR-IO-20` : liste d’objets JSON lue en `DataFrame`.
- [x] Objet racine unique traité comme un enregistrement selon le contrat.
- [x] `FR-IO-21` : objets imbriqués aplatis avec notation séparée par `sep`.
- [x] Les listes imbriquées restent des valeurs et ne sont pas aplaties.
- [x] `flatten=False` conserve les objets imbriqués.
- [x] Clés absentes, nulls, chaînes vides, sentinelles et ordre des colonnes respectent les décisions approuvées.
- [x] `FR-IO-22` : les quatre orientations JSON sont prises en charge.
- [x] Les pertes de représentation propres aux orientations sont documentées et testées.
- [x] `FR-IO-23` : les racines scalaires lèvent `ValidationError(argument="path")`.
- [x] Les JSON invalides, UTF-8 invalides et structures non tabulaires produisent l’erreur contractuelle.
- [x] `write_json` écrit en UTF-8, ne mute pas le `DataFrame`, respecte `indent` et `create_parents`, et retourne un `Path` résolu.

### 14.3 Qualité, robustesse et sécurité

- [x] Tests unitaires JSON complets et traçables aux exigences.
- [x] Tests property/security ajoutés lorsqu’ils démontrent des invariants ou risques spécifiques.
- [x] Ruff lint et format passent sans nouvelle dérogation.
- [x] Mypy strict passe sur `kadi/io`.
- [x] Import-linter passe sans violation.
- [x] Doctests et API racine passent.
- [x] Suite complète passe sur Python 3.12, 3.13 et 3.14 (vérifiée en CI sur `f412bb7` : `820 passed, 1 skipped, 4 deselected` sur chaque version et `33 passed` sur `tests-xls` ; re-vérification CI en attente sur le commit de correctif UTF-8).
- [x] Aucune dépendance ni modification de lockfile non approuvée.
- [x] Aucun oracle gelé modifié.
- [x] Registre maintenu à `in_progress` jusqu’à l’achèvement des lots I/O restants.
- [ ] PR revue et CI bloquante acceptée avant fusion.

## 15. Conditions de passage au lot suivant

T4 est considéré comme terminé lorsque `read_json` et `write_json`, leurs exports, les tests, la documentation et les contrôles qualité sont intégrés dans `refactor/v2.0.0`.

Le lot suivant du plan parent est **T5 — `kadi.io.netcdf`**. Il ne commence qu’après résolution de G3 (politique des dépendances NetCDF et nom exact de l’extra optionnel). T4 ne doit pas anticiper cette décision ni son implémentation. En particulier :

- aucune fonction NetCDF, API distante ou dispatch générique ne doit être ajoutée comme placeholder ;
- `kadi.io` reste `in_progress` tant que les lots T5/T6 ne sont pas achevés ;
- les contrats transverses et les tests des modules déjà livrés doivent continuer à passer.

## 16. Fiche de clôture T4 — à compléter après exécution

**Statut :** implémentation et correctif UTF-8 atomique vérifiés localement sur `feat/io-json` ; CI vérifiée sur `f412bb7` (16/16 checks verts) et à re-vérifier sur le commit de correctif avant fusion dans `refactor/v2.0.0`.

| Élément | Résultat / preuve |
|---|---|
| Commit de départ | `a30d76140af02a1706fa4d762197ae502727ab26` (fusion PR #333 T3) ; baseline vérifiée : `793 passed, 1 skipped, 4 deselected` |
| Commit final T4 | En attente de commit et fusion de la PR T4 |
| Contrat JSON | Clarifications §3.4 approuvées par le mainteneur et inscrites dans `docs/specifications/contracts/io-contracts.md` §3.3 |
| Racine objet unique | Vérifié : objet unique converti en `DataFrame` 1 ligne (`RangeIndex(0, 1)`) |
| Liste racine vide / objet racine vide | Vérifié : `[]` -> `0x0` (`RangeIndex(0)`), `{}` -> `1x0` (`RangeIndex(0, 1)`) |
| Listes d’objets et membres non objets | Vérifié : liste d'objets -> N lignes ; élément scalaire, `null` ou sous-liste -> `DataError` ; racine scalaire -> `ValidationError(argument="path")` |
| Aplatissement et séparateur personnalisé | Vérifié : aplatissement itératif des `dict` avec `sep` (simple ou multi-caractères) ; `flatten=False` conserve les `dict` en cellules sans `json_normalize` |
| Listes imbriquées / dictionnaires vides | Vérifié : listes et listes de `dict` conservées atomiquement ; `{}` imbriqué conservé tel quel |
| Clés absentes, nulls, chaînes vides et sentinelles | Vérifié : union des colonnes par première apparition, `null`/absents -> NA, `""`/`"   "`/`"N/A"`/`"unknown"`/`-999` préservés verbatim |
| Collisions et clés JSON dupliquées | Vérifié : collisions de chemins aplatis et clés JSON dupliquées dans un objet rejetées par `DataError` |
| Orientations `records`, `index`, `columns`, `values` | Vérifié : 4 orientations testées via `json.loads`, collisions de labels rejetées selon `orient`, écriture atomique UTF-8 sans BOM (`ensure_ascii=False`), non-mutation |
| Encodage UTF-8 et erreurs de parsing | Vérifié : UTF-8 strict (zéro `errors="replace"`), rejet JSON vide/malformé, rejet `NaN`/`Infinity` non RFC 8259 et `RecursionError` -> `DataError` |
| Tests unitaires | `tests/unit/io/test_json.py` : 22 tests passés (`FR-IO-20..23`, `CC-01`, `CC-03`, `CC-11`, `CC-14`, incluant surrogate UTF-8 isolé -> `DataError` et nettoyage temporaire garanti), couverture `kadi/io/json.py` : **96 %** (lignes et branches) |
| Tests property | `tests/property/io/test_json_properties.py` : 2 propriétés Hypothesis (`derandomize=True`) passées (aplatissement déterministe/non-mutant et round-trip `records` reproductible) |
| Tests security | `tests/security/io/test_json_security.py` : 4 tests passés (`CC-07` en sous-processus, scan AST anti-`pickle`/`eval`/`exec`/`json_normalize`/`errors="replace"`, imbrication profonde/`RecursionError`, non-fuite `CC-15`) |
| Exports `kadi.io` et `kadi` | `kadi.io.__all__` inclut `JsonOrient`, `read_json`, `write_json` ; `kadi.__all__` et `_LAZY_EXPORTS` exposent `read_json` et `write_json` ; aucun `JSONSource` ni alias v1 |
| Ruff / format | `ruff check`, `ruff format --check` (15 fichiers) et `ruff check --select C901 --config "lint.mccabe.max-complexity=10" kadi/io` : 0 erreur |
| Mypy strict | `mypy kadi/io` et `mypy --strict kadi/io` : 0 erreur sur 4 fichiers source |
| Import-linter | `lint-imports` : 49 fichiers, 99 dépendances, 4 contrats respectés, 0 violation |
| Doctests et tests API racine | `tests/unit/io`, `tests/property/io`, `tests/security/io`, `tests/test_root_api.py`, `tests/test_ci_quality_scope.py`, `--doctest-modules kadi/io` : `143 passed, 1 skipped` (`xlrd`) |
| Suite complète Python 3.12 / 3.13 / 3.14 | CI GitHub Actions vérifiée sur PR #334 (`f412bb7`, 16/16 checks verts) : Python 3.12 / 3.13 / 3.14 à `820 passed, 1 skipped, 4 deselected` (couverture globale **80,34 %**), `Excel optional extra (.xls, Python 3.12)` à `33 passed` ; suite locale après correctif UTF-8 (`--extra dev`, Python 3.14.4) : `821 passed, 1 skipped, 4 deselected` (re-vérification CI attendue après push) |
| CI Secrets Scan / Quality / Tests | Vérifiés sur `f412bb7` : Secrets Scan, Quality, Import contracts, Ruff, Mypy, Tests ciblés, Python 3.12/3.13/3.14, `tests-xls` et CodeQL tous réussis ; intégrations réseau rapportées séparément (2 réussies, 2 timeouts CHIRPS tolérés par `continue-on-error`, non imputables à T4) ; Codecov non bloquant sans jeton |
| Dépendances / lockfile | `uv lock --check` réussi (93 paquets), aucune modification de `pyproject.toml` ni de `uv.lock` |
| Registre `kadi.io` | `in_progress` (`v2.0.0_io_csv_excel_json_in_progress`) dans `module-migration-registry.json` et `module-migration-status.md` |
| Réserves et écarts | Aucune divergence contractuelle. Réserves externes non bloquantes : timeouts réseau CHIRPS préexistants et absence de jeton Codecov. |
| Revue PR et fusion | PR #334 ouverte ; re-vérification CI sur le commit de correctif UTF-8 et fusion en attente |

**T4 n’est clôturée qu’après acceptation des preuves, revue de PR et fusion dans `refactor/v2.0.0`.** La réussite de quelques lectures nominales ne suffit pas : les quatre orientations d’écriture, les structures imbriquées, les erreurs, les exports et les règles de représentation doivent être vérifiés.
