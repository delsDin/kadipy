# KadiPy 2.0 — Cas d'utilisation

| Champ | Valeur |
|---|---|
| Statut | APPROUVÉ |
| Périmètre | Cas d'utilisation de `kadi` v2.0.0, dérivés des exigences fonctionnelles (FR-, CC-) |
| Référence | Plan de refactorisation (section 4) et exigences fonctionnelles |
| Langue | Ce document est en français pour les équipes de pilotage. Les noms d'API, d'identifiants et de tests restent en anglais. |
| Convention d'identifiants | `UC-<numéro>` pour les cas d'utilisation principaux, `UC-<numéro>.<alternative>` pour les variantes, `UC-E-<numéro>` pour les cas d'erreur |

### Conventions de rédaction

- Chaque cas d'utilisation précise l'**acteur**, les **préconditions**, le **déclencheur**, le **scénario principal**, les **scénarios alternatifs** et les **cas d'erreur**, ainsi que les **exigences couvertes** (colonne de traçabilité).
- Les scénarios sont décrits par des actions observables, testables une à une.
- Les messages d'erreur cités sont les types d'exception définis en section 3.7 du plan.
- Un cas d'utilisation n'est considéré couvert que si chaque exigence qu'il cite est vérifiée par au moins un test de système.

---

## 1. Acteurs

| Acteur | Description | Compétence technique |
|---|---|---|
| Agronome | Analyse des saisons, des bilans hydriques et des enquêtes de terrain | Intermédiaire en Python ou en tableur |
| Chargé de données | Prépare, nettoie et contrôle les jeux de données d'enquête | Intermédiaire |
| Conseiller de terrain | Consulte les indicateurs de saison et de risque pour une localité | Faible, utilise surtout des notebooks ou des scripts fournis |
| Responsable de coopérative | Prend des décisions de commercialisation (vente, stockage, transport) | Faible |
| Planificateur logistique | Estime les coûts de transport entre marchés | Intermédiaire |
| Développeur intégrateur | Intègre `kadi` dans un outil ou un service | Avancée |
| Mainteneur | Vérifie les résultats, publie les versions, gère les sources de données | Avancée |

---

## 2. Vue d'ensemble

| ID | Titre | Acteur principal | Modules |
|---|---|---|---|
| UC-1 | Préparer une enquête de prix | Chargé de données | `io`, `processing` |
| UC-2 | Caractériser la saison d'une localité | Agronome, conseiller | `weather` |
| UC-3 | Établir le bilan hydrique d'une parcelle | Agronome | `weather` |
| UC-4 | Prendre une décision de commercialisation | Responsable de coopérative | `market`, `weather` |
| UC-5 | Estimer un coût de transport tenant compte de la météo | Planificateur logistique | `market`, `weather` |
| UC-6 | Produire une fiche de localité | Conseiller de terrain | `weather`, `io` |
| UC-7 | Exécuter un pipeline reproductible avec cache | Développeur intégrateur | `processing`, `io` |
| UC-8 | Travailler en mode simulation pour une démonstration | Développeur intégrateur, formateur | `weather`, `market` |
| UC-9 | Vérifier une installation et la conformité des résultats | Mainteneur | Tous |
| UC-10 | Analyser la qualité d'un fichier avant utilisation | Chargé de données | `io`, `processing` |

---

## 3. Cas d'utilisation détaillés

### UC-1 — Préparer une enquête de prix

| Champ | Contenu |
|---|---|
| Acteur principal | Chargé de données |
| Acteurs secondaires | Agronome (consommateur du fichier produit) |
| Préconditions | Un fichier CSV ou Excel d'enquête existe, contenant au minimum les colonnes `crop`, `market`, `date` et un prix dans une unité connue. |
| Déclencheur | Réception d'un nouveau fichier d'enquête à intégrer. |
| Exigences couvertes | FR-IO-01 à FR-IO-03, FR-IO-10, FR-IO-12, FR-IO-13, FR-IO-15, FR-DA-01, FR-DA-03, FR-DA-05, FR-DA-08, FR-DA-09, FR-DA-11, FR-DA-20, FR-DA-21, FR-DA-30, FR-DA-31, FR-DA-34, FR-DA-35, FR-DA-26, FR-X-03, CC-03, CC-11, CC-13, CC-14 |

