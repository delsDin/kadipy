# Plan T5 - Phénologie et degrés-jours de croissance

**Projet :** KadiPy v2.0.0
**Branche cible :** `refactor/v2.0.0`
**Phase :** Phase 4 - `kadi.weather`
**Lot :** T5
**Périmètre :** détection des saisons agricoles (`season`), calcul des degrés-jours de croissance (`growth`), paramètres culturaux et intégration contrôlée à la façade `Weather`.

## 1. Objectif du lot

Migrer la phénologie historique de KadiPy vers les contrats v2.0.0 en séparant deux responsabilités :

1. `kadi.weather.season` : détection de l'installation (`onset`) et de la fin (`cessation`) des saisons agricoles, selon le régime agroclimatique de la localité.
2. `kadi.weather.growth` : calcul des degrés-jours de croissance (GDD), cumul thermique, progression du cycle et stade phénologique estimé.

Le lot doit fournir des fonctions pures, déterministes, typées et testables hors ligne. Les données d'entrée doivent provenir des séries journalières normalisées par T3/T4. Les résultats doivent conserver les unités, la provenance et le statut de simulation conformément aux contrats transversaux de `kadi.weather`.

T5 ne doit pas implémenter l'hydrologie, le bilan hydrique, le SPI, la simulation ni le rapport de localité. Il prépare toutefois les contrats nécessaires à leur consommation ultérieure.

## 2. État de référence et prérequis

### 2.1 État de la branche et lots précédents

La préparation T5 s'appuie sur les jalons suivants :

| Jalon | État de référence |
|---|---|
| T2 - Localisation | Fusionné ; `Location` expose les zones `south`, `centre`, `north` et les régimes `bimodal`, `transitional`, `unimodal`. |
| T3 - Fournisseurs et séries | Fusionné via PR #358 (`9a12bc4`) ; `WeatherSeries`, validation, construction des séries journalières et provenance disponibles. |
| T4 - CHIRPS, SoilGrids et extra `geo` | Fusionné via PR #360 (`b4433b6`) ; Open-Meteo par défaut, CHIRPS v3.0 explicitement optionnel derrière `geo`, SoilGrids séparé. |
| Synchronisation de clôture T4 | PR #361 fusionnée (`be847c38fd0d77c06716dfd65d6bd0a5d320ad93`) ; synchronisation documentaire et des matrices après T4. |
| T5 - Phénologie et GDD | Fusionné dans `refactor/v2.0.0` via PR #362 (`f5aa204b43f8e861832bec8706c3398d5a9bf9ea`, tête revue `18aca98630b070c37c4802e5d875569bf7ebde3d`, arbitrages `1A`/`2A`/`3A`/`3B`/`4`, `17/17` contrôles CI bloquants verts, job réseau non bloquant terminé séparément ; façade `Weather` différée à T8). |

Références :
- PR #358 : https://github.com/delsDin/kadipy/pull/358
- PR #360 : https://github.com/delsDin/kadipy/pull/360
- PR #361 : https://github.com/delsDin/kadipy/pull/361
- PR #362 : https://github.com/delsDin/kadipy/pull/362
- Plan global : `docs/process/phase-4/00-phase-4-kadi-weather-plan.md`
- Contrats météo : `docs/specifications/contracts/weather-contracts.md`
- Nomenclature publique : `INVENTAIRE-NOMS-WEATHER.md`

Les SHA ci-dessus sont des références de fusion connues. Le premier travail T5 doit vérifier les références réellement présentes dans la branche avant toute modification.

### 2.2 Contrats et décisions déjà approuvés

| Sujet | Contrat à respecter |
|---|---|
| Localisation | `Location` immuable, validée, avec `zone` et `regime` issus de T2. |
| Régime nord | `unimodal` : méthode Sivakumar pour l'onset. |
| Régimes sud et centre | `bimodal` et `transitional` : méthode Walter-Anyadike selon les deux fenêtres saisonnières approuvées. |
| Sivakumar | Recherche à partir du 1er mai ; déclencheur d'au moins 20 mm sur 3 jours consécutifs ; contrôle des 30 jours suivants ; aucune période sèche de plus de 7 jours. |
| Walter-Anyadike | Fenêtres S1 : janvier à juillet ; S2 : août à décembre ; critères Walter (50,8 mm) et Anyadike (8,3 %) selon le contrat approuvé. |
| Cessation | Calcul à rebours du cumul restant de précipitations ; seuil de référence de 20 mm ; cessation jamais antérieure à l'onset de la même saison. |
| Fiabilité climatologique | Au moins 30 années de données pour déclarer une climatologie fiable ; sinon calcul exploratoire autorisé avec `reliable=False`. |
| GDD | `max(0, (Tmin + Tmax) / 2 - Tbase)` par jour. |
| Paramètres culturaux | Table `kadi.weather.growth.CROP_PARAMS`, avec `Tbase`, somme thermique du cycle et provenance explicite. |
| Progression | Pourcentage du cycle plafonné à 100 % ; stade retourné dans un résultat typé. |
| Résultats | Objets nommés, immuables et typés ; dates et unités explicites ; provenance et `simulated` conservés. |
| Simulation | Aucun repli simulé implicite ; T5 ne crée pas de mode simulation. |

