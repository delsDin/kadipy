# Registre scientifique T6 - Hydrologie, ET0 et bilan hydrique (`kadi.weather.water`)

| Champ | Valeur |
|---|---|
| Projet | KadiPy v2.0.0 (`delsDin/kadipy`) |
| Lot | Phase 4 - T6 (`kadi.weather.water` + migration `Weather.water_balance` / `Weather.water_balance_report`) |
| Date | `2026-12-29` |
| SHA d'entrée | `347ada1` (`refactor/v2.0.0` après PR #362 `f5aa204` et PR #363 `347ada1`) puis `bea7670` (PR #365 `CR-0004` / `DC-WE-06` fusionnée dans `refactor/v2.0.0`) |
| Arbitrages mainteneur | T6 initial : `1B`, `2A-1`, `2B-1`, `2C-1`, `3A-1`, `3B-1`, `4` ; `CR-0004` (`DC-WE-06`, `2026-12-29`) : `1A` ($D_{\text{ref},i}$ post-infiltration), `2A` (`stress_index = 1 - Ks`), `3A` (ajustement Footnote 2), `3P-1` (`depletion_fraction` optionnel), `4` (15 exports, 13 colonnes, 3 totaux), `5A`, complément normatif `FR-WE-58` (rejet atomique `DataError` avec dates ISO sur précipitations manquantes `NaN`, `kadi/errors.py` inchangé) et amendement revue PR #364 (`1A-i` `prior_precip_mm` + extraction pré-`start` + repli neutre AMC II, `2A` `Ks` effectif réalisé sur très faibles `TAW`, `3A` statut descriptif de `ksat_mm_h`, `4A` synchronisation directe sur PR #364) |
| Statut consultations externes | Agronome / pédologue / hydrologue béninois : **`pending`** (non déclarée réalisée) |

---

## 1. Évapotranspiration de référence (`ET0`) et ruissellement (`kadi.weather.water`)

| Fonction | Formule et conventions | Référence primaire vérifiable | Limites et domaine d'application |
|---|---|---|---|
| `et0_hargreaves` (`FR-WE-50`) | $\text{ET}_0 = \max\!\left(0.0,\; 0.408 \times 0.0023 \times R_a \times (T_{\text{mean}} + 17.8) \times \sqrt{\max(0, T_{\max} - T_{\min})}\right)$ avec $R_a$ calculé par FAO-56 Eqs. 21-25 ($G_{sc} = 0.0820\;\text{MJ}\,\text{m}^{-2}\,\text{min}^{-1}$). | Allen, R. G., Pereira, L. S., Raes, D., & Smith, M. (1998). *Crop evapotranspiration: Guidelines for computing crop water requirements*, FAO Irrigation and Drainage Paper No. 56, Eqs. 21-25 et Eq. 52. | Méthode thermique de substitution lorsque l'altitude ou les variables atmosphériques complètes ne sont pas disponibles. Ne remplace pas Penman-Monteith en présence de données météorologiques complètes. |
| `et0_penman_monteith` (`FR-WE-51`, `FR-WE-52`) | $\text{ET}_0 = \max\!\left(0.0,\; \frac{0.408 \Delta (R_n - G) + \gamma \frac{900}{T_{\text{mean}} + 273} u_2 (e_s - e_a)}{\Delta + \gamma (1 + 0.34 u_2)}\right)$ avec $G = 0$, $P(z)$ Eq. 7 (`elevation_m` explicite), $\gamma$ Eq. 8, $e^\circ$ Eq. 11, $e_s$ Eq. 12, $\Delta$ Eq. 13, $e_a$ Eq. 17 (`rh_min_pct`/`rh_max_pct`) ou Eq. 19 (`relative_humidity_pct`), $R_{so}$ Eq. 37, $R_{ns}$ Eq. 38 ($\alpha = 0.23$), $R_{nl}$ Eq. 39 ($\sigma = 4.903 \times 10^{-9}\;\text{MJ}\,\text{K}^{-4}\,\text{m}^{-2}\,\text{j}^{-1}$). | Allen et al. (1998), FAO-56 Eqs. 6, 7, 8, 11-13, 17, 19, 21-25, 37-40, 42 et Exemple 18 (Uccle). | Corrige le défaut P1 v1.2.2 (`z=200 m` codé en dur et `rnl=0.2*Rs`). Exige `elevation_m` explicite dans `[-500, 9000] m`, `RH` dans `[0, 100] %`, `u2 >= 0` (à 2 m), `Rs >= 0`. Aucun repli silencieux vers Hargreaves si des colonnes Penman manquent (`3A-1`). |
| `runoff` (`FR-WE-56`, `PARAM-WE-04`, `2C-1`, `1A-i`) | Ajustement AMC sur pluie cumulée des 5 jours précédents (`< 12.5 mm` AMC I : $\text{CN}_I = \text{CN}_{II} / (2.281 - 0.0128\,\text{CN}_{II})$ ; `[12.5, 35.5]` AMC II ; `> 35.5 mm` AMC III : $\text{CN}_{III} = \min(100, \text{CN}_{II} / (0.427 + 0.00573\,\text{CN}_{II}))$). $S = 25400/\text{CN} - 254$, $I_a = 0.2 S$. Si $P \le I_a$ : $Q = 0$ ; sinon $Q = (P - I_a)^2 / (P + 0.8 S)$. Dans `water_balance` / `water_balance_report`, `prior_precip_mm` (`0..5` jours chronologiques) ou l'extraction automatique des `<= 5` jours contigus finis pré-`start` amorce la fenêtre de 5 jours ; tout jour disposant de `< 5` jours antérieurs connus utilise la classe neutre **AMC II (`cn_amc2`)** (zéro biais artificiel vers AMC I et zéro imputation `0,0 mm` sur lacune/`NaN`). | USDA-SCS (1972), *National Engineering Handbook Section 4* (NEH-4) ; Hawkins, Hjelmfelt & Zevenbergen (1985) ; Chow, Maidment & Mays (1988). | **Nuance documentée (`PARAM-WE-04`) :** NEH-4 distingue saison dormante (`12.7 / 27.9 mm`) et saison de croissance (`35.6 / 53.3 mm`) ; KadiPy applique les seuils hybrides du contrat T1 (`12.5 / 35.5 mm`), en attente d'avis hydrologue/agronome. Ne modélise pas un hydrogramme de bassin versant. |

