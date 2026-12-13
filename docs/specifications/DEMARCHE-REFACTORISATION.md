# KadiPy 2.0 — Démarche de refactorisation

| Champ | Valeur |
|---|---|
| Projet | KadiPy |
| Version source | v1.2.2 |
| Version cible | v2.0.0 |
| Type de démarche | Réécriture architecturale majeure |
| Statut | Proposition de démarche, à approuver |
| Documents de référence | `REACTORISATION.md`, `EXIGENCE.md`, `USE-CASE.md` |
| Référentiel qualité | ISO/IEC 25010 |

---

## 1. Objet du document

Ce document définit la démarche à suivre pour refactoriser complètement KadiPy, de la version 1.2.2 vers la version 2.0.0.

Il décrit l'ordre des travaux, les activités à mener, les livrables attendus, les contrôles de qualité et les critères qui permettent de considérer une phase comme terminée. Il sert de référence commune au mainteneur, aux développeurs, aux relecteurs du domaine agronomique et aux relecteurs sécurité.

La refactorisation ne consiste pas à déplacer des fichiers ou à renommer quelques classes. Elle vise à reconstruire une bibliothèque cohérente, testable, documentée et fiable, en conservant les fonctionnalités métier qui ont une valeur démontrée et en corrigeant les problèmes d'architecture et de sûreté identifiés dans la v1.2.2.

**Principe de pilotage : aucune phase n'est considérée comme terminée tant que ses livrables et ses critères de sortie ne sont pas vérifiés.**

## 2. Objectifs de la refactorisation

La v2.0.0 doit permettre de :

1. Supprimer les duplications de composants, de sources, de caches et de mécanismes réseau.
2. Définir une API publique homogène, explicite et en anglais.
3. Séparer clairement les responsabilités des modules `io`, `data`, `weather` et `market`.
4. Supprimer les replis silencieux et rendre la simulation explicite et traçable.
5. Renforcer la sécurité des échanges réseau, de la configuration et de la sérialisation.
6. Rendre les calculs agronomiques reproductibles et vérifiables à partir d'oracles documentés.
7. Réduire les dépendances obligatoires et isoler les fonctionnalités optionnelles.
8. Automatiser les contrôles de qualité, de compatibilité et de traçabilité.
9. Fournir une documentation technique et un guide de migration adaptés à la rupture d'API prévue en v2.0.0.

## 3. Périmètre

### 3.1 Éléments inclus

La refactorisation porte sur le paquet Python `kadi` et ses composants :

- le socle technique : configuration, erreurs, cache, HTTP et types partagés ;
- `kadi.io` : lecture et écriture de fichiers et de réponses d'API ;
- `kadi.processing` : nettoyage, validation, normalisation, référentiels et pipelines ;
- `kadi.weather` : données météorologiques et calculs agroclimatiques ;
- `kadi.market` : prix, change, logistique, aide à la décision et prévision expérimentale ;
- les tests, les outils de développement, les workflows CI, la documentation et les exemples.

### 3.2 Éléments à retirer ou à remplacer

Les éléments suivants doivent être supprimés ou remplacés selon les phases du plan :

- les caches SQLite dupliqués par un cache unique ;
- les clients WFP redondants par une seule implémentation ;
- les deux couches de sources actuelles par une organisation cohérente ;
- les dictionnaires de cultures concurrents par une table de référence unique ;
- les implémentations de retry dispersées par une couche HTTP commune ;
- les tables de dépréciation et les shims `__getattr__` de l'ancienne API ;
- les replis implicites vers des valeurs simulées ou forfaitaires ;
- la désérialisation `pickle` ;
- les effets de bord à l'import et l'état mutable global ;
- les dépendances inutilisées ou uniquement nécessaires à des fonctionnalités optionnelles, après vérification.

### 3.3 Éléments hors périmètre

Les outils de collecte ou de mise à jour de données qui ne font pas partie du fonctionnement de la bibliothèque, notamment les scripts de scraping du carburant, doivent être isolés dans un espace d'outillage distinct ou un autre dépôt. Ils ne doivent pas être conservés comme dépendances d'exécution de KadiPy sans justification.

## 4. Principes directeurs

### 4.1 Fonctions pures d'abord

Les calculs qui peuvent être exprimés comme transformations déterministes doivent être implémentés sous forme de fonctions pures : nettoyage, normalisation, conversion d'unités, ET0, GDD, SPI, Markov et Hurst. Les classes sont réservées principalement aux objets qui portent une configuration, un client ou un cache.

### 4.2 Une seule implémentation par responsabilité

Une seule implémentation doit être retenue pour chaque responsabilité transverse : cache, client WFP, table de cultures, couche HTTP, convention d'unités et politique de retry.

### 4.3 API publique explicite

Les noms publics, les paramètres, les champs des résultats et les messages d'erreur sont en anglais. Les signatures doivent être explicites : les `**kwargs` ne doivent pas masquer les fautes de frappe ou accepter des paramètres non documentés.

### 4.4 Aucune simulation implicite

Par défaut, les données simulées ne sont jamais utilisées. Une source indisponible doit produire `SourceUnavailableError`. Une simulation n'est exécutée que sur demande explicite avec `simulated=True` et tous les résultats concernés doivent porter cette information.

### 4.5 Aucune entrée-sortie à l'import

