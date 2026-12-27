# T1 - Décisions scientifiques, architecture et contrats de `kadi.weather`

| Champ | Valeur |
|---|---|
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| Phase | 4 - Agroclimatologie et météo |
| Lot | T1 - Décisions scientifiques, architecture et contrats |
| Environnement de référence | `.kadi_venv` |
| Statut | Fusionné dans `refactor/v2.0.0` (PR #352, SHA `c75576b329f77e2ebc60da27a4deb234ff1d679d`) ; raffinement de nomenclature API publique suivi sur `docs/phase4-weather-api-naming-refinement` ; `DC-WE-01` à `DC-WE-05` non ouvertes/non appliquées (portes avant T2/T3/T5/T7/T8) |
| Type de travail | Analyse, consultation, décisions et documentation ; aucune réécriture fonctionnelle |
| Branche de travail | `docs/phase4-t1-decisions-contracts` (créée depuis `38acd477c559afd7a0d612099da29f903b727342`) |
| Livrable principal | `docs/process/phase-4/02-plan-t1-decisions-scientifiques-architecture-contrats-kadi-weather.md` |
| Contrat météo à produire | `docs/specifications/contracts/weather-contracts.md` |
| Références principales | `docs/process/phase-4/00-phase-4-kadi-weather-plan.md`, `docs/audit/phase-4/t0-audit-initial.md`, `weather-api-inventory.md`, `weather-dependency-map.md`, `weather-requirements-tests-matrix.csv`, `docs/specifications/EXIGENCE.md`, `REACTORISATION.md`, `USE-CASE.md`, `CORE-CONTRACTS.md`, `docs/audit/specifications/decision-register.md`, ADR-0001 à ADR-0009 |

> **Règle de gouvernance :** T1 prépare et fait approuver les décisions requises avant tout lot fonctionnel météo. Une option documentée, une recommandation technique ou une consultation non confirmée ne vaut pas approbation. `D6` demeure une porte d'entrée bloquante : tant qu'elle n'est pas explicitement tranchée par le mainteneur, aucun lot fonctionnel de la Phase 4 ne commence. T1 ne modifie pas le comportement de production.

## 1. Objectif et résultat attendu

T1 transforme les constats de l'audit T0 en décisions vérifiables et en contrats stables pour la future API `kadi.weather` v2.0.0.

Le lot doit permettre de répondre, avec des preuves et des responsables identifiés, aux questions suivantes :

1. Quelle place donner à CHIRPS et aux dépendances géospatiales dans l'installation de base et dans les extras ?
2. Quelle géométrie définit réellement la zone d'étude du Bénin ?
3. Quelles règles scientifiques définissent les zones agroclimatiques, les régimes pluviométriques et les classes SPI ?
4. Comment calculer et calibrer une probabilité de pluie sur les horizons J+1 à J+7 ?
5. Quel format doit prendre la fiche de localité UC-6 ?
6. Dans quelles conditions et pour quels acteurs le mode de simulation UC-8 est-il exposé ?
7. Quels sont les noms publics, signatures, types de retour, unités, erreurs, règles de provenance et garanties d'effets de bord de l'API météo v2 ?

À la sortie de T1, les décisions approuvées doivent être traçables dans le registre, les ADR nécessaires doivent être rédigés, les contrats météo doivent être formalisés et les critères de vérification doivent être suffisamment précis pour préparer les lots T2 à T8.

T1 n'a pas pour objectif de rendre `kadi.weather` fonctionnel. Il ne constitue ni une migration du code historique, ni une correction des anomalies P1 relevées en T0.

## 2. État d'entrée et faits établis par T0

### 2.1 État documentaire de référence

- Le T0 est fusionné dans `refactor/v2.0.0` par la PR #350, au merge commit `7aed7d171139f101c620475fd98fade70702b8ae`.
- Le rapport d'audit et ses annexes sont disponibles sous `docs/audit/phase-4/`.
- La matrice T0 couvre 70 exigences : 50 `FR-WE-*`, 1 `FR-MA-39`, 13 `CC-*` et 6 `FR-X-*`.
- Le bilan T0 de cette matrice est : 0 `verified`, 30 `partial`, 26 `missing`, 5 `ambiguous` et 9 `blocked`.
- Le module historique reste enregistré `not_started` dans le registre de migration. La fusion documentaire de T0 ne vaut pas validation de la migration.
- `EXIGENCE.md`, les oracles gelés et les fichiers de production n'ont pas été modifiés par T0.

### 2.2 Constats scientifiques et techniques à traiter

| Sujet | Constat de T0 | Conséquence pour T1 |
|---|---|---|
| CHIRPS | Les cinq sondes T0 sur les URL testées ont retourné HTTP 404 ; la CI réseau a aussi observé HTTP 403 et des délais supérieurs à 60 secondes. Le chemin historique télécharge un raster par jour. | Vérifier à nouveau les points d'accès et formats officiels avant de retenir une option qui dépend de CHIRPS. Chiffrer le coût d'installation et le coût d'accès. |
| Dépendances géospatiales | L'empreinte mesurée de la pile géospatiale est d'environ 196,3 MiB. `xarray`, `netCDF4` et `shapely` sont encore dans les dépendances de base ; `rioxarray` et `rasterio` sont dans l'extra `geospatial`. | Décider de l'extra final et de la répartition base/optionnelle. ADR-0009 ne ferme pas `D6`. |
| Limites d'étude | La bbox actuelle et la bbox rectangulaire proposée acceptent toutes deux Lomé. | Évaluer une limite administrative polygonale ou justifier explicitement une bbox avec ses limites connues. |
| Zones agroclimatiques | Les seuils 7,5° N et 9,0° N, ainsi que le régime de la zone centrale, demandent une validation scientifique. | Établir la source climatologique, les seuils et les conventions de frontière. |
| SPI | Le projet propose une agrégation en cinq catégories inspirée de McKee et al. (1993), dont la classification originale distingue sept catégories. Le code historique classe mal la zone normale et omet la classe extrême. | Faire valider la nomenclature, les intervalles exacts et l'algorithme d'agrégation sans modifier la spécification approuvée par simple interprétation. |
| Probabilité de pluie | La formule historique utilise une pondération 70/30 entre un terme de prévision et Markov, sans calibration par horizon. | Définir la variable cible, les seuils de pluie, les données de calibration et les métriques avant de choisir les poids. |
| ET0 Penman-Monteith | La formule historique diffère de FAO-56 Exemple 18 : 3,6324 mm/j contre 3,9 mm/j, notamment en raison de simplifications dans le rayonnement net et d'une altitude fixée. | Conserver ce point comme anomalie à corriger dans T6 ; T1 doit fixer la référence scientifique et le protocole de comparaison, pas réécrire la formule. |
| SPI 3 mois | Le calcul historique utilise une fenêtre journalière de `window * 30` jours et présente un écart de 0,0457 sur l'oracle T0. | Préciser la définition calendaire de l'agrégation mensuelle et l'oracle indépendant attendu pour T7. |
| Sols et cultures | Des paramètres de sol et de culture présentent des écarts avec les références existantes ou une provenance insuffisante. | Définir les exigences de provenance et d'acceptation. Ne pas créer de tables de cultures/contenants bloquées par G4 / DE-3. |
| Effets de bord | `Weather()` crée actuellement `~/.kadi/cache.db` ; l'accès SoilGrids est différé jusqu'à l'initialisation de l'hydrologie. | Formaliser précisément l'absence d'I/O dans le constructeur, distincte de l'absence d'I/O à l'import (`CC-07`). |
| Contrat intermodules | `Weather` ne satisfait pas encore `kadi._types.RainForecast` et retourne un dictionnaire historique. | Figurer les signatures et le type de retour qui doivent permettre à `kadi.market` de consommer le protocole sans dépendance circulaire. |

Les résultats réseau T0 sont des observations datées, pas une garantie de disponibilité future. Les vérifications T1 doivent conserver l'horodatage, l'URL testée, la réponse et l'environnement utilisé.

## 3. Périmètre de T1

### 3.1 Inclus

- Décision d'architecture `D6` sur CHIRPS et les dépendances géospatiales.
- Décisions scientifiques et métier `DE-1`, `DE-2` et `DE-6`.
- Questions produit `QU-1` et `QU-4`.
- Formalisation des contrats publics et internes de `kadi.weather`.
- Clarification des noms d'API v2 déjà ciblés dans `FR-WE-71`.
- Définition du schéma de provenance météo, des unités, des dates, des erreurs et des effets de bord.
- Définition des sources acceptables et des exigences de version/licence pour les paramètres scientifiques et les données de référence météo.
- Préparation d'oracles scientifiques indépendants et de leurs protocoles de comparaison, sans modifier les oracles historiques gelés.
- Mise à jour contrôlée du registre des décisions et des documents de planification concernés, après validation du mainteneur.

### 3.2 Exclus

- Toute modification de `kadi/weather/` et des autres modules de production.
- Toute implémentation de fournisseur, algorithme, classe de résultat ou façade `Weather`.
- Toute modification de `pyproject.toml`, `uv.lock` ou installation de dépendances dans le but de déplacer les extras. Ces changements relèvent des lots d'implémentation autorisés après la décision `D6`.
- Toute modification de `EXIGENCE.md`, `USE-CASE.md` ou d'un oracle gelé sans demande de changement (DC) et approbation explicite.
- La résolution de `G4 / DE-3`, `QU-5` et `SPEC-006`.
- La résolution de `D7`, qui relève de la Phase 5 (`kadi.market`).
- La migration fonctionnelle de `kadi.weather`, même si une décision locale paraît techniquement évidente.

### 3.3 Règle de gestion des changements de spécification

`EXIGENCE.md`, `REACTORISATION.md` et `USE-CASE.md` sont des documents approuvés. Si l'analyse T1 révèle qu'une exigence est incompatible avec les preuves ou avec une décision proposée :

1. consigner l'écart et les exigences concernées ;
2. rédiger une demande de changement décrivant le problème, les options et les impacts ;
3. attendre l'approbation du mainteneur et, si nécessaire, de l'expert métier/scientifique ;
4. mettre à jour les documents normatifs et les matrices de traçabilité dans une modification distincte ou clairement isolée ;
5. conserver l'historique de la décision et la justification.

Aucune modification normative ne doit être glissée dans un simple document de contrat pour contourner ce processus.

## 4. Gouvernance, rôles et preuves

| Rôle | Responsabilité dans T1 | Pouvoir de décision |
|---|---|---|
| Mainteneur | Prépare les options, contrôle la cohérence avec l'architecture v2, accepte ou rejette les arbitrages et les contrats. | Approbation finale des décisions et des ADR. |
| Agronome / expert climat | Valide les zones agroclimatiques, les méthodes de saison, les classes SPI et les hypothèses de probabilité de pluie. | Avis scientifique documenté ; ne remplace pas l'approbation du mainteneur. |
| Géomaticien | Évalue les limites administratives, les géométries, le CRS, les sources et les licences. | Avis technique sur `DE-1` et `D6`. |
| Conseiller de terrain | Décrit les besoins d'utilisation, de consultation et d'impression de la fiche UC-6. | Avis utilisateur pour `QU-1`. |
| Formateur / responsable d'usage | Définit les contextes de formation, démonstration et exposition des données simulées. | Avis utilisateur pour `QU-4`. |
| Responsable de données / mainteneur | Vérifie la provenance, la version, la reproductibilité et les conditions de redistribution. | Validation documentaire des sources et des jeux d'oracle. |

### 4.1 Niveaux de preuve

Chaque décision doit distinguer explicitement :

- **Fait vérifié** : observation reproductible, source officielle ou test indépendant ;
- **Référence normative** : standard, publication scientifique, documentation officielle ou licence ;
- **Hypothèse** : proposition à vérifier, non utilisable comme valeur par défaut ;
- **Avis expert** : avis attribué, daté, avec rôle et périmètre ;
- **Décision** : option formellement acceptée par le mainteneur ;
- **Réserve** : point non résolu, avec blocage, propriétaire et condition de réexamen.

Une source web seule ne suffit pas à prouver qu'un paramètre est scientifiquement pertinent pour le Bénin. Une source scientifique seule ne suffit pas à prouver qu'un jeu de données est redistribuable dans le paquet. Les deux dimensions doivent être documentées séparément.

### 4.2 Fiche obligatoire pour chaque décision

Chaque fiche `D6`, `DE-1`, `DE-2`, `DE-6`, `QU-1` et `QU-4` contient au minimum :

- identifiant, intitulé, statut et date de revue ;
- décideur et experts consultés (ou consultation non réalisée) ;
- exigences, cas d'utilisation et modules impactés ;
- faits T0/T1, références vérifiables et limites des preuves ;
- options réalistes, avantages, coûts, risques et critères de comparaison ;
- option retenue ou statut explicitement reporté ;
- justification et conséquences techniques/métier ;
- tests, oracles et critères qui devront vérifier la décision ;
- dépendances, réserves, propriétaire et condition de réexamen ;
- liens vers ADR, demande de changement et fichiers modifiés.

## 5. Déroulement détaillé

## T1.0 - Initialisation et contrôle du dossier d'entrée

**Objectif :** vérifier que les documents et les preuves T0 servant de base sont ceux effectivement fusionnés dans la branche cible.

### Actions

- [x] Vérifier le merge commit #350 (`7aed7d171139f101c620475fd98fade70702b8ae`, suivi de la synchronisation PR #351 `38acd477c559afd7a0d612099da29f903b727342`) et la présence des quatre annexes d'audit sous `docs/audit/phase-4/` (`t0-audit-initial.md`, `weather-api-inventory.md`, `weather-dependency-map.md`, `weather-requirements-tests-matrix.csv`).
- [x] Vérifier l'état courant du registre de migration (`docs/audit/quality/module-migration-registry.json`) : `kadi.weather` est confirmé `not_started` (`kadi.core` et `kadi.io` : `quality_validated` ; `kadi.processing` : `in_progress` ; `kadi.market` : `not_started`).
- [x] Vérifier l'état des décisions `D6`, `DE-1`, `DE-2`, `DE-6`, `QU-1` et `QU-4` dans `docs/audit/specifications/decision-register.md` : toutes confirmées `open` avec décideur (`Mainteneur`) et experts désignés.
- [x] Vérifier que les réserves historiques `G4 / DE-3`, `QU-5`, `SPEC-006` (`CC-01`, `CC-02`, `FR-DA-30`, `FR-MA-07` à clarifier) et `D7` sont toujours visibles et ouvertes.
- [x] Vérifier les exigences `FR-WE-*` (50), `FR-MA-39` (1), `CC-*` (13) et `FR-X-*` (6) dans `docs/audit/phase-4/weather-requirements-tests-matrix.csv` (70 lignes : `30` `partial`, `26` `missing`, `9` `blocked`, `5` `ambiguous`, `0` `verified`).
- [x] Vérifier l'existence et les signatures des contrats partagés dans `kadi/_types.py` : `ProvenanceEntry(source, simulated, fetched_at_utc)`, `RainProbabilityResult(tomorrow, days, simulated, input_provenance)` et `RainForecast.rain_probability(days: int = 1) -> RainProbabilityResult` (`@runtime_checkable`).
- [x] Créer la branche documentaire dédiée `docs/phase4-t1-decisions-contracts` depuis `38acd477c559afd7a0d612099da29f903b727342`, sans cherry-pick ni modification du code de production (`uv lock --check` OK sur 93 paquets, `lint-imports` 5/5 `KEPT`, prochain ADR libre : `ADR-0010`).

### Critères de sortie

- Les sources d'entrée sont reliées à un commit identifié.
- Les décisions ouvertes ont un propriétaire et une liste d'exigences impactées.
- Aucune réserve héritée n'a été fermée par erreur.

## T1.1 - Décision D6 : CHIRPS et architecture géospatiale

**Objectif :** décider de la place de CHIRPS, de l'extra géospatial et des dépendances associées sans compromettre l'installation de base.

### Éléments à examiner

1. **Disponibilité réelle de CHIRPS** : vérifier les domaines, chemins, formats et conventions d'accès officiels actuellement documentés ; distinguer les endpoints historiques, les produits archivés et les éventuels formats agrégés annuels/mensuels.
2. **Conditions d'utilisation** : identifier les conditions de redistribution, d'accès, d'attribution et les éventuelles restrictions d'usage.
3. **Granularité et coût réseau** : comparer un téléchargement quotidien à un produit annuel/mensuel, le nombre de requêtes, le volume, la latence, la reprise après échec et la possibilité de cache local.
4. **Qualité scientifique** : documenter la nature de la mesure, la résolution spatiale/temporelle, la période couverte, le délai de publication, la validation régionale disponible et les limites en Afrique de l'Ouest.
5. **Architecture Python** : déterminer le besoin effectif de `xarray`, `netCDF4`, `shapely`, `rioxarray` et `rasterio` pour les fonctionnalités effectivement promises.
6. **SoilGrids** : séparer son usage de celui de CHIRPS. Vérifier ses dépendances réelles, son cache, les règles de repli, la latence et si son usage justifie un extra distinct ou partagé.
7. **Comportement sans extra** : fixer l'erreur attendue (`ConfigurationError` avec la clé et l'extra), le moment de l'import optionnel et les tests d'absence des dépendances.
8. **Comportement source indisponible** : appliquer `CC-01` ; aucun repli silencieux vers Open-Meteo, aucune pluie synthétique, aucun zéro implicite.