---

## 2. Bilan hydrique journalier FAO-56 Chapitre 8 (`water_balance`, `water_balance_report`, `CR-0004` / `DC-WE-06`)

- **Modèle (`FR-WE-54`, `FR-WE-55`, `FR-WE-58`, `CR-0004` / `DC-WE-06`, Allen et al., 1998, FAO-56 Chapitre 8 Eqs. 81, 83, 84, 85, 88 et Table 22 Notes 2 et 4) :** bilan journalier de la zone racinaire en culture pluviale ($I_i = 0$, remontée capillaire $CR_i = 0$) à fermeture massique exacte sans écrêtage silencieux :
  - $P_{\text{eff},i} = \max(0.0,\; P_i - Q_i)$ (`effective_precip_mm`, `mm/j`).
  - $\text{ET}_{c,i} = K_c \times \text{ET}_{0,i}$ (`etc_mm`, `mm/j`) : **demande potentielle standard de la culture** (FAO-56 Chapitre 6).
  - $p_i = \text{clip}\!\left(p_{\text{base}} + 0.04 \times (5.0 - \text{ET}_{c,i}),\; 0.10,\; 0.80\right)$ (FAO-56 Table 22 Note 2), où $p_{\text{base}} = \text{CROP\_DEPLETION\_FRACTION}[\text{crop}]$ ou la surcharge explicite `depletion_fraction` dans `(0.0, 1.0)` (`3A`, `3P-1`).
  - $\text{RAW}_i = p_i \times \text{TAW}$ (`raw_mm`, `mm`, FAO-56 Eq. 83) : réserve facilement utilisable.
  - $D_{\text{ref},i} = \max(0.0,\; D_{r,i-1} - P_{\text{eff},i})$ (`1A`, déficit post-infiltration) ; coefficient théorique FAO-56 Eq. 84 :
    $$K_{s,\text{eq84},i} = \begin{cases} 1.0 & \text{si } D_{\text{ref},i} \le \text{RAW}_i \\ \max\!\left(0.0,\; \dfrac{\text{TAW} - D_{\text{ref},i}}{\text{TAW} - \text{RAW}_i}\right) & \text{si } D_{\text{ref},i} > \text{RAW}_i \end{cases}$$
  - **Coefficient de stress effectif réalisé (`2A` amendement PR #364) et évapotranspiration réelle `ETa` :** lorsque $\text{ET}_{c,i} > 0.0$ et $S_{i-1} + P_{\text{eff},i} < K_{s,\text{eq84},i} \times \text{ET}_{c,i}$ (cas des très faibles `TAW` personnalisés où l'eau physiquement disponible plafonne le prélèvement), $\text{ET}_{a,i} = S_{i-1} + P_{\text{eff},i}$ et $K_{s,i} = \min(K_{s,\text{eq84},i},\; (S_{i-1} + P_{\text{eff},i}) / \text{ET}_{c,i}) = \text{ET}_{a,i} / \text{ET}_{c,i}$ ; sinon $K_{s,i} = K_{s,\text{eq84},i}$ et $\text{ET}_{a,i} = K_{s,i} \times \text{ET}_{c,i}$ (identique à FAO-56 Eq. 81 sur tous les sols standard `TAW >= 60 mm`, et sans division par zéro lorsque $\text{ET}_{c,i} = 0.0$).
  - $\text{unmet\_etc}_i = \text{ET}_{c,i} - \text{ET}_{a,i} = (1.0 - K_{s,i}) \times \text{ET}_{c,i} \ge 0.0$ (`unmet_etc_mm`, `mm/j`) : demande évaporative non satisfaite.
  - $\text{DP}_i = \max(0.0,\; P_{\text{eff},i} - \text{ET}_{a,i} - D_{r,i-1}) \ge 0.0$ (`deep_percolation_mm`, `mm/j`, FAO-56 Eq. 88) : percolation profonde au-delà de la capacité au champ.
  - $D_{r,i} = D_{r,i-1} - P_{\text{eff},i} + \text{ET}_{a,i} + \text{DP}_i \in [0.0, \text{TAW}]$ (`deficit_mm`, FAO-56 Eq. 85) et $S_i = \text{TAW} - D_{r,i}$ (`reserve_mm`), initialisés à `initial_deficit_mm` dans `[0.0, TAW]`.
  - $\text{stress\_index}_i = 1.0 - K_{s,i} \in [0.0, 1.0]$ (`2A`, indice physiologique FAO-56 ; nul tant que $D_{\text{ref},i} \le \text{RAW}_i$ hors plafonnement physique, égal à `1.0` au point de flétrissement, bien défini même si $\text{ET}_{c,i} = 0$).
  - `stress_days` (`FR-X-02`, arbitrage `3B-1`) : nombre strict de jours vérifiant `stress_index > stress_threshold`.
- **Invariants de conservation et de cohérence exacts (vérifiés en `float64` sans arrondi prématuré) :**
  - $S_i + D_{r,i} = \text{TAW}$ et $0.0 \le D_{r,i} \le \text{TAW}$ (`FR-WE-54`, `FR-WE-55`) ;
  - $S_i - S_{i-1} = P_{\text{eff},i} - \text{ET}_{a,i} - \text{DP}_i$ (conservation massique journalière) et $S_N - S_0 = \sum P_{\text{eff}} - \sum \text{ET}_a - \sum \text{DP}$ (conservation cumulée) ;
  - $\text{ET}_{a,i} = K_{s,i} \times \text{ET}_{c,i}$, $\text{ET}_{c,i} = \text{ET}_{a,i} + \text{unmet\_etc}_i$, $\text{unmet\_etc}_i = \text{stress\_index}_i \times \text{ET}_{c,i}$ et $\sum \text{ET}_c = \sum \text{ET}_a + \sum \text{unmet\_etc}$.
- **Hypothèse par défaut d'état initial à la capacité au champ :** le paramètre contractuel `initial_deficit_mm: float = 0.0` initialise le réservoir à **100 % de sa réserve utile** (`reserve_mm = taw_mm`, `deficit_mm = 0.0`). Lorsque la période simulée débute en fin de saison sèche ou sans phase de mise en régime (spin-up), l'appelant doit fournir un `initial_deficit_mm > 0.0` explicite dans `[0.0, taw_mm]` (à titre de comparaison, `tests/reference/datasets/v1.0.0/uc3/soil_crop_params.json` documente `initial_reserve_ratio = 0.5`).
- **Sélection ET0 (`3A-1`) :** `"penman_monteith"` uniquement si `elevation_m is not None` et les 3 colonnes (`relative_humidity_pct`, `wind_speed_m_s`, `solar_radiation_mj_m2`) sont présentes ; `DataError` si `elevation_m` est fourni sans ces 3 colonnes ; `"hargreaves"` si `elevation_m is None`.
- **Données manquantes et rejet atomique (`FR-WE-58`, `CR-0003` / `DC-WE-05`, `CR-0004` / `DC-WE-06`) :** toute série vide, colonne requise absente, lacune calendaire ou observation `NaN` (notamment `precip_mm`) est rejetée **avant toute mise à jour de l'état du réservoir** par `kadi.errors.DataError(required_count, available_count, missing_count)` en identifiant dans le message les dates ISO concernées (`YYYY-MM-DD`, jusqu'à 10 dates puis `... (+N more)`). Aucune valeur manquante (`NaN`) n'est jamais imputée ni assimilée à un jour sec (`0.0 mm`).

