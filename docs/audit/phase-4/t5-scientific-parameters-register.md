# Registre scientifique T5 - Phénologie (`season`) et degrés-jours de croissance (`growth`)

| Champ | Valeur |
|---|---|
| Projet | KadiPy v2.0.0 (`delsDin/kadipy`) |
| Lot | Phase 4 - T5 (`kadi.weather.season`, `kadi.weather.growth`) |
| Date | `2026-12-28` |
| SHA d'entrée | `be847c38fd0d77c06716dfd65d6bd0a5d320ad93` (`refactor/v2.0.0` après PR #361) |
| Arbitrages mainteneur | `1A` (modules purs v2 ; façade `Weather` différée à T8), `2A` (5 cultures anglaises avec provenance provisoire explicite), `3A`, `3B`, `4` |
| Statut consultations externes | Agronome / climatologue béninois : **`pending`** (non déclarée réalisée) |

---

## 1. Méthodes phénologiques (`kadi.weather.season`)

| Méthode | Régime cible | Formule et seuils opérationnels | Référence primaire vérifiable | Politique `NaN` et limites (`CR-0003`) |
|---|---|---|---|---|
| Sivakumar (`onset`) | `unimodal` (`north`, `lat >= 9.0`) | Recherche dans `[1er mai .. 31 déc.]` de l'année cible : premier jour `t` dont le cumul sur `3` jours consécutifs atteint `>= 20.0 mm`, sans séquence sèche de plus de `7` jours consécutifs (`< 1.0 mm/j`) dans les `30` jours suivants. | Sivakumar, M. V. K. (1988). *Predicting rainy season potential from the onset of rains in Southern Sahelian and Sudanian climatic zones of West Africa*. Agricultural and Forest Meteorology, 42(4), 295-305. | Réindexation sur grille journalière continue (`freq="D"`). Toute fenêtre de déclenchement (3 j) ou de contrôle (30 j) contenant un `NaN` ou un jour absent ne déclenche pas (`None`). |
| Walter-Anyadike cumulatif progressif (`onset`, `CR-0002`) | `bimodal` (`south`, `lat < 7.5`) et `transitional` (`centre`, `7.5 <= lat < 9.0`) | Deux fenêtres indépendantes : `S1 = [1er janv. .. 31 juil.]`, `S2 = [1er août .. 31 déc.]`. Premier mois où le cumul mensuel **progressif** `accum_prior + R_m` atteint `50.8 mm` (Walter) et `8.3 %` du cumul de fenêtre (Anyadike) ; jour interpolé `clip(int(D_m * (T - accum_prior) / R_m), 1, D_m)` ; date hybride = jour julien médian `(doy_w + doy_a) // 2`. | Walter, M. W. (1967). *Length of the rainy season in Nigeria*. Nigerian Geographical Journal, 10, 123-128 ; Anyadike, R. N. C. (1993). *Seasonal and annual rainfall variations over Nigeria*. International Journal of Climatology, 13(5), 567-580. | Toute fenêtre contenant un `NaN` ou dont le cumul total reste `< 50.8 mm` retourne `None` (empêchant un faux déclenchement Anyadike sur une saison sèche, `FR-WE-32`). |
| Cessation à rebours (`cessation`) | Tous régimes | Cumul à rebours depuis la fin de fenêtre (`31 juil.` pour `S1`, `31 déc.` pour `S2` et `unimodal`) jusqu'au premier (dernier calendaire) jour où le cumul restant atteint `>= 20.0 mm`. | `EXIGENCE.md` (`FR-WE-34`, `FR-WE-35`) et `weather-contracts.md` §10. | Si un `NaN` est rencontré avant d'atteindre `20.0 mm`, retourne `None`. Invariant strict par saison : si `cessation < onset`, retourne `None` et `duration_days = None`. |
| Fiabilité climatologique (`FR-WE-36`) | Tous régimes | Comptage `years_count` des années calendaires **complètes** (`365` ou `366` jours présents sans aucun `NaN`) ; `reliable = (years_count >= 30)`. | Organisation météorologique mondiale (OMM), norme climatologique de 30 ans. | Ne bloque jamais un calcul exploratoire lorsque `years_count < 30`, mais expose explicitement `reliable=False`. |

---

## 2. Formule et paramètres culturaux GDD (`kadi.weather.growth`)

### 2.1 Formule et seuils de stades

- **Formule journalière (`FR-WE-40`) :** $\text{GDD}_j = \max\!\left(0.0,\; \frac{T_{\min,\text{eff}} + T_{\max,\text{eff}}}{2.0} - T_{\text{base}}\right)$, où $T_{\min,\text{eff}} = \min(T_{\min}, T_{\text{upper}})$ et $T_{\max,\text{eff}} = \min(T_{\max}, T_{\text{upper}})$ lorsque le plafond optionnel `t_upper` est fourni (`None` par défaut). Source : McMaster, G. S., & Wilhelm, W. W. (1997). *Growing degree-days: one equation, two interpretations*. Agricultural and Forest Meteorology, 87(4), 291-300.
- **Distinction froid vs données absentes (`FR-WE-44`, arbitrage `3B`) :** des températures valides $\le T_{\text{base}}$ donnent exactement `0.0 degC.j` ; toute période `[start, end]` vide ou présentant au moins un jour sans `temp_min_c` ou `temp_max_c` valide lève `DataError(required_count=..., available_count=..., missing_count=...)`.
- **Progression et stades (`FR-WE-42`) :** `pct_cycle = min(100.0, 100.0 * gdd_accumulated / gdd_required)` (`gdd_accumulated` non plafonné ni arrondi) ; `pct_cycle <= 60.0 -> "vegetative"`, `60.0 < pct_cycle <= 90.0 -> "flowering"`, `pct_cycle > 90.0 -> "maturity"`.