### Options minimales à comparer

| Option | Description | Avantages attendus | Risques / coûts à vérifier |
|---|---|---|---|
| `D6-A` | Conserver CHIRPS derrière un extra unifié `geo`, après validation d'un endpoint et d'un format fiables ; déplacer toute la pile géospatiale réellement nécessaire dans cet extra. | Conserve une source satellitaire complémentaire et réduit les dépendances de base. | Disponibilité CHC, maintenance d'un fournisseur externe, poids de l'extra, coût du téléchargement et évolution des formats. |
| `D6-B` | Retirer CHIRPS de la v2.0.0 et s'appuyer sur Open-Meteo Archive pour l'historique météo ; déplacer dans `geo` uniquement les dépendances encore nécessaires à NetCDF/géométrie. | Réduit la complexité du fournisseur et évite la dépendance raster CHIRPS. | Perte d'une source pluviométrique complémentaire ; impact sur `FR-WE-12`, `FR-WE-13` et `FR-WE-23` à faire approuver. |
| `D6-C` | Garder Open-Meteo comme source par défaut et CHIRPS comme fournisseur explicitement demandé, optionnel, derrière `geo`, sans fallback silencieux. | Préserve l'option CHIRPS sans pénaliser l'installation et les parcours standards. | N'est acceptable que si l'endpoint et le format sont réellement exploitables ; complexité de fusion, cache et provenance. |

