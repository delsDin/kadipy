# T0 - Audit initial et caractérisation de `kadi.weather`

| Champ | Valeur |
|---|---|
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| Phase | Phase 4 - `kadi.weather` |
| Lot | T0 - Audit initial et caractérisation |
| Statut | Fusionné dans `refactor/v2.0.0` (PR #350, SHA `7aed7d171139f101c620475fd98fade70702b8ae` ; audit exécuté sur `ec0af4a` ; portes `D6` et T1 toujours ouvertes) |
| Branche de travail | `docs/phase4-t0-weather-audit` (créée depuis `ec0af4ad459c4cd08ce191d9972d6f1e1fa05c49`, Option 1A approuvée) |
| Environnement | `.kadi_venv` |
| Version Python minimale | `>=3.12` |
| Référence documentaire de la Phase 3 | PR #349, fusionnée le 27 décembre 2026, commit de merge `ec0af4ad459c4cd08ce191d9972d6f1e1fa05c49` |
| Références principales | `REACTORISATION.md`, `EXIGENCE.md`, `USE-CASE.md`, `decision-register.md`, `module-migration-registry.json`, ADR-0001 à ADR-0009 |

## 1. Objectif

Établir une photographie technique, fonctionnelle, scientifique et documentaire de l'implémentation actuelle de `kadi.weather` avant toute réécriture pour KadiPy v2.0.0.

T0 doit permettre de répondre avec des preuves aux questions suivantes :

1. Quels fichiers, classes, fonctions, méthodes, constantes et points d'entrée composent réellement le domaine météo ?
2. Quels comportements sont effectivement implémentés, testés et utilisés par les consommateurs internes ?
3. Quelles dépendances internes et externes doivent être migrées, isolées ou rendues optionnelles ?
4. Quels écarts existent entre le code actuel, les exigences `FR-WE-*`, les cas d'utilisation et l'architecture cible ?
5. Quel est le niveau initial de qualité : Ruff, formatage, mypy, dépendances, tests, couverture, sécurité et performance ?
6. Quelles décisions doivent être prises avant la migration fonctionnelle, notamment D6, DE-1, DE-2 et DE-6 ?
7. Quels comportements peuvent servir d'oracles de caractérisation sans modifier les références gelées ?

**Résultat attendu :** un rapport d'audit reproductible, une matrice d'écarts et de traçabilité, un inventaire des dépendances et des risques, ainsi qu'une proposition de lots de migration pour la suite de la Phase 4.

## 2. Principe directeur : observer avant de modifier

T0 est un lot d'audit et de caractérisation. Il ne doit pas introduire de changement fonctionnel.

Pendant T0 :

- ne pas réécrire les modules météo ;
- ne pas renommer de classe, de fonction, de paramètre ou de fichier ;
- ne pas modifier les signatures publiques ;
- ne pas changer les formules agroclimatiques ;
- ne pas modifier `pyproject.toml`, `uv.lock` ou les dépendances installées ;
- ne pas supprimer `kadi/_legacy/`, `kadi/_sources/`, `kadi/_utils/` ou `kadi/exceptions.py` ;
- ne pas déplacer les tests historiques ;
- ne pas modifier les jeux de référence de `tests/reference/` ;
- ne pas corriger opportunément les défauts repérés dans le périmètre T0.

Toute anomalie découverte doit être enregistrée avec une preuve, une sévérité, un impact et une recommandation. Une correction urgente de sécurité ou de données devra faire l'objet d'une demande de changement séparée et approuvée.

Les commandes d'audit peuvent produire des rapports, journaux et fichiers temporaires. Les résultats destinés au dépôt seront limités aux livrables documentaires approuvés. Les fichiers temporaires et rapports générés ne doivent pas être ajoutés automatiquement au dépôt.

## 3. Contexte connu au démarrage

### 3.1 État du projet

- La Phase 3 est clôturée sous réserves explicites.
- La PR #349, qui synchronise les documents de clôture de la Phase 3 avec la fusion de la PR #348, est maintenant fusionnée.
- `kadi.core` et `kadi.io` sont `quality_validated`.
- `kadi.processing` reste `in_progress` tant que les réserves `G4` / `DE-3` et `QU-5` demeurent ouvertes.
- `kadi.weather` est toujours `not_started` dans `docs/audit/quality/module-migration-registry.json`.
- Le registre historique indique pour `kadi.weather` une baseline de 155 erreurs Ruff, 7 fichiers à reformater, un typage transitoire non strict et une baseline fonctionnelle historique de 131 tests dans `tests/weather/`. Ces chiffres sont des points de départ documentaires et doivent être recalculés sur le SHA exact audité pendant T0.

### 3.2 Réserves de Phase 3 à conserver

T0 doit reprendre explicitement les réserves suivantes dans le rapport de Phase 4 :

| Réserve | Sujet | Règle de suivi pendant la Phase 4 |
|---|---|---|
| `G4` / `DE-3` | Référentiel cultures et poids des contenants | Reste ouvert. Ne pas créer de table officielle ou de poids implicites. Ne pas confondre les paramètres GDD de `kadi.weather` avec le référentiel de cultures de `kadi.processing`. |
| `QU-5` | Gouvernance de mise à jour des tables de référence | Reste ouvert. Ne pas déclarer la gouvernance résolue par la seule migration météo. |
| `D6` | CHIRPS et intégration géospatiale | Reste ouvert au début de T0. C'est une porte préalable à la migration fonctionnelle de la Phase 4. |
| `SPEC-006` | `CC-01`, `CC-02`, `FR-DA-30` | Reste suivi jusqu'à clarification et preuve documentée. |

La clôture sous réserves de la Phase 3 ne clôt aucune de ces réserves.

## 4. Périmètre exact de l'audit

### 4.1 Module principal `kadi/weather/`

Inventorier au minimum les éléments suivants :

| Fichier | Rôle actuel à caractériser | Points à relever |
|---|---|---|
| `kadi/weather/__init__.py` | Exports du sous-package et aliases historiques | API exportée, import-time side effects, `__getattr__`, noms dépréciés |
| `kadi/weather/location.py` | Coordonnées et classification agroclimatique | Validation des coordonnées, bornes du Bénin, zones, régimes, seuils, mutabilité |
| `kadi/weather/data.py` | Acquisition, cache et normalisation météo | Open-Meteo, CHIRPS, stratégies `forecast` / `historical`, TTL, cache, fusion, repli, provenance |
| `kadi/weather/phenology.py` | Début et fin de saison, degrés-jours | Sivakumar, Walter-Anyadike, fenêtres de recherche, GDD, paramètres culturaux, données insuffisantes |
| `kadi/weather/hydrology.py` | ET0, ruissellement et bilan hydrique | Hargreaves, Penman-Monteith, SCS-CN, paramètres du sol, coefficients culturaux, invariants de bilan |
| `kadi/weather/risk.py` | Sécheresse et probabilité de pluie | SPI, classes de sévérité, Markov, Hurst, pondération des sources météo, valeurs manquantes |
| `kadi/weather/session.py` | Façade `Weather` et orchestration | Construction sans I/O, chargement paresseux, réutilisation des données, simulation, signatures et résultats |
| `kadi/weather/README.md` | Documentation du module | Cohérence avec le code, exemples, architecture annoncée, dépendances, installation |

L'inventaire de chaque fichier doit contenir : taille, nombre de lignes, classes, fonctions publiques, fonctions privées structurantes, constantes, imports, dépendances directes, appels réseau ou disque, types de résultat et tests associés.

Les noms de fonctions ci-dessous sont des points d'entrée connus dans la baseline actuelle. Ils doivent être confirmés à partir du code au SHA audité, et non recopiés aveuglément :

- `Location`, `_detect_zone`, `_regime`, `climate`, `to_dict` ;
- `WeatherLoader`, `get_forecast`, `get_historical`, `_from_cache`, `_to_cache`, `_fetch_forecast`, `_fetch_historical`, `_normalize` ;
- `Phenology`, `onset`, `cessation`, `gdd`, `growing_degree_days`, `_sivakumar`, `_walter_anyadike_bimodal` ;
- `Hydrology`, `et0_hargreaves`, `et0_fao56_penman`, `runoff_cn`, `water_balance`, `soil_params`, `crop_kc` ;
- `Risk`, `drought`, `spi`, `markov`, `hurst`, `rain_prob`, `rain_probability` ;
- `Weather`, `forecast`, `historical`, `onset`, `cessation`, `growing_degree_days`, `drought`, `rain_probability`, `water_balance`, `et0_hargreaves`.

### 4.2 Dépendances internes à inspecter

L'audit doit examiner les usages directs et indirects de :

- `kadi._legacy.config` et `kadi._legacy.cache` ;
- `kadi.exceptions` ;
- `kadi._sources.open_meteo` ;
- `kadi._sources.chirps` ;
- `kadi._sources.soilgrids` ;
- `kadi._utils.network` ;
- `kadi._utils.coordinates` ;
- `kadi.config` ;
- `kadi.cache` ;
- `kadi._http` ;
- `kadi.errors` ;
- `kadi._types`, notamment `RainForecast`, `RainProbabilityResult` et `ProvenanceEntry` ;
- `kadi/__init__.py`, pour les exports paresseux et l'API racine.

Produire un graphe d'import et un graphe d'appels. Identifier pour chaque dépendance si elle est :

1. requise à l'import du module ;
2. chargée paresseusement à l'appel d'une méthode ;
3. utilisée uniquement par une source donnée ;
4. utilisée par `kadi.market` ou un autre domaine en dehors de `kadi.weather` ;
5. candidate à une abstraction ou un port d'injection ;
6. à conserver temporairement pour compatibilité interne de migration.

Ne pas supprimer ni refactoriser les dépendances partagées dans T0. Elles pourront être traitées dans des lots transversaux ultérieurs, après analyse de leurs consommateurs.

### 4.3 Dépendances externes

Comparer les imports réellement exécutés aux déclarations de `pyproject.toml` et au verrou `uv.lock`.

Points d'attention déjà visibles dans la configuration :

- dépendances de base comprenant actuellement `requests`, `pandas`, `numpy`, `scipy`, `xarray`, `netCDF4` et `shapely` ;
- extra optionnel existant nommé `geospatial`, qui comprend `rioxarray` et `rasterio` ;
- extra `xls`, hors du périmètre météo mais à ne pas casser ;
- présence d'autres dépendances communes au paquet, à ne pas attribuer automatiquement à `kadi.weather`.

Pour chaque dépendance candidate à l'optionnalisation, relever : import effectif, fichier concerné, fonctionnalité concernée, version verrouillée, taille d'installation approximative, impact sur l'installation minimale, erreurs en absence de paquet et tests permettant de simuler son absence.

Aucune modification de dépendance n'est autorisée en T0.

## 5. Sources de vérité et documents à croiser

Lire et comparer les documents suivants :

| Document | Usage pendant T0 |
|---|---|
| `docs/specifications/REACTORISATION.md` | Architecture cible, règles de couches, qualité, stratégie de test et plan des phases |
| `docs/specifications/EXIGENCE.md` | Exigences détaillées `FR-WE-*`, exigences transversales `CC-*` et exigences système `FR-X-*` |
| `docs/specifications/USE-CASE.md` | UC-2, UC-3, UC-4, UC-5, UC-6, UC-8 et UC-9 |
| `docs/audit/specifications/decision-register.md` | Décisions ouvertes et décideurs attendus |
| `docs/audit/specifications/traceability-matrix.csv` | Traçabilité existante entre exigences, tests et cas d'utilisation |
| `docs/adr/README.md` | Processus de décision d'architecture |
| `docs/adr/ADR-0005-minimum-python-version.md` | Python `>=3.12` |
| `docs/adr/ADR-0006-english-code-and-technical-docs.md` | Anglais obligatoire pour code, docstrings, messages d'erreur et documentation technique de v2.0.0 |
| `docs/adr/ADR-0009-netcdf-and-optional-extras-phase3.md` | État des imports optionnels et séparation entre G3 accepté et D6 toujours ouverte |
| `docs/audit/quality/module-migration-registry.json` | Statut de migration et baseline déclarée |
| `docs/audit/quality/module-migration-status.md` | Inventaire humain et dépendances partagées |
| `docs/process/phase-3/01-plan-implementation-io-processing.md` | Réserves transférées de la Phase 3 |
| `kadi/weather/README.md` | Promesse fonctionnelle et exemples du module actuel |

En cas de contradiction entre le code, une exigence et un ancien document, ne pas corriger unilatéralement. Consigner la contradiction dans le rapport et ouvrir une question de décision ou une demande de changement.

## 6. Décisions ouvertes à documenter, sans les trancher automatiquement

### 6.1 Porte d'architecture D6 - CHIRPS et géospatial

État initial : `open`, gate préalable à la Phase 4.

Le rapport T0 doit comparer au minimum les options suivantes :

- conserver CHIRPS derrière un extra géospatial optionnel cohérent, avec imports paresseux et erreurs `ConfigurationError` explicites si l'extra manque ;
- retirer CHIRPS de la v2.0.0 et conserver une source de précipitations alternative ;
- toute autre option argumentée, si elle préserve mieux les contrats fonctionnels.

Éléments de preuve à réunir :

- dépendances réelles utilisées par `kadi/_sources/chirps.py` et chaîne de lecture des rasters ;
- compatibilité de `xarray`, `netCDF4`, `shapely`, `rioxarray` et `rasterio` ;
- disponibilité, stabilité et comportement du service CHIRPS ;
- tests unitaires hors ligne simulant les réponses, rasters, dates publiées et erreurs ;
- résultats du job réseau existant, en séparant le succès des tests hors ligne de l'accessibilité du fournisseur ;
- empreinte d'installation de base et de l'extra géospatial ;
- comportement attendu lorsque l'extra est absent ;
- risque de rupture pour les utilisateurs de `kadi.weather` et les consommateurs futurs.

Le rapport doit mentionner l'historique du job d'intégration réseau CHIRPS signalant des erreurs HTTP 403 et des délais dépassés. Ne pas transformer ces échecs réseau en échec des tests hors ligne, ni en preuve définitive que le fournisseur est inutilisable.

**Sortie requise :** dossier de décision D6 prêt pour arbitrage du mainteneur et consultation de l'expert agronome. Le statut reste `open` tant qu'une décision explicite n'est pas acceptée et documentée dans l'ADR correspondant.

### 6.2 Décisions scientifiques et métier

| ID | Sujet à caractériser | Preuves à réunir | Règle T0 |
|---|---|---|---|
| `DE-1` | Bornes de la zone d'étude du Bénin | Proposition actuelle `6,0° à 12,5° N`, `0,7° à 3,9° E`, limites administratives officielles, cas des localités frontalières | Ne pas confirmer les bornes sans source cartographique et validation métier |
| `DE-2` | Seuils agroclimatiques `7,5° N` et `9,0° N`, catégories SPI | Sources climatiques et agronomiques, séries locales de référence, sept catégories SPI de McKee et al. (1993) comme référence scientifique face à l'agrégation en cinq catégories proposée pour KadiPy, impact sur zones et classes de sécheresse | Ne pas modifier les seuils ni les classes pendant T0 |
| `DE-6` | Pondération prévision / Markov de la probabilité de pluie | Justification du 70/30 actuel, résultats par horizon J+1 à J+7, disponibilité et qualité des observations | Ne pas conserver ni recalibrer implicitement la pondération |
| `QU-1` | Format imprimable de la fiche UC-6 | Besoins du conseiller de terrain, usages hors ligne, besoins d'impression et dépendances | Comparer CSV/JSON à HTML/PDF/Markdown ; ne pas ajouter de format en T0 |
| `QU-4` | Public et accès au mode simulation | Contrats `simulated=True`, déterminisme, propagation du marqueur et risques d'ambiguïté | Caractériser le code actuel et les écarts à `CC-05` / `FR-WE-73` sans redéfinir le produit |

### 6.3 Réserves conservées de la Phase 3

`G4` / `DE-3`, `QU-5` et `SPEC-006` doivent apparaître dans le registre des dépendances et le tableau des réserves du rapport T0. Ils ne sont ni résolus, ni clos, ni implicitement réouverts par la Phase 4.

## 7. Caractérisation fonctionnelle

### 7.1 Localisation et zone agroclimatique

Vérifier et documenter :

- bornes numériques latitude / longitude ;
- frontière entre zone sud, centre et nord ;
- régime bimodal ou unimodal ;
- traitement des valeurs exactement égales aux seuils ;
- messages et types d'exception ;
- immutabilité réelle ou absence d'immutabilité ;
- utilisation des paramètres issus de la configuration legacy ;
- comportement des localités frontalières ;
- cohérence des noms et conventions avec l'API v2 cible.

Construire une table de points de test de caractérisation autour de chaque limite. Les valeurs attendues doivent être tirées du comportement actuel et clairement distinguées des valeurs métier à valider.

### 7.2 Fournisseurs, cache et séries

Caractériser séparément :

- prévision Open-Meteo ;
- historique Open-Meteo ;
- historique CHIRPS ;
- fusion pluie CHIRPS et température Open-Meteo ;
- dates CHIRPS considérées comme publiées ou non publiées ;
- repli actuel en cas d'indisponibilité de CHIRPS ;
- erreurs HTTP, délais, retry et backoff ;
- cache mémoire, cache disque et cache SQLite ;
- TTL prévision et historique ;
- clés de cache, invalidation et comportement sur cache corrompu ;
- normalisation des dates, colonnes, unités et valeurs manquantes ;
- provenance par ligne ou par série ;
- cohérence des sources lorsque les données sont fusionnées.

Pour chaque scénario, indiquer si le comportement est observé, testé, documenté, ou seulement supposé.

### 7.3 Phénologie et croissance

Caractériser :

- déclencheurs de début de saison pour Sivakumar ;
- déclencheurs de début de saison pour Walter-Anyadike ;
- gestion des deux saisons dans les zones bimodales ;
- fenêtre temporelle de recherche et année de référence ;
- gestion des séries vides et insuffisantes ;
- date de cessation et relation avec la date d'onset ;
- besoin minimal de données pour qualifier une climatologie de fiable ;
- paramètres `Tbase`, GDD total, seuils de cycle et stades ;
- cultures et alias acceptés ;
- comportement pour culture inconnue ou paramètres absents.

Pour les formules et seuils, enregistrer la source scientifique revendiquée, la référence exacte disponible dans le dépôt et l'existence ou non d'une validation par expert. Ne pas traiter une constante historique comme une vérité agronomique simplement parce qu'elle est dans le code.

### 7.4 Hydrologie et sols

Caractériser :

- ET0 Hargreaves-Samani ;
- ET0 FAO-56 Penman-Monteith ;
- données nécessaires à chaque méthode ;
- gestion des valeurs manquantes et unités ;
- méthode SCS-CN et humidité antérieure ;
- pluie efficace et ruissellement ;
- réserve utile, déficit et stress ;
- classes de sols et paramètres associés ;
- source SoilGrids et cache éventuel ;
- fallback statique actuel en cas d'échec de SoilGrids ;
- coefficients culturaux par stade ;
- invariants du bilan hydrique.

Vérifier en particulier qu'un fallback sur un type de sol par défaut n'est pas confondu avec une observation réelle de SoilGrids. Documenter la provenance et le signalement de l'incertitude.

### 7.5 Sécheresse et probabilité de pluie

Caractériser :

- calcul SPI, agrégation temporelle et ajustement statistique ;
- taille minimale d'échantillon ;
- traitement des précipitations nulles ;
- classes de sévérité et bornes exactes ;
- transitions de Markov et seuil pluie / jour sec ;
- traitement des paires contenant des données manquantes ;
- estimation de l'exposant de Hurst ;
- combinaison de prévision et Markov ;
- résultats selon l'horizon ;
- traitement de `NaN`, `inf`, historique insuffisant et prévision absente.

Comparer les calculs aux oracles définis par les exigences, en distinguant les oracles disponibles des oracles manquants ou non approuvés.

### 7.6 Façade `Weather` et résultats

Documenter :

- signature et validation du constructeur ;
- absence ou présence d'I/O au constructeur ;
- chargement des données à la demande ;
- appels réseau déclenchés par chaque méthode publique ;
- nombre d'appels fournisseur par session ;
- réutilisation de l'historique et des prévisions ;
- comportement après rechargement ou erreur ;
- comportement du mode simulé ;
- propagation de `simulated` ;
- provenance des entrées ;
- type réel des objets retournés (dict, DataFrame, Series ou dataclass) ;
- aliases historiques et avertissements de dépréciation ;
- exports `kadi.weather` et `kadi.Weather`.

Comparer explicitement les sorties actuelles aux contrats cibles, notamment `FR-WE-70` à `FR-WE-74` et `CC-05`.

## 8. Audit des tests et des oracles

### 8.1 Suite historique à inventorier

Le répertoire actuel `tests/weather/` comprend notamment :

- `test_chirps.py` ;
- `test_data.py` ;
- `test_hydrology.py` ;
- `test_issue_186.py` ;
- `test_issue_198.py` ;
- `test_location.py` ;
- `test_performance.py` ;
- `test_phenology.py` ;
- `test_risk.py` ;
- `test_session.py` ;
- `test_session_detected_soil.py` ;
- `test_soilgrids.py`.

La liste doit être confirmée sur le commit audité. Pour chaque fichier, consigner : nombre de tests collectés, marqueurs, fixtures, mocks, dépendances réseau ou disque, couverture des exigences et tests instables éventuels.

### 8.2 Répartition cible à préparer

Sans déplacer les fichiers pendant T0, proposer une répartition future compatible avec l'organisation v2 :

- `tests/unit/weather/` pour les unités pures et contrats locaux ;
- `tests/property/weather/` pour les invariants mathématiques et temporels ;
- `tests/security/weather/` pour l'isolation du réseau, des chemins, des secrets, des imports et du cache ;
- `tests/integration/weather/` pour les interactions entre façade, sources, cache et calculs ;
- `tests/system/weather/` ou l'emplacement système déjà normalisé par le dépôt pour UC-2, UC-3 et UC-6 ;
- tests réseau réels séparés, marqués explicitement et non bloquants selon la politique du dépôt.

Ne pas créer ces dossiers en T0 sans décision sur la stratégie de migration des tests.

### 8.3 Matrice de couverture fonctionnelle

Construire une matrice au minimum pour les groupes suivants :

| Domaine | Exigences à couvrir |
|---|---|
| Localisation | `FR-WE-01` à `FR-WE-04` |
| Fournisseurs | `FR-WE-10` à `FR-WE-16` |
| Séries météo | `FR-WE-20` à `FR-WE-24` |
| Début / fin de saison | `FR-WE-30` à `FR-WE-36` |
| Croissance | `FR-WE-40` à `FR-WE-44` |
| Hydrologie | `FR-WE-50` à `FR-WE-58` |
| Sécheresse / pluie | `FR-WE-60` à `FR-WE-67` |
| Façade | `FR-WE-70` à `FR-WE-74` |
| Exigences transversales | `CC-01`, `CC-02`, `CC-05`, `CC-06`, `CC-07`, `CC-11`, `CC-12`, `CC-13`, `CC-14`, `CC-15` selon leur applicabilité réelle |
| Cas d'utilisation | UC-2, UC-3, UC-4, UC-5, UC-6, UC-8, UC-9 |

Pour chaque exigence, utiliser l'un des statuts suivants :

- `verified` : un test probant existe et son résultat est confirmé ;
- `partial` : une partie du comportement est testée ou une dépendance est encore ouverte ;
- `missing` : aucun test probant identifié ;
- `ambiguous` : contrat, seuil, oracle ou résultat attendu contradictoire ;
- `blocked` : validation impossible avant une décision ou une source externe.

Un test qui ne contient qu'une assertion de type ou de présence ne doit pas être présenté comme preuve d'une formule scientifique complète.

### 8.4 Références gelées

- Inventorier les références météo v1.2.2 existantes et leur provenance.
- Vérifier l'existence des sorties d'exemple et des jeux de données exploités par les notebooks météo.
- Comparer les sorties réelles v1.2.2 aux tests actuels lorsque l'environnement permet une exécution fiable.
- Identifier les données synthétiques qui ne constituent pas une référence scientifique indépendante.
- Ne jamais modifier `tests/reference/` pendant T0.
- Tout nouvel oracle devra avoir une origine, une méthode de calcul indépendante, une version, une tolérance et, si nécessaire, une validation métier documentée.

## 9. Baseline technique reproductible

### 9.1 Environnement et commit

Avant toute mesure, enregistrer :

- URL du dépôt ;
- branche réellement testée ;
- SHA complet de `HEAD` ;
- SHA de la branche cible au moment de la création de la branche d'audit ;
- état de `git status --short` ;
- version Python ;
- version d'uv ;
- version pytest, pytest-cov, Ruff, mypy et import-linter ;
- OS et architecture ;
- date UTC de l'audit ;
- variables d'environnement non sensibles pertinentes.

Ne jamais recopier un ancien SHA comme s'il était le SHA courant. Ne jamais enregistrer les valeurs de secrets, tokens ou identifiants HAPI dans le rapport.

### 9.2 Préparation

Depuis la racine du dépôt :

```bash
git status --short
git branch --show-current
git rev-parse HEAD
git log -1 --oneline --decorate
python --version
uv --version
uv lock --check
```

Vérifier que l'environnement `.kadi_venv` est utilisé :

```bash
test -x .kadi_venv/bin/python
.kadi_venv/bin/python --version
.kadi_venv/bin/python -m pytest --version
.kadi_venv/bin/ruff --version
.kadi_venv/bin/mypy --version
.kadi_venv/bin/lint-imports --version
```

Si une commande n'est pas disponible, le signaler comme limitation. Ne pas remplacer silencieusement `.kadi_venv` par `.venv`.

### 9.3 Ruff et formatage

Exécuter la baseline sans auto-correction :

```bash
.kadi_venv/bin/ruff check kadi/weather kadi/_sources kadi/_utils
.kadi_venv/bin/ruff check --output-format=json kadi/weather kadi/_sources kadi/_utils
.kadi_venv/bin/ruff format --check kadi/weather kadi/_sources kadi/_utils
```

Le deuxième appel peut être redirigé vers un fichier de rapport local non suivi par Git. Relever les erreurs par fichier, par code, par sévérité et par catégorie. Distinguer les erreurs appartenant à `kadi.weather` de celles héritées des packages partagés.

Ne pas exécuter `ruff check --fix` ou `ruff format` pendant T0.

### 9.4 Mypy

Exécuter d'abord la configuration réellement appliquée par le dépôt :

```bash
.kadi_venv/bin/mypy --no-incremental kadi/weather
```

Le registre et `pyproject.toml` indiquent actuellement que `kadi.weather` est dans un bloc transitoire `ignore_errors = true`. Cette exécution peut donc retourner un résultat vert sans démontrer que le module est typé strictement.

Pour mesurer l'écart réel vers `strict = true`, créer une configuration temporaire hors dépôt, sans le bloc `ignore_errors` des modules legacy, et lancer une seconde mesure ciblée. Cette configuration doit conserver `python_version = 3.12`, déclarer les éventuels `ignore_missing_imports` des bibliothèques sans stubs, et documenter clairement les imports suivis ou silencés. Ne pas modifier le `pyproject.toml` pour obtenir cette mesure.

Rapporter séparément :

1. résultat de la configuration actuelle ;
2. nombre d'erreurs avec la configuration temporaire stricte ;
3. répartition des erreurs par fichier et par code ;
4. erreurs de `kadi.weather` versus erreurs provenant des dépendances legacy.

### 9.5 Tests hors réseau

Exécuter la suite météo historique avec la configuration du dépôt :

```bash
.kadi_venv/bin/python -m pytest tests/weather -q --tb=short
.kadi_venv/bin/python -m pytest tests/weather --collect-only -q
```

Le `addopts` de `pyproject.toml` exclut actuellement les tests marqués `integration` par défaut. Noter les marqueurs réellement présents et vérifier que les tests ne lancent pas un accès réseau non marqué.

Enregistrer : nombre collecté, passés, échoués, ignorés, xfailed, durée, erreurs et tests nécessitant un accès externe. Si un test réseau est découvert dans le groupe hors ligne, ne pas modifier son comportement pendant T0 ; documenter l'anomalie et proposer son isolement.

### 9.6 Tests réseau réels

Les tests réseau doivent être lancés uniquement dans le job ou l'environnement prévu à cet effet, avec les marqueurs requis et les timeouts contrôlés.

Rapporter chaque source séparément :

- Open-Meteo forecast ;
- Open-Meteo archive ;
- CHIRPS ;
- SoilGrids.

Pour chaque résultat, consigner date, endpoint public, statut HTTP, durée, nombre de retries et catégorie d'erreur. Ne pas inscrire de données d'identification ou de credentials dans les logs.

Le résultat d'un test réseau dépend de la disponibilité du fournisseur et ne doit pas être confondu avec la validité des tests unitaires hors ligne.

### 9.7 Couverture de lignes et de branches

Mesurer une première couverture ciblée :

```bash
.kadi_venv/bin/python -m pytest tests/weather -q \
  --cov=kadi.weather \
  --cov-branch \
  --cov-report=term-missing \
  --cov-report=json:weather-coverage-t0.json
```

La valeur obtenue sur `tests/weather` est une couverture de caractérisation ciblée, pas nécessairement la couverture finale du module dans la suite globale.

Mesurer ensuite la couverture du module avec les suites non réseau pertinentes du dépôt, en documentant exactement les chemins inclus et exclus. Ne pas mélanger des résultats obtenus avec des versions ou des extras différents.

Seuil de sortie cible du projet : au moins 90 % de couverture lignes et branches pour `kadi.weather`, et au moins 85 % globalement. T0 doit seulement mesurer et expliquer l'écart ; le seuil ne doit pas être abaissé pour rendre la baseline verte.

### 9.8 Import-linter et graphe de dépendances

Exécuter :

```bash
.kadi_venv/bin/lint-imports
```

Produire un graphe ou un tableau des dépendances qui identifie :

- import de `kadi._legacy` et de `kadi.exceptions` ;
- accès à `kadi._sources` et `kadi._utils` ;
- relation à `kadi.config`, `kadi.cache`, `kadi._http`, `kadi.errors` et `kadi._types` ;
- indépendance obligatoire entre `kadi.weather` et `kadi.market` ;
- dépendances de `kadi.market` vers l'interface météo ;
- imports optionnels chargés uniquement à l'appel.

T0 peut ajouter un diagramme Mermaid au rapport, mais ne doit pas modifier les contrats `import-linter`.

### 9.9 Sécurité et effets de bord

Auditer statiquement et par tests de caractérisation :

- imports et accès réseau pendant `import kadi.weather` et `import kadi` ;
- I/O pendant le constructeur `Weather` ;
- création ou lecture de fichiers de cache ;
- utilisation des chemins locaux et résolution de `Path.home()` ;
- validation TLS, timeouts et retry des clients ;
- journalisation de l'URL, des réponses et des erreurs ;
- exposition éventuelle d'un identifiant ou d'une valeur de configuration ;
- désérialisation et format de cache ;
- import de dépendances géospatiales lourdes ;
- propagation de `simulated` et provenance.

Le contrôle doit vérifier les contrats `CC-07`, `CC-12` et `CC-15` lorsque ceux-ci sont applicables. Aucun scan ne doit exposer les valeurs des variables d'environnement.

### 9.10 Performance et mémoire

Caractériser les opérations principales avec une machine et un jeu de données documentés :

- import de `kadi.weather` ;
- construction de `Weather` ;
- lecture de prévision avec transport simulé ;
- lecture d'historique avec cache chaud ;
- onset / cessation sur série synthétique ;
- GDD sur série quotidienne ;
- ET0 Hargreaves et Penman-Monteith ;
- bilan hydrique ;
- SPI, Markov, Hurst et probabilité de pluie.

Les budgets proposés dans la spécification sont à comparer, pas à considérer comme des seuils mesurés : bilan hydrique sur 10 ans inférieur à 0,5 s ; début/fin de saison sur 30 ans inférieur à 0,2 s. Relever médiane, dispersion et mémoire maximale si l'outil le permet. Utiliser les mêmes séries, la même version Python et le même profil matériel pour les comparaisons futures.

## 10. Procédure d'exécution détaillée

### T0.1 - Geler le contexte de travail

1. Vérifier que la PR #349 est fusionnée dans `refactor/v2.0.0`.
2. Mettre à jour localement la branche cible sans écraser de travail non committé.
3. Relever le SHA exact de la tête de branche.
4. Créer `feat/phase-4-weather` depuis cette tête.
5. Vérifier que le working tree est propre.
6. Confirmer l'utilisation de `.kadi_venv` et la disponibilité de `uv.lock`.
7. Copier les réserves Phase 3 dans le registre de suivi T0.

**Sortie :** fiche de contexte avec SHAs, environnement et état Git.

### T0.2 - Inventorier le code météo

1. Lister les fichiers de `kadi/weather/`.
2. Extraire les classes, fonctions, méthodes et constantes.
3. Repérer les symboles exportés par `kadi.weather` et `kadi`.
4. Identifier les aliases, fonctions dépréciées et compatibilités historiques.
5. Relever les types de données à chaque frontière publique.
6. Mesurer la taille des modules et relever les fonctions longues ou fortement complexes.
7. Identifier les effets de bord et les chemins d'exécution réseau/disque.

**Sortie :** inventaire du module et catalogue de l'API actuelle.

### T0.3 - Cartographier les dépendances

1. Extraire les imports directs de `kadi.weather`.
2. Tracer les appels vers `_sources`, `_utils`, `_legacy` et `exceptions`.
3. Tracer les dépendances transitives vers le socle v2.
4. Identifier les imports optionnels et leurs points de déclenchement.
5. Rechercher les consommateurs externes au package météo, en particulier `kadi.market` et l'API racine.
6. Mesurer les dépendances de base nécessaires à une installation sans géospatial.
7. Préparer un schéma de cible sans imposer de renommage ou de suppression pendant T0.

**Sortie :** graphe de dépendances et matrice consommateur / fournisseur / responsabilité.

### T0.4 - Caractériser le comportement de l'API

1. Exécuter les tests existants.
2. Comparer les sorties actuelles aux comportements décrits dans le README, les exigences et les cas d'utilisation.
3. Caractériser les entrées valides, invalides, frontières, données manquantes et erreurs fournisseurs.
4. Caractériser les effets de bord à l'import, au constructeur et à l'appel des méthodes.
5. Enregistrer les résultats types, colonnes, unités, champs de provenance et marqueurs de simulation.
6. Distinguer les comportements garantis par contrat des comportements historiques non documentés.

**Sortie :** catalogue de comportements observés et liste des incompatibilités.

### T0.5 - Auditer les fournisseurs et les données

1. Examiner Open-Meteo, CHIRPS et SoilGrids séparément.
2. Contrôler les règles de dates, fenêtres, publication, fuseaux, unités et valeurs manquantes.
3. Examiner les stratégies retry, timeout, cache, repli et erreurs.
4. Examiner l'origine et la validité des paramètres des sols et des cultures.
5. Examiner les sources de référence scientifiques pour les calculs.
6. Séparer les tests simulés des tests réseau réels.

**Sortie :** fiches de sources, inventaire des données et dossier de preuves D6.

### T0.6 - Construire la matrice exigences / tests / oracles

1. Extraire toutes les exigences `FR-WE-*`.
2. Identifier les exigences transversales pertinentes.
3. Associer chaque exigence aux tests existants.
4. Évaluer la force des assertions et l'indépendance des oracles.
5. Associer les tests aux cas UC-2, UC-3, UC-6, UC-8 et UC-9.
6. Identifier les exigences sans preuve, partiellement couvertes, contradictoires ou bloquées.
7. Proposer les tests manquants, sans les implémenter dans T0.

**Sortie :** matrice de traçabilité initiale et backlog des lacunes de test.

### T0.7 - Mesurer la baseline de qualité

1. Exécuter Ruff.
2. Exécuter le contrôle de formatage.
3. Exécuter mypy avec la configuration actuelle.
4. Exécuter mypy avec une configuration d'audit stricte temporaire.
5. Exécuter import-linter.
6. Exécuter tests hors réseau et collecte complète.
7. Mesurer couverture de lignes et de branches.
8. Vérifier la sécurité des imports, du cache, des erreurs et des secrets.
9. Mesurer les performances et la mémoire des opérations prioritaires.

**Sortie :** tableau chiffré de baseline, journaux associés et limites de mesure.

### T0.8 - Examiner les décisions et les écarts

1. Rassembler les éléments nécessaires à D6.
2. Documenter les sources et questions métier pour DE-1, DE-2 et DE-6.
3. Caractériser le mode simulé pour QU-4.
4. Recueillir les contraintes du format de fiche UC-6 pour QU-1.
5. Reporter les réserves `G4` / `DE-3`, `QU-5` et `SPEC-006` sans les modifier.
6. Classer chaque écart : bug, spécification ambiguë, dette technique, dépendance externe, manque d'oracle ou décision en attente.

**Sortie :** registre des décisions et écarts à soumettre au mainteneur.

### T0.9 - Rédiger le rapport et proposer le plan de migration

1. Synthétiser les résultats vérifiés et leurs preuves.
2. Comparer la baseline aux seuils cibles.
3. Décrire les risques bloquants et non bloquants.
4. Proposer un découpage de la migration météo en lots indépendants.
5. Identifier les changements transversaux aux sources et utilitaires partagés.
6. Définir les gates de passage avant les modifications de code.
7. Soumettre le rapport à revue du mainteneur et, pour les formules, à un relecteur métier/scientifique.

**Sortie :** rapport T0 revu et plan des lots suivants prêt pour approbation.

## 11. Livrables obligatoires

Les livrables proposés sont :

| Livrable | Chemin proposé | Contenu |
|---|---|---|
| Plan T0 | `docs/process/phase-4/01-plan-t0-audit-initial-kadi-weather.md` | Procédure, commandes, critères d'acceptation et livrables |
| Rapport d'audit | `docs/audit/phase-4/t0-audit-initial.md` | Résultats observés, mesures, preuves, écarts et risques |
| Inventaire de l'API | `docs/audit/phase-4/weather-api-inventory.md` | Classes, fonctions, signatures, aliases, types et exports |
| Graphe des dépendances | `docs/audit/phase-4/weather-dependency-map.md` ou diagramme Mermaid intégré au rapport | Dépendances internes et externes, consommateurs et points d'injection |
| Matrice exigences / tests | `docs/audit/phase-4/weather-requirements-tests-matrix.csv` | `FR-WE-*`, `CC-*`, UC, tests, statut et références |
| Registre des décisions | Mise à jour de `docs/audit/specifications/decision-register.md` uniquement après validation | Décisions soumises, décideur, expert, statut et preuve |
| Baseline technique | Annexe du rapport et artefacts CI associés | SHA, versions outils, Ruff, mypy, pytest, couverture, import-linter |
| Backlog de migration | Annexe du rapport ou `docs/process/phase-4/01-backlog-weather-migration.md` | Lots, dépendances, risques, critères de sortie |

Les fichiers proposés ne doivent être créés dans le dépôt que si leur nomenclature et leur emplacement sont cohérents avec l'organisation documentaire en vigueur. Le rapport peut intégrer les petits inventaires pour éviter une multiplication artificielle des fichiers.

## 12. Structure recommandée du rapport T0

Le rapport final `t0-audit-initial.md` doit contenir au minimum :

1. Métadonnées, branche, SHA et date d'exécution.
2. Résumé exécutif et avis sur l'état de préparation de `kadi.weather`.
3. Périmètre et méthode de l'audit.
4. État du dépôt et réserves héritées de la Phase 3.
5. Inventaire du code et de l'API publique.
6. Dépendances internes, externes et consommateurs.
7. Comportements caractérisés par domaine fonctionnel.
8. Résultats fournisseurs, cache et réseau.
9. Résultats scientifiques et qualité des oracles.
10. Inventaire des tests et matrice de traçabilité.
11. Baseline Ruff, format, mypy, tests, couverture et import-linter.
12. Résultats sécurité, effets de bord, performance et mémoire.
13. Décisions ouvertes D6, DE-1, DE-2, DE-6, QU-1 et QU-4.
14. Écarts, risques et dépendances bloquantes.
15. Proposition de lots de migration.
16. Critères d'acceptation T0 et validation du mainteneur.

Chaque affirmation factuelle doit pointer vers une preuve : fichier et ligne, test, résultat CI, journal reproductible, référence scientifique ou décision approuvée.

## 13. Critères d'acceptation de T0

T0 est terminé uniquement lorsque les éléments suivants sont vérifiés :

- [x] La PR #349 est fusionnée et la tête de branche cible exacte est enregistrée (`ec0af4ad459c4cd08ce191d9972d6f1e1fa05c49`).
- [x] La branche de travail est créée depuis la tête cible à jour (`docs/phase4-t0-weather-audit`) et le working tree ne contient aucune modification hors livrables T0.
- [x] L'environnement `.kadi_venv` est confirmé (`Python 3.14.4`, `uv 0.11.16`, `uv lock --check` OK).
- [x] Tous les fichiers de `kadi/weather/` sont inventoriés (`docs/audit/phase-4/weather-api-inventory.md`).
- [x] Tous les exports et aliases publics ont été relevés (58 membres dépréciés + 4 hooks `__getattr__` + `kadi/__init__.py`).
- [x] Les dépendances directes et transitives sont cartographiées (`docs/audit/phase-4/weather-dependency-map.md`).
- [x] Les consommateurs de `kadi._sources`, `kadi._utils`, `kadi._legacy` et `kadi.exceptions` sont identifiés.
- [x] Les dépendances externes liées au géospatial sont reliées à leurs fonctionnalités réelles (`~196,3 MiB` au total).
- [x] Les comportements de localisation, acquisition, cache, phénologie, hydrologie, risque et façade sont caractérisés (`docs/audit/phase-4/t0-audit-initial.md`, section 7).
- [x] Les tests historiques sont collectés et classés par type, marqueur et exigence (`12` fichiers, `131` tests, `0` marqueur `requirement`).
- [x] La matrice `FR-WE-*` / tests / UC est produite avec des statuts vérifiables (`docs/audit/phase-4/weather-requirements-tests-matrix.csv`, `70` exigences).
- [x] Les oracles disponibles, oracles manquants et jeux gelés sont documentés (`UC-2` GDD/SPI-3, `UC-3` ET0/bilan, FAO-56 Ex. 18).
- [x] Les baselines Ruff (`155` erreurs météo, `83` partagés) et formatage (`7/7` météo, `15/16` au total) sont enregistrées au SHA exact.
- [x] La baseline mypy actuelle (`0` erreur sous `ignore_errors`) et la mesure stricte temporaire (`76` erreurs météo, `18` legacy) sont séparées.
- [x] Les résultats des tests hors réseau sont enregistrés (`131 passed, 193 warnings in 2,13 s` ; suite globale `1130 passed, 1 skipped, 4 deselected`).
- [x] Les résultats des tests réseau sont séparés par fournisseur et par statut (Open-Meteo `200`, SoilGrids `200` en `9,15 s`, CHIRPS `404` sur 5/5 sondes + rappel CI `9613edc`).
- [x] La couverture lignes (`70,69 %`) et combinée lignes+branches (`68,18 %`) est mesurée et interprétée (`-21,82 pts` vs `90 %`).
- [x] Les contrats import-linter (`5/5 kept`) et les effets de bord (`Weather()` crée `~/.kadi/cache.db`) sont caractérisés.
- [x] Les mesures de performance et de mémoire sont documentées sur les jeux gelés 10 ans et 30 ans.
- [x] D6 dispose d'un dossier de preuves et d'options (`D6-A`/`D6-B`/`D6-C`), sans être déclaré accepté par défaut.
- [x] DE-1, DE-2, DE-6, QU-1 et QU-4 sont enregistrées avec les preuves manquantes et décideurs attendus.
- [x] Les réserves `G4` / `DE-3`, `QU-5` et `SPEC-006` restent explicitement ouvertes dans le rapport.
- [x] Aucun code, contrat, dépendance ou oracle gelé n'a été modifié dans le cadre de T0.
- [x] Le rapport T0 et le plan des lots suivants ont été relus, approuvés et fusionnés par le mainteneur dans `refactor/v2.0.0` (PR #350, SHA `7aed7d171139f101c620475fd98fade70702b8ae` ; ne vaut ni acceptation de `D6` ni autorisation des lots fonctionnels).

## 14. Conditions de sortie et autorisation des lots suivants

L'acceptation de T0 signifie uniquement que l'état initial de `kadi.weather` est suffisamment compris pour planifier la migration. Elle ne signifie pas que le module est migré, fonctionnellement validé ou prêt à être fusionné.

Avant le premier lot fonctionnel de Phase 4 :

1. D6 doit être tranchée explicitement, approuvée et documentée dans l'ADR approprié.
2. Les décisions scientifiques qui conditionnent les formules ou les frontières météo doivent être approuvées ou leurs incertitudes explicitement isolées.
3. Les contrats de données, erreurs, sources, cache et provenance cibles doivent être approuvés.
4. Les écarts aux oracles doivent être associés à des demandes de changement approuvées.
5. La stratégie de migration des dépendances partagées doit préserver les consommateurs de `kadi.market` qui seront traités en Phase 5.

Une réserve peut rester ouverte si le mainteneur autorise explicitement un lot indépendant qui ne dépend pas de cette réserve. Cette autorisation doit préciser le périmètre autorisé, le périmètre interdit et les critères d'arrêt.

## 15. Risques particuliers à surveiller

| Risque | Impact | Mesure de maîtrise |
|---|---|---|
| Échec réseau CHIRPS confondu avec une régression métier | Élevé | Séparer tests hors ligne et réseau ; simuler les réponses externes dans les tests bloquants |
| Repli automatique masquant une absence de données | Élevé | Caractériser chaque fallback et exiger une provenance explicite dans la cible |
| Paramètres agroclimatiques historiques non validés | Élevé | Associer les constantes à une source et une décision scientifique |
| Poids/sol/culture par défaut présentés comme observations | Élevé | Distinguer valeur observée, valeur configurée, valeur estimée et simulation |
| Dépendances géospatiales installées par défaut | Moyen à élevé | Mesurer l'empreinte et soumettre D6 à arbitrage |
| Imports legacy et cache couplés à plusieurs domaines | Élevé | Identifier tous les consommateurs avant toute migration ou suppression |
| Rupture de `RainForecast` consommé par `kadi.market` | Élevé | Conserver le contrat Protocol et écrire des tests de conformité côté consommateur |
| Couverture élevée mais assertions scientifiques faibles | Élevé | Auditer la qualité des assertions et l'indépendance des oracles |
| Effets de bord à l'import ou à la construction | Élevé | Caractériser réseau, disque, cache et configuration dès T0 |
| Résultats non reproductibles selon dates ou fuseaux | Moyen à élevé | Fixer horloges, fuseaux et dates dans les tests futurs |

## 16. Règles de revue et de traçabilité

- Toute observation doit être liée à un chemin, une fonction, un test ou un rapport précis.
- Toute anomalie doit être classée `P1`, `P2` ou `P3`, avec un impact utilisateur ou scientifique explicite.
- Toute modification d'une formule, d'une constante métier, d'une unité ou d'une source de données doit passer par une décision approuvée.
- Aucun test réseau fragile ne doit être utilisé comme unique preuve d'une formule ou d'un algorithme.
- Les tests unitaires doivent être déterministes et ne pas dépendre de la date du jour.
- Les tests de propriété doivent vérifier des invariants mathématiques, pas seulement des bornes triviales.
- Les résultats simulés doivent rester explicitement identifiables.
- La provenance doit distinguer la source, la date de récupération, la simulation et tout fallback appliqué.
- Les changements de code et les changements de contrat doivent être séparés en PR lorsque cela rend la revue plus sûre.
- Une modification partagée de `_sources`, `_utils`, `config`, `cache` ou `_http` doit inventorier et tester ses consommateurs non météo.
- Les PR de modifications métier météo doivent prévoir une revue spécialisée des formules et seuils.
- Les documents techniques de v2.0.0 et les docstrings de code seront rédigés en anglais conformément à ADR-0006. Les plans de pilotage de cette refactorisation peuvent rester en français.

## 17. Première séquence de commandes

Après synchronisation de la branche et activation de `.kadi_venv` :

```bash
# 1. Contexte Git et environnement
git status --short
git branch --show-current
git rev-parse HEAD
git log -1 --oneline --decorate
python --version
uv --version
uv lock --check

# 2. Inventaire statique des fichiers
find kadi/weather -maxdepth 1 -type f -print | sort
find tests/weather -maxdepth 1 -type f -print | sort

# 3. Baseline Ruff et formatage, sans correction
.kadi_venv/bin/ruff check kadi/weather kadi/_sources kadi/_utils
.kadi_venv/bin/ruff format --check kadi/weather kadi/_sources kadi/_utils

# 4. Baseline mypy sous configuration actuelle
.kadi_venv/bin/mypy --no-incremental kadi/weather

# 5. Suite météo historique
.kadi_venv/bin/python -m pytest tests/weather -q --tb=short
.kadi_venv/bin/python -m pytest tests/weather --collect-only -q

# 6. Couverture météo ciblée
.kadi_venv/bin/python -m pytest tests/weather -q \
  --cov=kadi.weather --cov-branch --cov-report=term-missing

# 7. Contrats d'architecture
.kadi_venv/bin/lint-imports
```

Les commandes de mypy strict temporaire, des tests réseau et de performance doivent être documentées séparément dans le rapport, avec leur configuration exacte.

## 18. Rapport de clôture T0 - fusionné (PR #350, `7aed7d1`)

| Élément | Résultat |
|---|---|
| SHA audité | `ec0af4ad459c4cd08ce191d9972d6f1e1fa05c49` (`ec0af4a`, fusion PR #349) |
| Branche et PR de fusion | `docs/phase4-t0-weather-audit`, [PR #350](https://github.com/delsDin/kadipy/pull/350) fusionnée dans `refactor/v2.0.0` au SHA `7aed7d171139f101c620475fd98fade70702b8ae` (`7aed7d1`) |
| Environnement `.kadi_venv` | `Python 3.14.4`, `uv 0.11.16` (`uv lock --check` : 93 paquets), `pytest 9.2.0`, `ruff 0.17.7`, `mypy 2.4.1`, `import-linter 2.17`, `coverage 7.18.0` |
| Fichiers météo inventoriés | 7 modules Python (`3 530` lignes) + `README.md` (`docs/audit/phase-4/weather-api-inventory.md`) |
| Nombre de tests collectés | `131` tests dans `12` fichiers de `tests/weather/` (`0` marqueur `requirement`/`use_case`) |
| Résultat tests hors réseau | `131 passed, 193 warnings in 2,13 s` (`tests/weather/`) ; suite globale `-m "not integration"` : `1130 passed, 1 skipped, 4 deselected in 61,53 s` |
| Ruff lint | `155` erreurs dans `kadi/weather/` (`138` auto-corrigibles) + `83` dans `kadi/_sources` et `kadi/_utils` (`238` au total) ; 4 fonctions `C901 > 10` |
| Ruff format | `7/7` fichiers `kadi/weather/` à reformater (`15/16` sur `weather` + `_sources` + `_utils`, seul `kadi/_utils/__init__.py` formaté) |
| Mypy actuel | `0` erreur (masqué par override transitoire `ignore_errors = true` dans `pyproject.toml`) |
| Mypy strict temporaire | `76` erreurs dans `kadi/weather/` (`follow_imports=silent`), `94` au total avec `18` erreurs dans les dépendances legacy (`follow_imports=normal`) |
| Import-linter | `5 kept, 0 broken` (`43` fichiers, `85` dépendances) |
| Couverture lignes | `70,69 %` sur `kadi/weather/` (`1 068` stmts / `313` miss) ; global `kadi/` : `88,10 %` |
| Couverture branches | `68,18 %` combiné lignes+branches sur `kadi/weather/` (`274` branches / `56` partielles ; `phenology.py` `53,75 %`, `cessation()` et `runoff_cn()` à `0 %`, `open_meteo.py` `15,69 %`) ; global `kadi/` : `87,23 %` |
| Résultats réseau Open-Meteo | Sonde T0 (`2026-12-27T02:28:30Z`) : forecast `HTTP 200` (`1 012,2 ms`), archive `HTTP 200` (`800,8 ms`) ; CI `9613edc` : `PASS` |
| Résultats réseau CHIRPS | Sonde T0 : `HTTP 404` sur 5/5 URLs testées sous `CHIRPS_BASE_URL` (`796,8` à `1 592,9 ms`) ; CI `9613edc` : `FAIL` (timeouts `> 60 s` et `HTTP 403`) |
| Résultats réseau SoilGrids | Sonde T0 : `HTTP 200` (`9 151,6 ms`, JSON `wrb_class_name` valide, forte latence) |
| Performance / mémoire | `import kadi` `45,13 ms`, `import kadi.weather` `1 402,38 ms`, `Weather()` `789,16 ms` (crée `~/.kadi/cache.db`) ; `water_balance` 10 ans : `32,05 ms` (`914 KiB`) ; `onset`/`cessation` 30 ans : `2,67` à `6,88 ms` ; `hurst` 30 ans : `229,79 ms` |
| Décision D6 | Dossier préparé (`docs/audit/phase-4/t0-audit-initial.md`, section 13.1 : options `D6-A`/`D6-B`/`D6-C`) ; décision mainteneur + agronome à consigner |
| DE-1 / DE-2 / DE-6 | Caractérisées avec écarts critiques (Lomé dans les deux bbox `DE-1`, classes SPI `DE-2`, pondération `70/30` `DE-6`) ; validations attendues en T1 |
| QU-1 / QU-4 | Cadrage et contraintes consignés ; consultations et décisions attendues en T1 |
| Réserves Phase 3 | `G4` / `DE-3`, `QU-5`, `SPEC-006` maintenues explicitement ouvertes ; `kadi.weather` conservé à `not_started` |
| Revue mainteneur | Approuvée et fusionnée dans `refactor/v2.0.0` (PR #350, SHA `7aed7d171139f101c620475fd98fade70702b8ae`) |
| Autorisation du premier lot fonctionnel | Non accordée (T0 clôturé ; démarrage des lots fonctionnels toujours conditionné par la résolution explicite de `D6` et des décisions T1) |

**T0 est clôturé et accepté via la PR #350 (`7aed7d1`). La fusion de T0 ne clôt aucune porte ni réserve (`D6`, `DE-1`, `DE-2`, `DE-6`, `QU-1`, `QU-4`, ainsi que `G4`/`DE-3`, `QU-5`, `SPEC-006` et `D7`) ; le lot T1 reste préalable à toute réécriture fonctionnelle.**

---

## Découpage indicatif des lots après T0

Ce découpage est une proposition à confirmer après l'audit et les décisions préalables. Il ne constitue pas une autorisation anticipée de démarrer les lots.

| Lot indicatif | Périmètre | Dépendances principales |
|---|---|---|
| T1 | Décisions, contrats météo, types de résultats et provenance | D6, DE-1, DE-2, DE-6, QU-4 |
| T2 | `Location` et validation géographique | DE-1, DE-2, source cartographique |
| T3 | Fournisseurs et transport météo | D6, `kadi._http`, erreurs et protocoles |
| T4 | Cache, normalisation et fusion des séries | `kadi.cache`, contrats de provenance, TTL |
| T5 | Phénologie et croissance | Oracles saisonniers, DE-2 et paramètres GDD validés |
| T6 | Hydrologie et paramètres de sol | Oracles FAO-56, données SoilGrids et références de sols |
| T7 | Sécheresse et probabilité de pluie | DE-2, DE-6, oracles SPI / Markov / Hurst |
| T8 | Façade `Weather`, simulation et API racine | Types de résultats, `RainForecast`, CC-05, CC-07 |
| T9 | Intégration UC-2 / UC-3 / UC-6 / UC-8, couverture et audit final | Tous les lots précédents et exigences approuvées |

**Règle finale :** aucune migration ne doit transformer une hypothèse scientifique, un fallback technique ou une donnée simulée en valeur de référence silencieuse.
