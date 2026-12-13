# Revue des cas d'utilisation UC-1 à UC-10 - KadiPy 2.0.0 (P0.7)

> **Document examiné :** `docs/specifications/USE-CASE.md` (`77d55f20ca59841b051f00efa7bdb483e0ed9fbebabc5720c5d8fe37588b0eb3`, brouillon)  
> **Date :** 2026-12-13

---

## 1. Synthèse par cas d'utilisation

| UC | Titre | Exigences citées (réel) | Nombre annoncé (section 4) | Évaluation globale |
|---|---|---:|---:|---|
| `UC-1` | Préparer une enquête de prix | 29 | 26 | Cohérent ; préciser le statut d'un export effectué malgré `ok=False` (A3) |
| `UC-2` | Caractériser la saison d'une localité | 35 | 33 | Cohérent ; aligner `FR-WE-62` (classes SPI) et préciser comportement si historique < 30 ans |
| `UC-3` | Établir le bilan hydrique d'une parcelle | 14 | 12 | Cohérent ; préciser l'origine et les unités des paramètres sol/culture |
| `UC-4` | Prendre une décision de commercialisation | 29 | 25 | Cohérent ; rattacher explicitement `FR-MA-50` à `FR-MA-53` (prévision requise par stockage) |
| `UC-5` | Estimer un coût de transport tenant compte de la météo | 15 | 13 | Contrat `RainForecast` à spécifier (`SPEC-005`) ; cohérence `FR-MA-35` (carburant absent -> erreur) |
| `UC-6` | Produire une fiche de localité | 17 | 16 | Bien structuré ; vérifier `QU-1` (format imprimable) et nom exact de la fonction de fiche |
| `UC-7` | Exécuter un pipeline reproductible avec cache | 16 | 18 | Cohérent ; préciser le format du rapport en cas d'étape `on_error="continue"` |
| `UC-8` | Travailler en mode simulation pour une démonstration | 9 | 8 | Cohérent ; clarifier `QU-4` (public autorisé et exposition API) |
| `UC-9` | Vérifier une installation et la conformité des résultats | 10 (+ « toutes ») | Toutes | Clarifier que UC-9 valide la release sans remplacer les tests dédiés par exigence |
| `UC-10` | Analyser la qualité d'un fichier avant utilisation | 11 | 10 | Cohérent ; préciser le seuil/interprétation du score de qualité et l'exigence `FR-IO-51` sur gros CSV |

---

## 2. Constats détaillés sur les cas d'utilisation

### SPEC-010
- **Document / section :** `USE-CASE.md` (UC-1, scénario alternatif A3)
- **Élément concerné :** Export autorisé lorsque `validate` retourne `ok=False`
- **Catégorie :** ambiguïté
- **Priorité :** P2
- **Constat :** A3 indique que le système ne bloque pas l'écriture quand `ok=False` et laisse le chargé de données décider. Il n'est pas précisé si le fichier exporté ou le rapport doit porter un marqueur explicite indiquant que la validation a échoué.
- **Impact :** Un fichier non valide peut être consommé en aval (UC-4 ou agronome) sans trace de son échec de validation.
- **Proposition :** Exiger que le rapport d'export consigne explicitement `validation_passed=False` (ou un champ de métadonnées dans le rapport) lorsque l'utilisateur exporte malgré l'échec.
- **Responsable de validation :** Mainteneur
- **Statut :** `clarification_required`
- **Décision / preuve :** À préciser dans UC-1

### SPEC-011
- **Document / section :** `USE-CASE.md` (UC-4, étapes 2 et 4)
- **Élément concerné :** Couverture de `market.forecast` (`FR-MA-50` à `FR-MA-53`) et fréquence des prix
- **Catégorie :** traçabilité
- **Priorité :** P1
- **Constat :** L'étape 4 (`m.storage`) et l'alternative A3 dépendent explicitement de la prévision de prix et de son minimum d'observations, mais UC-4 ne cite aucune des exigences `FR-MA-50` à `FR-MA-53`. De plus, la source réelle HAPI/WFP au Bénin est souvent mensuelle (constaté en P0.3/P0.4), alors que l'étape 2 demande `days=90` ; il faut préciser combien d'observations réelles suffisent ou si un historique mensuel sur 90 jours (< 20 points) déclenche systématiquement `DataError` (`FR-MA-51`).
- **Impact :** En production, `m.storage` risque d'échouer systématiquement avec `DataError` si `days=90` sur des données mensuelles ne fournit que 3 points.
- **Proposition :** Rattacher `FR-MA-50..53` à UC-4 et préciser la fenêtre d'historique requise pour `storage` (ex. 24 à 36 mois pour des séries mensuelles, ou distinction fréquence journalière/mensuelle).
- **Responsable de validation :** Mainteneur et responsable de coopérative (`QU-2`)
- **Statut :** `confirmed` (résolu le 2026-12-13)
- **Décision / preuve :** `FR-MA-50` à `FR-MA-53` rattachées à `UC-4` et fenêtre d'historique journalier/mensuel clarifiée dans `docs/specifications/USE-CASE.md`.

