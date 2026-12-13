# KadiPy 2.0 — Plan de refactorisation

| Champ | Valeur |
|---|---|
| Statut | Brouillon, en attente d'approbation |
| Périmètre | Réécriture complète de `kadi`, de la v1.2.2 à la v2.0.0 |
| Langue | Anglais uniquement pour le code, les identifiants, les docstrings, les commentaires et la documentation technique (ce document est en français pour les équipes de pilotage) |
| Modèle qualité | Caractéristiques de qualité produit ISO/IEC 25010 |
| Processus de pilotage | Gestion des changements (section 10) |

---

## 1. Diagnostic du code existant (v1.2.2)

### 1.1 Duplication

- **Trois caches SQLite** aux schémas et emplacements différents : `kadi/cache.py`, `kadi/kidas/cache.py`, `kadi/market/_cache.py`.
- **Deux clients WFP** : `kadi/_sources/wfp_client.py` et `kadi/market/data_ingestion.py` (marqué déprécié, encore utilisé par des tests et des scripts).
- **Deux dictionnaires de cultures** à couverture différente : `kadi/kidas/normalizer.py` (`_CULTURE_ALIASES`) et `kadi/market/_normalization.py` (`CROP_NAME_MAPPING`).
- **Deux couches de sources** : `kadi/kidas/sources/` et `kadi/_sources/`. `kadi.io` importe depuis `kidas.sources`, ce qui inverse le sens de dépendance attendu.
- **Quatre implémentations de retry** : `_get_with_retry` (data_ingestion), `fetch_with_retry` (`_utils/network.py`), `APISource.fetch`, et des boucles écrites à la main dans `open_meteo`, `chirps` et `wfp_client`.

### 1.2 Incohérences d'API

- Langues mélangées dans les noms publics : `onset_1` / `onset_date`, `prix_median`, `recommandation`, `gain_net_total_cfa`, `repartition_hectares`, `mois_pic`.
- Trois drapeaux pour un même concept : `is_simulated`, `is_sim`, `sim`.
- Tables de dépréciation et shims `__getattr__` dans presque tous les modules.
- `**kwargs` qui avalent les fautes de frappe. `Advisor.arbitrage(destnation=...)` n'échoue que grâce à un contrôle dédié.
- Noms d'arguments incohérents pour un même concept selon les classes (`market`, `location`, `m_from`, `origine`).

### 1.3 Comportement et sûreté

- **Replis silencieux vers des données simulées** : `Pricing.fetch`, `WFPClient.prices`, `Forecasting.predict`, `Advisor._get_price` (300 XOF/kg), `Advisor.optimize` (150 000 XOF/ha), `Logistics.distance` (100 km par défaut), et le prix de carburant de repli.
- **Drapeau de simulation non propagé** : `Logistics.transfer_cost` ne transporte aucun drapeau, si bien qu'un résultat d'arbitrage peut paraître fiable alors que son coût de transport est un repli.
- **Constantes métier codées en dur** dans les fonctions : coût de stockage 3 200 XOF/t/mois, taux d'opportunité 1,5 %/mois, aversion au risque 0,04, plafond de diversification 0,7, rendements de référence.
- **Désérialisation pickle** depuis SQLite (`kidas/cache.py`, `_unpack`).
- **Historique d'identifiants** : l'identifiant HAPI a été retiré de l'arbre de travail en v1.1.0, mais reste présent dans l'historique git (voir section 2, Sécurité).
- **Transport non sécurisé** : OSRM est appelé en HTTP clair.
- **Dépendance d'exécution à un fichier distant** : les prix du carburant sont lus depuis une URL GitHub brute.
- **Effets de bord à l'import** : `config.py` crée des répertoires à l'import ; `logistics.py` lit la configuration à l'import.
- **État mutable au niveau module** : `_derniere_requete_nominatim` dans `logistics.py`.
- **Entrées-sorties réseau dans les constructeurs** : `Market.__init__` construit les clients WFP et de change, qui lisent des variables d'environnement et des fichiers de cache.

### 1.4 Tests

- Les tests simulent des méthodes privées (`_resolve_soil`, `_fetch_forecast`), ce qui les couple aux détails internes.
- Certains tests utilisent d'anciennes signatures via des shims (`price_crop`, `simulated=`) et ne testent donc pas le code cible.
- Assertions telles que `assert df["is_simulated"].all() == False`.
- Noms de tests et de fichiers basés sur des numéros de tickets (`test_issue_NNN.py`), et non sur le comportement.
- Les tests d'intégration sont dans `tests/integrations/` et exclus de l'exécution par défaut.
- Aucune sortie de référence (caractérisation), aucun test basé sur les propriétés, aucun test de performance ou de sécurité.

### 1.5 Documentation

- Docstrings, commentaires et l'essentiel de la documentation sont en français.
- `docs/dev/` contient des documents de processus (analyses, fichiers de suivi, plans de renommage) mélangés à la documentation utilisateur.
- `ROADMAP.md` contient des dates non liées à un travail suivi.

### 1.6 Dépendances

- L'installation de base tire `scikit-learn`, `scipy`, `xarray`, `netCDF4`, `shapely`, `geopy`, `joblib`, `Unidecode`, `beautifulsoup4`. Plusieurs ne servent qu'à des fonctions optionnelles, voire à rien dans le code de production examiné. Cela doit être vérifié avec `deptry` avant toute suppression.

---

## 2. Évaluation qualité (ISO/IEC 25010)

