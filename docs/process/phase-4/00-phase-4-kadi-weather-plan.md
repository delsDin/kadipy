# Phase 4 - Plan d'implémentation de `kadi.weather`

| Champ | Valeur |
|---|---|
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| Phase | 4 - Agroclimatologie et météo |
| Module principal | `kadi.weather` |
| Environnement | `.kadi_venv` |
| Statut | T0 fusionné dans `refactor/v2.0.0` (PR #350 `7aed7d1`, PR #351 `38acd47`) ; T1 terminé et prêt pour revue/fusion PR sur `docs/phase4-t1-decisions-contracts` (`D6`/`ADR-0010`, `DE-1`, `DE-2`, `DE-6` provisoire, `QU-1`, `QU-4` et `weather-contracts.md` arbitrés par le mainteneur ; `DC-WE-01` à `DC-WE-05` à approuver formellement avant les lots concernés ; aucun lot fonctionnel démarré). |
| Branche de travail proposée | `docs/phase4-t1-decisions-contracts` (lot T1) ; branches dédiées par lot à partir de T2 |
| Références | `REACTORISATION.md`, `EXIGENCE.md`, `USE-CASE.md`, `DEMARCHE-REFACTORISATION.md`, `CORE-CONTRACTS.md`, `docs/specifications/contracts/weather-contracts.md`, ADR-0001 à ADR-0010 et registre des décisions |

> **Règle de démarrage :** la Phase 4 peut commencer par l'inventaire T0 et la préparation des décisions. Aucun lot de réécriture fonctionnelle dépendant de CHIRPS ou de l'architecture géospatiale ne doit commencer avant une décision explicite sur `D6`. Les autres décisions métier et scientifiques requises doivent être approuvées avant de figer les algorithmes concernés.

## 1. Contexte et état initial

### 1.1 État du dépôt

Le module historique `kadi/weather/` contient actuellement les fichiers suivants :

- `__init__.py` : exports et aliases historiques.
- `location.py` : validation des coordonnées et détermination de la zone agroclimatique.
- `data.py` : `WeatherLoader`, récupération des données, cache SQLite et normalisation.
- `phenology.py` : début et fin de saison, degrés-jours de croissance.
- `hydrology.py` : ET0, ruissellement et bilan hydrique.
- `risk.py` : SPI, Markov, Hurst et probabilité de pluie.
- `session.py` : façade `Weather` et orchestration des composants.

La suite historique est située dans `tests/weather/`. Le registre de migration indique une baseline déclarée de 131 tests, à recalculer au début de T0. Il indique également 155 violations Ruff, 7 fichiers à reformater et un typage mypy encore hérité du code v1.2.2.

Ces chiffres sont des valeurs de référence documentaires. Ils ne constituent pas une exécution de tests effectuée dans le cadre de ce plan.

### 1.2 Dépendances historiques à traiter

Le module météo dépend actuellement de composants qui ne font pas partie de l'architecture cible :

- `kadi._legacy.config` pour les paramètres météo et la configuration historique ;
- `kadi._legacy.cache` pour le cache SQLite ;
- `kadi.exceptions` pour les exceptions historiques ;
- `kadi._sources.open_meteo`, `kadi._sources.chirps` et `kadi._sources.soilgrids` pour les fournisseurs ;
- `kadi._utils.network` pour les tentatives réseau ;
- des appels réseau directs dans les anciens clients, au lieu de l'unique transport `kadi._http`.

Le fichier `data.py` contient plusieurs méthodes et propriétés héritées ou redondantes. Des méthodes équivalentes et des alias existent également dans `phenology.py`, `hydrology.py`, `risk.py` et `session.py`. La migration doit établir une surface publique unique et documentée, sans conserver des shims de compatibilité v1.x, conformément à ADR-0004.

### 1.3 Préservation des composants partagés

La migration de `kadi.weather` ne doit pas provoquer la suppression prématurée des composants encore utilisés par `kadi.market` en Phase 5.

En particulier :

- préserver `kadi/_legacy/` tant que ses consommateurs `market` ne sont pas migrés ;
- préserver `kadi/_sources/` tant que les clients WFP et Exchange Rate sont utilisés par `market` ;
- préserver `kadi/_utils/` et `kadi/exceptions.py` tant que leur retrait coordonné n'est pas validé ;
- migrer les fournisseurs météo vers des adaptateurs appartenant à `kadi.weather`, sans casser les consommateurs historiques de `kadi.market` ;
- ne pas modifier les oracles existants de `tests/reference/` issus des phases précédentes.

Tout nouvel oracle météo doit être ajouté séparément, avec une provenance, une version et une règle de gel explicites.

## 2. Objectif de la Phase 4

Livrer un module `kadi.weather` v2.0.0 qui permet de caractériser une localité agricole, d'obtenir des séries météo traçables et de calculer des indicateurs agroclimatiques fiables.

La Phase 4 doit satisfaire au minimum les objectifs suivants :

1. Valider une localité et déterminer sa zone agroclimatique selon des règles approuvées.
2. Récupérer des données historiques et prévisionnelles via des fournisseurs isolés et testables.
3. Fusionner les séries en conservant la provenance de chaque observation.
4. Calculer le début et la fin des saisons agricoles, les GDD, l'ET0, le bilan hydrique, le SPI, les transitions de Markov, l'exposant de Hurst et la probabilité de pluie.
5. Exposer une façade `Weather` sans accès réseau ni lecture de fichier à la construction.
6. Garantir une provenance explicite, un mode simulé explicite et des résultats typés.
7. Réussir UC-2 et UC-3 de bout en bout sur des données versionnées et déterministes.
8. Préparer l'intégration météo de `kadi.market` au travers du `Protocol` `RainForecast`, sans dépendance circulaire.

## 3. Décisions et portes d'entrée

### 3.1 Décisions préalables à la migration

| ID | Sujet | État actuel | Décision / action |
|---|---|---|---|
| `D6` | CHIRPS et architecture géospatiale | **`approved`** (`2026-12-27`, `ADR-0010`) | Option `D6-C` : Open-Meteo par défaut, CHIRPS v3.0 optionnel explicite derrière l'extra unifié `geo`, SoilGrids strictement hors `geo`. Migration `pyproject.toml` planifiée post-T1. |
| `DE-1` | Limites de la zone d'étude au Bénin | **`approved`** (`2026-12-27`, `DC-WE-01`) | Option `DE-1-A` : polygone national ADM0 complet non simplifié UN SALB / HDX `cod-ab-ben` (`CRS84`, `CC BY 3.0 IGO`), règle `covers` sans tampon en Python pur (0 `shapely`) ; alignement ultérieur de `check_coordinates` planifié. |
| `DE-2` | Seuils agroclimatiques, phénologie et SPI | **`approved`** (`2026-12-27`, `DC-WE-02`, `DC-WE-03`) | Régime `transitional` pour `centre`, Sivakumar + Walter-Anyadike cumulatif + `cessation >= onset` + `reliable >= 30y`, 7 classes McKee (1993), SPI stratifié mois calendaire OMM (`WMO-No. 1090`), GDD sans plafond + `t_upper` optionnel. |
| `DE-6` | Pondération prévision / Markov | **`approved` (provisoire)** (`2026-12-27`) | Option `DE-6-A` (`experimental=True, calibrated=False`) : `precipitation_probability_max` Open-Meteo + Markov pur $p_0 P^k$, horizons `J+1..J+7`, poids décroissants (`0,85` à `0,40`), sous-classe figée `RainProbResult`. Protocole de calibration empirique conservé ouvert. |
| `QU-1` | Format imprimable de la fiche de localité UC-6 | **`approved`** (`2026-12-27`) | Option `QU-1-A` : CSV et JSON uniquement en v2.0.0 (`LocalityReport` + `kadi.io.write`) ; HTML/PDF différés ultérieurement. |
| `QU-4` | Public et comportement du mode simulation UC-8 | **`approved`** (`2026-12-27`, `DC-WE-04`) | Option `QU-4-B` : module isolé `kadi.weather.simulation.simulated_weather(..., seed=None)`, sans argument `simulated` sur `Weather(...)`, strictement hors réseau et hors cache réel. |

`D6` est désormais arbitrée dans [ADR-0010](../../adr/ADR-0010-chirps-and-geo-optional-extra.md) (qui remplacera la politique transitoire d'`ADR-0009` lors du lot d'implémentation post-T1). Les cinq demandes de changement `DC-WE-01` à `DC-WE-05` (incluant `FR-WE-21` Option B : zéro comblement par `0,0` des précipitations manquantes) doivent être formellement approuvées avant les lots d'implémentation correspondants.

### 3.2 Réserves antérieures à suivre sans les absorber dans cette phase

Les réserves de la Phase 3 restent ouvertes et doivent être rappelées dans les audits et revues de PR :

- `G4 / DE-3` : référentiels officiels de cultures et poids des contenants. Ne pas introduire de table officielle ou de poids local sans provenance, version, licence et validation métier.
- `QU-5` : gouvernance des tables de référence de cultures, marchés et contenants.
- `SPEC-006` : `CC-01`, `CC-02` et `FR-DA-30` à clarifier (et `FR-MA-07` en Phase 5).
- `D6` : arbitrée en Phase 4 T1 via `ADR-0010` (`D6-C`, extra `geo`) ; son exécution technique dans `pyproject.toml` reste planifiée post-T1.

La résolution de ces éléments doit être tracée dans le registre des décisions. Une clôture de phase sous réserves ne les clôt pas automatiquement.

### 3.3 Décision à ne pas anticiper

`D7` reste la porte d'entrée de la Phase 5 (`kadi.market`). Elle ne doit pas être résolue dans le périmètre de cette phase, sauf découverte d'une dépendance directe exigeant une demande de changement documentée.

## 4. Architecture cible

L'architecture cible suit la séparation définie dans `REACTORISATION.md` :

```text
kadi/weather/
├── __init__.py          # façade publique Weather et exports approuvés
├── location.py          # coordonnées, zone d'étude, zone agroclimatique
├── providers/
│   ├── __init__.py
│   ├── open_meteo.py    # récupération Open-Meteo, aucun calcul métier
│   ├── chirps.py        # récupération CHIRPS, si D6 est approuvée
│   └── soilgrids.py     # récupération SoilGrids, si retenue après audit
├── series.py            # validation, fusion et continuité des séries journalières
├── season.py            # onset et cessation
├── growth.py            # degrés-jours de croissance
├── water.py             # ET0, ruissellement et bilan hydrique
└── drought.py           # SPI, Markov, Hurst et probabilité de pluie
```

Les structures utilisées par plusieurs modules doivent rester dans `kadi._types`. Les structures propres à une fonctionnalité météo doivent rester dans le module qui les définit.

### 4.1 Dépendances autorisées

La cible architecturale de `kadi.weather` est limitée à :

- `kadi.errors` pour les exceptions v2 ;
- `kadi.config` pour les réglages explicites et immuables ;
- `kadi.cache` pour le cache partagé ;
- `kadi._http` pour les requêtes HTTP, délais, retry et backoff ;
- `kadi.io` uniquement lorsqu'une opération d'entrée-sortie le justifie.

Les modules météo ne doivent plus importer `kadi._legacy`, `kadi.exceptions`, `kadi._utils` ou les fournisseurs historiques `kadi._sources` une fois leur migration terminée.

`kadi.weather` et `kadi.market` ne doivent pas s'importer mutuellement. Le contrat partagé de probabilité de pluie est `kadi._types.RainForecast`, qui retourne `RainProbabilityResult`.

### 4.2 Contrats transversaux

- Aucun accès réseau, lecture de fichier ou initialisation du cache à l'import.
- Aucun appel réseau ni lecture de fichier dans `Weather(...)`.
- Aucun repli simulé implicite après échec d'un fournisseur.
- Les résultats qui combinent des données réelles et simulées portent `simulated=True`.
- Les résultats exposent `input_provenance` et l'identité des sources utilisées.
- Les unités sont explicites dans les noms ou les champs : `precip_mm`, `temp_min_c`, `temp_max_c`, `et0_mm`, etc.
- Les dates sont normalisées et les fuseaux horaires traités explicitement.
- Les objets de résultat publics sont nommés, immuables et typés, conformément à `FR-WE-74`.
- La construction de `Weather` ne doit pas charger les dépendances géospatiales optionnelles.

## 5. Lots de travail

### T0 - Audit initial et caractérisation

**Objectif :** établir une baseline reproductible et cartographier les dépendances avant toute modification.

- [x] Exécuter la suite historique `tests/weather/` dans `.kadi_venv` et relever le nombre exact de tests passés, ignorés et échoués (`131 passed, 193 warnings in 2,13 s` sur `ec0af4a`).
- [x] Exécuter et archiver la baseline Ruff (`155` erreurs météo, `83` partagés), Ruff format (`7/7` météo), mypy (actuel `0` sous `ignore_errors` vs strict temporaire `76` météo + `18` legacy), import-linter (`5/5 kept`) et couverture de `kadi/weather/` (`70,69 %` lignes / `68,18 %` combiné).
- [x] Mesurer les performances initiales pour les séries de 10 et 30 ans sur le profil de référence du dépôt (`water_balance` 10 ans `32,05 ms`, `onset`/`cessation` 30 ans `2,67`-`6,88 ms`, `hurst` 30 ans `229,79 ms`).
- [x] Inventorier les imports, les consommateurs et les effets de bord dans les sept fichiers météo (`docs/audit/phase-4/weather-dependency-map.md`).
- [x] Identifier les méthodes redondantes, alias, attributs mutables et chemins de dépréciation (`docs/audit/phase-4/weather-api-inventory.md`, 58 membres dépréciés + 4 `__getattr__`).
- [x] Cartographier les usages des clients Open-Meteo, CHIRPS et SoilGrids dans `weather`, `market`, les tests et les exemples.
- [x] Vérifier les contrats des composants v2 existants : `Settings`, `CacheStore`, `_http`, `KadiError`, `ProvenanceEntry`, `RainForecast` et `RainProbabilityResult`.
- [x] Inventorier les données d'oracle météo et leur provenance sans modifier aucun oracle existant de Phase 1 à 3 (`UC-2` GDD/SPI-3, `UC-3` ET0/bilan, FAO-56 Ex. 18).
- [x] Produire `docs/audit/phase-4/t0-audit-initial.md` et la matrice exigence / code / test / oracle / statut (`docs/audit/phase-4/weather-requirements-tests-matrix.csv`, `70` exigences).
- [x] Revue formelle et approbation du dossier T0 par le mainteneur (PR #350 fusionnée dans `refactor/v2.0.0` au SHA `7aed7d171139f101c620475fd98fade70702b8ae` ; ne vaut pas acceptation de `D6` ni autorisation des lots fonctionnels).

**Sortie T0 :** baseline archivée, inventaire d'imports, carte des consommateurs, écarts de contrats, risques et liste des décisions requises. Aucune suppression de code pendant T0.

### T1 - Décisions scientifiques, architecture et contrats

**Objectif :** lever les portes nécessaires et figer les contrats avant la réécriture des formules.

- [x] Trancher `D6` et rédiger l'ADR associé (`D6-C`, extra unifié `geo`, séparation SoilGrids ; `docs/adr/ADR-0010-chirps-and-geo-optional-extra.md`).
- [x] Trancher `DE-1` avec une source cartographique officielle versionnée (`DE-1-A` : UN SALB / HDX `cod-ab-ben`, polygone complet en Python pur `covers`, `DC-WE-01`).
- [x] Trancher `DE-2` avec références scientifiques et seuils exacts (`DE-2A-2` `transitional`, Sivakumar + Walter-Anyadike cumulatif, `DE-2C-3` 7 classes McKee, `DE-2D-1` SPI OMM calendaire, `DC-WE-02`/`DC-WE-03`).
- [x] Trancher `DE-6` avec justification et stratégie par horizon (`DE-6-A` provisoire `experimental=True, calibrated=False`, poids décroissants `J+1..J+7`, `RainProbResult`).
- [x] Trancher `QU-1` (`QU-1-A`, CSV/JSON uniquement) et `QU-4` (`QU-4-B`, module isolé `kadi.weather.simulation`, `DC-WE-04`).
- [x] Documenter les contrats des fournisseurs, des séries (`DC-WE-05` sur `FR-WE-21`), des résultats et de la façade dans `docs/specifications/contracts/weather-contracts.md`.
- [x] Documenter les sources et la provenance des paramètres de culture, de sol et de calcul hydrologique ainsi que les 12 oracles indépendants (`docs/audit/phase-4/t1-decisions-and-contracts-review.md` §8).
- [x] Ajouter les décisions approuvées au registre (`decision-register.md`) et à l'index ADR (`docs/adr/README.md`).
- [x] Définir les dépendances optionnelles finales et leurs tests d'absence (`ADR-0010` et `weather-contracts.md` §16).

**Sortie T1 :** portes arbitrées par le mainteneur (`docs/phase4-t1-decisions-contracts`, en attente de fusion PR vers `refactor/v2.0.0`), signatures publiques et schémas de données figés, critères de comparaison aux oracles acceptés, `DC-WE-01` à `DC-WE-05` tracées avant T2-T8.

### T2 - Localisation et configuration météo

**Objectif :** établir une localisation déterministe et immuable.

- [ ] Remplacer `Location` par une structure immuable avec annotations strictes.
- [ ] Valider les coordonnées finies, les plages latitude/longitude et la zone d'étude selon `DE-1`.
- [ ] Déterminer les zones `south`, `centre`, `north` et régimes `bimodal` / `unimodal` selon `DE-2`.
- [ ] Supprimer l'usage de `kadi._legacy.config`.
- [ ] Injecter explicitement les paramètres nécessaires ou les résoudre depuis `Settings`.
- [ ] Tester les limites, valeurs NaN/inf, coordonnées frontalières et immutabilité.

Exigences principales : `FR-WE-01` à `FR-WE-04`.

### T3 - Fournisseurs Open-Meteo et séries météo

**Objectif :** récupérer, valider et normaliser les observations et prévisions quotidiennes.

- [ ] Implémenter le fournisseur Open-Meteo derrière une interface injectable.
- [ ] Utiliser exclusivement `kadi._http` pour le transport HTTP.
- [ ] Gérer les prévisions de 1 à 16 jours et valider les horizons invalides.
- [ ] Définir les schémas de réponse et convertir les champs vers les unités canoniques.
- [ ] Implémenter la validation et la continuité des séries journalières.
- [ ] Interpoler les températures uniquement pour les trous autorisés de 1 à 3 jours.
- [ ] Appliquer la règle documentée pour les précipitations et préserver les trous plus longs comme valeurs manquantes.
- [ ] Ajouter la provenance par observation et par source.
- [ ] Couvrir les TTL : 24 heures pour les prévisions et 365 jours pour l'historique par défaut, surchargeables par argument.
- [ ] Tester les réponses malformées, les erreurs HTTP, le timeout, le retry, le cache froid, le cache chaud et l'expiration.

Exigences principales : `FR-WE-10`, `FR-WE-11`, `FR-WE-14` à `FR-WE-16`, `FR-WE-20` à `FR-WE-24`.

### T4 - CHIRPS, SoilGrids et dépendances géospatiales

**Objectif :** intégrer les sources complémentaires uniquement dans le périmètre approuvé par `D6`.

- [ ] Migrer CHIRPS uniquement si D6 confirme son maintien.
- [ ] Placer les dépendances raster et géospatiales dans l'extra approuvé, sans les importer à l'import de `kadi.weather`.
- [ ] Lever `ConfigurationError` avec la clé et l'extra attendus lorsque CHIRPS est demandé sans dépendances optionnelles.
- [ ] Exclure les dates CHIRPS dont la publication n'est pas acquise et les signaler explicitement.
- [ ] Ne jamais remplacer silencieusement des dates non publiées par des zéros ou des valeurs Open-Meteo.
- [ ] Établir la règle de fusion CHIRPS / Open-Meteo et tracer la source retenue jour par jour.
- [ ] Auditer le rôle de SoilGrids, sa dépendance réelle à l'extra géospatial, son cache et ses règles de repli.
- [ ] Supprimer tout fallback de classe de sol non documenté ou le rendre explicitement signalé et configurable.
- [ ] Prévoir des tests de fonctionnement avec l'extra installé et des tests d'absence de l'extra.
- [ ] Distinguer les tests réseau réels, non bloquants, des tests de transport simulé bloquants.

Exigences principales : `FR-WE-12`, `FR-WE-13`, `FR-WE-14`, `FR-WE-16`, `FR-WE-23`.

### T5 - Phénologie et degrés-jours de croissance

**Objectif :** transformer les séries météorologiques en indicateurs de saison et de croissance.

- [ ] Implémenter l'algorithme Sivakumar pour le régime unimodal selon le contrat approuvé.
- [ ] Implémenter Walter-Anyadike pour les régimes bimodaux selon le contrat approuvé.
- [ ] Implémenter la cessation et garantir qu'elle n'est jamais antérieure à l'onset de la même saison.
- [ ] Signaler `reliable=False` lorsque la climatologie dispose de moins de 30 ans de données, sans empêcher le calcul exploratoire.
- [ ] Implémenter les GDD journaliers avec `Tbase` et paramètres propres à chaque culture.
- [ ] Documenter la provenance, l'unité et la version de chaque paramètre cultural.
- [ ] Retourner le cumul, le pourcentage du cycle et le stade, avec plafonnement à 100 %.
- [ ] Distinguer données de température absentes et température sous le seuil de base.
- [ ] Supprimer les alias et paramètres dépréciés v1.x non retenus dans l'API v2.

Exigences principales : `FR-WE-30` à `FR-WE-36` et `FR-WE-40` à `FR-WE-44`.

### T6 - Hydrologie et bilan hydrique

**Objectif :** produire des indicateurs hydriques fondés sur des paramètres et unités vérifiables.

- [ ] Implémenter ET0 Hargreaves-Samani et comparer aux exemples de référence FAO-56.
- [ ] Implémenter ET0 FAO-56 Penman-Monteith et comparer à l'exemple de référence spécifié.
- [ ] Valider humidité, vent, rayonnement, températures et latitude.
- [ ] Définir les classes de sol supportées, leurs paramètres et leurs références.
- [ ] Implémenter le ruissellement SCS-CN avec ajustement de l'humidité antérieure.
- [ ] Implémenter le bilan hydrique journalier et les coefficients culturaux par stade.
- [ ] Vérifier les invariants : réserve et déficit bornés, conservation de la réserve utile maximale et absence de valeurs négatives impossibles.
- [ ] Retourner une erreur explicite si les séries requises sont absentes.
- [ ] Ajouter des tests de propriétés pour les invariants hydrologiques.

Exigences principales : `FR-WE-50` à `FR-WE-58`.

### T7 - Sécheresse et risque de pluie

**Objectif :** fournir des indicateurs statistiques corrects et reproductibles.

- [ ] Implémenter le SPI avec ajustement gamma, correction des cumuls nuls et transformation normale.
- [ ] Vérifier les minima de données : 30 fenêtres et au moins 10 cumuls positifs.
- [ ] Implémenter les classes SPI avec les bornes exactes approuvées en `DE-2`.
- [ ] Implémenter la matrice de transitions de Markov et ignorer les paires contenant des valeurs manquantes.
- [ ] Implémenter l'exposant de Hurst par la méthode R/S et documenter ses limites.
- [ ] Implémenter la probabilité de pluie en respectant la décision `DE-6`.
- [ ] Ignorer les prévisions NaN/inf sans produire artificiellement un risque maximal.
- [ ] Retourner une `RainProbabilityResult` typée, conforme au `Protocol` `RainForecast`.
- [ ] Tracer toutes les sources et indiquer `simulated=True` dès qu'une entrée est simulée.

Exigences principales : `FR-WE-60` à `FR-WE-67` et `FR-MA-39` pour le contrat météo consommé ultérieurement par Market.

### T8 - Façade `Weather` et cas d'utilisation UC-2 / UC-3

**Objectif :** exposer une API cohérente, sans effets de bord et vérifiée de bout en bout.

- [ ] Construire `Weather(lat, lon, name=None, ...)` sans appel réseau ni lecture de fichier.
- [ ] Charger les composants et les données uniquement à la première opération qui en a besoin.
- [ ] Réutiliser les données historiques déjà chargées au sein d'une même instance.
- [ ] Exposer les méthodes publiques définies par le contrat : `onset`, `cessation`, `growing_degree_days`, `drought`, `rain_probability`, `water_balance`, `forecast` et `history`.
- [ ] Retourner des dataclasses nommées et typées pour les résultats publics.
- [ ] Implémenter `simulated=True` uniquement si `QU-4` le confirme ; rendre les données synthétiques déterministes et marquées dans chaque résultat.
- [ ] Vérifier UC-2 : localité, saison, GDD, SPI et classe de sécheresse.
- [ ] Vérifier UC-3 : ET0, ruissellement, pluie efficace, évapotranspiration culturale, déficit, réserve utile et jours de stress.
- [ ] Préparer UC-6 uniquement dans le périmètre de format confirmé par `QU-1`.
- [ ] Vérifier l'échange `RainForecast` avec un faux consommateur Market sans importer `kadi.market` depuis `kadi.weather`.

Exigences principales : `FR-WE-70` à `FR-WE-74`, `FR-X-01`, `FR-X-02`, `FR-X-05`, `CC-05`, `CC-06` et `CC-07`.

### T9 - Qualité, audit et clôture

**Objectif :** établir les preuves de conformité du module et synchroniser les documents.

- [ ] Atteindre au moins 90 % de couverture de lignes et de branches pour `kadi.weather`.
- [ ] Maintenir au moins 85 % de couverture globale du paquet.
- [ ] Atteindre au moins 70 % de score de mutation sur les formules pures `water`, `drought`, `season` et `growth`.
- [ ] Obtenir 0 violation Ruff, formatage conforme et mypy strict sans erreur sur `kadi.weather`.
- [ ] Respecter `C901 <= 10` pour chaque fonction.
- [ ] Atteindre 100 % de docstrings sur l'API publique.
- [ ] Vérifier les règles `import-linter` et l'absence de dépendance circulaire avec `kadi.market`.
- [ ] Vérifier l'absence d'entrée-sortie à l'import et à la construction de `Weather`.
- [ ] Passer les tests bloquants hors ligne sur Python 3.12, 3.13 et 3.14.
- [ ] Garder les tests réseau réels isolés dans un job non bloquant ou nocturne ; un succès dû à `continue-on-error` ne vaut pas preuve d'accès réseau fiable.
- [ ] Mettre à jour `module-migration-registry.json` et `module-migration-status.md` avec le statut démontré.
- [ ] Produire la matrice exigences / tests / couverture, le rapport d'oracles, les résultats de sécurité et le rapport de clôture.
- [ ] Rappeler dans le rapport final les réserves Phase 3 non résolues, sans les fermer implicitement.

## 6. Organisation des tests

La suite historique `tests/weather/` sert de baseline et de source de caractérisation. Elle ne doit pas être supprimée avant que les tests v2 qui la remplacent aient été ajoutés et que les écarts aient été examinés.

Structure cible proposée :

```text
tests/
├── unit/
│   └── weather/
├── property/
│   └── weather/
├── security/
│   └── weather/
└── integration/
    └── weather/
```

- Tests unitaires : une règle ou un comportement par test.
- Tests de propriétés : invariants mathématiques, hydrologiques et temporels.
- Tests de sécurité : secrets, URL, TLS, erreurs, cache, chemins et imports optionnels.
- Tests d'intégration bloquants : UC-2 et UC-3 avec transports simulés et données versionnées.
- Tests réseau réels : job isolé et non bloquant, avec diagnostic explicite des indisponibilités de sources.

Chaque test porte le marqueur de l'exigence correspondante, par exemple `FR-WE-50`. Les jeux de données synthétiques utilisent une graine fixe. Les comparaisons numériques ont des tolérances explicites.

## 7. Découpage PR proposé

| Lot | Périmètre | Résultat attendu |
|---|---|---|
| T0 | Audit et baseline | Rapport d'audit sans changement fonctionnel |
| T1 | Décisions et contrats | ADR, contrats, sources et paramètres approuvés |
| T2 | Localisation | `Location` v2 validée et immuable |
| T3 | Open-Meteo et séries | Fournisseur injectable, cache et séries canoniques |
| T4 | CHIRPS / SoilGrids | Fournisseurs optionnels selon les décisions approuvées |
| T5 | Saison et croissance | Onset, cessation et GDD conformes aux oracles |
| T6 | Hydrologie | ET0 et bilan hydrique validés |
| T7 | Sécheresse et pluie | SPI, Markov, Hurst et `RainForecast` validés |
| T8 | Façade et intégration | `Weather`, UC-2 et UC-3 validés |
| T9 | Qualité et clôture | Couverture, CI, traçabilité et rapport de phase |

Une PR doit rester limitée à un lot cohérent. Chaque PR doit indiquer les exigences couvertes, les tests ajoutés, les écarts aux oracles, le résultat CI sur le SHA exact et les décisions éventuellement modifiées.

## 8. Règles de réalisation

- Utiliser `.kadi_venv` et les commandes `uv` du dépôt.
- Respecter ADR-0004 : aucune couche de compatibilité v1.x non approuvée.
- Respecter ADR-0006 : noms de code, commentaires, messages d'erreur, docstrings et documentation technique en anglais.
- Garder les noms de fonctions, classes et variables courts, descriptifs et en anglais.
- Écrire des docstrings complètes pour les fonctions publiques.
- Éviter les appels réseau directs et les implémentations locales de retry.
- Ne jamais transformer une indisponibilité de source en données simulées non signalées.
- Ne pas modifier les contrats ou les formules uniquement pour faire passer un test.
- Toute modification d'exigence, de formule scientifique, de dépendance ou de seuil doit être couverte par une décision documentée.
- Ne supprimer un module legacy, un client partagé ou une suite historique qu'après inventaire de tous ses consommateurs et validation du remplacement.
- Le rôle Dev/mainteneur approuve les modifications et les nouveaux noms publics avant implémentation.

## 9. Critères de sortie de la Phase 4

La Phase 4 ne peut être déclarée terminée que lorsque les critères suivants sont satisfaits :

- [ ] Les décisions `D6`, `DE-1`, `DE-2` et `DE-6` sont approuvées ou leur report est explicitement accepté avec impact documenté.
- [ ] Les décisions `QU-1` et `QU-4` sont résolues ou leur report est documenté.
- [ ] Les contrats de localisation, fournisseurs, séries, phénologie, croissance, hydrologie, risque et façade sont documentés.
- [ ] Les exigences `FR-WE-*` applicables sont reliées à des tests probants et à des oracles identifiés.
- [ ] UC-2 et UC-3 passent de bout en bout sur la CI bloquante.
- [ ] SPI, ET0, GDD, onset et cessation sont conformes aux oracles acceptés.
- [ ] Le contrat `RainForecast` est vérifié sans dépendance circulaire.
- [ ] Les résultats publics sont typés, immuables et portent la provenance et l'état `simulated`.
- [ ] Aucun accès réseau ou fichier n'est déclenché à l'import ou à la construction de la façade.
- [ ] Le module atteint au moins 90 % de couverture lignes et branches et les exigences de mutation et de qualité statique sont respectées.
- [ ] Les dépendances optionnelles sont validées avec et sans extra.
- [ ] Les tests hors ligne sont bloquants et les tests réseau réels sont isolés et diagnostiquables.
- [ ] Le registre de migration et le rapport d'audit reflètent exactement l'état livré.
- [ ] Les réserves antérieures (`G4`/`DE-3`, `QU-5`, `SPEC-006`) sont toujours suivies et non clôturées par effet de bord.
- [ ] Le rapport de clôture précise les réserves restantes, les décisions, les preuves CI et le SHA exact.

Le statut `kadi.weather` ne peut passer à `quality_validated` qu'après satisfaction et revue de ces critères. La promotion ne doit pas être fondée uniquement sur des tests historiques verts.

## 10. Première séquence opérationnelle

1. Synchroniser la branche cible après la fusion de la PR #349 de synchronisation documentaire.
2. Créer la branche de travail Phase 4 depuis la dernière tête de `refactor/v2.0.0`.
3. Exécuter T0 sans suppression ni réécriture et produire l'audit initial.
4. Traiter D6 et les décisions métier/scientifiques d'entrée avant de figer les contrats.
5. Faire approuver le plan T1, les contrats et les signatures publiques.
6. Démarrer T2 à T8 dans des PR isolées, avec preuves de tests et CI.
7. Clôturer avec T9 uniquement après revue du mainteneur et validation des critères de sortie.

**La Phase 4 commence par l'audit et la résolution des portes. Le démarrage de la réécriture métier reste conditionné par les décisions non résolues.**