L'import de `kadi` ne doit ni lire ou écrire des fichiers, ni créer des répertoires, ni effectuer des appels réseau. Le chargement de configuration et l'initialisation des ressources doivent être explicites.

### 4.6 Architecture vérifiée

Les règles de dépendance entre les couches doivent être documentées et vérifiées automatiquement avec `import-linter`.

### 4.7 Changements traçables

Toute modification du code, des données, de la configuration, des tests ou de la documentation doit être associée à une demande de changement, une analyse d'impact et une approbation, selon la procédure décrite en section 10.

## 5. Architecture cible et dépendances entre modules

L'organisation cible proposée est la suivante :

```text
kadi/
├── __init__.py          # version et ré-export de l'API publique uniquement
├── config.py            # dataclass Settings figée, chargée explicitement
├── errors.py            # KadiError et sous-classes
├── cache.py             # cache clé-valeur SQLite unique avec TTL, charges utiles Parquet ou Arrow
├── _http.py             # aide HTTP unique : délais, retry, backoff, limitation de débit, HTTPS seul
├── _types.py            # alias de types et dataclasses de résultats partagés
│
├── io/                  # lecture et écriture ; ne dépend d'aucun autre module de kadi
│   ├── __init__.py      # read_csv, read_excel, read_json, read_netcdf, read_api, write
│   ├── csv.py
│   ├── excel.py
│   ├── json.py
│   ├── netcdf.py        # dépendance optionnelle, importée paresseusement
│   └── api.py
│
├── data/                # ancien kidas ; dépend de io
│   ├── __init__.py
│   ├── clean.py         # drop_duplicates, impute, drop_outliers, parse_dates, normalize_text
│   ├── validate.py      # check_schema, check_ranges, check_coordinates, check_unique, check_reference, score
│   ├── normalize.py     # colonnes en snake_case, conversion d'unités, codes de cultures, coordonnées de marchés
│   ├── crops.py         # table unique des cultures
│   └── pipeline.py      # liste déclarative d'étapes et rapport d'exécution
│
├── weather/             # dépend de io, cache, _http
│   ├── __init__.py      # façade Weather
│   ├── location.py      # coordonnées, validation par rapport à la zone d'étude, zone agro-climatique
│   │
│   ├── providers/       # open_meteo.py, chirps.py : récupération seule, aucun calcul
│   │   ├── open_meteo.py
│   │   └── chirps.py
│   │
│   ├── series.py        # fusion et comblement des séries journalières
│   ├── season.py        # début (Sivakumar, Walter-Anyadike), fin de saison
│   ├── growth.py        # degrés-jours de croissance
│   ├── water.py         # ET0 (Hargreaves, Penman-Monteith), paramètres du sol, bilan hydrique
│   └── drought.py       # SPI, transitions de Markov, exposant de Hurst, probabilité de pluie
│
└── market/              # dépend de io, cache, _http et, si nécessaire, de weather via un Protocol
    ├── __init__.py      # façade Market
    ├── prices.py        # client WFP, conversion d'unités, drapeaux d'anomalies, saisonnalité
    ├── fx.py            # taux de change (client Frankfurter)
    ├── logistics.py     # distance (géocodage et routage), coût de transport, prix du carburant
    ├── advice.py        # arbitrage, stockage, portefeuille
    ├── defaults.py      # paramètres économiques et hypothèses métier documentés
    │
    └── forecast/        # sous-package expérimental de prévision des prix
        ├── __init__.py
        ├── base.py          # contrat commun des algorithmes de prédiction (Protocol)
        ├── validation.py    # validation de la qualité et de la quantité des données
        ├── results.py       # structures de résultats (ForecastResult, etc.)
        ├── evaluation.py    # calcul des métriques de performance
        ├── backtesting.py   # évaluation sur fenêtres temporelles glissantes
        │
        └── models/
            ├── __init__.py
            ├── naive.py              # modèles de référence simples
            ├── statistical.py        # algorithmes statistiques retenus
            └── machine_learning.py   # modèles de machine learning, si justifiés
```

## Architecture globale de KadiPy 2.0

L'arborescence suivante présente l'organisation du dépôt au niveau racine. Le répertoire `kadi/` est volontairement représenté comme un seul bloc ici ; son organisation interne est décrite séparément dans la section précédente.