Les contrats T1 et les Change Requests déjà approuvées constituent la référence normative. T5 ne doit pas modifier les seuils, les fenêtres ou les signatures publiques sans demande de changement formelle.

### 2.3 Réserves et validations à conserver

- Les consultations externes prévues avec un agronome/climatologue, un conseiller de terrain et un formateur restent à l'état réel du registre. Une approbation technique du mainteneur ne vaut pas validation externe.
- `G4 / DE-3` reste ouvert : ne pas introduire de nomenclature officielle de cultures, de correspondance locale ou de référentiel de contenants/poids sans source, version, licence et décision.
- `QU-5` reste ouvert : ne pas créer implicitement un processus de gouvernance des tables de référence.
- `SPEC-006` reste ouvert : ne pas absorber les ambiguïtés CC-01, CC-02 et FR-DA-30 dans T5.
- `D7` reste réservé à la Phase 5 (`kadi.market`).
- `DC-WE-03` concerne les classes SPI et reste hors du périmètre T5.
- `DC-WE-04` concerne la simulation et reste hors du périmètre T5.
- `DC-WE-05` sur les précipitations manquantes est déjà approuvée et appliquée ; T5 doit en respecter les conséquences sans la rouvrir.

**Point de vigilance sur les cultures :** les cultures et valeurs présentes dans `Phenology` historique (`maize`, `rice`, `cassava`, `sorghum`, `tomato`, leurs températures de base et sommes GDD) sont des données héritées à auditer. Elles ne constituent pas, par leur seule présence dans le code v1.x, une source scientifique validée. Toute valeur conservée doit être accompagnée d'une référence vérifiable, d'une unité, d'une portée d'application et d'une version. Si une valeur n'est pas justifiable, ne pas la présenter comme paramètre validé ni la remplacer par une valeur inventée.

## 3. Périmètre fonctionnel

### 3.1 `kadi.weather.season`

Le module doit fournir les opérations publiques approuvées :

- `onset(...) -> OnsetResult`
- `cessation(...) -> CessationResult`

Responsabilités :

- accepter une série journalière de précipitations normalisée et une `Location` validée ;
- déterminer le régime à partir de `Location.regime`, sans redéduire la zone depuis les coordonnées ;
- appliquer Sivakumar au régime unimodal ;
- appliquer Walter-Anyadike aux deux fenêtres saisonnières des régimes bimodaux et transitional ;
- respecter strictement les fenêtres calendaires approuvées ;
- retourner `None` pour une saison sans déclencheur ;
- retourner l'algorithme, la zone/le régime, les dates et les informations de fiabilité ;
- calculer la cessation à rebours à partir de la fin de la fenêtre concernée ;
- garantir l'invariant `cessation >= onset` pour chaque saison ;
- distinguer une observation nulle (`0.0 mm`) d'une observation absente (`NaN`) ;
- conserver la provenance et le drapeau `simulated`.

La sortie doit permettre de représenter une saison unimodale et deux saisons bimodales sans recourir à des dictionnaires ambigus ou à des alias hérités.

### 3.2 `kadi.weather.growth`

Le module doit fournir l'opération publique approuvée :

- `growing_degree_days(...) -> GDDResult`

Responsabilités :

- valider la culture demandée et les dates ;
- récupérer les paramètres thermiques dans `CROP_PARAMS` ;
- calculer le GDD journalier à partir de `temp_min_c` et `temp_max_c` ;
- appliquer le plancher journalier à zéro ;
- calculer le cumul thermique sur la période demandée ;
- calculer le pourcentage du cycle et le plafonner à 100 % ;
- déterminer le stade à partir des seuils documentés et validés ;
- distinguer les températures absentes des températures valides inférieures à `Tbase` ;
- préserver la provenance, les unités et `simulated`.

Les données manquantes ne doivent jamais être assimilées à une journée froide ni à un GDD nul. Une température valide sous `Tbase` produit un GDD journalier nul ; une température absente doit suivre la règle d'erreur ou de disponibilité définie par le contrat.

### 3.3 Façade `Weather` (arbitrage T5 `1A` : différé à T8)

Conformément à l'arbitrage mainteneur **`1A`** (`2026-12-28`), le lot T5 livre les deux modules purs v2 (`kadi.weather.season` et `kadi.weather.growth`) et leurs exports publics dans `kadi.weather`, tandis que la migration des méthodes `Weather.history`, `Weather.onset`, `Weather.cessation` et `Weather.growing_degree_days` dans `kadi/weather/session.py` ainsi que le retrait de la classe `Phenology` historique sont différés à la bascule homogène de la façade `Weather` en **T8**. Ce choix évite une façade temporaire hybride mi-v1 / mi-v2 et conserve intacts les `18` tests historiques de `tests/weather/test_phenology.py` et `tests/weather/test_session.py` jusqu'à T8.

## 4. Architecture cible et responsabilités

```text
kadi/weather/
├── __init__.py       # exports publics approuvés, sans import lourd ni I/O
├── location.py       # Location, zone et régime agroclimatique (T2)
├── providers.py      # Open-Meteo, CHIRPS et SoilGrids (T3/T4)
├── series.py         # WeatherSeries, validation, continuité et provenance (T3/T4)
├── season.py         # onset, cessation, OnsetResult, CessationResult
├── growth.py         # growing_degree_days, CROP_PARAMS, GDDResult
└── session.py        # façade Weather et orchestration paresseuse
```