| Caractéristique | État actuel | Cible en v2.0 | Preuve |
|---|---|---|---|
| Adéquation fonctionnelle | Couverture large, mais des résultats simulés peuvent passer pour réels | Cas d'utilisation complets, politique de simulation explicite | Tests système UC1–UC5, tests de référence |
| Efficacité de performance | Non mesurée | Budgets fixés à partir d'une base de référence | Benchmarks en CI (nocturne) |
| Compatibilité | Python 3.9 déclaré, 3.10–3.12 testés | Python ≥ 3.12 (3.12 à 3.16), pandas 2.x/3.x, extras optionnels | Matrice de compatibilité |
| Capacité d'interaction | Deux langues, nombreux alias | Une API anglaise, une seule façon par tâche | Tests de docstrings, tests de notebooks |
| Fiabilité | Retries dispersés, replis silencieux | Une couche HTTP, erreurs typées, aucun repli silencieux | Tests d'injection de fautes |
| Sécurité | Pickle, HTTP clair, configuration distante, historique d'identifiants | Sérialisation sûre, HTTPS uniquement, aucun secret dans le code | Bandit, pip-audit, détection de secrets |
| Maintenabilité | Duplication, shims, langues mélangées | Modules en couches, contrats vérifiés | import-linter, radon, score de mutation |
| Sûreté | Décisions possibles sur des données de repli sans avertissement | Chaque décision porte sa provenance et son incertitude | Tests de sûreté sur les sorties de décision |
| Flexibilité | Installation de base lourde, constantes codées en dur | Noyau minimal, extras, paramètres dans un seul objet de configuration | Contrôles de taille d'installation et de matrice |

---

## 3. Architecture cible

### 3.1 Principes

1. **Fonctions pures d'abord.** Nettoyage, normalisation, conversion d'unités, ET0, GDD, SPI, Markov et Hurst sont des fonctions sans effet de bord. Les classes n'existent que pour porter une configuration ou un cache.
2. **Une seule façon de faire chaque tâche.** Un cache, une couche HTTP, une table de cultures, une convention d'unités.
3. **Anglais partout**, y compris les noms, docstrings et erreurs.
4. **Aucun repli silencieux.** Une source indisponible lève `SourceUnavailableError`. Les données simulées ne sont produites que sur argument explicite `simulated=True`, et chaque objet retourné porte un champ `simulated`.
5. **Aucune entrée-sortie à l'import.** `import kadi` ne lit aucun fichier, n'effectue aucun appel réseau et ne crée aucun répertoire.
6. **Couches déclarées**, vérifiées par un outil (section 9).

### 3.2.0 Organisation du paquet

```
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
├── processing/          # ancien kidas ; dépend de io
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
└── market/              # dépend de io, cache, _http, et optionnellement de weather via un Protocol
    ├── __init__.py      # façade Market
    ├── prices.py        # client WFP, conversion d'unités, drapeaux d'anomalies, saisonnalité
    ├── fx.py            # taux de change (client Frankfurter)
    ├── logistics.py     # distance (géocodage et routage), coût de transport, prix du carburant
    ├── advice.py        # arbitrage, stockage, portefeuille   
    ├── defaults.py      # référentiel central des paramètres économiques et des hypothèses métier utilisés par le module Market
    │
    ├── forecast/        # expérimental, clairement signalé
    ├── __init__.py
    ├── base.py          # Définir le contrat commun des algorithmes de prédiction (Protocol)
    ├── validation.py    # Vérifier la qualité et la quantité des données avant une prédiction
    ├── results.py       # Définir les structures de résultats (ForecastResult, etc.)
    ├── evaluation.py    # Calculer RMSE, MAE et autres métriques
    ├── backtesting.py   # Organiser les évaluations sur fenêtres temporelles glissantes
    │
    └── models/
        ├── __init__.py           # Façade
        ├── naive.py              # Implémenter les modèles de référence simples
        ├── statistical.py        # Regrouper les algorithmes statistiques retenus
        └── machine_learning.py   # Regrouper les modèles de machine learning, si leur intégration est justifiée
```

### Architecture globale de KadiPy 2.0

```
kadipy/
│
├── .github/                         # Automatisation GitHub, CI/CD, modèles d'issues et gouvernance des contributions
│   ├── ISSUE_TEMPLATE/              # modèles prédéfinis pour les Issues GitHub
│   │   ├── bug_report.md
│   │   ├── feature_request.md
│   │   ├── documentation.md
│   │   ├── question.md
│   │   └── autres...
│   │
│   ├── workflows/                   # les fichiers YAML de GitHub Actions
│   │   ├── tests.yml
│   │   ├── quality.yml
│   │   ├── security.yml
│   │   ├── documentation.yml
│   │   ├── release.yml
│   │   └── autres...
│   │
│   ├── CODEOWNERS                   # les responsables de certaines parties du dépôt
│   │
│   └── pull_request_template.md     # le modèle qui apparaît automatiquement lorsqu'un contributeur crée une Pull Request (PR)
│
├── docs/                            # Documentation technique, guides, décisions d'architecture, spécifications et migration
│   ├── adr/                         # architecture Decision Records : décisions techniques importantes
│   ├── guides/                      # installation, démarrage, utilisation et contribution
│   ├── reference/                   # références techniques et scientifiques
│   ├── specifications/              # spécifications fonctionnelles et contrats approuvés
│   └── migration.md                 # correspondance entre l'ancienne API et KadiPy 2.0
│
├── examples/                        # Exemples Python autonomes pour montrer comment utiliser KadiPy
│
├── notebooks/                       # Démonstrations pédagogiques, scientifiques et cas d'utilisation complets
│
├── tests/                           # Ensemble des tests fonctionnels, scientifiques, structurels et non fonctionnels
│   ├── unit/                        # fonction et composant individuellement
│   ├── property/                    # invariants mathématiques et scientifiques sur différentes entrées
│   ├── integration/                 # interactions entre modules et fournisseurs
│   ├── system/                      # scénarios complets UC-1 à UC-10
│   ├── security/                    # vulnérabilités, secrets et comportements dangereux
│   ├── performance/                 # temps d'exécution et consommation mémoire
│   ├── fixtures/                    # jeux de données de test et objets réutilisables
│   └── reference/                   # ésultats de référence et oracles scientifiques
│
├── tools/                           # Scripts internes de maintenance, de validation et de génération de rapports
│
├── kadi/                            # Paquet Python contenant l'implémentation de la bibliothèque
│
├── .gitignore                       # fichiers et répertoires exclus de Git
├── .pre-commit-config.yaml          # contrôles exécutés avant les commits
├── AGENTS.md                        # les instructions et règles que les agents IA doivent respecter pendant le développement
├── CHANGELOG.md                     # historique des versions et modifications
├── CONTRIBUTING.md                  # règles de contribution au projet
├── LICENSE                          # conditions d'utilisation et de distribution open source
├── mkdocs.yml                       # configuration de génération de la documentation
├── noxfile.py                       # automatisation des environnements et tâches de validation
├── pyproject.toml                   # métadonnées, dépendances, extras et configuration des outils Python
├── README.md                        # présentation du projet, installation et démarrage rapide
├── requirements-dev.txt             # les dépendances dév nécessaires au développement et aux tests
└── uv.lock                          # verrouillage des dépendances
```

