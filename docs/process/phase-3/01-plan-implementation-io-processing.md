# Phase 3 - Plan d'implémentation de `kadi.io` et `kadi.processing`

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 |
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| Phase | 3 - I/O et préparation des données |
| Statut du document | Clôturé sous réserves explicites (PR #329 à #348 fusionnées dans `refactor/v2.0.0` ; SHA de code `96bd8a59986be19e837e108417e9b229904e1d4a`, SHA de clôture documentaire `44c89e5b06dff0e71678a607f2e3b2e663f8138b`) |
| Références normatives | `REACTORISATION.md`, `EXIGENCE.md`, `USE-CASE.md`, `DEMARCHE-REFACTORISATION.md`, `CORE-CONTRACTS.md`, ADR-0002, ADR-0003, ADR-0004, ADR-0006, ADR-0007, ADR-0008 et ADR-0009 |
| Environnement de développement | `.kadi_venv` |

> **Suivi d'exécution :** ce plan directeur a été exécuté de bout en bout à travers les PR #329 à #348 fusionnées dans `refactor/v2.0.0` (du SHA de départ `dc302a3205ca3ec7ad870a8b695881bd43b1c01c` au SHA de code `96bd8a59986be19e837e108417e9b229904e1d4a`, puis clôture documentaire fusionnée en PR #348 au SHA `44c89e5b06dff0e71678a607f2e3b2e663f8138b`). Les sections 1 à 12 conservent le cadrage initial de la phase ; les sections 13 et 16 consignent les preuves vérifiées et les réserves explicitement maintenues ouvertes (`G4`/`DE-3`, `QU-5`, `D6`, `SPEC-006`). Clôturer la Phase 3 sous réserves ne clôt aucune de ces réserves : conformément à la décision du mainteneur (Option A), `kadi.processing` reste au statut `in_progress` dans `docs/audit/quality/module-migration-registry.json` tant que la porte `G4`/`DE-3` (`kadi.processing.crops`) reste ouverte.

---

## 1. Objectif

Construire deux modules cohérents, testables et documentés qui fournissent la chaîne de traitement des données de KadiPy 2.0 :

- `kadi.io` : lecture, inspection et écriture de sources locales ou distantes ;
- `kadi.processing` : nettoyage, validation, normalisation, référentiels et pipelines reproductibles.

La phase doit aboutir à une implémentation de `UC-1` de bout en bout et à la validation des comportements de `UC-7` et `UC-10` qui relèvent de ces deux modules.

La Phase 3 s’appuie sur le socle technique désormais intégré : `kadi.errors`, `kadi.config`, `kadi.cache`, `kadi._http` et `kadi._types`. Elle ne doit pas réimplémenter leurs responsabilités.

## 2. État d’entrée de la phase

### 2.1 Phase 2

Les PR #324 à #328 sont fusionnées dans `refactor/v2.0.0` :

- #324 : socle technique ;
- #325 : absence d’effets de bord à l’import ;
- #326 : décision de report de la suppression de la désérialisation `pickle` ;
- #327 : tests des erreurs, configurations, cache et HTTP ;
- #328 : tests de propriétés Hypothesis.

La CI du dernier commit du PR #328 est réussie : Secrets Scan, Quality, tests Python 3.12, 3.13 et 3.14, et tests d’intégration réseau. La Phase 2 est considérée comme clôturée.

### 2.2 Inventaire initial constaté sur `refactor/v2.0.0`

| Élément | État constaté | Conséquence pour la Phase 3 |
|---|---|---|
| `kadi/io/` | Contient un seul `__init__.py` historique d’environ 12,5 Ko. Il importe directement `kadi.kidas.sources`, expose des classes `*Source`, accepte de nombreux `**kwargs` et lève notamment `ImportError` pour NetCDF absent. | À reconstruire autour des contrats v2 ; ne pas conserver automatiquement les anciennes classes ou signatures. |
| `kadi/kidas/` | Package historique présent : `cleaner.py`, `validator.py`, `normalizer.py`, `pipeline.py`, `cache.py`, `sources/` et fichiers associés. | À remplacer par `kadi.processing`, puis à supprimer une fois les consommateurs migrés. |
| `kadi/_sources/` | Contient des clients liés notamment à Open-Meteo, CHIRPS, SoilGrids, WFP et au change. | À auditer avec les consommateurs. Ne pas supprimer tout le dossier en Phase 3 tant que les phases météo et marché en dépendent. |
| `tests/test_kidas/` | Suite historique liée au package Kidas et à ses sources. | À utiliser comme matériau de caractérisation ; ne pas réécrire avant que les remplaçants soient disponibles. |
| `tests/` | Contient déjà `unit/`, `property/`, `security/`, `integrations/`, `reference/` ainsi que `test_kidas/`. | Créer des suites dédiées à `io` et `processing` sans mélanger les tests du socle. |
| Registre de migration | `kadi.io` et `kadi.kidas` sont encore `not_started`. `kadi.core` est `quality_validated`. Aucun module `kadi.processing` n’est encore enregistré. | Mettre à jour le registre au début de la migration, puis à chaque promotion de statut. |
| Dépendances | `pyproject.toml` déclare actuellement `geospatial` et `xls`. `xarray` et `netCDF4` figurent dans les dépendances de base ; `rioxarray` et `rasterio` sont dans `geospatial`. | Réconcilier les dépendances actuelles avec les contrats optionnels NetCDF avant de toucher aux extras. |

L’inventaire détaillé des fichiers et des consommateurs sera complété dans la première tâche de la phase. Ce tableau n’autorise aucune suppression anticipée.

## 3. Documents à consulter

Les documents suivants constituent les références de travail :

1. `docs/specifications/REACTORISATION.md` — architecture cible, responsabilités et correspondances entre anciens et nouveaux modules.
2. `docs/specifications/EXIGENCE.md` — exigences `FR-IO-*`, `FR-DA-*`, `CC-*` et critères de vérification.
3. `docs/specifications/USE-CASE.md` — scénarios `UC-1`, `UC-7` et `UC-10`.
4. `docs/specifications/DEMARCHE-REFACTORISATION.md` — séquence des phases et critères de sortie de la Phase 3.
5. `docs/specifications/CORE-CONTRACTS.md` — contrats des exceptions, de configuration, du cache, du transport HTTP et des types partagés.
6. `docs/adr/ADR-0002-*.md` — décision relative à `kadi.io` (utiliser le chemin exact présent dans le dépôt).
7. `docs/adr/ADR-0003-*.md` — choix de `kadi.processing` à la place de `kadi.data`.
8. `docs/adr/ADR-0004-*.md` — absence de garantie de compatibilité avec l’API v1.x et nécessité d’un guide de migration.
9. `docs/adr/ADR-0006-*.md` — anglais pour le code, les noms publics, docstrings, commentaires, messages d’erreur et documentation technique.
10. `docs/audit/quality/module-migration-registry.json` et `module-migration-status.md` — périmètre de qualité et statut de migration des modules.
11. Les décisions techniques et demandes de changement acceptées dans `docs/adr/` et `docs/changes/`, notamment celles qui concernent les références de cultures, les unités et les dépendances optionnelles.

En cas de divergence entre deux documents approuvés, suspendre uniquement le lot concerné, consigner l’écart et obtenir une décision. Ne pas choisir silencieusement une interprétation.

## 4. Principes d’implémentation

1. **Contrats avant code.** Les signatures publiques, types de retour, unités, erreurs et dépendances doivent être définis avant l’implémentation du lot correspondant.
2. **Une responsabilité par module.** `io` lit, inspecte et écrit ; `processing` transforme et contrôle les données. Les calculs purs ne doivent pas être enfouis dans des classes de sources.
3. **Dépendances orientées.** `kadi.io` ne dépend d’aucun autre module interne de KadiPy. `kadi.processing` utilise les interfaces publiques de `kadi.io` et respecte la matrice de dépendances approuvée.
4. **Fonctions pures d’abord.** Les opérations de nettoyage, validation et normalisation ne modifient jamais le `DataFrame` reçu ; elles retournent un nouveau résultat et, lorsque prévu, un rapport.
5. **Pas de repli silencieux.** Une source absente, une extension inconnue, une réponse malformée ou une donnée insuffisante produit le comportement d’erreur défini par les exigences.
6. **Pas de conversion implicite hasardeuse.** Les unités, devises, dates, encodages et noms de cultures doivent être explicites et vérifiables.
7. **Pas de compatibilité v1.x implicite.** Ne conserver aucun alias, shim, `__getattr__` ou `**kwargs` uniquement pour préserver l’ancienne API, sauf décision dédiée.
8. **Pas d’I/O à l’import.** Les dépendances optionnelles sont chargées paresseusement ; l’import des modules ne lit ni fichier, ni configuration, ni réseau.
9. **Tests déterministes.** Pas de réseau réel ni de temps d’attente réel dans les tests unitaires ; injecter les transports, clients et horloges.
10. **Références gelées.** Ne pas modifier les données de référence v1.2.2 ni leurs oracles indépendants sans demande de changement approuvée.
11. **Langue.** Code, API, docstrings, commentaires, messages d’erreur et documentation technique en anglais. Les documents internes de pilotage peuvent rester en français.

## 5. Périmètre

### 5.1 Inclus — `kadi.io`

- CSV : lecture, détection d’encodage et de séparateur, séparateur décimal, sélection des lignes et écriture UTF-8.
- Excel : lecture et écriture `.xlsx`, support `.xls` lorsque l’extra prévu est installé, liste et sélection des feuilles, détection d’en-têtes et traitement des cellules fusionnées selon le contrat.
- JSON : lecture de listes d’enregistrements, aplatissement des objets imbriqués, écriture selon les orientations spécifiées et validation de la racine JSON.
- NetCDF : lecture tabulaire, sélection spatiale et temporelle, import optionnel selon le contrat de dépendances retenu.
- API : lecture de réponses JSON HTTPS, authentification via `Authorization`, extraction des clés conteneur reconnues et erreurs sûres.
- Fonctions transverses : `write`, `info` et `ping`.

### 5.2 Inclus — `kadi.processing`

- `clean` : doublons, imputation, valeurs aberrantes, dates, texte et orchestration du nettoyage.
- `validate` : schéma, plages, coordonnées, unicité, références, score de qualité et agrégation des contrôles.
- `normalize` : noms de colonnes, unités, devises, codes de cultures, noms et coordonnées des marchés, géométrie si l’extra requis est disponible.
- `crops` : référentiel unique et traçable des cultures.
- `pipeline` : étapes déclaratives ordonnées, rapport, sérialisation de configuration et cache reproductible.

### 5.3 Migration incluse

- Remplacement fonctionnel de `kadi.kidas` par `kadi.processing`.
- Remplacement des sources de fichiers de `kadi.kidas.sources` par les implémentations de `kadi.io`.
- Migration des consommateurs directs de `kadi.kidas` et de l’ancien `kadi.io`.
- Suppression du package `kadi.kidas`, y compris `kadi/kidas/cache.py`, lorsque tous ses remplaçants et consommateurs sont validés.
- Suppression de la désérialisation `pickle` de l’ensemble du code de production, puis extension du contrôle de sécurité à tous les modules Python de production.

### 5.4 Exclus

- Reconstruction de `kadi.weather` et `kadi.market`, qui relève respectivement des phases 4 et 5.
- Décision finale D6 relative à CHIRPS / à l’extra géospatial et décision D7 relative à la prévision expérimentale du marché. Ces portes restent ouvertes.
- Réécriture des exemples et notebooks ; elle appartient à la phase de finalisation.
- Garantie de compatibilité avec l’API v1.x ou migration automatique des anciens caches.
- Suppression automatique des caches ou fichiers de données présents sur les machines des utilisateurs.
- Modification des références gelées et des oracles sans demande de changement acceptée.

**Attention aux dépendances croisées :** `kadi/_sources/` est encore utilisé par des composants météo et marché. La Phase 3 doit inventorier et réduire les références à `kadi.kidas`, mais ne doit pas supprimer globalement `kadi._sources` avant que les phases 4 et 5 aient remplacé ses consommateurs. Toute suppression de fichier de ce dossier exige une preuve d’absence de consommateur actif ou une migration coordonnée approuvée.

## 6. Points de conception à résoudre avant les lots concernés

Ces points sont des écarts ou ambiguïtés entre les contrats existants. Le plan ne les tranche pas unilatéralement. Ils doivent être résolus par une décision écrite avant l’implémentation du lot concerné.

### G1 — Client HTTP dans `kadi.io`

- La matrice d’architecture impose que `kadi.io` ne dépende d’aucun module interne `kadi.*`.
- `FR-IO-40` à `FR-IO-43` exigent cependant des requêtes API HTTPS, avec timeout, retries et protection des secrets, responsabilités déjà fournies par `kadi._http`.

**Proposition à évaluer :** injecter dans `read_api` et dans les opérations distantes un client/requester décrit par un `Protocol` local à `kadi.io`. Une instance de `kadi._http.HttpClient` pourrait satisfaire ce contrat structurellement sans import direct depuis `kadi.io`. Le contrat doit préciser qui construit le client et comment `ping` utilise ce transport.

À défaut, toute dépendance directe de `kadi.io` vers `kadi._http` nécessite une modification formelle de la matrice d’architecture.

### G2 — Cache et provenance dans `kadi.processing`

- `FR-DA-44` exige un cache reproductible utilisant le cache partagé et une invalidation lorsque la source change.
- La matrice de dépendances de la démarche limite actuellement `kadi.processing` à `kadi.io` et `kadi.errors`.
- `CORE-CONTRACTS.md` identifie néanmoins `ProvenanceEntry` comme type partagé consommé par `kadi.processing`.

**Proposition à évaluer :** définir un port de cache injecté dans `Pipeline`, avec un adaptateur au niveau de composition qui utilise `CacheStore` et `ProvenanceEntry`. Cela préserverait l’indépendance de `processing`, sous réserve que le contrat soit suffisamment clair et testable. Une dépendance directe vers `kadi.cache` et `kadi._types` est une autre option, mais elle exige une demande de changement de la matrice des couches.

Aucun cache métier supplémentaire ne doit être créé dans `kadi.processing`.

### G3 — Dépendances NetCDF et extras

- Le contrat `FR-IO-30` décrit un comportement en cas d’absence de `xarray` et demande une `ConfigurationError` identifiant l’extra.
- Le `pyproject.toml` actuel déclare `xarray` et `netCDF4` dans les dépendances de base ; l’extra `geospatial` contient actuellement `rioxarray` et `rasterio`.
- `FR-IO-10` et la configuration actuelle définissent également un extra `xls` pour le support `.xls`.

Avant le lot NetCDF, déterminer si le contrat doit être aligné sur les dépendances actuelles ou si une demande de changement doit rendre NetCDF réellement optionnel. Ne pas renommer ni créer un extra géospatial et ne pas fermer D6 dans le cadre de cette décision. La documentation d’erreur doit utiliser le nom exact de l’extra finalement approuvé.

### G4 — Référentiel de cultures et données de marché

`FR-DA-34` et `FR-DA-35` nécessitent des tables de correspondance fiables. Confirmer la source, la version, la licence, les variantes orthographiques, les codes FAO et la provenance des coordonnées avant de figer les données. Ne pas inventer de correspondance et ne pas choisir implicitement entre FAO et INSAE si la décision correspondante n’est pas déjà acceptée.

### G5 — Contrats des `DataFrame`

Avant d’implémenter les transformations, documenter pour chaque jeu de données : colonnes, types logiques, unités, valeurs manquantes, timezone, ordre des colonnes, comportement sur index et règles d’arrondi. Les contrats doivent être partagés par les lecteurs, les fonctions de traitement, les tests et les exemples futurs.

## 7. Structure cible indicative

La structure de production ci-dessous est une cible de travail à confirmer par les contrats. Pour les tests, retenir une organisation **par catégorie, puis par module** : le premier niveau indique la nature du test (`unit`, `property`, `security` ou `integrations`) et le niveau suivant le module concerné. Cette convention prolonge les répertoires déjà présents dans le dépôt.

```text
kadi/
├── io/
│   ├── __init__.py
│   ├── csv.py
│   ├── excel.py
│   ├── json.py
│   ├── netcdf.py
│   └── api.py
│
└── processing/
    ├── __init__.py
    ├── clean.py
    ├── validate.py
    ├── normalize.py
    ├── crops.py
    └── pipeline.py

tests/
├── unit/
│   ├── io/
│   │   ├── test_csv.py
│   │   ├── test_excel.py
│   │   ├── test_json.py
│   │   ├── test_netcdf.py
│   │   ├── test_api.py
│   │   └── test_dispatch.py
│   └── processing/
│       ├── test_clean.py
│       ├── test_validate.py
│       ├── test_normalize.py
│       ├── test_crops.py
│       └── test_pipeline.py
├── property/
│   ├── io/
│   └── processing/
├── security/
│   ├── io/
│   └── processing/
├── integrations/
│   └── io_processing/
│       ├── test_uc1_price_survey.py
│       ├── test_uc7_pipeline_cache.py
│       └── test_uc10_file_quality.py
├── reference/      # données et oracles gelés : ne pas modifier sans DC
└── conftest.py     # fixtures communes ; fixtures locales dans les conftest.py imbriqués
```

Règles d’organisation :

- Conserver `unit/` au singulier et `integrations/` au pluriel, conformément aux répertoires existants. Ne pas créer `tests/units/` ni des dossiers de premier niveau `tests/io/` ou `tests/processing/`.
- Placer les tests déterministes de fonctions et de comportements isolés dans `tests/unit/<module>/`.
- Placer les tests Hypothesis et autres tests de propriétés dans `tests/property/<module>/`, lorsque ces tests apportent une couverture distincte des tests unitaires.
- Placer les tests de sécurité propres à un module dans `tests/security/<module>/`. Les contrôles transverses — notamment le scan global des mécanismes de désérialisation — restent au niveau `tests/security/` et peuvent conserver `tests/security/test_core_security.py`.
- Placer les scénarios qui traversent `io` et `processing` dans `tests/integrations/io_processing/`, et non dans l’un des deux modules. Les tests UC-1, UC-7 et UC-10 sont de cette catégorie.
- Conserver `tests/reference/` pour les données et oracles gelés. Garder les fixtures générales dans `tests/conftest.py` et ajouter un `conftest.py` imbriqué seulement lorsqu’un ensemble de tests partage des fixtures spécifiques.
- Ne pas créer de répertoire ou de fichier vide : `property/<module>/` et `security/<module>/` ne sont ajoutés que si des tests dédiés sont justifiés.
- Laisser `tests/test_kidas/` en place pendant la caractérisation et jusqu’à ce que les tests de remplacement soient écrits et exécutables. Sa suppression intervient avec la migration finale, sans déplacer mécaniquement les anciens tests si leurs contrats ne sont plus valides.

Cette organisation permet d’exécuter toute une catégorie (`tests/unit/`) ou une partie ciblée (`tests/unit/io/`) sans confondre les tests d’un module avec les scénarios d’intégration entre modules.

Les helpers privés (`_common.py`, adaptateurs ou protocoles) ne seront ajoutés que lorsqu’une responsabilité transversale est démontrée. Les fonctions publiques et leurs exports `__all__` seront définis explicitement.

## 8. Tâches d’exécution

### T0 — Audit initial et caractérisation

1. Relever le SHA exact de `refactor/v2.0.0` au démarrage et vérifier que la branche est propre et à jour.
2. Inventorier récursivement `kadi/io`, `kadi/kidas`, `kadi/kidas/sources`, `kadi/_sources`, leurs imports et tous leurs consommateurs dans `kadi/`.
3. Examiner les tests `tests/test_kidas/`, les tests racine, les tests météo et marché uniquement pour identifier les contrats et dépendances existants.
4. Cartographier chaque ancienne fonction/classe vers une exigence `FR-IO-*` ou `FR-DA-*`, ou la classer explicitement comme hors cible/sans remplacement.
5. Identifier les usages de `pickle`, y compris import, chargement, sauvegarde ou wrappers de désérialisation, dans tout le code de production.
6. Relever les dépendances optionnelles et les marqueurs CI/mypy/import-linter concernés.
7. Exécuter la baseline des tests applicables et enregistrer les résultats sans modifier les tests historiques.
8. Mettre à jour le registre de migration pour refléter l’entrée en `in_progress` des modules concernés, sans promouvoir prématurément leur statut.

**Livrable :** inventaire des fichiers/consommateurs, matrice ancien-vers-nouveau, baseline et liste des risques/gates. Aucun fichier de production n’est supprimé dans T0.

### T1 — Contrats publics et décisions d’architecture

1. Définir les signatures publiques et `__all__` de `kadi.io`.
2. Définir les signatures publiques et `__all__` de `kadi.processing`.
3. Définir les modèles de résultat et rapports : `IOInfo`, rapports de nettoyage/validation, rapport de pipeline, ou types équivalents uniquement si nécessaires aux exigences.
4. Spécifier les exceptions par cas : `ValidationError`, `SourceUnavailableError`, `ConfigurationError`, `DataError`.
5. Rédiger les contrats `DataFrame` et les unités.
6. Trancher G1 à G5, au moins pour les lots qui vont commencer, à travers ADR ou demandes de changement acceptées.
7. Ajouter ou corriger les contrats d’architecture et de traçabilité avant de coder si une décision modifie la matrice actuelle.

**Critère de passage :** aucun lot ne commence avec une signature, une dépendance ou une donnée de référence indéterminée qui pourrait changer sa conception.

### T2 — `kadi.io.csv`

1. Implémenter la lecture CSV vers `DataFrame` (`FR-IO-01`).
2. Détecter `utf-8`, `latin-1` et `cp1252` lorsque `encoding="auto"` (`FR-IO-02`).
3. Détecter `,`, `;`, tabulation et `|` lorsque `sep="auto"` (`FR-IO-03`).
4. Gérer le séparateur décimal `,` ou `.` selon l’argument explicite (`FR-IO-04`).
5. Lever `SourceUnavailableError` pour un fichier absent (`FR-IO-05`).
6. Lever `ValidationError(argument="encoding")` pour un encodage demandé inconnu (`FR-IO-06`).
7. Implémenter `nrows` et `skip_rows` avec des noms de paramètres explicites (`FR-IO-07`).
8. Écrire en CSV UTF-8, avec option explicite pour l’index (`FR-IO-08`).
9. Tester fichiers vides, BOM, lignes malformées, chemins relatifs/absolus, encodage non détectable et gros fichiers sans imposer un comportement non spécifié.

### T3 — `kadi.io.excel`

1. Lire les fichiers `.xlsx` avec le moteur et les erreurs convenus.
2. Supporter `.xls` uniquement avec l’extra `xls` installé (`FR-IO-10`).
3. Lister les feuilles (`FR-IO-11`).
4. Lire une feuille par nom ou index (`FR-IO-12`).
5. Détecter automatiquement la ligne d’en-tête indépendamment pour chaque feuille (`FR-IO-13`).
6. Reporter les valeurs de cellules fusionnées uniquement dans les colonnes explicitement désignées (`FR-IO-14`).
7. Écrire un `DataFrame` dans une feuille nommée (`FR-IO-15`).
8. Tester feuille absente, index hors plage, classeur vide/corrompu, extra absent et collisions d’en-têtes.

### T4 — `kadi.io.json`

1. Lire une liste d’enregistrements JSON en `DataFrame` (`FR-IO-20`).
2. Aplatir les objets imbriqués en utilisant la notation pointée documentée (`FR-IO-21`).
3. Écrire avec les orientations `records`, `index`, `columns` et `values` (`FR-IO-22`).
4. Refuser avec `ValidationError` une racine qui n’est ni liste ni objet (`FR-IO-23`).
5. Documenter la politique sur objet racine unique, listes vides, clés absentes, listes imbriquées, clés avec séparateur point et valeurs nulles.
6. Vérifier l’aller-retour uniquement là où le format choisi garantit la conservation des types ; préciser les pertes éventuelles de représentation.

### T5 — `kadi.io.netcdf`

Ce lot commence uniquement après résolution de G3.

1. Importer les dépendances NetCDF paresseusement ; l’import de `kadi.io` doit fonctionner sans extra optionnel.
2. Lire un fichier NetCDF et produire le `DataFrame` tabulaire défini par le contrat (`FR-IO-31`).
3. Sélectionner les bornes spatiales de latitude/longitude, axes croissants ou décroissants (`FR-IO-32`).
4. Sélectionner la plage temporelle (`FR-IO-33`).
5. Lever `ConfigurationError` avec le nom exact de l’extra validé lorsque le support optionnel manque (`FR-IO-30`).
6. Tester dimensions inattendues, coordonnées absentes, dates invalides, bornes inversées, fichiers corrompus et ressources fermées après lecture.

### T6 — `kadi.io.api` et fonctions génériques

1. Implémenter la lecture d’une API JSON HTTPS vers `DataFrame` (`FR-IO-40`).
2. Reconnaître les conteneurs `data`, `results`, `items`, `records` et `features` (`FR-IO-41`).
3. Refuser les réponses non JSON/malformées avec `SourceUnavailableError` et diagnostic sûr (`FR-IO-42`).
4. Transmettre le jeton exclusivement par l’en-tête `Authorization`; vérifier son absence des logs et exceptions (`FR-IO-43`, `CC-15`).
5. Utiliser le contrat de client approuvé en G1 ; ne pas recopier une logique de timeout/retry dans `io`.
6. Implémenter `write` avec sélection par extension et `ValidationError` pour une extension non reconnue (`FR-IO-50`). Ne pas ajouter d’écriture API ou NetCDF si elle n’est pas prévue par le contrat public approuvé.
7. Implémenter `info` avec format, dimensions, taille et inspection CSV sans chargement intégral en mémoire (`FR-IO-51`).
8. Implémenter `ping` sans exception pour une source inexistante/inaccessible (`FR-IO-52`). Pour les URLs, documenter la méthode réseau, le timeout et la politique d’authentification selon G1.
9. Vérifier HTTPS strict, timeout, retries bornés, absence de cookies/credentials accidentels et redaction des secrets par le transport partagé (`CC-08`, `CC-09`, `CC-10`, `CC-15`).
10. Garantir que toute action réseau est explicite et qu’aucun appel n’est effectué à l’import ou à la construction d’un objet sans demande de l’appelant.

### T7 — `kadi.processing.clean`

1. Implémenter `drop_duplicates` et son rapport de lignes supprimées (`FR-DA-01`, `FR-DA-02`).
2. Implémenter `impute` avec les stratégies `mean`, `median`, `ffill`/dernière valeur connue et suppression selon les noms définitifs du contrat (`FR-DA-03`, `FR-DA-04`).
3. Implémenter `drop_outliers` pour `iqr`, `zscore` et `mad`, en séparant lignes conservées et exclues (`FR-DA-05`, `FR-DA-06`).
4. Garantir qu’une valeur manquante n’est jamais classée comme aberrante (`FR-DA-07`). Ajouter des tests Hypothesis avec stratégies bornées et cas `NaN` documentés.
5. Implémenter `parse_dates` vers UTC et `NaT` pour les valeurs non interprétables (`FR-DA-08`).
6. Implémenter `normalize_text` et `strip_chars` (`FR-DA-09`, `FR-DA-10`).
7. Implémenter `clean` avec ordre d’opérations fixe, rapport et compteurs (`FR-DA-11`).
8. Vérifier l’absence de mutation de l’entrée pour chaque fonction.

### T8 — `kadi.processing.validate`

1. Implémenter `check_schema` (colonnes requises et types logiques) (`FR-DA-20`).
2. Implémenter `check_ranges` avec intervalles fermés et conservation du traitement des valeurs manquantes (`FR-DA-21`).
3. Implémenter `check_coordinates`, y compris la détection des coordonnées probablement inversées, en se fondant sur la zone de référence approuvée (`FR-DA-22`).
4. Implémenter `check_unique` sur clés simples et composites et signaler toutes les lignes concernées (`FR-DA-23`).
5. Implémenter `check_reference` (`FR-DA-24`).
6. Implémenter `score` avec les pondérations spécifiées : complétude 40 %, cohérence 35 %, précision 25 % ; documenter les dénominateurs et cas sans données (`FR-DA-25`).
7. Implémenter `validate` et son résultat `(ok, report)` (`FR-DA-26`).
8. Utiliser des fixtures de référence et des cas limites explicites ; ne pas faire reposer les tests uniquement sur des mocks internes.

### T9 — `kadi.processing.normalize` et `crops`

1. Implémenter `snake_case_columns` en ASCII et détecter les collisions (`FR-DA-30`).
2. Implémenter `convert_units` avec table de facteurs validée pour kg, tonne, sacs de 50/80/100 kg, quintal, gramme et livre (`FR-DA-31`, `FR-DA-32`).
3. Implémenter `convert_currency` uniquement avec un taux fourni explicitement ; aucun taux implicite ou appel réseau caché (`FR-DA-33`).
4. Construire le référentiel unique de cultures après validation de la source et de la provenance ; implémenter `to_crop_code` et le rejet des cultures inconnues (`FR-DA-34`).
5. Construire/valider le référentiel des marchés et implémenter `to_market`, avec avertissement et valeurs manquantes pour les éléments inconnus (`FR-DA-35`).
6. Implémenter `add_geometry` derrière l’extra approuvé, en conservant `None` pour les lignes incomplètes (`FR-DA-36`).
7. Tester les valeurs frontières, unités inconnues, collisions de colonnes, taux nul/absent/invalide, variantes orthographiques, coordonnées et dépendance absente.

### T10 — `kadi.processing.pipeline`

1. Définir un `Pipeline` à étapes ordonnées provenant exclusivement des opérations approuvées de `clean`, `validate` et `normalize` (`FR-DA-40`).
2. Définir son entrée : chemin local ou source HTTPS selon les contrats `io`, plus la configuration explicite du pipeline.
3. Produire un rapport comprenant les lignes en entrée/sortie, les étapes, les résultats de contrôles et la provenance (`FR-DA-41`).
4. Sérialiser la configuration en dictionnaire et reconstruire un pipeline équivalent (`FR-DA-42`). Utiliser un registre explicite d’étapes autorisées ; ne jamais utiliser `eval`, `exec` ou import dynamique non contrôlé.
5. Arrêter sur erreur par défaut ; appliquer `on_error="continue"` uniquement aux étapes déclarées comme tolérantes et consigner l’échec (`FR-DA-43`).
6. Intégrer le cache partagé selon G2 (`FR-DA-44`). Une seconde exécution avec même source et même configuration ne doit pas relire/recalculer inutilement ; toute modification effective de la source doit invalider l’entrée.
7. Définir une empreinte stable de la source fichier. Préférer une empreinte du contenu calculée de manière incrémentale plutôt qu’une simple comparaison de taille/horodatage, sous réserve de mesure et de décision sur les coûts.
8. Inclure dans la clé de cache la configuration canonique du pipeline, l’identité/empreinte de la source et les versions de schéma pertinentes.
9. Tester le premier passage, le cache hit, l’invalidation, le pipeline reconstruit, l’étape bloquante, `on_error="continue"` et les erreurs de source.

### T11 — Migration, suppression et sécurisation

1. Mettre à jour les consommateurs de `kadi.io` et `kadi.kidas` vers les nouvelles interfaces.
2. Contrôler `kadi/__init__.py`, `kadi/exceptions.py`, les tests racine et les points d’entrée publics pour éliminer les exports v1 non approuvés, sans réintroduire de shims.
3. Remplacer tous les usages de `kadi.kidas.sources` par les lecteurs de `kadi.io` ou par les adapters qui auront été approuvés.
4. Remplacer les fonctions de nettoyage, validation, normalisation et pipeline par `kadi.processing`.
5. Supprimer `kadi/kidas/` lorsque son remplacement est couvert et qu’aucun import/consommateur ne subsiste. La suppression comprend `kadi/kidas/cache.py` ; aucun lecteur `pickle` ne sera réécrit pour migrer les anciens caches.
6. Ne supprimer les fichiers de `kadi/_sources/` qu’après inventaire des références météo/marché et validation de leur remplacement par les phases 4/5. Si leur suppression complète bloque l’architecture cible, documenter ce reliquat comme dépendance différée, sans casser les modules non concernés.
7. Étendre `tests/security/test_core_security.py` (ou un contrôle dédié) afin de scanner l’ensemble des fichiers Python de production, et pas seulement les cinq modules du socle, pour détecter les usages de désérialisation dangereuse.
8. Vérifier l’absence de `pickle.load`, `pickle.loads`, `import pickle`, `from pickle`, `shelve`, `marshal` et autres mécanismes d’exécution/désérialisation non autorisés dans le code de production. Les mentions explicatives dans la documentation ne constituent pas des usages.
9. Ne jamais ouvrir ni convertir un ancien cache utilisateur ; ne pas supprimer de fichier cache sur le système d’un utilisateur.
10. Remplacer les tests `tests/test_kidas/` par les nouvelles suites `tests/unit/io/`, `tests/unit/processing/` et, selon les besoins, `tests/property/`, `tests/security/` et `tests/integrations/io_processing/` une fois les remplaçants prêts. Ne pas conserver des tests qui importent un package supprimé.

### T12 — Intégration et validation des cas d’utilisation

1. Exécuter `UC-1` avec un fichier CSV/Excel de référence : lecture, nettoyage, normalisation, validation, conversion des unités et export.
2. Exécuter `UC-7` avec pipeline sérialisé/reconstruit, cache hit et invalidation après modification de la source.
3. Exécuter `UC-10` : `info`, `ping`, validation des schémas/coordonnées/unicité et production du rapport de qualité.
4. Comparer les sorties aux oracles v1.2.2 ou aux oracles indépendants gelés ; expliquer chaque écart et obtenir une approbation avant de l’accepter.
5. Mettre à jour les tests d’intégration et la matrice des exigences sans modifier les données de référence elles-mêmes.

## 9. Matrice exigences / tests / couverture

Tous les tests qui vérifient une exigence doivent porter le marqueur `@pytest.mark.requirement("<ID>")` correspondant. Une exigence n’est considérée couverte que si le test vérifie son comportement, pas simplement une partie de son invariant.

| Domaine | Exigences principales | Tests attendus |
|---|---|---|
| CSV | `FR-IO-01` à `FR-IO-08` | `tests/unit/io/test_csv.py` — encodages, séparateurs, décimales, lignes, erreurs et aller-retour |
| Excel | `FR-IO-10` à `FR-IO-15` | `tests/unit/io/test_excel.py` — feuilles, en-têtes, cellules fusionnées, extras et écriture |
| JSON | `FR-IO-20` à `FR-IO-23` | `tests/unit/io/test_json.py` — racines, aplatissement, orientations et valeurs limites |
| NetCDF | `FR-IO-30` à `FR-IO-33` | `tests/unit/io/test_netcdf.py` — extra absent, axes croissants/décroissants, plages spatiales/temporelles |
| API | `FR-IO-40` à `FR-IO-43`, `CC-08` à `CC-10`, `CC-15` | `tests/unit/io/test_api.py` — transport simulé, HTTPS, retries, JSON malformé et secrets |
| Fonctions génériques | `FR-IO-50` à `FR-IO-52`, `CC-14` | `tests/unit/io/test_dispatch.py` — détection d’extension, métadonnées, mémoire CSV, ping et idempotence |
| Nettoyage | `FR-DA-01` à `FR-DA-11` | `tests/unit/processing/test_clean.py` + `tests/property/processing/test_clean_properties.py` (propriétés du nettoyage et des transformations) |
| Validation | `FR-DA-20` à `FR-DA-26` | `tests/unit/processing/test_validate.py` — schémas, plages, coordonnées, références et score |
| Normalisation | `FR-DA-30` à `FR-DA-36` | `tests/unit/processing/test_normalize.py` et `tests/unit/processing/test_crops.py` — unités, devises, cultures, marchés et géométrie |
| Pipeline | `FR-DA-40` à `FR-DA-44`, `FR-IO-43`, `FR-IO-50` à `FR-IO-52`, `CC-08` à `CC-10`, `CC-14`, `FR-X-06` | `tests/unit/processing/test_pipeline.py` et tests d’intégration UC-7 |
| Cas d’utilisation | `UC-1`, `UC-7`, `UC-10` | `tests/integrations/io_processing/test_uc1_price_survey.py`, `tests/integrations/io_processing/test_uc7_pipeline_cache.py` et `tests/integrations/io_processing/test_uc10_file_quality.py` |

Les tests de propriété doivent notamment couvrir `FR-DA-07` (les valeurs manquantes ne deviennent pas des outliers), les invariants de conversion exacte, les propriétés de normalisation et la stabilité de la sérialisation de configuration. Les stratégies Hypothesis doivent être bornées, déterministes dans la CI et exclure explicitement les valeurs hors domaine lorsque le contrat l’exige.

### Couverture attendue

- `kadi.io` : au moins 90 % de couverture lignes et branches.
- `kadi.processing` : au moins 90 % de couverture lignes et branches.
- Couverture globale du projet : au moins 85 %.
- Les seuils ne doivent pas être obtenus en excluant artificiellement les branches d’erreur ou les fonctionnalités optionnelles prévues.

## 10. Règles de qualité et de sécurité

- `ruff check` : aucune nouvelle erreur dans les modules migrés.
- `ruff format --check` : tous les fichiers migrés formatés.
- `mypy` strict : modules `kadi.io` et `kadi.processing` intégrés au périmètre strict ; aucun `ignore_errors = true` transitoire pour ces modules après validation.
- `import-linter` : aucune violation des couches approuvées.
- `pytest` : tests ciblés, tests d’intégration pertinents et suite complète réussis.
- Docstrings de l’API publique : 100 %.
- Complexité cyclomatique : au plus 10 par fonction, conformément aux règles du projet.
- Aucune entrée-sortie à l’import, aucune requête réseau implicite, aucun secret dans les logs/erreurs.
- Aucun `pickle` ou mécanisme de désérialisation/exécution non sûr dans les modules de production.
- Aucune mutation des `DataFrame` d’entrée par les fonctions `processing`.
- Aucune dépendance d’exécution ajoutée sans nécessité démontrée et approbation ; les extras optionnels restent isolés.
- Aucun test unitaire n’utilise Internet, un vrai délai d’attente ou une API active.

## 11. Commandes de vérification

Depuis la racine du dépôt, avec l’environnement `.kadi_venv` configuré :

### Dépendances et qualité statique

```bash
uv lock --check
.kadi_venv/bin/ruff check kadi/io kadi/processing tests/unit/io tests/unit/processing tests/property tests/security tests/integrations
.kadi_venv/bin/ruff format --check kadi/io kadi/processing tests/unit/io tests/unit/processing tests/property tests/security tests/integrations
.kadi_venv/bin/mypy kadi/io kadi/processing
.kadi_venv/bin/lint-imports
```

Adapter les chemins des outils si le dépôt expose des scripts équivalents, sans basculer vers un environnement `.venv` différent de `.kadi_venv`.

### Tests ciblés

```bash
.kadi_venv/bin/python -m pytest tests/unit/io tests/unit/processing -q
.kadi_venv/bin/python -m pytest tests/property -q
.kadi_venv/bin/python -m pytest tests/integrations -m "not network" -q
```

Le nom exact du marqueur d’intégration réseau sera vérifié dans `pytest.ini`/`pyproject.toml`. Les tests qui nécessitent réellement un accès réseau restent dans le job d’intégration prévu à cet effet.

### Couverture

```bash
.kadi_venv/bin/python -m pytest tests/unit/io tests/unit/processing \
  --cov=kadi.io --cov=kadi.processing --cov-branch \
  --cov-report=term-missing --cov-report=xml
```

### Suite générale et documentation

```bash
.kadi_venv/bin/python -m pytest -m "not integration" -q
.kadi_venv/bin/python -m pytest --doctest-modules kadi/io kadi/processing -q
```

Lancer séparément les tests d’intégration réseau dans le job CI configuré. Vérifier enfin le scan de désérialisation sur tout `kadi/`, le contrôle des imports optionnels et la matrice Python 3.12, 3.13 et 3.14.

## 12. Registre de migration et CI

Au démarrage de T0 :

1. Passer `kadi.io` de `not_started` à `in_progress` dans `module-migration-registry.json`.
2. Ajouter `kadi.processing` comme nouveau module, avec ses chemins, ses dépendances approuvées, ses tests et son statut `in_progress`.
3. Conserver `kadi.kidas` comme module historique à remplacer tant que sa suppression n’est pas effective ; ne pas le marquer `integrated`.
4. Mettre à jour `module-migration-status.md` dans la même PR que les promotions pertinentes.
5. Déplacer les modules migrés du bloc mypy transitoire (`ignore_errors = true`) vers le périmètre strict suivant la procédure du registre.
6. Ajuster `tests/test_ci_quality_scope.py` et la CI afin que les nouveaux tests et modules soient inclus dans les contrôles ciblés.
7. Promouvoir `kadi.io` et `kadi.processing` en `quality_validated` uniquement après Ruff, formatage, mypy strict, import-linter, tests et revue réussis. La promotion en `integrated` intervient après UC-1/UC-7/UC-10 et validation globale.

## 13. Critères d'acceptation et de sortie de la Phase 3

La Phase 3 ne peut être déclarée terminée sans réserve que lorsque tous les critères applicables sont satisfaits. État vérifié sur `refactor/v2.0.0` au SHA de code `96bd8a59986be19e837e108417e9b229904e1d4a` (PR #329 à #347) et acté en clôture documentaire par la PR #348 (SHA `44c89e5b06dff0e71678a607f2e3b2e663f8138b`) :

- [x] Les décisions de conception G1 à G5 nécessaires aux lots livrés sont documentées et acceptées (`ADR-0007` G1, `ADR-0008` G2, `ADR-0009` G3, contrats de données G5 ; réserve explicite : `G4`/`DE-3` reste ouvert pour `kadi.processing.crops` et les tables officielles).
- [x] Les signatures publiques et contrats de données de `kadi.io` et `kadi.processing` sont documentés (`docs/specifications/contracts/io-contracts.md`, `processing-contracts.md`, `dataframe-contracts.md`, PR #330 et #332).
- [x] `kadi.io` n'importe aucun module interne `kadi.*` (hormis `kadi.errors` conformément à `ADR-0002` et aux 5 contrats `import-linter` vérifiés) et respecte les contrats de lecture/écriture/inspection.
- [x] Les fonctionnalités CSV, Excel, JSON, NetCDF et API prévues sont testées, y compris les erreurs et dépendances optionnelles (`xls`, `geospatial`).
- [x] `write`, `info` et `ping` respectent leurs contrats et `CC-14` est vérifié sur les opérations de fichier concernées (dont la normalisation `OSError` de `_resolve_info_target` sur Python 3.12/3.13 livrée en PR #347).
- [ ] Les opérations `clean`, `validate`, `normalize`, le référentiel de cultures et `Pipeline` couvrent les exigences `FR-DA-*` applicables. *(Partiel sous réserves ouvertes : `clean`, `validate`, `normalize` générique et `Pipeline` sont livrés et vérifiés en CI bloquante ; `kadi.processing.crops` et les référentiels officiels restent différés par `G4`/`DE-3` (`FR-DA-31`, `FR-DA-34`) et `QU-5` (`FR-DA-35`), et `FR-DA-30` reste au statut `à clarifier` (`SPEC-006`).)*
- [x] Les fonctions de traitement ne mutent pas les entrées (`CC-13` vérifié en tests unitaires, propriétés Hypothesis et intégration hors ligne).
- [x] Le cache de pipeline réutilise le socle `kadi.cache` selon l'architecture acceptée (`ADR-0008`, `PipelineCachePort` + `CacheStorePipelineAdapter`, zéro `pickle`) ; les invalidations de source et TTL sont testées.
- [x] UC-1 réussit de bout en bout (`tests/integration/io_processing/v2/test_uc1_price_survey.py`, `test_uc1_uc10_e2e.py`, `tests/integration/processing/test_normalize_uc1.py` ; avec mappings explicites de fixtures tant que `G4`/`DE-3` et `QU-5` restent ouverts).
- [x] UC-7 réussit, y compris reconstruction du pipeline (`to_dict`/`from_dict`), cache hit, invalidation et protection des secrets (`CC-15`).
- [x] UC-10 réussit, y compris `info` (streaming CSV sans `pandas.read_csv`), `ping`, score qualité 40/35/25 et rapport de qualité.
- [x] Chaque exigence de `io` et `processing` dispose d'au moins un test réellement probant portant le marqueur correspondant (59/59 exigences couvertes par des tests avec assertions vérifiées par AST dans `docs/audit/phase-3/requirements-tests-coverage-report.md` : 53 vérifiées en CI bloquante, 5 partielles sous portes ouvertes `D6`/`G4`/`DE-3`/`QU-5`, 1 `à clarifier` `FR-DA-30`).
- [x] Les écarts aux oracles/références sont examinés et documentés (`docs/audit/phase-3/t12-use-case-validation-report.md`, 8/8 invariants exacts sur l'oracle gelé UC-1, 3 écarts contractuels `ADR-0004` documentés) ; les fichiers gelés `tests/reference/` n'ont pas été altérés.
- [x] Couverture lignes et branches >= 90 % pour `kadi.io` et `kadi.processing` ; couverture globale >= 85 % (mesuré sur `96bd8a59986be19e837e108417e9b229904e1d4a` sans `xlrd` : `kadi.io` `90,40 %` combiné / `90,82 %` lignes, `kadi.processing` `96,42 %` combiné / `97,26 %` lignes, global `87,23 %` combiné / `88,10 %` lignes).
- [x] Ruff, formatage, mypy strict (`kadi/io`, `kadi/processing`), import-linter (5/5 contrats), complexité cyclomatique `C901 <= 10` (0 violation), docstrings publiques (100 %), doctests (36/36), tests ciblés et suite générale (`1130 passed, 1 skipped, 4 deselected`) passent sur `96bd8a5`.
- [x] Les tests passent sur Python 3.12, 3.13 et 3.14 dans la CI ; le job bloquant `offline-integration` (`24 passed`) et `Excel optional extra` réussissent (le job réseau réel `tests/integrations/test_weather_integration.py` reste séparé et non bloquant `continue-on-error: true`).
- [x] Tous les consommateurs de `kadi.kidas` ont été migrés ; `kadi/kidas/` et `tests/test_kidas/` sont supprimés sans shim v1.x (PR #343, `3f9718c`).
- [x] Aucun mécanisme de désérialisation `pickle` ne subsiste dans le code de production ; le scan AST (`tests/security/test_deserialization_security.py`, 117 tests sur 167 tests `tests/security`) porte sur l'ensemble de `kadi/`.
- [x] Les fichiers `kadi/_sources/`, `kadi/_legacy/` et `kadi/exceptions.py` sont explicitement documentés comme dépendances différées des Phases 4 et 5 (T11, PR #343/#344), sans supprimer les composants encore utilisés par `weather` et `market`.
- [x] Le registre (`docs/audit/quality/module-migration-registry.json`) et le rapport de migration (`docs/audit/quality/module-migration-status.md`) reflètent les statuts réels (`kadi.core` et `kadi.io` : `quality_validated` ; `kadi.processing` maintenu à `in_progress` tant que `G4`/`DE-3` reste ouvert, conformément à la décision Option A du mainteneur ; `kadi/kidas` consigné dans `retired_paths`).
- [x] La revue du mainteneur et la revue CI de la PR de clôture documentaire sont terminées et validées (PR #348 fusionnée dans `refactor/v2.0.0` au SHA `44c89e5b06dff0e71678a607f2e3b2e663f8138b` ; aucune porte de qualité bloquante n'a été ignorée sur les PR #329 à #348).

## 14. Gestion des écarts et demandes de changement

Une demande de changement (DC) est obligatoire lorsqu’un constat impose de :

- modifier une exigence ou un contrat accepté ;
- changer la matrice des dépendances entre modules ;
- ajouter, supprimer ou renommer un extra ou une dépendance d’exécution ;
- changer le schéma d’un résultat public, les unités ou les conventions de données ;
- modifier les références gelées ou accepter un écart à un oracle ;
- modifier les seuils de qualité ou désactiver une porte CI ;
- ajouter une fonctionnalité non prévue dans `FR-IO-*`, `FR-DA-*` ou les cas d’utilisation concernés.

Chaque DC doit comporter : contexte, problème, options, conséquences, risques, solution proposée, exigences touchées, fichiers/tests concernés et approbation. Une contradiction ne doit pas être résolue par un changement de code isolé.

Si un test révèle un défaut par rapport à un contrat accepté, corriger le défaut de façon ciblée. Ne pas modifier le contrat pour faire passer le test sans approbation.

## 15. Livrables attendus

1. `kadi/io/` conforme aux contrats de la Phase 3.
2. `kadi/processing/` conforme aux contrats de la Phase 3.
3. Contrats de données et signatures publiques documentés.
4. Suites `tests/unit/io/`, `tests/unit/processing/`, tests de propriétés et de sécurité organisés par module, et tests d’intégration `tests/integrations/io_processing/` couvrant UC-1, UC-7 et UC-10.
5. Matrice exigences/tests actualisée et registre de migration synchronisé.
6. Remplacement et suppression contrôlée de `kadi.kidas` et des chemins sources associés.
7. Contrôle de sécurité étendu à l’ensemble du code de production, sans désérialisation pickle.
8. Rapport de couverture, résultats statiques et résultats CI.
9. Rapport de clôture rempli dans la section suivante.

Les exemples et notebooks ne font pas partie des livrables de cette phase ; ils seront reconstruits pendant la Phase 6.

## 16. Rapport de clôture - complété après exécution (PR #348, `44c89e5`)

**Statut :** Clôturé sous réserves explicites (PR #348 fusionnée dans `refactor/v2.0.0` au SHA `44c89e5b06dff0e71678a607f2e3b2e663f8138b` ; réserves ouvertes maintenues : `G4`/`DE-3`, `QU-5`, `D6`, `SPEC-006`).

| Élément | Résultat / preuve |
|---|---|
| SHA de départ de `refactor/v2.0.0` | `dc302a3205ca3ec7ad870a8b695881bd43b1c01c` (`dc302a3`, clôture Phase 2, PR #328) |
| SHA de clôture Phase 3 (`refactor/v2.0.0`) | Code et tests vérifiés : `96bd8a59986be19e837e108417e9b229904e1d4a` (`96bd8a5`, fusion PR #347) ; clôture documentaire : `44c89e5b06dff0e71678a607f2e3b2e663f8138b` (`44c89e5`, fusion PR #348) |
| PR de la Phase 3 (20 PR fusionnées dans `refactor/v2.0.0`) | `#329` (`40e18f5`, T0 audit initial), `#330` (`34017a0`) et `#332` (`313d992`, T1 contrats & ADR-0007 à ADR-0009), `#331` (`863a9a3`, T2 CSV), `#333` (`a30d761`, T3 Excel), `#334` (`6722af2`, T4 JSON), `#335` (`061cfc3`, T5 NetCDF), `#336` (`44e9fb3`) et `#337` (`ce5ae50`, T6 API & dispatch), `#338` (`983974d`, T7 clean), `#339` (`98d94f8`, T8 validate), `#340` (`f30bbcd`, T9 normalize), `#341` (`d2e3005`, T10 pipeline & adaptateur cache), `#342` (`ab6637f`, synchro plans T0-T10), `#343` (`3f9718c`) et `#344` (`1ce1e95`, T11 retrait `kadi.kidas` & scan AST global), `#345` (`6279dce`, T12 validation UC-1/UC-7/UC-10 & CI `offline-integration`), `#346` (`f2cb351`, audit 09 matrice/couverture), `#347` (`96bd8a5`, normalisation `OSError` `_resolve_info_target` & +3 tests `info()` portant `kadi.io` >= `90,00 %`), `#348` (`44c89e5`, clôture documentaire Phase 3 et actualisation couverture sur `96bd8a5`) |
| Décisions G1 à G5 | `G1` (`ADR-0007` Accepted : découplage `kadi.io` / `kadi._http` par Protocols `HttpRequester` / `HttpResponseLike`) ; `G2` (`ADR-0008` Accepted : `PipelineCachePort` + `CacheStorePipelineAdapter` Arrow IPC / JSON `orient="table"`, zéro `pickle`) ; `G3` (`ADR-0009` Accepted : imports paresseux `xls`/`geospatial`/NetCDF, renommage `geo` différé à `D6`) ; `G4` (`DE-3` Open : `kadi.processing.crops` et table officielle des contenants différés, `mapping` explicite requis) ; `G5` (contrats `io-contracts.md`, `processing-contracts.md`, `dataframe-contracts.md` approuvés en T1, PR #330/#332) |
| `kadi.io` - CSV / Excel / JSON / NetCDF / API | Livrés et validés : `kadi/io/csv.py`, `excel.py`, `json.py`, `netcdf.py`, `api.py` (28/29 exigences `FR-IO-*` vérifiées en CI bloquante ; `FR-IO-30` partielle sous porte `D6` / `UC-9`) |
| `write`, `info`, `ping` | Livrés dans `kadi/io/__init__.py` (`FR-IO-50` à `FR-IO-52`, `CC-14`, streaming CSV sans `pandas.read_csv`, normalisation `OSError` Python 3.12/3.13/3.14 vérifiée en PR #347) |
| `kadi.processing` - clean / validate / normalize / crops / pipeline | Livrés et validés : `kadi/processing/clean.py`, `validate.py`, `normalize.py`, `pipeline.py` + `CacheStorePipelineAdapter` (25/30 `FR-DA-*` vérifiées en CI bloquante, 4 partielles sous portes ouvertes `G4`/`DE-3`/`QU-5`/`D6`, 1 `à clarifier` `FR-DA-30` ; `crops.py` explicitement différé tant que `G4`/`DE-3` reste ouvert) |
| Tests unitaires, de propriétés et doctests | Suite hors ligne complète sur `96bd8a5` : `1130 passed, 1 skipped, 4 deselected` (`tests/unit/io`, `tests/unit/processing`, `tests/property/io`, `tests/property/processing`, socle et suites existantes) ; doctests `kadi/io` + `kadi/processing` : `36 passed` (`14` io, `22` processing) |
| UC-1 | Validé en CI bloquante (`tests/integration/io_processing/v2/test_uc1_price_survey.py`, `test_uc1_uc10_e2e.py`, `tests/integration/processing/test_normalize_uc1.py` : CSV/Excel multi-feuilles A1/A2, validation négative A3, erreurs `UC-E1-a..e`, non-mutation `CC-13`, mappings explicites de fixtures) |
| UC-7 | Validé en CI bloquante (`tests/integration/io_processing/v2/test_uc7_pipeline_cache.py`, `test_uc7_pipeline_cache.py` : round-trip `to_dict`/`from_dict`, schéma `"2.0.0"`, cache froid/chaud, invalidation SHA-256, TTL, isolation feuilles Excel, HTTPS simulé via réel `HttpClient`, zéro fuite `CC-15`, récupération cache corrompu sans `pickle`) |
| UC-10 | Validé en CI bloquante (`tests/integration/io_processing/v2/test_uc10_file_quality.py`, `test_uc1_uc10_e2e.py`, `tests/integration/processing/test_validate_uc10.py` : `info` streaming CSV, `ping` et court-circuit `A1`, score pondéré 40/35/25, anomalies coordonnées A2/doublons, DataFrame vide, passage `Pipeline`) |
| Comparaison aux références/oracles | 8/8 invariants exacts sur l'oracle gelé `UC-1` (`price_survey_dirty.csv` vs `price_survey_invariants_oracle.json` : `12435` brutes, `5` doublons, `368` outliers IQR `c_maize`, `12062` nettoyées, `0` null `c_maize`, `4` doublons clé) ; 3 écarts contractuels `ADR-0004` documentés (`docs/audit/phase-3/t12-use-case-validation-report.md`) ; `tests/reference/` strictement intact |
| Ruff / format / mypy strict / import-linter / complexité / docstrings | Vérifiés sur `96bd8a5` : `ruff check` `0` erreur, `ruff format --check` conforme, `C901 <= 10` `0` violation sur `kadi/io` et `kadi/processing`, `mypy` strict (`11` fichiers) `0` erreur, `lint-imports` `5/5` contrats (`43` fichiers, `85` dépendances), docstrings API publique `100 %`, `uv lock --check` valide (`93` paquets) |
| Couverture `kadi.io` et `kadi.processing` | Mesurée sur `96bd8a5` sans `xlrd` (`pytest -m "not integration" --cov=kadi --cov-branch`) : `kadi.io` **`90,40 %`** combiné (`90,82 %` lignes ; 1 841 stmts / 169 miss, 774 branches / 58 partielles, seuil >= `90,00 %` atteint) ; `kadi.processing` **`96,42 %`** combiné (`97,26 %` lignes ; 1 897 stmts / 52 miss, 816 branches / 43 partielles, seuil >= `90,00 %` atteint) ; `kadi.core` `91,96 %` combiné (`92,46 %` lignes) |
| Couverture globale | Mesurée sur `96bd8a5` : **`87,23 %`** combiné (`88,10 %` lignes ; 7 581 stmts / 902 miss, 2 650 branches / 287 partielles sur 43 fichiers, seuil >= `85,00 %` atteint) |
| Scan global de désérialisation et sécurité | `tests/security` : `167 passed` (dont `117` tests AST globaux `tests/security/test_deserialization_security.py` confirmant `0` usage de `pickle`, `shelve`, `marshal` ou désérialiseur non sûr dans tout `kadi/`) ; `kadi/kidas/` et `tests/test_kidas/` supprimés (PR #343) ; CI `Secrets Scan` (`Gitleaks`) vert |
| Matrice Python et CI | CI bloquante verte sur PR #345, #346 et #347 (`96bd8a5`) : matrices Python 3.12, 3.13 et 3.14 (`1130 passed, 1 skipped, 4 deselected`), job bloquant `offline-integration` (`24 passed` sous `tests/integration/io_processing/` et `tests/integration/processing/`, sans `continue-on-error`), `Excel optional extra` (`xlrd<2.0`), `Quality` (7/7 jobs) et `Secrets Scan`. Job réseau réel (`tests/integrations/test_weather_integration.py`) conservé séparément et non bloquant (`continue-on-error: true`, sujet CHIRPS suivi en Phase 4 / `D6`) |
| Statut final du registre de migration | `docs/audit/quality/module-migration-registry.json` et `module-migration-status.md` : `kadi.core` = `quality_validated`, `kadi.io` = `quality_validated`, `kadi.processing` maintenu à `in_progress` tant que `G4`/`DE-3` reste ouvert (décision Option A du mainteneur), `kadi/kidas` retiré (`retired_paths`) |
| Réserves restantes et portes ouvertes | `G4`/`DE-3` (référentiel officiel `kadi.processing.crops` et poids de contenants, `FR-DA-31`/`FR-DA-34`) ; `QU-5` (gouvernance table marchés, `FR-DA-35`) ; `D6` (CHIRPS et renommage éventuel `geospatial` -> `geo`, porte avant Phase 4 `kadi.weather`) ; `D7` (porte avant Phase 5 `kadi.market`) ; `SPEC-006` (`CC-01`, `CC-02`, `FR-DA-30` `à clarifier`) ; `kadi/_legacy/`, `kadi/_sources/`, `kadi/exceptions.py` préservés pour Phases 4/5 ; `examples/kidas/` différé en Phase 6 ; `tests/reference/` gelé et intact ; `mutmut` non activé en Phase 3 ; traçabilité complète détaillée dans `docs/audit/phase-3/requirements-tests-coverage-report.md` et `docs/audit/specifications/traceability-matrix.csv` |
| Approbation du mainteneur | Approuvé et fusionné dans `refactor/v2.0.0` (PR #329 à #348 ; clôture actée sous réserves explicites par la PR #348 au SHA `44c89e5b06dff0e71678a607f2e3b2e663f8138b`) |

**La Phase 3 est clôturée sous les réserves explicites listées ci-dessus (PR #348, SHA `44c89e5`). Clôturer une phase sous réserves ne clôt aucune de ses réserves : `G4`/`DE-3`, `QU-5`, `D6` et `SPEC-006` devront être rappelées lors des prochaines phases, audits et revues de PR, et aucune ne sera considérée comme clôturée sans décision documentée et preuves suffisantes.**

---

## 17. Première séquence opérationnelle

Après approbation de ce plan :

1. Créer une branche de travail dédiée depuis la dernière tête de `refactor/v2.0.0` (nom proposé : `feat/phase-3-io-processing`).
2. Exécuter T0 sans suppression ni réécriture ; produire l’inventaire des imports et consommateurs.
3. Traiter G1 à G5 et rédiger les contrats/signatures de T1.
4. Commencer par `kadi.io.csv`, puis progresser par format ; ne démarrer `kadi.processing` qu’une fois les interfaces `io` utilisées par le pipeline stabilisées.
5. Conserver chaque lot dans une PR de portée limitée, avec exigences, tests, résultat CI et rapport de revue.

**Aucune suppression de `kadi.kidas`, aucun changement de `kadi._sources` et aucune réécriture de notebooks ne doivent être engagés avant que l’inventaire et les remplacements correspondants soient validés.**