---

## 3. Tables de paramètres publiées (immuables, sans référentiel officiel `G4 / DE-3`)

> **Avertissement de gouvernance (`G4 / DE-3`, `QU-5`, `PARAM-WE-01`, `PARAM-WE-03`) :** `CROP_KC`, `CROP_DEPLETION_FRACTION` et `SOIL_PARAMS` fournissent uniquement les paramètres techniques minimaux de calcul en anglais (`ADR-0004`, `ADR-0006`). Elles ne constituent pas un référentiel officiel de cultures ou de sols du Bénin. Les paramètres pédologiques de `SOIL_PARAMS` ne sont pas des mesures locales de parcelle ; des valeurs mesurées peuvent toujours être injectées via `SoilParameters(...)` (`UC-3` A3) et `depletion_fraction` (`UC-3` A4).

### 3.1 Coefficients culturaux `kadi.weather.water.CROP_KC` (`PARAM-WE-01`, `FR-WE-57`, `2A-1`)

| Culture (`crop`) | `initial` | `mid` | `end` | Source primaire | Écarts et suivi |
|---|---:|---:|---:|---|---|
| `maize` | `0.30` | `1.20` | `0.35` | Allen et al. (1998), FAO-56 Table 12 (maïs grain sec) | `uc3/soil_crop_params.json` porte `late=0.60` (maïs vert/sucré FAO-56 Table 12). Choix grain sec retenu en `2A-1` ; avis agronome INRAB en attente. |
| `rice` | `1.05` | `1.20` | `0.90` | Allen et al. (1998), FAO-56 Table 12 (riz) | Fin de cycle `0.90-0.60` selon drainage pré-récolte ; avis agronome INRAB en attente. |
| `cassava` | `0.30` | `0.80` | `0.30` | Allen et al. (1998), FAO-56 Table 12 (manioc, Année 1) | Année 2 FAO-56 Table 12 : `(0.30, 1.10, 0.50)`. Choix Année 1 retenu en `2A-1` ; alias français `"manioc"` retiré. |
| `sorghum` | `0.30` | `1.00` | `0.55` | Allen et al. (1998), FAO-56 Table 12 (sorgho grain) | Suivi variétal INRAB en attente. |
| `tomato` | `0.60` | `1.15` | `0.70` | Allen et al. (1998), FAO-56 Table 12 (tomate) | Suivi variétal INRAB en attente. |

