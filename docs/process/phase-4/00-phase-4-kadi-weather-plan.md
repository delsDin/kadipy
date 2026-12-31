# Phase 4 - Plan d'implémentation de `kadi.weather`

| Champ | Valeur |
|---|---|
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| Phase | 4 - Agroclimatologie et météo |
| Module principal | `kadi.weather` |
| Environnement | `.kadi_venv` |
| Statut | T0 fusionné (`7aed7d1`, `38acd47`) ; T1 et nomenclature publique fusionnés (`c75576b`, `ab50bf8`) ; T2 fusionné dans `refactor/v2.0.0` (PR #354 `e201b04`, PR #355 `34a5960`, PR #356 `9cdaba7`, CI `17/17` verte sur `442d65b`) ; T3 fusionné dans `refactor/v2.0.0` (PR #357 `3606709`, PR #358 `9a12bc4`, PR #359 `50dd014`, CI `17/17` verte sur `502ecd8`) ; T4 fusionné dans `refactor/v2.0.0` (PR #360 `b4433b6`, PR #361 `be847c3`, `17/17` contrôles CI bloquants verts sur `52928aa`) ; T5 (`season`/`growth`) fusionné dans `refactor/v2.0.0` (PR #362 `f5aa204`, PR #363 `347ada1`, tête revue `18aca98`, `17/17` contrôles CI bloquants verts + job réseau non bloquant terminé séparément) ; T6 (`water` + `Weather.water_balance`/`water_balance_report` conformes `CR-0004` / `DC-WE-06`) fusionné dans `refactor/v2.0.0` (PR #365 `bea7670`, PR #364 `bb25898`, PR #366 `6cc2c36`, tête revue `e3fe89e`, `17/17` contrôles CI bloquants verts + job réseau non bloquant terminé séparément) ; T7 (`drought` conforme `CR-0005` / `DC-WE-03` + `DE-6-A` et durcissement *fail-closed* `Option A`) fusionné et clôturé dans `refactor/v2.0.0` (PR #367 `02fad73`, PR #368 `ce27741`, PR #369 `267e2a5`, tête revue `61947d9`, `17/17` contrôles CI bloquants verts + job réseau non bloquant terminé avec succès) ; T8 (`Weather` v2 pure, `report.py`, simulation isolée `simulation.py` conforme `CR-0006` / `DC-WE-04`, ponts `kadi.market` et cas d'utilisation `UC-2`/`UC-3`/`UC-5`/`UC-6`/`UC-8`) fusionné dans `refactor/v2.0.0` (PR #370 `4b7a2e0`, PR #371 `055b7b1`, tête revue `6a83044`, `17/17` contrôles CI bloquants verts + job réseau non bloquant terminé avec succès, `18/18` checks verts) ; lot final T9 (audit qualité, mutation, retrait physique legacy et clôture `kadi.weather`) non démarré ; validations externes d'experts maintenues en suivi ; `kadi.weather` conservé à `not_started` dans le registre de migration jusqu'à T9. |
| Branche de travail proposée | `docs/phase4-t8-closure-sync` (synchronisation de clôture T8 avant préparation du lot final T9) |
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

| ID | Sujet | État actuel | Décision / suivi |
|---|---|---|---|
| `D6` | CHIRPS et architecture géospatiale | **`approved` (mainteneur ; avis agronome suivi avant T4)** (`2026-12-27`, `ADR-0010`) | Option `D6-C` : Open-Meteo par défaut, CHIRPS v3.0 optionnel explicite derrière l'extra unifié `geo`, SoilGrids strictement hors `geo`. Migration `pyproject.toml` planifiée post-T1. |
| `DE-1` | Limites de la zone d'étude au Bénin | **`approved` (mainteneur ; `CR-0001`/`DC-WE-01` `approved`/`applied` le `2026-12-27` ; suivi géomaticien optionnel)** | Option `DE-1-A` : polygone national ADM0 complet non simplifié UN SALB / HDX `cod-ab-ben` (`CRS84`, `CC BY 3.0 IGO`) compilé dans le module Python pur `_benin_boundary.py` (zéro lecture fichier au constructeur `FR-WE-70`), règle `covers` sans tampon (0 `shapely`) ; alignement ultérieur de `check_coordinates` planifié. |
| `DE-2` | Seuils agroclimatiques, phénologie et SPI | **`approved` en orientation T1 (`2026-12-27`) ; `CR-0002`/`DC-WE-02` `implemented` (T2/T5) ; `CR-0005`/`DC-WE-03` `implemented` (T7 PR #367 `02fad73` + PR #368 `ce27741`) ; validation agronome/climatologue en attente** | Régime `transitional` pour `centre`, Sivakumar + Walter-Anyadike cumulatif + `cessation >= onset` + `reliable >= 30y`, 7 classes McKee / OMM (`extremely_wet`, `very_wet`, `moderately_wet`, `near_normal`, `moderately_dry`, `severely_dry`, `extremely_dry`), SPI stratifié mois calendaire OMM (`WMO-No. 1090`), GDD sans plafond + `t_upper` optionnel. |
| `DE-6` | Pondération prévision / Markov | **`approved` (mainteneur, score expérimental ; alignement d'événement, calibration et avis climatologue en attente)** (`2026-12-27`) | Option `DE-6-A` (`experimental=True, calibrated=False, event_aligned=False`) : score expérimental de risque pluvieux dans `[0, 1]` combinant le proxy horaire max Open-Meteo (`precipitation_probability_max`, `> 0,1 mm`) et Markov journalier pur $p_0 P^k$ (`min_mm = 1,0 mm` défaut), sans prétendre à une équivalence d'événements ; horizons `J+1..J+7`, poids décroissants (`0,85` à `0,40`), sous-classe figée `RainProbResult` (`DailyRainProb.prob`). Protocole d'ensemble journalier + calibration empirique conservé ouvert. |
| `QU-1` | Format imprimable de la fiche de localité UC-6 | **`approved` (mainteneur + implémenté T8 PR #371 `055b7b1` ; consultation conseiller terrain post-v2.0.0)** (`2026-12-27` / `2026-12-31`) | Option `QU-1-A` : CSV et JSON uniquement en v2.0.0 (`LocalityReport` + `export_locality_report` via `kadi.io.write`) ; HTML/PDF différés ultérieurement. |
| `QU-4` | Public et comportement du mode simulation UC-8 | **`approved` (mainteneur ; `CR-0006`/`DC-WE-04` `implemented` PR #370 `4b7a2e0` + PR #371 `055b7b1` ; consultation formateur externe `pending`)** | Option `QU-4-B` : module isolé `kadi.weather.simulation` (`simulated_weather(..., seed=None, clock=None)` et `SyntheticWeatherProvider` strictement hors `kadi.weather.__all__`), sans argument `simulated` sur `Weather(...)`, strictement hors réseau et hors cache persistant (`CR-0006`). |

`D6` est désormais arbitrée dans [ADR-0010](../../adr/ADR-0010-chirps-and-geo-optional-extra.md) (qui remplacera la politique transitoire d'`ADR-0009` lors du lot d'implémentation post-T1). L'état des six demandes de changement normatives (distinct des orientations scientifiques T1 et des consultations externes encore en attente) est le suivant :

1. **`CR-0001` (`DC-WE-01`, polygone national ADM0 du Bénin) :** `implemented` (normatif PR #354 `e201b04`, code T2 PR #355 `34a5960`).
2. **`CR-0002` (`DC-WE-02`, régime `transitional` pour `centre`) :** `implemented` (normatif PR #354 `e201b04`, `Location` T2 PR #355 `34a5960`, `season` T5 PR #362 `f5aa204` ; suivi agronome/climatologue maintenu ouvert).
3. **`CR-0005` (`DC-WE-03`, SPI stratifié par mois calendaire OMM `WMO-No. 1090`, exclusion des mois incomplets, 7 classes McKee et règles `NaN`/blocs complets Hurst, `FR-WE-60`, `FR-WE-61`, `FR-WE-62`, `FR-WE-65`, `UC-2`) :** `implemented` et fusionnée dans `refactor/v2.0.0` (`2026-12-30`/`2026-12-31`, normatif PR #367 `02fad73`, `EXIGENCE.md` `SHA-256 2478dae8...`, `USE-CASE.md` `SHA-256 28a2a5d5...`, implémentation et tests T7 PR #368 `ce27741`, `17/17` contrôles CI bloquants verts sur `61947d9`).
4. **`CR-0006` (`DC-WE-04`, module de simulation isolé `kadi.weather.simulation`, `FR-WE-73`, `UC-2` A3, `UC-8`) :** `implemented` et fusionnée dans `refactor/v2.0.0` (`2026-12-31`, normatif PR #370 `4b7a2e0`, `EXIGENCE.md` `SHA-256 ff0564f9...`, `USE-CASE.md` `SHA-256 91754e21...`, implémentation, durcissement post-revue et tests T8 PR #371 `055b7b1`, `17/17` contrôles CI bloquants verts + job réseau non bloquant terminé avec succès sur `6a83044` ; consultation formateur externe maintenue `pending`).
5. **`CR-0003` (`DC-WE-05`, précipitations manquantes conservées à `NaN`, `FR-WE-21`) :** `implemented` et fusionnée dans `refactor/v2.0.0` (`2026-12-28`, normatif PR #357 `3606709`, `EXIGENCE.md` `SHA-256 f0f660da...`, implémentation et tests T3 PR #358 `9a12bc4`, CI `17/17` verte sur `502ecd8`).
6. **`CR-0004` (`DC-WE-06`, bilan hydrique FAO-56 Chapitre 8 avec `RAW`, `Ks` effectif réalisé, `ETa`, demande non satisfaite, percolation profonde, fermeture massique exacte, amorçage AMC pré-période `prior_precip_mm` + repli neutre AMC II, clarification descriptive de `ksat_mm_h` et rejet strict des précipitations manquantes, `FR-WE-54`, `FR-WE-56`, `FR-WE-58`, `UC-3`) :** `implemented` et fusionnée dans `refactor/v2.0.0` (`2026-12-29`, normatif PR #365 `bea7670` + amendement `1A-i`/`2A`/`3A`/`4A` et implémentation T6 PR #364 `bb25898`, `EXIGENCE.md` `SHA-256 1575d8d8...`, `USE-CASE.md` `SHA-256 6cdce9ab...`, `17/17` contrôles CI bloquants verts sur `e3fe89e`).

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

L'architecture cible suit la séparation définie dans `REACTORISATION.md` et contractualisée dans `docs/specifications/contracts/weather-contracts.md` :

```text
kadi/weather/
├── __init__.py          # exports publics approuvés (sans I/O ni import lourd à l'import)
├── _benin_boundary.py   # module interne Python pur des coordonnées ADM0 UN SALB (0 lecture fichier au constructeur)
├── location.py          # Location, zones south/centre/north, régimes bimodal/transitional/unimodal, covers Python pur
├── providers.py         # protocoles + OpenMeteoProvider (défaut), ChirpsProvider (extra geo), SoilGridsProvider (base)
├── series.py            # validation, continuité, fusion et provenance jour par jour
├── season.py            # onset (Sivakumar / Walter-Anyadike cumulatif) et cessation (>= onset)
├── growth.py            # degrés-jours de croissance (GDD) et CROP_PARAMS
├── water.py             # ET0 Hargreaves/Penman-Monteith, ruissellement SCS-CN, bilan hydrique FAO-56 Ch. 8 (RAW/Ks/ETa/DP) et rapport multi-cultures
├── drought.py           # SPI OMM calendaire (7 classes McKee), Markov, Hurst et probabilité de pluie (RainProbResult)
├── report.py            # LocalityReport et export CSV/JSON (UC-6, QU-1-A)
├── simulation.py        # point d'entrée isolé simulated_weather(..., seed=None) (UC-8, QU-4-B)
└── session.py           # façade Weather conforme au Protocol RainForecast
```

Les structures utilisées par plusieurs modules restent dans `kadi._types` (`ProvenanceEntry`, `RainForecast`, `RainProbabilityResult`). Les structures propres à une fonctionnalité météo restent dans leur module propriétaire (`RainProbResult(RainProbabilityResult)` et `DailyRainProb` dans `kadi.weather.drought`).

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

- Aucun accès réseau, lecture de fichier ou initialisation du cache à l'import (`CC-07`).
- Aucun appel réseau, lecture de fichier (`open`/`json.load`), écriture ni initialisation de `CacheStore` dans `Location(...)` ou `Weather(...)` (`FR-WE-70`) ; la géométrie du Bénin est chargée comme constantes Python pures compilées (`_benin_boundary.py`).
- Aucun repli simulé implicite après échec d'un fournisseur (`CC-01`) ; la simulation est strictement isolée dans `kadi.weather.simulation.simulated_weather(..., seed=None)` (`QU-4-B`, `DC-WE-04`).
- Les résultats qui combinent des données réelles et simulées portent `simulated=True` (`CC-05`).
- Les résultats exposent `input_provenance` et l'identité des sources utilisées (`CC-06`).
- Les unités sont explicites dans les noms ou les champs : `precip_mm`, `temp_min_c`, `temp_max_c`, `et0_mm`, etc. (`CC-13`).
- Les dates sont normalisées et les fuseaux horaires traités explicitement (`CC-12`).
- Les objets de résultat publics sont nommés, immuables et typés, conformément à `FR-WE-74`.
- La construction de `Weather` ne doit pas charger les dépendances géospatiales optionnelles (`ADR-0010`).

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
- [x] Trancher `DE-6` avec justification et stratégie par horizon (`DE-6-A` score expérimental `experimental=True, calibrated=False, event_aligned=False`, poids décroissants `J+1..J+7`, `RainProbResult` / `DailyRainProb.prob`).
- [x] Trancher `QU-1` (`QU-1-A`, CSV/JSON uniquement) et `QU-4` (`QU-4-B`, module isolé `kadi.weather.simulation`, `DC-WE-04`).
- [x] Documenter les contrats des fournisseurs, des séries (`DC-WE-05` sur `FR-WE-21`), des résultats et de la façade dans `docs/specifications/contracts/weather-contracts.md`.
- [x] Documenter les sources et la provenance des paramètres de culture, de sol et de calcul hydrologique ainsi que les 12 oracles indépendants (`docs/audit/phase-4/t1-decisions-and-contracts-review.md` §8).
- [x] Ajouter les décisions approuvées au registre (`decision-register.md`) et à l'index ADR (`docs/adr/README.md`).
- [x] Définir les dépendances optionnelles finales et leurs tests d'absence (`ADR-0010` et `weather-contracts.md` §16).

**Sortie T1 :** dossier T1 et nomenclature publique fusionnés dans `refactor/v2.0.0` (PR #352 `c75576b`, PR #353 `ab50bf8`), signatures publiques, immutabilité tabulaire (`.to_dataframe()`) et schémas de données figés, critères de comparaison aux oracles acceptés. À la clôture de T1, `DC-WE-03`, `DC-WE-04` et `DC-WE-05` restaient `not_opened` / `not_applied` ; depuis, toutes les six demandes de changement (`CR-0001`/`DC-WE-01` à `CR-0006`/`DC-WE-04`) ont été formellement approuvées, appliquées et implémentées au fil des lots T2 à T8 (PR #354 à PR #371).

### T2 - Localisation et configuration météo

**Objectif :** établir une localisation déterministe et immuable sans aucune lecture de fichier au constructeur (`FR-WE-70`).

- [x] Remplacer `Location` par une structure immuable (`@dataclass(frozen=True, slots=True)`) avec annotations strictes (`kadi/weather/location.py`).
- [x] Générer hors ligne `kadi/weather/_benin_boundary.py` (polygone ADM0 complet UN SALB / HDX `cod-ab-ben`, `CRS84`, `CC BY 3.0 IGO`, constantes Python pures compilées via `scripts/generate_benin_boundary.py`) et valider les coordonnées par `covers` Python pur sans tampon ni `shapely` (`DE-1-A`, `CR-0001`/`DC-WE-01`).
- [x] Déterminer les zones `south`, `centre`, `north` et régimes `bimodal`, `transitional` (`centre`), `unimodal` selon `DE-2` (`CR-0002`/`DC-WE-02`).
- [x] Supprimer l'usage de `kadi._legacy.config` (dans `location.py` et `session.py`, avec retrait de `WeatherSession` dès T2).
- [x] Injecter explicitement les paramètres nécessaires ou les résoudre depuis `Settings` (constructeur `Weather` sans I/O + protocoles `kadi/weather/providers.py`).
- [x] Tester les limites, valeurs NaN/inf, coordonnées frontalières (dont Lomé, Gaya, Karimama), l'absence stricte de lecture de fichier au constructeur (`FR-WE-70`) et l'immutabilité (`tests/unit/weather/test_location.py`, `tests/property/weather/test_location_properties.py`, `tests/security/weather/test_weather_initialization.py`, `tests/performance/weather/test_location_performance.py`).

Exigences principales : `FR-WE-01` à `FR-WE-04`, `FR-WE-70`, `CC-07`.

**Sortie T2 :** fusionné dans `refactor/v2.0.0` le `2026-12-28` (Étape 0 : PR #354 `e201b04` ; implémentation complète : PR #355 `34a5960afe84c2bef6c9ed0977601ed36a734c23`, tête PR `442d65b`, CI `17/17` verte sur Python `3.12`/`3.13`/`3.14`, `100 %` lignes/branches sur `location.py`, `_benin_boundary.py` et `providers.py`, index statique `256` bandes `BENIN_ADM0_Y_STRIPS`, validateur topologique harmonisé indépendant de l'orientation). Les réserves antérieures (`G4`/`DE-3`, `QU-5`, `SPEC-006`, `D7`), les consultations externes en attente et le statut `not_started` de `kadi.weather` dans le registre restent inchangés. La porte normative d'entrée de T3 (`CR-0003` / `DC-WE-05` sur `FR-WE-21`) a été approuvée, appliquée et fusionnée le `2026-12-28` via PR #357 (`3606709`).

### T3 - Fournisseurs Open-Meteo et séries météo

**Objectif :** récupérer, valider et normaliser les observations et prévisions quotidiennes.

- [x] Implémenter le fournisseur Open-Meteo derrière une interface injectable (`OpenMeteoProvider`, source par défaut selon `ADR-0010`).
- [x] Utiliser exclusivement `kadi._http` pour le transport HTTP.
- [x] Gérer les prévisions de 1 à 16 jours (incluant `precipitation_probability_max`) et valider les horizons invalides (`ValidationError(argument="days")`).
- [x] Définir les schémas de réponse et convertir les champs vers les unités canoniques (plus `include_penman_vars` optionnel avec conversion FAO-56 Eq. 47).
- [x] Implémenter la validation (`validate_weather_series`) et la continuité des séries journalières (`build_daily_series`, `WeatherSeries`, contrat pur `merge_precipitation_series`).
- [x] Interpoler les températures uniquement pour les trous intérieurs autorisés de 1 à 3 jours (comptage en jours calendaires distincts `filled_temp_gap_days`).
- [x] Formaliser, approuver et appliquer la porte normative `CR-0003` / `DC-WE-05` dans `EXIGENCE.md` (`FR-WE-21` Option B, `2026-12-28`, PR #357 `3606709`).
- [x] Implémenter dans `kadi/weather/series.py` la politique `FR-WE-21` Option B issue de `CR-0003` / `DC-WE-05` : ne jamais combler par `0,0` les précipitations manquantes (conserver `NaN` et compter `missing_precip_days`).
- [x] Ajouter la provenance UTC par récupération (`ProvenanceEntry`) et la colonne `source` par jour.
- [x] Couvrir les TTL : 24 heures pour les prévisions et 365 jours pour l'historique par défaut, surchargeables par argument, via `kadi.cache.CacheStore` sans `pickle`.
- [x] Tester les réponses malformées, les erreurs HTTP, le timeout, le retry, le cache froid, le cache chaud, l'expiration et la sécurité hors ligne (rejeu des 3 JSON gelés `tests/reference/`).

Exigences principales : `FR-WE-10`, `FR-WE-11`, `FR-WE-14` à `FR-WE-16`, `FR-WE-20` à `FR-WE-24` (`FR-WE-23` partiel jusqu'à la fusion réelle CHIRPS/Open-Meteo en T4).

**Sortie T3 :** fusionné dans `refactor/v2.0.0` le `2026-12-28` (Étape 0 `CR-0003`/`DC-WE-05` : PR #357 `3606709` ; implémentation complète et corrections post-revue : PR #358 `9a12bc43d9e7416b8e63b1adf8bb84c6c3ca2962`, tête PR `502ecd8e1af7d688989e733682631be3e6ed366b`, CI `17/17` verte sur Python `3.12`/`3.13`/`3.14` incluant `Mypy targeted (blocking)` sur `kadi/weather/series.py` et `kadi/weather/providers.py`, `99 %` lignes/branches sur `series.py` et `providers.py`, rapport archivé dans `docs/audit/phase-4/t3-open-meteo-series-validation.md`). T4 (`ChirpsProvider`, `SoilGridsProvider`, fusion réelle `FR-WE-23`, bascule extra `geo`) reste non démarré ; les réserves antérieures (`G4`/`DE-3`, `QU-5`, `SPEC-006`, `D7`), les consultations externes en attente et le statut `not_started` de `kadi.weather` dans le registre restent inchangés.

### T4 - CHIRPS, SoilGrids et dépendances géospatiales

**Objectif :** intégrer CHIRPS v3.0 en fournisseur optionnel explicite derrière `extra="geo"` et SoilGrids hors `geo`, conformément à `ADR-0010` (`D6-C`).

- [x] Implémenter `ChirpsProvider` sur l'arborescence officielle CHIRPS v3.0 (`https://data.chc.ucsb.edu/products/CHIRPS/v3.0/daily/final/rnl`), activé uniquement sur demande explicite (suivi agronome complémentaire maintenu ouvert).
- [x] Basculer `pyproject.toml` et `uv.lock` vers l'extra unifié `geo` (`xarray`, `netCDF4`, `shapely`, `rioxarray`, `rasterio` hors base ; mise à jour coordonnée de `kadi.io.netcdf`, `kadi.processing.normalize` et `ADR-0009` `Superseded by ADR-0010`), sans aucun import avide à l'import de `kadi.weather`.
- [x] Lever `ConfigurationError` avec `key="rasterio"` et `extra="geo"` lorsque CHIRPS est demandé sans dépendances optionnelles (et `extra="geo"` sur `read_netcdf`, `write_netcdf` et `add_geometry`).
- [x] Exclure les dates CHIRPS dont la publication officielle Final (3e semaine du mois suivant, `availability_lag_days=21`) n'est pas acquise et les lister dans `unpublished_dates`.
- [x] Ne jamais remplacer silencieusement des dates non publiées ou NoData par des zéros ou des valeurs Open-Meteo (`CC-01`, `CR-0003`/`DC-WE-05`).
- [x] Établir la règle de fusion explicite CHIRPS / Open-Meteo (`fetch_merged_history` + `merge_precipitation_series`) et tracer la source retenue jour par jour (`FR-WE-23`).
- [x] Implémenter `SoilGridsProvider` strictement hors `geo` (`kadi._http` + `CacheStore`, TTL 365 j, table immuable `WRB_TO_SOIL_CLASS` 32 groupes), sans aucun fallback silencieux `"ferrugineux"` (`SourceUnavailableError` si indisponible ou classe WRB non mappée).
- [x] Prévoir la matrice CI avec (`--extra geo`) et sans (`tests-no-geo`) `kadipy[geo]` ainsi que des tests d'absence de l'extra.
- [x] Distinguer les tests réseau réels, non bloquants (`tests/integrations/test_weather_integration.py`), des tests de transport simulé bloquants (`tests/integration/weather/test_chirps_soilgrids_transport.py`).

Exigences principales : `FR-WE-12`, `FR-WE-13`, `FR-WE-14`, `FR-WE-16`, `FR-WE-23`, `FR-WE-53` (fournisseur SoilGrids), `FR-IO-30`, `FR-DA-36`.

**Sortie T4 :** fusionné dans `refactor/v2.0.0` le `2026-12-28` par la PR #360 (`b4433b64a2c14741f12686fcb3c1e94f7d45f44c`, tête revue `52928aa9bbe10a55f9baaccf7a87a3b53181a36b` incluant la validation stricte des CRS CHIRPS et la transformation `rasterio.warp.transform`, `17/17` contrôles CI bloquants verts sur Python `3.12`/`3.13`/`3.14` + `tests-no-geo` + `quality-gate` + `Gitleaks` + `CodeQL`, job réseau non bloquant `Tests d'intégration (réseau réel)` terminé séparément, rapport archivé dans `docs/audit/phase-4/t4-chirps-soilgrids-geo-validation.md`). T5 (`season`/`growth`) reste non démarré ; `FR-WE-53` demeure partielle côté table hydrologique jusqu'à T6 ; les réserves antérieures (`G4`/`DE-3`, `QU-5`, `SPEC-006`, `D7`), `DC-WE-03`/`DC-WE-04`, les consultations externes en attente et le statut `not_started` de `kadi.weather` dans le registre restent inchangés.

### T5 - Phénologie et degrés-jours de croissance

**Objectif :** transformer les séries météorologiques en indicateurs de saison et de croissance (modules purs `kadi.weather.season` et `kadi.weather.growth`, suivi agronome `PARAM-WE-02` maintenu ouvert).

- [x] Implémenter l'algorithme Sivakumar (1988) pour le régime `unimodal` selon le contrat approuvé (`kadi/weather/season.py`).
- [x] Implémenter Walter-Anyadike cumulatif progressif pour les régimes `bimodal` et `transitional` (retournant `(S1, S2)`, `onset_2=None` autorisé et protégé sur saison sèche `< 50,8 mm`).
- [x] Implémenter la cessation à rebours (`>= 20 mm`) et garantir qu'elle n'est jamais antérieure à l'onset de la même saison (`duration_days_1`/`duration_days_2` calculés dans tous les régimes).
- [x] Signaler `reliable=False` lorsque la climatologie dispose de moins de 30 années calendaires complètes sans `NaN`, sans empêcher le calcul exploratoire.
- [x] Implémenter les GDD journaliers (`FR-WE-40` sans plafond par défaut + `t_upper: float | None = None` avant moyenne) avec `Tbase` et paramètres propres à chaque culture (`kadi/weather/growth.py`).
- [x] Documenter la provenance, l'unité et le statut provisoire de chaque paramètre cultural (`CROP_PARAMS` + `docs/audit/phase-4/t5-scientific-parameters-register.md`, sans créer de table bloquée par `G4 / DE-3`).
- [x] Retourner le cumul, le pourcentage du cycle et le stade, avec plafonnement à 100 %.
- [x] Distinguer données de température absentes (`DataError`) et température sous le seuil de base (`0,0`).
- [x] Supprimer les alias et paramètres dépréciés v1.x non retenus dans l'API v2 (zéro alias `"manioc"` dans `CROP_PARAMS` ; retrait de `Phenology` historique coordonné avec la bascule homogène de `Weather` en T8, arbitrage `1A`).

Exigences principales : `FR-WE-30` à `FR-WE-36` et `FR-WE-40` à `FR-WE-44`.

**Sortie T5 :** fusionné dans `refactor/v2.0.0` le `2026-12-28` par la PR #362 (`f5aa204b43f8e861832bec8706c3398d5a9bf9ea`, tête revue `18aca98630b070c37c4802e5d875569bf7ebde3d` incluant l'alignement de `CROP_PARAMS["sorghum"].t_base_c` à `11.0 °C` selon Hammer, Carberry & Muchow, 1993, `17/17` contrôles CI bloquants verts sur Python `3.12`/`3.13`/`3.14` + `tests-no-geo` + `quality-gate` + `Gitleaks` + `CodeQL`, job réseau non bloquant `Tests d'intégration (réseau réel)` terminé séparément, rapport archivé dans `docs/audit/phase-4/t5-season-growth-validation.md`, `season.py` `98 %` et `growth.py` `99 %` lignes/branches, oracle gelé UC-2 exact `2004.35` / `1906.30`, `pytest tests/` `1 358 passed, 1 skipped, 6 deselected`, doctests `11 passed` séparés). T6 (`water`) reste non démarré ; la bascule homogène de la façade `Weather` reste différée à T8 (`1A`) ; les réserves antérieures (`G4`/`DE-3`, `QU-5`, `SPEC-006`, `D7`), `DC-WE-03`/`DC-WE-04`, les consultations externes en attente (dont validation INRAB sur `CROP_PARAMS.gdd_required`) et le statut `not_started` de `kadi.weather` dans le registre restent inchangés.

### T6 - Hydrologie et bilan hydrique

**Objectif :** produire des indicateurs hydriques fondés sur des paramètres et unités vérifiables (`kadi.weather.water` + migration `Weather.water_balance` / `Weather.water_balance_report` selon arbitrage `1B` ; suivi agronome/pédologue/hydrologue sur `PARAM-WE-01`, `03`, `04` maintenu ouvert).

- [x] Implémenter ET0 Hargreaves-Samani (`et0_hargreaves`) et comparer aux exemples de référence FAO-56 (`OR-WE-07` exact : `543,3461 mm`).
- [x] Implémenter ET0 FAO-56 Penman-Monteith complet (`et0_penman_monteith`, `elevation_m`, `lat_deg`, `day_of_year`, `relative_humidity_pct` ou `rh_min_pct`/`rh_max_pct`) et comparer à l'exemple 18 de la FAO-56 (`OR-WE-08` : `3,8801 mm/j` Eq. 17 vs `3,9 mm/j` publié ; `3,7873 mm/j` Eq. 19).
- [x] Valider humidité (`[0, 100] %`), vent (`>= 0`), rayonnement (`>= 0`), températures, altitude (`[-500, 9000] m`) et latitude (`[-90, 90]`).
- [x] Définir les classes de sol supportées en anglais (`ferruginous`, `ferrallitic`, `sandy`, `loamy`), leurs paramètres (`SOIL_PARAMS`, `soil_parameters`), leur provenance provisoire explicite et l'injection `SoilParameters` (`2B-1`).
- [x] Implémenter le ruissellement SCS-CN (`runoff`) avec ajustement de l'humidité antérieure AMC I/II/III (`2C-1`, `OR-WE-09`), amorçage pré-période (`prior_precip_mm`, extraction automatique des jours contigus finis pré-`start`) et repli neutre AMC II lorsque `< 5` jours antérieurs sont connus (`1A-i`, `FR-WE-56`).
- [x] Implémenter le bilan hydrique journalier FAO-56 Chapitre 8 (`water_balance`, `WaterBalanceResult`, `CROP_DEPLETION_FRACTION`, `crop_depletion_fraction`, `depletion_fraction` et `prior_precip_mm` optionnels, `Ks` effectif réalisé sur très faibles `TAW`, `CR-0004` / `DC-WE-06`), le rapport multi-cultures (`water_balance_report`, `WaterBalanceReport`, `FR-X-02`), la migration `Weather.water_balance`/`water_balance_report` (`1B`) et les coefficients culturaux par stade (`initial`, `mid`, `end`, `CROP_KC`, `crop_coefficient`, `2A-1`).
- [x] Vérifier les invariants : réserve et déficit bornés, conservation exacte de la réserve utile maximale (`reserve_mm + deficit_mm == taw_mm`), conservation massique journalière et cumulée (`reserve_t - reserve_prev == effective_precip - eta - dp`), cohérence `eta == ks * etc` et `unmet_etc == stress_index * etc`, partition `etc == eta + unmet_etc` et absence de valeurs négatives impossibles.
- [x] Retourner une erreur explicite (`DataError` avec compteurs `CC-02` et identification des dates ISO `YYYY-MM-DD` concernées dans le message, sans modifier `kadi/errors.py`) avant toute mise à jour de l'état du réservoir hydrique si la série est vide, si une colonne requise manque, si des jours calendaires manquent ou si des observations de précipitations ou de météo requises sont `NaN`, sans jamais assimiler `NaN` à `0,0 mm` (`FR-WE-58`, `CR-0003`, `CR-0004`).
- [x] Couvrir explicitement dans les tests T6 (`tests/unit/weather/test_water.py`, `tests/property/weather/test_water_properties.py`) : régimes analytiques FAO-56 Ch. 8 (y compris très faibles `TAW` et `ETc = 0`), amorçage AMC pré-période (`prior_precip_mm` et extraction pré-`start`) + repli neutre AMC II, non-consommation documentée de `ksat_mm_h` (`3A`), précipitations `NaN` isolées/multiples/`>10` dates vs jour sec `0,0 mm`, lacunes calendaires, identification des dates ISO dans `DataError`, blocage vérifié avant `_simulate_bucket_arrays` et propriétés `hypothesis` inconditionnelles de conservation massique (`TAW >= 2 mm`).

Exigences principales : `FR-WE-50` à `FR-WE-58`, `FR-X-02`.

**Sortie T6 :** fusionné dans `refactor/v2.0.0` le `2026-12-29` par la PR #364 (`bb2589866ed67e89ba70f2a0e6e01dda277cba65`, après PR #365 `CR-0004` `bea7670`, tête revue `e3fe89e96e02cec71ecf0224452bbb14f5320639`, `17/17` contrôles CI bloquants verts sur Python `3.12`/`3.13`/`3.14` + `tests-no-geo` + `quality-gate` + `Gitleaks` + `CodeQL`, job réseau non bloquant `Tests d'intégration (réseau réel)` terminé avec succès séparément, rapport archivé dans `docs/audit/phase-4/t6-water-validation.md`, `water.py` `99 %` lignes/branches, `OR-WE-07` exact `543,3461 mm`, `OR-WE-08` Ex. 18 `3,8801 mm/j`, `OR-WE-09` SCS-CN + régimes FAO-56 Ch. 8 exacts, `pytest tests/` `1 417 passed, 1 skipped, 6 deselected`, doctests `18 passed` séparés, venv vierge sans `geo` `289 passed, 10 skipped`). T7 (`drought`, conditionné par l'ouverture/application préalable de `DC-WE-03`) reste non démarré ; les réserves antérieures (`G4`/`DE-3`, `QU-5`, `SPEC-006`, `D7`), `DC-WE-03`/`DC-WE-04`, les consultations externes en attente (dont validation agronome/pédologue/hydrologue INRAB sur `CROP_KC`, `CROP_DEPLETION_FRACTION`, `SOIL_PARAMS` et seuils AMC) et le statut `not_started` de `kadi.weather` dans le registre restent inchangés.

### T7 - Sécheresse et risque de pluie

**Objectif :** fournir des indicateurs statistiques purs (`kadi.weather.drought`, arbitrage `2A`, bascule façade `Weather` différée à T8) conformes aux standards OMM/McKee (`CR-0005` / `DC-WE-03`) et au contrat provisoire `DE-6-A`.

- [x] Ouvrir, approuver et appliquer la porte normative `CR-0005` (`DC-WE-03`, `EXIGENCE.md` `FR-WE-60..62` et `FR-WE-65`, `USE-CASE.md` `UC-2`, `weather-contracts.md`, plan T7 `08-plan-t7-secheresse-risque-pluie-kadi-weather.md` et matrices CSV ; fusionnée via PR #367 `02fad73`).
- [x] Implémenter le SPI stratifié par mois calendaire OMM (`WMO-No. 1090`, `window_months` entier dans `[1, 24]`, Gamma MLE `floc=0`, correction masse nulle `H(x)=q+(1-q)G(x)` avec `H(0)=q`, exclusion stricte des mois incomplets) et valider contre `OR-WE-10` (OND `-0,650328` exact, DJF `n=29` `DataError` et `n=30` `-0,843922` `near_normal`).
- [x] Vérifier les minima de données : 30 occurrences complètes du mois cible, au moins 10 cumuls positifs et ajustement Gamma non dégénéré (`DataError` avec compteurs `CC-02`).
- [x] Implémenter les 7 classes SPI exactes de McKee et al. (1993) / OMM (`extremely_wet`, `very_wet`, `moderately_wet`, `near_normal`, `moderately_dry`, `severely_dry`, `extremely_dry`, `CR-0005` / `DC-WE-03`).
- [x] Implémenter la matrice de transitions de Markov (`markov_transitions`) et ignorer les paires contenant des valeurs manquantes ou des lacunes calendaires.
- [x] Implémenter l'exposant de Hurst (`hurst_exponent`) par la méthode R/S (réindexation journalière si `DatetimeIndex`, exclusion des blocs contenant `NaN` ou écart-type nul, `>= 100` observations finies et `>= 3` échelles valides) et documenter ses limites.
- [x] Implémenter `rain_probability` selon `DE-6-A` (score expérimental de risque pluvieux dans `[0, 1]`, `experimental=True, calibrated=False, event_aligned=False`, distinguant explicitement `precip_prob_pct` horaire max Open-Meteo `> 0,1 mm` de `daily_precip_prob_pct` journalier ; `event_aligned=True` uniquement sur `drought.rain_probability` avec `daily_precip_prob_pct`, `daily_prob_threshold_mm == min_mm` et provenance journalière ; `markov_event` dérivé dynamiquement de `min_mm` en `f"daily_sum_ge_{float(min_mm)}mm"` ; horizons `J+1..J+7`, poids décroissants `0,85` à `0,40`, zéro repli `0,5/0,5`).
- [x] Ignorer les prévisions NaN/inf sans produire artificiellement un risque maximal (`FR-WE-67`).
- [x] Retourner `RainProbResult(RainProbabilityResult)` (avec `DailyRainProb.prob`, appel explicite `RainProbabilityResult.__post_init__(self)` compatible `slots=True`, `forecast_event`, `markov_event`, `event_aligned`), conforme à `isinstance(..., RainProbabilityResult)` et au `Protocol` `RainForecast`.
- [x] Vérifier en CI multi-version T7 (sous Python 3.12, 3.13 et 3.14 sur PR #368 `61947d9`) : instanciation valide de `RainProbResult`, exécution de `RainProbabilityResult.__post_init__`, bornes de `tomorrow`, rejet de `min_mm` nul/négatif/non fini/booléen, synchronisation de `markov_event` (`1.0`, `2.5`, `5.0`), rejet `ValidationError` sur `drought.rain_probability(...)` (y compris préconditions *fail-closed* `event_aligned=True` par liste blanche `Option A`, `daily_prob_threshold_mm`, `daily_precip_prob_pct`, probabilités finies dans `[0, 100]` et `forecast_weights`), et `ValueError` sur construction directe invalide de `RainProbResult(...)` (la validation et l'invariant `event_aligned=False` sur `Weather.rain_probability(...)` restent reportés à la bascule façade T8 selon arbitrage `2A`).
- [x] Tracer toutes les sources et indiquer `simulated=True` dès qu'une entrée est simulée.

Exigences principales : `FR-WE-60` à `FR-WE-67` et `FR-MA-39` pour le contrat météo consommé ultérieurement par Market.

**Sortie T7 :** fusionné dans `refactor/v2.0.0` le `2026-12-31` par la PR #368 (`ce277417c6c71742b0c1921d98fd59f630fa4776`, après PR #367 `CR-0005` `02fad73` et clôturé par PR #369 `267e2a5`, tête revue `61947d9cad3c1ec1e81ce86bd18485fbd1a186be` incluant le durcissement *fail-closed* `Option A` de provenance journalière, **`17/17` contrôles CI bloquants verts** sur Python `3.12`/`3.13`/`3.14` + `tests-no-geo` + `quality-gate` + `Gitleaks` + `CodeQL`, job réseau non bloquant `Tests d'intégration (réseau réel)` terminé avec succès séparément, `18/18` checks verts, rapport archivé dans `docs/audit/phase-4/t7-drought-validation.md`, `drought.py` `99 %` lignes/branches, `OR-WE-10` OND `-0,650328` exact / DJF `n=30` `-0,843922` `near_normal`, `OR-WE-11` et `OR-WE-12` vérifiés, `hurst_exponent` `3,90 ms` sur 30 ans vs `229,79 ms` legacy). La porte normative T8 `CR-0006` / `DC-WE-04` a été approuvée et appliquée le `2026-12-31` (`docs/phase4-t8-cr-0006-dc-we-04-simulation`, fusion requise avant le démarrage du code T8 sur `feat/phase4-t8-facade-simulation`) ; les réserves antérieures (`G4`/`DE-3`, `QU-5`, `SPEC-006`, `D7`), les consultations externes (`pending`) et le statut `not_started` de `kadi.weather` dans le registre restent inchangés.

### T8 - Façade `Weather`, simulation isolée et cas d'utilisation UC-2 / UC-3 / UC-6 / UC-8

**Objectif :** exposer une API cohérente, sans effets de bord et vérifiée de bout en bout.

- [x] Ouvrir, approuver et appliquer la porte normative `CR-0006` (`DC-WE-04`, `EXIGENCE.md` `FR-WE-73`, `USE-CASE.md` `UC-2` A3 et `UC-8`, `weather-contracts.md`, `decision-register.md`, plan T8 `09-plan-t8-weather-facade-simulation-use-cases.md` aligné `ADR-0006` et matrices CSV ; fusionnée via PR #370 `4b7a2e0`).
- [x] Construire `Weather(lat, lon, name=None, ...)` sans appel réseau, sans lecture/écriture de fichier, sans initialisation `CacheStore` (`FR-WE-70`) et sans paramètre `simulated` (`QU-4-B`).
- [x] Charger les composants et les données uniquement à la première opération qui en a besoin.
- [x] Réutiliser les données historiques déjà chargées au sein d'une même instance (`FR-WE-72`).
- [x] Exposer les méthodes publiques définies par le contrat : `onset`, `cessation`, `growing_degree_days`, `drought`, `rain_probability`, `water_balance`, `water_balance_report`, `locality_report`, `forecast` et `history`.
- [x] Retourner des dataclasses nommées, immuables et typées pour les résultats publics (`FR-WE-74`).
- [x] Implémenter le point d'entrée de simulation isolé `kadi.weather.simulation.simulated_weather(lat, lon, name=None, *, seed=None, clock=None)` (`QU-4-B`, `DC-WE-04`), 100 % hors réseau et hors cache réel, déterministe à `seed` entier identique et propageant `simulated=True` dans tous les résultats et exports (`CC-05`).
- [x] Vérifier UC-2 : localité, saison, GDD, SPI OMM et classe de sécheresse (7 classes).
- [x] Vérifier UC-3 : ET0, ruissellement, pluie efficace, évapotranspiration culturale, déficit, réserve utile et jours de stress.
- [x] Implémenter et vérifier UC-6 (`LocalityReport` et `export_locality_report` en CSV et JSON uniquement via `kadi.io.write`, `QU-1-A`).
- [x] Vérifier l'échange `RainForecast` (`RainProbResult`) avec un faux consommateur Market sans importer `kadi.market` depuis `kadi.weather`.

Exigences principales : `FR-WE-70` à `FR-WE-74`, `FR-X-01`, `FR-X-02`, `FR-X-05`, `FR-X-06`, `CC-05`, `CC-06` et `CC-07`.

**Sortie T8 :** fusionné dans `refactor/v2.0.0` le `2026-12-31` par la PR #371 (`055b7b1a69078a00e84c06961308a7788acdfd2a`, après PR #370 `CR-0006` `4b7a2e0`, tête revue `6a83044228c0f500b5336e9389cca9f6985216dd` incluant le durcissement post-revue `_select_matching_kwargs` dans les ponts `kadi.market` et la correction CodeQL #31 `urlsplit`, **`17/17` contrôles CI bloquants verts** sur Python `3.12`/`3.13`/`3.14` + `tests-no-geo` + `quality-gate` + `Gitleaks` + `CodeQL`, job réseau non bloquant `Tests d'intégration (réseau réel)` terminé avec succès séparément, `18/18` checks verts, rapport archivé dans `docs/audit/phase-4/t8-facade-simulation-validation.md`, `session.py` `99 %`, `report.py` `99 %`, `simulation.py` `97 %`, ensemble des `11` modules v2 `kadi/weather/` `99 %` lignes/branches, `61` symboles triés dans `kadi.weather.__all__`, `kadi.weather.simulation` strictement hors `__all__`, zéro import legacy dans `session.py`). Le lot final T9 (audit qualité, mutation, retrait physique de `kadi/weather/{data,phenology,hydrology,risk}.py`, du `__getattr__` legacy et des suites historiques `tests/weather/`, et promotion de `kadi.weather` dans `module-migration-registry.json`) reste non démarré ; les réserves antérieures (`G4`/`DE-3`, `QU-5`, `SPEC-006`, `D7`, calibration `DE-6`), les consultations externes (`pending`) et le statut `not_started` de `kadi.weather` dans le registre restent inchangés.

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
