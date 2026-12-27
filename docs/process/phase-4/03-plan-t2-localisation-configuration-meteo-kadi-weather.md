# T2 - Localisation et configuration météo

| Champ | Valeur |
|---|---|
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| Phase | 4 - Agroclimatologie et météo |
| Lot | T2 - Localisation et configuration météo |
| Module principal | `kadi.weather` |
| Environnement | `.kadi_venv` |
| Prérequis | T0 et T1 fusionnés ; décisions T1 applicables formellement ouvertes, approuvées et intégrées aux documents normatifs |
| Statut | Étape 0 fusionnée (PR #354 `e201b04`) ; Étapes 1 à 7 implémentées et vérifiées localement sur `feat/phase4-t2-location-config` (en attente de CI et revue PR) |
| Références principales | `docs/process/phase-4/00-phase-4-kadi-weather-plan.md`, `docs/specifications/contracts/weather-contracts.md`, `docs/specifications/EXIGENCE.md`, `docs/audit/specifications/decision-register.md`, `ADR-0010` |

## 1. Objectif

Livrer le socle de localisation et de configuration nécessaire à `kadi.weather` v2.0.0 :

1. représenter une localité béninoise par un objet `Location` validé, immuable et strictement typé ;
2. valider les coordonnées WGS84 contre la frontière administrative nationale ADM0 du Bénin, sans dépendance géospatiale et sans lecture de fichier à l'exécution ;
3. déterminer de manière statique et déterministe la zone agroclimatique et le régime pluviométrique à partir de la latitude ;
4. supprimer la dépendance de la localisation et de la configuration météo à `kadi._legacy.config` ;
5. permettre à `Weather` de recevoir explicitement ses paramètres et ses dépendances, sans initialiser de cache, lire un fichier ou contacter un fournisseur lors de sa construction ;
6. établir les tests qui prouvent l'absence d'effets de bord et l'indépendance de la configuration par rapport aux futurs appels réseau.

T2 ne doit pas implémenter les algorithmes agroclimatiques, les fournisseurs réseau complets ni la construction des séries météo. Il prépare leurs contrats d'injection et leur configuration.

## 2. Décisions et portes d'entrée obligatoires

### 2.1 Décisions T1 applicables à T2

| Décision | Orientation approuvée par le mainteneur | Application attendue dans T2 |
|---|---|---|
| `DE-1-A` | Polygone ADM0 complet non simplifié UN SALB / HDX `cod-ab-ben`, CRS84, licence `CC BY 3.0 IGO`, prédicat `covers` en Python pur, sans tampon et sans `shapely` | Générer les constantes Python internes et les utiliser pour valider les localités |
| `DE-2A-2` | Trois zones `south`, `centre`, `north` ; le régime de `centre` est `transitional` | Implémenter la classification statique selon les intervalles de latitude définis dans le contrat |
| `D6-C` / `ADR-0010` | Open-Meteo par défaut ; CHIRPS v3.0 explicite et optionnel derrière l'extra `geo` ; SoilGrids séparé de `geo` | Respecter ces choix dans les valeurs par défaut et les points d'injection ; ne pas implémenter les clients réseau dans T2 |
| `QU-4-B` | Simulation dans `kadi.weather.simulation`, sans argument `simulated` sur `Weather(...)` | Ne pas introduire de mode simulé dans la configuration ou le constructeur de production |

### 2.2 Demandes de changement à formaliser avant le code

Les orientations T1 ne remplacent pas le cycle formel des demandes de changement. Le démarrage de l'implémentation T2 est conditionné par les étapes suivantes :

- [x] Ouvrir formellement `DC-WE-01` (`docs/changes/CR-0001-dc-we-01-benin-adm0-study-area.md`) pour remplacer la règle provisoire de zone d'étude par le polygone ADM0 retenu.
- [x] Faire approuver `DC-WE-01` par le mainteneur et consigner la preuve (`2026-12-27`, `CR-0001` §7 et `docs/changes/README.md`).
- [x] Appliquer `DC-WE-01` dans `EXIGENCE.md`, `USE-CASE.md` et la matrice de traçabilité (`traceability-matrix.csv`).
- [x] Ouvrir formellement `DC-WE-02` (`docs/changes/CR-0002-dc-we-02-agroclimatic-zoning-transitional.md`) pour la classification agroclimatique, notamment le régime `transitional` de `centre`.
- [x] Faire approuver `DC-WE-02` par le mainteneur et consigner la preuve (`2026-12-27`, `CR-0002` §7 et `docs/changes/README.md`).
- [x] Appliquer `DC-WE-02` dans les documents normatifs et la matrice de traçabilité (`traceability-matrix.csv`).
- [x] Vérifier que les versions révisées des documents sont cohérentes avec `weather-contracts.md` et le registre des décisions (`decision-register.md`).

**Règle de blocage :** aucun changement fonctionnel de T2 ne commence tant que `DC-WE-01` et `DC-WE-02` ne sont pas formellement ouvertes, approuvées et appliquées. L'approbation du mainteneur en T1 est une orientation de décision, pas une preuve de validation externe.

### 2.3 Consultations externes toujours en suivi

- Avis du géomaticien sur la source et l'usage du polygone : suivi optionnel, non réalisé en direct à la date de T1.
- Avis de l'agronome / climatologue sur la classification : suivi requis avant les lots scientifiques concernés, notamment T5 et T7.

T2 ne doit pas déclarer ces consultations réalisées ni transformer une approbation du mainteneur en validation scientifique externe.

## 3. Périmètre

### 3.1 Inclus

- `Location` dans `kadi.weather.location`.
- Validation des types et des plages de coordonnées.
- Validation de l'appartenance au territoire national béninois avec le polygone ADM0 retenu.
- Génération et attribution de provenance du module interne `kadi/weather/_benin_boundary.py`.
- Calcul déterministe de `zone` et `regime`.
- Configuration explicite et immuable via `kadi.config.Settings` lorsque des paramètres globaux sont nécessaires.
- Suppression de l'utilisation de `kadi._legacy.config` dans les composants météo touchés par T2.
- Préparation de l'injection des fournisseurs, du cache, du client HTTP et de l'horloge dans `Weather`.
- Tests unitaires, de propriétés et de sécurité liés aux coordonnées, à l'immuabilité et à l'absence d'I/O.

### 3.2 Hors périmètre

- Implémentation des appels HTTP Open-Meteo, CHIRPS et SoilGrids : T3 ou lot ultérieur défini par le plan de Phase 4.
- Migration fonctionnelle des fournisseurs et traitement des réponses météo : T3.
- Construction, fusion, validation et provenance des séries journalières : T3.
- Algorithmes de début et de fin de saison, GDD, hydrologie, SPI, Markov, Hurst et probabilité de pluie : lots scientifiques ultérieurs.
- Migration finale des dépendances dans `pyproject.toml` et `uv.lock` au titre de `ADR-0010` : lot post-T1 prévu dans le plan de Phase 4, à coordonner avec le lot fournisseur concerné ; T2 ne doit pas anticiper cette migration sans DC dédiée.
- `kadi.processing.check_coordinates` : alignement ultérieur explicitement prévu, pas une extension implicite de T2.
- Tables de cultures, marchés, contenants et poids locaux : ne pas les introduire.
- Simulation : ne pas ajouter de mécanisme de simulation à `Location`, `Settings` ou `Weather`.

## 4. Contrats fonctionnels à satisfaire

### 4.1 Objet `Location`

Signature contractuelle :

```python
@dataclass(frozen=True, slots=True)
class Location:
    lat: float
    lon: float
    name: str | None = None
    zone: AgroclimaticZone = field(init=False)
    regime: RainfallRegime = field(init=False)
```

Règles :

- `lat` et `lon` sont des degrés décimaux WGS84.
- Refuser les booléens, valeurs non numériques, `NaN`, `+inf` et `-inf`.
- Refuser `lat` hors de `[-90.0, 90.0]`.
- Refuser `lon` hors de `[-180.0, 180.0]`.
- Refuser toute coordonnée située hors du polygone national ADM0 du Bénin.
- Utiliser `kadi.errors.ValidationError` avec l'argument fautif (`lat` ou `lon`) et un message indiquant la contrainte territoriale lorsque nécessaire.
- L'objet est immuable ; toute tentative de réaffectation d'un champ doit lever `FrozenInstanceError`.
- `zone` et `regime` sont calculés à la construction et ne sont pas fournis par l'appelant.
- Ne pas conserver les setters, aliases ou wrappers de la v1.x, conformément à `ADR-0004`.

### 4.2 Polygone ADM0 du Bénin

Source de référence contractualisée :

- HDX OCHA COD-AB Benin (`cod-ab-ben`), fichier `ben_admin0.geojson`.
- Source cartographique : UN SALB / FAO GAUL edge-matched.
- Version et date de référence consignées dans `weather-contracts.md`.
- CRS : `urn:ogc:def:crs:OGC:1.3:CRS84`.
- Licence : `CC BY 3.0 IGO`.

Règles d'intégration :

1. Télécharger et traiter le GeoJSON uniquement pendant la génération du code, jamais à l'exécution.
2. Générer `kadi/weather/_benin_boundary.py` avec les anneaux sous forme de constantes Python immuables.
3. Conserver dans le module les métadonnées d'attribution, version, date, licence et empreinte SHA-256 de la source.
4. Stocker les points dans l'ordre `(longitude, latitude)` ; l'API `Location` reste `(lat, lon)`.
5. Implémenter un prédicat Python pur respectant la sémantique `covers`, y compris les points situés sur la frontière.
6. Utiliser un rejet rapide par enveloppe avant le test géométrique exact.
7. Ne pas appliquer de tampon géographique.
8. Ne pas importer `shapely`, `rasterio`, `pyproj` ou une autre dépendance de l'extra `geo`.
9. Ne pas lire le GeoJSON, un fichier de configuration géographique ou une ressource empaquetée pendant `Location(...)` ou `Weather(...)`.

La génération doit être reproductible : même fichier source et même version de générateur doivent produire le même contenu de constantes. Le script de génération, s'il est conservé dans le dépôt, doit être explicitement séparé du chemin d'exécution du paquet.

### 4.3 Classification agroclimatique statique

La classification est déterminée uniquement par la latitude :

| Intervalle | `zone` | `regime` |
|---|---|---|
| `lat < 7.5` | `south` | `bimodal` |
| `7.5 <= lat < 9.0` | `centre` | `transitional` |
| `lat >= 9.0` | `north` | `unimodal` |

Contraintes :

- Utiliser exactement les identifiants anglais du contrat.
- Ne pas remplacer `transitional` par `bimodal` ou `unimodal`.
- Ne pas confondre cette classification statique avec une détection de saison à partir de séries observées.
- Tester les seuils immédiatement en dessous, exactement sur et immédiatement au-dessus de `7.5` et `9.0`.
- Ne pas ajouter de classification fondée sur la longitude ou sur des données réseau.

### 4.4 Configuration météo et injection des dépendances

La configuration de T2 doit respecter les contrats existants :

- Utiliser `kadi.config.Settings` comme point d'accès à la configuration v2 lorsqu'une configuration globale est nécessaire.
- Ne pas importer `kadi._legacy.config` ni lire directement `CONFIG`.
- Permettre l'injection explicite des dépendances dans `Weather` : `settings`, `cache`, `http_client`, `history_provider`, `forecast_provider`, `soil_provider` et `clock`.
- Conserver des valeurs par défaut cohérentes avec `ADR-0010` : Open-Meteo comme source météo par défaut ; CHIRPS uniquement sur demande explicite ; SoilGrids indépendant de l'extra `geo`.
- Ne pas instancier un fournisseur réseau, ouvrir une connexion, initialiser `CacheStore` ou créer un répertoire à la construction.
- Ne pas effectuer de lecture de variables d'environnement pendant la construction ; la résolution de `Settings` peut être différée au premier appel opérationnel, conformément au contrat.
- Ne pas introduire de configuration de simulation sur `Weather(...)`.
- Ne pas dupliquer dans `kadi.weather` les paramètres HTTP déjà gouvernés par `Settings` et `kadi._http`.

T2 ne réalise pas encore les requêtes des fournisseurs. Il vérifie que les paramètres et points d'injection nécessaires sont définis, injectables et sans effet de bord. Les adaptateurs concrets et leur comportement réseau relèvent du lot fournisseur.

## 5. Architecture et fichiers concernés

### 5.1 Fichiers cibles

| Fichier | Responsabilité T2 | Remarques |
|---|---|---|
| `kadi/weather/location.py` | `Location`, types de zone/régime, validation des coordonnées et classification | Code anglais, typage strict |
| `kadi/weather/_benin_boundary.py` | Constantes géométriques compilées et métadonnées de provenance | Module interne, aucune lecture runtime |
| `kadi/weather/session.py` | Constructeur `Weather` et injection des dépendances sans I/O | Ne pas implémenter les méthodes de récupération T3 |
| `kadi/config.py` | Réutilisation de `Settings` existant | Modification seulement si une lacune contractuelle est démontrée et approuvée |
| `tests/unit/weather/test_location.py` | Tests unitaires de `Location` et classification | Réorganiser les tests historiques concernés |
| `tests/property/weather/test_location.py` | Propriétés de validation géographique et classification | Hypothesis si déjà disponible dans l'environnement de test |
| `tests/security/test_weather_initialization.py` | Surveillance des accès disque, réseau et environnement | Séparer import et construction |
| `docs/specifications/EXIGENCE.md` | Exigences normatives mises à jour via DC | Ne pas modifier avant approbation DC |
| `docs/specifications/USE-CASE.md` | Cas d'utilisation et scénarios d'erreur alignés via DC | Conserver la structure du document |
| `docs/audit/phase-4/weather-requirements-tests-matrix.csv` | Traçabilité exigences / code / tests / preuves | Mettre à jour les statuts sur preuves |

Les chemins de tests sont des cibles de travail. Vérifier l'arborescence réelle avant création et respecter les règles du dépôt. Le répertoire de tests préféré est `tests/unit/<module>/`, `tests/property/<module>/` et `tests/security/`.

### 5.2 Dépendances autorisées

- `kadi.errors` pour les exceptions v2.
- `kadi.config.Settings` pour la configuration explicite.
- `kadi._types` uniquement pour les types partagés nécessaires.
- Bibliothèque standard Python pour le prédicat géométrique pur.
- `kadi._http`, `kadi.cache` et les protocoles fournisseurs uniquement comme dépendances injectées, sans initialisation prématurée.

Interdictions :

- `kadi._legacy.config` et `kadi._legacy.cache`.
- `kadi.exceptions`.
- `kadi._utils` et les fournisseurs historiques `kadi._sources` dans le code météo migré.
- Import de `kadi.market` depuis `kadi.weather`, ou inversement.
- Dépendance de localisation à l'extra `geo`.
- Lecture de fichier ou accès réseau dans les constructeurs.

## 6. Plan d'exécution détaillé

### Étape 0 - Préparation et validation des portes

- [x] Vérifier que T0 et T1 sont présents sur la branche cible (`refactor/v2.0.0` alignée sur `origin/refactor/v2.0.0`).
- [x] Vérifier les SHA réellement fusionnés (`7aed7d1` PR #350, `38acd47` PR #351, `c75576b` PR #352, `ab50bf8` PR #353) et l'état de la branche avant de créer `docs/phase4-t2-gates-dc-we-01-02`.
- [x] Ouvrir, approuver et appliquer `DC-WE-01` (`CR-0001`, `EXIGENCE.md` SHA-256 `5ff2d59c...`, `USE-CASE.md` SHA-256 `7bb366fb...`, `traceability-matrix.csv`).
- [x] Ouvrir, approuver et appliquer `DC-WE-02` (`CR-0002`, `EXIGENCE.md`, `USE-CASE.md`, `traceability-matrix.csv`).
- [x] Vérifier la cohérence entre `weather-contracts.md`, `EXIGENCE.md`, `USE-CASE.md`, le registre des décisions (`decision-register.md`), `t1-decisions-and-contracts-review.md` et la matrice de traçabilité.
- [x] Consigner les éventuelles divergences comme blocages ou suivis sans les résoudre implicitement (compte rendu historique Phase 0 `specification-approval.md` préservé intact ; consultations externes géomaticien et agronome/climatologue maintenues `pending` ; `DC-WE-03`/`04`/`05` maintenues `not_opened`/`not_applied`).

**Point d'arrêt :** aucune modification fonctionnelle tant que toutes les cases obligatoires de cette étape ne sont pas satisfaites.

### Étape 1 - Baseline ciblée

- [x] Activer `.kadi_venv`.
- [x] Relever la version Python et les versions des dépendances pertinentes (Python `3.14.4`, archivé dans `docs/audit/phase-4/t2-location-config-validation.md`).
- [x] Exécuter les tests historiques de localisation et les tests d'initialisation météo existants (`16 passed` ; `131 passed` sur `tests/weather/`).
- [x] Archiver les résultats exacts : passed, failed, skipped, warnings et durée.
- [x] Exécuter Ruff, Ruff format check, mypy strict sur le périmètre concerné et import-linter.
- [x] Mesurer la couverture de `location.py` (`82 %`) et du chemin de construction `Weather` (`session.py` `61 %`).
- [x] Ne pas présenter la baseline documentaire de T0 comme une exécution de T2.

**Sortie :** rapport de baseline T2 reproductible (`docs/audit/phase-4/t2-location-config-validation.md`).

### Étape 2 - Source géographique et génération des constantes

- [x] Récupérer la version exacte du GeoJSON retenu dans `DE-1-A` (`ben_admin0.geojson`, SHA-256 `8c7e47764931a170e10803566e68ccf371a25926a01801f361201533bec3c566`).
- [x] Vérifier la provenance, les métadonnées, la licence (`CC BY 3.0 IGO`), le CRS (`CRS84`), la géométrie (`8 864` sommets, valide) et l'empreinte de la source.
- [x] Vérifier l'ordre des axes et la validité topologique avant génération.
- [x] Définir ou utiliser un générateur déterministe du module Python (`scripts/generate_benin_boundary.py`).
- [x] Générer `_benin_boundary.py` avec anneaux immuables et métadonnées d'attribution.
- [x] Vérifier que le module généré ne contient ni dépendance runtime ni code de téléchargement.
- [x] Documenter la procédure de mise à jour du polygone sans mettre en place une gouvernance générale des référentiels, qui reste hors T2 (`docs/audit/phase-4/t2-location-config-validation.md` §2).

**Sortie :** module de constantes vérifiable et reproductible, avec preuve de provenance.

### Étape 3 - Implémentation de la géométrie pure

- [x] Implémenter l'enveloppe de rejet rapide (`BENIN_ADM0_BBOX`).
- [x] Implémenter le prédicat ray-casting et le test exact d'appartenance aux segments (`_point_on_segment`, `_classify_point_in_ring`).
- [x] Garantir la sémantique `covers` pour l'intérieur et la frontière.
- [x] Gérer correctement les anneaux et parties de la géométrie selon le GeoJSON source (`BENIN_ADM0_RINGS`, `BENIN_ADM0_HOLES`).
- [x] Garder le calcul pur, déterministe et indépendant de toute E/S.
- [x] Ajouter des tests ciblés pour les points intérieurs, extérieurs, frontaliers et les cas géométriques dégénérés pertinents.
- [x] Comparer les résultats à un oracle géométrique indépendant (`shapely.covers()`, `0` divergence sur `37` points témoins + `8 864` sommets + `1 000` points aléatoires) pendant la validation, sans ajouter cet oracle comme dépendance runtime.

**Sortie :** prédicat géographique déterministe avec tests de frontière.

### Étape 4 - Implémentation de `Location`

- [x] Définir les alias de type `AgroclimaticZone` et `RainfallRegime` selon les contrats.
- [x] Implémenter `Location` en `dataclass(frozen=True, slots=True)`.
- [x] Valider le type des entrées avant les comparaisons numériques.
- [x] Rejeter explicitement les booléens, les valeurs non numériques, NaN et infinis.
- [x] Appliquer les bornes WGS84.
- [x] Appliquer le prédicat territorial sur les coordonnées `(lon, lat)`.
- [x] Calculer `zone` et `regime` à partir de `lat`.
- [x] Émettre `ValidationError` avec l'argument et le diagnostic attendus.
- [x] Vérifier l'immuabilité et l'absence de propriétés/setters historiques.

**Sortie :** `Location` conforme aux signatures et invariants de T1.

### Étape 5 - Contrats d'injection et report de la façade `Weather` en T8

> Décision explicite du mainteneur (`2026-12-27`) : `kadi/weather/session.py` (façade `Weather`, injection constructeur `FR-WE-70` et retrait de `WeatherSession`) est conservé intact et reporté au lot **T8**. T2 livre les protocoles légers (`kadi/weather/providers.py`) et un point d'entrée `kadi/weather/__init__.py` strictement sans I/O (`CC-07`) résolvant `Weather` paresseusement.

- [x] Examiner `Settings` et confirmer les paramètres météo déjà couverts.
- [x] Supprimer les références à `kadi._legacy.config` dans `kadi/weather/location.py` et l'import de `kadi.weather` (`kadi/weather/session.py` conservé intact jusqu'en T8).
- [ ] Utiliser `Settings` explicitement ou différer sa résolution au premier appel opérationnel dans `Weather` (reporté en T8).
- [x] Définir les protocoles d'injection documentés pour les fournisseurs (`kadi/weather/providers.py`) sans clients HTTP concrets (branchement constructeur `Weather` reporté en T8).
- [ ] Garantir que la construction de `Weather` ne crée aucun fournisseur réseau, cache, fichier ou répertoire (reporté en T8 ; garanti en T2 pour `Location` et `import kadi.weather`).
- [ ] Garantir que la construction de `Weather` ne consulte pas les variables d'environnement (reporté en T8 ; garanti en T2 pour `Location` et `import kadi.weather`).
- [ ] Garantir que la construction de `Weather` ne déclenche pas de requête SoilGrids (reporté en T8 ; garanti en T2 pour `Location` et `import kadi.weather`).
- [x] Conserver Open-Meteo comme choix par défaut sans activer CHIRPS implicitement dans les contrats T2.
- [x] Vérifier que l'absence de l'extra `geo` n'empêche pas l'import de `kadi.weather` ou la construction de `Location` (vérification `Weather` reportée en T8).
- [x] Ne pas introduire de méthode de récupération ou de traitement qui relève de T3.

**Sortie :** protocoles d'injection prêts et `kadi/weather/__init__.py` sans I/O ; façade `kadi/weather/session.py` intacte et reportée en T8.

### Étape 6 - Tests de conformité et de non-régression

- [x] Couvrir les bornes globales `lat` et `lon`.
- [x] Couvrir les valeurs `bool`, chaîne, `None`, NaN, `+inf` et `-inf`.
- [x] Couvrir les points du territoire, hors territoire et sur la frontière.
- [x] Couvrir les cas explicitement cités dans le contrat : Paris, Lomé, Aného, Badagry, Lagos, Gaya, Diapaga, golfe de Guinée et coordonnées inversées.
- [x] Couvrir les seuils `7.5` et `9.0` avec valeurs immédiatement inférieures, égales et supérieures.
- [x] Vérifier `FrozenInstanceError` sur toute tentative de mutation.
- [x] Surveiller séparément l'import de `kadi.weather` et la construction de `Location` (surveillance constructeur `Weather` reportée en T8).
- [x] Intercepter les accès `open`, `Path.open`, `Path.read_text`, `json.load` et `importlib.resources` dans les chemins surveillés.
- [x] Intercepter les requêtes HTTP, l'initialisation SQLite, les créations de répertoire et les accès environnementaux à l'import et à la construction de `Location`.
- [x] Vérifier qu'aucun paquet de l'extra `geo` n'est importé lors de l'import et de la construction de `Location`.
- [x] Vérifier qu'aucun appel SoilGrids n'est déclenché à la construction de `Location`.
- [x] Vérifier la conformité des protocoles de fournisseurs sans appel réseau (`test_provider_protocols_accept_conforming_implementations` ; injection dans `Weather` reportée en T8).
- [ ] Vérifier que les paramètres d'un appel ne mutent pas la configuration de l'instance `Weather` (reporté en T8).
- [x] Exécuter les tests historiques pertinents pour détecter les régressions (sans shim v1.x sur `Location` ; `kadi/weather/session.py` et `WeatherSession` conservés intacts jusqu'en T8).

**Sortie :** preuves automatisées des contrats de localisation, de configuration et d'absence d'effets de bord.

### Étape 7 - Qualité, documentation et traçabilité

- [x] Ruff check et Ruff format check sur tous les fichiers modifiés.
- [x] mypy strict sur les modules et tests concernés (`location.py`, `_benin_boundary.py`, `providers.py`, `kadi/weather/__init__.py`).
- [x] pytest sur les tests unitaires, de propriétés, de sécurité, de performance et la suite complète hors ligne.
- [x] Vérifier les frontières d'import avec import-linter (`5 kept, 0 broken`).
- [x] Vérifier la couverture du périmètre météo migré T2 (`100 %` sur `location.py`, `_benin_boundary.py`, `providers.py` ; `87 %` global).
- [x] Mettre à jour la matrice exigence / code / test / oracle / statut (`traceability-matrix.csv`) avec des références de tests exactes.
- [x] Mettre à jour les documents normatifs uniquement selon les DC approuvées (`CR-0001` et `CR-0002` déjà fusionnées en PR #354).
- [x] Ajouter les références de provenance et la licence du polygone.
- [x] Documenter les limites de la classification statique et la distinction entre zone et climat observé.
- [x] Mettre à jour le journal de lot et la description de PR (preuves locales consignées ; CI PR à confirmer après ouverture).

**Sortie :** lot vérifiable, traçable et documenté.

## 7. Matrice exigences / livrables / tests

| Exigence / contrat | Attendu T2 | Tests ou preuves minimales |
|---|---|---|
| `FR-WE-01` | Validation numérique et plages WGS84 | Paramétrage des bornes, types invalides, NaN et infinis |
| `FR-WE-02` | Appartenance au polygone ADM0 du Bénin | Points intérieurs, extérieurs, frontaliers et cas géographiques du contrat |
| `FR-WE-03` | Zones et régimes statiques `south/centre/north` et `bimodal/transitional/unimodal` | Tests autour de `7.5` et `9.0` |
| `FR-WE-04` | `Location` immuable | Tentatives de mutation et `FrozenInstanceError` |
| `FR-WE-70` | Construction `Weather` sans lecture/écriture disque, réseau, cache ou répertoire | Tests en sous-processus avec surveillance des effets de bord |
| `CC-07` | Import sans I/O, accès réseau, environnement ou import anticipé de `geo` | Tests d'import isolés et surveillance |
| `ADR-0010` | Respect des rôles Open-Meteo, CHIRPS et SoilGrids | Tests de configuration par défaut et d'absence d'activation implicite |
| `DC-WE-01` | Contrat territorial normatif mis à jour | DC approuvée et documents normatifs synchronisés |
| `DC-WE-02` | Contrat de zonage normatif mis à jour | DC approuvée et documents normatifs synchronisés |

La matrice de traçabilité doit distinguer les tests exécutés, les tests ajoutés mais non exécutés, et les tests prévus. Aucun statut `passed` ne doit être attribué sans résultat d'exécution.

## 8. Critères d'acceptation

T2 est acceptable uniquement si toutes les conditions suivantes sont satisfaites :

1. `DC-WE-01` et `DC-WE-02` sont formellement approuvées et appliquées aux documents normatifs.
2. `Location` respecte les types, bornes, validations territoriales et l'immuabilité définis dans le contrat.
3. Le polygone ADM0 utilisé est la source retenue, versionné, attribué et traçable.
4. Le module `_benin_boundary.py` est constitué de constantes Python et ne déclenche aucune lecture de fichier.
5. Le prédicat respecte la sémantique `covers`, sans tampon et sans `shapely`.
6. Les zones et régimes sont conformes aux seuils approuvés, y compris `centre -> transitional`.
7. La configuration météo ne dépend plus de `kadi._legacy.config` dans le périmètre migré.
8. `Weather(...)` accepte les dépendances injectées et ne déclenche aucun effet de bord à la construction.
9. L'import et la construction ne chargent pas les dépendances optionnelles `geo`.
10. Les tests de non-régression, de sécurité, de typage, de style et de frontières d'import passent sur la CI.
11. Les écarts, exclusions et consultations externes en attente sont explicitement consignés.
12. La PR ne contient pas de modification fonctionnelle relevant de T3 ou des lots scientifiques ultérieurs.

## 9. Contrôles de revue de code

- [x] Aucun identifiant Python public en français.
- [x] Docstrings, commentaires et messages d'erreur techniques en anglais, conformément à `ADR-0006`.
- [x] Typage strict, sans `Any` injustifié ni `type: ignore` non motivé.
- [x] Aucun import de `kadi._legacy.config` dans les modules météo migrés.
- [x] Aucune dépendance à `shapely` pour le contrôle territorial.
- [x] Aucune lecture runtime du GeoJSON.
- [x] Aucune valeur géographique approximative ou bbox substituée au polygone ADM0.
- [x] Aucun tampon territorial implicite.
- [x] Aucun fallback silencieux.
- [x] Aucun changement de la signature publique sans DC.
- [x] Aucun shim de compatibilité v1.x dans le périmètre migré T2 (`Location` ; `kadi/weather/session.py` et `WeatherSession` conservés intacts jusqu'en T8 sur décision du mainteneur).
- [x] Aucun changement de `kadi.market` ou de tables de référence sans analyse d'impact et approbation.
- [x] Les tests utilisent les répertoires conformes à l'organisation du dépôt.
- [x] Chaque modification et chaque nom proposé sont soumis à l'approbation du mainteneur.

## 10. Risques et mesures de maîtrise

| Risque | Impact | Mesure de maîtrise |
|---|---|---|
| Mauvais ordre des axes CRS84 | Rejet de localités valides ou acceptation de points hors zone | Tests explicites `(lat, lon)` contre `(lon, lat)` et points de référence |
| Génération incorrecte des anneaux | Erreurs de frontière | Vérification topologique, empreinte source et oracle géométrique indépendant |
| Prédicat `covers` incomplet | Rejet des points sur la frontière | Tests de segments, sommets et points intérieurs |
| Import accidentel de dépendances `geo` | Installation de base alourdie ou import impossible | Tests d'import isolés et analyse des dépendances |
| Résolution anticipée de `Settings` | Lecture environnement/fichier au constructeur | Injection explicite ou résolution paresseuse au premier appel opérationnel |
| Initialisation indirecte du cache | Création de `~/.kadi/cache.db` au constructeur | Espions sur SQLite, système de fichiers et répertoires |
| Mélange entre classification statique et climat observé | Mauvaise interprétation agronomique | Noms distincts, docstrings et tests de contrat |
| Départ avant application des DC | Code en avance sur les exigences normatives | Porte bloquante à l'étape 0 |

## 11. Livrables attendus

- [x] `DC-WE-01` approuvée et appliquée (`CR-0001`, PR #354).
- [x] `DC-WE-02` approuvée et appliquée (`CR-0002`, PR #354).
- [x] `kadi/weather/_benin_boundary.py` généré et vérifié.
- [x] `kadi/weather/location.py` migré.
- [x] Protocoles d'injection légers (`kadi/weather/providers.py`) et exports zéro-I/O (`kadi/weather/__init__.py`) livrés ; migration de la façade `kadi/weather/session.py` (`Weather`, `WeatherSession`) reportée en T8 sur décision du mainteneur.
- [x] Tests unitaires, de propriétés, de sécurité et de performance.
- [x] Matrice de traçabilité mise à jour (`docs/audit/specifications/traceability-matrix.csv`).
- [x] Rapport de baseline et rapport de validation T2 (`docs/audit/phase-4/t2-location-config-validation.md`).
- [x] Documentation technique et attribution de la source cartographique.
- [ ] Pull request dédiée fusionnée, avec SHA, résultats CI et limites documentées.

## 12. Éléments qui restent ouverts après T2

T2 ne clôt automatiquement aucune des réserves suivantes :

- `G4 / DE-3` : référentiels des cultures et poids des contenants.
- `QU-5` : gouvernance des tables de référence.
- `SPEC-006` : clarifications `CC-01`, `CC-02`, `FR-DA-30` (et suivi `FR-MA-07` en Phase 5).
- `D7` : décision de Phase 5 sur le modèle de prévision des prix.
- Consultations externes : avis géomaticien, agronome / climatologue, conseiller terrain et formateur selon les échéances indiquées dans le plan de Phase 4.
- `DC-WE-03`, `DC-WE-04` et `DC-WE-05` : restent à ouvrir, approuver et appliquer avant leurs lots respectifs.
- `kadi.weather` reste `not_started` dans le registre de migration tant que les critères de démarrage et de validation du module ne sont pas satisfaits. L'achèvement de T2 ne vaut pas validation globale de `kadi.weather`.

## 13. Définition de terminé (DoD)

- [x] Les portes formelles T2 sont satisfaites (PR #354 `e201b04`).
- [x] Les décisions et contrats appliqués sont cohérents entre tous les documents normatifs.
- [x] Le code respecte les règles du dépôt et les décisions d'architecture.
- [ ] Tous les tests du périmètre sont exécutés et réussis dans la CI (réussis localement ; exécution CI PR en attente).
- [x] La couverture du périmètre respecte le seuil cible (`100 %` sur `location.py`, `_benin_boundary.py`, `providers.py` ; `87 %` global).
- [x] Aucun effet de bord à l'import ou à la construction n'est observé.
- [x] Les preuves de provenance et de reproductibilité du polygone sont archivées.
- [x] Les réserves et consultations en attente sont toujours suivies.
- [x] Le mainteneur a approuvé les modifications et les noms proposés.
- [ ] La PR est fusionnée après revue formelle.

---

**Règle finale :** T2 établit le référentiel spatial et le socle de configuration de `kadi.weather`. Il ne doit ni anticiper T3, ni introduire de données métier non gouvernées, ni transformer les décisions T1 en validation externe, ni clôturer les réserves antérieures.
