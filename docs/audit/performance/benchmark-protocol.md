# Protocole de benchmark P0.4 - KadiPy v1.2.2

## 1. Périmètre et objectif

Ce document décrit le protocole expérimental appliqué pour mesurer les performances initiales de KadiPy `v1.2.2` avant la refactorisation vers `v2.0.0`. Les mêmes scripts (adaptés uniquement si l'API publique change en v2.0.0), jeux de données et conditions devront être réutilisés pour la comparaison future.

## 2. Identité du code et séparation des dépôts

- **Version de référence** : KadiPy `v1.2.2`
- **Commit exact** : `5dc02827c2db989b551623ce1624c1959755841d`
- **Worktree baseline** : `../kadipy-v1.2.2-baseline/` (aucune modification, aucun fichier ajouté)
- **Dépôt d'audit** : `kadipy/` (branche `refactor/v2.0.0`), contenant tous les scripts, manifestes, résultats et rapports
- **Environnement Python isolé** : `../kadipy-benchmark-env/` (Python `3.14.4`, `kadipy==1.2.2` installé en mode non éditable depuis `../kadipy-v1.2.2-baseline`)

Pour éviter tout import accidentel du répertoire local `kadipy/kadi/`, tous les scripts sont lancés avec l'option `python -P` et vérifient au démarrage (`common.verify_baseline_import()`) que `kadi.__file__` provient bien de `kadipy-benchmark-env`.

## 3. Profil matériel et logiciel

- **Profil matériel complet** : `docs/audit/performance/hardware-profile.txt`
  - Machine : Ubuntu 26.04.1 LTS (noyau Linux `7.0.0-48-generic x86_64`)
  - CPU : 11th Gen Intel Core i5-1135G7 @ 2.40 GHz (4 coeurs physiques, 8 threads, max 4,2 GHz)
  - Mémoire : 10 GiB RAM (2,4 GiB disponibles au début de la campagne)
  - Variables `*_NUM_THREADS` : aucune définie
- **Dépendances figées** : `docs/audit/performance/dependencies-v1.2.2.txt` (`numpy==2.5.5`, `pandas==3.1.2`, `scipy==1.18.1`, `scikit-learn==1.10.0`, `xarray==2026.12.0`, `netCDF4==1.7.5.1.post1`, `pyperf==2.11.0`, `pytest==9.2.0`)
- **Tests baseline** : `docs/audit/performance/pytest-v1.2.2.txt` (465 passed, 4 deselected, 214 warnings en 52,30 s, code retour 0)

## 4. Jeux de données figés

Tous les benchmarks consomment exclusivement le bundle `kadipy-benchmark-datasets` version `1.0.0`, stocké dans `tests/reference/datasets/v1.0.0/` et vérifié par empreintes SHA-256 avant chaque mesure (`manifest.json` et `SHA256SUMS.txt`).

- **UC-1** : `uc1/price_survey_dirty.csv` (12 435 lignes x 172 colonnes) ; montée en charge 1x, 10x (124 350 lignes) et 50x (621 750 lignes) par réplication déterministe des 10 colonnes clés.
- **UC-2** : `uc2/climate_daily_abomey_1991_2020.csv` (30 ans, 10 958 jours réels Open-Meteo ERA5) et `uc2/climate_daily_abomey_2011_2020.csv` (10 ans, 3 653 jours).
- **UC-3** : `uc3/water_balance_maize_cycle_2020.csv` (120 jours réels), `uc3/water_balance_daily_365d_2019.csv` (365 jours réels), `uc3/water_balance_daily_3650d_2011_2020.csv` (3 650 jours réels) et `uc3/soil_crop_params.json`.
- **UC-4** : `uc4/maize_daily_90d_synthetic.csv` (90 jours x 2 marchés, graine fixe 42), `uc4/market_multi_90d_synthetic.csv` (90 jours x 5 marchés x 4 cultures, graine fixe 42), `uc4/commercial_params.json` et `uc5/logistics_cache_warm.json`.
- **UC-5** : réponses brutes locales `uc5/nominatim_benin_cities_raw.json`, `uc5/osrm_corridors_benin_raw.json`, `uc5/open_meteo_forecast_parakou_raw.json`, cache pré-rempli `uc5/logistics_cache_warm.json` et `uc5/logistics_params.json`.

## 5. Méthode de mesure

### 5.1 Temps d'exécution

- Horloge monotone `time.perf_counter()` en millisecondes, avec `gc.collect()` exécuté hors mesure avant chaque répétition.
- Préchauffage : 5 passages non comptabilisés par défaut (2 ou 3 pour les opérations lourdes de UC-1).
- Répétitions : 30 répétitions pour les opérations rapides ; 10 ou 15 répétitions pour les opérations longues (5 pour la charge 50x de 621 750 lignes en UC-1).
- Validation du résultat exécutée après la boucle de mesure afin de ne pas biaiser les temps.
- Tous les échantillons individuels sont conservés dans `benchmarks/results/v1.2.2/<uc>/timing.json`.

### 5.2 Mémoire résidente maximale (Peak RSS)

- Mesurée séparément dans un processus Python neuf pour chaque scénario nominal (`--memory-only`) via `/usr/bin/time -v`.
- Sorties brutes conservées dans `benchmarks/results/v1.2.2/<uc>/memory.txt`.
- Conversion : `Maximum resident set size (kbytes) / 1024.0` en MiB.

### 5.3 Gestion du cache et du réseau

- **Aucun appel réseau** pendant les mesures : les prix UC-4 sont servis par un adaptateur local sur DataFrame figé, le prix du carburant est figé à 680 XOF/L, et les appels Nominatim/OSRM de UC-5 sont rejoués localement depuis les snapshots JSON.
- **Cache froid** : fichier de cache supprimé dans `setup()` avant chaque répétition (UC-5) ou `Pipeline.run(cache=False)` (UC-1).
- **Cache chaud** : fichier `logistics_cache_warm.json` pré-chargé (UC-5) ou `Pipeline.run(cache=True)` après préchauffage explicite (UC-1).

## 6. Commande de reproduction

Depuis la racine du dépôt `kadipy/` :

```bash
/home/dels/Bureau/Projet-KADIPY/kadipy-benchmark-env/bin/python -P tools/benchmarks/run_all.py
```

