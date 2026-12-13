# Revue des exigences - KadiPy 2.0.0 (P0.7)

> **Branche :** `refactor/v2.0.0`  
> **Date :** 2026-12-13  
> **Documents examinés (empreintes SHA-256) :**
> - `docs/specifications/REACTORISATION.md` (`49125a4f261d2764708d2ee10078020bb7b6dea531fa17850596b51a346e7ce5`, brouillon)
> - `docs/specifications/EXIGENCE.md` (`87d0d13b9f873a540c61db8233c4b45c16f95b6012ef9e4c18e3c2c95eae837b`, brouillon)
> - `docs/specifications/USE-CASE.md` (`77d55f20ca59841b051f00efa7bdb483e0ed9fbebabc5720c5d8fe37588b0eb3`, brouillon)

---

## 1. Synthèse quantitative du catalogue (`EXIGENCE.md`)

| Famille | Nombre réel dans `EXIGENCE.md` | Nombre annoncé en section 11 | Écart | Doublons |
|---|---:|---:|---:|---:|
| `CC-*` | 15 | 15 | 0 | 0 |
| `FR-IO-*` | 29 | 27 | +2 | 0 |
| `FR-DA-*` | 30 | 26 | +4 | 0 |
| `FR-WE-*` | 50 | 47 | +3 | 0 |
| `FR-MA-*` | 45 | 36 | +9 | 0 |
| `FR-X-*` | 7 | 7 | 0 | 0 |
| **Total** | **176** | **158** | **+18** | **0** |

- **Identifiants cités dans `USE-CASE.md` mais absents de `EXIGENCE.md` :** 0.
- **Identifiants définis dans `EXIGENCE.md` mais cités par aucun UC (UC-1 à UC-10) :** **40** (dont les sous-modules entiers `io.json`, `io.netcdf`, `market.fx`, `market.forecast`, ainsi que `CC-04`, `CC-12`, `FR-WE-63` à `FR-WE-65`, `FR-WE-67`).

---

## 2. Registre des constats sur les exigences

### SPEC-001
- **Document / section :** `EXIGENCE.md` (section 1) et `REACTORISATION.md` (sections 4 et 5.1)
- **Élément concerné :** Périmètre des cas d'utilisation (`UC1 à UC5` vs `UC-1 à UC-10`)
- **Catégorie :** contradiction
- **Priorité :** P1
- **Constat :** `EXIGENCE.md` définit les cas d'utilisation comme « UC1 à UC5 » et `REACTORISATION.md` limite les tests système à UC1-UC5, alors que `USE-CASE.md` décrit 10 cas d'utilisation (`UC-1` à `UC-10`) et `REACTORISATION.md` ligne 196 mentionne `tests/system/ : scénarios complets UC-1 à UC-10`.
- **Impact :** Ambiguïté sur le périmètre des tests système bloquants pour la release v2.0.0.
- **Proposition :** Harmoniser les trois documents sur `UC-1 à UC-10` (ou définir explicitement UC-1 à UC-5 comme noyau P0 et UC-6 à UC-10 comme périmètre complet v2.0.0).
- **Responsable de validation :** Mainteneur
- **Statut :** `confirmed` (résolu le 2026-12-13)
- **Décision / preuve :** Corrigé dans `docs/specifications/REACTORISATION.md` et `EXIGENCE.md` (UC-1 à UC-10 en cible finale, UC-1 à UC-5 en noyau Phase 0).

### SPEC-002
- **Document / section :** `REACTORISATION.md` (en-tête, section 3.1, section 8.2) vs `.agents/rules/rule.md` (sections 7 et 10)
- **Élément concerné :** Langue des docstrings, commentaires et documentation technique (`CC-11`)
- **Catégorie :** contradiction
- **Priorité :** P0
- **Constat :** `REACTORISATION.md` impose l'anglais uniquement pour le code, les docstrings, les commentaires et la documentation technique. À l'inverse, `.agents/rules/rule.md` impose des docstrings et une documentation en français.
- **Impact :** Contradiction bloquante dès la Phase 1 (règles `ruff`/`interrogate`, revue de PR et rédaction du code).
- **Proposition :** Créer la décision d'architecture `D8` pour trancher explicitement la langue des docstrings et de la documentation en v2.0.0 et aligner `rule.md` ou `REACTORISATION.md`.
- **Responsable de validation :** Mainteneur
- **Statut :** `confirmed` (résolu le 2026-12-13)
- **Décision / preuve :** [ADR-0006](../../adr/ADR-0006-english-code-and-technical-docs.md) (`D8` acceptée, `.agents/rules/rule.md` mis à jour).