Les types réellement partagés restent dans `kadi._types`. Les résultats propres à la phénologie et à la croissance appartiennent à leurs modules propriétaires, sauf décision contraire déjà inscrite dans les contrats.

### 4.1 Principes d'architecture

- Les fonctions de `season.py` et `growth.py` doivent être déterministes et ne pas effectuer d'accès réseau, disque, cache ou horloge système.
- Les entrées sont explicites : série, localisation, dates, paramètres et provenance.
- Les modules ne doivent pas importer `kadi._legacy`, `kadi.exceptions`, `kadi._utils` ni les fournisseurs historiques.
- Utiliser les exceptions v2 de `kadi.errors`.
- Les annotations doivent être strictes et compatibles avec le périmètre mypy strict du dépôt.
- Les résultats publics doivent être immuables et ne pas exposer de DataFrame mutable.
- Les conversions de dates doivent respecter le calendrier civil du Bénin (`Africa/Porto-Novo`) et les règles de T3.
- Les calculs doivent rester compatibles avec les séries `WeatherSeries` de T3/T4.

### 4.2 Dépendances

Aucune nouvelle dépendance de calcul scientifique ne doit être ajoutée sans justification.

- Réutiliser NumPy et pandas déjà présents dans le projet si les contrats l'exigent.
- Ne pas introduire `xarray` ou `netCDF4` dans `season.py` ou `growth.py` par simple disponibilité dans l'environnement.
- Ne pas modifier l'extra `geo` pour les besoins de T5 sans preuve d'un besoin réel.
- Ne pas supprimer `xarray` ou `netCDF4` sur la seule base du fait que les algorithmes de T5 sont tabulaires ; auditer leurs usages dans le dépôt et dans les lots ultérieurs.
- Ne pas ajouter de source distante de paramètres culturaux dans le calcul pur.

## 5. Plan d'exécution détaillé

### T5.0 - Vérification des prérequis et inventaire

**Objectif :** établir le point de départ exact après la clôture de T4.

Tâches :

- [x] Vérifier le SHA courant de `refactor/v2.0.0` (`be847c38fd0d77c06716dfd65d6bd0a5d320ad93`) et la présence des fusions PR #358, #360 et #361.
- [x] Vérifier les fichiers actuels `kadi/weather/phenology.py`, `session.py`, `location.py`, `series.py` et `__init__.py`.
- [x] Lire les contrats `weather-contracts.md`, les sections pertinentes de `EXIGENCE.md` et `USE-CASE.md`, ainsi que `INVENTAIRE-NOMS-WEATHER.md`.
- [x] Vérifier l'état des Change Requests `CR-0001`, `CR-0002`, `CR-0003` et des décisions scientifiques pertinentes.
- [x] Inventorier les fonctions, paramètres, alias, avertissements et comportements de la classe historique `Phenology`.
- [x] Inventorier les tests de `tests/weather/test_phenology.py` et `tests/weather/test_session.py` (`18 passed`).
- [x] Identifier les oracles indépendants (`gdd_maize_2020_oracle.json`, `OR-WE-03` à `OR-WE-06`), leur source, leur version, leurs unités et leurs limites.
- [x] Relever les dépendances de `Phenology` vers `Location`, `WeatherSeries`, `Weather` et les modules hérités.
- [x] Établir une baseline ciblée des tests et de la couverture sur le SHA réel (`docs/audit/phase-4/t5-season-growth-validation.md`).

**Livrables :** inventaire T5, matrice exigences/code/tests/oracles, rapport de baseline.

**Critère de sortie :** aucun algorithme ni paramètre n'est réécrit avant que les contrats, les usages historiques et les preuves existantes aient été inventoriés.

### T5.1 - Audit scientifique et validation des paramètres

**Objectif :** vérifier que les seuils, les formules et les paramètres culturaux implémentés correspondent aux contrats et à des sources vérifiables.

Tâches :

- [x] Confirmer les références bibliographiques et la version des méthodes Sivakumar (1988) et Walter (1967) / Anyadike (1993) déjà approuvées (`CR-0002`).
- [x] Vérifier la définition opérationnelle de chaque seuil : cumul progressif, fenêtre, convention de date et règle d'inclusion des bornes (`3A`).
- [x] Vérifier les règles de traitement des jours manquants dans les fenêtres de pluie (`CR-0003` : zéro conversion `NaN -> 0,0`).
- [x] Vérifier la règle de calcul du cumul restant pour la cessation (`>= 20,0 mm` à rebours, invariant `cessation >= onset`).
- [x] Vérifier les règles de fiabilité climatologique et le comptage des années calendaires complètes sans `NaN` (`FR-WE-36`).
- [x] Inventorier les paramètres GDD historiques par culture (`PARAM-WE-02`).
- [x] Documenter pour chaque paramètre GDD la source de `Tbase`, l'unité et le statut explicitement provisoire de `gdd_required` (`docs/audit/phase-4/t5-scientific-parameters-register.md`, arbitrage `2A`).
- [x] Distinguer les paramètres sourcés (`Tbase`), provisoires (`gdd_required`) et exclus (`"manioc"` supprimé).
- [ ] Faire valider les sommes `gdd_required` par un agronome/INRAB béninois (consultation externe maintenue ouverte `pending` et explicitement signalée dans `CropGrowthParams.source`).
- [x] Vérifier les seuils de stades (`<= 60 %` `vegetative`, `60-90 %` `flowering`, `> 90 %` `maturity`) et leur sémantique.
- [x] Ne pas inventer de paramètres manquants pour compléter artificiellement `CROP_PARAMS`.