### 2.2 Table `kadi.weather.growth.CROP_PARAMS` (`PARAM-WE-02`, arbitrage `2A`)

> **Avertissement de gouvernance (`G4 / DE-3`, `PARAM-WE-02`) :** la table `CROP_PARAMS` porte exclusivement des constantes thermiques GDD en anglais (l'alias français `"manioc"` est supprimé selon `ADR-0004` et `ADR-0006`). Elle ne constitue pas un référentiel officiel de codes cultures (`G4 / DE-3` reste ouvert). Les sommes `gdd_required` sont explicitement qualifiées de **provisoires** jusqu'à validation variétale INRAB / agronome béninois.

| Culture (`crop`) | `t_base_c` (`degC`) | `gdd_required` (`degC.j`) | `t_upper_c` défaut | Statut `Tbase` | Statut `gdd_required` | Source enregistrée |
|---|---:|---:|---|---|---|---|
| `maize` | `10.0` | `1300.0` | `None` | Sourcé (littérature primaire) | **Provisoire** (hérité v1.2.2, cycle moyen) | McMaster & Wilhelm (1997), *Agric. Forest Meteorol.* 87, 291-300 ; validation variétale INRAB en attente |
| `rice` | `10.0` | `1500.0` | `None` | Sourcé (littérature primaire) | **Provisoire** (hérité v1.2.2) | Gao et al. (1992) / base FAO riz tropical (`10 degC`) ; validation INRAB en attente |
| `cassava` | `14.0` | `3000.0` | `None` | Sourcé (littérature primaire) | **Provisoire** (hérité v1.2.2) | Matthews & Hunt (1994) / El-Sharkawy (2004) (`13-14 degC`) ; validation INRAB en attente |
| `sorghum` | `11.0` | `1400.0` | `None` | Sourcé (littérature primaire) | **Provisoire** (hérité v1.2.2) | Hammer, Carberry & Muchow (1993), *Field Crops Res.* 33(3), 293-310 (`11 degC`) ; validation INRAB en attente |
| `tomato` | `10.0` | `1000.0` | `None` | Sourcé (littérature primaire) | **Provisoire** (hérité v1.2.2) | Perry et al. (1997) / base FAO tomate (`10 degC`) ; validation INRAB en attente |

---

## 3. Oracles indépendants vérifiés en T5 (sans modifier `tests/reference/`)

| ID Oracle | Entrées et référence | Sortie attendue | Résultat observé T5 | Tolérance | Test associé |
|---|---|---|---|---|---|
| `OR-WE-03` | Série synthétique Sivakumar (faux départ avril, `19,99` vs `20,0 mm`, épisode sec `7 j` vs `8 j`, `32` vs `33 j`, `NaN`) + jeu gelé Abomey 1991-2020 | `2025-05-20`, `2025-05-01`, `None` ; Abomey 2020 : `2020-05-22`, `years_count=30`, `reliable=True` | **Exact (`0` jour d'écart)** | `0` jour | `test_season.py`, `test_uc2_phenology_oracles.py` |
| `OR-WE-04` | Série bissextile analytique `2024` (calcul manuel Walter-Anyadike cumulatif progressif : `Jan=20, Feb=20, Mar=20, Apr=100, May=200, Jun=140` et `S2=200`) + `S2` sèche `5 mm` | `onset_1=2024-03-09`, `onset_2=2024-09-09` ; `S2` sèche -> `None` | **Exact (`0` jour d'écart)** | `0` jour | `test_season.py::test_walter_anyadike_progressive_cumulative_bimodal_transitional_and_dry_s2` |
| `OR-WE-05` | Série synthétique à rebours (`19,99` vs `20,0 mm`, bimodal `S1`/`S2`, `onset` tardif -> `None`) + Abomey 2020 | `2025-10-15` / `2025-10-10`, Abomey 2020 : `2020-10-10` (`141 j`, `908,2 mm`) | **Exact (`0` jour d'écart)** | `0` jour | `test_season.py`, `test_uc2_phenology_oracles.py`, `test_season_growth_properties.py` |
| `OR-WE-06` | Oracle gelé `tests/reference/oracles/uc2/gdd_maize_2020_oracle.json` sur `climate_daily_abomey_1991_2020.csv` (`2020-05-01..2020-08-28`, 120 j) | Sans plafond : `2004.35 degC.j` ; avec `t_upper=30.0` : `1906.30 degC.j` | **`2004.350000`** et **`1906.300000`** (écart `0.0`) | `<= 1e-6 degC.j` | `test_uc2_phenology_oracles.py`, `test_growth.py` |