### SPEC-003
- **Document / section :** `REACTORISATION.md` (section 3.10) vs `EXIGENCE.md` (`FR-MA-35`)
- **Élément concerné :** `fuel_price` et « prix de carburant de repli »
- **Catégorie :** contradiction
- **Priorité :** P1
- **Constat :** `REACTORISATION.md` section 3.10 liste « prix de carburant de repli » parmi les constantes par défaut de `kadi.market.defaults`, alors que `EXIGENCE.md` `FR-MA-35` impose : « `fuel_price` doit lever `ConfigurationError` si aucune source n'est fournie. Il ne doit pas utiliser de valeur par défaut. »
- **Impact :** Risque d'introduire un repli silencieux contraire à `CC-01` et `FR-MA-35`.
- **Proposition :** Retirer « prix de carburant de repli » de `REACTORISATION.md` section 3.10 et conserver la règle stricte `FR-MA-35`.
- **Responsable de validation :** Mainteneur
- **Statut :** `confirmed` (résolu le 2026-12-13)
- **Décision / preuve :** Mention « prix de carburant de repli » retirée de `docs/specifications/REACTORISATION.md` section 3.10.

### SPEC-004
- **Document / section :** `EXIGENCE.md` (section 5.7, `FR-WE-62`)
- **Élément concerné :** `drought_severity` (classes SPI)
- **Catégorie :** hypothèse non sourcée
- **Priorité :** P1
- **Constat :** `FR-WE-62` classe `SPI > 1,0` en `none` et `SPI` dans `[-1,0 ; 1,0]` en `mild`. Selon la classification standard de McKee et al. (1993) citée dans `FR-WE-60`, l'intervalle `[-1,0 ; +1,0]` correspond à « proche de la normale » (`near normal`), et `mild drought` couvre `[-1,0 ; 0[` ou `[-1,0 ; -0,5[`. De plus, la borne `-1,0` appartient à deux classes (`mild` et `moderate`).
- **Impact :** Une année normale (`SPI = +0,5`) serait étiquetée « sécheresse légère (`mild`) », induisant en erreur les conseillers et les décisions de portefeuille (`FR-MA-46`).
- **Proposition :** Faire valider les classes exactes et les bornes semi-ouvertes par un expert climat/agronomie (alignement McKee et al. 1993).
- **Responsable de validation :** Expert climat / agronomie
- **Statut :** `confirmed` (corrigé le 2026-12-13, confirmation expert conservée en `DE-2`)
- **Décision / preuve :** `FR-WE-62` alignée sur McKee et al. (1993) avec bornes semi-ouvertes sans chevauchement.

### SPEC-005
- **Document / section :** `EXIGENCE.md` (`FR-MA-39`, `FR-MA-62`) et `USE-CASE.md` (`UC-5`)
- **Élément concerné :** Contrat du `Protocol RainForecast`
- **Catégorie :** omission
- **Priorité :** P0
- **Constat :** `FR-MA-39` et `FR-MA-62` exigent un objet conforme au `Protocol RainForecast`, mais aucun document ne spécifie le nom exact de la méthode, sa signature, l'horizon (J+1 ou J+7), le type de retour (flottant dans `[0, 1]` ou objet typé) ni le comportement en cas de prévision manquante.
- **Impact :** Empêche de figer le contrat d'interface entre `kadi.weather` et `kadi.market` avant la Phase 4/5.
- **Proposition :** Définir explicitement le `Protocol RainForecast` (ex. `rain_probability(days: int = 1) -> RainProbabilityResult` avec valeur dans `[0.0, 1.0]`) dans la spécification d'interface.
- **Responsable de validation :** Mainteneur
- **Statut :** `confirmed` (résolu le 2026-12-13)
- **Décision / preuve :** Contrat `RainForecast` (`rain_probability(days: int = 1) -> RainProbabilityResult`, `tomorrow: float` dans `[0.0, 1.0]`) spécifié dans `EXIGENCE.md` (`FR-MA-39`, `FR-MA-62`) et `USE-CASE.md` (`UC-5`).