**Livrable :** registre scientifique T5 des méthodes, seuils et paramètres culturaux (`docs/audit/phase-4/t5-scientific-parameters-register.md`).

**Critère de sortie :** chaque constante de calcul a une définition, une unité et une justification traçable ; les éléments non validés sont explicitement identifiés et bloquent leur exposition comme références validées.

### T5.2 - Contrats des résultats et des fonctions

**Objectif :** vérifier les contrats publics avant implémentation.

Tâches :

- [x] Confirmer les signatures exactes de `onset`, `cessation` et `growing_degree_days` dans `weather-contracts.md` et `INVENTAIRE-NOMS-WEATHER.md`.
- [x] Confirmer les champs et types de `OnsetResult`, `CessationResult`, `CropGrowthParams` et `GDDResult`.
- [x] Vérifier la représentation des deux saisons pour les régimes `bimodal` et `transitional`.
- [x] Définir la représentation des saisons non détectées (`None`) sans ambiguïté.
- [x] Définir la sémantique de `reliable`, `algorithm`, `zone`, `regime`, `input_provenance` et `simulated` (propagation virale `CC-05`).
- [x] Définir le comportement lorsque la période demandée n'est pas entièrement couverte (`DataError` pour GDD `3B` ; réindexation `NaN` -> `None` pour `season` `3A`).
- [x] Définir le comportement lorsque certaines précipitations ou températures sont `NaN`.
- [x] Vérifier la normalisation des dates (`Africa/Porto-Novo`) et l'inclusivité de `start` et `end`.
- [x] Vérifier les exceptions attendues : `ValidationError` pour les arguments ou données invalides ; `DataError` pour les données absentes ou insuffisantes selon le contrat.
- [x] Soumettre toute divergence contractuelle à une décision formelle avant de modifier l'API (arbitrages `1A`, `2A`, `3A`, `3B`, `4` validés).

**Livrable :** contrat T5 confirmé, sans nouvelle API implicite.

### T5.3 - Implémentation de `season.onset`

**Objectif :** fournir une détection déterministe de l'installation des saisons.

Tâches :

- [x] Créer `kadi/weather/season.py` en respectant l'architecture cible (`mypy --strict`, `C901 <= 10`).
- [x] Implémenter la sélection de l'algorithme à partir de `Location.regime`.
- [x] Implémenter Sivakumar pour le régime `unimodal`.
- [x] Implémenter Walter-Anyadike cumulatif progressif pour les régimes `bimodal` et `transitional`, avec S1 et S2.
- [x] Respecter le début de recherche du 1er mai pour Sivakumar.
- [x] Respecter les seuils et fenêtres exacts approuvés.
- [x] Retourner `None` pour une saison sans déclencheur (y compris saison sèche `< 50,8 mm`).
- [x] Garantir qu'aucune date ne sorte de la fenêtre saisonnière autorisée.
- [x] Retourner l'algorithme et les métadonnées attendues (`OnsetResult` immuable).
- [x] Préserver les valeurs manquantes et ne pas les convertir en précipitations nulles.
- [x] Éviter les `except Exception` qui masquent une erreur de données ou de programmation.
- [x] Ajouter des tests unitaires déterministes (`tests/unit/weather/test_season.py`).

**Livrable :** fonction `onset` conforme à FR-WE-30 à FR-WE-33.

### T5.4 - Implémentation de `season.cessation`

**Objectif :** calculer la fin de chaque saison et garantir sa cohérence avec l'onset.

Tâches :

- [x] Implémenter le calcul du cumul restant de précipitations à rebours.
- [x] Respecter le seuil de 20 mm et la fenêtre saisonnière concernée.
- [x] Calculer une cessation pour le régime unimodal et les cessations S1/S2 pour les régimes bimodaux/transitional.
- [x] Associer chaque cessation à l'onset de la même saison.
- [x] Garantir `cessation >= onset` lorsqu'une cessation et un onset sont tous deux présents.
- [x] Définir le résultat lorsqu'aucune cessation n'est détectée (`None`, `duration_days=None`).
- [x] Ne pas associer une cessation d'une saison à l'onset d'une autre saison.
- [x] Préserver les données manquantes et appliquer explicitement leur politique (`NaN` avant `20,0 mm` -> `None`).
- [x] Ajouter des tests de propriétés Hypothesis pour l'invariant chronologique (`tests/property/weather/test_season_growth_properties.py`).
- [x] Ajouter des tests de frontières de fenêtres, de séries partielles et de saisons non détectées.

**Livrable :** fonction `cessation` conforme à FR-WE-34 et FR-WE-35.

### T5.5 - Fiabilité climatologique

**Objectif :** exposer explicitement la qualité temporelle de la climatologie utilisée.

Tâches :