Aucune option ne doit être présélectionnée uniquement parce qu'elle conserve le code historique.

### Matrice de décision obligatoire

Évaluer au minimum : disponibilité vérifiée, qualité scientifique, coût d'installation de base, taille de l'extra, coût réseau, résilience, reproductibilité, cache, sécurité HTTPS, effort de maintenance, couverture de tests avec/sans extra, impact sur l'API et le périmètre de `FR-WE-12/13/23`.

### Livrables

- Fiche de décision `D6` mise à jour dans le registre.
- `ADR-0010` ou prochain numéro libre confirmé dans `docs/adr/README.md`, décrivant le choix final et les conséquences sur les dépendances.
- Tableau des extras : dépendance, fonctionnalité qui l'exige, import paresseux, erreur sans extra, tests attendus.
- Références et preuves des endpoints/produits, datées et reproductibles.

### Critères de sortie

- Le mainteneur a explicitement approuvé une option ou a explicitement reporté la décision avec une condition de sortie.
- Le nom définitif de l'extra et la répartition base/optionnelle sont non ambigus.
- Le besoin de `rioxarray`/`rasterio` est prouvé ou leur maintien est rejeté.
- Aucun point d'accès CHIRPS non vérifié n'est présenté comme opérationnel.
- Les exigences à modifier, si nécessaire, font l'objet d'une demande de changement ; elles ne sont pas réécrites implicitement.

**Blocage :** si `D6` reste `open`, les lots fonctionnels T2 à T8 restent interdits. Les travaux documentaires et les consultations peuvent continuer.

## T1.2 - Décision DE-1 : géométrie de la zone d'étude du Bénin

**Objectif :** définir une règle de validation géographique non ambiguë et testable.

### Questions à résoudre

- La zone d'étude correspond-elle au territoire administratif national ou à une zone opérationnelle agricole plus restreinte ?
- Quelle source primaire ou institutionnelle fournit la limite : organisme national compétent, jeu officiel de limites administratives ou source internationale de repli ?
- La géométrie retenue est-elle un polygone ou une bbox ? Si une bbox est retenue, quel est le risque connu d'accepter des localités situées hors du Bénin ?
- Quel niveau administratif et quelle version géographique sont utilisés ?
- Quel CRS est attendu (WGS84 / EPSG:4326) et quel ordre de coordonnées est imposé (`longitude`, `latitude`) ?
- Comment traiter les frontières, les enclaves, les îles éventuelles, les valeurs exactement sur une frontière et les coordonnées imprécises ?
- La géométrie est-elle embarquée dans le paquet, fournie par un extra ou injectée par l'utilisateur ?
- Quelle licence autorise la redistribution du fichier dans le dépôt et le paquet ?

### Protocole d'évaluation

1. Rechercher au moins une source officielle nationale et une source de comparaison reconnue.
2. Conserver pour chaque candidate : organisation, titre, URL/référence, date/version, niveau administratif, CRS, licence, résolution et méthode de téléchargement.
3. Comparer les géométries à des localités de contrôle situées à l'intérieur, à l'extérieur et sur les frontières du Bénin.
4. Inclure Lomé comme cas négatif explicite, ainsi que des points frontaliers du Togo, du Niger, du Burkina Faso et du Nigeria.
5. Mesurer les divergences entre sources et demander un avis au géomaticien si elles affectent les limites.
6. Définir une règle géométrique exacte : `covers` ou `contains`, gestion des points frontière et tolérance éventuelle.
7. Définir le comportement lorsque la géométrie n'est pas disponible ou que la source n'est pas chargée.

### Livrables

- Fiche `DE-1` avec la source, la version, la licence et la règle spatiale.
- Référence de données géographiques candidate et protocole de gel ; le fichier de données lui-même ne sera ajouté qu'après validation de licence et approbation.
- Cas de test géographiques attendus : point intérieur, extérieur, frontière, Lomé, coordonnées invalides, NaN/inf et ordre lat/lon inversé.

### Critères de sortie

- Une source et sa licence sont validées, ou la décision est explicitement reportée.
- La règle d'inclusion/exclusion est testable sans ambiguïté.
- Les implications de dépendances (`shapely`/`geo`) sont cohérentes avec `D6`.
- Aucun polygone approximatif ou fichier GADM n'est présenté comme limite officielle sans preuve d'autorité.

## T1.3 - Décision DE-2 : zonage agroclimatique, régimes et SPI

**Objectif :** figer les conventions scientifiques qui influencent la localisation, la phénologie et l'interprétation de la sécheresse.

### A. Seuils de latitude et régimes pluviométriques

- Vérifier la justification agronomique/climatologique des seuils 7,5° N et 9,0° N à partir de références pertinentes pour le Bénin et l'Afrique de l'Ouest.
- Confirmer la définition des zones `south`, `centre` et `north` et l'affectation exacte des points situés à 7,5° N et 9,0° N.
- Confirmer le régime `bimodal` ou `unimodal` par zone et décider si la zone centrale est décrite par un régime `hybrid` dans l'API ou si elle conserve une seule catégorie canonique.
- Distinguer un zonage géographique statique d'une classification calculée à partir d'une climatologie observée. Ne pas mélanger les deux sans contrat explicite.
- Fixer la période de référence climatologique, la résolution, les critères de suffisance des données et la manière de signaler une zone incertaine.

### B. Début et fin de saison

- Documenter précisément les variantes de Sivakumar et Walter-Anyadike retenues, leurs paramètres, leur domaine d'application, leur fenêtre de recherche et leurs limites.
- Définir les règles pour une saison absente, une année incomplète, une série sèche, une année bissextile et une saison qui franchit le changement d'année.
- Définir les conditions d'identification de deux saisons dans le régime bimodal et l'ordre de retour des saisons.
- Fixer la règle `cessation >= onset` pour une même saison et la définition de `duration_days`.
- Définir la signification de `reliable=False` sous 30 années de données, sans transformer un résultat exploratoire en résultat climatologique fiable.

