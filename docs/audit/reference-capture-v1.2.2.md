# Rapport de capture des références P0.3 - KadiPy v1.2.2

> **Version historique capturée :** KadiPy `v1.2.2`  
> **Commit Git exact :** `5dc02827c2db989b551623ce1624c1959755841d`  
> **Worktree baseline :** `../kadipy-v1.2.2-baseline/` (non modifié, état Git propre)  
> **Bundle de données :** `kadipy-reference-datasets` `v1.0.0`  
> **Date de capture :** 2026-12-13  
> **Fiches de scénarios :** `docs/audit/reference-scenarios.md`

---

## 1. Environnement et traçabilité

- **Environnement Python isolé :** `../kadipy-benchmark-env/` (Python `3.14.4`, `kadipy==1.2.2` installé en mode non éditable depuis `../kadipy-v1.2.2-baseline/`).
- **Verrou de dépendances :** `docs/audit/performance/dependencies-v1.2.2.txt`.
- **Manifeste et empreintes des entrées :** `tests/reference/datasets/v1.0.0/manifest.yaml` et `tests/reference/datasets/v1.0.0/SHA256SUMS` (21 fichiers vérifiés `OK` via `sha256sum -c SHA256SUMS`).
- **Séparation P0.3 / P0.4 :**
  - Références fonctionnelles P0.3 : `tools/capture_reference/`, `tests/reference/outputs/v1.2.2/`, `tests/reference/oracles/`.
  - Benchmarks de performance P0.4 : `tools/benchmarks/`, `benchmarks/results/v1.2.2/`.
  - Dans `manifest.yaml`, chaque fichier porte un champ `role` distinguant `reference_nominal` et `performance_scaling`.

---

## 2. Synthèse de la capture et de la reproductibilité

Commande exécutée depuis `kadipy/` (sans appel réseau) :

```bash
/home/dels/Bureau/Projet-KADIPY/kadipy-benchmark-env/bin/python -P tools/capture_reference/verify_reproducibility.py
```

| Cas | Script de capture | Sorties produites | Statut capture | Seconde exécution | Oracle indépendant |
|---|---|---|---|---|---|
| UC-1 | `tools/capture_reference/capture_uc1.py` | `tests/reference/outputs/v1.2.2/uc1/` (`run.json`, `result.json`, `cleaned_data.csv`, `normalized_data.csv`, `execution.log`) | `captured` | `reproduced` (SHA-256 identiques) | `validated` (`oracles/uc1/price_survey_invariants_oracle.json`) |
| UC-2 | `tools/capture_reference/capture_uc2.py` | `tests/reference/outputs/v1.2.2/uc2/` (`run.json`, `result.json`, `execution.log`) | `captured` | `reproduced` (SHA-256 identiques) | `validated` pour GDD (`oracles/uc2/gdd_maize_2020_oracle.json`) et SPI-3 (`oracles/uc2/spi_3m_oracle.json`) ; séries synthétiques onset/cessation en Phase 4 |
| UC-3 | `tools/capture_reference/capture_uc3.py` | `tests/reference/outputs/v1.2.2/uc3/` (`run.json`, `result.json`, `water_balance_daily.csv`, `execution.log`) | `captured` | `reproduced` (SHA-256 identiques) | `validated` (`oracles/uc3/water_balance_invariants_oracle.json`) |
| UC-4 | `tools/capture_reference/capture_uc4.py` | `tests/reference/outputs/v1.2.2/uc4/` (`run.json`, `result.json`, `execution.log`) | `captured` | `reproduced` (SHA-256 identiques) | `validated` (`oracles/uc4/commercial_arithmetic_oracle.json`) |
| UC-5 | `tools/capture_reference/capture_uc5.py` | `tests/reference/outputs/v1.2.2/uc5/` (`run.json`, `result.json`, `execution.log`) | `captured` | `reproduced` (SHA-256 identiques) | `validated` (`oracles/uc5/logistics_cost_oracle.json`) |

Le bilan complet des empreintes comparées entre la première et la seconde exécution est enregistré dans `tests/reference/outputs/v1.2.2/reproducibility_check.json` (**5/5 OK**).

---

## 3. Résultats clés, vérifications indépendantes et limites constatées

### UC-1 : Enquête de prix

- **Observé (v1.2.2)** : lecture de 12 435 lignes x 172 colonnes ; suppression de 5 doublons et 368 outliers IQR sur `c_maize` (12 062 lignes conservées) ; 1 colonne renommée en `snake_case` ; 1 586/12 062 marchés géolocalisés ; validation de schéma `OK` ; validation d'unicité sur `['mkt_name', 'price_date']` en échec (4 doublons détectés) ; score de qualité global `0.96`.
- **Oracle indépendant (`tests/reference/oracles/uc1/price_survey_invariants_oracle.json`)** : accord exact sur le nombre de doublons supprimés (`5`), le nombre d'outliers IQR (`368`), le nombre de lignes nettoyées (`12 062`) et l'absence de `NaN` sur `c_maize`.
- **`not_available_in_v1.2.2`** : façade v2 (`kadi.io.write`, `kadi.processing.clean`, `kadi.processing.normalize`, `kadi.processing.validate`).

