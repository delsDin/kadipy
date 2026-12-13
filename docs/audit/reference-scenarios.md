# Fiches des scénarios de référence P0.3 (UC-1 à UC-5)

> **Version historique ciblée :** KadiPy `v1.2.2` (`5dc02827c2db989b551623ce1624c1959755841d`)  
> **Bundle de données :** `kadipy-reference-datasets` `v1.0.0` (`tests/reference/datasets/v1.0.0/manifest.yaml`)  
> **Source de vérité fonctionnelle :** `REFACTOR-2.0.0/USE-CASE.md`  
> **Séparation P0.3 / P0.4 :** les sorties fonctionnelles P0.3 sont stockées dans `tests/reference/outputs/v1.2.2/` et les oracles dans `tests/reference/oracles/`, séparément des résultats de performance P0.4 (`benchmarks/results/v1.2.2/`).

---

## UC-1 : Enquête et traitement des prix agricoles

| Champ | Contenu |
|---|---|
| Identifiant | `UC-1` |
| Référence dans `USE-CASE.md` | Section 3 : `UC-1` (Préparer une enquête de prix) |
| Objectif vérifié | Lecture CSV, nettoyage (doublons, imputation médiane, détection valeurs aberrantes IQR), normalisation (noms de colonnes `snake_case`, marchés du Bénin), validation (schéma, plages GPS, unicité) et export CSV |
| API v1.2.2 | `kadi.kidas.CSVSource.read()`, `Cleaner.drop_dupes()`, `Cleaner.fill_missing()`, `Cleaner.drop_outliers()`, `Cleaner.report()`, `Normalizer.norm_cols()`, `Normalizer.std_markets()`, `Validator.check_schema()`, `Validator.check_ranges()`, `Validator.check_unique()`, `Validator.quality_score()` |
| Entrées | `uc1/price_survey_dirty.csv` (12 435 lignes x 172 colonnes, variante contenant des anomalies contrôlées dérivée de `uc1/benin_food_prices_raw.csv`) |
| Préconditions | Fichier CSV présent, empreinte SHA-256 vérifiée, environnement `../kadipy-benchmark-env/` avec `kadipy==1.2.2` |
| Sources et unités | World Bank Microdata Library (RTFP Bénin, mensuel, XOF/kg et XOF/L, CC-BY 4.0) + variante dérivée contrôlée (MIT) |
| Sorties à capturer | `result.json` (dimensions, rapports Cleaner/Validator, score de qualité, avertissements), `cleaned_data.csv`, `normalized_data.csv`, `execution.log`, `run.json` |
| Déterminisme | Fichier figé, aucun appel réseau, aucun aléa |
| Vérification indépendante | Invariants structurels (suppression effective des doublons, absence de NaN sur `c_maize` après imputation, noms de colonnes en `snake_case`) ; oracle indépendant détaillé marqué `pending_validation` |
| Limites connues | En v1.2.2, `io.write`, `data.clean`, `data.normalize` et `data.validate` (API v2.0.0) n'existent pas sous cette forme ; l'API réelle est `kadi.kidas.*`. La conversion unifiée d'unités et de codes FAO sur colonnes larges RTFP est `not_available_in_v1.2.2` sans table dédiée. |

---

## UC-2 : Caractérisation de saison et analyse climatique

