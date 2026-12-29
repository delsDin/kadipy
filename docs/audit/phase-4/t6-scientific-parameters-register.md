# Registre scientifique T6 - Hydrologie, ET0 et bilan hydrique (`kadi.weather.water`)

| Champ | Valeur |
|---|---|
| Projet | KadiPy v2.0.0 (`delsDin/kadipy`) |
| Lot | Phase 4 - T6 (`kadi.weather.water` + migration `Weather.water_balance` / `Weather.water_balance_report`) |
| Date | `2026-12-29` |
| SHA d'entrée | `347ada1` (`refactor/v2.0.0` après fusion PR #362 `f5aa204` et PR #363 `347ada1`) |
| Arbitrages mainteneur | `1B` (`kadi.weather.water` + migration `Weather.water_balance` / `Weather.water_balance_report`), `2A-1` (`CROP_KC` FAO-56 Table 12), `2B-1` (`SOIL_PARAMS` provisoires), `2C-1` (seuils AMC `12.5 / 35.5 mm`), `3A-1` (bascule ET0 conditionnée par `elevation_m` + 3 colonnes Penman), `3B-1` (`NaN` -> `DataError`, `stress_index > stress_threshold`), `4` |
| Statut consultations externes | Agronome / pédologue / hydrologue béninois : **`pending`** (non déclarée réalisée) |

---

## 1. Évapotranspiration de référence (`ET0`) et ruissellement (`kadi.weather.water`)

| Fonction | Formule et conventions | Référence primaire vérifiable | Limites et domaine d'application |
|---|---|---|---|
| `et0_hargreaves` (`FR-WE-50`) | $\text{ET}_0 = \max\!\left(0.0,\; 0.408 \times 0.0023 \times R_a \times (T_{\text{mean}} + 17.8) \times \sqrt{\max(0, T_{\max} - T_{\min})}\right)$ avec $R_a$ calculé par FAO-56 Eqs. 21-25 ($G_{sc} = 0.0820\;\text{MJ}\,\text{m}^{-2}\,\text{min}^{-1}$). | Allen, R. G., Pereira, L. S., Raes, D., & Smith, M. (1998). *Crop evapotranspiration: Guidelines for computing crop water requirements*, FAO Irrigation and Drainage Paper No. 56, Eqs. 21-25 et Eq. 52. | Méthode thermique de substitution lorsque l'altitude ou les variables atmosphériques complètes ne sont pas disponibles. Ne remplace pas Penman-Monteith en présence de données météorologiques complètes. |
| `et0_penman_monteith` (`FR-WE-51`, `FR-WE-52`) | $\text{ET}_0 = \max\!\left(0.0,\; \frac{0.408 \Delta (R_n - G) + \gamma \frac{900}{T_{\text{mean}} + 273} u_2 (e_s - e_a)}{\Delta + \gamma (1 + 0.34 u_2)}\right)$ avec $G = 0$, $P(z)$ Eq. 7 (`elevation_m` explicite), $\gamma$ Eq. 8, $e^\circ$ Eq. 11, $e_s$ Eq. 12, $\Delta$ Eq. 13, $e_a$ Eq. 17 (`rh_min_pct`/`rh_max_pct`) ou Eq. 19 (`relative_humidity_pct`), $R_{so}$ Eq. 37, $R_{ns}$ Eq. 38 ($\alpha = 0.23$), $R_{nl}$ Eq. 39 ($\sigma = 4.903 \times 10^{-9}\;\text{MJ}\,\text{K}^{-4}\,\text{m}^{-2}\,\text{j}^{-1}$). | Allen et al. (1998), FAO-56 Eqs. 6, 7, 8, 11-13, 17, 19, 21-25, 37-40, 42 et Exemple 18 (Uccle). | Corrige le défaut P1 v1.2.2 (`z=200 m` codé en dur et `rnl=0.2*Rs`). Exige `elevation_m` explicite dans `[-500, 9000] m`, `RH` dans `[0, 100] %`, `u2 >= 0` (à 2 m), `Rs >= 0`. Aucun repli silencieux vers Hargreaves si des colonnes Penman manquent (`3A-1`). |
| `runoff` (`FR-WE-56`, `PARAM-WE-04`, `2C-1`) | Ajustement AMC sur pluie cumulée des 5 jours précédents (`< 12.5 mm` AMC I : $\text{CN}_I = \text{CN}_{II} / (2.281 - 0.0128\,\text{CN}_{II})$ ; `[12.5, 35.5]` AMC II ; `> 35.5 mm` AMC III : $\text{CN}_{III} = \min(100, \text{CN}_{II} / (0.427 + 0.00573\,\text{CN}_{II}))$). $S = 25400/\text{CN} - 254$, $I_a = 0.2 S$. Si $P \le I_a$ : $Q = 0$ ; sinon $Q = (P - I_a)^2 / (P + 0.8 S)$. | USDA-SCS (1972), *National Engineering Handbook Section 4* (NEH-4) ; Hawkins, Hjelmfelt & Zevenbergen (1985) ; Chow, Maidment & Mays (1988). | **Nuance documentée (`PARAM-WE-04`) :** NEH-4 distingue saison dormante (`12.7 / 27.9 mm`) et saison de croissance (`35.6 / 53.3 mm`) ; KadiPy applique les seuils hybrides du contrat T1 (`12.5 / 35.5 mm`), en attente d'avis hydrologue/agronome. Ne modélise pas un hydrogramme de bassin versant. |