### C. Classes SPI

La décision doit distinguer explicitement la classification historique à sept catégories de McKee et al. (1993) et l'agrégation en cinq catégories envisagée dans `FR-WE-62`. Le document ne doit pas attribuer les cinq catégories directement à McKee.

La proposition actuelle à faire valider est :

| Classe du projet | Intervalle candidat | Interprétation |
|---|---:|---|
| `wet` | `SPI >= 1.0` | Conditions humides |
| `normal` | `-1.0 <= SPI < 1.0` | Conditions proches de la normale |
| `moderate` | `-1.5 <= SPI < -1.0` | Sécheresse modérée |
| `severe` | `-2.0 <= SPI < -1.5` | Sécheresse sévère |
| `extreme` | `SPI < -2.0` | Sécheresse extrême |

L'expert doit confirmer : les bornes, la convention semi-ouverte, les noms anglais publics, la manière de traiter `SPI = -1`, `-1.5`, `-2`, `1`, les valeurs non finies et la possibilité de conserver une classe humide unique dans le produit.

### D. Méthode statistique SPI à spécifier

Même si les détails d'implémentation appartiennent à T7, T1 doit fixer les éléments scientifiques déterminants :

- définition de l'échelle (1, 3, 6, 12 mois) et regroupement des précipitations par mois calendaire ;
- traitement des mois incomplets et des valeurs manquantes ;
- distribution retenue et méthode d'estimation des paramètres ;
- correction de la probabilité des cumuls nuls ;
- taille minimale d'échantillon, en cohérence avec le minimum actuel proposé de 30 fenêtres et au moins 10 cumuls positifs ;
- période de référence et conditions d'utilisation d'une climatologie glissante ou fixe ;
- tolérances de comparaison à l'oracle et conditions de convergence numérique.

### Sources et validation

Privilégier les publications scientifiques originales, les guides techniques reconnus (notamment les références WMO pour SPI et les méthodes de caractérisation des saisons) et les études régionales dont la méthode et le jeu de données sont décrits. Chaque seuil ou formule doit renvoyer à une référence précise, pas seulement à une page secondaire.

### Livrables

- Fiche `DE-2` validée ou explicitement reportée.
- Tableau des seuils et règles frontière.
- Note méthodologique pour onset/cessation, GDD et SPI, avec les méthodes qui seront implémentées et les paramètres qui restent configurables.
- Plan des oracles synthétiques indépendants : zone unimodale, zone bimodale, saison absente, saison qui traverse une année, séries de 29/30 ans, classes SPI aux frontières et série SPI mensuelle.
- Proposition de demande de changement si les preuves imposent une modification d'une exigence approuvée.

### Critères de sortie

- Les seuils et intervalles sont exacts, complets et signés par l'expert requis.
- La règle de la zone centrale et des frontières de latitude est déterministe.
- Les cinq catégories du projet sont explicitement décrites comme une agrégation propre au projet, si cette option est retenue.
- Les méthodes et les critères de fiabilité disposent de sources et d'oracles à construire.

## T1.4 - Décision DE-6 : probabilité de pluie J+1 à J+7

**Objectif :** remplacer une pondération heuristique non validée par un contrat scientifique explicite et mesurable.

### Définitions à fixer avant tout calcul

- Événement cible : pluie observée supérieure ou égale à un seuil `min_mm` sur une journée, avec unité et intervalle d'observation définis.
- Horizon : probabilité pour chaque échéance de J+1 à J+7, et signification exacte du paramètre `days`.
- Prévision : variable Open-Meteo native utilisée (par exemple probabilité de précipitation, ou quantité prévue), unité, fournisseur, version de modèle et échéance de validité.
- Markov : définition des états sec/humide, seuil de transition, fenêtre historique, taille minimale d'échantillon et traitement des observations manquantes.
- Sortie : probabilité dans `[0, 1]`, horizon, date d'émission, période de validité, confiance et provenance.
- Indisponibilité : aucune pondération de repli implicite `0.5/0.5` ; définir l'erreur ou le résultat partiel conforme à `CC-01` et `CC-02`.

### Stratégie de calibration à évaluer

Comparer au minimum :

1. la pondération heuristique 70/30, uniquement comme baseline à évaluer ;
2. la prévision native seule ;
3. Markov seul ;
4. une combinaison pondérée calibrée par horizon ;
5. une combinaison qui n'utilise que les sources réellement disponibles, si cette option est scientifiquement et contractuellement acceptable.

### Protocole expérimental obligatoire

- Définir un jeu d'observations et de prévisions appariées sur une période et des localités représentatives.
- Séparer apprentissage/calibration et évaluation chronologiquement afin d'éviter toute fuite temporelle.
- Évaluer séparément J+1, J+2, ..., J+7.
- Comparer les modèles avec au minimum le score de Brier et une mesure de calibration ; ajouter log-loss et discrimination si le volume de données le permet.
- Rapporter taille d'échantillon, taux de base, intervalles d'incertitude et performance par zone/saison si la couverture le permet.
- Évaluer le seuil de pluie candidat et justifier son usage agronomique ; ne pas le choisir seulement pour optimiser un score statistique.
- Fixer les critères d'acceptation avant de regarder les résultats finaux.
- Versionner le jeu de données, le code de préparation, les paramètres et le rapport.

Si les données appariées sont insuffisantes, ne pas conclure que 70/30 est validé. La décision doit alors conserver un statut `open` ou approuver une méthode provisoire explicitement marquée expérimentale, avec interdiction de la présenter comme calibrée.

### Livrables

- Fiche `DE-6` avec protocole, résultats et décision par horizon.
- Rapport de calibration reproductible, ou justification écrite du report faute de données.
- Contrat de `rain_probability` aligné sur `RainForecast` et `RainProbabilityResult`.
- Critères de tests pour les horizons 1 à 7, les données insuffisantes, les sources absentes, les valeurs extrêmes et les probabilités aux bornes.

### Critères de sortie

- La règle retenue possède une justification scientifique et empirique, ou est explicitement provisoire avec limites visibles.
- La signification de `days` et des champs de résultat n'est pas ambiguë.
- Aucun repli silencieux ou pondération non documentée n'est autorisé.

## T1.5 - Question QU-1 : format de la fiche de localité UC-6

**Objectif :** fixer le périmètre du livrable de terrain sans ajouter inutilement des dépendances.

### Consultation

Interroger un conseiller de terrain ou un utilisateur représentatif sur :

- le support de consultation (terminal, tableur, téléphone, impression papier) ;
- les indicateurs indispensables et leur ordre ;
- le besoin de lecture hors ligne ;
- la langue et la lisibilité des dates, unités et valeurs manquantes ;
- le besoin d'une page imprimable et le coût de partage ;
- la nécessité de conserver la provenance, la date de génération et le drapeau `simulated`.

### Options

- `QU-1-A` : CSV et JSON uniquement, alignés sur le périmètre actuel de `FR-X-05`.
- `QU-1-B` : CSV + JSON + HTML imprimable hors ligne.
- `QU-1-C` : CSV + JSON + Markdown ou PDF, après justification des dépendances et de la portabilité.

### Décision à documenter

La fiche doit préciser les indicateurs et la période couverte, les unités, les champs obligatoires, les valeurs absentes, la provenance, le statut de simulation, le format par défaut et le comportement si un indicateur facultatif est indisponible.

Une extension à HTML/PDF/Markdown au-delà des exigences approuvées doit passer par une demande de changement et une validation du périmètre de `FR-X-05`. Ne pas ajouter ReportLab, WeasyPrint ou une autre dépendance avant cette approbation.

### Livrables et critères de sortie

- Fiche `QU-1` avec résultat de consultation et décision du mainteneur.
- Schéma logique de la fiche UC-6 et correspondance avec `FR-X-01` et `FR-X-05`.
- Formats retenus, contraintes hors ligne et exemples de rendu à produire dans un lot ultérieur.

## T1.6 - Question QU-4 : public et contrat du mode simulation UC-8

**Objectif :** définir qui peut utiliser les données simulées et comment empêcher qu'elles soient confondues avec des observations réelles.