### 3.2 Fractions d'épuisement `kadi.weather.water.CROP_DEPLETION_FRACTION` (`CR-0004` / `DC-WE-06`, `FR-WE-54`)

| Culture (`crop`) | $p_{\text{Table 22}}$ (à $\text{ET}_c \approx 5\;\text{mm/j}$) | Source primaire | Limites et suivi |
|---|---:|---|---|
| `maize` | `0.55` | Allen et al. (1998), FAO-56 Table 22 (maïs grain) | Aligné sur `CROP_KC["maize"]` ; ajustement journalier Footnote 2 appliqué ; avis agronome INRAB en attente. |
| `rice` | `0.20` | Allen et al. (1998), FAO-56 Table 22 (riz) | **Limite FAO-56 Table 22 Footnote 4 :** pour le riz inondé (*paddy*), `0.20` est défini par rapport à la saturation plutôt qu'à la capacité au champ. Surcharge possible via `depletion_fraction` (`UC-3` A4) pour le riz pluvial. |
| `cassava` | `0.35` | Allen et al. (1998), FAO-56 Table 22 (manioc, Année 1) | Aligné sur `CROP_KC["cassava"]` Année 1 (Année 2 FAO-56 : `0.40`). Avis agronome INRAB en attente. |
| `sorghum` | `0.55` | Allen et al. (1998), FAO-56 Table 22 (sorgho grain) | Avis agronome INRAB en attente. |
| `tomato` | `0.40` | Allen et al. (1998), FAO-56 Table 22 (tomate) | Avis agronome INRAB en attente. |

### 3.3 Paramètres physiques de sol `kadi.weather.water.SOIL_PARAMS` (`PARAM-WE-03`, `FR-WE-53`, `2B-1`)