Remarques sur le nommage :
- `io`, `processing`, `weather` et `market` sont des noms anglais. `io` masque le nom de la bibliothèque standard uniquement dans l'espace de noms du paquet ; si cela crée une ambiguïté à l'import, le renommer en `files` (décision D2).
- Le nom de paquet `kadi` est une marque. Il reste la seule exception à la règle de nommage en anglais (décision D1).

### 3.3 Règles de couches

Appliquées avec import-linter (section 9) :

```
kadi.io            -> (bibliothèque standard et tiers uniquement)
kadi.cache         -> kadi.errors, kadi.config
kadi._http         -> kadi.errors, kadi.config
kadi.processing    -> kadi.io, kadi.errors
kadi.weather       -> kadi.io, kadi.cache, kadi._http, kadi.errors
kadi.market        -> kadi.io, kadi.cache, kadi._http, kadi.errors, kadi.weather (optionnel)
```

- `kadi.weather` et `kadi.market` ne doivent pas s'importer mutuellement. `Market` reçoit les données météo via un `Protocol` (interface structurelle), et non via une classe concrète.
- Aucun module n'importe le paquet de premier niveau `kadi`.
- Les modules dont le nom commence par `_` sont privés et ne peuvent pas être importés depuis l'extérieur du paquet.

### 3.4 API publique

```python
import kadi

# Lecture et écriture
df = kadi.io.read_csv("survey.csv")
kadi.io.write(df, "survey.xlsx")

# Préparation des données
clean, report = kadi.processing.clean(df, duplicates=True, impute="median", outliers="iqr")
ok, errors = kadi.processing.validate(clean, schema={"crop": "str", "price_xof_kg": "float"})

# Météo
w = kadi.Weather(lat=9.33, lon=2.63, name="Parakou")
w.onset()
w.cessation()
w.growing_degree_days("maize", start="2026-05-15")
w.drought(method="spi", window=3)
w.water_balance(crop="maize", soil="loamy")

# Marché
m = kadi.Market(lat=9.33, lon=2.63, location="Parakou", weather=w)
m.prices("maize", days=90)
m.arbitrage("maize", origin="Parakou", destination="Cotonou", tonnes=10)
m.storage("maize", tonnes=5, months=3)
m.logistics.cost("Parakou", "Cotonou", crop="tomato")
```

### 3.5 Table de correspondance des noms (ancien vers nouveau)

| Actuel | Nouveau | Raison |
|---|---|---|
| `kadi.kidas` | `kadi.processing` | Décrit le contenu ; anglais |
| `WeatherSession` | `Weather` | Déjà exposé sous `Weather` ; abandonner l'ancien nom |
| `MarketPricing`, `Pricing` | fonctions de `kadi.market.prices` | Module, pas une classe |
| `DecisionSupport`, `Advisor` | `Market.arbitrage`, `Market.storage`, `Market.portfolio` | Méthodes de la façade |
| `DataCleaner`, `Cleaner` | `kadi.processing.clean` | Fonctions |
| `onset_1`, `onset_2` | champs typés du résultat | Anglais, typé |
| `prix_median` | `median_price` | Anglais |
| `recommandation` | `recommendation` | Anglais |
| `gain_net_total_cfa` | `net_gain_xof` | Anglais, unité dans le nom |
| `repartition_hectares` | `area_ha` | Anglais |
| `mois_pic`, `mois_creux` | `peak_months`, `low_months` | Anglais |
| `prob_pluie` | `rain_probability` | Anglais |
| `is_simulated`, `is_sim`, `sim` | `simulated` | Un seul drapeau |
| `_fetch_with_retry`, `fetch_with_retry` | `kadi._http.get` | Une seule aide |
| `transfer_cost` | `logistics.cost` | Court |
| `Location.climate_regime` | `Location.regime` | Court |

Les termes du domaine sont conservés car ce sont les termes anglais standard de l'agronomie : `onset`, `cessation`, `gdd`, `et0`, `spi`, `markov`, `hurst`. Les noms propres d'algorithmes et de jeux de données (`Sivakumar`, `Walter-Anyadike`, `CHIRPS`, `WFP`, `HAPI`) sont conservés.

### 3.6 Contrats de données

Les schémas canoniques des DataFrames sont définis en un seul endroit et vérifiés à la frontière de chaque fonction publique.

- **Table des prix** : `date` (datetime64, date UTC), `market` (str), `crop` (str, code de type FAO), `price_xof_kg` (float64), `simulated` (bool), `source` (str).
- **Table météo journalière** : `date` (datetime64), `temp_min_c`, `temp_max_c`, `precip_mm` (float64), `source` (str).
- **Unités** : XOF par kg, millimètres, degrés Celsius, hectares, tonnes. Les unités figurent dans le nom des colonnes ou des champs.