---

## 2. Bilan hydrique journalier de la zone racinaire (`water_balance`, `water_balance_report`)

- **Modèle (`FR-WE-54`, `FR-WE-55`, `weather-contracts.md` §10) :** modèle comptable journalier à réservoir unique (volume de contrôle = zone racinaire de la parcelle, inspiré de FAO-56 sans facteur de stress $K_s$) :
  - $P_{\text{eff},t} = \max(0.0,\; P_t - Q_t)$ (`effective_precip_mm`, `mm/j`).
  - $\text{ET}_{c,t} = K_c \times \text{ET}_{0,t}$ (`etc_mm`, `mm/j`) : **demande en eau potentielle standard de la culture (FAO-56 Chapitre 6)**.
  - **Distinction explicite `ETc` vs `ETa` (point de revue PR #364) :** le modèle T6 n'implémente pas le coefficient de stress hydrique $K_s$ ni la réserve facilement utilisable $\text{RAW} = p \times \text{TAW}$ (FAO-56 Chapitre 8, Eqs. 82-84, $\text{ET}_a = \text{ET}_{c,\text{adj}} = K_s K_c \text{ET}_0$), ni l'irrigation. Lorsque la réserve utile du sol devient nulle (`reserve_mm == 0.0`, `deficit_mm == taw_mm`), le déficit est borné à `taw_mm` (aucune extraction négative), mais `etc_mm` et `total_etc_mm` continuent de représenter la **demande potentielle standard** `Kc * ET0` et non une évapotranspiration réelle `ETa` réduite. L'introduction éventuelle d'un modèle `RAW` / $K_s$ / `ETa` relève d'une demande de changement ultérieure soumise à validation agronomique des fractions `p` par culture.
  - **Hypothèse par défaut d'état initial à la capacité au champ (point de revue PR #364) :** le paramètre contractuel `initial_deficit_mm: float = 0.0` initialise le réservoir à **100 % de sa réserve utile** (`reserve_mm = taw_mm`, `deficit_mm = 0.0`, sol supposé à la capacité au champ au jour 0). Lorsque la période simulée débute en fin de saison sèche ou sans phase de mise en régime (spin-up), cette hypothèse surestime l'eau initialement disponible ; l'appelant doit alors fournir un `initial_deficit_mm > 0.0` explicite dans `[0.0, taw_mm]` (à titre de comparaison, `tests/reference/datasets/v1.0.0/uc3/soil_crop_params.json` documente une hypothèse `initial_reserve_ratio = 0.5`, soit `initial_deficit_mm = 0.5 * taw_mm`).
  - $\text{deficit}_t = \min(\text{TAW},\; \max(0.0,\; \text{deficit}_{t-1} - P_{\text{eff},t} + \text{ET}_{c,t}))$, initialisé à `initial_deficit_mm` dans `[0.0, TAW]`.
  - $\text{reserve}_t = \text{TAW} - \text{deficit}_t$ (invariant exact `reserve_mm + deficit_mm == taw_mm`, `0.0 <= deficit_mm <= taw_mm`, conservé en `float64` sans arrondi prématuré).
  - $\text{stress\_index}_t = \text{deficit}_t / \text{TAW}$ dans `[0.0, 1.0]` (indicateur physique descriptif d'épuisement de la réserve, ne constituant pas à lui seul un diagnostic agronomique de terrain).
  - `stress_days` (`FR-X-02`, arbitrage `3B-1`) : nombre strict de jours vérifiant `stress_index > stress_threshold`.
- **Sélection ET0 (`3A-1`) :** `"penman_monteith"` uniquement si `elevation_m is not None` et les 3 colonnes (`relative_humidity_pct`, `wind_speed_m_s`, `solar_radiation_mj_m2`) sont présentes ; `DataError` si `elevation_m` est fourni sans ces 3 colonnes ; `"hargreaves"` si `elevation_m is None`.
- **Données manquantes (`FR-WE-58`, `CR-0003` / `DC-WE-05`, `3B-1`) :** toute série vide, colonne requise absente, jour calendaire manquant ou `NaN` lève `DataError(required_count, available_count, missing_count)`. Aucune valeur manquante n'est jamais comblée par `0.0`.

---

## 3. Tables de paramètres publiées (immuables, sans référentiel officiel `G4 / DE-3`)

> **Avertissement de gouvernance (`G4 / DE-3`, `QU-5`, `PARAM-WE-01`, `PARAM-WE-03`) :** `CROP_KC` et `SOIL_PARAMS` fournissent uniquement les paramètres techniques minimaux de calcul en anglais (`ADR-0004`, `ADR-0006`). Elles ne constituent pas un référentiel officiel de cultures ou de sols du Bénin. Les paramètres pédologiques de `SOIL_PARAMS` ne sont pas des mesures locales de parcelle ; des valeurs mesurées peuvent toujours être injectées via `SoilParameters(...)` (`UC-3` A3).

### 3.1 Coefficients culturaux `kadi.weather.water.CROP_KC` (`PARAM-WE-01`, `FR-WE-57`, `2A-1`)

| Culture (`crop`) | `initial` | `mid` | `end` | Source primaire | Écarts et suivi |
|---|---:|---:|---:|---|---|
| `maize` | `0.30` | `1.20` | `0.35` | Allen et al. (1998), FAO-56 Table 12 (maïs grain sec) | `uc3/soil_crop_params.json` porte `late=0.60` (maïs vert/sucré FAO-56 Table 12). Choix grain sec retenu en `2A-1` ; avis agronome INRAB en attente. |
| `rice` | `1.05` | `1.20` | `0.90` | Allen et al. (1998), FAO-56 Table 12 (riz) | Fin de cycle `0.90-0.60` selon drainage pré-récolte ; avis agronome INRAB en attente. |
| `cassava` | `0.30` | `0.80` | `0.30` | Allen et al. (1998), FAO-56 Table 12 (manioc, Année 1) | Année 2 FAO-56 Table 12 : `(0.30, 1.10, 0.50)`. Choix Année 1 retenu en `2A-1` ; alias français `"manioc"` retiré. |
| `sorghum` | `0.30` | `1.00` | `0.55` | Allen et al. (1998), FAO-56 Table 12 (sorgho grain) | Suivi variétal INRAB en attente. |
| `tomato` | `0.60` | `1.15` | `0.70` | Allen et al. (1998), FAO-56 Table 12 (tomate) | Suivi variétal INRAB en attente. |

### 3.2 Paramètres physiques de sol `kadi.weather.water.SOIL_PARAMS` (`PARAM-WE-03`, `FR-WE-53`, `2B-1`)

| Classe (`soil_class`) | `taw_mm` (`mm`) | `cn_amc2` (sans unité) | `ksat_mm_h` (`mm/h`) | Statut | Remarques et suivi |
|---|---:|---:|---:|---|---|
| `ferruginous` | `100.0` | `82.0` | `15.0` | **Provisoire** (hypothèse documentée) | Non mesuré localement ; dépend de la profondeur racinaire effective ; validation pédologue/INRAB en attente. |
| `ferrallitic` | `130.0` | `75.0` | `35.0` | **Provisoire** (hypothèse documentée) | Non mesuré localement ; validation pédologue/INRAB en attente. |
| `sandy` | `60.0` | `65.0` | `100.0` | **Provisoire** (hypothèse documentée) | Non mesuré localement ; validation pédologue/INRAB en attente. |
| `loamy` | `150.0` | `78.0` | `10.0` | **Provisoire** (hypothèse documentée) | Aligné sur la capture v1.2.2 (`water_balance_invariants_oracle.json`) ; diffère de `uc3/soil_crop_params.json` (`120.0 mm`). Injection explicite `SoilParameters` supportée (`UC-3` A3). |

---

## 4. Oracles indépendants vérifiés en T6 (sans modifier `tests/reference/`)

| ID Oracle | Entrées et référence | Sortie attendue | Résultat observé T6 | Tolérance | Test associé |
|---|---|---|---|---|---|
| `OR-WE-07` | Jeu gelé `uc3/water_balance_maize_cycle_2020.csv` (120 j Abomey 2020) vs `uc3/water_balance_invariants_oracle.json` (FAO-56 Eq. 52) | `min=2.1067`, `mean=4.5279`, `max=6.1974`, `sum=543.3461 mm` ; `max(\|reserve+deficit-150\|)=0.0` | **`2.1067` / `4.5279` / `6.1974` / `543.3461 mm`** ; **`0.0`** | `<= 1e-4 mm` | `test_uc3_water_oracles.py` |
| `OR-WE-08` | FAO-56 Exemple 18 (Uccle, `lat=50.80° N`, `z=100 m`, `J=187`, `Tmin=12.3`, `Tmax=21.5`, `RHmin=63`, `RHmax=84`, `u2=2.078`, `Rs=22.07`) | Eq. 17 : `3.8801 mm/j` (`3.9 mm/j` publié) ; Eq. 19 (`RHmean=73.5 %`) : `3.7873 mm/j` | **`3.8801 mm/j`** (Eq. 17) et **`3.7873 mm/j`** (Eq. 19) | `<= 1e-4 mm/j` (`<= 0.05` vs `3.9`) | `test_water.py::test_et0_penman_monteith_fao56_example_18_and_sensitivities` |
| `OR-WE-09` | Cas analytiques SCS-CN (`CN2=80`, `P=50 mm`, AMC I `5 mm` / AMC II `12.5..35.5 mm` / AMC III `50 mm` + `P <= Ia` -> `0`) + propriétés Hypothesis | Valeurs analytiques exactes (`AMC I < AMC II = 13.8025 < AMC III`) et conservation `reserve + deficit == taw` | **Exact (`<= 1e-9 mm`)** | `<= 1e-6 mm` | `test_water.py`, `test_water_properties.py` |
