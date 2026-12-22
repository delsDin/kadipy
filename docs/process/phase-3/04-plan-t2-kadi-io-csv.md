# T2 — Plan d’implémentation de `kadi.io.csv`

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 |
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| Phase | 3 — `kadi.io` et `kadi.processing` |
| Tâche | T2 — `kadi.io.csv` |
| Statut | PR #331 ouverte et fusionnable sur `feat/io-csv` (`9b2667a` validé en CI) ; prête pour revue finale et fusion |
| Environnement de référence | `.kadi_venv` |
| Plan parent | `01-plan-implementation-io-processing.md` |
| Tâche précédente | T1 — Contrats publics et décisions d’architecture |
| Plan précédent | `03-plan-t1-contrats-publics-et-decisions-architecture.md` |

> **Règle de T2 : implémenter le contrat CSV v2, pas reproduire la classe historique.** T2 construit une API de lecture et d’écriture CSV explicite, testable et typée. La caractérisation v1 sert à identifier les comportements utiles et les défauts à ne pas reconduire. Elle ne constitue pas une promesse de compatibilité.

> **Mise à niveau du 21 décembre 2026 :** ce plan intègre l’audit T0 livré par la [PR #329](https://github.com/delsDin/kadipy/pull/329) (fusionnée, commit `950dc79`) et les contrats/ADR de la [PR #330](https://github.com/delsDin/kadipy/pull/330) (branche `docs/phase3-t1-contracts`, commit `46694be`). Les documents de la PR #330 sont la base de conception de cette révision.

---

## 1. Objectif

Implémenter et valider `kadi.io.csv` conformément aux exigences `FR-IO-01` à `FR-IO-08`, au contrat public accepté de `io-contracts.md`, au contrat tabulaire de `dataframe-contracts.md` et aux décisions de T1. Les signatures ne sont plus à choisir dans T2 : elles sont fixées comme suit.

```python
def read_csv(
    path: PathInput,
    *,
    encoding: str = "auto",
    sep: str = "auto",
    decimal: Literal["auto", ".", ","] = "auto",
    nrows: int | None = None,
    skip_rows: int = 0,
) -> pd.DataFrame: ...


def write_csv(
    data: pd.DataFrame,
    path: PathInput,
    *,
    index: bool = False,
    create_parents: bool = True,
) -> Path: ...
```

À la clôture de T2, un utilisateur doit pouvoir :

1. lire un fichier CSV local avec un `PathInput` (`str | os.PathLike[str]`) et obtenir un `DataFrame` avec un `RangeIndex` frais ;
2. détecter automatiquement l’encodage de façon déterministe parmi UTF-8 (y compris UTF-8-SIG), Latin-1 et CP1252, ou fournir un encodage explicite reconnu par Python ;
3. détecter automatiquement l’un des séparateurs `,`, `;`, tabulation et `|`, ou fournir un séparateur explicite conforme à la clarification contractuelle ;
4. utiliser `decimal="auto"` pour reconnaître `.` ou `,` lorsque le résultat est non ambigu, ou imposer l’un de ces deux séparateurs ;
5. appliquer `nrows` et `skip_rows` après validation de leurs bornes ;
6. recevoir les exceptions KadiPy prévues pour les arguments invalides, les sources indisponibles et les contenus malformés ;
7. écrire un `DataFrame` en UTF-8 avec fins de ligne `\n`, retourner le chemin résolu, créer les parents par défaut et contrôler l’écriture de l’index avec `index`.

Les colonnes brutes sont conservées telles que lues ; le lecteur ne normalise pas les noms et retourne un `RangeIndex`. Les valeurs vides, chaînes blanches et sentinelles ne sont pas converties silencieusement en valeurs manquantes. Le contrat public reste indépendant des détails de pandas, de `chardet` et de l’ancienne classe `CSVSource`.

## 2. Références normatives

La priorité d’application est la suivante. Les documents présents dans la branche cible après fusion de T1 prévalent sur les plans de travail et les comportements historiques.

1. `docs/specifications/EXIGENCE.md` — exigences `FR-IO-01..08` et contrats transverses concernés (`CC-01`, `CC-03`, `CC-07`, `CC-11`, `CC-14`, `CC-15`).
2. `docs/specifications/CORE-CONTRACTS.md` — frontières d’import, hiérarchie des exceptions et exigences du socle.
3. `docs/specifications/contracts/io-contracts.md` — **source normative des signatures, chemins, erreurs, détection et écriture CSV**.
4. `docs/specifications/contracts/dataframe-contracts.md` — `RangeIndex`, conservation des noms de colonnes, valeurs manquantes et invariants tabulaires.
5. ADR applicables : ADR-0002 (responsabilité de `kadi.io`), ADR-0004 (absence de garantie de compatibilité v1.x), ADR-0006 (langue), ADR-0007 (transport HTTP, sans impact direct sur CSV) et ADR-0009 (extras optionnels, sans changement de dépendances CSV).
6. `docs/audit/phase-3/t0-audit-initial.md` et `docs/audit/quality/module-migration-status.md` — état historique, baseline, dépendances et gouvernance établis par T0.
7. `docs/process/phase-3/01-plan-implementation-io-processing.md` et le présent plan — séquencement opérationnel, sans pouvoir modifier implicitement un contrat normatif.
8. `pyproject.toml`, `uv.lock`, configuration pytest/mypy/Ruff/import-linter, workflows CI et registre de migration — état réel des outils sur la branche cible.

Références de livraison : [PR #329 — audit T0, fusionnée](https://github.com/delsDin/kadipy/pull/329) ; [PR #330 — contrats T1, ouverte lors de cette révision](https://github.com/delsDin/kadipy/pull/330). Le commit de la PR #330 consulté est `46694be`.

En cas de contradiction entre deux documents normatifs, ne pas choisir silencieusement : consigner l’écart et obtenir une clarification approuvée avant d’implémenter le comportement concerné. Un plan d’exécution ne peut pas compléter de sa propre initiative un contrat public incomplet.

## 3. Préconditions et portes d’entrée

T2 ne commence son implémentation de production qu’après vérification des préconditions suivantes.

### 3.1 Préconditions générales

- [x] T0 est livré par la PR #329 fusionnée ; son inventaire, sa baseline et son audit des dépendances sont la base de caractérisation.
- [x] La PR #330 est fusionnée dans `refactor/v2.0.0` ; son commit de fusion et les versions finales de `io-contracts.md`, `dataframe-contracts.md`, ADR-0007, ADR-0009 et du journal de décisions sont enregistrés dans la fiche d’entrée T2. Si le contenu change pendant la revue, relire le présent plan et l’aligner avant le code.
- [x] Le SHA de départ de T2 est relevé sur la branche cible à jour ; la baseline courante est exécutée ou comparée aux résultats T0 sans supposer que le SHA historique est encore la tête de branche.
- [x] Les signatures reproduites à la section 1 sont identiques à celles de `io-contracts.md`. Aucun paramètre supplémentaire (`header`, `dtype`, `**kwargs`, etc.) n’est ajouté.
- [x] Les contrats `DataFrame` applicables sont vérifiés : `RangeIndex` frais, colonnes brutes préservées, aucune normalisation implicite, règles de valeurs manquantes.
- [x] La taxonomie d’erreurs de `io-contracts.md` est appliquée sans classes CSV dupliquées.
- [x] Le découpage de tests catégorie → module est appliqué : `tests/unit/io/`, puis `tests/property/io/` et `tests/security/io/` seulement si des tests utiles sont créés.

### 3.2 Frontière d’architecture désormais décidée

La contradiction signalée dans la version précédente de ce plan est résolue par les contrats T1 : **`kadi.io` peut importer `kadi.errors`, et aucun autre module interne `kadi.*`**. `kadi.errors` est la feuille commune du graphe et porte les classes d’erreurs publiques. Il est interdit de les redéfinir, de les envelopper dans des exceptions homonymes ou de masquer l’import par un import dynamique.

Imports internes autorisés pour `kadi.io` :

- `kadi.errors` uniquement.

Imports internes interdits, y compris pour le lot CSV :

- `kadi._http`, `kadi.config`, `kadi.cache`, `kadi._types` ;
- `kadi.processing`, `kadi.weather`, `kadi.market` ;
- `kadi.kidas`, `kadi._sources`, `kadi._utils`, `kadi._legacy`.

Le transport HTTP de G1/ADR-0007 ne concerne pas le CSV : aucun client HTTP ne doit être importé ou construit par `kadi.io.csv`. L’ADR-0009/G3 porte sur `.xls`, NetCDF et géométrie, pas sur le CSV ; T2 n’ajoute aucun extra géospatial ni dépendance optionnelle.

### 3.3 Contrat CSV déjà fixé par T1

| Sujet | Contrat à implémenter | Preuve attendue |
|---|---|---|
| API de lecture | `read_csv(path, *, encoding="auto", sep="auto", decimal="auto", nrows=None, skip_rows=0) -> pd.DataFrame` avec les types exacts de la section 1 | Signature mypy et tests d’API |
| API d’écriture | `write_csv(data, path, *, index=False, create_parents=True) -> Path` | Signature mypy et tests d’API |
| Chemins | `PathInput = str \| os.PathLike[str]`, non blanc ; les handles restent fermés après l’appel | tests `str`, `Path`, `PathLike`, chemin vide et permissions |
| Encodage auto | Détection déterministe parmi UTF-8 (y compris UTF-8-SIG), Latin-1 et CP1252 | fixtures avec octets discriminants, ASCII et BOM |
| Encodage explicite | `encoding` est une chaîne ; un nom de codec inconnu donne `ValidationError(argument="encoding")` | tests de codec connu/inconnu et de décodage invalide |
| Séparateur auto | Détection parmi `,`, `;`, `\t` et `|`, sur l’en-tête/échantillon | tests paramétrés, champs cités et séparateurs intégrés dans des valeurs |
| Séparateur décimal | `decimal` vaut exactement `"auto"`, `"."` ou `","` ; auto-détection seulement lorsque non ambiguë ; valeur explicite prioritaire | tests `3,14` et `3.14`, cas séparateur colonne/décimal distinct |
| Troncature/ignorés | `nrows` vaut `None` ou un entier `>= 0` ; `skip_rows` est un entier `>= 0` | tests limites et combinaisons après clarification de leur sémantique de lignes |
| Source absente | `SourceUnavailableError(source=str(path))` (`FR-IO-05`) | test de chemin inexistant |
| Erreurs | `ValidationError` pour arguments ; `SourceUnavailableError` pour absence/accès OS ; `DataError` pour contenu lisible mais malformé/non analysable | tests des classes et attributs exacts |
| Résultat tabulaire | nouveau `RangeIndex(0, n)` ; noms de colonnes préservés ; pas de slugification ; valeurs vides/blanches et sentinelles non converties implicitement en NA | tests fondés sur `dataframe-contracts.md` |
| Écriture | UTF-8, fins de ligne `\n`, retourne le `Path` résolu, création des parents par défaut, remplacement déterministe, idempotence octet par octet | tests d’écriture, écrasement, création des parents et répétition |

### 3.4 Clarifications résiduelles à traiter avant les tests des cas ambigus

T1 fixe les signatures et les invariants majeurs, mais ne décrit pas tous les cas limites de façon algorithmique. Avant de figer les assertions correspondantes, T2 doit vérifier si ces points sont précisés dans la version fusionnée des contrats ; sinon, obtenir une clarification courte et approuvée dans `io-contracts.md` ou le registre de décisions.

1. **Encodage Latin-1/CP1252 :** le contrat exige une détection déterministe mais n’expose pas encore la règle de départage lorsque plusieurs décodages sont possibles. Les tests doivent inclure des octets discriminants ; ne pas promettre une identification de l’encodage d’origine lorsque les octets ne permettent pas de la distinguer.
2. **`sep` explicite :** la signature est `str`, mais le contrat ne précise pas encore si les séparateurs explicites sont limités à un caractère, aux quatre candidats auto ou à un domaine plus large. Ne pas imposer silencieusement la liste auto aux valeurs explicites.
3. **Ambiguïté de `sep="auto"` et `decimal="auto"` :** le comportement est précisé comme détection, et pour le décimal seulement lorsque non ambigu ; le résultat en cas d’égalité ou d’échantillon insuffisant doit être clarifié avant un test normatif. Aucun premier-candidat arbitraire ni fallback silencieux.
4. **`skip_rows` :** la borne est fixée, mais le contrat doit confirmer si l’argument compte les lignes physiques depuis le début du fichier, en-tête compris, et comment il interagit avec la première ligne d’en-tête.
5. **Fichiers vides et malformés :** la taxonomie donne `DataError` pour un contenu existant mais illisible/malformé ; le contrat doit distinguer zéro octet, fichier blanc, en-tête seul, guillemets invalides et largeur incohérente si ces cas doivent avoir des comportements distincts.
6. **Écriture :** UTF-8, `\n`, `Path` résolu, création des parents et idempotence sont fixés ; le séparateur de sortie, la présence d’un BOM et la représentation CSV des valeurs manquantes ne sont pas détaillés. Ne pas ajouter d’options publiques pour combler ces lacunes ; clarifier les valeurs par défaut nécessaires.
7. **En-tête :** aucune option `header` n’existe dans la signature. Le traitement de l’en-tête doit être documenté comme règle de parsing, sans exposer un paramètre pandas supplémentaire.
8. **`kadi.io.__all__` en cours de migration :** `io-contracts.md` publie la liste finale complète (CSV, Excel, JSON, NetCDF, API et dispatch), alors que T2 ne livre que CSV. La stratégie d’exports progressifs proposée dans ce plan doit être explicitement confirmée dans le contrat : préciser que cette liste décrit la surface finale et que chaque lot n’expose que les symboles effectivement implémentés. Sans cette précision, ne pas laisser un `__all__` incomplet ou annoncer des attributs absents.
9. **Façade racine `kadi` :** `kadi/__init__.py` référence actuellement les anciennes classes `*Source`, les formats non encore migrés et `write`/`info`/`ping`. Remplacer `kadi.io.__init__` sans synchroniser la façade racine rendrait ces accès paresseux invalides. Le lot doit donc adopter et documenter une politique de transition : ne réexporter au niveau racine que les fonctions I/O v2 déjà livrées (`read_csv`, `write_csv` en T2), retirer les classes `*Source` et les alias I/O dépréciés, puis réintroduire les autres fonctions I/O au moment où leurs lots sont livrés. Les exports racine sans rapport avec l’I/O (par exemple météo, marché et KIDAS encore présents pendant leur migration) restent hors du changement T2. Cette politique racine n’étant pas formalisée dans `io-contracts.md`, elle doit être approuvée et consignée avant de modifier `kadi/__init__.py`.

Ces clarifications ne rouvrent pas G1 à G5 et ne permettent pas de réviser unilatéralement les décisions T1. Elles ne bloquent pas les tests des cas non ambigus dont le comportement est déjà défini ; elles bloquent uniquement la spécification et l’acceptation des cas limites concernés. Les deux décisions de façade (points 8 et 9) sont des préconditions à la réécriture de `kadi/io/__init__.py` et à la synchronisation de `kadi/__init__.py`.

## 4. Périmètre

### 4.1 Inclus

- Création de `kadi/io/csv.py` et de ses fonctions privées nécessaires.
- Exposition de `read_csv` et `write_csv` depuis `kadi.io`, suivant la règle d’exports progressifs qui doit être confirmée dans le contrat T1 avant le code ; aucun placeholder pour les fonctions futures.
- Synchronisation minimale de `kadi/__init__.py` avec la surface I/O v2 effectivement livrée : uniquement `read_csv` et `write_csv` sont réexportées au niveau racine en T2 ; retrait des réexports de classes `*Source`, des fonctions I/O non encore livrées et de leurs alias I/O dépréciés. Cette transition doit être approuvée avant implémentation.
- Lecture en `DataFrame`.
- Détection/validation de l’encodage et du séparateur.
- Gestion explicite du séparateur décimal.
- Limitation et omission de lignes.
- Traduction des erreurs de fichier, d’argument et de contenu.
- Écriture CSV UTF-8 avec option d’index.
- Tests unitaires, tests de propriétés et tests de sécurité si les cas apportent une preuve utile.
- Adaptation ciblée des assertions I/O dans `tests/test_root_api.py` pour vérifier la façade racine progressive, sans réécrire les tests météo/marché/KIDAS sans rapport avec T2.
- Vérification de l’absence d’effets de bord à l’import.
- Extension du contrat `import-linter` existant pour que `kadi.io` n’importe que `kadi.errors` parmi les modules internes.
- Docstrings, annotations, documentation d’API et matrice de traçabilité liées au CSV.
- Mise à jour de la qualité et du registre de migration de `kadi.io` pour le périmètre réellement migré.

### 4.2 Hors périmètre

T2 ne doit pas :

- implémenter Excel, JSON, NetCDF ou API HTTPS ;
- implémenter le dispatch générique `write`, `info` ou `ping` (lot T6) ;
- introduire un système de cache ou conserver en état global les encodages/séparateurs détectés ;
- importer `kadi.processing`, `kadi.kidas`, `kadi.weather`, `kadi.market` ou un client interne interdit ;
- migrer les consommateurs historiques de `CSVSource` ;
- maintenir un alias de compatibilité `CSVDataSource` ou `CSVSource` dans la nouvelle API publique, sauf décision explicite distincte ;
- supprimer `kadi.kidas`, `kadi.kidas.sources` ou leurs tests historiques ;
- réécrire les notebooks ou les exemples ;
- introduire Parquet, Arrow, pickle ou une sérialisation de cache ;
- introduire des conversions de types métier, unités, devises ou coordonnées ;
- modifier les datasets/oracles gelés dans `tests/reference/` ;
- modifier les portes D6 (CHIRPS/géospatial) ou D7 (prévision expérimentale) ;
- ajouter ou modifier une dépendance d’exécution ou un extra sans justification et approbation ;
- modifier `uv.lock` pour une dépendance CSV : aucune nouvelle dépendance n’est attendue dans T2 ;
- supprimer ou déplacer `chardet` sur la seule base du choix d’implémentation CSV, sans analyse distincte et demande de changement.

### 4.3 Limite sur les options CSV

Ne pas élargir l’API en ajoutant automatiquement : `dtype`, `converters`, `parse_dates`, `index_col`, `usecols`, `chunksize`, `comment`, `thousands`, `quoting`, `compression` ou un `**kwargs` transmis directement à pandas.

Une option supplémentaire ne peut être ajoutée que si elle est justifiée par une exigence/cas d’utilisation, spécifiée dans le contrat public, et accompagnée de tests. Les options propres à pandas ne doivent pas devenir accidentellement des engagements de l’API KadiPy.

## 5. État historique à caractériser — sans le reproduire aveuglément

Le rapport T0 (PR #329) caractérise `kadi/io/__init__.py` comme une façade historique de 373 lignes qui délègue à `kadi.kidas.sources.*`. Le fichier `kadi/kidas/sources/csv_source.py` contient notamment :

- une classe `CSVSource` basée sur l’ancienne classe `Source` ;
- une détection d’encodage utilisant `chardet` sur un échantillon (dépendance présente dans `pyproject.toml` de base selon T0) ;
- une détection de séparateur avec `csv.Sniffer`, puis un repli par comptage ;
- un choix du séparateur décimal `,` lorsque le séparateur de colonnes est `;`, et `.` dans les autres cas ;
- une succession de tentatives d’encodage (`encodage`, UTF-8, Latin-1, CP1252) après une erreur de décodage ;
- un appel pandas avec `on_bad_lines="warn"` ;
- une méthode `write` qui renvoie `bool` et choisit le séparateur à partir de l’état de la source ;
- une méthode `info` et un état interne mémorisant les paramètres détectés.

Ces choix ne sont pas automatiquement acceptés pour v2. Ils doivent être confrontés à `EXIGENCE.md`, au contrat T1 et à la politique « pas de repli silencieux ».

### 5.1 Comportements à ne pas reconduire par défaut

| Comportement historique | Risque | Cible v2 |
|---|---|---|
| Remplacer silencieusement une détection d’encodage manquée par UTF-8 | Donnée illisible ou caractères corrompus sans signalement | Suivre la règle déterministe de T1 ; clarifier le départage Latin-1/CP1252 si les octets sont ambigus, sans fallback arbitraire |
| Réessayer un encodage différent après un échec d’un encodage explicitement demandé | L’argument explicite n’est plus respecté ; données potentiellement altérées | L’encodage explicite connu est utilisé tel quel ; un échec de décodage devient `DataError`, sans bascule silencieuse |
| Déduire le décimal uniquement du séparateur de colonnes | Les CSV exportés peuvent mélanger séparateur de colonnes et représentation numérique | Le séparateur décimal est contrôlé selon l’argument prévu au contrat |
| Ignorer des lignes malformées avec un avertissement | Perte de lignes sans erreur exploitable par l’appelant | Appliquer le comportement strict ou tolérant explicitement approuvé en T1 |
| Conserver l’encodage/séparateur détecté dans un objet mutable | État périmé si le fichier change et couplage à un cycle de vie de classe | Fonctions sans état global ni cache de détection inter-appels |
| Retourner un `bool` sur écriture par héritage historique | Contrat de retour faible ou non aligné sur la nouvelle API | Utiliser exactement le type de retour approuvé en T1 |
| Exposer `CSVSource`/`CSVDataSource` pour compatibilité | Réintroduit une API historique non garantie | Exposer les seules fonctions v2 approuvées |

### 5.2 Résultat attendu de la caractérisation

- Identifier les fixtures historiques qui représentent de vrais cas de données agricoles.
- Distinguer les comportements exigés des heuristiques opportunistes de l’ancienne classe.
- Noter les écarts entre l’ancien et le nouveau contrat sans exiger leur préservation.
- Ne modifier ni supprimer les fichiers historiques dans le cadre de cette caractérisation.

## 6. Architecture cible du lot

### 6.1 Responsabilités

| Élément | Responsabilité | Dépendances permises |
|---|---|---|
| `kadi/io/csv.py` | API CSV et orchestration lecture/écriture | Bibliothèque standard, pandas et dépendances de base déjà déclarées si nécessaires ; `kadi.errors` est l’unique import interne autorisé |
| `kadi/io/__init__.py` | Réexport progressif des fonctions v2 effectivement livrées ; à terme, `__all__` complet de `io-contracts.md` | Imports explicites des sous-modules I/O ; aucun import vers un module interne autre que `kadi.errors` ; aucune dépendance `kadi.kidas` |
| `kadi/__init__.py` | Synchronisation minimale des réexports I/O racine avec les fonctions v2 disponibles ; pas de classes `*Source` ni d’alias I/O v1 | Réexport paresseux de `kadi.io.read_csv` et `kadi.io.write_csv` uniquement pendant T2 ; ne pas toucher aux exports racine non liés à l’I/O |
| Fonctions privées de détection | Détection bornée et déterministe d’encodage/séparateur | Pas de dépendance vers les modules métier KadiPy |
| Tests `tests/unit/io/` | Vérification des contrats CSV | API publique, `tmp_path`, fixtures contrôlées et vrais fichiers temporaires ; tests property/security dans les catégories correspondantes seulement s’ils sont utiles |
| `tests/test_root_api.py` | Vérification de la transition minimale des exports I/O racine | Tester `kadi.read_csv`/`kadi.write_csv` et l’absence des anciens exports I/O ; préserver les tests root météo/marché/KIDAS non concernés |

### 6.2 Règles de conception

1. Préférer des fonctions publiques explicites à une classe de source avec état mutable.
2. Garder les helpers de détection privés ; ne pas les ajouter à `__all__`.
3. Valider les arguments publics avant de commencer des opérations de lecture/écriture coûteuses.
4. Ouvrir les fichiers avec des gestionnaires de contexte ; ne pas laisser de descripteur ouvert après le retour.
5. Lire un échantillon limité pour les détections qui ne nécessitent pas le contenu complet ; la taille d’échantillon doit être justifiée et testée, sans prétendre à une garantie de mémoire globale non spécifiée.
6. Ne pas partager un état mutable entre deux appels.
7. Ne pas modifier le `DataFrame` fourni à l’écriture.
8. Ne pas capturer `Exception` de manière générique pour retourner un résultat neutre.
9. Préserver la cause des erreurs (`raise ... from exc`) lorsque cela ne divulgue pas de contenu sensible.
10. Utiliser le logger de la hiérarchie `kadi` sans configurer le logger global et sans journaliser le contenu des lignes.
11. Ne pas importer `kadi.kidas`, `kadi._sources`, `kadi._http`, `kadi.cache`, `kadi.config`, `kadi._types`, `kadi.processing`, `kadi.weather`, `kadi.market`, `kadi._utils` ou `kadi._legacy`.
12. Importer les classes d’erreurs exactes depuis `kadi.errors` ; ne pas créer de hiérarchie parallèle.
13. Maintenir l’import du package indépendant d’un accès disque, réseau, lecture de configuration, détection de fichier ou import anticipé de dépendances optionnelles (`CC-07`).

### 6.3 Dépendances d’exécution et changements autorisés

T0 confirme que `pandas` et `chardet` sont actuellement déclarés dans les dépendances de base et que l’ancienne source CSV utilise `chardet`. Le contrat T1 **n’impose pas** `chardet` ni une autre bibliothèque : il impose le résultat de détection déterministe et les cas de test.

- Réutiliser `chardet` si son comportement peut être rendu déterministe et conforme aux règles T1 ; sinon, documenter l’algorithme alternatif sans ajouter automatiquement une dépendance.
- Ne pas traiter le score ou la sortie d’un détecteur tiers comme une preuve certaine de l’encodage d’origine. En particulier, couvrir l’ambiguïté Latin-1/CP1252 avec des fixtures discriminantes et une limite documentée.
- Ne pas ajouter d’extra CSV, ne pas rendre `chardet` optionnel et ne pas modifier les versions minimales sans demande de changement approuvée.
- `pyproject.toml` peut être modifié dans T2 uniquement pour étendre les contrats `import-linter` conformément à T1 et, si requis, pour déclarer les chemins/configurations qualité des tests v2. Cette modification ne doit pas changer les dépendances d’exécution.
- `uv.lock` reste inchangé en l’absence de changement de dépendance approuvé.
- G1/ADR-0007 (transport HTTP) et G3/ADR-0009 (NetCDF, `.xls`, `shapely`) ne nécessitent aucun code ni changement de dépendance dans le lot CSV. D6 et D7 restent hors périmètre.

## 7. Déroulement détaillé

### T2.0 — Préparer le lot et vérifier les préconditions

**Actions**

1. Vérifier `git status --short`, la branche courante et la synchronisation avec `refactor/v2.0.0`.
2. Enregistrer le SHA de départ réel de `refactor/v2.0.0` après fusion de T1 ; ne pas réutiliser comme tête de branche le SHA historique inscrit dans les documents de T1.
3. Vérifier que la PR #329 est toujours fusionnée et que les artefacts T0 sont présents sur la branche cible.
4. Vérifier que la PR #330 est fusionnée ; relever le merge SHA et comparer les versions finales de `io-contracts.md`, `dataframe-contracts.md`, ADR-0007, ADR-0009 et du journal de décisions aux versions utilisées pour ce plan.
5. Relever les chemins réellement présents : `kadi/io/`, `kadi/kidas/sources/csv_source.py`, `tests/test_kidas/`, `tests/unit/`, `tests/property/`, `tests/security/`.
6. Relire `pyproject.toml` et `uv.lock` pour confirmer les versions verrouillées de pandas/chardet et les contrats import-linter ; relever l’absence de besoin de dépendance nouvelle.
7. Exécuter ou consigner la baseline des tests sur le SHA courant ; comparer aux résultats T0 mais ne pas supposer que les nombres T0 constituent le résultat courant.
8. Définir la mise à jour du registre de migration : `kadi.io` entre en `in_progress` dans la PR qui introduit le premier code v2 de `kadi/io/`.
9. Consigner les clarifications résiduelles de la section 3.4 et bloquer uniquement les comportements ambigus concernés tant qu’ils ne sont pas spécifiés.
10. Faire approuver et inscrire dans les contrats la règle d’exports progressifs (`kadi.io.__all__`) et la politique de transition de la façade racine `kadi` (section 3.4, points 8 et 9).
11. Vérifier les consommateurs de la façade racine et confirmer qu’aucun code de production ne dépend encore des classes `*Source` ou des fonctions I/O qui ne seront pas disponibles avant T3 à T6. Si un consommateur interne existe, le traiter explicitement avant la suppression de son export ; ne pas réintroduire de shim v1.

**Livrable**

Une fiche d’entrée T2 complétée dans le suivi de Phase 3 ou dans la PR T2.

**Condition de sortie**

La PR #330 est fusionnée, les signatures et la frontière d’import correspondent aux documents fusionnés, les règles d’exports progressifs et de façade racine sont approuvées, et aucun cas ambigu n’est implémenté sans clarification approuvée. Si la PR #330 reste ouverte, si ces clarifications ne sont pas acceptées ou si son contenu a changé, s’arrêter avant la modification de production.

### T2.1 — Revoir l’inventaire CSV historique et la matrice de migration

**Actions**

1. Relire `kadi/kidas/sources/csv_source.py` et les tests associés sous `tests/test_kidas/`.
2. Identifier les appels historiques à `CSVSource`, `CSVDataSource`, `read()` et `write()` dans `kadi/`, `tests/`, `examples/` et `notebooks/` sans les migrer.
3. Classer les comportements historiques en quatre groupes : exigés, réutilisables après adaptation, non exigés, explicitement écartés.
4. Repérer les fixtures v1 réutilisables sans modifier les oracles de référence.
5. Vérifier que la matrice ancien → cible T0 distingue bien l’API de classe historique des fonctions publiques v2.

**Livrable**

Une entrée de caractérisation CSV et les références vers les usages historiques.

**Condition de sortie**

Aucun comportement de v1 n’est considéré comme normatif uniquement parce qu’il existe déjà.

### T2.2 — Définir la surface de module et les exports CSV

**Actions**

1. Créer `kadi/io/csv.py` conformément à `io-contracts.md`.
2. Implémenter exactement `read_csv` et `write_csv` avec les deux signatures reproduites à la section 1 ; conserver les paramètres keyword-only et leurs valeurs par défaut.
3. Définir les helpers de détection et de validation comme fonctions privées, sans les ajouter à `__all__`.
4. Remplacer l’ancienne façade `kadi/io/__init__.py` qui délègue à `kadi.kidas.sources` par une façade v2 sans import de Kidas.
5. Appliquer la règle d’exports progressifs explicitement ajoutée au contrat : exposer uniquement `read_csv` et `write_csv` en T2 ; ne pas créer de placeholders pour Excel, JSON, NetCDF, API, `write`, `info` ou `ping`. La cible finale de `__all__` reste la liste normative complète de `io-contracts.md`.
6. Synchroniser `kadi/__init__.py` : limiter ses réexports I/O à `read_csv` et `write_csv`, supprimer les entrées I/O legacy de `_LAZY_EXPORTS`, `__all__` et `_DEPRECATED`, sans toucher aux exports racine météo, marché ou KIDAS qui ne relèvent pas de T2.
7. Adapter uniquement les tests I/O de `tests/test_root_api.py` à cette surface progressive : conserver les tests des exports météo/marché/KIDAS ; vérifier les réexports `read_csv`/`write_csv` ; retirer les assertions sur les classes `*Source` et les formats non encore livrés. Déplacer les tests du dispatch générique (`write`, `info`, `ping`) et des extensions inconnues vers le lot T6, sans perdre leur couverture. Dans le test des alias dépréciés, retirer seulement les alias de sources I/O ; conserver les alias KIDAS/domaine jusqu’à leur lot de migration. Ne pas modifier `tests/test_kidas/`.
8. Importer les exceptions communes depuis `kadi.errors` ; les autres imports internes sont interdits. Vérifier les imports circulaires et l’absence d’effets de bord.

**Livrable**

Un package `kadi.io` importable et une API CSV documentée.

**Condition de sortie**

Aucun symbole legacy n’est nécessaire pour importer ou utiliser les fonctions CSV v2 ; l’API publique intermédiaire n’annonce aucune fonction I/O pas encore livrée.

### T2.3 — Implémenter la validation des arguments et des chemins

**Actions**

1. Accepter `PathInput = str | os.PathLike[str]` uniquement ; aucun objet fichier n’est prévu par la signature. Rejeter les chemins blancs avec `ValidationError(argument="path")`.
2. Valider les arguments publics avant l’accès au fichier : codec, séparateur, `decimal`, `nrows` et `skip_rows`.
3. Lever `ValidationError(argument=...)` pour chaque valeur d’argument invalide ; l’argument indiqué doit correspondre au nom public exact.
4. Utiliser la recherche standard des codecs Python pour identifier un nom d’encodage inconnu ; `ValidationError(argument="encoding")` concerne un codec inconnu, tandis qu’un échec de décodage d’un codec connu relève de `DataError`.
5. Vérifier le type/état de la source ; un fichier absent ou un chemin répertoire donne `SourceUnavailableError(source=str(path))`. Les erreurs OS de lecture/écriture sont traduites en `SourceUnavailableError` en préservant `__cause__`.
6. Appliquer les bornes fixées : `nrows` vaut `None` ou `>= 0` ; `skip_rows >= 0`. Ne pas traiter `0` comme invalide.
7. Ne pas décider par inférence personnelle le domaine de `sep` explicite, la sémantique exacte de `skip_rows` ou les cas ambigus : appliquer les clarifications approuvées de la section 3.4.
8. Refuser les options non prévues plutôt que les transmettre librement à pandas.

**Cas de validation à couvrir**

- chemin vide ou type de chemin interdit ;
- chemin inexistant ;
- chemin pointant vers un répertoire ;
- lecture sans permission, lorsque le contexte de test le permet ;
- codec `encoding` inconnu ;
- `decimal` différent de `auto`, `.` ou `,` ;
- valeur `sep` explicite invalide selon le domaine clarifié dans le contrat ;
- `nrows` négatif ou non entier ; `skip_rows` négatif ou non entier ;
- `nrows=0` et `skip_rows=0` valides ;
- booléen transmis à un paramètre entier, si le contrat l’exclut.

### T2.4 — Implémenter la détection d’encodage

**Exigence principale :** `FR-IO-02`.

**Actions**

1. Détecter l’encodage uniquement lorsque `encoding="auto"` ; un codec explicite connu est utilisé sans lui substituer un autre encodage.
2. Mettre en œuvre une détection déterministe couvrant UTF-8 (y compris UTF-8-SIG), Latin-1 et CP1252, conformément à `io-contracts.md`.
3. Traiter UTF-8-SIG de manière à ne pas conserver le BOM au début du premier nom de colonne.
4. Normaliser les alias de codecs vers un identifiant stable uniquement pour les besoins internes ; ne pas réduire les codecs explicites valides à la seule liste auto.
5. Utiliser des fixtures ASCII et des octets discriminants pour tester le comportement observable. Pour les octets compatibles avec plusieurs codecs, appliquer uniquement une règle de départage documentée et approuvée en section 3.4.
6. Si un codec connu ne peut décoder les octets ou si le contenu ne peut pas être analysé, lever `DataError` selon la taxonomie I/O ; ne pas basculer silencieusement vers un autre codec.
7. Lire un échantillon borné si l’algorithme le permet, sans prétendre à une garantie mémoire non spécifiée par le contrat.
8. Ne pas mémoriser le résultat dans un état global ou singleton ; la détection doit refléter le fichier effectivement lu.
9. `chardet` est une dépendance déjà présente dans la base d’après T0, mais son utilisation n’est pas imposée par T1 : vérifier son déterminisme avant de le retenir.

**Tests déterministes**

- fichier UTF-8 avec caractères ASCII seulement ;
- fichier UTF-8 avec accents et BOM ;
- fichier Latin-1 contenant des octets discriminants ;
- fichier CP1252 contenant au moins un caractère discriminant de CP1252 ;
- fichier ASCII, dont l’encodage peut être indistinguable ;
- fichier vide, fichier blanc et fichier avec en-tête seul (comportement à fixer dans la clarification contractuelle) ;
- séquence d’octets invalide avec codec explicite connu (erreur `DataError`) ;
- octets compatibles à la fois avec Latin-1 et CP1252 pour documenter la limite de discrimination ;
- encodage explicite correct ;
- encodage explicite erroné sans bascule silencieuse vers un autre encodage.

**Attention**

Latin-1 et CP1252 partagent de nombreux octets et caractères. Un fichier ne contenant que des caractères de leur intersection ne permet pas toujours de prouver lequel a été utilisé à l’origine. Les fixtures doivent donc inclure des octets discriminants et les limites de l’auto-détection doivent être documentées, plutôt que de prétendre à une détection parfaite.

### T2.5 — Implémenter la détection du séparateur

**Exigence principale :** `FR-IO-03`.

**Actions**

1. Gérer exactement les candidats approuvés : `,`, `;`, `\t` et `|`.
2. Détecter le séparateur sur un échantillon borné du contenu décodé.
3. Tenir compte des champs entre guillemets : un séparateur présent dans une valeur citée ne doit pas être compté comme séparateur de colonnes.
4. Évaluer la cohérence du nombre de champs entre plusieurs lignes échantillonnées.
5. Ne pas choisir le premier candidat ou le séparateur le plus fréquent en cas d’égalité sans règle approuvée. Pour les échantillons ambigus ou à une seule colonne, appliquer la clarification de la section 3.4 ; aucun fallback arbitraire.
6. Ne pas confondre séparateur de colonnes et séparateur décimal.
7. Valider `sep` explicite selon le domaine précisé par la clarification T2 ; ne pas supposer que les quatre candidats du mode auto sont aussi l’ensemble exhaustif des séparateurs explicites.

**Tests déterministes**

- un fichier par séparateur parmi les quatre candidats ;
- séparateur présent dans une cellule citée ;
- guillemets échappés/doublés ;
- champs contenant des retours à la ligne, si leur prise en charge est incluse dans le contrat ;
- séparateur décimal différent du séparateur de colonnes ;
- fichier à une colonne ;
- lignes de largeur incohérente ;
- échantillon vide ou ambigu ;
- valeur de séparateur explicite autorisée et interdite.

### T2.6 — Implémenter le traitement du séparateur décimal

**Exigence principale :** `FR-IO-04`.

**Actions**

1. Respecter le type littéral `decimal: Literal["auto", ".", ","]` de la signature.
2. En mode `auto`, détecter `.` ou `,` uniquement lorsque le motif numérique est non ambigu ; une valeur explicite `.` ou `,` prime sur l’auto-détection.
3. Ne pas déduire le décimal uniquement du séparateur de colonnes, sauf clarification contractuelle explicite.
4. Vérifier que `3,14` ou `3.14` produit une valeur `float` dans le cas correspondant.
5. Vérifier qu’une valeur textuelle non interprétable n’est pas silencieusement altérée ; ne pas ajouter de détection de milliers non spécifiée.
6. Ne pas imposer de conversion numérique à une colonne qui doit rester textuelle selon G5.

**Tests déterministes**

- `3,14` avec décimal `,` ;
- `3.14` avec décimal `.` ;
- valeurs entières et valeurs négatives ;
- chaînes vides `""`, chaînes blanches et sentinelles (`-999`, `N/A`, `unknown`) préservées comme telles, sans conversion implicite en valeurs manquantes ;
- texte non numérique ;
- séparation de colonnes `;` avec décimal `,` ;
- séparation de colonnes `,` avec décimal `.`.

### T2.7 — Implémenter `nrows` et `skip_rows`

**Exigence principale :** `FR-IO-07`.

**Actions**

1. Utiliser exactement `nrows` et `skip_rows` ; ne pas exposer le nom pandas `skiprows`.
2. Valider `nrows is None or nrows >= 0` et `skip_rows >= 0`, avec `ValidationError(argument="nrows")` ou `ValidationError(argument="skip_rows")`.
3. Appliquer la convention de lignes et l’interaction avec l’en-tête telles qu’approuvées dans la clarification T2 ; ne pas les laisser dépendre accidentellement d’un détail interne de pandas.
4. `nrows=0` et `skip_rows=0` sont des valeurs valides et doivent être testées.
5. Tester les combinaisons avec un fichier normal, un fichier à en-tête seul et un fichier vide une fois leurs comportements clarifiés.

**Tests déterministes**

- aucune limitation ;
- `nrows=1` et plusieurs valeurs ;
- `skip_rows=1` et plusieurs valeurs ;
- combinaison de `nrows` et `skip_rows` ;
- en-tête présent, absent ou déplacé uniquement si le contrat le prévoit ;
- valeurs limites (`0`, négatif, booléen, type incorrect).

### T2.8 — Traduire les erreurs de lecture

**Matrice normative — `io-contracts.md`, section 2.3**

| Situation | Classe attendue | Contrat |
|---|---|---|
| Argument invalide (chemin blanc, codec inconnu, séparateur/décimal invalide, bornes incorrectes, données d’entrée non `DataFrame`) | `ValidationError(argument=...)` | Toujours renseigner l’argument public exact |
| Fichier local absent (`FR-IO-05`) | `SourceUnavailableError(source=str(path))` | `FR-IO-05` |
| Chemin répertoire ou erreur OS de lecture/écriture | `SourceUnavailableError` | Préserver une cause sûre via `__cause__` |
| Source lisible mais CSV malformé, décodage impossible ou contenu non analysable en `DataFrame` | `DataError` | Taxonomie I/O T1 |
| Erreur inattendue non couverte par un cas contractuel | Propager sans la transformer en table vide ou résultat neutre | Ne pas absorber largement `Exception` |

**Actions**

1. Valider les paramètres avant d’ouvrir la source.
2. Vérifier séparément l’existence, l’accessibilité, le décodage et l’analyse syntaxique.
3. Traduire seulement les exceptions tierces qui correspondent à une situation contractuelle identifiée.
4. Conserver la cause via `raise ... from exc`.
5. Ne pas intégrer les données brutes, les valeurs de ligne ou le contenu complet du fichier dans `str(error)`.
6. Ne pas utiliser un `except Exception` global qui transforme une erreur inconnue en `DataError` ou `SourceUnavailableError` sans justification.
7. Couvrir les erreurs sur un fichier local et les permissions sans dépendre d’un chemin absolu propre à la machine.

### T2.9 — Implémenter l’écriture CSV UTF-8

**Exigence principale :** `FR-IO-08`.

**Actions**

1. Implémenter exactement `write_csv(data, path, *, index=False, create_parents=True) -> Path`.
2. Rejeter un objet non `DataFrame` avec `ValidationError(argument="data")`. Valider `PathInput` avant toute écriture.
3. Écrire en UTF-8 avec fins de ligne `\n`. La politique BOM et les détails de sérialisation non spécifiés doivent être clarifiés sans ajouter d’option publique.
4. `index=False` est la valeur par défaut ; si `index=True`, écrire l’index comme une colonne CSV. `read_csv` ne restaure pas cet index : il retourne un `RangeIndex` frais, conformément au contrat `DataFrame`.
5. `create_parents=True` crée les répertoires parents manquants ; `False` ne les crée pas.
6. Remplacer le fichier de destination existant de façon déterministe. Retourner le `Path` résolu.
7. Prévalider les arguments et la donnée avant d’ouvrir/créer la destination afin qu’une erreur de validation ne laisse pas de fichier ou d’état partiel.
8. Ne pas modifier le `DataFrame` reçu ; préserver l’ordre des lignes et colonnes.
9. Assurer l’idempotence octet par octet pour les mêmes données et options (`CC-14`).
10. Traduire les erreurs OS de destination en `SourceUnavailableError` et préserver leur cause sûre.
11. Le séparateur de sortie et la représentation des valeurs manquantes doivent suivre les valeurs explicitées dans la clarification contractuelle ; ne pas reprendre l’état d’une lecture précédente.

**Tests déterministes**

- écriture UTF-8 de données ASCII et de caractères accentués ;
- index exclu ;
- index inclus ;
- index écrit comme colonne avec `index=True` (sans prétendre qu’il sera restauré par `read_csv`) ;
- création de répertoire avec `create_parents=True` et refus de création avec `False` ;
- retour de chemin résolu ;
- fins de ligne `\n` ; séparateur de sortie/BOM selon clarification approuvée ;
- lecture du fichier écrit et vérification des valeurs/colonnes selon les règles d’inférence ;
- écriture répétée du même `DataFrame` : octets identiques ;
- fichier de destination existant ;
- répertoire parent absent ;
- chemin non inscriptible ou erreur système simulée à la frontière filesystem ;
- `DataFrame` inchangé après l’écriture.

### T2.10 — Ajouter les tests unitaires CSV

**Emplacement obligatoire**

`tests/unit/io/test_csv.py`

L’organisation reste **catégorie de test → module**. Ne pas créer `tests/io/`, `tests/processing/` ou `tests/units/`.

**Découpage logique recommandé dans `test_csv.py`**

1. `read_csv` : lecture standard, résultat `DataFrame`, `RangeIndex` frais, ordre des colonnes/lignes et noms de colonnes préservés ;
2. encodage : UTF-8, UTF-8-SIG, Latin-1, CP1252, octets discriminants, encodage explicite connu/inconnu et erreur `DataError` de décodage ;
3. séparateur : quatre candidats, valeurs citées, ambiguïté et fichier une colonne ;
4. décimal : virgule/point et interactions avec le séparateur de colonnes ;
5. sélection des lignes : `nrows`, `skip_rows` et combinaisons ;
6. erreurs : fichier absent, argument inconnu, contenu malformé et cause d’origine ;
7. `write_csv` : UTF-8, `\n`, `index=False/True`, `create_parents`, chemin résolu, écrasement et idempotence.

**Conventions de tests**

- Chaque test porte `@pytest.mark.unit`.
- Chaque test qui vérifie une exigence porte le marqueur correspondant, par exemple `@pytest.mark.requirement("FR-IO-02")`.
- Les tests couvrant plusieurs exigences peuvent porter plusieurs marqueurs lorsque chaque assertion contribue réellement à la preuve.
- Utiliser `tmp_path` pour les fichiers temporaires et des fixtures minimales déterministes.
- Ne pas mocker `pandas.read_csv`, `DataFrame.to_csv` ou les fonctions privées de détection pour les tests fonctionnels ordinaires.
- Injecter/monkeypatcher uniquement les frontières externes lorsque nécessaire : défaillance filesystem, détecteur non déterministe, logger ou lecture d’échantillon.
- Ne pas transformer les tests existants de `tests/test_kidas/` en tests v2 par simple renommage.

### T2.11 — Ajouter des tests de propriétés si utiles

**Emplacement possible, seulement si des invariants génériques sont démontrés**

`tests/property/io/test_csv_properties.py`

Les tests de propriétés ne sont pas un livrable obligatoire si aucun invariant additionnel utile n’est identifié. Ne pas créer un dossier vide.

Invariants candidats :

- pour des DataFrames générés dans un domaine de valeurs explicitement pris en charge, écrire puis relire préserve les valeurs tabulaires attendues après application des règles normales d’inférence de types ;
- l’ordre des colonnes est conservé à l’aller-retour ;
- l’écriture ne modifie pas l’objet fourni ;
- la détection du séparateur reconnaît un fichier généré avec un candidat unique et une structure régulière ;
- l’ajout de champs cités contenant le séparateur ne change pas le séparateur réellement utilisé.

Précautions :

- annoter les tests `@pytest.mark.property` et ajouter les marqueurs d’exigences réellement couvertes ;
- utiliser un profil Hypothesis déterministe conformément à la politique du dépôt ;
- ne pas supposer que CSV préserve les dtypes pandas ; `read_csv` retourne un `RangeIndex` frais même si `write_csv(index=True)` écrit l’ancien index comme colonne ;
- inclure l’invariant de `dataframe-contracts.md` : chaînes vides, chaînes blanches et sentinelles telles que `-999`, `N/A` ou `unknown` ne sont pas converties silencieusement en valeurs manquantes ;
- limiter les stratégies à des valeurs représentables sans ambiguïté dans le format CSV ;
- ne pas introduire Hypothesis comme dépendance runtime (elle est déjà dans le groupe de développement/test sur la branche vérifiée).

### T2.12 — Ajouter les tests de sécurité et d’import

**Emplacement possible**

`tests/security/io/test_csv_security.py`

Créer le fichier seulement si les vérifications suivantes donnent lieu à des tests distincts utiles.

**Contrôles attendus**

1. Importer `kadi.io` et `kadi.io.csv` ne déclenche aucune lecture de CSV, création de fichier, accès réseau ou lecture de configuration (`CC-07`).
2. `kadi.io` et `kadi.io.csv` n’importent, parmi les modules internes, que `kadi.errors` ; en particulier, aucun import de `kadi._http`, `kadi.config`, `kadi.cache`, `kadi._types`, `kadi.processing`, `kadi.kidas`, `kadi._sources`, `kadi._utils`, `kadi._legacy`, `kadi.weather` ou `kadi.market`.
3. Le module CSV n’utilise pas `pickle`, `pickle.load`, `pickle.loads`, `marshal`, `shelve` ou `eval` pour traiter les données.
4. Les messages d’erreur et les journaux ne recopient pas le contenu complet des fichiers ni de valeurs sensibles (`CC-15`).
5. Les erreurs conservent un diagnostic utile sans révéler les octets ou lignes fautives dans le message public.
6. Les chemins invalides ne conduisent pas à une lecture/écriture hors de la destination explicitement fournie.

La recherche anti-pickle globale de toute la production demeure une vérification de clôture de Phase 3, lorsque `kadi.kidas` aura été retiré. T2 ne doit pas faire échouer artificiellement ce contrôle global tant que le code legacy prévu pour remplacement est encore présent.

Ne pas neutraliser automatiquement les cellules commençant par `=`, `+`, `-` ou `@` dans le CSV exporté : une protection contre l’injection de formule dans les tableurs altérerait les données. Si cette protection est requise, elle doit être une fonctionnalité séparée, explicite et documentée, jamais une transformation silencieuse de `write_csv`.

### T2.13 — Qualité, typage et intégration au registre de migration

**Actions**

1. Exécuter Ruff sur les fichiers de production et de tests concernés.
2. Formater le code et vérifier qu’aucun fichier ne nécessite de reformatage.
3. Appliquer le typage strict au module `kadi.io` conformément à la politique de migration du dépôt.
4. Dès que le premier fichier de production v2 `kadi/io/csv.py` est introduit, mettre `kadi.io` à `in_progress` dans `docs/audit/quality/module-migration-registry.json` en même temps que l’ajout des chemins de code/tests, modules mypy et dépendances autorisées. Cette mise à jour est requise pour que la CI applique les contrôles correspondants.
5. Aligner le contrat import-linter selon T1 : ajouter les interdictions explicites (`kadi._http`, `kadi.cache`, `kadi.config`, `kadi._types`, `kadi.kidas`, `kadi._sources`, `kadi._utils`, `kadi._legacy`), en maintenant `kadi.errors` comme seule dépendance interne autorisée. Appliquer aussi les règles concernant `kadi.processing` au moment où ce module sera créé en T7.
6. Mettre à jour `docs/audit/quality/module-migration-status.md` pour enregistrer le démarrage réel de la migration `kadi.io` et la PR T2.
7. Déplacer `kadi.io` du bloc mypy legacy avec `ignore_errors` vers le bloc strict lorsque la première réécriture v2 entre dans la branche ; ne pas laisser les deux règles se contredire.
8. Ne déclarer `kadi.io` `quality_validated` qu’une fois tous les critères attachés à ce statut satisfaits ; T2 ne valide que le sous-module CSV, pas encore Excel, JSON, NetCDF et API.
9. Vérifier que l’import-linter accepte `kadi.io -> kadi.errors` et refuse chacune des dépendances internes interdites énumérées à la section 3.2.
10. Vérifier que le scan Secrets, les tests, le typage et les contrôles de qualité CI restent actifs.

**Livrables**

- code CSV typé strict ;
- tests traçables ;
- registre/statut de migration cohérents ;
- rapport de qualité T2 avec commandes et résultats.

## 8. Matrice exigences → code → tests

Les chemins ci-dessous sont les cibles prévues. Les tests peuvent être séparés en plusieurs fichiers si le volume le justifie, mais ils doivent rester dans les catégories et modules indiqués.

| Exigence | Comportement vérifié | Code cible | Test cible |
|---|---|---|---|
| `FR-IO-01` | Lecture d’un CSV en `DataFrame` avec `RangeIndex` frais et noms de colonnes source conservés | `kadi/io/csv.py` | `tests/unit/io/test_csv.py` — lecture, index, colonnes, lignes et valeurs |
| `FR-IO-02` | Auto-détection UTF-8, Latin-1, CP1252 | `kadi/io/csv.py` — helper privé d’encodage | `tests/unit/io/test_csv.py` — fixtures discriminantes et BOM |
| `FR-IO-03` | Auto-détection `,`, `;`, tabulation, `|` | `kadi/io/csv.py` — helper privé de séparateur | `tests/unit/io/test_csv.py` — candidats, guillemets, ambiguïtés |
| `FR-IO-04` | `decimal` explicite ou auto lorsque non ambigu ; produire des `float` | `kadi/io/csv.py` | `tests/unit/io/test_csv.py` — `3,14`, `3.14`, ambiguïtés et priorité de l’argument explicite |
| `FR-IO-05` | Fichier absent → `SourceUnavailableError(source=str(path))` | `kadi/io/csv.py` | `tests/unit/io/test_csv.py` — chemin inexistant, attribut `source` et cause |
| `FR-IO-06` | Encodage demandé inconnu → `ValidationError(argument="encoding")` | `kadi/io/csv.py` | `tests/unit/io/test_csv.py` — encodage invalide |
| `FR-IO-07` | `nrows=None or >=0` et `skip_rows>=0` selon la sémantique de lignes clarifiée | `kadi/io/csv.py` | `tests/unit/io/test_csv.py` — bornes, zéro et combinaisons |
| `FR-IO-08` | Écriture UTF-8, `\n`, `index=False` par défaut, parents créés par défaut et idempotence | `kadi/io/csv.py` | `tests/unit/io/test_csv.py` — index, `create_parents`, overwrite, Path et bytes identiques |
| `CC-03` | Arguments invalides identifiés dans l’erreur | Validation des paramètres | Tests paramétrés `ValidationError(argument=...)` |
| `CC-07` | Aucun effet de bord à l’import | `kadi/io/__init__.py`, `kadi/io/csv.py` | Test isolé d’import / sécurité |
| `CC-11` | API et documentation technique en anglais ; lecteur CSV préserve les noms bruts source | API/docstrings et `read_csv` | Revue + test de préservation des en-têtes source |
| `CC-14` | Écriture idempotente pour une entrée et des options identiques | `write_csv` | Test de comparaison binaire après deux écritures |
| `CC-02`, `CC-13` | Le lecteur n’invente ni conversion métier ni renommage d’unités ; les unités explicites restent dans les valeurs/noms source | `read_csv` | Tests de préservation des valeurs et de non-normalisation des colonnes |
| `CC-15` | Aucun contenu sensible dans logs/erreurs | Frontière de journalisation et d’erreurs | `tests/security/io/test_csv_security.py`, si créé |
| Façade racine I/O | Exports racine cohérents avec les seuls formats livrés ; absence des classes `*Source` et fonctions I/O futures | `kadi/__init__.py` | `tests/test_root_api.py` — exports CSV présents, anciens exports I/O retirés, autres exports racine préservés |

## 9. Organisation cible des fichiers

### 9.1 Production

```text
kadi/
├── __init__.py           # façade racine : réexports I/O v2 progressifs, selon la politique approuvée
└── io/
    ├── __init__.py       # exports progressivement disponibles
    └── csv.py            # fonctions publiques CSV + helpers privés
```

Les autres modules (`excel.py`, `json.py`, `netcdf.py`, `api.py`) ne sont pas créés vides dans T2.

### 9.2 Tests

```text
tests/
├── unit/
│   └── io/
│       ├── test_csv.py
│       └── conftest.py              # seulement si des fixtures locales sont réutilisées
├── test_root_api.py                 # adaptation limitée à la façade I/O racine
├── property/
│   └── io/
│       └── test_csv_properties.py
├── security/
│   └── io/
│       └── test_csv_security.py     # seulement si tests dédiés utiles
├── integrations/
│   └── io_processing/               # réservé aux flux multi-modules ultérieurs
└── reference/                       # datasets et oracles gelés, inchangés par T2
```

Règles :

- `unit/` reste au singulier ; `integrations/` reste au pluriel.
- Pas de `tests/units/`, `tests/io/` ou `tests/processing/`.
- Ne créer aucun répertoire vide.
- Les tests CSV isolés restent dans `tests/unit/io/` ; ils ne sont pas artificiellement classés comme intégration. Les assertions racine existantes demeurent dans `tests/test_root_api.py` jusqu’à une éventuelle refonte globale de cette suite.
- Ne pas déplacer les anciens tests de `tests/test_kidas/` avant que les remplaçants v2 correspondants soient prêts.
- Les fixtures communes restent dans `tests/conftest.py` si ce fichier existe dans la branche de travail ; sinon, ne pas créer un fichier global pour quelques données propres au CSV.
- Les fichiers fixtures peuvent être générés avec `tmp_path` afin d’éviter de multiplier les datasets statiques.
- Aucun fichier de `tests/reference/` ni aucun oracle n’est réécrit pour faire réussir les nouveaux tests.

## 10. Commandes de validation

Les commandes sont à exécuter dans l’environnement projet `.kadi_venv` et avec le lockfile. Adapter uniquement si les scripts CI du dépôt utilisent une commande canonique différente.

### 10.1 Vérifier l’environnement et l’état Git

```bash
.kadi_venv/bin/python --version
git status --short
git branch --show-current
git rev-parse HEAD
```

### 10.2 Tests unitaires CSV

```bash
.kadi_venv/bin/python -m pytest tests/unit/io/test_csv.py -q
.kadi_venv/bin/python -m pytest tests/unit/io/ -q
```

### 10.3 Tests complémentaires, lorsqu’ils existent

```bash
.kadi_venv/bin/python -m pytest tests/property/io/ -q
.kadi_venv/bin/python -m pytest tests/security/io/ -q
```

Ne pas exécuter une commande visant un répertoire facultatif qui n’a pas été créé.

### 10.4 Suite de tests et couverture

```bash
.kadi_venv/bin/python -m pytest tests/ -q
.kadi_venv/bin/python -m pytest tests/unit/io/ --cov=kadi.io.csv --cov-report=term-missing
```

La couverture ciblée sert à repérer les branches non testées du CSV. Le seuil global ou par module reste celui qui est configuré dans le dépôt ; ne pas abaisser le seuil pour faire passer T2.

### 10.5 Qualité statique et architecture

```bash
.kadi_venv/bin/ruff check kadi/__init__.py kadi/io tests/unit/io tests/test_root_api.py
.kadi_venv/bin/ruff format --check kadi/__init__.py kadi/io tests/unit/io tests/test_root_api.py
.kadi_venv/bin/mypy --strict kadi/io
.kadi_venv/bin/lint-imports
# Vérifier que pyproject.toml ne contient que les ajustements import-linter/qualité approuvés ; uv.lock doit rester inchangé.
```

Ajouter les chemins des dossiers facultatifs `tests/property/io` et `tests/security/io` aux commandes lorsqu’ils existent.

### 10.6 Vérifications CI

- [x] Secrets Scan réussi (vert sur `9b2667a`, PR #331).
- [x] Quality réussi (vert sur `9b2667a`, PR #331).
- [x] Tests réussis sur Python 3.12, 3.13 et 3.14 (761 passed, 4 deselected sur chaque version sur `9b2667a`, couverture globale 79,52 %).
- [ ] Tests d’intégration réseau : 2 échecs sur 4 par timeout de 60 s (`test_phenology_and_hydrology_integration` et `test_risk_indicators_integration`) observés sur `9b2667a` (étape en `continue-on-error: true`), déjà présents à l’identique sur le commit de base `34017a0` (non imputables à T2).
- [x] Aucun check requis n’a été désactivé ou marqué `continue-on-error` pour masquer un défaut CSV (réserve non bloquante : l’envoi du rapport Codecov échoue faute de token).

## 11. Politique de documentation

Les artefacts techniques et docstrings sont en anglais conformément à ADR-0006. Le présent plan de pilotage est en français.

À mettre à jour dans T2 :

1. docstrings Google des fonctions publiques et helpers privés pertinents ;
2. annotations de types complètes, incluant les types de chemins et retours réellement approuvés ;
3. référence d’API CSV au chemin documentaire retenu en T1 ;
4. exemples minimaux de lecture et d’écriture uniquement dans la documentation technique, sans réécrire les notebooks ni le contenu du dossier `examples/` ;
5. matrice de traçabilité exigences/tests ;
6. rapport de clôture T2.

Ne pas documenter des paramètres pandas non exposés par KadiPy. Ne pas annoncer des formats, encodages ou comportements supplémentaires non couverts par les tests.

## 12. Proposition de découpage de la PR T2

Une PR dédiée est recommandée pour garder la revue CSV indépendante des lots Excel, JSON et Processing.

### Inclus

- `kadi/io/csv.py` ;
- adaptation minimale de `kadi/io/__init__.py` aux exports CSV approuvés ;
- synchronisation minimale de `kadi/__init__.py` avec les exports I/O racine v2 progressifs, selon la décision documentée ;
- mise à jour ciblée de `tests/test_root_api.py` pour les seuls exports I/O ;
- tests unitaires CSV et tests property/security justifiés ;
- docstrings et documentation d’API CSV ;
- mise à jour de la traçabilité `FR-IO-01..08` ;
- mise à jour du registre et de l’état de migration de `kadi.io` ;
- extension du contrat import-linter afin que `kadi.io` n’importe que `kadi.errors` ;
- passage de `kadi.io` au statut `in_progress` du registre qualité et activation du typage strict conformément à T0/T1 ;
- ajustements `pyproject.toml` limités à la configuration import-linter/qualité ; aucun changement de dépendance d’exécution ni de `uv.lock` ;
- rapport de tests et de revue.

### Exclus

- refactorisation générale de `kadi.io` au-delà de la façade nécessaire à CSV ;
- implémentation d’autres formats ;
- migration de consommateurs `kadi.kidas` ;
- suppression des anciennes sources et anciens tests ;
- ajout, suppression ou changement de version d’une dépendance d’exécution ;
- modification de `uv.lock` sans changement de dépendance approuvé ;
- modification des exigences normatives sans demande de changement ;
- modifications de `examples/`, `notebooks/` et des oracles de référence.

### Revue de PR

Les reviewers vérifient :

1. conformité exacte à la signature T1 ;
2. couverture explicite de `FR-IO-01..08` et marqueurs de traçabilité ;
3. `kadi.errors` est le seul import interne direct de `kadi.io` ; les dépendances interdites sont couvertes par import-linter ;
4. l’identité des exceptions provient de `kadi.errors`, sans doublons locaux ni import indirect ;
5. aucune utilisation des classes/exceptions v1 dans les surfaces I/O livrées ;
6. cohérence de la façade `kadi` racine avec les fonctions I/O v2 effectivement livrées et absence des anciens aliases I/O ;
7. tests racine I/O ajustés sans altérer les tests météo, marché et KIDAS hors périmètre ;
8. aucune perte silencieuse de lignes ni fallback d’encodage non documenté ;
9. détection des séparateurs protégée contre les champs cités ;
10. détection du séparateur décimal conforme à `decimal` et sans inférence silencieuse depuis le séparateur de colonnes ;
11. écriture UTF-8, fins `\n`, `index`, `create_parents`, `Path` résolu et idempotence conformes ;
12. absence d’effet de bord à l’import ;
13. typage strict, Ruff, import-linter et tests CI verts ;
14. registre de migration cohérent sans déclarer tout `kadi.io` terminé prématurément.

## 13. Risques et mesures de maîtrise

| Risque | Conséquence | Mesure de maîtrise |
|---|---|---|
| PR #330 non fusionnée ou modifiée en revue | Implémentation fondée sur un contrat qui n’est pas encore sur la branche cible | Bloquer le code tant que T1 n’est pas fusionnée ; vérifier les versions finales des contrats |
| Détails résiduels de détection/slicing/écriture non spécifiés | Résultats divergents ou engagements publics inventés | Clarification ciblée dans `io-contracts.md` avant tests normatifs des seuls cas concernés |
| Violation de la frontière d’import | Couplage de `kadi.io` au socle ou à des modules métier | Autoriser `kadi.errors` uniquement ; renforcer import-linter conformément à T1 |
| Confusion Latin-1 / CP1252 | Attribution non fiable de l’encodage d’origine | Fixtures avec octets discriminants ; documenter l’indistinguabilité quand elle existe |
| Auto-détection ambiguë | Choix arbitraire du séparateur ou de l’encodage | Résultat et erreur d’ambiguïté définis en T1 ; aucun fallback implicite |
| Détection sur champs cités | Mauvaise découpe des colonnes | Tests de dialecte CSV et de valeurs contenant des séparateurs |
| Décimal déduit du séparateur de colonnes | Nombres interprétés incorrectement | Argument explicite ; interaction fixée par contrat |
| Lignes malformées tolérées silencieusement | Perte de données | Politique d’erreur explicite et tests de non-perte |
| Tests d’aller-retour trop stricts | Faux échecs dus à l’inférence de types CSV | Définir les valeurs représentables et les conversions attendues |
| API publique trop large | Couplage à pandas et engagements impossibles à tenir | Aucune transmission générique de `**kwargs` |
| Régression de la façade `kadi.io` | Imports historiques cassés avant migration complète | Exposer seulement les symboles v2 approuvés ; garder les modules legacy inchangés et non importés |
| Déclaration prématurée `quality_validated` | Registre qualité trompeur | Ne valider le module complet qu’après les lots I/O requis |
| Élargissement non demandé à la sécurité tableur | Altération des données exportées | Pas de neutralisation de formules implicite ; fonctionnalité séparée si exigée |

## 14. Critères d’acceptation de T2

T2 est terminée lorsque tous les critères suivants sont démontrés :

### Contrats et architecture

- [x] T0 (#329) et T1 (#330 fusionnée) sont référencées par leur commit ; les contrats utilisés sont ceux de la branche cible.
- [x] La signature de `read_csv` est exactement celle de `io-contracts.md`.
- [x] La signature de `write_csv` est exactement celle de `io-contracts.md`.
- [x] `PathInput`, valeurs par défaut, `Path` résolu et sémantiques `index`/`create_parents` sont documentés et testés.
- [x] `kadi.errors` est l’unique import interne autorisé ; les exceptions publiques exactes sont utilisées.
- [x] Les imports de production respectent le graphe de dépendances accepté et import-linter le vérifie.
- [x] La règle progressive de `kadi.io.__all__` est documentée et acceptée ; `__all__` intermédiaire ne référence aucun symbole absent.
- [x] `kadi/__init__.py` ne réexporte que `read_csv` et `write_csv` parmi les fonctions I/O livrées à T2 ; les anciens `*Source`, aliases I/O et fonctions I/O non encore livrées ont été retirés conformément à la politique racine approuvée.
- [x] `tests/test_root_api.py` vérifie cette transition sans supprimer les tests non liés à I/O ; les tests `write`/`info`/`ping` et détection d’extension sont conservés pour être réintroduits avec T6.
- [x] Les clarifications nécessaires aux cas ambigus couverts par les tests ont été approuvées et référencées ; aucune ambiguïté non tranchée n’est transformée en comportement implicite.

### Exigences fonctionnelles

- [x] `FR-IO-01` : un fichier CSV valide est lu en `DataFrame`.
- [x] `FR-IO-02` : `encoding="auto"` reconnaît les trois encodages contractuels sur fixtures discriminantes.
- [x] `FR-IO-03` : `sep="auto"` reconnaît les quatre séparateurs contractuels.
- [x] `FR-IO-04` : `decimal` accepte `auto`, `.` ou `,` ; l’auto-détection ne s’applique que lorsque non ambiguë et les nombres attendus deviennent `float`.
- [x] `FR-IO-05` : un fichier absent lève `SourceUnavailableError(source=str(path))`.
- [x] `FR-IO-06` : un codec demandé inconnu lève `ValidationError(argument="encoding")` ; un codec connu qui échoue à décoder un contenu relève de `DataError`.
- [x] `FR-IO-07` : `nrows=None or >=0` et `skip_rows>=0`, avec sémantique de lignes formellement clarifiée.
- [x] `FR-IO-08` : le writer produit UTF-8 avec fins `\n`, gère `index=False/True`, `create_parents=True/False`, retourne le `Path` résolu et est idempotent octet par octet.

### Qualité, robustesse et sécurité

- [x] Les cas BOM, fichier vide, en-tête seul, guillemets, lignes malformées et détection ambiguë sont testés selon le contrat ou inscrits comme réserves non bloquantes si hors du périmètre spécifié.
- [x] Les arguments invalides portent le nom de l’argument dans `ValidationError` (`CC-03`).
- [x] Les écritures sont byte-for-byte idempotentes pour les mêmes données/options (`CC-14`) ; les lecteurs retournent un `RangeIndex` frais, préservent les en-têtes source et ne convertissent pas implicitement chaînes vides/blanches ou sentinelles en NA.
- [x] Le package s’importe sans lecture de fichier, accès réseau ou détection (`CC-07`).
- [x] Aucun secret ou contenu complet du fichier ne fuit dans les logs ou messages d’erreur (`CC-15`).
- [x] Aucune exception legacy, aucun `**kwargs` non documenté et aucun fallback silencieux ne subsistent dans le nouveau chemin CSV.
- [x] Le code CSV ne dépend d’aucun mécanisme pickle ou cache ; `kadi/_sources` et les anciens tests Kidas restent intacts.
- [x] Ruff, mypy strict, import-linter, tests ciblés et tests complets passent.
- [x] Les checks CI requis sont verts sur Python 3.12, 3.13 et 3.14 (`9b2667a` : 761 passed, 4 deselected ; couverture globale 79,52 %).
- [x] La matrice exigences → code → tests et le registre qualité reflètent exactement l’état livré.
- [x] Aucun fichier historique ou dataset de référence hors périmètre n’a été modifié.

## 15. Conditions de passage à T3 — `kadi.io.excel`

T3 peut commencer lorsque :

- [ ] T2 est fusionnée dans `refactor/v2.0.0` ou son état est explicitement accepté comme base de travail ;
- [ ] `read_csv` et `write_csv` sont stables et documentés ;
- [ ] le contrat d’erreurs et la politique d’import de `kadi.io` sont réutilisables par Excel, notamment l’unique import interne autorisé `kadi.errors` ;
- [ ] la façade `kadi.io` peut accueillir un nouveau format sans réintroduire `kadi.kidas` ;
- [ ] la stratégie de tests catégorie → module est appliquée ;
- [ ] les réserves CSV connues sont fermées ou enregistrées comme non bloquantes pour Excel.

T3 ne doit pas redéfinir les décisions CSV déjà acceptées simplement parce qu’un autre moteur de lecture a des paramètres différents.

## 16. Fiche de clôture T2 — à compléter après exécution

**Statut actuel :** PR #331 ouverte et fusionnable sur `feat/io-csv` (0 thread de revue ouvert ; CI principale verte sur `9b2667a` : `Secrets Scan`, `Quality`, `Tests` Python 3.12/3.13/3.14 avec 761 passed / 4 deselected et couverture globale 79,52 % ; réserves CI non bloquantes : 2/4 tests d'intégration réseau en timeout 60 s déjà présents sur le commit de base `34017a0`, et échec d'envoi Codecov faute de token). Prête pour approbation humaine finale et fusion dans `refactor/v2.0.0`.

| Élément | Résultat / preuve |
|---|---|
| SHA de départ | `34017a0bcb744d383931cf13c67dda8f18019cb2` (`refactor/v2.0.0`, post-PR #330) |
| SHA de clôture | À renseigner uniquement après fusion effective de la PR #331 |
| PR #329 / commit de fusion T0 | `40e18f57cf497bd3fcd33437b1754a9a493451c6` (squash merge PR #329 vérifié sur `refactor/v2.0.0`) |
| PR #330 / commit de fusion T1 | `34017a0bcb744d383931cf13c67dda8f18019cb2` (squash merge PR #330 vérifié sur `refactor/v2.0.0`) |
| Version/empreinte du contrat I/O T1 | `docs/specifications/contracts/io-contracts.md` (clarifications section 3.4 approuvées le 2026-12-21) |
| Version/empreinte du contrat DataFrame T1 | `docs/specifications/contracts/dataframe-contracts.md` (`34017a0`) |
| PR T2 | [#331](https://github.com/delsDin/kadipy/pull/331) (`feat/io-csv` -> `refactor/v2.0.0`, ouverte et fusionnable, 15 fichiers, 0 thread de revue ouvert, dernier commit code vérifié `9b2667a`) |
| Signature `read_csv` | `read_csv(path: PathInput, *, encoding: str = "auto", sep: str = "auto", decimal: Literal["auto", ".", ","] = "auto", nrows: int \| None = None, skip_rows: int = 0) -> pd.DataFrame` |
| Signature `write_csv` | `write_csv(data: pd.DataFrame, path: PathInput, *, index: bool = False, create_parents: bool = True) -> Path` |
| Vérification frontière `kadi.io -> kadi.errors` uniquement | Vérifiée par `lint-imports` (4/4 contrats respectés) et `tests/security/io/test_csv_security.py` |
| Décision `kadi.io.__all__` progressif approuvée | Approuvée le 2026-12-21 et inscrite dans `io-contracts.md` (`__all__ = ["read_csv", "write_csv"]` en T2) |
| Façade racine `kadi` synchronisée ; tests I/O de `tests/test_root_api.py` ; tests génériques différés à T6 | `kadi/__init__.py` synchronisé ; `tests/test_root_api.py` adapté ; `tests/test_issue_200.py` et `tests/test_issue_201.py` supprimés conformément à `ADR-0004` |
| Clarifications contractuelles résiduelles traitées | 7 clarifications approuvées le 2026-12-21 et inscrites dans `docs/specifications/contracts/io-contracts.md` |
| Encodages testés | UTF-8, UTF-8-SIG (BOM retiré), Latin-1 (dont octet `0x81`), CP1252 (dont `0x80` Euro), frontière multi-octets 64 KiB, codec explicite valide/inconnu/invalide |
| Séparateurs testés | `,`, `;`, `\t`, `\|`, champs cités contenant délimiteur, guillemets doublés, champs cités multilignes avec lignes blanches et >50 lignes physiques (<50 enregistrements logiques), troncature bornée déterministe, une colonne, égalité ambiguë (`DataError`), séparateur explicite `:`, valeurs invalides |
| Contrat décimal | `3,14` et `3.14` en `float`, `;` avec `.` non forcé en `,`, détection sur enregistrements logiques multilignes, mélange ambigu (`DataError`), priorité explicite, conflit `sep=","` + `decimal=","` (`ValidationError`) |
| Sémantique `nrows` / `skip_rows` | `skip_rows` saute lignes physiques avant en-tête ; `nrows` borne les lignes de données après en-tête (`nrows=0` supporté) ; négatifs/booléens rejetés ; en-têtes dupliqués, vides, espacés et cités préservés exactement |
| Fichiers vides / BOM / lignes malformées | 0 octet, blanc uniquement, `skip_rows` au-delà EOF, guillemets non fermés, colonnes en trop ou en moins -> `DataError` ; en-tête seul -> DataFrame vide |
| `Path` résolu, `create_parents`, overwrite, fins `\n`, séparateur de sortie et BOM | UTF-8 sans BOM, `,`, `\n`, `na_rep=""`, `Path.resolve()`, `create_parents=True/False`, écrasement idempotent octet par octet, non-mutation |
| Tests `FR-IO-01..08` | Couverts par `tests/unit/io/test_csv.py` (marqueurs `@pytest.mark.requirement`) |
| Tests `CC-03`, `CC-07`, `CC-14`, `CC-15` | Couverts par `tests/unit/io/test_csv.py`, `tests/property/io/test_csv_properties.py` et `tests/security/io/test_csv_security.py` |
| Tests property | `tests/property/io/test_csv_properties.py` (3 propriétés Hypothesis déterministes `derandomize=True`) |
| Tests security | `tests/security/io/test_csv_security.py` (isolation sous-processus `CC-07`, scan AST anti-pickle/eval, non-fuite de contenu `CC-15`) |
| Ruff | `ruff check` + `ruff format --check` + `C901 <= 10` : 0 erreur |
| Mypy strict | `mypy kadi/io` et `mypy --strict kadi/io` : 0 erreur (2 fichiers) |
| Import-linter | 4 contrats respectés, 0 violation (`kadi.io` limité à `kadi.errors`) |
| Tests ciblés | 78 passed (`tests/unit/io`, `tests/property/io`, `tests/security/io`, `tests/test_root_api.py`, `tests/test_ci_quality_scope.py`, `--doctest-modules kadi/io`), couverture 93 % sur `kadi.io` |
| Suite complète | `761 passed, 4 deselected` (`-m "not integration"`, vérifiée localement et en CI sur `9b2667a`) |
| CI Python 3.12 / 3.13 / 3.14 | Sur `9b2667a` : `Secrets Scan`, `Quality` et `Tests` (761 passed, 4 deselected sur Python 3.12, 3.13 et 3.14 ; couverture globale 79,52 %) verts ; réserves non bloquantes : 2/4 tests d'intégration réseau (`test_phenology_and_hydrology_integration`, `test_risk_indicators_integration`) en timeout 60 s (déjà présents sur `34017a0`, hors régression T2) et échec d'envoi Codecov faute de token |
| Registre de migration `kadi.io` (`in_progress`, sans `quality_validated` prématuré) | `kadi.io` passé à `in_progress` dans `module-migration-registry.json` et `module-migration-status.md` |
| Contrat import-linter | Étendu dans `pyproject.toml` (`io-must-not-import-domain-modules`) |
| État de `pyproject.toml` / `uv.lock` (sans dépendance nouvelle) | `pyproject.toml` : uniquement `mypy` + `import-linter` ; `uv.lock` intact (`uv lock --check` OK) |
| Documentation/traçabilité | `io-contracts.md`, `module-migration-registry.json`, `module-migration-status.md`, `04-plan-t2-kadi-io-csv.md` |
| Réserves non bloquantes | 2/4 tests d'intégration réseau en timeout 60 s déjà présents sur `34017a0` (hors périmètre T2) ; envoi Codecov en échec faute de token ; tests génériques `write`/`info`/`ping` différés à T6 ; `kadi._utils` reste un namespace sans `__init__.py` (vérifié via test sécurité d'import) |
| Approbation du mainteneur | Clarifications approuvées le 2026-12-21 ; implémentation prête pour revue finale et fusion de la PR #331 |

**T2 n’est clôturée qu’après revue de la PR et acceptation des preuves.** Le succès des seuls tests CSV ne permet pas de déclarer `kadi.io` complet ou `quality_validated` : les lots Excel, JSON, NetCDF et API restent à réaliser.