### 3.7 Modèle d'erreurs

```
KadiError
├── SourceUnavailableError   # source réseau ou fichier inaccessible
├── DataError                # données absentes ou insuffisantes pour le calcul demandé
├── ValidationError          # argument invalide ou contrôle de données échoué
└── ConfigurationError       # réglages absents ou invalides
```

Les erreurs portent l'argument fautif et un message en anglais. Les avertissements sont réservés aux problèmes de qualité de données récupérables et ne servent jamais à masquer un repli.

### 3.8 Politique de simulation

- Par défaut : `simulated=False`. Un appel qui ne peut pas obtenir de données réelles lève `SourceUnavailableError`.
- `simulated=True` est un argument explicite de la façade (`Market(..., simulated=True)`). Il produit des données synthétiques déterministes et marque chaque sortie `simulated=True`.
- Tout résultat combinant des entrées réelles et simulées est marqué `simulated=True`.
- Les sorties de décision (`arbitrage`, `storage`, `portfolio`) incluent `simulated`, `input_provenance` et un champ `confidence`.

### 3.9 Cache

- Un seul module, `kadi.cache`, reposant sur le module standard `sqlite3`.
- Les charges utiles sont sérialisées en Parquet (via `pyarrow`, extra optionnel) ou en Arrow IPC. Aucun pickle.
- Chaque entrée stocke sa source, sa date de récupération et une version de schéma. Un changement de schéma invalide les entrées.
- Le TTL est défini par appel, et non dans une configuration globale.

### 3.10 Configuration

- `kadi.config.Settings` est une dataclass figée.
- `kadi.config.load()` lit explicitement les variables d'environnement. Rien n'est lu à l'import.
- Les constantes métier (coût de stockage, taux d'opportunité, aversion au risque, rendements) sont des paramètres avec des valeurs par défaut documentées, regroupés dans `kadi.market.defaults`. Elles ne sont pas cachées dans les fonctions. Le prix du carburant ne possède aucune valeur de repli par défaut : il doit être fourni explicitement (argument, variable `KADI_FUEL_PRICE_XOF_L` ou fichier local), sinon `ConfigurationError` est levée (`FR-MA-34`, `FR-MA-35`).

### 3.11 Couche HTTP

- Une seule fonction, `kadi._http.get` (et `post`), avec délai d'attente obligatoire, retry avec backoff exponentiel sur les codes d'état transitoires, un objet de limitation de débit par hôte (sans état global), et HTTPS imposé.
- Le type de contenu des réponses est vérifié avant l'analyse.

---

## 4. Cas d'utilisation (noyau de référence Phase 0 ; périmètre complet UC-1 à UC-10 dans `USE-CASE.md`)

À la fin du développement, la bibliothèque doit couvrir l'ensemble des 10 cas d'utilisation définis dans `REFACTOR-2.0.0/USE-CASE.md` (`UC-1` à `UC-10`). Les cinq cas ci-dessous constituent le noyau de référence capturé dès la Phase 0. Chaque cas d'utilisation donne lieu à un test système.

**UC1 — Préparer une enquête de prix**
- Acteur : agronome ou chargé de données.
- Précondition : un fichier d'enquête CSV ou Excel avec des prix en unités mixtes.
- Scénario principal : lecture, nettoyage (doublons, valeurs manquantes, valeurs aberrantes), validation du schéma et des plages, normalisation des noms de cultures et des unités, écriture d'un fichier propre.
- Résultat : une table propre et un rapport avec le nombre de chaque opération.
- Chemins d'erreur : fichier illisible, colonne obligatoire absente, unité inconnue.

**UC2 — Caractériser la saison d'une localité**
- Acteur : agronome ou conseiller de terrain.
- Précondition : coordonnées dans la zone d'étude ; fournisseurs météo joignables ou données en cache présentes.
- Scénario principal : début de saison, fin de saison, degrés-jours de croissance à date, indice de sécheresse.
- Résultat : résultats datés, avec l'algorithme et la zone utilisés.
- Chemins d'erreur : aucune donnée de pluie, coordonnées hors zone d'étude, séries lacunaires (`DataError` explicite).

**UC3 — Bilan hydrique d'une parcelle**
- Acteur : agronome.
- Précondition : données de UC2 pour la localité ; classe de sol et culture choisies.
- Scénario principal : ET0, coefficient cultural, bilan hydrique journalier, indice de stress.
- Résultat : table journalière et statistiques de synthèse.
- Chemins d'erreur : classe de sol inconnue, culture inconnue.

**UC4 — Décision de commercialisation**
- Acteur : responsable de coopérative.
- Précondition : historique de prix du marché ; données de coût de transport.
- Scénario principal : synthèse des prix, arbitrage spatial, stockage ou vente, allocation de portefeuille.
- Résultat : recommandation avec gain net, confiance et provenance de chaque entrée.
- Chemins d'erreur : aucune donnée de prix réelle (erreur explicite, ou sortie simulée uniquement si demandée).

**UC5 — Coût de transport tenant compte de la météo**
- Acteur : planificateur logistique.
- Précondition : objet météo de UC2 ; itinéraire entre deux marchés.
- Scénario principal : distance, facteur routier ajusté à la pluie, perte de qualité par culture.
- Résultat : décomposition du coût avec chaque facteur et sa source.
- Chemins d'erreur : service de routage indisponible (erreur explicite, aucune distance par défaut silencieuse).

---

## 5. Stratégie de tests

### 5.1 Niveaux

| Niveau | Périmètre | Dépendances | Exécution | Porte |
|---|---|---|---|---|
| Unitaire | Une fonction pure | Aucune | Chaque commit | Doit passer |
| Basé sur les propriétés | Invariants sur des entrées générées | Aucune | Chaque commit | Doit passer |
| Intégration | Une façade avec ses fournisseurs, HTTP simulé au niveau transport | `responses` | Chaque pull request | Doit passer |
| Système (acceptation) | UC-1 à UC-10 de bout en bout (`USE-CASE.md`), sur données versionnées | Données de test dans `tests/reference/` et `tests/fixtures/` | Chaque pull request | Doit passer |
| Référence (caractérisation) | Sorties des scénarios v1.2.2, plus les changements approuvés | Fichiers CSV et JSON figés | Chaque pull request | Les écarts nécessitent une demande de changement approuvée |
| Réseau | Appels réels à Open-Meteo, WFP, OSRM | Internet | Nocturne | Signalé, non bloquant |
| Notebook | Chaque notebook d'exemple s'exécute sans erreur | Données de test | Release | Doit passer |
| Benchmark | Budgets de performance | Profil matériel fixe | Nocturne | Une régression au-delà du budget bloque la release |
| Injection de fautes | Délais dépassés, réponses malformées, données partielles | `responses` | Chaque pull request | Doit passer |
| Sécurité | Analyse statique et des dépendances | Outils | Chaque pull request | Aucune faille de gravité élevée |
| Compatibilité | Matrice Python × OS × pandas | Runners CI | Release | Doit passer |

### 5.2 Oracles (d'où vient la valeur attendue)

- **ET0 (Hargreaves, Penman-Monteith)** : exemples résolus du document FAO d'irrigation et de drainage n° 56.
- **SPI** : valeurs de référence publiées pour une série de pluies fixe, calculées indépendamment avec une implémentation de référence et validées par un agronome.
- **Début et fin de saison** : séries synthétiques construites à la main, dont la date attendue est connue par construction.
- **Degrés-jours de croissance** : arithmétique sur des séries de températures synthétiques.
- **Conversion d'unités** : arithmétique exacte à partir de la table des facteurs.
- **Sorties de référence** : sorties de la version v1.2.2, capturées avant toute modification du code.

### 5.3 Règles

- Ne simuler qu'à la frontière de transport (réponses HTTP, système de fichiers pour les chemins d'erreur). Ne jamais simuler des fonctions privées.
- Un test vérifie un seul comportement. Les noms décrivent le comportement (`test_onset_returns_none_without_trigger_day`), pas un numéro de ticket.
- Les comparaisons de nombres flottants utilisent des tolérances explicites, indiquées dans le test.
- Chaque test qui couvre une exigence porte un marqueur, par exemple `@pytest.mark.requirement("FR-012")`, afin de générer une matrice de traçabilité.
- Les tests basés sur les propriétés vérifient des invariants tels que : `réserve en eau + déficit = eau disponible totale` ; une pluie plus forte ne diminue jamais la pluie efficace ; la fin de saison n'est jamais antérieure au début ; la somme des surfaces allouées ne dépasse jamais les terres disponibles.
- Aucun test ne dépend de la date du jour, du fuseau horaire local ou du réseau, sauf les tests du niveau réseau.
- Les générateurs aléatoires sont initialisés avec une graine fixe.