**Scénario principal**
1. Le chargé de données appelle `io.read_csv` (ou `io.read_excel`) sur le fichier. Le système détecte l'encodage et le séparateur.
2. Le système retourne le `DataFrame` brut.
3. Le chargé de données appelle `processing.clean` avec suppression des doublons, imputation par la médiane et détection des valeurs aberrantes (`iqr`).
4. Le système retourne les données nettoyées et un rapport comptant les opérations.
5. Le chargé de données appelle `processing.normalize` : noms de colonnes en `snake_case`, conversion des unités de masse en kilogramme, codes FAO des cultures, normalisation des marchés.
6. Le chargé de données appelle `processing.validate` : schéma, plages de valeurs, unicité de la clé `(market, crop, date)`.
7. Le système retourne `(ok, rapport)`.
8. Le chargé de données écrit le fichier propre avec `io.write`.

**Scénarios alternatifs**
- **A1 — Fichier Excel multi-feuilles** : à l'étape 1, le chargé de données choisit la feuille par nom ; la ligne d'en-tête est détectée pour cette feuille seule (FR-IO-13).
- **A2 — Cellules fusionnées** : à l'étape 1, les cellules fusionnées sont reportées sur les lignes vides suivantes (FR-IO-14).
- **A3 — Contrôle en échec** : à l'étape 6, `ok` vaut `False`. Le système ne bloque pas l'écriture ; le chargé de données décide, à partir du rapport, de corriger la source ou d'exporter quand même.
- **A4 — Pipeline déclaratif** : les étapes des points 3 à 6 sont décrites dans un `Pipeline` et exécutées en une fois (UC-7).

**Cas d'erreur**
- **UC-E1-a — Fichier absent** : `SourceUnavailableError` avec le chemin dans le message (FR-IO-05).
- **UC-E1-b — Encodage inconnu** : `ValidationError` nommant l'argument `encoding` (FR-IO-06).
- **UC-E1-c — Colonne obligatoire absente** : `ValidationError` au contrôle de schéma, avec le nom de la colonne.
- **UC-E1-d — Unité inconnue** : `ValidationError` listant les unités acceptées (FR-DA-32).
- **UC-E1-e — Culture inconnue** : `ValidationError` sans conversion silencieuse (FR-DA-34).

---

### UC-2 — Caractériser la saison d'une localité

| Champ | Contenu |
|---|---|
| Acteur principal | Agronome |
| Acteurs secondaires | Conseiller de terrain |
| Préconditions | Coordonnées dans la zone d'étude (polygone national ADM0 du Bénin WGS84, `CR-0001` / `DC-WE-01`). Fournisseurs météo joignables, ou données en cache présentes. Au moins 30 ans de données pour une climatologie fiable (sinon signalé). |
| Déclencheur | Demande d'une caractérisation saisonnière pour un site. |
| Exigences couvertes | FR-WE-01 à FR-WE-03, FR-WE-10, FR-WE-12, FR-WE-14, FR-WE-20 à FR-WE-24, FR-WE-30 à FR-WE-36, FR-WE-40 à FR-WE-42, FR-WE-60 à FR-WE-62, FR-WE-70 à FR-WE-74, CC-01, CC-02, CC-05, CC-06 |