```text
kadipy/
│
├── .github/                         # Automatisation GitHub, CI/CD et gouvernance des contributions
│   ├── ISSUE_TEMPLATE/              # modèles pour les Issues GitHub
│   │   ├── bug_report.md
│   │   ├── feature_request.md
│   │   ├── documentation.md
│   │   └── question.md
│   │
│   ├── workflows/                   # workflows GitHub Actions
│   │   ├── tests.yml
│   │   ├── quality.yml
│   │   ├── security.yml
│   │   ├── documentation.yml
│   │   └── release.yml
│   │
│   ├── CODEOWNERS                   # responsables des différentes parties du dépôt
│   └── pull_request_template.md     # modèle des Pull Requests
│
├── docs/                            # documentation technique et documentaire
│   ├── adr/                         # décisions d'architecture
│   ├── guides/                      # installation, démarrage, utilisation et contribution
│   ├── reference/                   # références techniques et scientifiques
│   ├── specifications/              # exigences, cas d'utilisation et contrats approuvés
│   └── migration.md                 # migration depuis l'ancienne API
│
├── examples/                        # exemples Python autonomes
│
├── notebooks/                       # démonstrations pédagogiques et scientifiques
│
├── tests/                           # tests fonctionnels et non fonctionnels
│   ├── unit/                        # tests unitaires
│   ├── property/                    # tests basés sur les propriétés
│   ├── integration/                 # tests d'intégration
│   ├── system/                      # tests système couvrant UC-1 à UC-10
│   ├── security/                    # tests et contrôles de sécurité
│   ├── performance/                 # benchmarks et mesures de ressources
│   ├── fixtures/                    # jeux de données et objets réutilisables
│   └── reference/                   # sorties de référence et oracles scientifiques
│
├── tools/                           # scripts internes de maintenance et de validation
│
├── kadi/                            # paquet Python contenant la bibliothèque
│
├── .gitignore                       # fichiers et répertoires exclus de Git
├── .pre-commit-config.yaml          # contrôles exécutés avant les commits
├── AGENTS.md                        # règles et instructions destinées aux agents de programmation
├── CHANGELOG.md                     # historique des versions et modifications
├── CONTRIBUTING.md                  # règles de contribution au projet
├── environment.yml                  # environnement Conda de développement
├── LICENSE                          # conditions d'utilisation et de distribution
├── mkdocs.yml                       # configuration de génération de la documentation
├── noxfile.py                       # automatisation des environnements et tâches de validation
├── pyproject.toml                   # métadonnées, dépendances du paquet, extras et configuration des outils
├── pytest.ini                       # configuration centralisée de pytest
├── README.md                        # présentation du projet, installation et démarrage rapide
├── requirements-dev.txt             # dépendances de développement utilisables avec pip
└── uv.lock                          # verrouillage des dépendances pour uv
```

### Rôle des fichiers de configuration à la racine

| Fichier | Responsabilité |
|---|---|
| `AGENTS.md` | Définir les règles que les agents de programmation doivent respecter : conventions, périmètre d'intervention, tests obligatoires, documentation et procédure d'approbation des changements. |
| `environment.yml` | Décrire un environnement de développement reproductible avec Conda. Il doit rester cohérent avec les versions Python et les dépendances retenues pour le projet. |
| `pytest.ini` | Centraliser la découverte des tests, les marqueurs (dont `requirement`), les options et les règles d'exécution de pytest. |
| `requirements-dev.txt` | Fournir une liste des dépendances de développement et de test installables avec pip. Elle doit rester synchronisée avec le groupe de dépendances de développement défini dans `pyproject.toml`. |

`pyproject.toml` reste la référence pour les métadonnées du paquet, ses dépendances d'exécution, ses extras et les configurations des outils qui y sont déclarées. `uv.lock` verrouille l'environnement géré avec uv. `environment.yml` fournit une voie d'installation Conda, tandis que `requirements-dev.txt` facilite l'installation des outils de développement avec pip ; ces deux fichiers ne doivent pas introduire des versions contradictoires.

La configuration de pytest est conservée dans `pytest.ini` afin d'éviter de définir les mêmes marqueurs et options à plusieurs endroits. Les modèles d'issues, les workflows, `CODEOWNERS` et le modèle de Pull Request sont des éléments frères directement placés sous `.github/`, et non des sous-éléments de `ISSUE_TEMPLATE/`.

### 5.1 Règles de dépendance

| Couche | Dépendances autorisées |
|---|---|
| `kadi.io` | Bibliothèque standard et dépendances tierces uniquement ; aucun autre module `kadi` |
| `kadi.cache` | `kadi.errors`, `kadi.config` |
| `kadi._http` | `kadi.errors`, `kadi.config` |
| `kadi.processing` | `kadi.io`, `kadi.errors` |
| `kadi.weather` | `kadi.io`, `kadi.cache`, `kadi._http`, `kadi.errors` |
| `kadi.market` | `kadi.io`, `kadi.cache`, `kadi._http`, `kadi.errors` et interface météo structurelle si nécessaire |

`kadi.weather` et `kadi.market` ne doivent pas s'importer mutuellement. Les échanges nécessaires passent par un `Protocol` tel que `RainForecast`, et non par une dépendance directe à une classe concrète.

Aucun module ne doit importer le paquet de premier niveau `kadi`. Les modules privés préfixés par `_` ne font pas partie de l'API publique.

## 6. Organisation générale du travail

La refactorisation est divisée en huit phases numérotées de 0 à 7. Les phases 0 et 1 préparent le terrain ; la phase 2 établit le socle technique ; les phases 3 à 5 reconstruisent les modules ; les phases 6 et 7 préparent et réalisent la publication.

| Phase | Intitulé | Résultat principal |
|---|---|---|
| 0 | Audit et gel de la référence | Base v1.2.2 figée, références et décisions enregistrées |
| 1 | Processus et outillage | CI et règles de contribution opérationnelles |
| 2 | Socle technique | Configuration, erreurs, cache, HTTP et types communs |
| 3 | I/O et préparation des données | `kadi.io` et `kadi.processing` fonctionnels |
| 4 | Module météo | `kadi.weather` reconstruit et vérifié |
| 5 | Module marché | `kadi.market` reconstruit et vérifié |
| 6 | Durcissement et finalisation | Contrôles non fonctionnels, documentation et notebooks finalisés |
| 7 | Publication v2.0.0 | Guide de migration, release et distribution validés |