### SPEC-006
- **Document / section :** `EXIGENCE.md` (`CC-01`, `CC-02`, `FR-DA-30`, `FR-MA-07`)
- **Élément concerné :** Exigences non atomiques
- **Catégorie :** ambiguïté
- **Priorité :** P2
- **Constat :** Plusieurs exigences regroupent deux comportements distincts : `CC-01` (règle générale + exception `ping`), `CC-02` (`DataError` individuel + rapport partiel agrégé), `FR-DA-30` (conversion `snake_case` + détection de collisions), `FR-MA-07` (unité absente + devise sans taux).
- **Impact :** Complique le lien un-à-un avec les marqueurs `@pytest.mark.requirement`.
- **Proposition :** Scinder ces exigences en exigences atomiques lors de la révision candidate de `EXIGENCE.md`.
- **Responsable de validation :** Mainteneur
- **Statut :** `change_proposed`
- **Décision / preuve :** À appliquer à l'étape 11

### SPEC-007
- **Document / section :** `EXIGENCE.md` (section 11) et `traceability-matrix.csv`
- **Élément concerné :** Comptage erroné (158 vs 176) et 40 exigences sans UC
- **Catégorie :** traçabilité
- **Priorité :** P1
- **Constat :** Le tableau récapitulatif en section 11 annonce 158 exigences alors que 176 sont réellement définies. Par ailleurs, 40 exigences (notamment `io.json`, `io.netcdf`, `market.fx`, `market.forecast`, `CC-04`, `CC-12`) ne sont rattachées à aucun UC dans `USE-CASE.md`.
- **Impact :** Risque d'oublier des tests système/intégration pour ces sous-modules lors des portes de phase.
- **Proposition :** Corriger les totaux de la section 11 et préciser dans la matrice que les 40 exigences hors UC sont couvertes par des tests unitaires/intégration dédiés (ou les rattacher aux UC pertinents, par exemple `FR-MA-50..53` à UC-4).
- **Responsable de validation :** Mainteneur
- **Statut :** `confirmed` (résolu le 2026-12-13)
- **Décision / preuve :** Comptage section 11 corrigé (176 exigences), règle de couverture unitaire/intégration ajoutée en section 9 et `traceability-matrix.csv` régénérée.

### SPEC-008
- **Document / section :** `REACTORISATION.md` (section 6) vs baseline P0.4 (`docs/audit/performance/report-v1.2.2.md`)
- **Élément concerné :** Budgets de performance et de mémoire
- **Catégorie :** ambiguïté
- **Priorité :** P2
- **Constat :** Le budget mémoire « Pic de mémoire du pipeline sur 100 000 lignes < 300 Mo » ne précise pas le nombre de colonnes. En P0.4, v1.2.2 atteint déjà `309,72 MiB` sur 12 435 lignes x 172 colonnes (et les imports seuls consomment ~178-182 MiB). À l'inverse, les budgets temps de bilan hydrique 10 ans (`< 0,5 s`, v1.2.2 = `5,97 ms`) et saison 30 ans (`< 0,2 s`, v1.2.2 = `13,20 ms`) sont très larges.
- **Impact :** Seuils non calibrés pour détecter une régression réelle en CI.
- **Proposition :** Recalibrer les budgets de la section 6 à partir des mesures réelles de `report-v1.2.2.md` en précisant le schéma de colonnes.
- **Responsable de validation :** Mainteneur
- **Statut :** `clarification_required`
- **Décision / preuve :** `docs/audit/performance/report-v1.2.2.md`

### SPEC-009
- **Document / section :** `REACTORISATION.md` (sections 5.3, 10, 11 et nom du fichier)
- **Élément concerné :** Incohérences éditoriales et format de marqueurs
- **Catégorie :** amélioration éditoriale
- **Priorité :** P3
- **Constat :** (1) Deux sections portent le numéro `## 10.` (ligne 600 et ligne 698 après `## 11.`) ; (2) le marqueur d'exemple ligne 413 est `FR-012` au lieu de `FR-IO-12` ; (3) le nom du fichier est `REACTORISATION.md` (coquille pour `REFACTORISATION.md`) ; (4) l'indentation de `forecast/` en section 3.2.0 place `__init__.py` au même niveau que `forecast/`.
- **Impact :** Lisibilité et cohérence documentaire.
- **Proposition :** Corriger la numérotation, le format de marqueur et l'arborescence lors de la mise à jour candidate.
- **Responsable de validation :** Mainteneur
- **Statut :** `change_proposed`
- **Décision / preuve :** Constaté à la lecture