### 5.4 Couverture et portes de qualité

- Couverture de lignes et de branches : au moins 90 % pour `kadi.processing`, `kadi.weather`, `kadi.io` ; au moins 85 % pour l'ensemble du paquet.
- Score de mutation (mutmut) d'au moins 70 % sur les modules de formules pures (`water.py`, `drought.py`, `season.py`, `growth.py`).
- Chaque fonction publique a au moins un test unitaire et une vérification système ou de référence.

---

## 6. Exigences non fonctionnelles (valeurs initiales à valider par rapport à la référence)

Ce sont des propositions. Chaque valeur sera confirmée par la mesure de la v1.2.2 et du premier build de la v2.0 sur le même profil matériel.

| Domaine | Mesure | Budget proposé |
|---|---|---|
| Performance | Bilan hydrique, 10 ans de données journalières | < 0,5 s |
| Performance | Début et fin de saison, 30 ans de données journalières | < 0,2 s |
| Performance | Lecture d'un CSV de 100 000 lignes | < 1 s |
| Performance | Lecture d'une série de prix en cache | < 50 ms |
| Ressources | Pic de mémoire du pipeline sur 100 000 lignes | < 300 Mo |
| Fiabilité | Comportement lors d'un délai dépassé du fournisseur | Erreur typée après un nombre borné de retries, aucun blocage |
| Fiabilité | Comportement sur réponse malformée | `SourceUnavailableError` ou `DataError`, jamais un résultat partiel silencieux |
| Sécurité | Ni pickle, ni `eval`, ni `exec`, ni appel shell | Imposé par Bandit et un contrôle spécifique |
| Sécurité | HTTPS uniquement pour les requêtes sortantes | Imposé par `_http` et un test |
| Sécurité | Aucun secret dans le code source ou l'historique | Détecteur de secrets en pre-commit et en CI |
| Compatibilité | Python 3.12, 3.13, 3.14, 3.15, 3.16 (selon disponibilité runners) | Matrice CI |
| Compatibilité | pandas minimum et dernière version 2.x | Matrice CI |
| Compatibilité | Linux, Windows, macOS | Matrice CI |
| Portabilité | Taille et nombre de dépendances de l'installation de base | Mesurés à chaque release ; toute hausse exige une demande de changement |
| Installabilité | Installation propre depuis le wheel, puis import et exécution de UC2 | Test de release |
| Maintenabilité | Complexité cyclomatique par fonction | 10 au maximum (radon) |
| Maintenabilité | Violations de couches | Zéro (import-linter) |
| Maintenabilité | Code mort | Zéro (vulture, relu) |
| Utilisabilité | Noms publics en anglais | Aucune exception hors décision D1 |
| Utilisabilité | Couverture des docstrings de l'API publique | 100 % (interrogate) |
| Sûreté | Sorties de décision sans provenance | Zéro (test sur chaque fonction de décision) |
| Sûreté | Données simulées présentées comme réelles | Zéro (test sur chaque façade) |