**Scénario principal**
1. L'agronome crée `Weather(lat, lon, name)`. Le système valide la localité (polygone national ADM0 du Bénin, FR-WE-02, `DC-WE-01`) et détermine la zone agro-climatique (`south`, `centre`, `north`) et le régime (`bimodal`, `transitional`, `unimodal`) (FR-WE-03, `DC-WE-02`).
2. L'agronome appelle `w.onset()`. Le système applique Sivakumar (régime `unimodal`) ou Walter-Anyadike (régimes `bimodal` et `transitional`, `onset_2=None` autorisé) et retourne la date, l'algorithme et la zone (FR-WE-30, FR-WE-31, `DC-WE-02`).
3. L'agronome appelle `w.cessation()`. Le système retourne la date de fin de saison.
4. L'agronome appelle `w.growing_degree_days("maize", start=<date de semis>)`. Le système retourne les degrés-jours accumulés, le pourcentage du cycle et le stade.
5. L'agronome appelle `w.drought(method="spi", window_months=3)`. Le système calcule le SPI stratifié par mois calendaire selon OMM `WMO-No. 1090` (en excluant les mois incomplets contenant des `NaN`) et retourne la valeur du SPI ainsi que sa classe de sévérité parmi les 7 catégories McKee (`extremely_wet` à `extremely_dry`, `CR-0005` / `DC-WE-03`).
6. Le système retourne les résultats dans des objets nommés (FR-WE-74).