- [x] Définir le comptage des années réellement exploitables (années calendaires complètes `365`/`366` j sans `NaN`).
- [x] Vérifier la couverture des années et les périodes incomplètes.
- [x] Déterminer si le minimum de 30 ans est atteint selon la règle contractuelle.
- [x] Retourner `reliable=True` uniquement lorsque le critère est satisfait.
- [x] Retourner `reliable=False` lorsque moins de 30 ans sont disponibles.
- [x] Autoriser le calcul exploratoire si les données minimales de l'algorithme sont présentes.
- [x] Ne pas présenter une estimation exploratoire comme une climatologie fiable.
- [x] Inclure dans le résultat le champ `years_count` prévu par le contrat.
- [x] Ajouter les tests pour 5, 29, 30 années, ainsi que les années lacunaires (1 `NaN` en année bissextile).

**Livrable :** règle de fiabilité conforme à FR-WE-36.

### T5.6 - Paramètres culturaux et implémentation de `growth`

**Objectif :** centraliser les paramètres GDD et implémenter le calcul thermique.

Tâches :

- [x] Créer `kadi/weather/growth.py` (`mypy --strict`, `C901 <= 10`).
- [x] Définir `CROP_PARAMS` avec une structure immuable (`MappingProxyType`).
- [x] Définir `CropGrowthParams` conformément à la nomenclature T1.
- [x] Définir `GrowthStage` (`Literal["vegetative", "flowering", "maturity"]`) sans dupliquer `CropStage` (réservé aux `Kc` de `kadi.weather.water` en T6).
- [x] Associer à chaque entrée `t_base_c`, `gdd_required`, `t_upper_c=None` et `source` documentant le statut provisoire.
- [x] Conserver les 5 cultures anglaises avec mention provisoire explicite (`2A`) et supprimer `"manioc"`.
- [x] Ne pas introduire de table officielle de codes cultures ni de correspondance locale non approuvée par `G4 / DE-3`.
- [x] Valider la culture et lever `ValidationError(argument="crop")` en listant les cultures acceptées.
- [x] Calculer le GDD journalier avec la formule approuvée (avec plafond optionnel `t_upper` avant moyenne).
- [x] Appliquer le plancher `0.0` aux jours où les températures sont valides et sous `Tbase`.
- [x] Distinguer les températures absentes (`DataError` avec `missing_count`, `3B`) des températures sous `Tbase` (`0.0`).
- [x] Calculer le cumul exact (`float`), le pourcentage du cycle et le stade.
- [x] Plafonner le pourcentage à 100 sans plafonner artificiellement le cumul thermique.
- [x] Documenter les stades et les seuils retenus (`<= 60 %`, `60-90 %`, `> 90 %`).
- [x] Retourner un `GDDResult` typé, immuable, avec unités, provenance et statut de simulation.

**Livrable :** fonction `growing_degree_days` conforme à FR-WE-40 à FR-WE-44.

### T5.7 - Intégration à la façade `Weather` (reporté à T8 selon arbitrage `1A`)

**Décision mainteneur `1A` (`2026-12-28`) :** afin de ne pas introduire une façade `Weather` hybride mi-v1 / mi-v2 et de préserver l'intégrité des tests historiques de `tests/weather/test_session.py` en CI, la migration de `Weather.history`, `Weather.onset`, `Weather.cessation` et `Weather.growing_degree_days` ainsi que la suppression de `Phenology` historique sont explicitement reportées au lot **T8** (bascule complète de `session.py`).

- [x] Maintenir l'absence d'I/O à la construction de `Weather` et à l'import de `kadi.weather` (`tests/security/weather/test_weather_io.py`).
- [ ] Migrer `Weather.history`, `Weather.onset`, `Weather.cessation`, `Weather.growing_degree_days` et retirer `Phenology` historique (reporté à T8, arbitrage `1A`).

### T5.8 - Tests unitaires, propriétés et oracles

**Objectif :** prouver les contrats sans dépendre du réseau ni de paramètres inventés.

Organiser les nouveaux tests selon l'arborescence du dépôt, notamment `tests/unit/weather/` et `tests/property/weather/`. Ne pas supprimer globalement `tests/weather/` : migrer progressivement les tests historiques après preuve d'équivalence.

#### Tests `season`

- [x] Sivakumar : seuil exactement atteint (`20,0 mm`), seuil juste inférieur (`19,99 mm`), déclencheur sur 3 jours, faux départ avril ignoré.
- [x] Sivakumar : recherche à partir du 1er mai et refus de dates hors fenêtre.
- [x] Sivakumar : période sèche de 7 jours acceptée et de 8 jours rejetée.
- [x] Sivakumar : fenêtre post-déclenchement de 30 jours complète (33 j) et incomplète (32 j).
- [x] Walter-Anyadike : cumul progressif vérifié sur série bissextile analytique (`2024-03-09` / `2024-09-09`) où aucun mois isolé ne dépasse `50,8 mm`.
- [x] Walter-Anyadike : saison sèche (`5 mm < 50,8 mm`) retourne `None` sans faux déclenchement Anyadike.
- [x] Régime unimodal : une seule saison (`onset_2=None`).
- [x] Régimes bimodal et transitional : S1 et S2 indépendantes.
- [x] Saison sans déclencheur : `None`.
- [x] Données `NaN` : absence conservée, jamais assimilée à `0.0 mm`.
- [x] Séries partielles, dates dupliquées, désordonnées, TZ-aware ou hors calendrier.
- [x] Cessation calculée à rebours au seuil exact de 20 mm (`19,99` vs `20,0 mm`).
- [x] Invariant `cessation >= onset` pour chaque saison (unitaire + Hypothesis).
- [x] Fiabilité : 5, 29, 30 années et années incomplètes (`NaN` sur un seul jour).
- [x] Provenance et `simulated` préservés (propagation virale `CC-05`).