---

## 7. Ce qui doit disparaître

| Élément | Raison | Remplacement | Phase |
|---|---|---|---|
| `kadi/market/data_ingestion.py` | Client WFP en double | `kadi.market.prices` | 5 |
| `kadi/market/_cache.py`, `kadi/kidas/cache.py` | Caches en double | `kadi.cache` | 2 |
| `kadi/kidas/sources/`, `kadi/_sources/` | Doublon, dépendance inversée | `kadi.io` et fournisseurs | 3–4 |
| `kadi/kidas/normalizer.py`, `kadi/market/_normalization.py` | Tables de cultures en double | `kadi.processing.crops` | 3 |
| Toutes les tables `_DEPRECATED` et shims `__getattr__` | Coût de maintenance ; aucun utilisateur à protéger dans une réécriture | Guide de correspondance des anciens noms dans `docs/migration.md` | 7 |
| `**kwargs` qui avalent les paramètres | Masque les erreurs | Arguments nommés explicites | toutes |
| Désérialisation pickle | Risque d'exécution de code | Charges utiles Parquet ou Arrow | 2 |
| Création de répertoires à l'import dans `config.py` | Effet de bord | `kadi.config.load()` | 2 |
| Replis silencieux (prix, distance, carburant, rendements) | Masque des résultats peu fiables | Erreurs typées, `simulated=True` explicite | 5 |
| Constantes codées en dur dans les fonctions | Non paramétrables, non documentées | `kadi.market.defaults` | 5 |
| Lecture à l'exécution d'une configuration carburant distante | Risque de disponibilité et d'intégrité | Paramètre explicite ou fichier local | 5 |
| Appel HTTP à OSRM | Transport non sécurisé | Point d'accès HTTPS, ou URL de base configurable | 5 |
| Variable globale `_derniere_requete_nominatim` | État mutable partagé | Objet de limitation de débit détenu par le client | 4–5 |
| `scripts/test_wfp_api.py` | Importe des noms supprimés | Réécrit en test réseau | 6 |
| `scripts/setup_offline_data.py` | Importe des noms privés | Réécrit sur l'API publique | 6 |
| `config/scrap_fuel.py` et `beautifulsoup4` | Hors du périmètre de la bibliothèque | Répertoire d'outils séparé ou dépôt distinct | 6 |
| Références à `kadi/_ml/` et `MODELS_DIR` | Le module n'existe pas | Supprimé | 2 |
| `docs/dev/` (analyses, suivis, plans de renommage) | Documents de processus mêlés à la documentation utilisateur | Archivés hors du dépôt ; les décisions vont dans des ADR | 1 |
| Dates de `ROADMAP.md` | Non liées au travail | Jalons GitHub | 1 |
| Fichiers `tests/test_issue_*.py` | Nommés d'après des tickets | Tests nommés selon le comportement, par module | 6 |
| Dépendances `Unidecode`, `geopy`, `joblib`, `dask` | Non utilisées dans le code examiné | Supprimées après confirmation par `deptry` | 2 |
| Docstrings, commentaires et documentation en français | Règle de langue | Réécriture en anglais | 6 |
| Notebooks utilisant l'ancienne API (environ 25 sur 30) | Obsolètes | Cinq notebooks, un par cas d'utilisation | 6 |
| Identifiant dans l'historique git | Exposition possible | Révocation si réel ; réécriture de l'historique selon une procédure documentée | 0 |

---

## 8. Règles

### 8.1 Nommage

- Les noms de classes, fonctions, méthodes, attributs et paramètres sont en anglais, courts, et suivent la PEP 8 (`snake_case` pour fonctions et variables, `CapWords` pour les classes, `UPPER_CASE` pour les constantes).
- Les noms suivent les conventions de pandas : verbes pour les actions (`read_csv`, `clean`), noms pour les propriétés, `is_` ou `has_` uniquement pour les booléens.
- Les unités figurent en suffixe (`_xof_kg`, `_mm`, `_c`, `_ha`).
- Les abréviations ne sont autorisées que lorsqu'elles sont standard dans le domaine (liste en section 3.5). Aucune nouvelle abréviation.
- Les noms privés commencent par `_`.
- Aucun nom ne doit révéler un attribut personnel ou sensible.

### 8.2 Documentation et commentaires