**Scénarios alternatifs**
- **A1 - Régime bimodal ou transitionnel** : `onset` retourne les dates de saison 1 et saison 2 (`onset_2=None` autorisé) et l'algorithme `walter_anyadike` (`CR-0002` / `DC-WE-02`).
- **A2 — Série sans déclencheur** : `onset` retourne `None` pour la saison concernée, sans date hors fenêtre (FR-WE-32).
- **A3 - Mode simulation isolé (`CR-0006` / `DC-WE-04`)** : `kadi.weather.simulation.simulated_weather(lat, lon, name, seed=...)` produit une instance `Weather` hors réseau et hors cache persistant alimentée par une série synthétique déterministe (le constructeur de production `Weather(...)` n'expose aucun paramètre `simulated`) ; chaque résultat porte `simulated=True` et la provenance `kadi-synthetic-weather` (`FR-WE-73`, `CC-05`). Voir UC-8.
- **A4 — Historique réutilisé** : les appels 2 à 5 réutilisent l'historique déjà chargé pour la session (FR-WE-72).

**Cas d'erreur**
- **UC-E2-a - Coordonnées hors zone** : `ValidationError` indiquant la contrainte territoriale du polygone national ADM0 du Bénin WGS84 (`FR-WE-02`, `CR-0001` / `DC-WE-01`).
- **UC-E2-b — Fournisseur indisponible** : `SourceUnavailableError` ; aucune saison simulée n'est produite (CC-01).
- **UC-E2-c - Historique insuffisant pour le SPI (`CR-0005` / `DC-WE-03`)** : moins de 30 occurrences complètes du mois calendaire cible, moins de 10 cumuls positifs ou ajustement gamma dégénéré -> `DataError` avec les compteurs `CC-02` (`FR-WE-61`, `CC-02`).
- **UC-E2-d — Culture inconnue pour les degrés-jours** : `ValidationError` listant les cultures acceptées (FR-WE-43).
- **UC-E2-e — Données de température absentes** : `DataError` distinct d'un résultat nul (FR-WE-44).

---

### UC-3 — Établir le bilan hydrique d'une parcelle

| Champ | Contenu |
|---|---|
| Acteur principal | Agronome |
| Acteurs secondaires | Aucun |
| Préconditions | UC-2 exécuté ou données d'historique disponibles pour la localité. Classe de sol et culture connues. |
| Déclencheur | Besoin d'un suivi de la réserve en eau pour une parcelle. |
| Exigences couvertes | FR-WE-50, FR-WE-51, FR-WE-52, FR-WE-53, FR-WE-54, FR-WE-55, FR-WE-56, FR-WE-57, FR-WE-58, FR-X-02, CC-01, CC-02, CC-06 |

**Scénario principal**
1. L'agronome appelle `w.water_balance(crop="maize", soil="loamy")`.
2. Le système calcule, pour chaque jour, l'évapotranspiration de référence (Hargreaves-Samani ou Penman-Monteith si l'altitude, l'humidité, le vent et le rayonnement sont fournis), le ruissellement SCS-CN, la pluie efficace, l'évapotranspiration potentielle de la culture (`ETc`), la réserve facilement utilisable (`RAW`), le coefficient de stress (`Ks`), l'évapotranspiration réelle (`ETa`), la demande non satisfaite (`unmet_etc`), la percolation profonde (`DP`), le déficit, la réserve utile et l'indice de stress (`1 - Ks`) selon FAO-56 Chapitre 8 (`CR-0004` / `DC-WE-06`).
3. Le système retourne la table journalière et les statistiques de synthèse (incluant `total_eta_mm`, `total_unmet_etc_mm` et `total_deep_percolation_mm`).
4. Le système garantit, pour chaque jour, les invariants `réserve + déficit = réserve utile maximale`, la conservation massique `reserve_t - reserve_prev = precip_eff - ETa - DP` et la partition `ETc = ETa + unmet_etc` (`CR-0004` / `DC-WE-06`).

**Scénarios alternatifs**
- **A1 - Penman-Monteith** : l'agronome fournit altitude, humidité, vent et rayonnement ; le système utilise la formule FAO-56 au lieu de Hargreaves (FR-WE-51).
- **A2 - Rapport de stress** : l'agronome demande le nombre de jours de stress au-delà d'un seuil, pour chaque culture listée (FR-X-02).
- **A3 - Paramètres de sol explicites** : l'agronome fournit la réserve utile maximale et le nombre de courbe à la place de la classe de sol.
- **A4 - Fraction d'épuisement explicite (`CR-0004` / `DC-WE-06`)** : l'agronome fournit `depletion_fraction` dans `(0 ; 1)` pour remplacer la fraction `p` de base FAO-56 Table 22 de la culture (par exemple riz pluvial ou calibration locale).

**Cas d'erreur**
- **UC-E3-a — Classe de sol inconnue** : `ValidationError` listant les classes supportées (FR-WE-53).
- **UC-E3-b — Culture inconnue** : `ValidationError` (FR-WE-43).
- **UC-E3-c — Humidité hors de [0 ; 100] %** : `ValidationError` (FR-WE-52).
- **UC-E3-d - Données météorologiques absentes ou incomplètes (`CR-0004` / `DC-WE-06`)** : série vide, colonne requise absente, lacune calendaire ou observation manquante (`NaN`, notamment de précipitations, jamais assimilée à `0,0 mm`) -> `DataError` avec compteurs `CC-02` et identification des dates ISO concernées, sans mise à jour de l'état du réservoir hydrique (`FR-WE-58`, `CR-0003` / `DC-WE-05`).

---

### UC-4 — Prendre une décision de commercialisation

| Champ | Contenu |
|---|---|
| Acteur principal | Responsable de coopérative |
| Acteurs secondaires | Planificateur logistique, agronome |
| Préconditions | Historique de prix réel pour la culture et les marchés concernés (clé `HAPI_APP_IDENTIFIER` configurée). Route calculable entre les deux marchés. Carburant configuré (variable, fichier ou argument). |
| Déclencheur | Décision à prendre sur la vente d'un stock : transfert, stockage ou vente immédiate. |
| Exigences couvertes | FR-MA-01 à FR-MA-04, FR-MA-13, FR-MA-30, FR-MA-31, FR-MA-34 à FR-MA-36, FR-MA-40 à FR-MA-45, FR-MA-47, FR-MA-48, FR-MA-50 à FR-MA-53, FR-MA-60, FR-MA-61, FR-MA-63, FR-MA-64, FR-X-04, CC-01, CC-05, CC-06, CC-07 |

**Scénario principal**
1. Le responsable crée `Market(lat, lon, location, weather=w)`. Le système valide la localité sans appel réseau (FR-MA-60).
2. Le responsable appelle `m.prices("maize", days=90)` (pour un suivi journalier récent) ou sur une fenêtre étendue (ex. 730 jours / 24 mois pour une source mensuelle telle que HAPI/WFP afin de disposer d'au moins 20 observations). Le système retourne l'historique et sa synthèse (médiane, minimum, maximum, proportion simulée).
3. Le responsable appelle `m.arbitrage("maize", origin="Parakou", destination="Cotonou", tonnes=10)`. Le système calcule le gain net et le recommande si le seuil est atteint (FR-MA-40, FR-MA-41).
4. Le responsable appelle `m.storage("maize", tonnes=5, months=3)`. Le système s'appuie sur la prévision expérimentale (`FR-MA-50` à `FR-MA-53`, exigeant au moins 20 observations réelles) pour comparer la vente immédiate à la vente différée (FR-MA-43, FR-MA-44).
5. Le responsable appelle `m.portfolio(land_ha=10, ...)` pour répartir la surface entre cultures (FR-MA-45, FR-MA-46).
6. Le système retourne, pour chaque décision, la recommandation, le gain, la confiance, `simulated` et `input_provenance`.

**Scénarios alternatifs**
- **A1 — Aucune recommandation** : le gain est sous le seuil ; le système retourne `NE PAS TRANSPORTER` avec le gain réel, sans forcer une valeur.
- **A2 — Coût de transport avec météo** : `weather` est fourni ; le facteur routier est ajusté à la pluie (voir UC-5).
- **A3 — Décision à partir d'une prévision** : si l'historique est trop court pour la prévision, le stockage lève `DataError` ; le responsable choisit une décision sans stockage.
- **A4 — Rendements mesurés** : le responsable fournit des rendements mesurés ; la confiance du portefeuille n'est plus plafonnée à 0,3 (FR-MA-48).

**Cas d'erreur**
- **UC-E4-a — Identifiant HAPI absent** : `ConfigurationError` avant tout appel (FR-MA-02). Aucune donnée simulée n'est produite par défaut.
- **UC-E4-b — API de prix indisponible** : `SourceUnavailableError` (FR-MA-04).
- **UC-E4-c — Routage indisponible** : `SourceUnavailableError`, sans distance par défaut (FR-MA-31).
- **UC-E4-d — Carburant non configuré** : `ConfigurationError` (FR-MA-35).
- **UC-E4-e — Aucun prix pour le portefeuille** : `ValidationError` (FR-MA-47).
- **UC-E4-f — Unité de prix inconnue** : `ValidationError` (FR-MA-07).

---

### UC-5 — Estimer un coût de transport tenant compte de la météo

| Champ | Contenu |
|---|---|
| Acteur principal | Planificateur logistique |
| Acteurs secondaires | Responsable de coopérative |
| Préconditions | Objet météo conforme au `Protocol` `RainForecast` (`rain_probability(days: int = 1) -> RainProbabilityResult`, champ `tomorrow: float` dans `[0.0, 1.0]`). Deux marchés connus de la table. Carburant configuré (argument, variable `KADI_FUEL_PRICE_XOF_L` ou fichier local). |
| Déclencheur | Planification d'un transport de produit périssable ou non. |
| Exigences couvertes | FR-MA-30, FR-MA-32 à FR-MA-39, FR-MA-62, FR-X-07, CC-05, CC-08, CC-09 |

**Scénario principal**
1. Le planificateur crée `Market(...)` avec l'objet météo.
2. Il appelle `m.logistics.cost("Parakou", "Cotonou", crop="tomato")`.
3. Le système calcule la distance (en cache si déjà résolue), le facteur routier ajusté à la probabilité de pluie, la perte de qualité propre à la culture.
4. Le système retourne le coût total et la décomposition : coût fixe d'information, coût kilométrique, perte de qualité, avec pour chaque composante sa source.
5. Le système vérifie que la somme des composantes égale le total.

**Scénarios alternatifs**
- **A1 — Sans objet météo** : le facteur routier vaut 1,0 et le résultat l'indique.
- **A2 — Facteurs fournis** : le planificateur fournit un facteur routier et une perte de qualité explicites ; ils remplacent les valeurs par défaut (FR-MA-37).
- **A3 — Distance déjà en cache** : aucun appel au service de routage (FR-MA-32).
- **A4 — Avertissement de cohérence** : si la localité de la fiche et le marché sont éloignés de plus du seuil configuré, un avertissement est émis (FR-X-07).

**Cas d'erreur**
- **UC-E5-a — Objet météo non conforme** : `ValidationError` à la construction de `Market` (FR-MA-62).
- **UC-E5-b — Culture absente de la table des pertes de qualité** : `ValidationError` listant les cultures supportées (FR-MA-36).
- **UC-E5-c — Géocodage ou routage en échec** : `SourceUnavailableError` sans distance par défaut (FR-MA-31).
- **UC-E5-d — Limite de débit atteinte** : temporisation automatique, sans erreur (FR-MA-33).
- **UC-E5-e — Carburant non configuré** : `ConfigurationError`, sans valeur de repli (FR-MA-35).

---

### UC-6 — Produire une fiche de localité

| Champ | Contenu |
|---|---|
| Acteur principal | Conseiller de terrain |
| Acteurs secondaires | Agronome |
| Préconditions | Localité valide. Fournisseurs joignables ou cache présent. |
| Déclencheur | Demande de synthèse pour une localité avant une campagne. |
| Exigences couvertes | FR-X-01, FR-X-05, FR-WE-10, FR-WE-11, FR-WE-30, FR-WE-34, FR-WE-40, FR-WE-60, FR-WE-66, FR-IO-08, FR-IO-15, CC-01, CC-05, CC-06, CC-14 |

**Scénario principal**
1. Le conseiller crée `Weather(lat, lon, name)`.
2. Il appelle la fonction de fiche de localité (exposée par la façade ou par `kadi.weather.report`).
3. Le système calcule le début et la fin de saison, les degrés-jours à la date courante pour les cultures demandées, le SPI à 3 mois, et la probabilité de pluie à 7 jours.
4. Le système retourne la fiche sous forme d'objet nommé.
5. Le conseiller exporte la fiche en CSV ou JSON avec `io.write`. Les champs `simulated` et `input_provenance` figurent dans le fichier.

**Scénarios alternatifs**
- **A1 — Export JSON** : les listes et sous-objets sont sérialisés sans perte.
- **A2 — Relance identique** : deux exécutions avec les mêmes entrées produisent un fichier identique, hors horodatage (CC-14, FR-X-06).

**Cas d'erreur**
- **UC-E6-a — Prévision partiellement indisponible** : le fournisseur de prévision échoue alors que l'historique est disponible. La fiche n'inclut pas la probabilité de pluie et le signale explicitement ; elle n'utilise pas de valeur de repli (CC-01).
- **UC-E6-b — Historique insuffisant** : les indicateurs qui en dépendent sont absents et leur cause est indiquée (CC-02).
- **UC-E6-c — Dossier d'export inexistant** : `SourceUnavailableError` ou `ValidationError` selon la cause, avec le chemin.

---

### UC-7 — Exécuter un pipeline reproductible avec cache

| Champ | Contenu |
|---|---|
| Acteur principal | Développeur intégrateur |
| Acteurs secondaires | Chargé de données |
| Préconditions | Une source de données (fichier ou URL HTTPS). Une configuration de pipeline. |
| Déclencheur | Intégration d'un traitement dans un outil ou un traitement planifié. |
| Exigences couvertes | FR-DA-40 à FR-DA-44, FR-IO-50, FR-IO-51, FR-IO-52, FR-IO-43, CC-08, CC-09, CC-10, CC-14, FR-X-06 |

**Scénario principal**
1. Le développeur déclare un `Pipeline` avec une source, puis une liste d'étapes issues de `clean`, `validate` et `normalize`.
2. Il exécute le pipeline. Le système lit la source et applique les étapes dans l'ordre déclaré.
3. Le système retourne les données et un rapport : lignes en entrée et en sortie, étapes exécutées, résultat de chaque contrôle, provenance.
4. Le développeur sérialise la configuration en dictionnaire et l'enregistre dans le dépôt.
5. Un second exécuteur reconstruit le pipeline à partir du dictionnaire et obtient un résultat identique.

**Scénarios alternatifs**
- **A1 — Cache** : une seconde exécution avec la même configuration et le même fichier ne relit pas la source. Si le fichier est modifié, le cache est invalidé (FR-DA-44).
- **A2 — Étape tolérante** : une étape déclarée `on_error="continue"` échoue ; son échec figure dans le rapport et le pipeline continue (FR-DA-43).
- **A3 — Source HTTPS** : la source est une URL ; le délai, les tentatives et l'en-tête d'authentification s'appliquent (FR-IO-40, FR-IO-43).
- **A4 — Exécution planifiée** : le pipeline est lancé par un ordonnanceur externe ; les journaux ne contiennent aucun secret (CC-15).

**Cas d'erreur**
- **UC-E7-a — Étape en échec** : le pipeline s'arrête et le rapport indique l'étape et la cause (FR-DA-43).
- **UC-E7-b — Extension de fichier inconnue** : `ValidationError` (FR-IO-50).
- **UC-E7-c — Source HTTP** : `ConfigurationError`, la requête n'est pas envoyée (CC-08).
- **UC-E7-d — API en échec après tentatives** : `SourceUnavailableError` après le nombre de tentatives borné (CC-10).

---

### UC-8 — Travailler en mode simulation pour une démonstration

| Champ | Contenu |
|---|---|
| Acteur principal | Formateur |
| Acteurs secondaires | Développeur intégrateur |
| Préconditions | Aucune connexion réseau requise. |
| Déclencheur | Atelier de formation, démonstration, test hors ligne. |
| Exigences couvertes | FR-WE-73, FR-MA-05, FR-MA-63, CC-05, CC-06, FR-X-06, FR-WE-74, FR-MA-64 |

**Scénario principal**
1. Le formateur crée `kadi.weather.simulation.simulated_weather(lat, lon, name, seed=...)` côté météo (point d'entrée isolé hors de `kadi.weather.__all__`, sans paramètre `simulated` sur le constructeur de production `Weather(...)`, `CR-0006` / `DC-WE-04`, `QU-4-B`) et `Market(lat, lon, location, simulated=True)` côté marché (Phase 5).
2. Il exécute les méthodes de prix, de saison et de décision (zéro appel réseau et zéro lecture/écriture sur le cache persistant côté météo).
3. Le système retourne des résultats déterministes : deux exécutions identiques avec la même graine entière `seed` donnent les mêmes valeurs bit à bit.
4. Chaque résultat et export porte `simulated=True` ainsi que la provenance `kadi-synthetic-weather` côté météo. La documentation rappelle explicitement que ces valeurs synthétiques servent uniquement à la formation et à la démonstration et ne doivent jamais fonder une décision réelle.

**Scénarios alternatifs**
- **A1 - Mélange réel et simulé** : une partie des entrées est réelle, l'autre simulée ; le résultat combiné porte `simulated=True` (`CC-05`).

**Cas d'erreur**
- **UC-E8-a - Simulation non demandée (`CR-0006` / `DC-WE-04`)** : avec le constructeur de production `Weather(...)` (ou sans `simulated=True` côté marché), un appel en échec lève `SourceUnavailableError` ; le mode simulation n'est jamais activé implicitement (`CC-01`).

---

### UC-9 — Vérifier une installation et la conformité des résultats

| Champ | Contenu |
|---|---|
| Acteur principal | Mainteneur |
| Acteurs secondaires | Développeur intégrateur |
| Préconditions | Wheel construit. Environnement propre. Jeux de référence versionnés. |
| Déclencheur | Préparation d'une release, ou installation chez un utilisateur. |
| Exigences couvertes | CC-07, CC-08, CC-11, CC-15, FR-IO-30, FR-WE-13, FR-DA-36, FR-WE-70, FR-MA-60, FR-X-06, toutes les exigences par marqueur de traçabilité |

**Scénario principal**
1. Le mainteneur installe le wheel dans un environnement propre.
2. Il importe `kadi` ; aucune lecture de fichier ni appel réseau n'est observé (CC-07).
3. Il exécute UC-1 à UC-7 sur les jeux de référence. Les sorties sont comparées aux sorties attendues.
4. Il contrôle que les noms publics sont en anglais (CC-11).
5. Il génère la matrice de traçabilité ; aucune exigence n'est orpheline.

**Scénarios alternatifs**
- **A1 — Extra absent** : sans l'extra requis (`geospatial` en Phase 3 conformément à `ADR-0009` ; renommage éventuel en `geo` reporté à la décision `D6`), l'import du paquet réussit et les fonctions concernées lèvent `ConfigurationError` avec le nom de l'extra (FR-IO-30, FR-WE-13).

**Cas d'erreur**
- **UC-E9-a — Écart de sortie** : la release est bloquée ; une demande de changement est nécessaire pour accepter l'écart (plan, section 10.4).
- **UC-E9-b — Exigence sans test** : la phase ne peut pas être fermée (exigences, section 9).

---

### UC-10 — Analyser la qualité d'un fichier avant utilisation

| Champ | Contenu |
|---|---|
| Acteur principal | Chargé de données |
| Acteurs secondaires | Agronome |
| Préconditions | Un fichier de données à évaluer. |
| Déclencheur | Réception d'une source inconnue, avant tout traitement. |
| Exigences couvertes | FR-IO-51, FR-IO-52, FR-DA-02, FR-DA-20, FR-DA-22, FR-DA-23, FR-DA-25, FR-DA-41, CC-02, CC-03 |

**Scénario principal**
1. Le chargé de données appelle `io.info(path)`. Le système retourne le format, les dimensions et la taille, sans charger le fichier entier pour un CSV.
2. Il appelle `io.ping(path)` pour vérifier l'accessibilité.
3. Il lit le fichier et appelle `processing.score(df)`. Le système retourne les notes de complétude, de cohérence, de précision et la note globale.
4. Il appelle `processing.validate` avec les contrôles de schéma, de coordonnées et d'unicité.
5. Il consulte le rapport et décide de la suite (UC-1 ou rejet de la source).

**Scénarios alternatifs**
- **A1 — Fichier inaccessible** : `ping` retourne `False` sans exception ; le chargé de données ne tente pas la lecture.
- **A2 — Coordonnées inversées** : le contrôle signale les lignes concernées avec la mention de coordonnées probablement inversées.

**Cas d'erreur**
- **UC-E10-a — Extension inconnue pour `info`** : `ValidationError` (FR-IO-50).
- **UC-E10-b — Entrée non tabulaire** : `ValidationError` lorsque le fichier n'est pas un tableau exploitable.

---

## 4. Matrice de couverture

| Cas d'utilisation | Exigences principales | Nombre d'exigences citées |
|---|---|---|
| UC-1 | Lecture, nettoyage, normalisation, validation | 26 |
| UC-2 | Localité, saison, degrés-jours, SPI | 33 |
| UC-3 | Bilan hydrique | 12 |
| UC-4 | Prix, arbitrage, stockage, portefeuille | 25 |
| UC-5 | Transport, météo | 13 |
| UC-6 | Fiche de localité, export | 16 |
| UC-7 | Pipeline, cache, HTTP | 18 |
| UC-8 | Simulation | 8 |
| UC-9 | Vérification de release | Toutes (par marqueur) |
| UC-10 | Qualité de fichier | 10 |

---

## 5. Points à valider avec les acteurs

| ID | Question | Acteur à consulter |
|---|---|---|
| QU-1 | Le conseiller de terrain a-t-il besoin de la fiche de localité dans un format imprimable, en plus de CSV et JSON ? | Conseiller de terrain |
| QU-2 | Le responsable de coopérative accepte-t-il qu'une décision soit refusée faute de prix réel, plutôt qu'estimée ? | Responsable de coopérative |
| QU-3 | Le planificateur logistique fournit-il les facteurs routiers et les pertes de qualité à partir de son expérience, ou faut-il utiliser les valeurs par défaut ? | Planificateur logistique |
| QU-4 | Le mode simulation doit-il être accessible à tous les acteurs, ou réservé au formateur et au développeur ? | Formateur, mainteneur |
| QU-5 | Faut-il un cas d'utilisation dédié à la mise à jour des tables de référence (cultures, marchés, contenants) ? | Mainteneur, agronome |