### Questions à résoudre

- Les simulations sont-elles disponibles à tous les intégrateurs via un argument explicite ou réservées à la formation/démonstration ?
- Le paramètre est-il porté par `Weather`, par une fabrique dédiée ou par les deux ?
- Une graine (`seed`) est-elle publique et obligatoire pour garantir la reproductibilité ?
- Quelles variables et quels scénarios peuvent être simulés ?
- La simulation doit-elle être strictement hors réseau et hors cache réel ?
- Comment le drapeau est-il propagé dans les résultats agrégés et dans les exports ?
- Quel comportement adopter lorsqu'une entrée réelle et une entrée simulée sont combinées ?
- Les jeux synthétiques doivent-ils être identifiables par un `source` spécifique dans `ProvenanceEntry` ?

### Contrat minimal à évaluer

La proposition du plan directeur `Weather(..., simulated=True, seed=...)` est une option de travail, pas encore un contrat approuvé. Quel que soit le point d'entrée retenu :

- l'activation doit être explicite ; aucune simulation ne peut être déclenchée automatiquement après une panne réseau ;
- le mode simulé doit être déterministe à paramètres et `seed` identiques ;
- les données simulées doivent porter une provenance indiquant la nature synthétique de la source ;
- tout résultat combinant des entrées réelles et simulées doit porter `simulated=True` conformément à `CC-05` ;
- les sorties et exports doivent être clairement marqués ;
- les journaux et rapports ne doivent jamais présenter une simulation comme une mesure observée ;
- le comportement ne doit pas masquer `SourceUnavailableError` pour une requête en mode réel.

### Livrables et critères de sortie

- Fiche `QU-4` avec acteurs autorisés, finalité et décision.
- Contrat de reproductibilité, de graine et de propagation du drapeau.
- Scénarios d'acceptation UC-8 et tests croisés réels/simulés à exécuter en T8.

## T1.7 - Contrats d'API, de données et d'architecture

**Objectif :** transformer les noms et comportements cibles en contrats publics explicites, compatibles avec le noyau KadiPy 2.0.

### A. Surface publique et nommage

Confirmer les noms cibles définis par les exigences, sans conserver de shims de compatibilité v1.x conformément à ADR-0004 :

| API historique observée | Nom cible à contractualiser | Référence |
|---|---|---|
| `Weather.historical` | `Weather.history` | `FR-WE-71` |
| `Weather.gdd` | `Weather.growing_degree_days` | `FR-WE-40`, `FR-WE-71` |
| `Weather.rain_prob` | `Weather.rain_probability` | `FR-WE-66`, `FR-WE-71`, `FR-MA-39` |
| `Risk.markov` | `markov_transitions` ou fonction équivalente approuvée | `FR-WE-63`, `FR-WE-64` |
| `Risk.hurst` | `hurst_exponent` ou fonction équivalente approuvée | `FR-WE-65` |
| `Hydrology.et0_fao56_penman` | `et0_penman_monteith` ou nom cible conforme à la spécification | `FR-WE-51` |

La table finale doit aussi définir `forecast`, `history`, `onset`, `cessation`, `drought`, `water_balance`, `et0_hargreaves` et les autres fonctions publiques prévues. Les noms et signatures doivent être cohérents entre façade, modules propriétaires, documentation et tests.

### B. Contrats des fournisseurs

Pour chaque fournisseur conservé, spécifier :

- interface et dépendances injectées ;
- paramètres de requête et unités demandées ;
- schéma de réponse attendu et validation ;
- erreurs de transport, de protocole, de données et de configuration ;
- délai configurable, retry borné et backoff exponentiel via `kadi._http` ;
- cache, clé, TTL, horloge injectable et invalidation ;
- import optionnel et message `ConfigurationError` le cas échéant ;
- règles de provenance et horodatage UTC ;
- limites du fournisseur, délai de publication et règles de couverture.

`kadi.weather` ne doit pas importer directement des modules de fournisseur historiques après migration. Les dépendances réseau passent par `kadi._http`. Le fournisseur ne contient pas de calcul métier.

### C. Contrats des séries météo

Définir au minimum :

- index temporel quotidien, calendrier et convention de date locale ;
- noms de colonnes avec unités explicites, par exemple `precip_mm`, `temp_min_c`, `temp_max_c`, `temp_mean_c`, `wind_speed_m_s`, `relative_humidity_pct`, `solar_radiation_mj_m2` ;
- types numériques et représentation des valeurs manquantes ;
- validation des valeurs non finies, négatives ou hors plage ;
- règle d'interpolation des températures pour les trous autorisés de 1 à 3 jours ;
- règle distincte pour les précipitations : ne pas interpoler ou remplir arbitrairement les trous ;
- continuité journalière et comportement des intervalles incomplets ;
- provenance par source et, si plusieurs fournisseurs sont fusionnés, par observation/jour ;
- non-mutation des entrées et comportement de copie des résultats.

Aucun changement ne doit transformer une absence de précipitation en zéro sans preuve que la donnée signifie réellement zéro pluie.

### D. Dates, fuseaux horaires et unités

- Respecter `CC-12` : les entrées date acceptent les chaînes ISO 8601 et objets `date`/`datetime` et les instants sont normalisés en UTC.
- Distinguer la date calendaire locale d'une observation quotidienne et un instant horodaté UTC lorsqu'ils ne représentent pas la même notion.
- Définir le calendrier, la borne inclusive/exclusive des périodes et le traitement des années bissextiles.
- Reprendre les unités météorologiques explicites dans les noms de champs et colonnes (`CC-13`).
- Définir les conversions et arrondis ; aucun arrondi intermédiaire ne doit dégrader les comparaisons scientifiques.

### E. Contrats de résultat et provenance

Les types partagés existants dans `kadi._types` sont la référence commune :

- `ProvenanceEntry(source, simulated, fetched_at_utc)` est une structure immuable et UTC ;
- `RainProbabilityResult(tomorrow, days, simulated, input_provenance)` est le résultat partagé pour la probabilité de pluie ;
- `RainForecast.rain_probability(days: int = 1) -> RainProbabilityResult` est le protocole partagé entre météo et marché.

T1 doit vérifier si `RainProbabilityResult.tomorrow` exprime clairement la probabilité à J+1 lorsque `days > 1`. Si ce champ est insuffisant pour le besoin multi-horizon, toute évolution doit être proposée par une demande de changement/ADR et coordonnée avec `kadi.market` ; ne pas modifier silencieusement le type partagé.

Pour les résultats propres à `kadi.weather`, le contrat doit définir :

- noms de classes et types de retour ;
- `dataclass(frozen=True, slots=True)` lorsque cela convient ;
- champs obligatoires, unités, valeurs facultatives et invariants ;
- `input_provenance` comme tuple de `ProvenanceEntry` ;
- `simulated` propagé conformément à `CC-05` ;
- `confidence` uniquement lorsqu'une méthode en définit scientifiquement la signification et le mode de calcul ;
- copie défensive ou politique d'immuabilité des objets tabulaires (`DataFrame`, `Series`) ;
- représentation des résultats partiels sans confondre donnée absente, échec de source et indicateur non applicable.

Ne pas créer un type générique surchargé qui remplace tous les résultats spécialisés. Les structures partagées entre au moins deux modules relèvent de `kadi._types` ; les structures propres à une méthode restent dans leur module.

### F. Contrat de la façade `Weather`

Le contrat doit préciser :