- Toutes les docstrings, tous les commentaires, messages d'erreur et documents sont en anglais.
- Les docstrings suivent le style Google, avec les sections `Args`, `Returns`, `Raises` et `Example` pour les fonctions publiques.
- Chaque fonction publique a un exemple exécutable en doctest.
- Les commentaires expliquent le pourquoi, pas le quoi. Les formules citent leur source (article, numéro de document FAO, numéro d'équation).

### 8.3 Code

- Les annotations de types sont obligatoires sur les fonctions publiques. `mypy --strict` passe sur `kadi/`.
- Aucun `print`. La journalisation utilise le module standard `logging` sous le logger `kadi`.
- Aucun `except` nu. Les exceptions sont interceptées le plus étroitement possible et relevées sous forme de sous-classes de `KadiError`, avec leur contexte.
- Aucun argument par défaut mutable. Aucun état au niveau module qui change à l'exécution.
- Aucun `eval`, `exec`, `pickle`, `shell=True`, ni `yaml.load` sans chargeur sûr.
- Les dates suivent l'ISO 8601. Les horodatages sont en UTC avec fuseau explicite.
- Les fonctions ne dépassent pas 50 lignes ni une complexité cyclomatique de 10.

### 8.4 Processus

- Chaque modification suit la section 10.
- Les messages de commit suivent Conventional Commits.
- Les branches sont nommées `feature/<nom-court>`, `fix/<nom-court>`, `docs/<nom-court>`.
- Les pull requests exigent une approbation, et deux pour les modifications de `kadi/processing`, `kadi/weather` ou `kadi/market`. Un relecteur du domaine approuve les modifications de formules agronomiques.
- Branche `main` protégée : la CI doit passer, aucun push direct.

### 8.5 Décisions d'architecture

- Chaque décision importante est consignée sous forme d'ADR dans `docs/adr/`, numérotée, avec un statut (proposée, acceptée, remplacée).

---

## 9. Outils

### 9.1 Développement

| Usage | Outil |
|---|---|
| Environnement et verrouillage | `uv` avec un fichier de verrouillage versionné |
| Empaquetage | `pyproject.toml` (PEP 621), construction avec `build` |
| Lint et formatage | `ruff` (lint et format) |
| Vérification de types | `mypy --strict` sur `kadi/` |
| Hooks de pre-commit | `pre-commit` (ruff, mypy, detect-secrets) |
| Style des docstrings | règles `D` de `ruff` (pydocstyle) |
| Construction de la documentation | `mkdocs-material`, `mkdocstrings[python]` |
| Couverture des docstrings | `interrogate` |
| Exécutions multi-environnements | `nox` |

### 9.2 Tests fonctionnels

| Usage | Outil |
|---|---|
| Lanceur de tests | `pytest`, `pytest-xdist` |
| Tests basés sur les propriétés | `hypothesis` |
| Simulation HTTP au niveau transport | `responses` |
| Délai par test | `pytest-timeout` |
| Sorties de référence (caractérisation) | `pytest-regressions` ou fichiers CSV et JSON versionnés |
| Exécution des notebooks | `nbmake` |
| Doctests | `pytest --doctest-modules` |

### 9.3 Tests non fonctionnels

| Usage | Outil |
|---|---|
| Benchmarks de performance | `pytest-benchmark` |
| Profilage mémoire | `memray` (via `pytest-memray`) |
| Injection de fautes | `responses` avec exceptions et corps malformés ; `hypothesis` sur les entrées |
| Sécurité, analyse statique | `bandit`, CodeQL |
| Vulnérabilités des dépendances | `pip-audit`, Dependabot |
| Détection de secrets | `detect-secrets` (pre-commit), `gitleaks` (CI) |
| Conformité des licences | `pip-licenses` |
| Matrice de compatibilité | Matrice GitHub Actions (OS × Python × pandas) |
| Test d'installation | Construire un wheel, l'installer dans un environnement propre, exécuter UC2 |

### 9.4 Tests structurels

| Usage | Outil |
|---|---|
| Couverture de lignes et de branches | `coverage.py` via `pytest-cov` |
| Tests de mutation | `mutmut` sur les modules de formules |
| Règles de couches | `import-linter` |
| Complexité cyclomatique | `radon` et `xenon` |
| Code mort | `vulture` (relu manuellement) |
| Dépendances inutilisées ou manquantes | `deptry` |
| Couverture des types | rapports `mypy` |

### 9.5 Gestion des changements et traçabilité

| Usage | Outil |
|---|---|
| Demandes de changement | Issues GitHub avec le modèle de demande de changement (section 10.2) |
| Suivi du travail | GitHub Projects avec les états de la section 10.3 |
| Modèle de pull request | `.github/pull_request_template.md` avec liste de contrôle d'impact |
| Responsabilités | `CODEOWNERS` |
| Protection de branche | Vérifications de statut et relectures requises |
| Journal des modifications | Généré à partir de Conventional Commits (`release-please`) |
| Décisions d'architecture | ADR dans `docs/adr/` |
| Matrice de traçabilité | Script qui relie les marqueurs d'exigences dans les tests, les identifiants de demande de changement dans les commits et les résultats de tests |
| Releases | Tags signés, releases GitHub, PyPI via publication de confiance |

---

## 10. Gestion des changements

### 10.1 Principe

Toute modification du code, des données, de la configuration, de la documentation ou des tests passe par une demande de changement (DC), une analyse d'impact et une approbation. Les exceptions sont les changements d'urgence, traités en section 10.5.

### 10.2 Modèle de demande de changement

```markdown
# DC-<numéro> : <titre court>

- Demandeur :
- Date :
- Type : fonctionnalité | correctif | refactorisation | documentation | sécurité | données | dépendance

- Exigences liées : FR-xxx, NFR-xxx
- Cas d'utilisation liés : UC-x

## Description
Ce qui change et pourquoi.

## Comportement actuel
Ce que fait le code aujourd'hui (citer la version et, le cas échéant, le test de référence).

## Comportement proposé
Ce qu'il doit faire après le changement.

## Analyse d'impact
- API publique (noms, signatures, champs de retour) : aucun | ajout | rupture
- Contrats de données (schémas, unités) : aucun | ajout | rupture
- Sorties de référence modifiées : liste, avec justification
- Tests à ajouter ou modifier :
- Impact sur la performance (budget section 6) : aucun | dans le budget | dépassement (justifier)
- Impact sur la sécurité : aucun | décrire
- Impact sur la sûreté des sorties de décision : aucun | décrire
- Dépendances ajoutées ou supprimées :
- Documentation à mettre à jour :
- Migration nécessaire pour les utilisateurs : aucune | décrire dans docs/migration.md

## Risques et atténuation

## Approbation
- Mainteneur :
- Relecteur du domaine (formules agronomiques ou sources de données) :
- Relecteur sécurité (réseau, sérialisation ou identifiants) :
```

### 10.3 États

1. **Proposée** : DC déposée avec sa description.
2. **Analysée** : analyse d'impact terminée, relue par le mainteneur.
3. **Approuvée** : approbations consignées sur la DC.
4. **Implémentée** : code, tests et documentation fusionnés dans une pull request liée à la DC.
5. **Vérifiée** : CI verte, écarts de référence (le cas échéant) relus, performance dans le budget.
6. **Clôturée** : notes de version mises à jour, matrice de traçabilité régénérée.

Les DC rejetées sont fermées, avec le motif consigné.

### 10.4 Règles d'approbation

- Les ruptures de l'API publique ou des contrats de données exigent l'approbation du mainteneur et une note de migration.
- Les modifications de formules agronomiques exigent l'approbation d'un relecteur du domaine et un nouveau test d'oracle.
- Les modifications de la gestion réseau, de la sérialisation ou des identifiants exigent l'approbation d'un relecteur sécurité.
- Toute nouvelle dépendance exige une justification et une vérification de licence.
- Toute modification des sorties de référence exige que le relecteur confirme que la nouvelle sortie est correcte.

### 10.5 Changements d'urgence

- Autorisés pour les correctifs de sécurité et les corruptions de données.
- Mis en œuvre d'abord, puis la DC est déposée dans le jour ouvré suivant, avec l'analyse d'impact complétée a posteriori.
- Une revue post-implémentation est consignée sur la DC.

### 10.6 Traçabilité

- Les exigences ont des identifiants (`FR-xxx`, `NFR-xxx`).
- Les tests portent des marqueurs d'exigences.
- Les commits et pull requests référencent le numéro de DC.
- Le script de traçabilité produit un tableau : exigence, DC, pull request, tests, résultat. Il s'exécute en CI à chaque release.

---

## 11. Plan et critères de sortie

| Phase | Contenu | Critères de sortie |
|---|---|---|
| 0 | Figer la v1.2.2 ; capturer les sorties de référence de UC1–UC5 ; mesurer la performance de base ; révoquer et purger l'identifiant s'il est réel ; trancher D1–D5 | Fichiers de référence committés ; rapport de référence ; décisions consignées en ADR |
| 1 | Processus et outillage : modèles de dépôt, portes CI, pre-commit, ruff, mypy, import-linter, couverture, dossier ADR, modèle de DC | La CI s'exécute sur un squelette vide avec toutes les portes |
| 2 | Socle : `errors`, `config`, `cache`, `_http`, `_types` | Tests unitaires et de propriétés réussis ; aucun pickle ; aucune entrée-sortie à l'import |
| 3 | `kadi.io` et `kadi.processing` | Test système UC1 réussi ; écarts de référence approuvés |
| 4 | `kadi.weather` | UC2 et UC3 réussis ; SPI, ET0, GDD, début de saison conformes aux oracles |
| 5 | `kadi.market` | UC4 et UC5 réussis ; aucun repli silencieux ; politique de simulation testée sur chaque façade |
| 6 | Durcissement : analyses de sécurité, injection de fautes, benchmarks, tests de mutation, réécriture anglaise de la documentation, cinq notebooks | Toutes les portes non fonctionnelles passent ; la documentation se construit |
| 7 | Release 2.0.0 : guide de migration, journal des modifications, matrice de traçabilité, tag signé | Matrice de compatibilité verte ; test d'installation vert |

Règle pour les phases 3 à 5 : la réécriture se fait sur une branche. Chaque module n'est fusionné que lorsque tous ses écarts de référence sont couverts par des DC approuvées.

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

## 12. Décisions ouvertes

| ID | Question | Proposition |
|---|---|---|
| D1 | Conserver `kadi` comme nom de paquet ? | **Acceptée (ADR-0001) :** Oui (`kadipy` sur PyPI, `kadi` à l'import) |
| D2 | Nom du module d'entrées-sorties : `io` ou `files` ? | **Acceptée (ADR-0002) :** `kadi.io` |
| D3 | Nom du module de préparation des données : `data` ou `processing` ? | **Acceptée (ADR-0003) :** `kadi.processing` |
| D4 | Compatibilité ascendante : aucune, ou une version avec avertissements ? | **Acceptée (ADR-0004) :** Aucune, avec `docs/migration.md` obligatoire |
| D5 | Version minimale de Python | **Acceptée (ADR-0005) :** Python `>=3.12` (cible 3.12, 3.13, 3.14, 3.15, 3.16) |
| D6 | CHIRPS : extra optionnel, ou retiré de la v2.0 ? | Extra optionnel, derrière l'extra `geo` |
| D7 | Conserver le modèle de prévision des prix de vente ? | Conserver, étiqueté expérimental, hors de la promesse de stabilité |

## 13. Registre des risques

| Risque | Probabilité | Impact | Atténuation |
|---|---|---|---|
| La réécriture réintroduit un bug | Élevée | Élevé | Sorties de référence, tests de propriétés, fusions conditionnées par phase |
| Une formule agronomique est modifiée silencieusement | Moyenne | Élevé | Tests d'oracle, relecture du domaine, DC pour toute modification de formule |
| Les utilisateurs de la v1.x sont impactés | Élevée | Moyen | Guide de migration, politique de version claire, v1.2.x maintenue pour les correctifs critiques |
| Les sorties de décision sont mal utilisées par les agriculteurs | Moyenne | Élevé | Champs de provenance et de confiance, documentation des limites, aucune simulation silencieuse |
| Exposition d'un identifiant | Faible à moyenne | Élevé | Révocation si réel, réécriture de l'historique, détection de secrets |
| Dérive du périmètre pendant la réécriture | Élevée | Moyen | DC pour tout ajout de périmètre, phases avec critères de sortie |
| Régression de performance | Moyenne | Moyen | Benchmarks en CI nocturne, budgets de la section 6 |