#### Tests `growth`

- [x] Vérification arithmétique sur série synthétique à températures constantes et avec `t_upper`.
- [x] Vérification du GDD nul pour une température valide sous `Tbase`.
- [x] Vérification d'une température égale à `Tbase`.
- [x] Vérification des températures manquantes (`DataError` sur vide, tout-NaN, NaN partiel et jour manquant).
- [x] Vérification des températures inversées (`Tmin > Tmax`) et des valeurs hors plage / non finies.
- [x] Vérification des dates inclusives, période inversée et période partiellement couverte.
- [x] Tests paramétrés pour chacune des 5 cultures publiées dans `CROP_PARAMS`.
- [x] Culture inconnue (dont `"manioc"`) : `ValidationError` et liste des cultures acceptées.
- [x] Seuils de progression aux valeurs `0 %`, `59,9 %`, `60,0 %`, `60,1 %`, `90,0 %`, `90,1 %`, `150 %`.
- [x] Pourcentage plafonné à 100 % lorsque le cumul dépasse la somme du cycle.
- [x] Cumul GDD et pourcentage cohérents (unitaire + Hypothesis).
- [x] Provenance, unités et `simulated` préservés.
- [x] Immutabilité de `CROP_PARAMS`, `CropGrowthParams` et `GDDResult`.

#### Tests d'intégration et de non-régression

- [x] UC-2 de bout en bout sur le jeu gelé 30 ans Abomey (`tests/integration/weather/test_uc2_phenology_oracles.py`).
- [ ] Réutilisation de l'historique au sein d'une même session `Weather` (reporté à T8 avec `Weather.history`, arbitrage `1A`).
- [x] Aucun accès réseau à la construction de `Weather` ni à l'import de `kadi.weather`, `season`, `growth` (`tests/security/weather/test_weather_io.py`).
- [x] Aucune régression sur T2, T3 et T4 (`1 358 passed, 1 skipped, 6 deselected` avec `geo` sur `18aca98`, `230 passed, 10 skipped` sans `geo` localement sur `8d521ce` et CI `Base install without geo extra (Python 3.12)` verte sur `18aca98`).
- [x] Vérification CI sur Python 3.12, 3.13 et 3.14 (`run 52379377716`, `success` sur `18aca98`).
- [x] Vérification des oracles indépendants (`gdd_maize_2020_oracle.json` : `2004.35` et `1906.30` exacts ; `OR-WE-03..06`).
- [x] Vérification des budgets de performance 30 ans (`tests/performance/weather/test_season_growth_performance.py`, `< 200 ms`).

#### Oracles

Chaque oracle doit préciser :
- la source bibliographique ou le jeu de données ;
- l'édition ou la version ;
- les données d'entrée exactes ;
- les unités ;
- la sortie attendue ;
- la méthode de calcul indépendante ;
- la tolérance admise et sa justification.

Les tests construits à partir de la même fonction que le code testé ne constituent pas des oracles indépendants.

### T5.9 - Documentation et traçabilité

**Objectif :** synchroniser les contrats, le code, les tests et les preuves.

Tâches :

- [ ] Mettre à jour `kadi/weather/README.md` (réservé à T8 / Phase 6 une fois la façade `Weather` basculée, arbitrage `4`).
- [x] Documenter les algorithmes, leurs paramètres, leurs limites et leurs domaines d'application (docstrings Google + `docs/audit/phase-4/t5-scientific-parameters-register.md`).
- [x] Documenter les unités et la provenance (et statut provisoire) de chaque paramètre cultural publié.
- [x] Documenter les cas `reliable=False` et les limites des climatologies courtes.
- [x] Mettre à jour les matrices `weather-requirements-tests-matrix.csv` et `traceability-matrix.csv` (sans toucher `EXIGENCE.md`, `USE-CASE.md`, `INVENTAIRE-NOMS-WEATHER.md` ni `tests/reference/`, arbitrage `4`).
- [x] Mettre à jour les exports de `kadi.weather.__all__`.
- [x] Archiver les résultats de tests, oracles et rapports de validation (`t5-season-growth-validation.md`, `t5-scientific-parameters-register.md`).
- [x] Préserver les réserves hors périmètre et conserver `Phenology` historique jusqu'à T8 (`1A`).

**Livrable :** documentation et traçabilité alignées sur les comportements effectivement implémentés.

### T5.10 - Revue qualité, CI et clôture

**Objectif :** valider le lot sur le SHA exact destiné à la fusion.

Contrôles à exécuter dans `.kadi_venv`, en respectant les commandes et scripts réellement définis par le dépôt :

```bash
uv lock --check
uv run --locked --no-sync ruff check kadi/weather/__init__.py kadi/weather/season.py kadi/weather/growth.py
uv run --locked --no-sync ruff format --check kadi/weather/__init__.py kadi/weather/season.py kadi/weather/growth.py
uv run --locked --no-sync mypy
uv run --locked --no-sync lint-imports
uv run --locked --no-sync python -m pytest tests/ -q
```

