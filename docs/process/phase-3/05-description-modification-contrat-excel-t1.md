# Description de la modification — Clarification du contrat Excel de `kadi.io`

## 1. Contexte

Le T1 (`io-contracts.md`) définit déjà l'API publique Excel de `kadi.io` : `list_sheets()`, `read_excel()` et `write_excel()`. Il fixe également les grandes lignes de la prise en charge de `.xlsx` et `.xls`, de la détection automatique de l'en-tête et du traitement des cellules fusionnées.

Certains comportements restent toutefois insuffisamment spécifiés pour permettre l'implémentation de T3 sans décisions implicites. Cette modification vise à rendre ces règles normatives, déterministes et testables avant le développement du lecteur et du writer Excel.

## 2. Objectif

Compléter le contrat Excel dans `io-contracts.md` afin que deux implémentations conformes produisent les mêmes résultats pour les cas limites importants. La modification est documentaire : elle ne doit pas encore introduire de code de production ni modifier les dépendances.

## 3. Modifications à apporter

### 3.1. Définir précisément `header="auto"`

Documenter les règles suivantes :

- La détection est effectuée indépendamment pour chaque feuille sélectionnée.
- La recherche est limitée aux 15 premières lignes de la feuille, conformément à la borne historique `_MAX_HEADER_SCAN_ROWS`.
- Chaque ligne candidate est évaluée selon le nombre de cellules non vides. Une cellule est considérée comme vide si elle est une cellule Excel vide (`None` sous `openpyxl`, `XL_CELL_EMPTY` ou `XL_CELL_BLANK` sous `xlrd`) ou une valeur manquante selon `dataframe-contracts.md` section 2.4 (`None`, `NaN`, `pd.NA`, `NaT`) ; les chaînes explicites (`""` ou espaces) stockées comme texte sont considérées comme non vides.
- La ligne ayant le plus grand nombre de cellules non vides est retenue comme en-tête. En cas d'égalité, la première ligne rencontrée est retenue.
- Les lignes précédant l'en-tête sont ignorées dans le DataFrame retourné.
- Si aucune ligne non vide n'est trouvée dans la fenêtre de recherche, la lecture échoue avec `DataError`.
- La détection automatique est une heuristique : lorsqu'une ligne d'en-tête est connue, l'appelant peut fournir explicitement son indice avec `header=<int>`.
- Un indice explicite doit être un entier supérieur ou égal à zéro et désigner une ligne existante de la feuille ; sinon, lever `ValidationError`.

Préciser que `bool` n'est pas accepté comme indice, même si `bool` est un sous-type de `int` en Python.

### 3.2. Rendre le traitement des cellules fusionnées non ambigu

Remplacer la formulation actuelle, qui mélange traitement automatique des fusions `.xlsx` et sélection explicite de colonnes, par des règles sans effet de bord :