| Champ | Contenu |
|---|---|
| Identifiant | `UC-2` |
| Référence dans `USE-CASE.md` | Section 3 : `UC-2` (Caractériser la saison d'une localité) |
| Objectif vérifié | Création de `Location`, calcul de début de saison (`onset`), fin de saison (`cessation`), degrés-jours (`gdd` maïs sur le cycle 2020) et indice de sécheresse SPI à 3 mois (`drought`) |
| API v1.2.2 | `kadi.weather.Location`, `Phenology.onset()`, `Phenology.cessation()`, `Phenology.gdd()`, `Risk.drought(method="spi", window=3)` |
| Entrées | `uc2/climate_daily_abomey_1991_2020.csv` (30 ans, 10 958 jours, Abomey lat `9.3041`, lon `2.0890`), cycle GDD `2020-05-01` à `2020-08-28`, culture `maize` |
| Préconditions | Série quotidienne de 30 ans complète sans valeur manquante, empreinte SHA-256 vérifiée |
| Sources et unités | Open-Meteo Archive / Copernicus ERA5 (1991-2020, quotidien, mm, degC, %, km/h, MJ/m2, CC-BY 4.0) ; fichier brut archivé dans `uc2/open_meteo_era5_abomey_1991_2020_raw.json` |
| Sorties à capturer | `result.json` (zone agro-climatique, `onset`, `cessation`, `gdd`, `spi_3m`, avertissements), `execution.log`, `run.json` |
| Déterminisme | Données ERA5 figées, aucun appel réseau, aucun aléa |
| Vérification indépendante | Oracle indépendant `tests/reference/oracles/uc2/gdd_maize_2020_oracle.json` (calcul indépendant des degrés-jours base 10 degC / plafond 30 degC sur la série réelle 2020) ; SPI et onset/cessation marqués `pending_validation` |
| Limites connues | En v1.2.2, `Weather(simulated=True)` et les objets nommés typés (FR-WE-74) sont `not_available_in_v1.2.2` ; `Phenology` et `Risk` retournent des dictionnaires Python. |

---

## UC-3 : Bilan hydrique

| Champ | Contenu |
|---|---|
| Identifiant | `UC-3` |
| Référence dans `USE-CASE.md` | Section 3 : `UC-3` (Établir le bilan hydrique d'une parcelle) |
| Objectif vérifié | Calcul journalier d'ET0 (Hargreaves-Samani et FAO-56 Penman-Monteith), ruissellement SCS-CN, pluie efficace, ETc, réserve utile, déficit et indice de stress sur un cycle maïs de 120 jours |
| API v1.2.2 | `kadi.weather.Location`, `Hydrology(location, rainfall_data, temperature_data, soil_type="limoneux", crop="maize")`, `Hydrology.water_balance()`, `Hydrology.et0_hargreaves()`, `Hydrology.et0_fao56_penman()`, `Hydrology.runoff_cn()` |
| Entrées | `uc3/water_balance_maize_cycle_2020.csv` (120 jours réels, `2020-05-01` à `2020-08-28`) et `uc3/soil_crop_params.json` (`soil_type_v1="limoneux"`, `crop="maize"`) |
| Préconditions | Série journalière complète, paramètres sol/culture figés, empreinte SHA-256 vérifiée |
| Sources et unités | Données météo réelles Open-Meteo ERA5 (CC-BY 4.0) ; paramètres agronomiques FAO-56 / KadiPy documentés comme hypothèses figées (mm, degC, %, m/s après conversion km/h -> m/s, MJ/m2) |
| Sorties à capturer | `result.json` (synthèse du bilan, ET0 Hargreaves et Penman sur 120 jours, paramètres sol utilisés, avertissements), `water_balance_daily.csv`, `execution.log`, `run.json` |
| Déterminisme | Entrées et paramètres figés, aucun appel réseau, aucun aléa |
| Vérification indépendante | Oracle indépendant `tests/reference/oracles/uc3/water_balance_invariants_oracle.json` : calcul indépendant ET0 Hargreaves (FAO-56 / Allen et al. 1998) sur les 120 jours, bornes physiques (`0 <= reserve <= AWC`, `ET0 >= 0`, `runoff >= 0`) et invariant de conservation `reserve + deficit = AWC` |
| Limites connues | En v1.2.2, `Hydrology.water_balance()` utilise Hargreaves par défaut et ne bascule pas automatiquement vers Penman-Monteith ; `soil_type` est en français (`limoneux`) au lieu de l'anglais v2 (`loamy`). |

---

## UC-4 : Décision commerciale, arbitrage et stockage

| Champ | Contenu |
|---|---|
| Identifiant | `UC-4` |
| Référence dans `USE-CASE.md` | Section 3 : `UC-4` (Prendre une décision de commercialisation) |
| Objectif vérifié | Analyse de prix sur 90 jours (synthèse, détection d'anomalies), prévision à 30 jours, arbitrage spatial Parakou -> Cotonou (10 t), décision de stockage (5 t, 3 mois) et optimisation de portefeuille (10 ha, 4 cultures) |
| API v1.2.2 | `kadi.market.Pricing.anomalies()`, `Forecasting.predict()`, `Logistics` (cache chaud, carburant figé 680 XOF/L), `Advisor.arbitrage()`, `Advisor.store_sell()`, `Advisor.optimize()` |
| Entrées | `uc4/maize_daily_90d_synthetic.csv` (90 jours x 2 marchés, graine 42), `uc4/commercial_params.json`, `uc5/logistics_cache_warm.json` (référence réelle mensuelle complémentaire dans `uc4/maize_monthly_real_from_uc1.csv`) |
| Préconditions | Adaptateur local `Pricing` servant les prix figés sans appel HTTP ; carburant fixé à 680 XOF/L ; distances pré-chargées depuis `logistics_cache_warm.json` |
| Sources et unités | Série quotidienne synthétique déterministe (`seed=42`, XOF/kg, MIT) car la source réelle UC-1 est mensuelle ; paramètres figés (tonnes, mois, ha, XOF/L) |
| Sorties à capturer | `result.json` (synthèse des prix, anomalies, prévision 30 j, arbitrage, stockage, portefeuille, avertissements), `execution.log`, `run.json` |
| Déterminisme | Données synthétiques figées (graine 42), aucun appel réseau, paramètres figés |
| Vérification indépendante | Marquée `pending_validation` (cohérence arithmétique des marges et signes vérifiée dans le rapport) |
| Limites connues | En v1.2.2, `Market.arbitrage`, `Market.storage`, `Market.portfolio` et `input_provenance` (API v2) sont `not_available_in_v1.2.2` sur la façade `Market` et sont portés par `Advisor`. De plus, `Advisor.store_sell` déclenche un avertissement de repli simulé dans `Forecasting.predict` (conservé tel quel sans modifier v1.2.2). |

---

## UC-5 : Coût logistique

| Champ | Contenu |
|---|---|
| Identifiant | `UC-5` |
| Référence dans `USE-CASE.md` | Section 3 : `UC-5` (Estimer un coût de transport tenant compte de la météo) |
| Objectif vérifié | Calcul de la distance Parakou -> Cotonou, du facteur routier ajusté à la probabilité de pluie, de la perte de qualité pour la tomate (`crop="tomato"`) et de la décomposition du coût total en XOF |
| API v1.2.2 | `kadi.market.Logistics.distance()`, `Logistics.transfer_cost(origine, destination, prix_carburant=680.0, crop="tomato")` |
| Entrées | `uc5/nominatim_benin_cities_raw.json`, `uc5/osrm_parakou_cotonou_raw.json`, `uc5/open_meteo_forecast_parakou_raw.json`, `uc5/logistics_params.json` |
| Préconditions | Rejeu local de Nominatim et OSRM (aucun appel réseau), prix du carburant figé à 680 XOF/L, prévision météo figée injectée via un adaptateur local conforme à `rain_prob(days=1)` |
| Sources et unités | OpenStreetMap Nominatim et OSRM (ODbL, degrés WGS84, mètres/km), Open-Meteo Forecast (CC-BY 4.0, %), paramètres figés (XOF/L, XOF/km/t) |
| Sorties à capturer | `result.json` (distance, coût total, détail des composantes, probabilité de pluie, gamma effectif, avertissements), `execution.log`, `run.json` |
| Déterminisme | Réponses JSON figées rejouées localement, délai Nominatim neutralisé, aucun appel réseau |
| Vérification indépendante | Oracle indépendant `tests/reference/oracles/uc5/logistics_cost_oracle.json` : vérification arithmétique exacte de `gamma_effectif`, `quality_loss` et `search_costs + transport_costs + quality_loss == total_cost_cfa` |
| Limites connues | En v1.2.2, le `Protocol RainForecast` strict (FR-MA-62) et la provenance par composante (`input_provenance`) sont `not_available_in_v1.2.2`. Les clés de sortie sont mixtes français/anglais (`total_cost_cfa`, `prob_pluie`, `gamma_effectif`). |