| Classe (`soil_class`) | `taw_mm` (`mm`) | `cn_amc2` (sans unité) | `ksat_mm_h` (`mm/h`) | Statut | Remarques et suivi |
|---|---:|---:|---:|---|---|
| `ferruginous` | `100.0` | `82.0` | `15.0` | **Provisoire** (hypothèse documentée) | Non mesuré localement ; dépend de la profondeur racinaire effective ; validation pédologue/INRAB en attente. |
| `ferrallitic` | `130.0` | `75.0` | `35.0` | **Provisoire** (hypothèse documentée) | Non mesuré localement ; validation pédologue/INRAB en attente. |
| `sandy` | `60.0` | `65.0` | `100.0` | **Provisoire** (hypothèse documentée) | Non mesuré localement ; validation pédologue/INRAB en attente. |
| `loamy` | `150.0` | `78.0` | `10.0` | **Provisoire** (hypothèse documentée) | Aligné sur la capture v1.2.2 (`water_balance_invariants_oracle.json`) ; diffère de `uc3/soil_crop_params.json` (`120.0 mm`). Injection explicite `SoilParameters` supportée (`UC-3` A3). |

> **Statut d'utilisation de `ksat_mm_h` (`FR-WE-53`, arbitrage `3A` revue PR #364) :** `ksat_mm_h` est exposé sur `SoilParameters` en tant que descripteur physique normatif de conductivité hydraulique à saturation (`FR-WE-53`), destiné à la caractérisation pédologique et aux futurs modèles d'infiltration ou de drainage sous-journalier. Il n'est **pas consommé** par les équations journalières SCS-CN (`runoff`) ni par le bilan hydrique journalier FAO-56 Chapitre 8 (`water_balance`), où la percolation profonde journalière est calculée directement par excès au-dessus de la capacité au champ (`FAO-56 Eq. 88`).

---

## 4. Oracles indépendants vérifiés en T6 (sans modifier `tests/reference/`)

| ID Oracle | Entrées et référence | Sortie attendue | Résultat observé T6 | Tolérance | Test associé |
|---|---|---|---|---|---|
| `OR-WE-07` | Jeu gelé `uc3/water_balance_maize_cycle_2020.csv` (120 j Abomey 2020) vs `uc3/water_balance_invariants_oracle.json` (FAO-56 Eq. 52) | `min=2.1067`, `mean=4.5279`, `max=6.1974`, `sum=543.3461 mm` ; `max(\|reserve+deficit-150\|)=0.0` | **`2.1067` / `4.5279` / `6.1974` / `543.3461 mm`** ; **`0.0`** | `<= 1e-4 mm` | `test_uc3_water_oracles.py` |
| `OR-WE-08` | FAO-56 Exemple 18 (Uccle, `lat=50.80° N`, `z=100 m`, `J=187`, `Tmin=12.3`, `Tmax=21.5`, `RHmin=63`, `RHmax=84`, `u2=2.078`, `Rs=22.07`) | Eq. 17 : `3.8801 mm/j` (`3.9 mm/j` publié) ; Eq. 19 (`RHmean=73.5 %`) : `3.7873 mm/j` | **`3.8801 mm/j`** (Eq. 17) et **`3.7873 mm/j`** (Eq. 19) | `<= 1e-4 mm/j` (`<= 0.05` vs `3.9`) | `test_water.py::test_et0_penman_monteith_fao56_example_18_and_sensitivities` |
| `OR-WE-09` | Cas analytiques SCS-CN (`CN2=80`, `P=50 mm`, AMC I/II/III + `P <= Ia` -> `0`, amorçage `prior_precip_mm` / pré-`start` et repli neutre AMC II) + régimes analytiques FAO-56 Ch. 8 (`D <= RAW`, `RAW < D < TAW`, épuisement + soulagement post-infiltration `1A`, percolation `DP > 0`, plafond `reserve_prev + P_eff` avec `Ks` effectif `2A` et `ETc = 0`) + propriétés Hypothesis (`TAW >= 2 mm`) | Valeurs analytiques exactes (`AMC I < AMC II = 13.8025 < AMC III`), conservation inconditionnelle `reserve_t - reserve_prev == P_eff - ETa - DP`, `ETa == Ks * ETc`, `ETc == ETa + unmet_etc`, `unmet_etc == stress_index * ETc` et `reserve + deficit == taw` | **Exact (`<= 1e-9 mm`)** | `<= 1e-6 mm` | `test_water.py`, `test_water_properties.py`, `test_uc3_water_oracles.py` |