Les phases doivent suivre l'ordre défini. Les travaux parallèles ne sont autorisés que lorsque leurs dépendances sont stabilisées et que leurs interfaces ont été approuvées.

## 7. Déroulement détaillé des phases

### Phase 0 — Audit et gel de la v1.2.2

**Objectif :** établir une base de comparaison fiable et sécuriser le point de départ de la réécriture.

**Activités :**

1. Identifier et figer la version exacte de référence v1.2.2 (tag ou commit précis).
2. Examiner les modifications en cours et les pull requests ouvertes afin d'identifier les corrections métier à intégrer, à reporter ou à abandonner.
3. Capturer les sorties de référence des cas UC-1 à UC-5 sur des jeux de données versionnés.
4. Mesurer les performances initiales sur un profil matériel identifié.
5. Examiner les identifiants et secrets présents dans le dépôt et son historique Git. Révoquer tout identifiant réel exposé ; appliquer, si nécessaire, une procédure documentée de purge de l'historique.
6. Examiner les dépendances déclarées et préparer leur analyse avec `deptry`.
7. Examiner les exigences, les cas d'utilisation et les décisions ouvertes.
8. Trancher D1 à D5 et consigner les décisions retenues dans des ADR. Les décisions D6 et D7 doivent être confirmées avant les phases qu'elles affectent.

**Livrables :**

- référence v1.2.2 identifiée et gelée ;
- jeux de données et sorties de référence versionnés ;
- rapport de caractérisation fonctionnelle ;
- rapport de benchmark initial ;
- état des lieux sécurité et secrets ;
- première matrice de traçabilité ;
- ADR correspondant aux décisions prises.

**Critères de sortie :**

- les références UC-1 à UC-5 sont committées ;
- les mesures initiales sont reproductibles ;
- les risques liés aux secrets sont traités ou consignés avec un responsable et une action ;
- les décisions de la phase sont documentées et approuvées.

**Interdiction :** aucune réécriture fonctionnelle des modules n'est engagée avant la clôture de cette phase.

### Phase 1 — Processus et outillage

**Objectif :** rendre le cadre de développement et les contrôles automatiques opérationnels avant d'implémenter la nouvelle architecture.

**Activités :**

1. Définir `pyproject.toml` comme référence des métadonnées, dépendances du paquet, extras et configurations d'outils ; construire les distributions avec `build`.
2. Mettre en place l'environnement uv et le verrouillage des dépendances avec `uv.lock`.
3. Préparer `environment.yml` pour les développeurs utilisant Conda et vérifier sa cohérence avec l'environnement Python pris en charge.
4. Définir le groupe des dépendances de développement dans `pyproject.toml`, puis produire ou maintenir `requirements-dev.txt` comme entrée compatible avec pip.
5. Configurer Ruff pour le lint et le formatage ainsi que `mypy --strict` pour le paquet `kadi/`.
6. Centraliser dans `pytest.ini` les chemins de tests, les marqueurs d'exigences, les options et les règles d'exécution ; configurer la couverture.
7. Installer `import-linter` et définir les contrats de dépendance.
8. Configurer `pre-commit` avec les contrôles appropriés, notamment Ruff, mypy et la détection de secrets.
9. Rédiger `AGENTS.md` pour définir les règles applicables aux agents de programmation et leur obligation de respecter le processus d'approbation des changements.
10. Ajouter les workflows GitHub Actions et les modèles d'issues dans `.github/ISSUE_TEMPLATE/`.
11. Créer `.github/CODEOWNERS`, `.github/pull_request_template.md`, le dossier `docs/adr/` et les modèles de demande de changement.
12. Définir les règles de nommage des branches et des commits.

**Livrables :**

- `pyproject.toml`, `uv.lock`, `environment.yml` et `requirements-dev.txt` cohérents ;
- `pytest.ini` avec marqueurs d'exigences documentés ;
- `AGENTS.md` approuvé ;
- configuration `pre-commit` et workflows CI ;
- modèles d'issues et de pull requests ;
- `CODEOWNERS` et modèle ADR ;
- règles de contribution et de revue.

**Critères de sortie :**

- la CI s'exécute sur un squelette minimal du paquet ;
- les environnements uv et Conda peuvent être créés à partir des fichiers prévus ;
- `requirements-dev.txt` est cohérent avec les dépendances de développement déclarées dans `pyproject.toml` ;
- pytest charge les marqueurs d'exigences depuis `pytest.ini` sans avertissement de marqueur inconnu ;
- les instructions de `AGENTS.md` et le processus d'approbation sont documentés ;
- toutes les portes configurées s'exécutent et leurs résultats sont lisibles ;
- le processus de demande de changement, de revue et d'approbation est utilisable.

### Phase 2 — Socle technique

**Objectif :** construire les composants transverses dont les autres modules dépendront.

**Composants à réaliser :**

- `kadi.errors` : `KadiError`, `SourceUnavailableError`, `DataError`, `ValidationError` et `ConfigurationError` ;
- `kadi.config` : dataclass immuable `Settings` et chargement explicite via `load()` ;
- `kadi.cache` : cache SQLite unique, TTL, provenance et version de schéma ;
- `kadi._http` : fonctions HTTP communes, HTTPS obligatoire, timeout, retry borné, backoff exponentiel et limitation de débit par instance ;
- `kadi._types` : alias de types et structures de résultats partagés.