### SPEC-012
- **Document / section :** `USE-CASE.md` (UC-5, cas d'erreur `UC-E5-b` et préconditions)
- **Élément concerné :** Carburant absent non listé dans les cas d'erreur de UC-5 et lien `FR-MA-08`
- **Catégorie :** omission
- **Priorité :** P1
- **Constat :** Les préconditions de UC-5 indiquent « Carburant configuré », mais aucun cas d'erreur `UC-E5-*` ne couvre `FR-MA-35` (carburant non configuré -> `ConfigurationError`). De plus, `UC-E5-b` cite « Culture absente de la table des contenants (`FR-MA-08`) », alors que `m.logistics.cost` dépend de la table des pertes de qualité (`FR-MA-36`, `DE-5`) plutôt que de la table des contenants de prix.
- **Impact :** Confusion entre table des contenants (`prices`) et table des pertes de qualité (`logistics`), et omission d'un chemin d'erreur critique.
- **Proposition :** Ajouter `UC-E5-e` (carburant non configuré -> `ConfigurationError`, `FR-MA-35`) et aligner `UC-E5-b` sur la table des pertes de qualité par culture.
- **Responsable de validation :** Mainteneur
- **Statut :** `confirmed` (résolu le 2026-12-13)
- **Décision / preuve :** `UC-E5-e` (`FR-MA-35`) ajouté et `UC-E5-b` corrigé vers `FR-MA-36` dans `docs/specifications/USE-CASE.md`.

### SPEC-013
- **Document / section :** `USE-CASE.md` (UC-6, étape 2 et cas d'erreur `UC-E6-c`)
- **Élément concerné :** Nom de fonction non figé et exception double dans `UC-E6-c`
- **Catégorie :** ambiguïté
- **Priorité :** P2
- **Constat :** L'étape 2 mentionne « la fonction de fiche de localité (exposée par la façade ou par `kadi.weather.report`) » sans trancher son nom ni son emplacement, alors que `kadi.weather.report` n'apparaît pas dans l'arborescence `REACTORISATION.md` section 3.2.0. Par ailleurs, `UC-E6-c` indique « `SourceUnavailableError` ou `ValidationError` selon la cause » sans trancher l'exception attendue pour un dossier inexistant.
- **Impact :** API publique indéterminée pour UC-6 et test d'erreur ambigu.
- **Proposition :** Figer le nom de la méthode/module (ex. `Weather.report()` ou `kadi.weather.report`) et fixer une seule exception pour dossier inexistant (`SourceUnavailableError`).
- **Responsable de validation :** Mainteneur
- **Statut :** `clarification_required`
- **Décision / preuve :** Cohérence `REACTORISATION.md` section 3.2.0

### SPEC-014
- **Document / section :** `USE-CASE.md` (section 4, matrice de couverture)
- **Élément concerné :** Comptages d'exigences par UC
- **Catégorie :** traçabilité
- **Priorité :** P3
- **Constat :** Les comptages de la section 4 diffèrent des listes réelles d'exigences citées dans chaque fiche UC (par exemple UC-1 : 26 annoncées vs 29 citées ; UC-4 : 25 vs 29 ; UC-7 : 18 vs 16).
- **Impact :** Incohérence documentaire.
- **Proposition :** Régénérer automatiquement le tableau de couverture à partir de `traceability-matrix.csv`.
- **Responsable de validation :** Mainteneur
- **Statut :** `change_proposed`
- **Décision / preuve :** Voir `traceability-matrix.csv`