Contrôles complémentaires :

- [x] Suite complète sur Python 3.12, 3.13 et 3.14 sur GitHub Actions (`run 52379377716`, `success` sur `18aca98`).
- [x] Tests unitaires `season` et `growth` (`tests/unit/weather/test_season.py`, `test_growth.py`).
- [x] Tests de propriétés Hypothesis (`tests/property/weather/test_season_growth_properties.py`).
- [x] Tests d'intégration offline et oracles UC-2 (`tests/integration/weather/test_uc2_phenology_oracles.py`).
- [x] Tests de non-régression T2/T3/T4 (`1 358 passed, 1 skipped, 6 deselected` avec `geo` sur `18aca98` ; `Base install without geo extra (Python 3.12)` vert en CI sur `18aca98` ; `11` doctests séparés).
- [x] Couverture des branches (`season.py` `98 %`, `growth.py` `99 %` mesurée sur `8d521ce`).
- [x] Mypy strict sur les nouveaux modules et leurs contrats (`50` fichiers, `0` erreur ; `Mypy targeted (blocking)` vert en CI sur `18aca98`).
- [x] Ruff (`0` erreur, `C901 <= 10`) et formatage (`Ruff targeted (blocking)` vert en CI sur `18aca98`).
- [x] Import-linter et contrats d'architecture (`5 kept, 0 broken` ; `Import contracts (blocking)` vert en CI sur `18aca98`).
- [x] Vérification de l'absence d'I/O prématurée et de la sécurité (`tests/security/weather/test_weather_io.py`, `Gitleaks` `run 52379377959` et `CodeQL` `run 52379368551` verts sur `18aca98`).
- [x] Inspection des jobs CI bloquants (`17/17` `success`) et du job réseau non bloquant (`Tests d'intégration (réseau réel)`, `run 52379377716`, `job 162016900650`, `success` rapporté séparément) sur `18aca98`.
- [x] Revue finale indépendante et fusion de la PR #362 dans `refactor/v2.0.0` (`f5aa204b43f8e861832bec8706c3398d5a9bf9ea`).

