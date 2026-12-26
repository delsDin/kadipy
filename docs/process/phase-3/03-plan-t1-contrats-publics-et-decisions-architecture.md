# T1 — Plan de définition des contrats publics et des décisions d’architecture

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 |
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| Phase | 3 — `kadi.io` et `kadi.processing` |
| Tâche | T1 — Contrats publics et décisions d’architecture |
| Statut | Fusionné dans `refactor/v2.0.0` (PR #330, commit `34017a0` ; clarification Excel PR #332, commit `313d992`) |
| Environnement de référence | `.kadi_venv` |
| Plan parent | `01-plan-implementation-io-processing.md` |
| Tâche précédente | `02-plan-t0-audit-initial-et-caracterisation.md` |

> **Règle de T1 : décider et spécifier avant d’implémenter.** T1 transforme les exigences et les constats acceptés de T0 en contrats publics vérifiables. Elle peut modifier les spécifications, les documents d’architecture, les ADR et les matrices de traçabilité. Elle ne doit pas commencer l’implémentation fonctionnelle de `kadi.io` ou `kadi.processing`, ni supprimer les modules historiques.

---

## 1. Objectif

Définir les contrats publics et les décisions d’architecture nécessaires à la reconstruction de `kadi.io` et `kadi.processing`.

À la clôture de T1, les développeurs doivent pouvoir implémenter les lots T2 à T10 sans avoir à deviner :

1. les noms, signatures, paramètres, valeurs par défaut et types de retour de l’API publique ;
2. les responsabilités exactes de `kadi.io` et `kadi.processing`, ainsi que les dépendances autorisées entre couches ;
3. les modèles de résultats, de rapports et les catégories d’erreurs ;
4. les contrats des `DataFrame` : colonnes, types logiques, unités, index, valeurs manquantes, dates et coordonnées ;
5. la façon dont les opérations distantes accèdent au transport HTTP partagé sans violer la frontière d’import de `kadi.io` ;
6. la façon dont les pipelines utilisent le cache partagé et les données de provenance sans recréer un second système de cache ;
7. les dépendances optionnelles, leurs extras et le comportement attendu lorsqu’un extra manque ;
8. les sources, versions, licences et règles de mise à jour des référentiels de cultures et de marchés ;
9. les tests qui démontreront chaque contrat et chaque exigence.

**Résultat attendu :** un ensemble cohérent de spécifications approuvées, de décisions d’architecture traçables et d’une matrice exigences → contrats → tests. Aucune signature publique ne doit rester ambiguë pour le prochain lot qui en dépend.

## 2. Périmètre

### 2.1 Inclus

- Contrat public de `kadi.io` : CSV, Excel, JSON, NetCDF, API JSON HTTPS, `write`, `info`, `ping` et éventuelles fonctions auxiliaires explicitement justifiées.
- Contrat public de `kadi.processing` : nettoyage, validation, normalisation, référentiels et pipelines.
- Exports des packages et règle de stabilité de `__all__`.
- Types publics et modèles de résultats nécessaires aux exigences.
- Taxonomie des exceptions et correspondance entre erreurs de bas niveau et erreurs KadiPy.
- Contrats des données tabulaires et vocabulaire des unités.
- Architecture d’injection des dépendances HTTP et cache.
- Politique de chargement des extras et dépendances facultatives.
- Provenance et gouvernance des référentiels.
- ADR ou demandes de changement pour les décisions qui modifient les règles d’architecture approuvées.
- Matrice de traçabilité et plan de tests des contrats.

### 2.2 Hors périmètre

T1 ne doit pas :

- implémenter les lecteurs CSV, Excel, JSON, NetCDF ou API ;
- implémenter les fonctions de nettoyage, validation, normalisation ou pipeline ;
- migrer les consommateurs de `kadi.kidas` ou de l’ancien `kadi.io` ;
- supprimer `kadi.kidas`, `kadi._sources` ou les tests historiques ;
- réécrire les exemples et notebooks ;
- migrer ou désérialiser les anciens caches `pickle` ;
- introduire une garantie de compatibilité v1.x ;
- changer les formats de sérialisation déjà décidés pour `kadi.cache` ;
- décider la porte D6 (CHIRPS / périmètre géospatial) ou D7 (prévision expérimentale des marchés) ;
- inventer des données de référence, des taux de change ou des correspondances de cultures/marchés ;
- modifier les jeux de référence gelés ou leurs oracles sans demande de changement approuvée.

Une question qui dépasse T1 doit être documentée comme dépendance, réserve ou demande de changement, et ne doit pas être réglée implicitement dans le code.

## 3. Préconditions et règles de travail

### 3.1 Préconditions d’entrée

T1 commence lorsque :

- [x] le rapport T0 a été relu et accepté ;
- [x] le SHA de référence et la baseline sont enregistrés ;
- [x] les inventaires des modules et des consommateurs sont disponibles ;
- [x] les usages de `pickle` et les dépendances optionnelles ont été caractérisés ;
- [x] les comportements historiques à reprendre, réécrire, abandonner ou différer sont identifiés ;
- [x] les contradictions documentaires qui affectent les premiers lots sont listées.

Si T0 n’est pas encore accepté, T1 peut préparer les questions et les tableaux de décision, mais aucune signature ne doit être considérée comme approuvée sur la base d’une hypothèse non vérifiée.

### 3.2 Discipline de décision

Pour chaque sujet, consigner distinctement :

- **constat** : fait observé dans le dépôt ou une spécification ;
- **exigence** : comportement imposé par `EXIGENCE.md`, `USE-CASE.md` ou un contrat approuvé ;
- **option** : solution architecturale possible ;
- **décision** : option approuvée et autorité d’approbation ;
- **conséquence** : modules, dépendances, API, tests et documentation affectés.

Une proposition rédigée dans ce plan n’est pas une décision approuvée. Une décision qui modifie un ADR, la matrice des couches, les dépendances d’exécution ou un contrat normatif doit être enregistrée dans le format de gouvernance du dépôt.

### 3.3 Règles Git et de modification

- Travailler depuis `refactor/v2.0.0` ou une branche dédiée créée depuis sa tête validée.
- Enregistrer le SHA d’entrée de T1 et vérifier l’état Git avant de modifier les documents.
- Ne pas réécrire l’historique Git ni fusionner de branche dans le cadre de T1.
- Ne pas modifier le code de production pour rendre une proposition de contrat artificiellement vraie.
- Ne pas créer de fichiers de tests vides. Les cas de test peuvent être spécifiés dans la matrice avant leur implémentation.
- Les ADR doivent utiliser le prochain identifiant réellement disponible dans `docs/adr/` ; ne pas supposer un numéro.
- Respecter ADR-0006 : les contrats techniques, noms d’API, docstrings, commentaires et messages d’erreur sont en anglais. Le présent plan de pilotage est en français.

## 4. Références normatives à examiner

Avant de fixer un contrat, vérifier la version effectivement présente dans le dépôt des documents suivants :

1. `docs/specifications/REACTORISATION.md` — responsabilités et couches ;
2. `docs/specifications/EXIGENCE.md` — exigences `FR-IO-*`, `FR-DA-*` et `CC-*` ;
3. `docs/specifications/USE-CASE.md` — UC-1, UC-7 et UC-10 ;
4. `docs/specifications/DEMARCHE-REFACTORISATION.md` — séquence et critères de la Phase 3 ;
5. `docs/specifications/CORE-CONTRACTS.md` — exceptions, configuration, cache, HTTP et types partagés ;
6. ADR-0002 — décision relative à `kadi.io` ;
7. ADR-0003 — choix de `kadi.processing` plutôt que `kadi.data` ;
8. ADR-0004 — absence de garantie de compatibilité v1.x ;
9. ADR-0006 — langue des artefacts techniques ;
10. décision D-CACHE-01 et documentation de `kadi.cache` — Arrow IPC, JSON tabulaire de repli et comportement sans `pyarrow` ;
11. rapport T0 accepté, matrice ancien → cible et inventaire des consommateurs ;
12. `pyproject.toml`, lockfile, configuration pytest, mypy, Ruff, import-linter et workflows CI ;
13. `docs/audit/quality/module-migration-registry.json` et `module-migration-status.md`.

En cas de divergence, appliquer l’ordre de gouvernance du dépôt. Un ADR approuvé ne doit pas être contredit par une nouvelle signature ou une modification isolée de la spécification. Ouvrir une demande de changement si la règle approuvée doit évoluer.

## 5. Principes de conception à faire respecter

1. **API publique minimale.** N’exposer que les fonctions nécessaires aux exigences et cas d’utilisation ; les helpers restent privés.
2. **Signatures explicites.** Éviter `**kwargs` non documenté, paramètres positionnels ambigus et valeurs par défaut qui cachent une conversion ou un accès réseau.
3. **Séparation des couches.** `kadi.io` ne dépend d’aucun module interne `kadi.*`. `kadi.processing` consomme les interfaces publiques de `kadi.io` et les dépendances explicitement approuvées.
4. **Injection plutôt qu’import croisé.** Les ports nécessaires à un transport ou à un cache peuvent être définis localement, puis satisfaits par des adaptateurs hors de la couche qui doit rester indépendante.
5. **Fonctions de traitement non mutantes.** Les opérations de `kadi.processing` ne modifient pas le `DataFrame` reçu ; les alias de colonnes, index et objets mutables doivent être examinés dans le contrat.
6. **Unités explicites.** Aucune conversion implicite de masse, devise, coordonnées ou temps sans unité/source connue.
7. **Erreurs normalisées.** Les erreurs de bibliothèques tierces sont traduites à la frontière publique, en conservant une cause et un diagnostic sûr.
8. **Pas de repli silencieux.** Un extra absent, un format inconnu ou une donnée invalide produit le comportement d’erreur documenté.
9. **Import sans effet de bord.** Aucun accès au disque, réseau, environnement ou cache lors de l’import des modules.
10. **Pas de cache métier parallèle.** Le pipeline utilise le socle `kadi.cache` selon un port/adaptateur approuvé ; il ne réintroduit pas `kadi.kidas.cache`.
11. **Références versionnées.** Les tables de correspondance doivent avoir source, version, licence, date et procédure de mise à jour.
12. **Contrats testables.** Chaque règle normative doit pouvoir être vérifiée par un test isolé, de propriété, de sécurité ou d’intégration.

## 6. Déroulement détaillé de T1

### T1.0 — Confirmer les éléments d’entrée et préparer le registre des décisions

**Actions**

1. Lire le rapport T0 accepté et confirmer son SHA d’entrée.
2. Récupérer les matrices ancien → cible, consommateurs, exigences et usages de désérialisation.
3. Relever les décisions déjà approuvées et les questions ouvertes G1 à G5, D6 et D7.
4. Ouvrir un registre de décisions T1 avec un identifiant, une question, les exigences concernées, les options, le propriétaire, l’état et les lots bloqués.
5. Identifier les décisions qui doivent être prises avant T2, T3, etc., et celles qui peuvent rester limitées à un lot ultérieur.

**Livrable**

`docs/audit/phase-3/t1-decision-log.md` ou emplacement équivalent déjà utilisé dans le dépôt.

**Condition de sortie**

Chaque point ouvert possède un périmètre et un lot consommateur identifié. Aucune décision préexistante n’est réouverte sans motif documenté.

### T1.1 — Consolider les exigences et la traçabilité contractuelle

**Actions**

1. Extraire les exigences pertinentes de `EXIGENCE.md` : `FR-IO-01..52`, `FR-DA-01..44`, ainsi que les contrats communs `CC-*` applicables.
2. Relier les exigences aux cas d’utilisation UC-1, UC-7 et UC-10.
3. Pour chaque exigence, identifier le comportement observable, l’entrée, la sortie, les erreurs, les dépendances et les critères de test.
4. Relier les exigences aux symboles historiques inventoriés en T0, sans supposer que l’ancienne API doit être conservée.
5. Identifier les exigences ambiguës, contradictoires, sans propriétaire ou sans oracle suffisamment défini.
6. Marquer explicitement les exigences dont l’implémentation dépend de D6 ou D7.

**Table à produire**

| ID exigence | Comportement observable | API / contrat cible | Entrées et sorties | Erreurs | Dépendance / décision | Test probant prévu | Lot |
|---|---|---|---|---|---|---|---|

**Règles**

- Une exigence peut être couverte par plusieurs tests, mais chaque test doit prouver un comportement précis.
- Une fonction ne doit pas être créée uniquement parce qu’un ancien symbole existe.
- Toute exigence sans contrat testable reste ouverte et bloque uniquement le lot qui en dépend.

### T1.2 — Fixer la frontière des couches et les ports d’intégration

**Actions**

1. Formaliser le graphe de dépendances autorisé pour `kadi.io`, `kadi.processing`, `kadi.errors`, `kadi.cache`, `kadi._http` et `kadi._types`.
2. Confirmer que `kadi.io` peut utiliser la bibliothèque standard et les dépendances tierces approuvées, mais n’importe pas de module interne `kadi.*`.
3. Confirmer les dépendances de `kadi.processing` et la manière d’utiliser les interfaces publiques de `kadi.io`.
4. Identifier les ports locaux qui évitent une dépendance inversée, notamment le transport HTTP et le cache du pipeline.
5. Définir où résident les adaptateurs et la composition des dépendances ; ne pas inventer une couche de composition si elle n’existe pas sans l’approuver.
6. Ajouter ou mettre à jour les règles import-linter nécessaires pour rendre cette architecture exécutable.

**Artefact attendu**

Un diagramme de dépendances et une table autorisé/interdit, incluant les imports autorisés, les ports et le lieu de construction des adaptateurs.

**Décision de sortie**

Le graphe doit permettre de répondre, pour chaque import de production : « quelle couche est autorisée à dépendre de quelle autre couche, et pourquoi ? »

### T1.3 — Définir l’API publique de `kadi.io`

**Actions**

Pour chaque fonction publique, spécifier :

- nom exact et module d’exposition ;
- signature complète et annotations de types ;
- paramètres positionnels et keyword-only ;
- valeurs par défaut et valeurs autorisées ;
- chemins, URL, objets fichiers ou sources acceptés ;
- format d’entrée et de sortie ;
- encodage, séparateur, séparateur décimal, en-têtes et index ;
- comportement face aux fichiers absents, vides, corrompus ou partiellement invalides ;
- exceptions KadiPy et cause d’origine ;
- dépendances tierces requises et extra éventuel ;
- effets de bord permis, fermeture des ressources et limites mémoire ;
- comportement explicite de détection automatique et règles d’ambiguïté.

**Surfaces à spécifier**

| Surface | Exigences principales | Points contractuels à fermer |
|---|---|---|
| `read_csv` | `FR-IO-01..07` | auto-détection, priorité entre arguments et détection, encodages pris en charge, séparateurs, décimal, sélection des lignes, fichier vide et erreurs de parsing |
| `write` / écriture CSV | `FR-IO-08`, `FR-IO-50` | déduction du format par extension, format explicite, index, encodage UTF-8, écrasement et création du répertoire parent |
| `read_excel` | `FR-IO-10..14` | `.xlsx` et `.xls`, extra `xls`, feuilles, index, détection d’en-tête par feuille, cellules fusionnées et colonnes de propagation autorisées |
| écriture Excel | `FR-IO-15` | nom de feuille, règles de remplacement/ajout, limites du moteur et collisions de nom |
| `read_json` | `FR-IO-20..23` | liste ou objet racine, objet unique, aplatissement, séparateur point, listes imbriquées, clés absentes et nulles |
| écriture JSON | `FR-IO-22` | orientations supportées, types non sérialisables, valeurs manquantes et précision numérique |
| `read_netcdf` | `FR-IO-30..33` | moteur, dimensions et variables, sélection spatio-temporelle, CRS, ressources et extra ; dépend de G3 |
| `read_api` | `FR-IO-40..43` | HTTPS strict, paramètres, authentification, pagination éventuelle si exigée, conteneurs JSON, timeout/retry et erreurs sûres |
| `info` | `FR-IO-51` | formats inspectés, dimensions, taille, inspection sans chargement complet, résultat pour format inconnu |
| `ping` | `FR-IO-52` | sources locales et URL, booléen, timeout, auth, méthode réseau et absence d’exception pour source inaccessible |
| `__all__` | ADR et contrats d’API | symboles exportés, types publics et absence d’alias v1.x non approuvés |

**Décisions à documenter**

- Les lecteurs spécialisés (`read_csv`, `read_excel`, etc.) sont-ils les seuls lecteurs publics, ou existe-t-il un `read` générique ? Ne pas ajouter les deux sans exigence.
- `write` dispatchera-t-il uniquement selon l’extension, ou acceptera-t-il un format explicite ? Définir la priorité et l’erreur en cas de conflit extension/format.
- Les options propres à un format seront-elles exposées par fonctions spécialisées ou par un objet d’options typé ? Éviter un `**kwargs` non contrôlé.
- Les noms `list_sheets`, `get_sheets` ou autres doivent être choisis une seule fois et documentés.
- Les retours d’`info` doivent être typés et stables, sans inclure de champs calculés de manière coûteuse ou non déterministe.

**Condition de sortie**

Un appelant doit pouvoir utiliser l’API sans lire le code source et sans deviner une option spécifique à un moteur tiers.

### T1.4 — Définir l’API publique de `kadi.processing`

**Actions**

Pour chaque opération, décrire signature, colonnes, types, ordre d’exécution, politique de copie, résultat, rapport et erreurs.

| Surface | Exigences principales | Points contractuels à fermer |
|---|---|---|
| `drop_duplicates` | `FR-DA-01..02` | clés par défaut, `subset`, conservation de la première/dernière occurrence, index et comptage |
| `impute` | `FR-DA-03..04` | stratégies autorisées, colonnes admissibles, données entièrement manquantes, ordre temporel pour forward-fill et comportement de suppression |
| `drop_outliers` | `FR-DA-05..07` | IQR, z-score, MAD, seuils par défaut, population/statistique, lignes gardées/exclues, NaN et colonnes non numériques |
| `parse_dates` | `FR-DA-08` | formats, timezone de sortie UTC, valeurs non interprétables (`NaT`), date naïve et date ambiguë |
| `normalize_text` / `strip_chars` | `FR-DA-09..10` | Unicode, espaces, casse, caractères à retirer, colonnes et valeurs nulles |
| `clean` | `FR-DA-11` | configuration déclarative, ordre fixe, opérations activées, rapport, compteurs et comportement d’échec |
| `check_schema` | `FR-DA-20` | colonnes requises, types logiques, colonnes supplémentaires et conversions interdites |
| `check_ranges` | `FR-DA-21` | intervalles fermés, bornes inclusives, valeurs manquantes et valeurs hors domaine |
| `check_coordinates` | `FR-DA-22` | noms des colonnes, WGS84, bornes, détection de permutation et zone de référence |
| `check_unique` | `FR-DA-23` | clés simples/composites, nulls, lignes en doublon et index du rapport |
| `check_reference` | `FR-DA-24` | référence versionnée, normalisation préalable, politique d’éléments inconnus |
| `score` | `FR-DA-25` | pondérations 40/35/25, dénominateurs, absence de données et arrondis |
| `validate` | `FR-DA-26` | composition des contrôles, résultat `(ok, report)` ou type équivalent explicitement approuvé |
| `snake_case_columns` | `FR-DA-30` | normalisation ASCII, collisions, noms vides, colonnes dupliquées |
| `convert_units` | `FR-DA-31..32` | unités source/cible, facteur, unité de la colonne, précision et unités inconnues |
| `convert_currency` | `FR-DA-33` | taux fourni, sens du taux, devises, date de validité, taux nul/négatif et absence de réseau caché |
| référentiel cultures | `FR-DA-34` | source, version, licence, codes, alias, ambiguïtés et inconnus |
| référentiel marchés | `FR-DA-35` | identifiants, noms, variantes, coordonnées, provenance et inconnus |
| `add_geometry` | `FR-DA-36` | extra requis, CRS, ordre longitude/latitude, géométries incomplètes et type de retour |
| `Pipeline` | `FR-DA-40..44` | définition déclarative, ordre, validation, exécution, rapport, cache, fingerprint, erreur et sérialisation |

**Règles de conception**

- Les fonctions bas niveau doivent avoir une responsabilité unique et des paramètres explicites.
- `clean` et `validate` orchestrent des opérations identifiables ; leur logique ne doit pas dupliquer les fonctions unitaires.
- Le contrat de `validate` doit respecter le retour demandé par `FR-DA-26` ou obtenir une modification formelle avant de diverger.
- Le traitement des lignes exclues doit préserver assez d’information pour les expliquer et les rattacher au jeu d’entrée.
- Toute sortie tabulaire doit préciser si elle conserve l’index d’entrée, le réinitialise ou fournit un identifiant de ligne explicite.
- Les traitements ne doivent pas modifier l’objet reçu, ni ses colonnes ou structures mutables imbriquées de manière observable.

### T1.5 — Fixer les modèles de résultats et la taxonomie des erreurs

**Actions**

1. Examiner les classes réellement disponibles dans `kadi.errors` et leurs constructeurs ; ne pas supposer de champs qui n’existent pas.
2. Définir quels résultats méritent un type public dédié et lesquels peuvent rester des tuples ou valeurs simples.
3. Définir les champs, types, invariants et règles de sérialisation des rapports.
4. Définir si les modèles publics sont immuables, comment ils représentent les collections et comment ils exposent les détails sans exposer de secrets.
5. Définir à chaque frontière quelles exceptions tierces sont capturées et traduites.

**Modèles candidats à évaluer (ne pas créer systématiquement)**

| Modèle candidat | Besoin à couvrir | Questions à résoudre |
|---|---|---|
| `IOInfo` | `FR-IO-51` | format normalisé, taille, lignes/colonnes, feuille, métadonnées disponibles et champs facultatifs |
| `CleaningReport` | `FR-DA-02`, `FR-DA-06`, `FR-DA-11` | opérations, lignes supprimées/exclues, valeurs imputées, compteurs et provenance |
| `ValidationReport` | `FR-DA-20..26` | liste de contrôles, erreurs/avertissements, lignes et colonnes, score et version des règles |
| `CleaningResult` / `OutlierResult` | nettoyage | nécessité d’associer DataFrame transformé, lignes exclues et rapport sans tuple ambigu |
| `PipelineReport` / `PipelineResult` | `FR-DA-40..44` et UC-7 | étapes, durée si exigée, statuts, cache hit/miss, fingerprint, erreurs et sortie |

**Taxonomie minimale à spécifier**

| Exception | Utilisation attendue | Exemples à confirmer |
|---|---|---|
| `ValidationError` | argument, option, format ou paramètre public invalide | extension inconnue, séparateur interdit, index de feuille hors plage |
| `SourceUnavailableError` | source absente, inaccessible ou transport indisponible | fichier absent, URL inaccessible, délai dépassé |
| `ConfigurationError` | configuration ou dépendance optionnelle indisponible | extra requis non installé, configuration d’un moteur invalide |
| `DataError` | contenu présent mais inexploitable ou structurellement invalide | CSV malformé, JSON invalide, colonnes/dimensions incompatibles |

La classification doit être conforme aux classes et contrats déjà présents dans `kadi.errors`. Si une classe n’existe pas ou si son sens diffère, ouvrir une demande de changement au lieu de créer une exception parallèle.

**Règles d’erreur**

- Pas de `except Exception` qui masque le défaut ou renvoie une valeur neutre.
- Préserver la cause (`raise ... from exc`) lorsque cela ne révèle pas d’information sensible.
- Les messages sont en anglais, donnent le contexte utile et n’incluent jamais de jeton, cookie, mot de passe ou en-tête sensible.
- `ping` constitue une exception fonctionnelle à la règle générale d’erreur : pour une source inaccessible, son contrat retourne `False` plutôt que de propager l’erreur réseau.

### T1.6 — Définir les contrats tabulaires, les unités et la sémantique des valeurs

**Actions**

Rédiger un contrat commun applicable aux lecteurs et aux fonctions de traitement. Il doit préciser au minimum :

| Domaine | Décision à documenter |
|---|---|
| Colonnes | noms, casse, doublons, ordre, colonnes supplémentaires et collisions après normalisation |
| Types | types logiques attendus pour texte, entier, réel, booléen, date et géométrie ; tolérance aux types pandas/numpy |
| Index | conservation, réinitialisation, unicité et relation avec les lignes sources |
| Valeurs manquantes | traitement de `None`, `NaN`, `pd.NA`, `NaT`, chaînes vides et sentinelles spécifiques ; aucune équivalence implicite non documentée |
| Dates | timezone, interprétation des dates naïves, sortie UTC et erreurs converties en `NaT` selon `FR-DA-08` |
| Nombres | séparateur décimal, précision, arrondis, valeurs infinies et conversion de types |
| Masse | unités supportées : kg, tonne, gramme, livre, quintal et sacs de 50/80/100 kg selon les exigences |
| Devises | code monétaire, sens du taux, base/quote, date, source et absence de taux implicite |
| Coordonnées | longitude/latitude, WGS84 (`EPSG:4326`) si confirmé par le contrat, plages légales, permutation et CRS de sortie |
| Texte | Unicode, normalisation, espaces, translittération ASCII limitée à `snake_case_columns` si le contrat le confirme |
| Géométrie | CRS, type des objets, représentation des lignes incomplètes et extra requis |
| Mutation | absence de mutation des entrées et règle de copie des objets imbriqués |
| Ordre des lignes | stabilité, tri explicite ou absence de garantie ; aucune réorganisation silencieuse |

**Contrats spécifiques à fournir**

1. Un schéma de données de prix de marché utilisé par UC-1, avec unités et identifiants requis.
2. Un schéma des coordonnées/localisations utilisé par UC-10 et les validations spatiales.
3. Un contrat de date/temps commun aux lecteurs, parseurs et pipelines.
4. Un catalogue des unités de masse et des conversions autorisées, incluant la définition exacte du quintal et des sacs.
5. Un contrat de conversion monétaire qui exige un taux d’entrée explicite et identifie son sens.

Ne pas inventer les colonnes métier ou les unités absentes des documents normatifs. Les champs non définis doivent être décidés par le mainteneur ou rester explicitement non couverts.

### T1.7 — Résoudre l’architecture du transport HTTP (G1)

**Contexte**

Les contrats API (`FR-IO-40..43`) nécessitent HTTPS, timeout, retries et protection des secrets. Le socle `kadi._http` fournit le transport partagé, tandis que la frontière d’architecture impose que `kadi.io` n’importe aucun module interne `kadi.*`.

**Options à évaluer**

- **Option A — injection d’un port local à `kadi.io` :** définir un `Protocol` minimal dans `kadi.io` et injecter un client compatible dans `read_api` et les opérations réseau ; un adaptateur externe fournit `kadi._http.HttpClient`.
- **Option B — dépendance directe :** autoriser `kadi.io` à importer `kadi._http`, ce qui exige une modification formelle de la matrice des couches et des règles import-linter.
- **Option C — transport local :** implémenter un transport dans `kadi.io`, option à écarter sauf justification forte car elle dupliquerait timeout, retries, TLS et redaction.

**Travail attendu**

1. Vérifier le contrat réel de `HttpClient` dans le socle et le confronter à `FR-IO-40..43`.
2. Définir le protocole minimal nécessaire : méthode(s), type de requête, réponse, erreurs, timeout et headers sans exposer les secrets.
3. Décider si le client est obligatoire, optionnel avec factory injectée, ou fourni par une façade de composition.
4. Définir la responsabilité du `ping` URL et la façon de traiter authentification et erreurs.
5. Définir comment les tests substituent le transport sans mocker les fonctions internes de `kadi.io`.
6. Enregistrer G1 dans un ADR ou une demande de changement, puis adapter la matrice des couches et import-linter si nécessaire.

**Critère d’acceptation**

`kadi.io` ne contourne pas les contrôles du transport partagé, ne dépend pas directement d’un module interne interdit et permet des tests réseau entièrement déterministes.

### T1.8 — Résoudre le port de cache et la provenance du pipeline (G2)

**Contexte**

`FR-DA-44` exige un cache reproductible et une invalidation à la modification de la source. Le socle `kadi.cache` existe déjà ; `CORE-CONTRACTS.md` décrit également des types de provenance. La matrice actuelle limite cependant les dépendances de `kadi.processing`.

**Options à évaluer**

- **Option A — port injecté :** `kadi.processing` définit un protocole de cache et reçoit un adaptateur conforme ; la composition/adaptation relie ce port à `kadi.cache` et aux types partagés.
- **Option B — dépendance directe approuvée :** autoriser explicitement `kadi.processing` à dépendre de `kadi.cache` et, si nécessaire, de `kadi._types`.
- **Option C — cache indépendant :** à rejeter, sauf décision exceptionnelle, car cela dupliquerait le cache partagé et compliquerait invalidation et sécurité.

**Travail attendu**

1. Vérifier les méthodes, types, clés, TTL, erreurs et garanties réelles de `CacheStore`.
2. Définir le minimum du port de cache requis par `Pipeline`.
3. Définir la représentation versionnée de la provenance : source, fingerprint, paramètres de lecture, configuration des étapes et version de pipeline.
4. Définir la règle de fingerprinting des fichiers et URL : contenu ou métadonnées, paramètres pertinents, gestion d’une source distante non stable.
5. Définir précisément quand un cache hit est autorisé et quand une invalidation est obligatoire.
6. Définir la politique `on_error="continue"` de UC-7 : étapes exécutables après erreur, statut final, rapport et sortie partielle.
7. Définir où l’adaptateur est construit et comment il satisfait le port sans import inversé.
8. Enregistrer G2 et les éventuelles modifications de la matrice de dépendances.

**Décision de sérialisation déjà acquise**

Ne pas rouvrir D-CACHE-01 : Arrow IPC est utilisé lorsque `pyarrow` est disponible ; JSON `orient="table"` est le repli pour les données tabulaires lorsque `pyarrow` est absent ; JSON est utilisé pour les données non tabulaires. Un objet Arrow existant ne peut pas être lu sans `pyarrow` et doit produire `ConfigurationError` sans suppression. T1 doit seulement vérifier que le port/adaptateur du pipeline peut s’appuyer sur ce contrat.

**Critère d’acceptation**

Le pipeline n’implémente aucun mécanisme de cache concurrent, ses clés sont reproductibles, ses invalidations sont spécifiables et le cache partagé est utilisé via une dépendance approuvée.

### T1.9 — Résoudre le périmètre NetCDF et les dépendances optionnelles (G3)

**Contexte**

`FR-IO-30..33` décrivent la lecture NetCDF et un comportement en cas d’extra absent. Le manifeste actuel déclare `xarray` et `netCDF4` dans les dépendances de base et un extra `geospatial` comprenant `rioxarray` et `rasterio`. Le support `.xls` dispose d’un extra `xls`.

**Travail attendu**

1. Vérifier les usages réels des dépendances NetCDF/géospatiales relevés en T0, notamment hors `kadi.io`.
2. Construire une matrice : fonctionnalité → paquet → version/contrainte → groupe de dépendances → extra → comportement en absence.
3. Distinguer lecture NetCDF tabulaire, opérations géospatiales avancées et ingestion CHIRPS.
4. Examiner les conséquences de déplacer une dépendance de base vers un extra pour `weather`, `market`, les tests et l’installation standard.
5. Définir le nom exact de l’extra consommé par l’erreur `ConfigurationError` si la fonctionnalité est facultative.
6. Conserver l’extra `xls` et son nom exact, sauf demande de changement approuvée.
7. Définir les tests d’import sans extra et les tests de fonctionnalité avec extra.
8. Documenter explicitement les lots bloqués tant que G3 n’est pas accepté.

**Limite importante**

G3 porte sur les dépendances de lecture NetCDF et la cohérence de `pyproject.toml`. Cette décision ne ferme pas D6, ne valide pas CHIRPS et ne tranche pas l’architecture géospatiale complète des phases ultérieures.

**Critère d’acceptation**

L’installation minimale, les extras et les erreurs d’absence de dépendance sont cohérents entre code, documentation, lockfile et CI. L’import de `kadi.io` fonctionne sans charger inutilement les moteurs optionnels.

### T1.10 — Résoudre la gouvernance des référentiels (G4)

**Travail attendu**

Pour les cultures et les marchés, déterminer :

- source primaire et organisme producteur ;
- source secondaire éventuelle et règle de résolution des conflits ;
- identifiants canoniques et espaces de noms ;
- noms officiels, alias et variantes orthographiques ;
- couverture géographique ;
- version ou date de publication ;
- licence et droit de redistribution dans le paquet ;
- provenance de chaque valeur et coordonnées ;
- processus de mise à jour, validation et revue ;
- traitement des valeurs inconnues ou ambiguës.

**Règles**

- Ne pas fusionner deux référentiels en perdant la provenance.
- Ne pas déduire un code FAO, INSAE ou un identifiant de marché par similarité textuelle sans règle déterministe approuvée.
- Les correspondances ambiguës doivent produire le comportement contractuel défini (erreur, avertissement ou valeur manquante), jamais une sélection silencieuse.
- Ne pas intégrer de coordonnées sans source et système de référence identifiés.
- Si la source ou la licence ne peut être confirmée, laisser le référentiel bloqué et isoler les fonctions génériques de normalisation qui peuvent être développées indépendamment.

**Livrable**

Fiche de provenance et schéma versionné pour chaque référentiel approuvé, ainsi qu’une décision documentée sur les sources non retenues.

### T1.11 — Définir le contrat de Pipeline et de reproductibilité

Cette tâche consolide les décisions de G2 et les exigences `FR-DA-40..44`.

**Points à spécifier**

1. Structure déclarative du pipeline : identifiant, version, liste ordonnée d’étapes et paramètres typés.
2. Contrat d’une étape : entrée/sortie, nom stable, paramètres sérialisables, validation et erreur.
3. Ordre d’exécution : l’ordre déclaré est conservé ; aucune réorganisation implicite.
4. Reproductibilité : mêmes source, fingerprint, configuration et versions de contrat donnent une même identité de résultat, sous les limites explicitement documentées.
5. Fingerprint : données source, paramètres d’ingestion, configuration normalisée, versions des étapes et référentiels consommés.
6. Cache : clé, hit/miss, invalidation, écriture atomique si exigée par le cache partagé, et comportement en cas de cache corrompu.
7. Erreurs : mode fail-fast par défaut à confirmer, `on_error="continue"` de UC-7, étapes dépendantes d’une étape en échec et rapport final.
8. Secrets : aucun jeton, cookie ou donnée sensible dans la configuration sérialisée, le fingerprint, les logs ou le rapport.
9. Rapport : étapes exécutées/ignorées/en échec, cause sûre, cache hit/miss, provenance et sortie disponible.
10. Sérialisation : configuration déclarative uniquement ; aucun `pickle`, aucun objet Python arbitraire ni import dynamique depuis une chaîne non approuvée.

**Tests contractuels nécessaires**

- sérialisation/désérialisation déterministe de la configuration déclarative ;
- changement d’un paramètre pertinent ⇒ fingerprint différent ;
- modification de la source ⇒ invalidation du cache ;
- identités inchangées ⇒ cache hit ;
- secret injecté ⇒ absence dans les logs, rapports et clés lisibles ;
- étape en échec avec `continue` ⇒ état et comportement des étapes suivantes définis ;
- configuration invalide ⇒ exception KadiPy attendue.

### T1.12 — Formaliser la stratégie de tests et la matrice de traçabilité

**Organisation retenue : catégorie de test, puis module.**

```text
tests/
├── unit/
│   ├── io/
│   └── processing/
├── property/
│   ├── io/
│   └── processing/
├── security/
│   ├── io/
│   └── processing/
├── integrations/
│   └── io_processing/
└── reference/
```

**Règles**

- `tests/unit/io/` : tests isolés de chaque lecteur, écrivain, `info`, `ping` et dispatch.
- `tests/unit/processing/` : fonctions pures, rapports, validateurs, normalisateurs et étapes de pipeline.
- `tests/property/<module>/` : invariants généralisables avec Hypothesis, lorsque la propriété apporte une preuve distincte.
- `tests/security/<module>/` : tests propres aux surfaces concernées ; le scan global de désérialisation reste au niveau `tests/security/`.
- `tests/integrations/io_processing/` : UC-1, UC-7 et UC-10, car ils traversent les deux modules.
- `tests/reference/` : jeux et oracles gelés, sans modification non approuvée.
- Pas de dossier vide ; ne pas créer `tests/units/`, `tests/io/` ou `tests/processing/` à la racine.
- Conserver `tests/test_kidas/` jusqu’à ce que les tests de remplacement existent et couvrent les comportements retenus.

**Matrice à finaliser**

| Exigence | Module / symbole public | Type de test | Cas nominal | Cas limite / erreur | Marqueur / référence | Lot |
|---|---|---|---|---|---|---|

Les noms de marqueurs doivent correspondre à la convention existante dans le dépôt. Ne pas inventer de nouveaux marqueurs si les marqueurs `FR-IO-*`, `FR-DA-*` ou `CC-*` répondent déjà au besoin.

**Qualités des tests**

- Une fonction pure est testée avec des entrées réelles, sans mocker ses propres helpers internes.
- Le réseau, le filesystem et l’horloge sont contrôlés aux frontières.
- Les tests d’absence d’extra tournent dans un environnement où l’extra est réellement absent.
- Les tests d’import vérifient l’absence d’accès disque/réseau/configuration non sollicité.
- Les tests de mutation vérifient que l’entrée et les objets pertinents ne sont pas altérés.

### T1.13 — Mettre à jour la documentation normative et les garde-fous automatisés

**Actions**

1. Créer ou mettre à jour les contrats `kadi.io` et `kadi.processing` dans le répertoire de spécifications adopté par le dépôt.
2. Ajouter les contrats tabulaires et le catalogue des unités.
3. Ajouter ou mettre à jour les ADR G1 à G5, en suivant le numéro disponible.
4. Mettre à jour `REACTORISATION.md` et `CORE-CONTRACTS.md` uniquement si une décision approuvée modifie les couches ou les responsabilités.
5. Compléter la matrice exigences/tests et les liens vers UC-1, UC-7 et UC-10.
6. Mettre à jour les règles import-linter, mypy ou le périmètre qualité seulement si la décision change le graphe ou les modules concernés.
7. Vérifier la cohérence du registre de migration : les statuts restent `in_progress` tant que la qualité n’est pas validée.
8. Ne pas annoncer `quality_validated` ou `integrated` à l’issue de T1 : aucun module n’est encore implémenté et validé.

**Livrable**

Une documentation normative unique, avec liens entre exigences, ADR, contrats, tests et lots d’implémentation.

## 7. Contrats transverses à figer avant T2

Les éléments suivants doivent être approuvés avant le démarrage du lot qui en dépend.

### 7.1 Conventions communes d’API

- Nommer les fonctions publiques en anglais et utiliser des types explicites.
- Préférer des paramètres keyword-only lorsqu’un appel positionnel serait ambigu.
- Indiquer les valeurs par défaut dans la signature et la documentation.
- Définir les chaînes acceptées comme enums/`Literal` lorsque le domaine est fermé.
- Définir si `PathLike` et les objets fichiers sont acceptés ; ne pas promettre un support non testé.
- Interdire les `**kwargs` génériques non documentés.
- Documenter les opérations qui peuvent écraser un fichier, créer un dossier ou effectuer une requête réseau.
- N’exposer aucun symbole simplement pour préserver une importation v1.x.

### 7.2 Conventions de chemins et de ressources

Définir une politique uniforme concernant chemins relatifs, chemins absolus, URL, objets fichiers, fermeture des handles, encodage des chemins et erreurs de permission. Préciser si les lecteurs acceptent les flux non seekable ou si seul un chemin local/URL est garanti.

### 7.3 Conventions de résultats

Pour chaque résultat public, préciser :

- type exact ;
- champs obligatoires et facultatifs ;
- ordre et stabilité des collections ;
- valeur en cas de résultat vide ;
- possibilité de sérialisation ;
- relation avec l’objet d’entrée ;
- compatibilité/version du schéma si le résultat est persistant.

Éviter les dictionnaires non typés lorsque le résultat constitue un contrat public durable.

### 7.4 Conventions d’erreurs

Documenter les erreurs par fonction, avec argument invalide ou ressource fautive lorsque les classes disponibles le permettent. Définir la frontière de traduction des erreurs tierces et les erreurs que `ping` absorbe volontairement.

### 7.5 Conventions numériques et temporelles

Préciser précision, arrondis, tolérance de comparaison, division par zéro, infinis, timezone, dates naïves et dates ambiguës. Aucune conversion monétaire ou physique ne doit dépendre d’une source implicite.

## 8. Registre des décisions G1 à G5

Cette table sert au suivi. Les options doivent être arbitrées avec les documents et l’état réel du dépôt ; les formulations proposées ci-dessous ne constituent pas des décisions déjà prises.

| ID | Sujet | Décision attendue | Lot(s) bloqué(s) si ouvert | Preuve de clôture |
|---|---|---|---|---|
| G1 | Transport HTTP de `kadi.io` | Port injecté, dépendance directe formellement autorisée ou autre option approuvée ; contrat du client et du `ping` | T6, puis UC-7 si API | ADR + matrice des couches + test de conformité du transport |
| G2 | Cache et provenance de `Pipeline` | Port/adaptateur ou dépendance directe approuvée ; fingerprint, invalidation, `on_error` | T10 et UC-7 | ADR + contrat pipeline/cache + tests d’invalidation |
| G3 | NetCDF et extras | Paquets requis, extra exact, installation minimale et erreurs d’absence | T5 | ADR/DC + `pyproject.toml`/lockfile cohérents + tests avec/sans extra |
| G4 | Référentiels cultures et marchés | Sources, identifiants, versions, licences, provenance et inconnus | Partie référentiels de T9 | Fiches de provenance + tables versionnées + revue des mappings |
| G5 | Contrats `DataFrame` et unités | Colonnes, types, index, nulls, dates, unités, CRS, mutation et arrondis | T2 à T10 selon contrat | Document de données approuvé + schémas/fixtures contractuels |

### 8.1 Règle de granularité des décisions

Une décision peut être clôturée pour un sous-périmètre tout en laissant un autre sous-périmètre ouvert. Exemple : le contrat CSV n’a pas à attendre la validation du référentiel des marchés. Le registre doit indiquer précisément la portée approuvée et les lots autorisés à démarrer.

### 8.2 Portes non résolues D6 et D7

- **D6 — CHIRPS / géospatial :** reste ouverte. T1 peut documenter les interfaces et dépendances nécessaires à la lecture NetCDF générique, mais ne décide ni l’adoption de CHIRPS ni le périmètre final du support géospatial.
- **D7 — prévision expérimentale des marchés :** reste ouverte et hors contrat de T1, sauf si un élément du rapport T0 révèle une dépendance réelle de l’API `processing` ; dans ce cas, isoler la dépendance sans adopter la fonctionnalité expérimentale.

## 9. Livrables de T1

Les chemins exacts doivent suivre l’organisation existante dans le dépôt. Les chemins proposés ci-dessous sont des cibles à confirmer avant création.

1. **Registre de décisions T1** — `docs/audit/phase-3/t1-decision-log.md`.
2. **Contrat public I/O** — `docs/specifications/contracts/io-contracts.md` ou emplacement équivalent.
3. **Contrat public Processing** — `docs/specifications/contracts/processing-contracts.md`.
4. **Contrats de données tabulaires** — `docs/specifications/contracts/dataframe-contracts.md`.
5. **Catalogue des unités et conversions** — `docs/specifications/contracts/units-and-currencies.md`.
6. **Contrat de pipeline et cache** — inclus dans `processing-contracts.md` ou fichier séparé si le volume le justifie.
7. **Fiches de provenance des référentiels** — une fiche par référentiel retenu ; aucun dataset n’est intégré sans licence et source vérifiées.
8. **ADR / demandes de changement** — G1 à G5, avec le numéro réellement disponible et les approbations nécessaires.
9. **Diagramme des dépendances** — architecture cible et ports/adaptateurs.
10. **Matrice exigences → contrats → tests** — reliée aux marqueurs et aux UC.
11. **Mise à jour normative** — `REACTORISATION.md`, `CORE-CONTRACTS.md`, registre et statut uniquement lorsque justifié par une décision approuvée.
12. **Rapport de clôture T1** — section 14 du présent document complétée.

Un livrable ne doit pas être rempli avec des décisions fictives pour donner l’impression que T1 est complet. Un point bloqué doit apparaître explicitement comme tel.

## 10. Critères d’acceptation de T1

T1 est terminé lorsque tous les critères applicables sont démontrés :

- [x] Le rapport T0 accepté et son SHA sont référencés.
- [x] Chaque exigence `FR-IO-*` et `FR-DA-*` du périmètre possède une description de comportement observable ou une réserve justifiée.
- [x] Les signatures publiques de `kadi.io` sont spécifiées, avec paramètres, valeurs par défaut, types de retour et erreurs.
- [x] Les signatures publiques de `kadi.processing` sont spécifiées, avec entrées, sorties, rapports et règles de mutation.
- [x] Les exports publics et le contenu prévu de `__all__` sont définis ; aucun shim v1.x n’est ajouté par défaut.
- [x] Les modèles de résultat sont justifiés par les besoins et leurs champs sont documentés.
- [x] La taxonomie des erreurs respecte les classes réellement disponibles dans `kadi.errors`.
- [x] Les contrats des `DataFrame` couvrent colonnes, types, index, nulls, dates, unités, devises, coordonnées, ordre et mutation.
- [x] Le graphe des couches et les ports/adaptateurs sont documentés et acceptés.
- [x] G1 est résolu pour le lot API ou explicitement déclaré bloquant pour T6.
- [x] G2 est résolu pour le pipeline ou explicitement déclaré bloquant pour T10.
- [x] G3 définit les dépendances/extras ou bloque explicitement T5 sans bloquer les lots indépendants.
- [x] G4 identifie des sources vérifiables et des licences, ou laisse les référentiels bloqués sans données inventées.
- [x] G5 dispose d’un contrat de données approuvé pour les premiers lots.
- [x] D6 et D7 restent explicitement ouverts ; aucune décision non autorisée n’est prise.
- [x] Le contrat de Pipeline couvre fingerprint, invalidation, configuration déclarative, secrets et `on_error`.
- [x] La matrice exigences → contrats → tests est complète pour le périmètre autorisé.
- [x] L’organisation des tests est fixée selon catégorie puis module ; aucun répertoire vide n’est créé.
- [x] Les règles import-linter et qualité reflètent les décisions approuvées, sans désactiver de garde-fou.
- [x] Les documents normatifs, ADR, matrice de dépendances et registre de migration ne se contredisent pas.
- [x] Aucun code fonctionnel de `kadi.io` ou `kadi.processing` n’a été implémenté comme partie cachée de T1.
- [x] Les réserves, propriétaires, lots bloqués et conditions de résolution sont consignés.

**T1 ne valide pas la qualité logicielle de `kadi.io` ou `kadi.processing`.** Elle valide que leur conception est suffisamment spécifiée et approuvée pour autoriser les lots d’implémentation concernés.

## 11. Risques et mesures de maîtrise

| Risque | Conséquence | Mesure de maîtrise |
|---|---|---|
| Contrat public trop large | API difficile à maintenir et surface de test excessive | Exposer uniquement les exigences nécessaires ; justifier chaque symbole |
| Signature fixée sur l’ancienne API | Reproduction de défauts ou de choix v1 non pertinents | Exiger un lien vers une exigence ou un cas d’utilisation |
| Dépendance `io` → `_http` introduite par commodité | Violation de l’architecture en couches | Port local et adaptateur, ou ADR de modification formelle |
| Cache pipeline parallèle | Incohérence avec `kadi.cache` et duplication des responsabilités | Réutiliser le contrat partagé, pas le mécanisme pickle historique |
| Fingerprint insuffisant | Résultats périmés malgré cache hit | Spécifier les entrées qui déterminent réellement le résultat et tester l’invalidation |
| Référentiel sans provenance/licence | Données non vérifiables ou redistribution interdite | Bloquer l’intégration tant que la provenance n’est pas confirmée |
| Contrat DataFrame implicite | Divergences pandas, conversions ou oracles non reproductibles | Définir types logiques, nulls, unités, index et règles de conversion |
| Optional extra ambigu | Installation standard fragile et erreurs trompeuses | Matrice dépendance/extra et tests dans les deux environnements |
| G1–G5 traités comme tous bloquants | Retard inutile des lots indépendants | Gérer les portes par lot et par sous-périmètre |
| Test plan sans marqueurs existants | Traçabilité CI fausse | Réutiliser les marqueurs réellement configurés dans le dépôt |
| Contradiction entre ADR et spécification | Implémentation non conforme à la gouvernance | Une source normative et une demande de changement par écart |

## 12. Découpage recommandé de la PR T1

Une PR dédiée est recommandée pour rendre les contrats révisables indépendamment du code.

### Inclus

- registre des décisions et état des portes G1 à G5 ;
- spécifications publiques I/O et Processing ;
- contrats `DataFrame`, unités et rapports ;
- ADR ou demandes de changement approuvées ;
- matrice exigences → contrats → tests ;
- diagramme des couches et règles import-linter, si approuvés ;
- mises à jour des documents normatifs et du suivi qualité rendues nécessaires par les décisions.

### Exclus

- implémentation des fonctions publiques ;
- migration des consommateurs ;
- suppression des sources historiques ;
- changement des dépendances sans décision approuvée ;
- création de datasets de référence non validés ;
- tests d’implémentation v2 sans code correspondant ;
- changement des seuils de qualité ou désactivation des checks CI.

### Revue de la PR

Les reviewers doivent vérifier :

1. que chaque contrat est traçable à une exigence ;
2. que les signatures et types de retour sont cohérents entre les documents ;
3. que le graphe de dépendances ne crée aucune dépendance inversée ;
4. que les exceptions sont alignées sur `kadi.errors` ;
5. que les unités et référentiels sont sourcés ;
6. que la réutilisation de `kadi.cache` ne rouvre pas le débat de sérialisation ;
7. que D6 et D7 restent ouverts ;
8. que les lots T2 à T10 peuvent démarrer avec des décisions explicites et sans hypothèse cachée.

## 13. Passage aux lots T2 à T10

Le passage est évalué par lot, et non comme un verrou unique pour toute la Phase 3.

| Lot suivant | Décisions minimales requises avant démarrage |
|---|---|
| T2 — CSV | signature CSV, encodage, séparateur, décimal, lignes, erreurs et contrat DataFrame de base |
| T3 — Excel | signature Excel, moteurs, extra `xls`, feuilles, en-têtes et cellules fusionnées |
| T4 — JSON | racines acceptées, aplatissement, orientations d’écriture, nulls et types |
| T5 — NetCDF | G3 accepté, modèle tabulaire/spatial et extra exact ; D6 n’est pas implicitement clos |
| T6 — API et générique | G1 accepté, sécurité HTTPS, authentification, erreurs, `write`, `info` et `ping` |
| T7 — Cleaning | G5 accepté pour les données concernées, sémantique des NaN, rapports et non-mutation |
| T8 — Validation | schémas, types, plages, coordonnées, unicité, références et score spécifiés |
| T9 — Normalize / crops | unités et conversions acceptées ; G4 accepté pour chaque référentiel utilisé ; extra géométrique déterminé |
| T10 — Pipeline | G2 accepté, configuration déclarative, fingerprint, cache, invalidation, erreurs et secrets spécifiés |

Un lot indépendant peut commencer si ses contrats sont approuvés, même si une autre porte reste ouverte. Toute dépendance commune non résolue doit être déclarée bloquante pour le lot concerné.

## 14. Fiche de clôture T1 (fusionné dans `refactor/v2.0.0`, PR #330)

**Statut actuel :** Fusionné dans `refactor/v2.0.0` (PR #330, commit `34017a0bcb744d383931cf13c67dda8f18019cb2` ; clarification Excel PR #332, commit `313d99280651b2a990eae3250ff8db1738be989d`).

| Élément | Résultat / preuve |
|---|---|
| SHA de départ | `40e18f57cf497bd3fcd33437b1754a9a493451c6` (`refactor/v2.0.0`, post-PR #329) |
| Référence du rapport T0 accepté | `docs/audit/phase-3/t0-audit-initial.md` (accepté via PR #329) |
| PR T1 | À ouvrir depuis `docs/phase3-t1-contracts` vers `refactor/v2.0.0` |
| Registre des décisions | `docs/audit/phase-3/t1-decision-log.md` (section 1) |
| Matrice exigences → contrats → tests | `docs/audit/phase-3/t1-decision-log.md` (section 3) |
| Contrat public `kadi.io` | `docs/specifications/contracts/io-contracts.md` |
| Contrat public `kadi.processing` | `docs/specifications/contracts/processing-contracts.md` |
| Exports et `__all__` | Définis dans `io-contracts.md` (section 1.2) et `processing-contracts.md` (section 1.2) ; zéro shim v1.x (`ADR-0004`) |
| Modèles de résultats et rapports | `IOInfo`, `CleaningReport`, `OutlierResult`, `CheckResult`, `QualityScore`, `ValidationReport`, `StepReport`, `PipelineReport`, `PipelineResult` (dataclasses figés) |
| Taxonomie des erreurs | Alignée sur `kadi.errors` (`ValidationError`, `SourceUnavailableError`, `ConfigurationError`, `DataError`), documentée dans `io-contracts.md` et `processing-contracts.md` |
| Contrats DataFrame | `docs/specifications/contracts/dataframe-contracts.md` (types logiques, index, nulls, UTC, précision, WGS84, non-mutation, cas DataFrame vide, schémas UC-1 et UC-10) |
| Catalogue des unités / devises / coordonnées | `docs/specifications/contracts/units-and-currencies.md` + `dataframe-contracts.md` section 2.7 |
| Graphe des couches et import-linter | `docs/audit/phase-3/t1-decision-log.md` (section 2) ; contrats `import-linter` existants préservés, extensions planifiées pour T2 et T7 |
| G1 — HTTP | **Accepted** (Option A) : `docs/adr/ADR-0007-io-http-requester-protocol.md` |
| G2 — cache / provenance | **Accepted** (Option A) : `docs/adr/ADR-0008-processing-pipeline-cache-port.md` (`D-CACHE-01` inchangée) |
| G3 — NetCDF / extras | **Accepted** (Option B) : `docs/adr/ADR-0009-netcdf-and-optional-extras-phase3.md` (`pyproject.toml` et `uv.lock` inchangés en Phase 3) |
| G4 — référentiels | **Open (partiel, Option A approuvée)** : unités SI/masse (`FR-DA-31`) et devises à taux explicite (`FR-DA-33`) figées ; tables natives cultures/marchés (`FR-DA-34`, `FR-DA-35`) bloquées en attente de provenance/licence vérifiées |
| G5 — données tabulaires | **Accepted** : API purement fonctionnelle et non mutante documentée dans les 4 fichiers de `docs/specifications/contracts/` |
| D6 — CHIRPS / géospatial | **Open** (gate Phase 4, non tranchée en T1) |
| D7 — prévision expérimentale | **Open** (gate Phase 5, non tranchée en T1) |
| ADR / demandes de changement | `ADR-0007`, `ADR-0008`, `ADR-0009` + mise à jour de `docs/adr/README.md` |
| Mise à jour des spécifications normatives | Contrats ajoutés dans `docs/specifications/contracts/` ; `module-migration-registry.json` volontairement conservé intact jusqu'à T2 (`kadi.io`) et T7 (`kadi.processing`) pour préserver le garde-fou CI |
| Lots autorisés à démarrer | `T2`, `T3`, `T4`, `T5`, `T6`, `T7`, `T8`, `T9` (partie générique : `snake_case_columns`, `convert_units`, `convert_currency`, `add_geometry`, `to_crop_code`/`to_market` avec table injectée), `T10` (après fusion de la PR T1) |
| Lots bloqués et motifs | Partie « tables natives cultures et marchés » de `T9` (`kadi/processing/crops.py`), bloquée sur `G4` / `DE-3` faute de source primaire et licence validées |
| Réserves / responsables / échéances | `G4` / `DE-3` (mainteneur + agronome, avant intégration des tables natives en T9) ; `DE-1` (mainteneur + agronome, paramétrée en T8, avant Phase 4) ; `D6` (avant Phase 4) ; `D7` (avant Phase 5) ; alignement `tests/integrations/` dans `scripts/ci_detect_quality_scope.py` (en T10) |
| Approbation du mainteneur | Décisions G1-G5 approuvées le 2026-12-20 ; PR #330 (`34017a0`) et PR #332 (`313d992`) fusionnées dans `refactor/v2.0.0` |

**T1 ne sera déclarée terminée qu’après revue et acceptation des contrats et décisions applicables.** Un point explicitement bloquant peut rester ouvert uniquement si les lots qui en dépendent sont identifiés et ne démarrent pas prématurément.