- signature du constructeur et validations immédiates ;
- zéro réseau, lecture/écriture de fichier et initialisation de cache dans `Weather(...)` (`FR-WE-70`) ;
- distinction entre `CC-07` (I/O à l'import) et `FR-WE-70` (I/O au constructeur) ;
- chargement paresseux des composants et dépendances ;
- réutilisation d'un historique déjà chargé (`FR-WE-72`) ;
- absence d'appels inutiles, notamment forecast pour un SPI historique et historique pour un calcul scalaire pur ET0 ;
- invalidation des composants lorsqu'un paramètre pertinent change ;
- comportement explicite en mode simulé après arbitrage `QU-4` ;
- protocole `RainForecast` sans dépendance circulaire entre `kadi.weather` et `kadi.market`.

### G. Erreurs et absence de repli

Établir une table de mapping entre les cas publics et les erreurs `kadi.errors` : `ValidationError`, `DataError`, `SourceUnavailableError`, `ConfigurationError` et autres erreurs effectivement définies dans le noyau.

Le contrat doit distinguer :

- argument invalide (`ValidationError`, argument nommé) ;
- observations insuffisantes (`DataError`, nombre manquant lorsque calculable) ;
- fournisseur indisponible ou réponse invalide (`SourceUnavailableError`) ;
- dépendance optionnelle absente ou configuration requise manquante (`ConfigurationError`) ;
- composant facultatif non disponible dans un rapport agrégé, si une sortie partielle est autorisée par la spécification.

Aucun fallback silencieux, valeur constante de substitution, conversion d'échec en zéro ou simulation automatique n'est permis.

### H. Dépendances et frontières architecturales

Le contrat d'architecture doit confirmer :

- `kadi.weather` dépend du noyau, `kadi._http`, `kadi.cache` et `kadi.io` uniquement si nécessaire ;
- aucune dépendance mutuelle `kadi.weather` ↔ `kadi.market` ;
- `kadi.market` consomme uniquement `RainForecast` et les types partagés dans `kadi._types` ;
- aucune dépendance runtime à `kadi._legacy`, `kadi.exceptions`, `kadi._utils` ou `kadi._sources` à la fin de la migration météo ;
- import optionnel paresseux des extras et tests d'absence ;
- aucun effet de bord à l'import et au constructeur ;
- conservation des composants legacy encore utilisés par `kadi.market` jusqu'à sa migration, sans nettoyage global prématuré.

### Livrable

Créer `docs/specifications/contracts/weather-contracts.md`, structuré par API, fournisseur, séries, résultats, provenance, dates/unités, erreurs, façade, simulation et dépendances. Ce document doit utiliser la langue technique prévue par ADR-0006 : anglais pour les identifiants, signatures, exemples d'API et documentation technique normative ; français possible pour la note de pilotage associée.

## T1.8 - Sources des paramètres et préparation des oracles

**Objectif :** garantir que les paramètres scientifiques utilisés ultérieurement sont traçables et que les tests ne valident pas le code contre lui-même.

### A. Paramètres de culture, de sol et de calcul

Pour chaque paramètre envisagé, la fiche source doit inclure :

- identifiant stable ;
- nom du paramètre et unité ;
- culture, classe de sol, région ou méthode concernée ;
- valeur ou plage et conditions d'application ;
- source primaire, citation et URL ;
- publication, édition ou version ;
- licence et droit de redistribution si les données sont embarquées ;
- transformation appliquée depuis la source ;
- incertitude, limites géographiques et avis expert ;
- date de vérification et approbateur.

T1 peut documenter les sources potentielles et les écarts de paramètres de sol/culture révélés par T0. Toutefois, **aucune table intégrée de cultures, de marchés ou de poids de contenants ne peut être créée ou approuvée dans T1** : ces données restent bloquées par `G4 / DE-3` et `QU-5`. Une table de paramètres agronomiques qui se confondrait avec le référentiel de cultures est soumise à la même réserve.

Les paramètres hydrologiques génériques (ex. classes de sol, `TAW`, `CN`, `Kc`) doivent être reliés à une source technique reconnue et validés par un expert. Si les valeurs diffèrent entre FAO, documentation SoilGrids, littérature régionale et oracles existants, consigner l'écart et ne pas sélectionner automatiquement une valeur.

### B. Oracles scientifiques

- Les oracles existants dans `tests/reference/` issus des phases antérieures sont gelés et ne doivent pas être modifiés.
- Un oracle météo indépendant doit provenir d'une référence calculée/documentée indépendamment du code KadiPy.
- Chaque oracle possède un identifiant, une source, une version, les entrées, les sorties attendues, les unités, la tolérance et un historique de révision.
- Les données brutes fournisseur ne sont pas des oracles scientifiques pour une formule ; elles sont des fixtures d'intégration.
- Les fixtures synthétiques doivent être mathématiquement déterministes et comporter une justification du résultat attendu.

### C. Oracles à préparer

| Domaine | Oracle ou cas à préparer | Critère à spécifier |
|---|---|---|
| Localisation | Points de contrôle béninois, frontières et hors zone | Inclusion géométrique conforme à `DE-1` ; Lomé rejeté si la limite retenue l'exige. |
| Régime | Série climatologique représentative des zones sud, centre et nord | Zone et régime attribués selon les seuils approuvés. |
| Onset | Séries unimodales et bimodales déterministes | Dates exactes, fenêtres, saison absente, absence de débordement annuel. |
| Cessation | Série avec fin de saison identifiable et cas limite | Date exacte et invariant `cessation >= onset`. |
| Fiabilité | Séries de 29 et 30 années | `reliable` et niveau de confiance selon la règle approuvée. |
| GDD | Cycle cultural de référence documenté | Cumul, plafond éventuel, pourcentage et stade, avec paramètres sourcés. |
| ET0 | FAO-56 Exemple 18 et exemple Hargreaves retenu | Valeur de référence, unités, tolérance et entrées exactes. |
| Bilan hydrique | Invariants et paramètres de sol validés | Réserve, déficit, ruissellement et conservation de la réserve utile. |
| SPI | Série mensuelle de référence et cas de cumul nul | Valeur SPI, traitement des zéros, classe, tolérance. |
| Markov | Séquence d'états dont la matrice exacte est calculable à la main | Probabilités, somme des lignes, traitement NaN. |
| Probabilité de pluie | Hindcasts/observations appariés par horizon J+1 à J+7 | Brier, calibration, taux de base et version du modèle. |

### Critères de sortie

- Les paramètres utilisés dans les décisions ont une provenance identifiable.
- Les paramètres sans source ou sans validation sont marqués `blocked` ou `provisional`, pas intégrés comme valeurs officielles.
- Les oracles de calcul sont indépendants des implémentations KadiPy et reproductibles.

## T1.9 - Synchronisation des décisions, des contrats et de la traçabilité

**Objectif :** publier une version cohérente du dossier T1 après les arbitrages.

### Actions

- [x] Mettre à jour `docs/audit/specifications/decision-register.md` avec le statut exact des six décisions T1 (`D6`, `DE-1`, `DE-2`, `DE-6` provisoire, `QU-1`, `QU-4`).
- [x] Ajouter un ADR pour `D6` (`docs/adr/ADR-0010-chirps-and-geo-optional-extra.md`) et mettre à jour `docs/adr/README.md`.
- [x] Ajouter les fiches scientifiques/décisionnelles versionnées pour `D6`, `DE-1`, `DE-2` et `DE-6` dans `docs/audit/phase-4/t1-decisions-and-contracts-review.md`.
- [x] Enregistrer les décisions produit `QU-1` et `QU-4` (en mentionnant explicitement l'absence de consultation terrain/formateur en direct) dans `t1-decisions-and-contracts-review.md` et `decision-register.md`.
- [x] Produire `docs/specifications/contracts/weather-contracts.md` (19 sections en anglais selon `ADR-0006`, intégrant `RainProbResult`, `seed=None` et `DC-WE-01` à `DC-WE-05`).
- [x] Mettre à jour le plan directeur `00-phase-4-kadi-weather-plan.md` pour refléter les décisions acceptées et les prérequis des lots T2 à T8.
- [x] Vérifier que la matrice de traçabilité n'a pas à être modifiée durant T1 (les 5 DC `DC-WE-01` à `DC-WE-05` restent isolées et non appliquées à `EXIGENCE.md` en T1).
- [x] Relier chaque décision à ses preuves, à ses exigences et aux 12 oracles/suites de tests futures (`OR-WE-01` à `OR-WE-12`).
- [x] Vérifier que les réserves `G4 / DE-3`, `QU-5`, `SPEC-006` et `D7` restent ouvertes et inchangées.
- [ ] Demander une revue formelle du mainteneur sur la PR T1 vers `refactor/v2.0.0`.

## 6. Structure attendue du contrat `weather-contracts.md`

Le document de contrat doit au minimum comporter les sections suivantes :

1. Status, scope, governing requirements and ADRs.
2. Public API inventory and exact signatures.
3. `Weather` constructor and lifecycle guarantees.
4. Location and geographic scope.
5. Provider protocols and source-specific behavior.
6. Weather time series schema and canonical units.
7. Date/time and timezone conventions.
8. Missing data, validation and continuity rules.
9. Provenance records and source fusion.
10. Scientific algorithms and parameter references.
11. Result records and immutability rules.
12. Forecast probability and `RainForecast` conformance.
13. Simulation mode and reproducibility.
14. Error taxonomy and no-fallback policy.
15. Cache, TTL, network and retry behavior.
16. Optional dependencies and lazy imports.
17. Dependency boundaries and import contracts.
18. Test markers, oracles, tolerances and coverage expectations.
19. Explicitly deferred questions and open gates.

Les signatures doivent être décidées avant d'être copiées dans les exemples, le README ou les tests. Les contrats ne doivent pas contenir de pseudo-code susceptible d'être interprété comme une API déjà implémentée.

## 7. Plan de vérification et de traçabilité

T1 est principalement documentaire. Les vérifications suivantes ne remplacent pas les tests d'implémentation qui seront exécutés après autorisation.

| ID / sujet | Preuve T1 attendue | Vérification ultérieure |
|---|---|---|
| `D6` | ADR approuvé, matrice des extras, références fournisseurs | Tests d'import avec/sans extra, tests de transport simulé, matrice CI optionnelle |
| `DE-1` | Source/version/licence/CRS et règle spatiale approuvés | Tests de coordonnées, frontière, polygone, cas Lomé et propriétés géographiques |
| `DE-2` | Note scientifique et seuils signés | Tests unitaires frontières, propriétés et comparaison aux oracles onset/cessation/SPI |
| `DE-6` | Protocole de calibration et résultats ou report explicite | Tests par horizon, tests de reproductibilité et validation hors échantillon |
| `QU-1` | Compte rendu utilisateur et schéma UC-6 | Tests de schéma/export et lisibilité hors ligne |
| `QU-4` | Décision produit/sûreté et contrat de simulation | Tests `seed`, provenance, propagation `simulated`, absence de réseau en mode simulation |
| API publique | `weather-contracts.md` approuvé | Tests d'exports, signatures, types, erreurs et conformité `RainForecast` |
| Provenance | Schéma et règles de fusion | Tests provenance réelle/simulée, UTC, sources multiples |
| Effets de bord | Contrat import/constructeur explicite | Tests sous-processus `CC-07` et `FR-WE-70` distincts |
| Oracles | Fiches d'oracle, entrées, sorties et tolérances | Tests scientifiques indépendants et versionnés |

### 7.1 Règles de traçabilité

- Chaque test futur doit référencer l'exigence avec `@pytest.mark.requirement("FR-WE-XX")` ou le marqueur adéquat.
- Les tests de cas d'utilisation doivent référencer `UC-2`, `UC-3`, `UC-6`, `UC-8` ou `UC-9` selon leur rôle.
- Les tests de propriété doivent vérifier les invariants indépendamment d'un petit nombre d'exemples.
- Les tests réseau en CI doivent rester séparés des tests bloquants déterministes ; un job réseau non bloquant ne peut pas servir de preuve de conformité fonctionnelle.
- Une conclusion globale CI réussie ne doit pas masquer l'échec d'un job `continue-on-error` : rapporter le statut de conclusion et le résultat du log séparément.

## 8. Critères d'acceptation globaux de T1

T1 est acceptable seulement lorsque les conditions suivantes sont réunies :

- [x] Le dossier d'entrée est lié aux merge commits T0 (`7aed7d1`, `38acd47`) et les faits sensibles au temps ont été vérifiés en direct (`2026-12-27`).
- [x] `D6` est approuvée par le mainteneur (`ADR-0010`, Option `D6-C`, extra unifié `geo`, séparation SoilGrids).
- [x] `DE-1` est appuyée par une source cartographique (`UN SALB / HDX cod-ab-ben`, `CC BY 3.0 IGO`) et une règle `covers` Python pur compilée dans `_benin_boundary.py` (zéro lecture de fichier au constructeur `FR-WE-70`) approuvées par le mainteneur (avis géomaticien externe maintenu en suivi optionnel).
- [x] `DE-2` contient les seuils, les conventions de frontière, les références scientifiques et la décision sur les 7 classes SPI McKee/OMM (dont `very_wet`) + OMM stratifié approuvées par le mainteneur (validation agronome/climatologue externe maintenue en condition de suivi avant T5/T7).
- [x] `DE-6` contient le protocole de calibration reproductible, la distinction explicite entre le proxy horaire maximal Open-Meteo (`> 0,1 mm`) et le cumul journalier Markov (`min_mm = 1,0 mm`), et qualifie explicitement la méthode par défaut de score expérimental de risque pluvieux (`experimental=True`, `calibrated=False`, `event_aligned=False`) approuvé par le mainteneur (alignement d'ensemble journalier, calibration empirique et avis climatologue maintenus ouverts).
- [x] `QU-1` et `QU-4` disposent d'une décision explicite du mainteneur (`QU-1-A`, `QU-4-B`) ; les consultations externes (conseiller de terrain, formateur) restent explicitement consignées comme non réalisées en direct et suivies.
- [x] `weather-contracts.md` spécifie les noms publics, signatures, données, unités, provenance, erreurs, simulation, constructeur et dépendances (19 sections).
- [x] Les contrats existants dans `kadi._types` sont repris sans modification (`RainProbResult(RainProbabilityResult)` conforme à `RainForecast`).
- [x] Les oracles et critères de validation des calculs scientifiques (`OR-WE-01` à `OR-WE-12`) sont indépendants et traçables.
- [x] Les impacts sur les exigences, les 5 DC (`DC-WE-01` à `DC-WE-05`), les tests, les lots et les dépendances sont cartographiés.
- [x] Les réserves `G4 / DE-3`, `QU-5`, `SPEC-006` et `D7` demeurent ouvertes.
- [ ] La revue formelle de la PR T1 par le mainteneur est terminée et la décision de clôture de T1 est enregistrée après fusion.

**Règle :** si une décision dépend d'un expert non consulté, de données insuffisantes, d'une licence inconnue ou d'une source non vérifiée, elle reste `open` ou `deferred`. Une clôture administrative de T1 ne transforme pas une hypothèse en règle scientifique. La porte `D6` doit être acceptée avant d'autoriser les lots de code.

## 9. Livrables T1

| Livrable | Emplacement cible | Responsable de préparation | Validation requise |
|---|---|---|---|
| Fiche de décision `D6` | `docs/audit/specifications/decision-register.md` + ADR | Mainteneur | Mainteneur |
| ADR de géospatial | `docs/adr/ADR-0010-...md` ou prochain numéro libre | Mainteneur | Mainteneur |
| Fiche `DE-1` | Registre et annexe scientifique associée | Mainteneur + géomaticien | Mainteneur + expert consulté |
| Fiche `DE-2` | Registre et annexe scientifique associée | Mainteneur + agronome/climatologue | Mainteneur + expert consulté |
| Fiche `DE-6` | Registre et rapport de calibration | Mainteneur + expert climat | Mainteneur + expert consulté |
| Fiche `QU-1` | Registre et compte rendu de consultation | Mainteneur | Mainteneur + conseiller de terrain |
| Fiche `QU-4` | Registre et compte rendu de consultation | Mainteneur | Mainteneur + formateur |
| Contrats météo | `docs/specifications/contracts/weather-contracts.md` | Mainteneur | Mainteneur |
| Matrice des extras et imports | Annexe `D6` ou section du contrat | Mainteneur | Mainteneur |
| Dossier d'oracles | Dossier de référence Phase 4, sans toucher aux oracles gelés | Mainteneur + expert | Mainteneur + expert |
| Rapport de revue T1 | `docs/audit/phase-4/t1-decisions-and-contracts-review.md` | Mainteneur | Mainteneur |

Les noms exacts des nouveaux fichiers doivent être approuvés avant création selon les règles du dépôt. Les propositions de nom ci-dessus ne prévalent pas sur les règles de nommage existantes.

## 10. Découpage post-T1 et dépendances

| Lot suivant | Périmètre | Prérequis de décision |
|---|---|---|
| T2 | Localisation et configuration météo | `D6` approuvée ; `DE-1` et `DE-2` approuvées ; contrats API validés |
| T3 | Fournisseur Open-Meteo et séries | `D6` approuvée ; contrats fournisseurs/séries validés ; règles de cache et provenance définies |
| T4 | CHIRPS, SoilGrids et extras géospatiaux | `D6` approuvée ; disponibilité, licence, extra et stratégie de cache documentés |
| T5 | Phénologie et GDD | `DE-2` approuvée ; paramètres et oracles scientifiques validés ; règles sur les cultures compatibles avec les réserves G4/DE-3 |
| T6 | Hydrologie et bilan hydrique | Contrats hydrologiques ; références FAO-56 ; paramètres de sol/Kc validés et non bloqués par les réserves de référentiel |
| T7 | Sécheresse et risque de pluie | `DE-2` et `DE-6` approuvées ou statut expérimental spécifiquement autorisé ; oracles SPI et calibration validés |
| T8 | Façade `Weather` et intégrations UC | Contrats résultat/façade ; `QU-1` et `QU-4` approuvées ou explicitement hors périmètre ; T2 à T7 disponibles |
| T9 | Qualité, couverture, traçabilité et clôture | T2 à T8 terminés ; réserves et matrice de conformité mises à jour |

La résolution de T1 ne clôt pas les décisions qui relèvent des lots Phase 5. `D7` reste en attente de la Phase 5.

## 11. Registre des réserves à préserver

| ID | Statut à conserver | Traitement dans T1 |
|---|---|---|
| `G4 / DE-3` | `open` | Ne pas créer ni approuver de tables intégrées de cultures, de marchés ou de poids de contenants. Continuer à exiger une source, version, licence et provenance par ligne avant toute future décision. |
| `QU-5` | `open` | Ne pas décider maintenant d'un UC de gouvernance des référentiels. La procédure doit être instruite avec `DE-3`. |
| `SPEC-006` | `open` | Ne pas déclarer `CC-01`, `CC-02` ou `FR-DA-30` clarifiées. Toute interaction identifiée est enregistrée sans fermeture implicite. |
| `D7` | `open` | Hors Phase 4 ; aucune décision sur le modèle de prévision de prix. |
| `D6` | `open` à l'entrée, décision requise dans T1 | Porte bloquante pour l'autorisation des lots fonctionnels météo. |

Les autres réserves antérieures relevées dans les revues précédentes restent suivies dans leur registre d'origine. Aucune ligne ne peut être supprimée ou marquée `resolved` sans décision explicite et preuve.

## 12. Checklist de clôture et approbation

### Dossier scientifique (arbitrages mainteneur ; validations externes suivies avant les lots concernés)

- [x] `DE-1` : source géographique (`UN SALB / HDX cod-ab-ben`), licence (`CC BY 3.0 IGO`), CRS (`CRS84`), module de constantes Python pur `_benin_boundary.py` (zéro lecture fichier `FR-WE-70`) et règle `covers` approuvés par le mainteneur (`DC-WE-01` tracée ; suivi géomaticien externe ouvert).
- [x] `DE-2` : seuils, régime `transitional`, méthodes, 7 classes SPI McKee/OMM (dont `very_wet`) et SPI OMM calendaire approuvés par le mainteneur (`DC-WE-02`, `DC-WE-03` tracées ; validation agronome/climatologue en attente avant T5/T7).
- [x] `DE-6` : protocole de calibration, métriques et score expérimental de risque pluvieux (`experimental=True, calibrated=False, event_aligned=False`, distinguant proxy horaire Open-Meteo et cumul journalier Markov `min_mm = 1,0 mm`, poids décroissants) approuvés par le mainteneur (alignement d'ensemble journalier, calibration empirique et avis climatologue maintenus ouverts).

### Dossier architecture

- [x] `D6` : stratégie CHIRPS v3.0 optionnel, extra unifié `geo`, séparation SoilGrids et comportement sans extra approuvés par le mainteneur (`ADR-0010` ; suivi agronome avant T4).
- [x] Frontières entre `weather`, `market`, `cache`, `_http`, `io` et `_types` documentées.
- [x] Absence d'I/O à l'import (`CC-07`) et au constructeur (`FR-WE-70`, y compris zéro lecture de fichier pour la géométrie du Bénin via `_benin_boundary.py`) distinguée et contractualisée.

### Dossier produit

- [x] `QU-1` : formats CSV/JSON uniquement en v2.0.0 et contraintes hors ligne approuvés (`QU-1-A`).
- [x] `QU-4` : module de simulation isolé `kadi.weather.simulation.simulated_weather(..., seed=None)`, reproductibilité et marquage approuvés (`QU-4-B`, `DC-WE-04` tracée).

### Dossier de contrats

- [x] `weather-contracts.md` créé et relu (19 sections en anglais).
- [x] API publique et types de retour fixés (`RainProbResult`, `DailyRainProb`, etc.).
- [x] Unités, dates, fuseaux, provenance, erreurs, absence de fallback et politique précipitations (`DC-WE-05`) définis.
- [x] `RainForecast` et `RainProbabilityResult` intégrés sans dépendance circulaire via `RainProbResult(RainProbabilityResult)`.
- [x] Critères de test et 12 oracles futurs (`OR-WE-01` à `OR-WE-12`) reliés à la traçabilité.

### Gouvernance

- [x] Registre des décisions mis à jour avec les statuts réels (`decision-register.md`).
- [x] `ADR-0010` rédigé et indexé (`docs/adr/README.md`) ; 5 demandes de changement (`DC-WE-01` à `DC-WE-05`) recensées avec orientation mainteneur approuvée en T1, au statut `not_opened` / `not_applied` (à ouvrir, approuver formellement et appliquer dans les documents normatifs avant le démarrage de chaque lot concerné : `DC-WE-01` avant T2, `DC-WE-02` avant T2/T5, `DC-WE-05` avant T3, `DC-WE-03` avant T7, `DC-WE-04` avant T8).
- [x] Réserves `G4 / DE-3`, `QU-5`, `SPEC-006` et `D7` toujours ouvertes.
- [x] Aucun code de production, test d'implémentation, dépendance ou oracle gelé modifié dans le lot T1.
- [x] Revue PR et approbation finale de fusion T1 enregistrées sur `refactor/v2.0.0` (PR #352, SHA `c75576b329f77e2ebc60da27a4deb234ff1d679d`).

| Validation | Décision | Date | Preuve |
|---|---|---|---|
| Mainteneur | `approved` (arbitrages T1 et fusion PR #352) | `2026-12-27` | PR #352 (`c75576b`), `ADR-0010`, `t1-decisions-and-contracts-review.md`, `weather-contracts.md` |
| Expert agronomie-climat | `pending` (suivi avant T4/T5/T7) | À renseigner | Relecture `DE-2`, `DE-6` (calibration), paramètres `PARAM-WE-01..04` |
| Expert géomatique | `pending` (réexamen optionnel) | À renseigner | Vérification export direct IGN Bénin si disponible (`DE-1`) |
| Conseiller de terrain (`QU-1`) | `pending` (suivi post-v2.0.0) | À renseigner | Retour terrain sur besoin futur HTML/PDF |
| Formateur (`QU-4`) | `pending` (suivi avant T8) | À renseigner | Retour usage `kadi.weather.simulation` |

**Décision de clôture T1 :** `approved` (PR #352 fusionnée dans `refactor/v2.0.0` au SHA `c75576b329f77e2ebc60da27a4deb234ff1d679d`, avec raffinement de nomenclature API publique suivi sur `docs/phase4-weather-api-naming-refinement`). `D6` est formellement acceptée par le mainteneur (`ADR-0010`), mais aucun lot fonctionnel Phase 4 ne démarre avant l'ouverture, l'approbation formelle et l'application effective dans les documents normatifs (`EXIGENCE.md`, `USE-CASE.md`, `traceability-matrix.csv`) des demandes de changement requises par ce lot (`DC-WE-01` avant T2, `DC-WE-02` avant T2/T5, `DC-WE-05` avant T3, `DC-WE-03` avant T7, `DC-WE-04` avant T8) ; les validations externes d'experts (agronome/climatologue, géomaticien, conseiller de terrain, formateur) restent explicitement suivies comme conditions de suivi des lots concernés.
