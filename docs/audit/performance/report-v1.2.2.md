# Rapport de baseline de performance - KadiPy v1.2.2

> **Version mesurée :** KadiPy `v1.2.2`  
> **Commit :** `5dc02827c2db989b551623ce1624c1959755841d`  
> **Jeux de données :** `kadipy-benchmark-datasets` `v1.0.0`  
> **Date de la campagne :** 2026-12-13  
> **Protocole :** `docs/audit/performance/benchmark-protocol.md`  
> **Résultats bruts :** `benchmarks/results/v1.2.2/`

---

## 1. Synthèse des scénarios nominaux (bout en bout)

| UC | Opération nominale | Charge | Cache | Médiane (ms) | p95 (ms) | CV (%) | Peak RSS (MiB) | Débit |
|---|---|---|---|---:|---:|---:|---:|---|
| UC-1 | `pipeline_complete` | 12 435 x 172 | cold | 1 877,57 | 2 154,56 | 6,98 | 309,72 | 6 622,9 rows/s |
| UC-2 | `seasonal_analysis_complete` | 30 ans (10 958 j) | none | 13,20 | 14,87 | 6,14 | 181,87 | 830 000,0 days/s |
| UC-3 | `water_balance_complete_120d` | 120 jours | none | 2,62 | 3,73 | 14,33 | 179,67 | 45 803,2 days/s |
| UC-4 | `commercial_decision_complete` | 90 j, 2 marchés | warm | 17,04 | 25,33 | 23,68 | 181,92 | 58,7 scenarios/s |
| UC-5 | `logistics_cost_complete` | Parakou-Cotonou | cold | 0,51 | 0,74 | 20,54 | 178,10 | 1 950,2 estimations/s |
| UC-5 | `logistics_cost_complete` | Parakou-Cotonou | warm | 0,039 | 0,066 | 77,23 | 178,10 | 25 394,6 estimations/s |

Les données complètes (38 mesures unitaires, bout en bout, montée en charge et cache) sont disponibles dans `benchmarks/results/v1.2.2/summary.csv`.

---

## 2. Détail par cas d'utilisation

### UC-1 : Enquête de prix (`kadi.kidas`)

- **Unitaires (12 435 x 172)** : `read_csv` = 91,98 ms, `clean` = 208,17 ms, `normalize` = 21,28 ms, `validate` = 5,00 ms, `export_csv` = 1 642,74 ms.
- **Cache kidas (`kidas_pipeline_run`)** : 391,35 ms en cache froid contre 56,48 ms en cache chaud (-85,6 %, facteur x6,9).
- **Montée en charge (10 colonnes clés)** :
  - 1x (12 435 lignes) : 39,35 ms (315 979 rows/s)
  - 10x (124 350 lignes) : 120,69 ms (1 030 347 rows/s)
  - 50x (621 750 lignes) : 597,85 ms (1 039 984 rows/s)

### UC-2 : Caractérisation de saison (`kadi.weather`)

- **Unitaires (30 ans, 10 958 jours)** : `preprocess_series` = 5,26 ms, `phenology_onset` = 1,95 ms, `phenology_cessation` = 5,24 ms, `growing_degree_days` (120 j) = 1,78 ms, `drought_spi_3m` = 1,51 ms.
- **Échelle temporelle** : 10 ans (3 653 j) = 10,52 ms ; 30 ans (10 958 j) = 13,20 ms.

### UC-3 : Bilan hydrique (`kadi.weather.Hydrology`)

- **Unitaires (120 jours)** : `et0_hargreaves_120d` = 1,15 ms, `et0_penman_monteith_120d` = 0,37 ms, `runoff_scs_cn_120d` = 0,10 ms, `water_balance_compute_120d` = 1,11 ms.
- **Échelle temporelle (bout en bout)** :
  - 120 jours : 2,62 ms (45 803 days/s)
  - 365 jours : 2,88 ms (126 753 days/s)
  - 3 650 jours : 5,97 ms (611 256 days/s)

### UC-4 : Décision commerciale (`kadi.market`)

- **Unitaires** : `price_anomalies_90d` = 0,82 ms, `price_forecast_30d` = 6,09 ms, `advisor_arbitrage` = 4,51 ms, `advisor_storage` = 0,21 ms, `advisor_portfolio` = 2,37 ms.
- **Montée en charge** : `multi_market_arbitrage_20x` (5 corridors x 4 cultures) = 93,24 ms (214,5 decisions/s).

### UC-5 : Coût logistique (`kadi.market.Logistics`)

- **Unitaire (`distance_lookup`)** : 0,485 ms (froid local) contre 0,010 ms (chaud), soit -97,9 % (facteur x46,7).
- **Bout en bout (`logistics_cost_complete`)** : 0,513 ms (froid local) contre 0,039 ms (chaud), soit -92,3 % (facteur x13,0).
- **5 corridors (`logistics_5_corridors`)** : 1,096 ms (froid local) contre 0,078 ms (chaud), soit -92,9 % (facteur x14,0).

---

## 3. Réponses aux questions d'analyse (section 12 du plan)

### 1. Quelle UC présente le temps médian le plus élevé ?

**UC-1 (`pipeline_complete`)** présente de loin le temps médian le plus élevé : **1 877,57 ms**, soit plus de 100 fois le temps de UC-4 (17,04 ms) ou UC-2 (13,20 ms). Sur ce total, l'écriture disque du CSV large (`export_csv`, 12 062 lignes x 172 colonnes) représente à elle seule **1 642,74 ms** (87,5 %), devant `clean` (208,17 ms) et `read_csv` (91,98 ms).