### UC-2 : Caractérisation de saison

- **Oracle indépendant GDD (`tests/reference/oracles/uc2/gdd_maize_2020_oracle.json`)** :
  - Formule simple sans plafond `(Tmin + Tmax)/2 - 10` : `2004.35` degC-jours.
  - Formule USDA/FAO avec plafond 30 degC : `1906.30` degC-jours.
  - Sortie observée de v1.2.2 : `2004.3` degC-jours (`pct_cycle=100`, `phenology_stage="maturity"`). Cela établit que v1.2.2 applique la formule sans plafond thermique supérieur.
- **Oracle indépendant SPI-3 (`tests/reference/oracles/uc2/spi_3m_oracle.json`)** : calcul indépendant McKee et al. (1993) via `scipy.stats.gamma.fit(..., floc=0)` sur 358 fenêtres glissantes de 3 mois = `-0.5043` contre `-0.55` observé en v1.2.2 (écart absolu `0.0457 <= 0.05`). Les séries synthétiques construites à la main pour `onset`/`cessation` seront exécutées dans les tests unitaires Phase 4.
- **`not_available_in_v1.2.2`** : `Weather(simulated=True)` et objets de résultat nommés typés (FR-WE-74).

### UC-3 : Bilan hydrique

- **Oracle indépendant (`tests/reference/oracles/uc3/water_balance_invariants_oracle.json`)** :
  - ET0 Hargreaves-Samani (Allen et al. 1998, FAO-56 Eq. 52) sur les 120 jours : `min=2.1067`, `mean=4.5279`, `max=6.1974`, `sum=543.3461 mm` -> **accord exact à 4 décimales** avec v1.2.2.
  - Invariants physiques sur `water_balance_daily.csv` (`taw=150.0 mm` pour `soil_type="limoneux"`) : `et0 >= 0`, `0 <= reserve_utile <= 150.0`, et `max(|reserve_utile + deficit_eau - 150.0|) = 0.0` (conservation exacte sur les 120 jours).
- **`not_available_in_v1.2.2`** : `soil_type` en anglais (`loamy`), bascule automatique Penman-Monteith dans `water_balance()`.

### UC-4 : Décision commerciale

- **Oracle indépendant (`tests/reference/oracles/uc4/commercial_arithmetic_oracle.json`)** : accord exact sur les médianes de prix Parakou (`217.57 XOF/kg`) et Cotonou (`290.195 XOF/kg`), l'écart brut de `72.625 XOF/kg` (`726 250 XOF` sur 10 t) et le respect de la contrainte de surface du portefeuille (`<= 10.0 ha`).
- **Anomalie historique documentée (sans modifier v1.2.2)** : lors de l'appel à `Advisor.store_sell()`, v1.2.2 appelle `Forecasting.predict()` sans lui transmettre d'historique, ce qui déclenche le repli simulé (`WARNING - kadi.market.forecasting - predict() : historique insuffisant ou absent. Prévision simulée retournée`). Ce comportement est conservé tel quel dans la référence historique et devra être corrigé en v2.0.0.
- **Fréquence des données** : la série quotidienne de 90 jours (`uc4/maize_daily_90d_synthetic.csv`, graine `42`) est synthétique car la source réelle UC-1 est mensuelle (`uc4/maize_monthly_real_from_uc1.csv`).
- **`not_available_in_v1.2.2`** : méthodes `arbitrage`, `storage`, `portfolio` directement sur `Market` et champ `input_provenance`.

### UC-5 : Coût logistique

- **Oracle indépendant (`tests/reference/oracles/uc5/logistics_cost_oracle.json`)** :
  - Distance OSRM figée Parakou-Cotonou : `415.56 km`.
  - Somme des composantes (`search_costs=5000.0`, `transport_costs=9624.42`, `quality_loss=10389.06`) = `25013.48 XOF == total_cost_cfa` (accord exact).
  - `gamma_effectif = 1.2` (accord exact). Écart d'arrondi de `0.06 XOF` sur `quality_loss` lié au calcul interne sur la distance non arrondie (`415.5624 km`) avant arrondi à 2 décimales dans `details`.
- **`not_available_in_v1.2.2`** : `Protocol RainForecast` strict (FR-MA-62) et provenance structurée par composante.

---

## 4. Hors périmètre minimal P0.3

Conformément à la section 4.3 du plan P0.3, les variantes de cache, tests de robustesse, cas d'erreur (`UC-E*`) et charges de montée en charge (traitées séparément en P0.4) sont exclus du périmètre minimal de capture fonctionnelle P0.3.