**Livrable final :** modules `season.py` et `growth.py` intégrés, résultats typés, tests offline et de propriétés, oracles documentés et preuves CI archivées (la migration homogène de la façade `Weather` est explicitement reportée à T8 selon l'arbitrage `1A`).

## 6. Matrice de traçabilité T5

| Exigence | Attendu | Composants | Preuves minimales |
|---|---|---|---|
| `FR-WE-30` | Onset unimodal Sivakumar | `season.onset` | Tests du seuil, des 3 jours et de la fenêtre de recherche |
| `FR-WE-31` | Onset bimodal S1/S2 Walter-Anyadike | `season.onset` | Oracles bimodaux et tests des deux fenêtres |
| `FR-WE-32` | `None` sans déclencheur, dates dans la fenêtre | `season.onset` | Tests séries sèches et limites calendaires |
| `FR-WE-33` | Algorithme et zone retournés | `OnsetResult` | Tests de structure et de typage |
| `FR-WE-34` | Cessation par cumul à rebours sous 20 mm | `season.cessation` | Tests de référence et seuil exact |
| `FR-WE-35` | Cessation non antérieure à l'onset de la même saison | `season.cessation` | Tests Hypothesis de propriété |
| `FR-WE-36` | Fiabilité à partir de 30 années | `season`, `OnsetResult` / `CessationResult` | Tests 5/29/30 ans et années lacunaires |
| `FR-WE-40` | GDD journalier `max(0, Tmean - Tbase)` | `growth.growing_degree_days` | Test arithmétique indépendant |
| `FR-WE-41` | Paramètres propres à chaque culture | `CROP_PARAMS` | Tests paramétrés et registre de provenance |
| `FR-WE-42` | Progression plafonnée et stade | `GDDResult` | Tests aux seuils et dépassement de 100 % |
| `FR-WE-43` | Culture inconnue rejetée | `growth` | Test `ValidationError` |
| `FR-WE-44` | Température absente distincte du GDD nul | `growth` | Tests NaN vs température sous `Tbase` |
| `FR-WE-70` | Construction de `Weather` sans I/O | `session` | Tests de sécurité et d'injection |
| `FR-WE-72` | Historique réutilisé dans la session | `session` | Tests d'intégration avec compteur d'appels fournisseur |
| `FR-WE-74` | Résultats nommés, immuables et typés | Résultats T5 | Tests d'immutabilité et mypy |

La matrice doit être synchronisée avec les identifiants et colonnes réellement présents dans les CSV du dépôt. Cette table constitue le périmètre de vérification, pas une déclaration anticipée de conformité.

## 7. Critères d'acceptation T5

T5 pourra être proposé à la clôture lorsque les points applicables suivants seront démontrés :

- [x] Les prérequis T2, T3 et T4 sont vérifiés sur la branche cible (`be847c3`).
- [x] `season.py` applique les méthodes et fenêtres approuvées (`Sivakumar`, `Walter-Anyadike` cumulatif progressif).
- [x] `onset` retourne `None` lorsqu'aucun déclencheur n'est détecté.
- [x] `cessation` est calculée à rebours et respecte l'invariant par saison (`cessation >= onset`).
- [x] La fiabilité climatologique est correctement signalée à partir de 30 années calendaires complètes sans `NaN`.
- [x] `growth.py` calcule les GDD selon la formule approuvée (sans plafond par défaut + `t_upper` optionnel).
- [x] Chaque paramètre cultural publié est sourcé (`Tbase`), explicitement marqué provisoire pour `gdd_required`, exprimé dans une unité explicite et traçable.
- [x] Aucune valeur héritée non vérifiée n'est présentée comme référence scientifique validée.
- [x] Les températures absentes (`DataError`) sont distinguées des températures valides sous `Tbase` (`0.0`).
- [x] Le pourcentage du cycle est plafonné à 100 % et le stade respecte les seuils documentés (`60 %` / `90 %`).
- [x] Les résultats sont nommés, typés, immuables et conservent provenance et `simulated`.
- [ ] La façade `Weather` délègue aux nouveaux modules et réutilise l'historique (différé à T8 selon arbitrage `1A`).
- [x] Aucun accès I/O n'est déclenché à l'import ou à la construction.
- [x] Les tests unitaires, de propriétés, de performance et d'intégration offline passent.
- [x] Les oracles sont indépendants, versionnés et documentés.
- [x] Les tests historiques sont conservés et restent verts jusqu'à T8.
- [x] Ruff, mypy strict, import-linter et CI multi-version sont vérifiés sur le SHA exact de la PR #362 (`18aca98630b070c37c4802e5d875569bf7ebde3d`, fusionnée à `f5aa204b43f8e861832bec8706c3398d5a9bf9ea` ; `17/17` contrôles bloquants verts + job réseau non bloquant rapporté séparément).
- [x] Les matrices, rapports et registres T5 sont synchronisés.
- [x] Les réserves `G4 / DE-3`, `QU-5`, `SPEC-006`, `D7`, `DC-WE-03`, `DC-WE-04` et les consultations externes conservent leur statut réel.

## 8. Hors périmètre explicite

Ne pas inclure dans T5, sauf demande de changement approuvée :

- l'implémentation de l'ET0, du ruissellement et du bilan hydrique (T6) ;
- le SPI, Markov, Hurst et la probabilité de pluie (T7) ;
- le module de simulation isolé (T8) ;
- les rapports de localité et exports associés ;
- la prévision de prix de `kadi.market` et la décision `D7` ;
- la résolution de `G4 / DE-3`, `QU-5` ou `SPEC-006` ;
- l'ouverture ou l'application de `DC-WE-03` ou `DC-WE-04` ;
- l'ajout d'une nomenclature officielle de cultures non validée ;
- l'ajout de paramètres GDD sans source vérifiable ;
- l'ajout d'une source réseau pour récupérer automatiquement des paramètres culturaux ;
- toute modification de `WeatherSeries`, des fournisseurs T3/T4 ou de l'extra `geo` sans justification distincte ;
- toute conservation de shims v1.x contraire à ADR-0004.

## 9. Règles de réalisation

- Environnement : `.kadi_venv`.
- Gestion des dépendances : `uv`.
- Tests : `pytest` et Hypothesis selon les dépendances déjà configurées.
- Qualité : Ruff et mypy strict sur les modules déclarés stricts.
- Noms de classes, fonctions et variables : anglais.
- Docstrings techniques : anglais, conformément à ADR-0006.
- Documentation de planification : français.
- Utiliser `kadi.errors` pour les exceptions v2.
- Réutiliser `Location`, `WeatherSeries`, `ProvenanceEntry` et les protocoles existants.
- Ne pas introduire `pickle`.
- Ne pas modifier les oracles de référence existants sans justification et approbation.
- Ne pas transformer une donnée manquante en zéro.
- Ne pas inventer de seuil, de paramètre cultural, de référence ou de résultat scientifique.
- Ne pas déclarer une consultation, une décision, un test ou une migration terminés sans preuve.
- Ne pas supprimer les tests historiques avant d'avoir démontré une couverture équivalente.

## 10. Définition de terminé (DoD)

T5 est terminé lorsque :

1. Les contrats de `season` et `growth` sont confirmés et respectés.
2. Les algorithmes d'onset et de cessation sont implémentés et validés par des oracles.
3. Les invariants saisonniers et la fiabilité climatologique sont couverts par des tests de propriétés.
4. Le calcul GDD est implémenté avec une table de paramètres culturaux traçable.
5. Les données absentes sont distinguées des valeurs thermiques valides sous le seuil de base.
6. Les résultats sont typés, immuables, documentés et conservent la provenance.
7. La façade `Weather` délègue aux nouveaux modules sans I/O prématurée ni téléchargement redondant.
8. Les tests unitaires, propriétés, intégration offline et non-régression sont vérifiés.
9. Les contrôles qualité et CI sont passés sur le SHA final.
10. Les exigences, contrats, matrices et documents sont synchronisés.
11. Les réserves non concernées restent ouvertes et explicitement suivies.

**Règle de clôture :** la présence des deux modules ou le passage de quelques tests unitaires ne suffit pas. La revue du diff, les preuves scientifiques, les oracles indépendants, la CI sur le SHA exact, la traçabilité et la fusion du commit validé sont nécessaires avant de déclarer T5 terminé.