**Activités :**

1. Définir les contrats et signatures de chaque composant.
2. Implémenter les composants indépendamment des modules métier.
3. Éliminer toute désérialisation `pickle`.
4. Définir le format de sérialisation du cache, Parquet ou Arrow IPC, ainsi que la stratégie applicable lorsque l'extra correspondant n'est pas installé.
5. Garantir l'absence d'effets de bord à l'import.
6. Tester les erreurs, les configurations absentes ou invalides, les délais, les retries et les réponses malformées.

**Livrables :**

- socle technique implémenté ;
- tests unitaires et tests basés sur les propriétés ;
- contrats de configuration, d'erreur, de cache et de transport documentés.

**Critères de sortie :**

- tests unitaires et de propriétés réussis ;
- aucune utilisation de `pickle` ;
- aucune entrée-sortie à l'import ;
- HTTPS, timeout et retry borné vérifiés ;
- aucun secret exposé dans les erreurs ou les journaux.

### Phase 3 — `kadi.io` et `kadi.processing`

**Objectif :** fournir une chaîne fiable d'ingestion, de préparation, de validation et d'exportation des données.

**Travaux sur `kadi.io` :**

- lecture CSV avec détection d'encodage et de séparateur ;
- lecture et écriture Excel ;
- lecture et écriture JSON ;
- lecture NetCDF derrière l'extra géospatial ;
- lecture de réponses JSON d'API HTTPS ;
- fonctions génériques `write`, `info` et `ping`.

**Travaux sur `kadi.processing` :**

- nettoyage : doublons, valeurs manquantes, valeurs aberrantes, dates et textes ;
- validation : schémas, plages, coordonnées, unicité et références ;
- normalisation : colonnes, unités, devises, codes de cultures et marchés ;
- référentiel de cultures unique ;
- pipelines déclaratifs, rapports et cache reproductible.

**Activités :**

1. Construire `kadi.io` sans dépendance envers les autres modules internes de KadiPy.
2. Construire `kadi.processing` en utilisant les interfaces publiques de `kadi.io`.
3. Remplacer les anciennes sources de `kadi.kidas.sources` et `kadi._sources` par les composants prévus dans la cible.
4. Définir les contrats des DataFrames et les unités des champs.
5. Tester les fonctions pures sans simuler leurs détails internes.
6. Exécuter le scénario UC-1 et vérifier UC-7 et UC-10 sur les comportements concernés.

**Livrables :**

- modules `io` et `data` ;
- contrats de données ;
- tests unitaires, de propriétés et système ;
- rapport de couverture et matrice de traçabilité mise à jour.

**Critères de sortie :**

- UC-1 réussi de bout en bout ;
- exigences de `io` et `data` couvertes par des tests marqués ;
- écarts aux sorties de référence examinés et approuvés ;
- seuils de couverture définis atteints pour les modules concernés.

### Phase 4 — `kadi.weather`

**Objectif :** reconstruire le module de météorologie agronomique en séparant la récupération des données et les calculs scientifiques.

**Composants à réaliser :**

- `location.py` : coordonnées, zone d'étude, zone agroclimatique et régime pluviométrique ;
- `providers/` : fournisseurs Open-Meteo et CHIRPS ;
- `series.py` : fusion, alignement et préparation des séries temporelles ;
- `season.py` : début et fin de saison ;
- `growth.py` : degrés-jours de croissance ;
- `water.py` : ET0, paramètres du sol et bilan hydrique ;
- `drought.py` : SPI, transitions de Markov, Hurst et probabilités de pluie ;
- façade `Weather`.

**Activités :**

1. Construire les fournisseurs comme composants de récupération, sans y placer les calculs scientifiques.
2. Faire passer tous les appels réseau par `kadi._http` et les accès au cache par `kadi.cache`.
3. Implémenter les calculs sous forme de fonctions pures lorsque c'est possible.
4. Définir les oracles scientifiques et les tolérances numériques.
5. Faire valider les formules et paramètres agronomiques par un relecteur du domaine.
6. Tester les coordonnées, les séries lacunaires, l'historique insuffisant, les extras optionnels et la simulation explicite.
7. Exécuter UC-2 et UC-3 ; vérifier les éléments météo de UC-6.

**Livrables :**

- module `weather` ;
- références scientifiques et oracles de calcul ;
- tests unitaires, de propriétés, d'intégration et système ;
- validation du relecteur agronomique.

**Critères de sortie :**

- UC-2 et UC-3 réussis ;
- résultats SPI, ET0, GDD et saison conformes aux oracles validés ;
- données indisponibles ou insuffisantes traitées explicitement ;
- extras optionnels vérifiés sans faire échouer l'import du paquet.

### Phase 5 — `kadi.market`

**Objectif :** reconstruire les fonctionnalités de marché et de décision en garantissant la traçabilité des données et des hypothèses.

**Composants à réaliser :**

- `prices.py` : prix WFP/HAPI, conversion d'unités, anomalies, lacunes et saisonnalité ;
- `fx.py` : taux de change et cache ;
- `logistics.py` : géocodage, routage, distance, carburant et coûts ;
- `advice.py` : arbitrage, stockage et portefeuille ;
- `defaults.py` : paramètres économiques et hypothèses métier documentés ;
- `forecast/` : sous-package expérimental séparant le contrat commun des modèles, la validation des données, les structures de résultats, l'évaluation, le backtesting temporel et les familles de modèles ;
- façade `Market`.