- Le remplissage ne concerne que les véritables plages fusionnées reconnues dans le fichier Excel.
- Pour chaque plage fusionnée, la valeur de sa cellule supérieure gauche est propagée uniquement dans les cellules vides de cette même plage.
- Aucune propagation globale (`ffill`) ne doit être appliquée au DataFrame.
- Une cellule vide qui ne fait pas partie d'une plage fusionnée doit rester vide.
- Lorsque `fill_merged_cols=None`, le traitement automatique s'applique par coordonnées de cellules aux colonnes couvertes par les plages fusionnées d'un fichier `.xlsx` (y compris en présence d'en-têtes dupliqués).
- Lorsque `fill_merged_cols` est fourni, seules les colonnes nommées dans cette séquence sont traitées ; les autres colonnes restent inchangées.
- Toute colonne demandée dans `fill_merged_cols` qui est absente du DataFrame ou qui correspond à plusieurs colonnes dupliquées provoque `ValidationError(argument="fill_merged_cols")`.
- Pour `.xls`, ne pas promettre de remplissage automatique des cellules fusionnées : le contrat doit indiquer explicitement que cette fonctionnalité est limitée à `.xlsx` dans T3 (`fill_merged_cols=None` n'applique aucune propagation et un `fill_merged_cols` non vide provoque `ValidationError(argument="fill_merged_cols")`).

Cette règle évite de reproduire le comportement historique trop large de `ffill(axis=0)`, qui pouvait propager des valeurs dans des cellules ordinaires sans rapport avec une fusion.

### 3.3. Définir le périmètre d'écriture

Préciser que :

- `write_excel()` écrit uniquement au format `.xlsx` dans T3.
- Une extension autre que `.xlsx`, notamment `.xls`, provoque `ValidationError`.
- La dépendance `openpyxl` est utilisée pour l'écriture `.xlsx`.
- La dépendance `xlrd` et l'extra `xls` concernent uniquement la lecture des fichiers `.xls` ; ils ne rendent pas possible leur écriture.
- Le comportement existant du contrat est conservé : création des répertoires parents si `create_parents=True`, nom de feuille non vide, écriture déterministe et retour du chemin sous forme de `Path`.

### 3.4. Préciser les validations des paramètres de feuille

Ajouter les règles suivantes :

- `sheet` accepte un nom de feuille (`str`) ou un indice entier (`int`) commençant à zéro.
- Un booléen n'est pas un indice de feuille valide.
- Un nom inexistant ou un indice négatif/hors limites provoque `ValidationError`.
- `header` accepte uniquement `"auto"` ou un indice entier non négatif ; un booléen est refusé.
- Les noms fournis dans `fill_merged_cols` doivent correspondre à des colonnes présentes dans le DataFrame lu.

### 3.5. Fixer la traduction des erreurs

Confirmer dans le contrat la correspondance suivante :

| Situation | Exception publique |
|---|---|
| Fichier inexistant ou source inaccessible | `SourceUnavailableError` |
| Classeur illisible ou fichier Excel corrompu | `DataError` |
| Feuille inconnue ou indice hors limites | `ValidationError` |
| Indice d'en-tête invalide ou colonne de fusion inconnue | `ValidationError` |
| Dépendance `xlrd` absente lors de la lecture d'un `.xls` | `ConfigurationError(key="xlrd", extra="xls")` |

Les exceptions techniques des moteurs Excel ne doivent pas être exposées directement par l'API publique.

## 4. Fichiers concernés

| Fichier | Modification |
|---|---|
| `io-contracts.md` | Ajouter les règles normatives des sections 3.1 à 3.5. |
| `t1-decision-log.md` | Ajouter une entrée de clarification indiquant les décisions retenues et leur justification. |
| `04-plan-t2-kadi-io-csv.md` | Aucune modification requise, sauf si le plan fait référence à une règle Excel désormais clarifiée. |
| Plan T3 / lot Excel | Aligner les critères d'acceptation et les tests sur le contrat précisé. |

Ne pas modifier `pyproject.toml`, `uv.lock`, les modules Python, les tests de production ni le registre de migration dans cette modification documentaire.

## 5. Tests à prévoir dans T3

La clarification du contrat doit se traduire ultérieurement par des tests couvrant au minimum :

1. Détection automatique sur deux feuilles ayant des lignes d'en-tête différentes.
2. Recherche limitée aux 15 premières lignes, choix déterministe en cas d'égalité et distinction explicite entre cellules vides (`None` / `XL_CELL_EMPTY` / `XL_CELL_BLANK` / valeurs manquantes) et chaînes explicites (`""` ou espaces) lors de la détection automatique.
3. Feuille vide ou fenêtre de détection entièrement vide.
4. Indice d'en-tête explicite valide, négatif, hors limites ou de type booléen.
5. Remplissage des seules vraies plages fusionnées dans un `.xlsx` (y compris par coordonnées avec `fill_merged_cols=None` en présence d'en-têtes dupliqués).
6. Conservation des cellules vides ordinaires qui ne sont pas fusionnées.
7. Restriction du remplissage aux colonnes indiquées dans `fill_merged_cols`.
8. Rejet par `ValidationError(argument="fill_merged_cols")` d'un nom de colonne absent, d'un nom correspondant à plusieurs colonnes dupliquées ou d'un `fill_merged_cols` non vide sur un fichier `.xls`.
9. Lecture `.xls` avec `xlrd` installé et erreur `ConfigurationError` lorsque l'extra est absent.
10. Écriture `.xlsx`, rejet de `.xls` et des extensions non prises en charge.
11. Erreurs normalisées pour fichier absent, classeur corrompu et feuille inconnue.
12. Préservation des noms de colonnes source et production d'un `RangeIndex` frais.

## 6. Hors périmètre

Cette modification ne doit pas :

- implémenter `kadi.io.excel` ;
- modifier les dépendances ou les extras ;
- réintroduire `ExcelSource` ou une classe de compatibilité ;
- modifier les conventions générales des DataFrames définies dans `dataframe-contracts.md` ;
- traiter la divergence de comptage des tests relevée dans le rapport T0 (712 tests passés contre 721 tests et doctests dans le statut de migration), qui doit faire l'objet d'une clarification documentaire séparée si elle reste pertinente.

## 7. Critères d'acceptation de la modification

- [x] `io-contracts.md` décrit sans contradiction la détection automatique des en-têtes.
- [x] Le comportement des cellules fusionnées est défini sans autoriser de `ffill` global.
- [x] La prise en charge en lecture et en écriture de `.xlsx` et `.xls` est explicitement distinguée.
- [x] Les types et limites des paramètres `sheet`, `header` et `fill_merged_cols` sont spécifiés.
- [x] Les exceptions publiques attendues sont documentées.
- [x] `t1-decision-log.md` trace les décisions et leurs justifications.
- [x] Aucun code de production, test, fichier de dépendances ou registre de migration n'est modifié.
- [x] Le plan T3 peut être exécuté sans nouvelle décision implicite sur ces comportements.

## 8. Résultat attendu

À l'issue de cette modification documentaire, le contrat Excel de T1 est suffisamment précis pour servir de référence unique à l'implémentation de T3 et à sa suite de tests. Le développement pourra alors commencer sans devoir interpréter ou compléter les règles de comportement au fil du code.