### 2. Quelle opération présente le pic RSS le plus important ?

**UC-1 (`pipeline_complete`)** présente le pic RSS le plus élevé avec **309,72 MiB**, lié au chargement en mémoire et aux copies successives d'un DataFrame de 12 435 x 172 colonnes dans `Cleaner` et `Normalizer`.

Les quatre autres scénarios (UC-2 à UC-5) se situent tous dans une bande étroite entre **178,10 MiB et 181,92 MiB**. Ce plancher reflète principalement l'empreinte mémoire de base de l'import de KadiPy et de ses dépendances scientifiques (`pandas`, `numpy`, `scipy`, `scikit-learn`, `xarray`).

### 3. Les temps augmentent-ils proportionnellement au volume des données ?

- **UC-1** : entre 1x et 10x (12 435 à 124 350 lignes sur 10 colonnes), le temps passe de 39,35 ms à 120,69 ms (x3,07 pour x10), car les coûts fixes dominent à petite taille. Entre 10x et 50x (621 750 lignes), le temps passe à 597,85 ms (x4,95 pour x5), ce qui confirme une croissance **quasi linéaire** à grand volume (~1,04 M lignes/s).
- **UC-2** : passage de 10 ans à 30 ans (x3) : +25,5 % seulement (10,52 ms -> 13,20 ms).
- **UC-3** : passage de 120 j à 365 j (x3) : +9,9 % (2,62 ms -> 2,88 ms) ; passage de 365 j à 3 650 j (x10) : x2,07 (2,88 ms -> 5,97 ms). La vectorisation absorbe très bien la montée en charge.
- **UC-4** : 1 arbitrage (4,51 ms) -> 20 arbitrages (93,24 ms, x20,66), croissance **strictement linéaire**.
- **UC-5** : 1 corridor froid (0,51 ms) -> 5 corridors froids (1,10 ms, x2,14), sous-linéaire grâce à la réutilisation intra-session des villes déjà géocodées.

### 4. Quels traitements bénéficient le plus du cache ?

- **UC-5 (`Logistics`)** : gain de **-97,9 %** sur `distance_lookup` et **-92,3 %** sur `logistics_cost_complete` en mode local (et plusieurs ordres de grandeur en production réseau où Nominatim impose 1,1 s par requête).
- **UC-1 (`kidas.Pipeline`)** : gain de **-85,6 %** (391,35 ms -> 56,48 ms) en réutilisant le résultat en cache.

### 5. Les résultats sont-ils stables entre répétitions ?

La majorité des opérations longues ou moyennes sont stables (CV entre 1 % et 15 % : par exemple `pipeline_complete` 6,98 %, `seasonal_analysis_complete` 6,14 %, `scale_clean_norm_val_10x` 1,12 %, `water_balance_complete_3650d` 9,41 %).

Deux cas montrent une dispersion notable :
- **Opérations disque** : `export_csv` affiche un CV de 52,56 % (médiane 1 642,74 ms, p95 3 717,51 ms) sur 10 répétitions, dû aux fluctuations d'écriture système.
- **Micro-opérations (< 0,1 ms)** : UC-5 en cache chaud (`0,039 ms`, CV 77,23 %) est sensible au bruit de l'ordonnanceur OS à l'échelle de quelques dizaines de microsecondes.

### 6. Quels goulots d'étranglement méritent une investigation pendant la refactorisation ?

1. **Coût d'import et empreinte mémoire initiale (~178-182 MiB)** : même un calcul logistique pur de 0,5 ms (UC-5) consomme 178 MiB de RSS à cause des imports emboîtés au chargement du package. Le chargement paresseux (lazy imports) et la séparation modulaire en v2.0.0 devraient réduire nettement ce coût.
2. **Copies multiples de DataFrame en UC-1 (309,72 MiB RSS, 208 ms de nettoyage)** : `Cleaner` et `Normalizer` dupliquent des tables larges à chaque étape.
3. **Export CSV en UC-1 (1 642,74 ms)** : représente l'essentiel du temps de bout en bout sur tables larges ; proposer Parquet ou un export ciblé des colonnes utiles apporterait un gain important.
4. **Repli simulé dans `Forecasting.predict` (UC-4)** : lors de `Advisor.store_sell`, v1.2.2 émet un avertissement indiquant un historique insuffisant malgré 90 jours fournis via `Pricing.fetch` ; comportement à clarifier et corriger dans v2.0.0.

### 7. Quelles mesures sont incomplètes ou non comparables, et pourquoi ?

- **p95 sur petit échantillon** : pour les opérations exécutées sur 5, 10 ou 15 répétitions (`read_csv`, `export_csv`, `pipeline_complete`, `scale_clean_norm_val_50x`, `water_balance_complete_3650d`, `multi_market_arbitrage_20x`), le p95 est **approximatif** et sert uniquement d'indicateur de tendance.
- **UC-4 sur série synthétique** : la source réelle UC-1 étant mensuelle, la série journalière de 90 jours est synthétique déterministe (`seed=42`). Elle reste pleinement reproductible pour la comparaison v1.2.2 vs v2.0.0, mais ne représente pas des observations quotidiennes réelles.
- **UC-5 hors réseau** : le temps mesuré reflète uniquement le traitement interne de KadiPy et la sérialisation du cache (Nominatim/OSRM rejoués localement sans temporisation réseau).
- **Mémoire RSS UC-5 froid vs chaud** : la mesure isolée `--memory-only` a été exécutée sur le scénario froid nominal (178,10 MiB) ; le delta mémoire entre cache froid et cache chaud (< 10 KiB de JSON) est négligeable devant l'empreinte de base du processus Python.

