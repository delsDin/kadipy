# KadiPy 2.0 — Exigences fonctionnelles

| Champ | Valeur |
|---|---|
| Statut | APPROUVÉ |
| Périmètre | Réécriture de `kadi` de la v1.2.2 vers la v2.0.0 |
| Référence | Plan de refactorisation (sections 3, 4 et 8) |
| Langue | Ce document est en français pour les équipes de pilotage. Les identifiants d'exigences, les noms d'API et les noms de tests restent en anglais. |
| Convention d'identifiants | `FR-<module>-<numéro>` pour les exigences fonctionnelles, `CC-<numéro>` pour les fonctionnalités transverses |

### Conventions de rédaction

- Chaque exigence est **atomique** (une seule capacité), **vérifiable** (un test peut la confirmer ou l'infirmer) et **non ambiguë** (les termes sont définis en section 1).
- Le verbe « doit » indique une exigence obligatoire. « Peut » indique une option.
- Chaque exigence indique son **critère de vérification**, qui sera repris dans les tests par le marqueur `@pytest.mark.requirement("<identifiant>")`.
- Les noms d'API sont ceux de la section 3.4 du plan de refactorisation. Ils seront confirmés lors de la phase 0 (décisions D1 à D7).

---

## 1. Termes et définitions

| Terme | Définition |
|---|---|
| Zone d'étude | Territoire national du Bénin défini par le polygone administratif ADM0 complet non simplifié UN SALB / HDX `cod-ab-ben` (`ben_admin0.geojson`, `CRS84`, licence `CC BY 3.0 IGO`), évalué par le prédicat `covers` sans tampon (`0 deg`) et sans dépendance `shapely` (`CR-0001` / `DC-WE-01`, décision `DE-1-A` ; suivi géomaticien optionnel en attente). |
| Source réelle | Donnée obtenue d'un fournisseur externe ou d'un fichier fourni par l'utilisateur. |
| Donnée simulée | Donnée synthétique générée de façon déterministe, uniquement sur demande explicite (`simulated=True`). |
| Provenance | Liste des sources et des drapeaux `simulated` ayant contribué à un résultat. |
| Saison | Période de pluies utiles, délimitée par un début (`onset`) et une fin (`cessation`). |
| Régime bimodal / transitionnel / unimodal | Régime pluviométrique à deux saisons de pluies (`bimodal`, `south` : `lat < 7,5° N`), régime de transition (`transitional`, `centre` : `7,5 <= lat < 9,0° N`, traité par Walter-Anyadike avec `onset_2=None` autorisé) ou à une saison (`unimodal`, `north` : `lat >= 9,0° N`) (`CR-0002` / `DC-WE-02`, décision `DE-2A-2`). |
| Cas d'utilisation (UC) | Scénario de bout en bout défini dans `USE-CASE.md` (`UC-1` à `UC-10`, à couvrir intégralement à la fin du développement ; `UC-1` à `UC-5` formant le noyau de référence Phase 0). |

---

## 2. Exigences transverses (CC)

Ces exigences s'appliquent à tous les modules.

| ID | Exigence | Critère de vérification |
|---|---|---|
| CC-01 | Une source indisponible doit lever `SourceUnavailableError`, sans jamais retourner de valeur de repli. `ping` est une fonction de diagnostic faisant exception à la règle générale. | Test d'injection de fautes sur chaque fournisseur (délai, connexion refusée, code HTTP 5xx). |
| CC-02 | Une donnée insuffisante pour un calcul doit lever `DataError` avec le nombre d'observations manquantes. Il faut distinguer un calcul individuel qui ne peut pas aboutir : DataError, d'un rapport agrégé dont certains indicateurs sont facultatifs : résultat partiel avec les composants indisponibles explicitement documentés. | Test avec série trop courte, pour chaque fonction de calcul. |
| CC-03 | Un argument invalide doit lever `ValidationError` avec le nom de l'argument dans le message. | Test paramétré sur les valeurs invalides de chaque argument public. |
| CC-04 | Une configuration absente ou invalide doit lever `ConfigurationError`. | Test avec variables d'environnement vides ou mal formées. |
| CC-05 | Tout résultat qui combine des entrées réelles et simulées doit porter `simulated=True`. | Test croisé sur les façades `Weather` et `Market`. |
| CC-06 | Tout résultat de décision (arbitrage, stockage, portefeuille) doit contenir les champs `simulated`, `input_provenance` et `confidence`. | Test de structure sur chaque fonction de décision. |
| CC-07 | Aucune fonction publique ne doit effectuer d'entrée-sortie à l'import du paquet. | Test d'import dans un sous-processus avec surveillance des accès fichiers et réseau. |
| CC-08 | Toutes les requêtes sortantes doivent utiliser HTTPS. Une URL HTTP est refusée avec `ConfigurationError`. | Test unitaire sur `kadi._http`. |
| CC-09 | Toutes les requêtes sortantes doivent avoir un délai d'attente, configurable par appel, avec une valeur par défaut. | Test qui vérifie la présence du paramètre `timeout` dans chaque appel. |
| CC-10 | Les tentatives de reprise (retry) doivent être bornées et utiliser un recul exponentiel. | Test avec un fournisseur qui échoue N fois ; nombre d'appels et délais vérifiés. |
| CC-11 | Les noms publics doivent être en anglais. | Contrôle automatique sur l'API exportée. |
| CC-12 | Les entrées de type date doivent accepter les chaînes ISO 8601 et les objets `date` ou `datetime`, et produire des dates UTC. | Test paramétré sur les formats acceptés et rejetés. |
| CC-13 | Les unités doivent être explicites dans les noms de colonnes et de champs. | Contrôle automatique des noms de colonnes des contrats de données. |
| CC-14 | Toute opération de lecture ou d'écriture de fichier doit être idempotente pour une même entrée. | Test : deux exécutions successives produisent des fichiers identiques (hors horodatage). |
| CC-15 | Le journal (`logging`) doit utiliser le logger `kadi` et ne jamais afficher de secret ni de jeton. | Test qui vérifie l'absence de chaînes sensibles dans les journaux. |

---

## 3. Module `kadi.io`

Lecture et écriture de données tabulaires et géospatiales. Aucune dépendance vers les autres modules de `kadi`.

### 3.1 Sous-module `io.csv`

| ID | Exigence | Critère de vérification |
|---|---|---|
| FR-IO-01 | Le système doit lire un fichier CSV et retourner un `DataFrame`. | Test sur fichier de référence, comparaison des colonnes et du nombre de lignes. |
| FR-IO-02 | Le système doit détecter automatiquement l'encodage (UTF-8, Latin-1, CP1252) quand l'argument `encoding` vaut `"auto"`. | Tests sur trois fichiers encodés différemment, mêmes valeurs lues. |
| FR-IO-03 | Le système doit détecter le séparateur parmi `,`, `;`, tabulation et `\|` quand `sep` vaut `"auto"`. | Tests paramétrés sur les quatre séparateurs. |
| FR-IO-04 | Le système doit accepter un séparateur décimal `,` ou `.` et produire des `float` correctement interprétés. | Test sur valeurs `3,14` et `3.14`. |
| FR-IO-05 | Le système doit lever `SourceUnavailableError` si le fichier n'existe pas. | Test avec chemin inexistant. |
| FR-IO-06 | Le système doit lever `ValidationError` si l'encodage demandé est inconnu. | Test avec `encoding="inconnu"`. |
| FR-IO-07 | Le système doit pouvoir lire les N premières lignes (`nrows`) ou ignorer les K premières lignes (`skip_rows`). | Test sur comptage de lignes. |
| FR-IO-08 | Le système doit écrire un `DataFrame` en CSV UTF-8, avec ou sans index. | Test de relecture à l'identique. |

### 3.2 Sous-module `io.excel`

| ID | Exigence | Critère de vérification |
|---|---|---|
| FR-IO-10 | Le système doit lire un fichier `.xlsx` (et `.xls` si l'extra `xls` est installé). | Tests sur fichiers de référence des deux formats. |
| FR-IO-11 | Le système doit lister les noms des feuilles d'un classeur. | Comparaison à une liste attendue. |
| FR-IO-12 | Le système doit lire une feuille choisie par nom ou par index. | Test paramétré sur les deux modes. |
| FR-IO-13 | Le système doit détecter la ligne d'en-tête quand `header` vaut `"auto"`, et la détection doit être indépendante par feuille. | Test avec deux feuilles d'en-têtes décalés. |
| FR-IO-14 | Le système doit reporter la valeur des cellules fusionnées sur les lignes vides suivantes, dans les colonnes désignées. | Test avec cellules fusionnées simulées dans un fichier de référence. |
| FR-IO-15 | Le système doit écrire un `DataFrame` dans une feuille nommée. | Test de relecture. |

### 3.3 Sous-module `io.json`

| ID | Exigence | Critère de vérification |
|---|---|---|
| FR-IO-20 | Le système doit lire un fichier JSON contenant une liste d'enregistrements et retourner un `DataFrame`. | Test sur fichier de référence. |
| FR-IO-21 | Le système doit aplatir les objets imbriqués en colonnes nommées par notation pointée (`location.lat`). | Test sur structure imbriquée de référence. |
| FR-IO-22 | Le système doit écrire un `DataFrame` en JSON avec l'orientation choisie (`records`, `index`, `columns`, `values`). | Test paramétré sur les quatre orientations, relecture. |
| FR-IO-23 | Le système doit refuser les fichiers JSON dont la racine n'est ni une liste ni un objet, avec `ValidationError`. | Test avec racine scalaire. |

### 3.4 Sous-module `io.netcdf` (extra `geo`)

| ID | Exigence | Critère de vérification |
|---|---|---|
| FR-IO-30 | Le système doit lever `ConfigurationError` avec le nom de l'extra à installer si `xarray` est absent, sans échouer à l'import du paquet. | Test d'import sans `xarray`. |
| FR-IO-31 | Le système doit lire un fichier NetCDF et retourner un `DataFrame` tabulaire (dimensions en colonnes). | Test sur fichier de référence. |
| FR-IO-32 | Le système doit extraire un sous-ensemble spatial par bornes de latitude et de longitude, en gérant les axes décroissants. | Test sur grille avec axe décroissant. |
| FR-IO-33 | Le système doit extraire un sous-ensemble temporel par bornes de dates. | Test sur plage connue. |

### 3.5 Sous-module `io.api`

| ID | Exigence | Critère de vérification |
|---|---|---|
| FR-IO-40 | Le système doit lire une réponse JSON d'une API HTTPS et la convertir en `DataFrame`. | Test avec transport simulé. |
| FR-IO-41 | Le système doit reconnaître les clés conteneur `data`, `results`, `items`, `records` et `features`. | Test paramétré sur chaque clé. |
| FR-IO-42 | Le système doit lever `SourceUnavailableError` si la réponse n'est pas du JSON valide, en indiquant le type de contenu reçu. | Test avec corps HTML. |
| FR-IO-43 | Le système doit accepter un jeton d'authentification, transmis uniquement dans l'en-tête `Authorization` et jamais dans les journaux ni les messages d'erreur. | Test qui vérifie l'absence du jeton dans les journaux et les exceptions. |

### 3.6 Fonctions transverses du module `io`

| ID | Exigence | Critère de vérification |
|---|---|---|
| FR-IO-50 | `write` doit choisir le format d'écriture d'après l'extension du chemin, et lever `ValidationError` si l'extension est inconnue. | Test paramétré sur extensions connues et inconnues. |
| FR-IO-51 | `info` doit retourner le format, le nombre de lignes et de colonnes, la taille du fichier, sans charger l'intégralité des données en mémoire pour les fichiers CSV. | Test de mesure mémoire sur fichier de référence. |
| FR-IO-52 | `ping` doit retourner `True` ou `False` sans lever d'exception pour une source inexistante. | Test sur chemin inexistant et sur URL injoignable. |

---

## 4. Module `kadi.processing`

Préparation des données tabulaires. Dépend de `kadi.io` uniquement. Chaque fonction est pure : elle ne modifie jamais le `DataFrame` reçu.

### 4.1 Sous-module `processing.clean`

| ID | Exigence | Critère de vérification |
|---|---|---|
| FR-DA-01 | `drop_duplicates` doit supprimer les lignes identiques, ou identiques sur un sous-ensemble de colonnes, et conserver la première occurrence par défaut. | Test paramétré sur `keep` (`first`, `last`, `False`). |
| FR-DA-02 | `drop_duplicates` doit reporter le nombre de lignes supprimées. | Comparaison au nombre attendu. |
| FR-DA-03 | `impute` doit remplacer les valeurs manquantes par la moyenne, la médiane, la dernière valeur connue, ou supprimer les lignes concernées. | Test paramétré sur les quatre stratégies. |
| FR-DA-04 | `impute` doit n'agir que sur les colonnes numériques pour `mean` et `median`, et lever `ValidationError` pour une colonne non numérique demandée avec ces stratégies. | Test avec colonne texte. |
| FR-DA-05 | `drop_outliers` doit détecter les valeurs aberrantes par la règle de Tukey (`iqr`), le score z (`zscore`) ou la déviation absolue médiane (`mad`). | Test sur série de référence avec valeur aberrante connue, pour chaque méthode. |
| FR-DA-06 | `drop_outliers` doit retourner les lignes conservées et les lignes exclues, sans perte. | Vérification que la somme des deux égale le nombre initial. |
| FR-DA-07 | `drop_outliers` ne doit jamais considérer une valeur manquante comme aberrante. | Test de propriété avec `hypothesis`. |
| FR-DA-08 | `parse_dates` doit convertir les colonnes indiquées en dates UTC, et mettre `NaT` pour les valeurs non interprétables sans lever d'exception. | Test sur formats mixtes et valeurs invalides. |
| FR-DA-09 | `normalize_text` doit supprimer les espaces en début et fin, retirer les accents et appliquer la casse choisie (`lower`, `upper`, `title`). | Test paramétré sur chaînes avec accents et espaces. |
| FR-DA-10 | `strip_chars` doit supprimer les caractères non alphanumériques, sauf ceux listés dans `keep`. | Test paramétré. |
| FR-DA-11 | `clean` doit enchaîner les opérations demandées dans un ordre fixe documenté et retourner un rapport contenant le nombre d'opérations par type. | Test sur jeu de données avec anomalies connues. |

### 4.2 Sous-module `processing.validate`

| ID | Exigence | Critère de vérification |
|---|---|---|
| FR-DA-20 | `check_schema` doit vérifier la présence des colonnes attendues et leur type logique (`str`, `int`, `float`, `datetime`, `bool`). | Test paramétré sur présence, absence et type erroné. |
| FR-DA-21 | `check_ranges` doit signaler les lignes dont une valeur est hors de l'intervalle fermé indiqué, et ignorer les valeurs manquantes. | Test avec bornes incluses et exclues. |
| FR-DA-22 | `check_coordinates` doit signaler les points hors zone d'étude et les coordonnées probablement inversées (latitude et longitude échangées). | Test avec point inversé connu. |
| FR-DA-23 | `check_unique` doit signaler toutes les lignes appartenant à un groupe de doublons sur la clé indiquée. | Test sur clé composite. |
| FR-DA-24 | `check_reference` doit signaler les valeurs non nulles absentes d'un ensemble de référence. | Test avec ensemble vide et non vide. |
| FR-DA-25 | `score` doit retourner une note entre 0 et 1 pour la complétude, la cohérence et la précision, ainsi que la note globale pondérée (40 %, 35 %, 25 %). | Test de formule sur jeu de référence calculé à la main. |
| FR-DA-26 | `validate` doit regrouper les contrôles demandés et retourner un résultat unique `(ok, rapport)`, où `ok` vaut `False` si un contrôle échoue. | Test d'agrégation. |

### 4.3 Sous-module `processing.normalize`

| ID | Exigence | Critère de vérification |
|---|---|---|
| FR-DA-30 | `snake_case_columns` doit convertir les noms de colonnes en `snake_case` ASCII, sans accents ni caractères spéciaux, et détecter les collisions de noms. | Test avec collision (`Prix` et `prix`) : `ValidationError`. |
| FR-DA-31 | `convert_units` doit convertir les unités de masse (kg, t, sac de 50, 80 et 100 kg, quintal, g, livre) vers le kilogramme, avec le facteur exact de la table. | Test paramétré sur chaque unité. |
| FR-DA-32 | `convert_units` doit lever `ValidationError` pour une unité absente de la table, en listant les unités acceptées. | Test avec unité inconnue. |
| FR-DA-33 | `convert_currency` doit convertir entre XOF, EUR et USD à partir d'un taux fourni explicitement, sans taux implicite. | Test : sans taux, erreur ; avec taux, conversion exacte. |
| FR-DA-34 | `to_crop_code` doit associer chaque nom de culture (français, anglais, variantes orthographiques) à son code FAO, et lever `ValidationError` pour un nom inconnu, sans le convertir silencieusement. | Test sur table de correspondance complète et sur un nom inconnu. |
| FR-DA-35 | `to_market` doit associer un nom de marché à son nom normalisé et à ses coordonnées connues, et retourner des valeurs manquantes pour un marché inconnu, avec un avertissement. | Test sur marché connu et inconnu. |
| FR-DA-36 | `add_geometry` doit créer une colonne de points à partir de latitude et longitude, et laisser `None` les lignes incomplètes. Cette fonction exige l'extra `geo`. | Test avec ligne incomplète ; test sans extra installé. |

### 4.4 Sous-module `processing.pipeline`

| ID | Exigence | Critère de vérification |
|---|---|---|
| FR-DA-40 | `Pipeline` doit permettre de déclarer une liste ordonnée d'étapes issues de `clean`, `validate` et `normalize`, et de l'exécuter sur une source. | Test sur pipeline de référence avec sortie attendue. |
| FR-DA-41 | Le pipeline doit produire un rapport contenant : nombre de lignes en entrée et en sortie, liste des étapes exécutées, résultat de chaque contrôle, provenance de la source. | Test de structure du rapport. |
| FR-DA-42 | Le pipeline doit pouvoir être sérialisé en dictionnaire et reconstruit à l'identique (configuration reproductible). | Test d'aller-retour. |
| FR-DA-43 | Une étape en échec doit arrêter le pipeline, sauf si l'étape est déclarée `on_error="continue"`, auquel cas l'échec est consigné dans le rapport. | Test dans les deux modes. |
| FR-DA-44 | Le pipeline doit pouvoir être exécuté avec un cache : une même configuration appliquée à une même source doit être lue depuis le cache sans relire la source. Le cache doit être invalidé si la source change (empreinte du fichier). | Test : second appel sans lecture de la source ; modification du fichier provoque une nouvelle exécution. |

---

## 5. Module `kadi.weather`

Calculs agro-climatiques pour une localité. Dépend de `kadi.io`, `kadi.cache` et `kadi._http`.

### 5.1 Sous-module `weather.location`

| ID | Exigence | Critère de vérification |
|---|---|---|
| FR-WE-01 | `Location` doit accepter une latitude et une longitude en degrés décimaux et refuser toute valeur hors plage (latitude −90 à 90, longitude −180 à 180) avec `ValidationError`. | Test paramétré sur bornes. |
| FR-WE-02 | `Location` doit refuser, avec `ValidationError`, toute coordonnée hors de la zone d'étude (polygone national ADM0 du Bénin `CRS84`, prédicat `covers` sans tampon, `CR-0001` / `DC-WE-01`), en indiquant la zone attendue dans le message. | Test sur coordonnées intérieures, frontalières et hors territoire (Paris, Lomé, Aného, Badagry, Lagos, Gaya, Diapaga, golfe de Guinée, coordonnées inversées). |
| FR-WE-03 | `Location` doit déterminer la zone agro-climatique (`south`, `centre`, `north`) et le régime (`bimodal` pour `south`, `transitional` pour `centre`, `unimodal` pour `north`) à partir de la latitude, avec les seuils de 7,5° N et 9,0° N (`CR-0002` / `DC-WE-02`). | Test paramétré sur valeurs immédiatement inférieures, égales et supérieures aux seuils 7,5° N et 9,0° N. |
| FR-WE-04 | `Location` doit être immuable après création. | Test de tentative de modification : `FrozenInstanceError`. |

Note : les noms de zones passent du français (`Sud`, `Centre`, `Nord`) à l'anglais. Cette correspondance doit figurer dans la documentation de migration.

### 5.2 Sous-module `weather.providers`

| ID | Exigence | Critère de vérification |
|---|---|---|
| FR-WE-10 | Le fournisseur Open-Meteo doit retourner des températures minimales et maximales journalières et les précipitations journalières pour une localité et une plage de dates. | Test avec transport simulé sur réponse de référence. |
| FR-WE-11 | Le fournisseur Open-Meteo doit fournir les prévisions sur un horizon de 1 à 16 jours, et lever `ValidationError` au-delà. | Test paramétré sur 0, 1, 16 et 17 jours. |
| FR-WE-12 | Le fournisseur CHIRPS doit retourner les précipitations journalières sur la période demandée, uniquement pour les dates dont la publication est acquise. Les dates non publiées sont exclues et signalées, jamais remplies. | Test avec une date récente : absente du résultat et listée dans le rapport. |
| FR-WE-13 | Le fournisseur CHIRPS doit fonctionner uniquement si l'extra `geo` est installé ; sinon, `ConfigurationError`. | Test sans extra. |
| FR-WE-14 | Chaque fournisseur doit mettre en cache ses réponses avec un TTL par appel, et servir le cache sans appel réseau tant que le TTL n'est pas expiré. | Test avec horloge contrôlée. |
| FR-WE-15 | Le cache de prévision doit expirer après 24 heures par défaut, et celui de l'historique après 365 jours par défaut. Ces valeurs doivent être modifiables par argument. | Test paramétré. |
| FR-WE-16 | Une réponse de fournisseur ne respectant pas le schéma attendu doit lever `SourceUnavailableError`. | Test avec colonnes manquantes. |

### 5.3 Sous-module `weather.series`

| ID | Exigence | Critère de vérification |
|---|---|---|
| FR-WE-20 | Le système doit produire une série journalière continue (une ligne par jour, sans trou de date) entre deux dates. | Test sur série avec jours manquants. |
| FR-WE-21 | Le système doit combler les trous d'au plus 3 jours consécutifs par interpolation linéaire entre observations valides pour les températures (au-delà ou aux bords de série, les valeurs restent `NaN`), conserver les précipitations manquantes à `NaN` quelle que soit la durée de la lacune (sans jamais les remplacer par `0,0`) et comptabiliser ces jours dans `missing_precip_days` (`DC-WE-05`). | Test paramétré sur trous de températures de 1 à 3 jours, 4 jours et bords de série, et sur précipitations `NaN` vs `0,0 mm` avec vérification de `missing_precip_days`. |
| FR-WE-22 | Le système doit lever `ValidationError` si une température est hors de [−5 ; 55] °C ou une précipitation négative. | Test paramétré. |
| FR-WE-23 | La série fusionnée (CHIRPS et Open-Meteo) doit indiquer, pour chaque jour, la source retenue. | Test sur fusion mixte. |
| FR-WE-24 | Le système doit calculer la température moyenne journalière `(min + max) / 2`. | Test arithmétique. |

### 5.4 Sous-module `weather.season`

| ID | Exigence | Critère de vérification |
|---|---|---|
| FR-WE-30 | `onset` doit retourner la date de début de saison pour la zone unimodale selon Sivakumar : un cumul d'au moins 20 mm sur 3 jours consécutifs, sans période sèche de plus de 7 jours dans les 30 jours suivants, recherché à partir du 1er mai. | Test sur série construite à la main dont la date est connue. |
| FR-WE-31 | `onset` doit retourner la date de début de saison selon Walter-Anyadike cumulatif progressif pour les régimes `bimodal` (`south`) et `transitional` (`centre`), sur les deux fenêtres (janvier à juillet, puis août à décembre), `onset_2=None` étant autorisé (`CR-0002` / `DC-WE-02`). | Test sur série bimodale/transitionnelle de référence, y compris cas `onset_2=None`. |
| FR-WE-32 | `onset` doit retourner `None` pour une saison sans déclencheur, et ne jamais retourner une date hors de la fenêtre de recherche. | Test sur série sèche. |
| FR-WE-33 | `onset` doit retourner l'algorithme utilisé et la zone, en plus de la date. | Test de structure. |
| FR-WE-34 | `cessation` doit retourner la date à partir de laquelle le cumul restant de pluie passe sous 20 mm, calculé à rebours. | Test sur série de référence. |
| FR-WE-35 | `cessation` ne doit jamais retourner une date antérieure à l'`onset` de la même saison. | Test de propriété avec `hypothesis`. |
| FR-WE-36 | `season` doit exiger au moins 30 ans de données pour une climatologie fiable, sinon signaler la limite dans le résultat (`reliable=False`) sans bloquer le calcul. | Test avec série de 5 ans. |

Remarque : les seuils (20 mm, 7 jours, 50,8 mm, 8,3 %) sont des paramètres documentés avec leur source, pas des constantes cachées (section 3.10 du plan).

### 5.5 Sous-module `weather.growth`

| ID | Exigence | Critère de vérification |
|---|---|---|
| FR-WE-40 | `growing_degree_days` doit calculer les degrés-jours journaliers `max(0, (tmin + tmax)/2 − Tbase)` pour une culture et une plage de dates. | Test arithmétique sur série synthétique. |
| FR-WE-41 | `growing_degree_days` doit utiliser la température de base et la somme requise propres à chaque culture, issues de la table `kadi.weather.growth.CROP_PARAMS`. | Test paramétré sur chaque culture. |
| FR-WE-42 | `growing_degree_days` doit retourner le pourcentage du cycle accompli, plafonné à 100, et le stade estimé. | Test aux seuils 60 % et 90 %. |
| FR-WE-43 | `growing_degree_days` doit lever `ValidationError` pour une culture inconnue, en listant les cultures acceptées. | Test avec culture inconnue. |
| FR-WE-44 | Le système doit distinguer une absence de température (`DataError`) d'une température sous le seuil (résultat nul). | Test des deux cas. |

### 5.6 Sous-module `weather.water`

| ID | Exigence | Critère de vérification |
|---|---|---|
| FR-WE-50 | `et0_hargreaves` doit calculer l'évapotranspiration de référence par la formule de Hargreaves-Samani, à partir de températures et du jour de l'année, pour la latitude de la localité. | Comparaison aux exemples résolus de la FAO-56 (tolérance indiquée dans le test). |
| FR-WE-51 | `et0_penman_monteith` doit calculer l'évapotranspiration de référence par la formule FAO-56 Penman-Monteith, à partir des températures, de l'humidité relative, du vent et du rayonnement. | Comparaison à l'exemple 18 de la FAO-56. |
| FR-WE-52 | `et0_penman_monteith` doit lever `ValidationError` si l'humidité est hors de [0 ; 100] % ou si le vent est négatif. | Test paramétré. |
| FR-WE-53 | `soil_parameters` doit retourner, pour chaque classe de sol supportée, la réserve utile maximale, le nombre de courbe (CN) et la conductivité. Les classes supportées doivent être documentées. | Test de la table contre la source documentée. |
| FR-WE-54 | `water_balance` doit appliquer, sur une série journalière complète sans imputation de valeurs manquantes (`NaN`), le bilan hydrique journalier FAO-56 Chapitre 8 avec réserve facilement utilisable (`RAW = p * TAW`, ajustement climatique journalier de `p` selon FAO-56 Table 22 Note 2 et surcharge optionnelle `depletion_fraction`), coefficient de stress effectif `Ks = min(Ks_eq84, (reserve_prev + precip_eff) / ETc)` lorsque `ETc > 0` (et `Ks_eq84` évalué sur le déficit post-infiltration `max(0, deficit_prev - precip_eff)` si `ETc = 0`), évapotranspiration réelle `ETa = Ks * ETc`, demande évaporative non satisfaite `unmet_etc = ETc - ETa`, percolation profonde `DP = max(0, precip_eff - ETa - deficit_prev)` et indice de stress `stress_index = 1 - Ks`, avec pour invariants inconditionnels `reserve + deficit = TAW`, `reserve_t - reserve_prev = precip_eff - ETa - DP`, `ETa = Ks * ETc`, `ETc = ETa + unmet_etc` et `unmet_etc = stress_index * ETc` (`CR-0004` / `DC-WE-06`, en cohérence avec `FR-WE-58` et `CR-0003` / `DC-WE-05`). | Tests analytiques FAO-56 Chapitre 8 (y compris très faibles `TAW` personnalisés), tests de rejet sur données manquantes (`FR-WE-58`) et tests de propriété `hypothesis` vérifiant `reserve + deficit = TAW`, conservation massique journalière, `ETa = Ks * ETc` et partition `ETc = ETa + unmet_etc`. |
| FR-WE-55 | `water_balance` ne doit jamais produire un déficit négatif ni supérieur à la réserve utile maximale. | Test de propriété. |
| FR-WE-56 | `runoff` doit appliquer la méthode SCS-CN avec ajustement selon l'humidité des cinq jours précédents, et retourner zéro si la pluie ne dépasse pas l'abstraction initiale ; dans le bilan hydrique journalier (`water_balance`, `water_balance_report`), les précipitations antérieures (paramètre optionnel `prior_precip_mm` jusqu'à 5 jours ou extraction automatique des jours contigus finis pré-période déjà présents) alimentent la fenêtre AMC de 5 jours, avec recours neutre à AMC II (`cn_amc2`) tant que 5 jours antérieurs complets ne sont pas disponibles (`CR-0004` / `DC-WE-06`). | Tests sur valeurs de référence pour les trois classes d'humidité, amorçage AMC pré-période (`prior_precip_mm` et extraction pré-`start`), et recours neutre AMC II lorsque `< 5` jours antérieurs sont connus. |
| FR-WE-57 | `crop_coefficient` doit retourner le coefficient cultural selon la culture et le stade (`initial`, `mid`, `end`), et lever `ValidationError` pour un stade inconnu. | Test paramétré. |
| FR-WE-58 | Toute fonction de bilan hydrique (`water_balance`, `water_balance_report`) doit valider la complétude des données journalières requises avant toute mise à jour de l'état du réservoir hydrique et lever `DataError` (avec compteurs `CC-02` et identification des dates ISO `YYYY-MM-DD` concernées dans le message) si la série est vide, si une colonne requise manque, si des jours calendaires manquent ou si une ou plusieurs observations de précipitations ou de variables météorologiques requises sont manquantes (`NaN`), sans jamais imputer ni assimiler une précipitation manquante (`NaN`) à un jour sec (`0,0 mm`) (`CR-0004` / `DC-WE-06`, `CR-0003` / `DC-WE-05`). | Tests paramétrés sur série vide, colonne absente, lacune calendaire, précipitation manquante (`NaN`) isolée ou multiple vs jour sec `0,0 mm`, vérification de l'identification des dates concernées dans `DataError` et de l'absence de calcul ou de mise à jour partielle du réservoir. |

### 5.7 Sous-module `weather.drought`

| ID | Exigence | Critère de vérification |
|---|---|---|
| FR-WE-60 | `spi` doit calculer l'indice standardisé de précipitation selon McKee et al. (1993) et le guide OMM `WMO-No. 1090` (stratification par mois calendaire cible pour une fenêtre `window_months` entière dans `[1 ; 24]`, avec échelles standard 1, 3, 6 et 12 mois) : exclusion stricte de tout mois calendaire incomplet (jour manquant ou `NaN`, sans jamais imputer `0,0 mm`), ajustement d'une loi gamma par maximum de vraisemblance (`floc=0`) sur les cumuls strictement positifs du mois cible, correction de masse nulle `H(x) = q + (1 - q) * G(x)` avec `H(0) = q`, bornage `[1e-6 ; 1 - 1e-6]` et transformation en loi normale inverse (`CR-0005` / `DC-WE-03`, en cohérence avec `CR-0003` / `DC-WE-05`). | Comparaison à des valeurs de référence OMM `WMO-No. 1090` indépendantes (tolérance à 0,01 près, `OR-WE-10` : OND `-0,6503` et DJF `-0,8218`), test sur mois incomplets `NaN` et test sur cumuls nuls (`q > 0`). |
| FR-WE-61 | `spi` doit lever `DataError` (avec compteurs `CC-02` `required_count`, `available_count`, `missing_count` lorsque dénombrables) si la série compte moins de 30 occurrences complètes du mois calendaire cible, moins de 10 cumuls positifs pour ce mois, ou si l'ajustement gamma échoue ou dégénère sur des cumuls positifs constants (`CR-0005` / `DC-WE-03`). | Tests paramétrés sur les trois cas (< 30 occurrences du mois cible, < 10 cumuls positifs, série constante / non-convergence gamma). |
| FR-WE-62 | `drought_severity` doit classer une valeur finie de SPI selon les 7 catégories symétriques de McKee et al. (1993) et OMM `WMO-No. 1090` (Table 1) avec une partition exhaustive sans chevauchement : `extremely_wet` (`SPI >= 2,0`), `very_wet` (`1,5 <= SPI < 2,0`), `moderately_wet` (`1,0 <= SPI < 1,5`), `near_normal` (`-1,0 < SPI < 1,0`), `moderately_dry` (`-1,5 < SPI <= -1,0`), `severely_dry` (`-2,0 < SPI <= -1,5`) et `extremely_dry` (`SPI <= -2,0`), et lever `ValidationError` pour toute valeur non finie (`NaN`, `+/-inf`) ou booléenne (`CR-0005` / `DC-WE-03`, `DE-2C-3`). | Test paramétré sur les 7 bornes exactes (`2,0`, `1,5`, `1,0`, `0,0`, `-1,0`, `-1,5`, `-2,0`), les valeurs intérieures et les entrées non finies / booléennes. |
| FR-WE-63 | `markov_transitions` doit retourner les quatre probabilités de transition entre jours secs et humides, pour un seuil de pluie donné. | Test sur série de référence ; chaque ligne de la matrice somme à 1. |
| FR-WE-64 | `markov_transitions` doit ignorer les paires adjacentes contenant une valeur manquante. | Test avec valeur manquante au milieu. |
| FR-WE-65 | `hurst_exponent` doit estimer l'exposant de Hurst par la méthode R/S sur blocs non chevauchants (`min_w = 10`, croissance géométrique `1,5`) et retourner une valeur bornée dans `[0,01 ; 0,99]` : réindexation sur grille journalière lorsque l'index est un `DatetimeIndex` sans suppression silencieuse de dates ni imputation de valeurs manquantes (`NaN -> 0,0 mm`), exclusion des blocs R/S contenant un `NaN` ou un écart-type nul, et levée de `DataError` (avec compteurs `CC-02` lorsque dénombrables) si la série compte moins de `100` observations finies ou moins de `3` échelles valides (`CR-0005` / `DC-WE-03`, en cohérence avec `CR-0003` / `DC-WE-05`). | Tests sur série de référence, bruit blanc (valeur proche de `0,5`) et série persistante, ainsi que tests sur lacunes calendaires / `NaN`, blocs à écart-type nul, `< 100` observations finies et `< 3` échelles valides (`DataError`). |
| FR-WE-66 | `rain_probability` doit combiner la probabilité issue des prévisions et celle issue de Markov selon une pondération documentée, et retourner une probabilité entre 0 et 1 pour chaque jour. | Test de bornes et de pondération. |
| FR-WE-67 | `rain_probability` doit ignorer les prévisions manquantes sans produire un risque maximal. | Test avec valeur `NaN` et `inf`. |

### 5.8 Façade `Weather`

| ID | Exigence | Critère de vérification |
|---|---|---|
| FR-WE-70 | `Weather(lat, lon, name=None)` doit créer une localité validée et ne déclencher aucun appel réseau ni lecture de fichier. | Test d'import et de construction avec surveillance réseau. |
| FR-WE-71 | La façade doit exposer `onset`, `cessation`, `growing_degree_days`, `drought`, `rain_probability`, `water_balance`, `forecast` et `history`, chacune documentée et testée. | Test de présence et de signature. |
| FR-WE-72 | Les données d'historique doivent être récupérées une seule fois par instance et réutilisées par les méthodes de calcul (mise en cache en mémoire de la session). | Test comptant les appels au fournisseur. |
| FR-WE-73 | Le constructeur de production `Weather(lat, lon, name=None, ...)` ne doit exposer aucun paramètre `simulated` ; le mode simulation météorologique doit être strictement isolé dans le module dédié `kadi.weather.simulation` via la fabrique `simulated_weather(lat, lon, name=None, *, seed=None, clock=None) -> Weather` (et son fournisseur interne `SyntheticWeatherProvider`, tous deux maintenus hors de `kadi.weather.__all__`) : exécution 100 % hors réseau (`0` appel `kadi._http`) et 100 % hors cache persistant (`0` accès `CacheStore`), génération déterministe bit à bit via `numpy.random.default_rng(...)` local sur graine entière `seed` (ou entropie fraîche `SeedSequence` exposée sur le fournisseur lorsque `seed=None`), respect des bornes physiques `FR-WE-22` et de la saisonnalité par zone (`south`/`centre`/`north`), provenance canonique `ProvenanceEntry(source="kadi-synthetic-weather", simulated=True, fetched_at_utc=...)`, propagation virale `simulated=True` sur tous les résultats et exports (`CC-05`), interdiction totale de déclenchement automatique après `SourceUnavailableError` (`CC-01`) et documentation explicite de ses limites (usage formation et démonstration uniquement, jamais décision réelle) (`CR-0006` / `DC-WE-04`, `QU-4-B`). | Tests de reproductibilité bit à bit à graine identique, divergence à graine distincte, absence de paramètre `simulated` sur `Weather(...)`, absence d'export dans `kadi.weather.__all__`, surveillance zéro réseau et zéro cache persistant, respect `FR-WE-22`, provenance `kadi-synthetic-weather`, propagation virale `simulated=True` et absence totale de bascule automatique après `SourceUnavailableError`. |
| FR-WE-74 | Le résultat de chaque méthode de la façade doit être un objet nommé (dataclass) dont les champs sont en anglais et typés. | Test de type et de champs. |

---

## 6. Module `kadi.market`

Économie des marchés agricoles. Dépend de `kadi.io`, `kadi.cache`, `kadi._http`, et de la météo uniquement à travers un `Protocol`.

### 6.1 Sous-module `market.prices`

| ID | Exigence | Critère de vérification |
|---|---|---|
| FR-MA-01 | Le client de prix doit récupérer l'historique d'une culture sur un marché depuis l'API HAPI HumData, pour une plage de dates. | Test avec transport simulé sur réponse de référence. |
| FR-MA-02 | Le client de prix doit lire l'identifiant d'application depuis la variable d'environnement `HAPI_APP_IDENTIFIER`, et lever `ConfigurationError` si elle est absente, sans utiliser de valeur par défaut. | Test avec variable absente. |
| FR-MA-03 | Le client de prix doit paginer les réponses jusqu'à épuisement, avec un nombre maximal de pages configurable. | Test avec trois pages simulées. |
| FR-MA-04 | Le client de prix doit lever `SourceUnavailableError` après épuisement des tentatives, sans retourner de données simulées par défaut. | Test d'injection de fautes. |
| FR-MA-05 | Le système doit retourner des données simulées seulement si `simulated=True` est passé explicitement. Les données sont alors déterministes et marquées `simulated=True`. | Test de reproductibilité et de marquage. |
| FR-MA-06 | `to_xof_per_kg` doit convertir un prix exprimé en XOF/tonne, XOF/sac, XOF/boisseau, XOF/tine, XOF/caisse, USD/kg ou EUR/kg vers XOF/kg, avec les facteurs de la table. | Test paramétré sur chaque unité. |
| FR-MA-07 | `to_xof_per_kg` doit lever `ValidationError` pour une unité absente de la table, ou pour une conversion de devise sans taux. | Test avec unité et taux absents. |
| FR-MA-08 | Les poids des contenants (sac, boisseau, tine, caisse) doivent être fournis par culture dans une table documentée. Pour une culture absente de la table, `to_xof_per_kg` doit lever `ValidationError`, et non utiliser un poids générique. | Test avec culture absente. |
| FR-MA-09 | `flag_anomalies` doit marquer les prix dont le score z dépasse un seuil donné, et ne jamais supprimer de ligne. | Test sur série avec valeur aberrante connue. |
| FR-MA-10 | `fill_gaps` doit combler les trous d'au plus 7 jours consécutifs par interpolation linéaire et laisser les autres trous vides. | Test paramétré sur trous de 7 et 8 jours. |
| FR-MA-11 | `seasonality` doit calculer douze indices mensuels (rapport entre le prix moyen du mois et le prix moyen de la période), et signaler les mois sans observation suffisante avec la valeur manquante. | Test sur série de référence. |
| FR-MA-12 | `seasonality` doit retourner la liste des mois de pic (indice ≥ 1,05) et des mois creux (indice ≤ 0,95). | Test paramétré sur bornes. |
| FR-MA-13 | `price_summary` doit retourner la médiane, le minimum, le maximum, la moyenne, le nombre d'observations et la proportion de données simulées. | Test sur série de référence. |

### 6.2 Sous-module `market.fx`

| ID | Exigence | Critère de vérification |
|---|---|---|
| FR-MA-20 | Le client de change doit récupérer les taux XOF/USD et XOF/EUR depuis l'API Frankfurter, avec un cache de 24 heures par défaut. | Test avec transport simulé et horloge contrôlée. |
| FR-MA-21 | Le client de change doit lever `SourceUnavailableError` si l'API est injoignable. Il ne doit pas utiliser de taux de repli. | Test d'injection de fautes. |
| FR-MA-22 | Le taux fixe UEMOA (1 EUR = 655,957 XOF) doit être une constante documentée, distincte du taux de marché, et utilisable à la place de l'API par argument explicite. | Test de la constante et du choix explicite. |

### 6.3 Sous-module `market.logistics`

| ID | Exigence | Critère de vérification |
|---|---|---|
| FR-MA-30 | `distance` doit calculer la distance routière entre deux localités connues de la table des marchés, par le service de routage configuré (HTTPS uniquement). | Test avec transport simulé sur réponse de référence. |
| FR-MA-31 | `distance` doit lever `SourceUnavailableError` si le géocodage ou le routage échoue. Il ne doit pas utiliser de distance par défaut. | Test d'injection de fautes ; vérification de l'absence de valeur de repli. |
| FR-MA-32 | `distance` doit mettre en cache les distances résolues, et le cache doit être persistant entre sessions. | Test de second appel sans réseau. |
| FR-MA-33 | Le client de géocodage et de routage doit respecter une limite de débit d'une requête par seconde, avec un objet de limitation propre à l'instance. | Test de temporisation avec horloge contrôlée. |
| FR-MA-34 | `fuel_price` doit lire le prix du carburant depuis l'argument explicite, puis la variable `KADI_FUEL_PRICE_XOF_L`, puis un fichier local de configuration. Aucune lecture distante à l'exécution. | Test de chaque niveau de priorité. |
| FR-MA-35 | `fuel_price` doit lever `ConfigurationError` si aucune source n'est fournie. Il ne doit pas utiliser de valeur par défaut. | Test sans aucune source. |
| FR-MA-36 | `cost` doit calculer le coût de transport total d'une tonne : coût fixe d'information, coût kilométrique (carburant et frais de contrôle), perte de qualité par culture. Chaque composante doit figurer dans le résultat. | Test de décomposition : somme des composantes égale au total. |
| FR-MA-37 | `cost` doit accepter un facteur routier et un facteur de perte de qualité fournis explicitement, et les utiliser à la place des valeurs par défaut lorsqu'ils sont donnés. | Test paramétré. |
| FR-MA-38 | Le coût de transport doit augmenter avec la distance, toutes choses égales par ailleurs. | Test de propriété avec `hypothesis`. |
| FR-MA-39 | `cost` doit accepter un objet météo conforme au `Protocol` `RainForecast` (exposant `rain_probability(days: int = 1) -> RainProbabilityResult` dont le champ `tomorrow: float` appartient à `[0.0, 1.0]`), et ajuster le facteur routier à cette probabilité de pluie. Si la prévision est absente ou indisponible, `SourceUnavailableError` ou `DataError` est levée sans repli silencieux. Sans objet météo (`weather=None`), le facteur vaut `1.0` et le résultat l'indique. | Test avec objet conforme, prévision absente et sans objet météo. |

### 6.4 Sous-module `market.advice`

| ID | Exigence | Critère de vérification |
|---|---|---|
| FR-MA-40 | `arbitrage` doit calculer le gain net d'un transfert de `tonnes` tonnes entre deux marchés : différence de prix × quantité − coût de transport, et le gain en pourcentage du capital engagé. | Test arithmétique sur valeurs connues. |
| FR-MA-41 | `arbitrage` doit recommander le transfert uniquement si le gain en pourcentage atteint le seuil configurable (10 % par défaut). | Test paramétré autour du seuil. |
| FR-MA-42 | `arbitrage` doit retourner `simulated`, `input_provenance` (liste des sources des prix et du coût) et `confidence`. | Test de structure et de contenu. |
| FR-MA-43 | `storage` doit comparer la vente immédiate et la vente différée après un horizon en mois, en déduisant le coût de stockage par tonne et par mois, le coût d'opportunité et une pénalité de risque. Chaque paramètre doit être explicite avec sa valeur par défaut documentée. | Test sur valeurs connues ; test de chaque paramètre. |
| FR-MA-44 | `storage` doit utiliser la prévision de prix sur l'horizon demandé. Si la prévision est insuffisante, il doit lever `DataError`, et non appliquer une hausse forfaitaire. | Test avec historique trop court. |
| FR-MA-45 | `portfolio` doit répartir une surface entre cultures pour maximiser le revenu attendu, sous les contraintes : surface totale, part maximale par culture, rendements et prix fournis. | Test de propriété : somme des surfaces ≤ surface disponible ; chaque part ≤ plafond. |
| FR-MA-46 | `portfolio` doit ajuster les rendements selon la sévérité de la sécheresse, avec des coefficients documentés et passés en paramètres. | Test paramétré sur chaque sévérité. |
| FR-MA-47 | `portfolio` doit lever `ValidationError` si aucune culture n'a de prix fourni, et ne doit pas utiliser de revenu forfaitaire par hectare. | Test sans prix. |
| FR-MA-48 | `portfolio` doit retourner `simulated`, `input_provenance` et `confidence`, et une `confidence` plafonnée à 0,3 lorsque les rendements sont ceux de référence et non mesurés. | Test de structure et de plafond. |

### 6.5 Sous-module `market.forecast` (expérimental)

| ID | Exigence | Critère de vérification |
|---|---|---|
| FR-MA-50 | `forecast` doit produire une prévision de prix à un horizon donné en jours, avec un intervalle à 90 % ou 95 %, à partir d'un historique réel. | Test sur série de référence. |
| FR-MA-51 | `forecast` doit lever `DataError` si l'historique compte moins de 20 observations. Il ne doit pas produire de prévision de repli. | Test avec historique court. |
| FR-MA-52 | `forecast` doit retourner le RMSE mesuré par validation croisée temporelle, et `None` si le calcul est impossible. | Test sur série de référence. |
| FR-MA-53 | Le résultat de `forecast` doit porter la mention `experimental=True` et une `confidence` plafonnée à 0,85. | Test de structure. |
| FR-MA-54 | `backtest` doit évaluer les prévisions sur fenêtres glissantes et retourner MAE, RMSE, MAPE et précision directionnelle par fenêtre. | Test sur série de référence avec métriques calculées à la main. |

### 6.6 Façade `Market`

| ID | Exigence | Critère de vérification |
|---|---|---|
| FR-MA-60 | `Market(lat, lon, location, weather=None, simulated=False)` doit valider la localité et ne déclencher aucun appel réseau ni lecture de fichier à la construction. | Test d'import et de construction avec surveillance réseau. |
| FR-MA-61 | La façade doit exposer `prices`, `arbitrage`, `storage`, `portfolio`, `forecast`, `backtest` et `logistics`, chacune documentée et testée. | Test de présence et de signature. |
| FR-MA-62 | `Market` doit accepter un objet météo uniquement s'il respecte le `Protocol` `RainForecast` (`rain_probability(days: int = 1) -> RainProbabilityResult` retournant un objet typé avec `tomorrow: float` dans `[0.0, 1.0]`). Un objet non conforme lève `ValidationError`. | Test avec objet conforme et non conforme. |
| FR-MA-63 | `Market` doit transmettre le paramètre `simulated` à tous ses sous-composants et propager le marquage dans tous les résultats. | Test croisé (CC-05). |
| FR-MA-64 | Le résultat de chaque méthode doit être un objet nommé (dataclass) aux champs anglais et typés. | Test de type et de champs. |

---

## 7. Fonctionnalités complémentaires entre modules

Ces fonctions combinent plusieurs modules. Elles sont définies ici car aucun module ne peut les porter seul.

| ID | Exigence | Modules concernés | Critère de vérification |
|---|---|---|---|
| FR-X-01 | Le système doit produire une fiche de localité regroupant pour une même localité : début et fin de saison, degrés-jours à date, indice SPI, et probabilité de pluie à 7 jours. | `weather` | Test de système sur UC2. |
| FR-X-02 | Le système doit produire un rapport de bilan hydrique sur une plage de dates avec, pour chaque culture demandée, le nombre de jours de stress au-delà d'un seuil. | `weather` | Test de système sur UC3. |
| FR-X-03 | Le système doit exécuter le flux complet de préparation d'une enquête de prix : lecture, nettoyage, validation, normalisation, écriture, avec rapport. | `io`, `processing` | Test de système sur UC1. |
| FR-X-04 | Le système doit fournir une fonction de décision de commercialisation qui combine prix, coût de transport ajusté à la météo, stockage et portefeuille, et retourne une recommandation unique avec toutes les provenances. | `market`, `weather` | Test de système sur UC4 et UC5. |
| FR-X-05 | Le système doit fournir un export de la fiche de localité et des résultats de décision au format CSV et JSON, avec les champs `simulated` et `input_provenance`. | `io`, `weather`, `market` | Test de contenu des fichiers exportés. |
| FR-X-06 | Le système doit pouvoir reconstruire un résultat à partir de sa provenance et des mêmes entrées (reproductibilité). | Tous | Test de reproductibilité : deux exécutions avec même entrée et même version donnent un résultat identique. |
| FR-X-07 | Le système doit exposer une fonction de vérification de cohérence entre localité et marché : distance entre les deux inférieure à un seuil configurable, sinon avertissement. | `weather`, `market` | Test avec marché éloigné. |

---

## 8. Décisions et points ouverts

| ID | Question | Proposition |
|---|---|---|
| DE-1 | Valeurs exactes de la zone d'étude (bornes du Bénin) | Approuvé mainteneur via `CR-0001` / `DC-WE-01` (`DE-1-A` : polygone national ADM0 UN SALB / HDX `cod-ab-ben`, `CRS84`, prédicat `covers` sans tampon ; suivi géomaticien optionnel en attente). |
| DE-2 | Seuils agro-climatiques (7,5° N, 9,0° N) | Approuvé mainteneur via `CR-0002` / `DC-WE-02` (`DE-2A-2` : `south -> bimodal`, `centre -> transitional`, `north -> unimodal` ; validation agronome/climatologue en suivi avant T5/T7). |
| DE-3 | Source de la table des cultures et des poids de contenants | Choisir une source unique (FAO ou INSAE), avec référence. |
| DE-4 | Format du fichier local de configuration du carburant | Proposer `fuel.toml` avec clés `price_xof_l` et `updated_on`. |
| DE-5 | Coefficients de perte de qualité par culture | Valeurs à valider par un spécialiste de la post-récolte. |
| DE-6 | Pondération prévision/Markov des probabilités de pluie | Valider le choix 70 %/30 % ou le remplacer par une valeur justifiée. |
| DE-7 | Recalibrage des paramètres de stockage et de portefeuille | Ces valeurs (3 200 XOF/t/mois, 1,5 %, 0,04, 0,7) doivent être justifiées ou remplacées par des données locales. |

---

## 9. Couverture et traçabilité

- Chaque exigence de ce document doit avoir au moins un test portant le marqueur correspondant (`@pytest.mark.requirement("<identifiant>")`).
- Les exigences qui ne sont pas rattachées à un cas d'utilisation spécifique de `USE-CASE.md` (notamment `io.json`, `io.netcdf`, `market.fx`, `CC-04`, `CC-12`) doivent être couvertes par des tests unitaires et d'intégration dédiés portant leur marqueur d'exigence.
- Un script de traçabilité (plan de refactorisation, section 10.6) vérifie qu'aucune exigence n'est orpheline.
- Toute exigence sans test à la fin de la phase concernée (section 11 du plan) bloque la fermeture de la phase.
- Toute modification d'exigence passe par une demande de changement (plan, section 10).

---

## 10. Les règles de qualité non négociables

|Contrôle | Seuil ou règle cible|
|---|---|
|Couverture io, processing, weather, market | ≥ 90 %|
|Couverture globale | ≥ 85 %|
|Mutation testing des formules | ≥ 70 %|
|Complexité cyclomatique | ≤ 10 par fonction|
|Docstrings de l'API publique | 100 %|
|Violations des couches | 0|
|Résultats de décision sans provenance | 0|
|Simulation implicite | 0|
|Entrées-sorties à l'import | 0|
|Secrets dans les journaux | 0|

---

## 11. Vue synthétique par module

| Module | Sous-modules | Nombre d'exigences |
|---|---|---|
| Transverses | CC | 15 |
| `kadi.io` | csv, excel, json, netcdf, api, fonctions transverses | 29 |
| `kadi.processing` | clean, validate, normalize, pipeline | 30 |
| `kadi.weather` | location, providers, series, season, growth, water, drought, façade | 50 |
| `kadi.market` | prices, fx, logistics, advice, forecast, façade | 45 |
| Complémentaires | FR-X | 7 |
| **Total** | | **176** |