**Activités :**

1. Unifier la récupération des prix et supprimer le client WFP en double.
2. Utiliser la couche HTTP unique et le cache partagé.
3. Supprimer les distances, prix, coûts et rendements de repli silencieux.
4. Rendre explicite la configuration du carburant et des paramètres métier.
5. Faire transiter l'information météo via un `Protocol`, sans import mutuel des façades.
6. Définir le contrat commun des modèles de prévision et valider les entrées avant entraînement ou prédiction.
7. Séparer la production des prévisions, le calcul des métriques et le backtesting chronologique ; prévenir toute fuite de données temporelle.
8. Ne retenir les algorithmes statistiques ou de machine learning qu'après justification de leur pertinence, de leurs données requises et de leurs dépendances.
9. Définir la structure des résultats de décision et de prévision, incluant les champs exigés par les spécifications (`simulated`, `input_provenance`, `confidence` et `experimental` lorsque cela s'applique).
10. Vérifier les décompositions de coûts et les invariants des calculs de décision.
11. Faire relire les coefficients métier et les hypothèses par des personnes compétentes.
12. Exécuter UC-4 et UC-5.

**Livrables :**

- module `market` et sous-package expérimental `market.forecast` ;
- paramètres métier documentés ;
- tests des modèles, des métriques et du backtesting temporel, avec séries de référence ;
- oracles des calculs et rapports de provenance et de confiance vérifiés.

**Critères de sortie :**

- UC-4 et UC-5 réussis ;
- aucun repli silencieux ;
- simulation explicite et correctement propagée ;
- toutes les sorties de décision contiennent les informations de provenance et de confiance requises ;
- les calculs de coût et de gain satisfont leurs invariants.

### Phase 6 — Durcissement et finalisation

**Objectif :** vérifier la qualité globale de la nouvelle bibliothèque et préparer les éléments destinés aux utilisateurs et contributeurs.

**Activités :**

1. Exécuter les analyses de sécurité : Bandit, CodeQL, `pip-audit` et détection de secrets.
2. Vérifier les dépendances, leur nécessité et leurs licences.
3. Exécuter les tests d'injection de fautes sur les fournisseurs et le transport HTTP.
4. Exécuter les tests de mutation sur les fonctions de calcul.
5. Exécuter les benchmarks et comparer les résultats aux budgets retenus.
6. Vérifier la matrice de compatibilité Python, systèmes d'exploitation et pandas.
7. Contrôler les couches, les types, les docstrings, la complexité et le code mort.
8. Réécrire la documentation technique en anglais.
9. Préparer cinq notebooks correspondant aux cas d'utilisation retenus dans le plan.
10. Vérifier que les notebooks s'exécutent sans erreur.
11. Finaliser les exemples, les références scientifiques et les limitations connues.

**Livrables :**

- rapports de sécurité et de dépendances ;
- rapport de benchmarks ;
- rapport de compatibilité ;
- documentation technique construite ;
- notebooks et exemples validés ;
- matrice de traçabilité complète.

**Critères de sortie :**

- toutes les portes non fonctionnelles passent ;
- aucune vulnérabilité de gravité élevée non traitée ;
- les budgets de performance validés sont respectés ;
- la documentation se construit sans erreur ;
- les notebooks s'exécutent correctement.

### Phase 7 — Publication de KadiPy 2.0.0

**Objectif :** publier une version installable, documentée et vérifiée.

**Activités :**

1. Finaliser `docs/migration.md` avec la correspondance des anciens noms vers la nouvelle API.
2. Finaliser le changelog et les notes de version.
3. Générer la matrice de traçabilité finale.
4. Construire le wheel et le sdist.
5. Installer le wheel dans un environnement propre.
6. Exécuter le test d'installation et les tests de release, notamment UC-9.
7. Vérifier les extras et l'import sans dépendances optionnelles.
8. Vérifier la matrice de compatibilité.
9. Créer un tag signé et publier la release GitHub.
10. Publier sur PyPI via la publication de confiance configurée.

**Livrables :**

- distributions wheel et sdist ;
- guide de migration ;
- changelog et notes de version ;
- matrice de traçabilité finale ;
- tag signé et release GitHub ;
- publication PyPI.

**Critères de sortie :**

- matrice de compatibilité verte ;
- installation propre réussie ;
- test UC-9 réussi ;
- documentation et guide de migration publiés ;
- publication v2.0.0 vérifiée.

## 8. Stratégie de tests et de validation

### 8.1 Niveaux de test

| Type de test | Périmètre | Fréquence | Critère |
|---|---|---|---|
| Unitaire | Fonctions et composants isolés | Chaque commit | Tous les tests passent |
| Propriétés | Invariants sur des entrées générées | Chaque commit | Tous les invariants passent |
| Intégration | Façade et fournisseurs, transport HTTP simulé | Chaque pull request | Tous les tests passent |
| Système / acceptation | Cas d'utilisation de bout en bout | Chaque pull request | Cas d'utilisation validés |
| Caractérisation | Comparaison aux sorties de référence | Chaque pull request | Tout écart est justifié et approuvé |
| Réseau | Appels réels aux fournisseurs | Nocturne | Résultats signalés, non bloquants |
| Notebook | Exécution des exemples | Release | Aucune erreur |
| Benchmark | Budgets de performance | Nocturne | Régression au-delà du budget : release bloquée |
| Injection de fautes | Timeout, refus de connexion, réponses invalides ou partielles | Chaque pull request | Erreurs typées, aucun repli silencieux |
| Sécurité | Analyse statique, secrets et dépendances | Chaque pull request | Aucune faille élevée non traitée |
| Compatibilité | Python × OS × pandas | Release | Matrice verte |

### 8.2 Oracles et références attendues

Les valeurs attendues doivent provenir de références indépendantes et vérifiables :

- ET0 : exemples résolus du document FAO Irrigation and Drainage Paper 56 ;
- SPI : série de précipitations fixe, calculée indépendamment et validée par un agronome ;
- début et fin de saison : séries synthétiques construites avec des dates attendues connues ;
- GDD : calculs arithmétiques sur des températures de référence ;
- conversions d'unités : facteurs exacts issus de la table approuvée ;
- sorties générales : résultats capturés depuis la v1.2.2 avant modification, sauf écarts approuvés.

### 8.3 Règles d'écriture des tests

- Un test doit vérifier un comportement précis et être nommé selon ce comportement.
- Les dépendances externes sont simulées à la frontière du transport ou du système de fichiers, et non en remplaçant les fonctions privées métier.
- Les comparaisons flottantes utilisent des tolérances explicites.
- Les tests qui couvrent une exigence portent le marqueur `@pytest.mark.requirement("<ID>")`.
- Les tests ne dépendent pas de la date locale, du fuseau local ou du réseau, sauf pour les tests réseau dédiés.
- Les graines aléatoires sont fixes.
- Les propriétés vérifient notamment les invariants du bilan hydrique, de la pluie efficace, des saisons et des répartitions de surfaces.

### 8.4 Seuils de qualité

Les seuils définis dans le plan sont les suivants :

| Mesure | Seuil cible |
|---|---:|
| Couverture lignes et branches de `kadi.io`, `kadi.processing`, `kadi.weather` | ≥ 90 % |
| Couverture globale | ≥ 85 % |
| Score de mutation des fonctions de formules ciblées | ≥ 70 % |
| Complexité cyclomatique par fonction | ≤ 10 |
| Couverture des docstrings de l'API publique | 100 % |
| Violations des règles de couches | 0 |
| Code mort confirmé | 0 |
| Résultats de décision sans provenance | 0 |
| Résultats simulés présentés comme réels | 0 |
| Effets d'entrée-sortie à l'import | 0 |

Les budgets de performance proposés dans le plan sont des valeurs initiales à confirmer après mesure de la v1.2.2 : bilan hydrique sur 10 ans inférieur à 0,5 s ; début et fin de saison sur 30 ans inférieurs à 0,2 s ; lecture de 100 000 lignes CSV inférieure à 1 s ; lecture d'une série de prix en cache inférieure à 50 ms ; pic mémoire d'un pipeline de 100 000 lignes inférieur à 300 Mo.

## 9. Gouvernance et gestion des changements

### 9.1 Principe

Toute modification du code, des données, de la configuration, des tests ou de la documentation passe par une demande de changement (DC), une analyse d'impact et une approbation. Les correctifs d'urgence sont limités aux cas prévus par le plan, notamment les vulnérabilités de sécurité et les corruptions de données.

### 9.2 Contenu minimal d'une demande de changement

Chaque DC doit documenter :

- son identifiant, son demandeur, sa date et son type ;
- les exigences et cas d'utilisation concernés ;
- le comportement actuel et le comportement proposé ;
- l'impact sur l'API publique et les contrats de données ;
- les sorties de référence éventuellement modifiées ;
- les tests à ajouter ou modifier ;
- l'impact sur la performance, la sécurité et la sûreté des décisions ;
- les dépendances ajoutées ou supprimées ;
- les documents à mettre à jour et les besoins de migration ;
- les risques et les mesures d'atténuation ;
- les approbations requises.

### 9.3 Cycle de vie d'une DC

1. **Proposée** : la demande est créée.
2. **Analysée** : l'impact est évalué et relu.
3. **Approuvée** : les validations requises sont enregistrées.
4. **Implémentée** : la modification est intégrée dans une pull request liée à la DC.
5. **Vérifiée** : CI verte, écarts de référence examinés et performance vérifiée.
6. **Clôturée** : notes de version et traçabilité mises à jour.

Une demande rejetée est fermée avec son motif.

### 9.4 Approbations obligatoires

- Rupture d'API ou de contrat de données : approbation du mainteneur et note de migration.
- Modification d'une formule agronomique : approbation d'un relecteur du domaine et nouveau test d'oracle.
- Modification réseau, sérialisation ou identifiants : approbation d'un relecteur sécurité.
- Nouvelle dépendance : justification et vérification de licence.
- Modification d'une sortie de référence : confirmation de la nouvelle valeur par le relecteur compétent.

### 9.5 Traçabilité

Les identifiants d'exigences (`FR-*`, `CC-*`) sont repris dans les marqueurs des tests. Les commits et pull requests référencent la DC. Un script produit la matrice : exigence, demande de changement, pull request, tests et résultat. Cette matrice est vérifiée en CI à chaque release.

## 10. Organisation Git et règles de contribution

- La branche `main` reste protégée ; aucun push direct n'est autorisé.
- Les phases de réécriture sont réalisées sur des branches dédiées.
- Les branches suivent les conventions de nommage convenues dans le dépôt, par exemple `feature/<nom-court>`, `fix/<nom-court>` ou `docs/<nom-court>`.
- Les commits suivent Conventional Commits.
- Chaque pull request est liée à une demande de changement.
- Les pull requests nécessitent une approbation ; deux approbations sont exigées pour les modifications de `kadi/data`, `kadi/weather` ou `kadi/market`, conformément au plan.
- Un relecteur du domaine approuve les changements de formules agronomiques.
- Les modules des phases 3 à 5 ne sont fusionnés qu'après approbation des demandes de changement couvrant leurs écarts aux références.
- Les créations et modifications de fichiers doivent respecter les règles de revue et de validation définies pour le projet.

## 11. Gestion des décisions encore ouvertes

Les propositions ci-dessous ne sont pas considérées comme approuvées tant qu'elles ne sont pas consignées dans les ADR correspondants.

### 11.1 Décisions d'architecture

| ID | Sujet | Proposition du plan | Échéance de décision |
|---|---|---|---|
| D1 | Nom du paquet | Conserver `kadi` | Phase 0 |
| D2 | Module d'entrées-sorties | `io`, sauf ambiguïté constatée | Phase 0 |
| D3 | Module de préparation des données | `data` | Phase 0 |
| D4 | Compatibilité v1 | Pas de compatibilité ascendante ; guide de migration | Phase 0 |
| D5 | Python minimum | 3.10 | Phase 0 |
| D6 | CHIRPS | Extra optionnel `geo` | Avant la phase 4 |
| D7 | Prévision des prix | Conserver comme expérimental | Avant la phase 5 |

### 11.2 Décisions métier et scientifiques

| ID | Sujet à valider | Validation attendue |
|---|---|---|
| DE-1 | Bornes de la zone d'étude | Agronome ou source cartographique officielle |
| DE-2 | Seuils agroclimatiques de 7,5° N et 9,0° N | Source scientifique et justification documentées |
| DE-3 | Référentiel des cultures et unités de contenants | Source unique retenue, par exemple FAO ou INSAE |
| DE-4 | Format de configuration du carburant | Format et clés validés, proposition `fuel.toml` |
| DE-5 | Coefficients de perte de qualité par culture | Spécialiste post-récolte |
| DE-6 | Pondération prévision / Markov pour la probabilité de pluie | Justification et validation agronomique |
| DE-7 | Paramètres de stockage et de portefeuille | Justification ou recalibrage à partir de données locales |

Ces décisions doivent être enregistrées avant l'implémentation des composants concernés. Une hypothèse non validée ne doit pas être présentée comme une constante scientifique établie.

## 12. Risques et mesures de maîtrise

| Risque | Probabilité | Impact | Mesure de maîtrise |
|---|---|---|---|
| Réintroduction de régressions pendant la réécriture | Élevée | Élevé | Sorties de référence, tests de propriétés et fusion conditionnée par phase |
| Modification involontaire d'une formule agronomique | Moyenne | Élevé | Oracles, revue du domaine et DC obligatoire |
| Rupture pour les utilisateurs de la v1.x | Élevée | Moyen | Guide de migration et maintien de correctifs critiques v1.2.x |
| Mauvaise utilisation des recommandations de marché | Moyenne | Élevé | Provenance, confiance, limites documentées et absence de simulation implicite |
| Exposition d'un identifiant | Faible à moyenne | Élevé | Révocation, purge documentée de l'historique si nécessaire, détection automatisée |
| Dérive du périmètre | Élevée | Moyen | DC pour tout ajout de périmètre et critères de sortie par phase |
| Régression de performance | Moyenne | Moyen | Benchmarks réguliers et budgets définis |

## 13. Conditions générales de clôture du projet

La refactorisation ne peut être considérée comme achevée que lorsque toutes les conditions suivantes sont satisfaites :

- les huit phases ont atteint leurs critères de sortie ;
- les dix cas d'utilisation UC-1 à UC-10 sont couverts conformément à leurs scénarios et exigences ;
- aucune exigence fonctionnelle ou transverse n'est orpheline dans la matrice de traçabilité ;
- les tests unitaires, propriétés, intégration, système, sécurité et compatibilité requis passent ;
- les seuils de couverture, de mutation et de qualité structurelle sont atteints ;
- les décisions d'architecture, scientifiques et métier nécessaires sont approuvées ;
- le guide de migration, la documentation et les notebooks sont disponibles ;
- le wheel fonctionne dans un environnement propre ;
- la release GitHub et la publication PyPI de la v2.0.0 sont vérifiées.

## 14. Références documentaires

1. **`REACTORISATION.md`** — Diagnostic de la v1.2.2, architecture cible, règles de conception, outils, stratégie de tests, gestion des changements, phases et risques.
2. **`EXIGENCE.md`** — Exigences fonctionnelles et transverses, critères de vérification, contrats de modules et décisions métier ouvertes.
3. **`USE-CASE.md`** — Acteurs, scénarios de bout en bout UC-1 à UC-10, alternatives, cas d'erreur et matrice de couverture.

---

**Fin du document — KadiPy 2.0 : Démarche de refactorisation**
