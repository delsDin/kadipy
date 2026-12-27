# T12 - Plan d'intégration et de validation des cas d'utilisation

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 |
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| Phase | 3 - I/O et préparation des données |
| Lot | T12 - Intégration et validation des cas d'utilisation |
| Document de référence | `docs/process/phase-3/01-plan-implementation-io-processing.md`, sections 8 à 13 |
| Branche de travail | `test/phase3-t12-use-case-validation` |
| SHA de départ fonctionnel (fusion T11, PR #343) | `3f9718c5963a15761b7ff6ecb46b41f3ac9eeb2b` (`3f9718c`) |
| SHA de branchement (après clôture doc T11, PR #344) | `1ce1e95` |
| Environnement | `.kadi_venv`, uv, Python 3.12 / 3.13 / 3.14 (local : Python 3.14.4) |
| Statut du plan | Fusionné dans `refactor/v2.0.0` (PR #345, SHA `6279dceb54d4ad914630bf0c33037b8c298615ac`) |
| Références normatives | `EXIGENCE.md`, `USE-CASE.md`, `DEMARCHE-REFACTORISATION.md`, `io-contracts.md`, `processing-contracts.md`, `dataframe-contracts.md`, ADR-0002, ADR-0003, ADR-0004, ADR-0008, CC-05, CC-07, CC-15 |

> **Suivi d'exécution :** T11 (PR #343) a été fusionné dans `refactor/v2.0.0` au SHA `3f9718c5963a15761b7ff6ecb46b41f3ac9eeb2b`, suivi de sa clôture documentaire (PR #344, `1ce1e95`). La branche `test/phase3-t12-use-case-validation` conserve `3f9718c` comme SHA de référence fonctionnel de T12. Sur la PR #345, tous les contrôles CI bloquants sont verts sur `9613edc` et `aaecc97` : job bloquant `offline-integration` (`24 passed, 1 warning in 3.30s` sur `aaecc97`), matrices Python 3.12 / 3.13 / 3.14 (`1127 passed, 1 skipped, 4 deselected`), `Excel optional extra`, `Quality` (7/7 jobs) et `Secrets Scan` (`Gitleaks`). Le job réseau réel non bloquant (`continue-on-error: true`) sur `9613edc` s'est terminé le 2026-12-26 à 21:34 UTC avec `2 passed` (`test_forecast_integration`, `test_historical_integration`) et `2 failed` (`test_phenology_and_hydrology_integration`, `test_risk_indicators_integration` : timeouts pytest > 60 s et avertissements externes CHIRPS `HTTP 403`), strictement distincts des 24 tests hors ligne. La PR #345 a été approuvée par le mainteneur et fusionnée dans `refactor/v2.0.0` au SHA `6279dceb54d4ad914630bf0c33037b8c298615ac` (`6279dce`).

## 1. Objectif

Valider de bout en bout les trois cas d'utilisation relevant de la Phase 3, en vérifiant que les API publiques de `kadi.io` et `kadi.processing` composent correctement les fonctionnalités livrées dans les lots précédents :

- **UC-1 - Préparer une enquête de prix :** lire une source CSV ou Excel, nettoyer les données, les normaliser, les valider puis exporter le résultat.
- **UC-7 - Exécuter un pipeline reproductible avec cache :** déclarer un pipeline, le sérialiser, le reconstruire, l'exécuter et démontrer le comportement du cache et de son invalidation.
- **UC-10 - Analyser la qualité d'un fichier avant utilisation :** inspecter une source avec `info` et `ping`, lire les données, calculer leur qualité et produire un rapport de validation exploitable.

T12 ne doit pas réimplémenter les modules. Il doit établir, au moyen de scénarios observables, que les contrats définis dans `io-contracts.md`, `processing-contracts.md` et `dataframe-contracts.md` sont respectés lorsqu'ils sont utilisés ensemble.

## 2. État d'entrée et inventaire à confirmer

### 2.1 Dépendance à T11

T11 retire le package historique `kadi.kidas`, préserve les composants différés et étend les contrôles de sécurité. T12 dépend de cette intégration :

- `kadi.kidas` ne doit plus être importable ;
- les scénarios doivent utiliser les API publiques v2 ;
- `kadi.cache.CacheStore` et `CacheStorePipelineAdapter` restent l'implémentation du cache partagé ;
- aucun cache parallèle ni mécanisme `pickle` ne doit être introduit ;
- `kadi/_legacy/`, `kadi/_sources/`, `kadi.exceptions` et `tests/reference/` restent préservés selon les décisions ratifiées pour T11.

Avant le premier changement, relever le SHA exact de `refactor/v2.0.0`, vérifier que T11 est fusionné et relire les statuts CI de cette tête.

### 2.2 Tests d'intégration déjà repérés sur la tête de PR #343

L'état consulté de la PR #343 contient déjà les suites suivantes :

| Fichier existant (état d'entrée PR #343, déplacé en T12 sous `tests/integration/io_processing/`) | Couverture constatée | Travail réalisé en T12 |
|---|---|---|
| `tests/integration/io_processing/test_uc1_uc10_e2e.py` (anciennement `tests/integrations/io_processing/`) | UC-1 : ingestion CSV, nettoyage, normalisation de colonnes, conversions d'unités et de devise, association de cultures/marchés via des mappings injectés, export et relecture. UC-10 : écriture/lecture JSON, `ping`, `info`, validation de schéma, plages, coordonnées, unicité, références et score qualité. | Complété par `tests/integration/io_processing/v2/test_uc1_price_survey.py` (validation + clé métier, Excel multi-feuilles A1/A2, validation négative A3, erreurs `UC-E1-a..e`, oracle gelé) et `v2/test_uc10_file_quality.py` (streaming CSV, `A1`, `UC-E10-a..b`, DataFrame vide, passage `Pipeline`). |
| `tests/integration/io_processing/test_uc7_pipeline_cache.py` (anciennement `tests/integrations/io_processing/`) | UC-7 : exécution froide, cache hit sans nouvelle lecture, invalidation après changement du contenu, TTL, non-collision entre feuilles Excel, récupération après corruption du cache et comportement `on_error="continue"`. | Complété par `tests/integration/io_processing/v2/test_uc7_pipeline_cache.py` (round-trip `to_dict()` / `from_dict()`, schéma strict, HTTPS simulé via réel `HttpClient`, non-fuite de secrets `CC-15`, `UC-E7-a..d`). |

Ces tests constituent une base. T12 doit les enrichir et éviter les doublons de scénarios déjà probants. Les noms et chemins doivent être revalidés sur la tête réelle de la branche de travail avant modification.

### 2.3 Portes ouvertes à respecter

- **G4 / DE-3 :** ne pas considérer les référentiels natifs de cultures comme livrés ou validés tant que la décision n'est pas close. Pour les tests UC-1, utiliser des mappings explicites et isolés en fixtures lorsque cela est nécessaire ; les identifier comme données de test, pas comme référentiel officiel KadiPy.
- **QU-5 :** T12 ne décide pas de la gouvernance ni de la mise à jour des tables de référence cultures, marchés ou contenants.
- **`kadi.processing` :** ne pas promouvoir artificiellement le module en `integrated` avant validation effective des critères applicables et résolution des portes transversales requises.
- **Phases 4 et 5 :** UC-2 à UC-6 et UC-8, qui dépendent principalement de `weather` et `market`, restent hors du périmètre de validation T12. UC-9 relève de la validation de release et n'est pas un substitut à UC-1, UC-7 ou UC-10.

## 3. Références normatives

1. `docs/specifications/EXIGENCE.md` - exigences `FR-IO-*`, `FR-DA-*`, `FR-X-*` et `CC-*`.
2. `docs/specifications/USE-CASE.md` - scénarios approuvés UC-1, UC-7 et UC-10, y compris alternatives et cas d'erreur.
3. `docs/specifications/contracts/io-contracts.md` - contrats publics de lecture, écriture, inspection et accessibilité des sources.
4. `docs/specifications/contracts/processing-contracts.md` - contrats de nettoyage, validation, normalisation et pipeline.
5. `docs/specifications/contracts/dataframe-contracts.md` - invariants des DataFrames, valeurs manquantes, index, types et rapports.
6. `docs/specifications/DEMARCHE-REFACTORISATION.md` - séquence de migration et critères globaux.
7. `docs/process/phase-3/01-plan-implementation-io-processing.md` - périmètre T12 et critères de sortie de la Phase 3.
8. `docs/adr/ADR-0003-data-module-name.md` - choix de `kadi.processing`.
9. `docs/adr/ADR-0004-v1-api-compatibility-policy.md` - absence de compatibilité implicite v1.x et de shims.
10. `docs/adr/ADR-0008-processing-pipeline-cache-port.md` - port de cache, adaptateur partagé et absence de `pickle`.
11. `docs/audit/quality/module-migration-registry.json` et `module-migration-status.md` - statut faisant foi pour la CI.
12. `tests/reference/` - données et oracles gelés, en lecture seule pour ce lot.

Un écart entre le comportement observé et un contrat approuvé doit être enregistré. T12 ne doit pas résoudre une contradiction en modifiant silencieusement une API ou un oracle.

## 4. Principes d'exécution

1. **Scénarios de bout en bout, contrats inchangés.** Valider la composition des fonctions publiques existantes ; tout changement de contrat passe par une décision et une revue distinctes.
2. **Données déterministes.** Utiliser des fixtures minimales, explicites et versionnées si nécessaire. Les tests ordinaires ne dépendent ni d'Internet, ni de l'heure réelle, ni d'un service tiers.
3. **Oracles indépendants.** Comparer les résultats à une référence v1.2.2 ou à un oracle indépendant approuvé, sans prendre la sortie du code testé comme sa propre vérité.
4. **Références gelées immuables.** Ne pas modifier `tests/reference/`, ses fichiers ni ses oracles pour faire passer les tests. Un écart exige une analyse, une justification et une approbation explicite.
5. **Pas de valeurs métier implicites.** Taux de change, unités, mappings de cultures et références de marchés doivent être explicites dans les scénarios.
6. **Aucune mutation des entrées.** Les opérations `processing` doivent préserver le DataFrame fourni à l'appelant.
7. **Sécurité des secrets.** Les jetons ne doivent jamais apparaître dans la configuration sérialisée, les fingerprints, les rapports, les exceptions ou les logs.
8. **Séparation hors ligne / réseau réel.** Les validations bloquantes de T12 sont hors ligne et déterministes. Les tests réseau réels restent isolés dans le job dédié et toléré.
9. **Traçabilité exigeance-test.** Chaque assertion doit vérifier un comportement contractuel et porter les marqueurs `use_case` et `requirement` adaptés.
10. **Pas de compatibilité v1.x.** Ne pas réintroduire d'alias, de shim ou de comportement historique pour simplifier les scénarios.

## 5. Périmètre

### 5.1 Inclus

- Tests système / end-to-end UC-1, UC-7 et UC-10, depuis les API publiques.
- Tests de scénarios alternatifs et d'erreur expressément décrits dans `USE-CASE.md`.
- Vérification du round-trip de la configuration du pipeline et de l'identité des résultats.
- Vérification de la chaîne de cache, de la provenance, des fingerprints et de l'invalidation.
- Comparaison des sorties à des oracles approuvés.
- Complétion de la matrice exigence-test et des marqueurs pytest.
- Exécution hors ligne, CI bloquante, couverture et rapport de clôture T12.

### 5.2 Exclus

- Nouvelle fonctionnalité de production dans `kadi.io` ou `kadi.processing` sans défaut précis démontré par un scénario.
- Refonte des contrats publics, des modèles de rapport ou du format de cache.
- Mise à jour ou validation des référentiels natifs bloqués par G4 / DE-3 ou QU-5.
- Validation fonctionnelle des fournisseurs météo/marché et des cas d'utilisation relevant des Phases 4/5.
- Tests dépendant obligatoirement d'Internet dans le job bloquant T12.
- Migration des caches v1.2.2 ou modification des données locales des utilisateurs.
- Modification de `tests/reference/` sans demande de changement approuvée.

## 6. Décomposition du lot

### T12-0 - Baseline et inventaire de couverture

1. Vérifier la fusion de T11 et relever le SHA de départ réel.
2. Lire les tests existants UC-1, UC-7 et UC-10 ; relever pour chaque scénario les exigences réellement exercées.
3. Recenser les fixtures, oracles et utilitaires disponibles dans `tests/reference/`, sans les modifier.
4. Construire une matrice initiale : scénario, résultat attendu, exigence, test existant, lacune, oracle.
5. Identifier les tests déjà probants afin de ne pas les dupliquer.

**Livrable :** inventaire initial et matrice de couverture T12 avant changement.

### T12-1 - Fixtures et règles de comparaison

1. Définir des jeux d'entrée compacts : CSV d'enquête sale, classeur Excel à plusieurs feuilles, JSON tabulaire et source locale modifiable pour le cache.
2. Couvrir les cas nominal, vide si autorisé, valeur manquante, doublon, unité inconnue, culture non reconnue, coordonnées inversées et fichier inaccessible.
3. Fixer les résultats attendus : colonnes, ordre des lignes, nombres de lignes, valeurs transformées, rapports, statuts et scores.
4. Utiliser `tmp_path` pour les fichiers créés/modifiés pendant les tests.
5. Documenter les tolérances numériques uniquement lorsqu'elles sont permises par le contrat ; préférer les comparaisons exactes pour les conversions déterministes.
6. Si un oracle v1.2.2 n'est pas comparable à l'API v2, créer un oracle indépendant séparé, expliquer la différence et le faire approuver avant de l'utiliser.

**Livrable :** fixtures déterministes et protocole de comparaison reproductible.

### T12-2 - UC-1 : enquête de prix de bout en bout

**Scénario principal à valider**

1. Lire un CSV avec séparateur/encodage détecté via `kadi.io.read_csv`.
2. Vérifier que le DataFrame brut conserve les valeurs sources attendues.
3. Nettoyer les textes et les doublons avec `kadi.processing.clean` ou les fonctions publiques correspondantes.
4. Normaliser les noms de colonnes via `snake_case_columns`.
5. Convertir les unités de masse avec un facteur exact et convertir la devise uniquement avec un taux fourni explicitement.
6. Appliquer les mappings de cultures et marchés explicitement injectés dans les fixtures lorsque les référentiels officiels restent bloqués.
7. Appeler `processing.validate` avec un schéma, des plages et la clé métier `(market, crop, date)` ou ses colonnes normalisées équivalentes.
8. Vérifier le rapport de nettoyage, les résultats de validation et la conservation de l'index/l'ordre selon `dataframe-contracts.md`.
9. Exporter avec `kadi.io.write`, relire le fichier exporté et vérifier l'équivalence du résultat exploitable.
10. Vérifier que le DataFrame brut transmis au traitement n'a pas été muté.

**Alternatives à intégrer selon le contrat**

- Excel multi-feuilles : sélection par nom ou index et détection indépendante de l'en-tête par feuille (`FR-IO-11` à `FR-IO-14`).
- Cellules fusionnées : vérifier la propagation de la valeur uniquement selon les colonnes prévues par le contrat (`FR-IO-14`).
- Validation négative : `ok=False` et rapport explicite ; l'export reste une décision de l'acteur, conformément à l'alternative A3 de UC-1.

**Cas d'erreur**

- Source absente : `SourceUnavailableError`.
- Encodage demandé invalide : `ValidationError`.
- Colonne métier obligatoire absente : rapport/erreur conforme au contrat de validation.
- Unité inconnue : `ValidationError` listant les unités acceptées.
- Culture non mappée : aucune conversion silencieuse ; comportement explicite du contrat `to_crop_code`.

**Fichier de test livré :** `tests/integration/io_processing/v2/test_uc1_price_survey.py` (en complément de `tests/integration/io_processing/test_uc1_uc10_e2e.py` et `tests/integration/processing/test_normalize_uc1.py`).

### T12-3 - UC-7 : pipeline reproductible et cache

**Scénario principal à valider**

1. Construire un `Pipeline` à partir d'une liste ordonnée de `PipelineStep` couvrant nettoyage, validation et normalisation.
2. Vérifier que les paramètres d'étapes sont JSON-compatibles et que les valeurs non autorisées sont rejetées.
3. Sérialiser le pipeline avec `Pipeline.to_dict()`.
4. Reconstruire le pipeline avec `Pipeline.from_dict()` et vérifier l'égalité structurelle des configurations.
5. Exécuter les deux configurations sur la même source et comparer les DataFrames, étapes, rapports, statuts de validation et fingerprints.
6. Effectuer une exécution froide : cache miss, une lecture de la source, calcul complet.
7. Effectuer une exécution chaude : cache hit, aucune relecture de la source, résultat équivalent.
8. Modifier le contenu de la source : le digest change, le cache est invalidé et le traitement est recalculé.
9. Vérifier qu'un `read_params` distinct, notamment une feuille Excel différente, ne partage pas la même entrée de cache.
10. Vérifier que le port `PipelineCachePort` est satisfait par `CacheStorePipelineAdapter` et que le cache demeure dans le stockage partagé prévu par ADR-0008.

**Alternatives à intégrer selon le contrat**

- Étape `on_error="continue"` : l'échec est reporté, la suite continue et l'état du DataFrame respecte le contrat.
- Étape en mode arrêt : le pipeline s'arrête et le rapport identifie l'étape et sa cause.
- Source HTTPS : test avec un client/transport simulé et injection explicite ; aucun appel Internet dans la suite bloquante.
- Cache corrompu ou métadonnées incohérentes : repli propre en cache miss et recalcul, sans désérialisation d'objet arbitraire.

**Sécurité et reproductibilité**

- Vérifier le schéma versionné de configuration `{"schema_version": "2.0.0", "name": ..., "steps": [...]}` et le rejet des clés inconnues ou versions non prises en charge.
- Vérifier que `token`, `headers`, mots de passe et données d'authentification ne sont pas sérialisés, fingerprintés, journalisés ou copiés dans les rapports.
- Vérifier que le pipeline ne dépend ni de `pickle`, ni d'un deuxième stockage SQLite.
- Vérifier que les timestamps/horloges utilisés par le cache sont contrôlés par fixtures, pas par des attentes réelles.

**Fichier de test livré :** `tests/integration/io_processing/v2/test_uc7_pipeline_cache.py` (en complément de `tests/integration/io_processing/test_uc7_pipeline_cache.py`).

### T12-4 - UC-10 : inspection et qualité d'une source

**Scénario principal à valider**

1. Appeler `kadi.io.info(path)` et vérifier format, dimensions et taille.
2. Pour CSV, vérifier le respect du contrat mémoire : l'inspection ne doit pas charger l'intégralité du fichier.
3. Appeler `kadi.io.ping(path)` et vérifier `True` pour une source accessible.
4. Lire le fichier uniquement après vérification de son accessibilité.
5. Calculer `processing.score(df)` et contrôler les scores de complétude, cohérence et précision ainsi que la pondération globale (40 %, 35 %, 25 %).
6. Appeler `processing.validate` avec schéma, coordonnées, unicité et références.
7. Vérifier que `ok`, le rapport, les lignes en échec et le score peuvent être interprétés sans inspecter des valeurs sensibles de la source.
8. Vérifier que le résultat permet à l'acteur de décider de poursuivre vers UC-1 ou de rejeter la source.

**Alternatives à intégrer**

- Fichier absent ou inaccessible : `ping` retourne `False` sans exception ; le scénario confirme que la lecture n'est pas déclenchée ensuite.
- Coordonnées probablement inversées : les lignes sont signalées avec un message explicite et des positions conformes au contrat.
- Doublons sur clé : toutes les lignes concernées sont signalées, conformément à `check_unique`.

**Cas d'erreur**

- Extension inconnue pour `info` : `ValidationError`.
- Fichier non tabulaire ou racine JSON invalide : comportement contractuel explicite.
- DataFrame vide : vérifier le comportement défini pour le rapport et `quality_score` ; ne pas exiger un score artificiel.

**Fichier de test livré :** `tests/integration/io_processing/v2/test_uc10_file_quality.py` (en complément de `tests/integration/io_processing/test_uc1_uc10_e2e.py` et `tests/integration/processing/test_validate_uc10.py`).

### T12-5 - Oracles, matrice exigences-tests et documentation

1. Comparer les sorties des trois cas aux oracles v1.2.2 disponibles ou aux références indépendantes approuvées.
2. Distinguer explicitement les différences attendues dues à `ADR-0004` des régressions inattendues.
3. Pour chaque différence : fournir l'entrée, la sortie observée, la sortie attendue, l'exigence concernée, l'analyse et la décision.
4. Ne modifier aucun oracle gelé pour faire disparaître une divergence.
5. Vérifier chaque marqueur `@pytest.mark.use_case("UC-x")` et `@pytest.mark.requirement("...")` contre les assertions réelles.
6. Mettre à jour une matrice de traçabilité : exigence, scénario, test, résultat, preuve CI.
7. Mettre à jour les sections correspondantes du plan directeur et le rapport de clôture T12, sans déclarer closes les portes G4 / DE-3 ou QU-5.

**Livrables :** matrice de traçabilité mise à jour, analyse des écarts et rapport de clôture T12.

### T12-6 - CI bloquante et vérification finale

1. Faire exécuter les tests d'intégration hors ligne UC-1, UC-7 et UC-10 dans un job CI **bloquant** distinct des tests réseau réels.
2. S'assurer que les tests UC hors ligne ne sont pas masqués par `addopts = "-m not integration"` ; sélectionner explicitement le marqueur et les chemins ciblés dans le job dédié.
3. Conserver le job réseau réel indépendant, avec son statut de tolérance explicite. Son `success` technique ne doit jamais être interprété comme la preuve que chaque test réseau a passé.
4. Exécuter les tests unitaires, de propriétés et de sécurité ainsi que la matrice Python 3.12, 3.13 et 3.14.
5. Vérifier Ruff, formatage, Mypy strict, Import Contracts, Quality Gate et Secrets Scan.
6. Archiver les rapports de couverture et les résultats de tests liés au SHA exact.

**Livrable :** CI bloquante verte sur le SHA de clôture T12, avec logs consultables.

## 7. Matrice scénarios / exigences / tests

La matrice suivante est la base de pilotage. Les identifiants précis doivent être vérifiés avec `USE-CASE.md` et `EXIGENCE.md` avant de valider chaque test.

| Cas | Exigences principales | Couverture système attendue | Test(s) cible(s) |
|---|---|---|---|
| UC-1 | `FR-IO-01` à `FR-IO-03`, `FR-IO-10` à `FR-IO-15`, `FR-DA-01` à `FR-DA-11`, `FR-DA-20`, `FR-DA-21`, `FR-DA-26`, `FR-DA-30` à `FR-DA-35`, `FR-X-03`, `CC-03`, `CC-11`, `CC-13`, `CC-14` | CSV/Excel -> clean -> normalize -> validate -> export ; scénarios Excel et validation négative ; données métier explicites | `test_uc1_uc10_e2e.py` ou `test_uc1_price_survey.py` |
| UC-7 | `FR-DA-40` à `FR-DA-44`, `FR-IO-43`, `FR-IO-50` à `FR-IO-52`, `CC-08` à `CC-10`, `CC-14`, `FR-X-06` | Pipeline ordonné ; round-trip `to_dict/from_dict` ; cache froid/chaud ; invalidation ; erreurs et sécurité des secrets | `test_uc7_pipeline_cache.py` |
| UC-10 | `FR-IO-51`, `FR-IO-52`, `FR-DA-02`, `FR-DA-20`, `FR-DA-22`, `FR-DA-23`, `FR-DA-25`, `FR-DA-41`, `CC-02`, `CC-03` | info/ping/read ; score calculé ; schéma, coordonnées, unicité ; source inaccessible et entrée invalide | `test_uc1_uc10_e2e.py` ou `test_uc10_file_quality.py` |

Règles de traçabilité :

- Un test peut porter plusieurs marqueurs `requirement`, mais chaque marqueur doit correspondre à une assertion qui vérifie réellement cette exigence.
- Le marqueur `use_case` identifie le scénario système testé, et non le simple emplacement du fichier.
- Les tests unitaires peuvent rester la preuve principale d'une exigence très ciblée ; T12 doit en plus vérifier l'intégration observable des principales chaînes de traitement.
- Une exigence n'est pas couverte parce qu'une méthode est appelée : le résultat, le comportement limite ou l'erreur attendue doit être vérifié.

## 8. Organisation des tests et fixtures

Organisation effective retenue pour T12 (tous les tests hors ligne consolidés sous `tests/integration/`, `tests/integrations/` restant réservé au job réseau réel `test_weather_integration.py`) :

```text
tests/
├── integration/
│   ├── io_processing/
│   │   ├── test_uc1_uc10_e2e.py
│   │   ├── test_uc7_pipeline_cache.py
│   │   └── v2/
│   │       ├── __init__.py
│   │       ├── test_uc1_price_survey.py
│   │       ├── test_uc7_pipeline_cache.py
│   │       └── test_uc10_file_quality.py
│   └── processing/
│       ├── test_normalize_uc1.py
│       └── test_validate_uc10.py
├── integrations/
│   └── test_weather_integration.py  # réseau réel uniquement (job toléré)
├── reference/
│   └── ...  # données/oracles gelés : lecture seule
├── unit/
│   ├── io/
│   └── processing/
└── property/
    ├── io/
    └── processing/
```

- Les tests de bout en bout utilisent des fichiers temporaires créés dans `tmp_path`.
- Les tests d'API HTTPS utilisent un transport simulé injecté ; aucun token réel n'est utilisé.
- Les tests de cache injectent une horloge déterministe lorsque le temps intervient.
- Les tests de référence lisent les fixtures gelées sans réécrire leur contenu.
- Les assertions vérifient l'absence de mutation du DataFrame initial, notamment avec une copie de référence comparée après exécution.
- Les tests qui traversent plusieurs modules sont lancés explicitement dans le job d'intégration hors ligne bloquant, séparé du job d'appels réseau réels.

## 9. Vérifications qualité, sécurité et couverture

Seuils issus du plan directeur de Phase 3 :

- `kadi.io` : couverture lignes et branches d'au moins 90 %.
- `kadi.processing` : couverture lignes et branches d'au moins 90 %.
- Projet : couverture globale d'au moins 85 %.
- Aucun seuil ne doit être atteint par l'exclusion artificielle de branches d'erreur, d'alternatives ou de dépendances optionnelles prévues.

Contrôles obligatoires :

- Ruff : aucune erreur nouvelle ; formatage vérifié.
- Mypy : modules I/O et processing dans le périmètre strict approuvé.
- Import-linter : contrats d'architecture respectés.
- `uv lock --check` et environnement verrouillé `.kadi_venv`.
- Tests unitaires, propriétés, sécurité, end-to-end hors ligne et doctests concernés.
- Matrices Python 3.12, 3.13 et 3.14 réussies.
- Contrôle de désérialisation global toujours actif ; aucun `pickle` ni désérialiseur non approuvé.
- Gitleaks réussi ; aucune donnée sensible dans les logs, erreurs, rapports, fingerprints ou fichiers de test.
- Les changements de configuration CI sont testés avec le détecteur de portée et ses tests dédiés.

## 10. Commandes de vérification

Depuis la racine du dépôt, après synchronisation de `.kadi_venv` :

### Synchronisation et tests ciblés

```bash
uv lock --check
uv sync --locked --group dev --extra geospatial

uv run --locked python -m pytest \
  tests/integration/io_processing/ \
  tests/integration/processing/ \
  -v --tb=short \
  -o "addopts=-ra --strict-markers" \
  -m "not network"
```

### Tests unitaires et de propriétés

```bash
uv run --locked python -m pytest tests/unit/io tests/unit/processing -q
uv run --locked python -m pytest tests/property -q
uv run --locked python -m pytest tests/security -q
```

### Contrôles statiques et contrats

```bash
uv run --locked ruff check kadi/io kadi/processing tests/integration/io_processing tests/integration/processing tests/unit/io tests/unit/processing tests/property/io tests/property/processing tests/security
uv run --locked ruff format --check kadi/io kadi/processing tests/integration/io_processing tests/integration/processing tests/unit/io tests/unit/processing tests/property/io tests/property/processing tests/security
uv run --locked mypy kadi/io kadi/processing
uv run --locked lint-imports
```

### Couverture ciblée

```bash
uv run --locked python -m pytest \
  tests/unit/io tests/unit/processing \
  tests/integration/io_processing tests/integration/processing \
  --cov=kadi --cov-branch \
  --cov-report=term-missing --cov-report=xml
```

### Suite standard et intégration réseau

```bash
# Suite standard, conformément à la sélection pytest du projet
uv run --locked python -m pytest tests/ -q

# Job hors ligne bloquant exécuté dans .github/workflows/tests.yml (offline-integration)
uv run --locked python -m pytest \
  tests/integration/io_processing/ \
  tests/integration/processing/ \
  -v --tb=short \
  -o "addopts=-ra --strict-markers" \
  -m "not network"

# Les tests réseau réels restent dans le job dédié existant (tests/integrations/) ;
# leur conclusion et leurs échecs individuels doivent être rapportés séparément.
```

Les commandes finales doivent être alignées sur les workflows et marqueurs réellement présents au moment de T12. Ne pas supposer qu'un test est inclus dans la suite standard lorsqu'il est exclu par `addopts`.

## 11. Livrables attendus

1. Tests end-to-end UC-1, UC-7 et UC-10 complétés, déterministes et traçables.
2. Round-trip de sérialisation du pipeline couvert par test.
3. Preuves cache froid/chaud, invalidation, TTL et isolation des paramètres de lecture.
4. Validation explicite du scénario de qualité et des alternatives d'accessibilité/coordonnées.
5. Fixtures et protocole de comparaison aux oracles documentés.
6. Matrice exigences / scénarios / tests mise à jour.
7. Rapport des écarts aux références avec approbations nécessaires.
8. Résultats CI bloquants sur Python 3.12, 3.13 et 3.14 et job d'intégration hors ligne dédié.
9. Rapport de couverture lignes/branches pour `kadi.io`, `kadi.processing` et l'ensemble du projet.
10. Rapport de clôture T12 renseigné dans ce document ou dans le document de pilotage retenu par le mainteneur.

## 12. Critères d'acceptation et de sortie de T12

- [x] T11 est intégré dans `refactor/v2.0.0` et le SHA de départ fonctionnel T12 est enregistré (`3f9718c5963a15761b7ff6ecb46b41f3ac9eeb2b` ; clôture doc PR #344 `1ce1e95`).
- [x] Les tests d'intégration existants ont été relus et la matrice de couverture initiale a été produite (`docs/audit/phase-3/t12-use-case-validation-report.md`, section T12-0).
- [x] UC-1 passe de la lecture CSV/Excel à l'export ; nettoyage, normalisation et validation sont effectivement exercés (`tests/integration/io_processing/v2/test_uc1_price_survey.py`).
- [x] UC-1 vérifie une validation positive et une validation négative avec rapport explicite (alternative A3).
- [x] Les conversions d'unités sont exactes ; tout taux de change et tout mapping métier sont explicitement fournis (fixtures isolées non officielles).
- [x] Les chemins Excel sélectionnés, l'en-tête et les cellules fusionnées prévus par le contrat sont vérifiés (alternatives A1 et A2).
- [x] UC-7 passe avec un pipeline déclaré, sérialisé, reconstruit et exécuté avec des résultats équivalents (`tests/integration/io_processing/v2/test_uc7_pipeline_cache.py`).
- [x] UC-7 démontre un cache miss initial, un cache hit sans relecture, puis une invalidation après modification de la source et expiration TTL.
- [x] UC-7 couvre la séparation des feuilles Excel et les erreurs/corruptions de cache pertinentes sans `pickle`.
- [x] UC-7 vérifie que secrets et jetons sont exclus des configurations, fingerprints, rapports, logs et entrées SQLite (`CC-15`).
- [x] UC-10 valide `info` (streaming CSV sans `pandas.read_csv`), `ping`, lecture, score qualité pondéré 40/35/25, schéma, coordonnées et unicité (`tests/integration/io_processing/v2/test_uc10_file_quality.py`).
- [x] UC-10 vérifie le comportement d'une source inaccessible (`A1`) et d'au moins un cas de qualité négatif (`A2`, `UC-E10-a..b`, DataFrame vide).
- [x] Les DataFrames d'entrée ne sont pas mutés par les transformations (`CC-13`).
- [x] Les marqueurs `use_case` et `requirement` correspondent aux assertions réellement exécutées.
- [x] Les sorties comparables ont été rapprochées des oracles (`price_survey_dirty.csv` vs `price_survey_invariants_oracle.json`) ; chaque écart documenté (`ADR-0004`, `keep_default_na=False`, `consistency` v2).
- [x] Les fichiers et oracles gelés `tests/reference/` sont strictement inchangés (`git diff tests/reference/` vide + vérification SHA-256).
- [x] Les portes G4 / DE-3, QU-5 et D6 conservent leur statut réel ; aucune validation fictive des référentiels différés n'est annoncée.
- [x] Le job CI bloquant `offline-integration` est configuré dans `.github/workflows/tests.yml` sans `continue-on-error` et vérifié en CI sur `9613edc` (`24 passed, 1 warning in 4.67s`) et `aaecc97` (`24 passed, 1 warning in 3.30s`).
- [x] Les tests réseau réels sont rapportés séparément sur le SHA de code `9613edc` (terminé le 2026-12-26 à 21:34 UTC : `2 passed` sur `test_forecast_integration` / `test_historical_integration`, `2 failed` par timeouts > 60 s et CHIRPS `HTTP 403` sur `test_phenology_and_hydrology_integration` / `test_risk_indicators_integration`, non bloquant `continue-on-error: true`).
- [x] Ruff, formatage, Mypy strict, Import Contracts, doctests, tests ciblés et suite standard passent localement et en CI sur `9613edc` et `aaecc97` (`Quality` 7/7, `1127 passed, 1 skipped, 4 deselected`).
- [x] Les matrices Python 3.12, 3.13 et 3.14 passent en CI sur `9613edc` et `aaecc97` ; `Excel optional extra`, `Gitleaks` et le job bloquant `offline-integration` sont verts.
- [x] Les seuils de couverture du plan directeur sont atteints sans exclusion artificielle (`kadi.io` 90 %, `kadi.processing` 96 %, global 87 %).
- [x] La revue du mainteneur a approuvé les changements et la PR #345 a été fusionnée dans `refactor/v2.0.0` au SHA `6279dceb54d4ad914630bf0c33037b8c298615ac`.

## 13. Réserves et décisions à ne pas masquer

| Sujet | Traitement dans T12 |
|---|---|
| G4 / DE-3 - référentiels de cultures | Rester ouvert tant que la décision n'est pas close. Les mappings de fixtures ne constituent pas la validation du référentiel officiel. |
| QU-5 - gouvernance des tables de référence | Ne pas décider dans T12 ; documenter explicitement toute dépendance. |
| `kadi._legacy/` et `kadi.exceptions` | Préserver selon le périmètre T11 ; leur migration ne relève pas de T12. |
| `kadi/_sources/` | Ne pas supprimer ni refactorer pour faire passer UC-1, UC-7 ou UC-10. |
| Réseau externe CHIRPS / Open-Meteo / WFP / OSRM | Ne pas mélanger une indisponibilité distante avec l'échec d'un scénario offline déterministe. Rapporter les deux statuts séparément. |
| Écart aux oracles v1.2.2 | Analyser et faire approuver ; ne pas modifier les oracles gelés à la volée. |
| Compatibilité v1.x | Aucun shim ni migration automatique de cache ne doit être ajouté. |

## 14. Rapport de clôture T12 - état vérifié sur PR #345 (fusionné : `6279dce`)

**Statut :** Fusionné dans `refactor/v2.0.0` (PR #345, commit `6279dceb54d4ad914630bf0c33037b8c298615ac`).

| Élément | Résultat / preuve |
|---|---|
| SHA de départ fonctionnel (fusion T11, PR #343) | `3f9718c5963a15761b7ff6ecb46b41f3ac9eeb2b` (`3f9718c`) ; branche créée depuis `1ce1e95` (clôture doc T11, PR #344) |
| Branche et PR T12 | `test/phase3-t12-use-case-validation`, [PR #345](https://github.com/delsDin/kadipy/pull/345) fusionnée dans `refactor/v2.0.0` au SHA `6279dceb54d4ad914630bf0c33037b8c298615ac` (SHA de code vérifié : `9613edc`, CI bloquante confirmée sur `aaecc97`) |
| Tests existants inventoriés | 4 fichiers (consolidés sous `tests/integration/`), 9 tests existants + 15 nouveaux tests dans `tests/integration/io_processing/v2/` = **24 tests hors ligne** (`24 passed` en local et en CI) |
| UC-1 - scénario principal | Validé en CI (`test_uc1_price_survey.py` : CSV auto-détecté, `clean`, `normalize`, `validate` clé composite, `write` idempotent, non-mutation) |
| UC-1 - alternatives et erreurs | Validé en CI (Excel multi-feuilles A1/A2 avec en-tête et cellules fusionnées, validation négative A3, `UC-E1-a` à `UC-E1-e`) |
| UC-7 - round-trip `to_dict/from_dict` | Validé en CI (`test_uc7_pipeline_cache.py` : schéma `"2.0.0"`, égalité structurelle, exécution équivalente et rejet clés/versions invalides) |
| UC-7 - cache miss / hit / invalidation | Validé en CI (`CacheStorePipelineAdapter` : miss froid, hit chaud sans relecture, invalidation SHA-256, expiration TTL déterministe, isolation feuilles Excel) |
| UC-7 - secrets et erreurs de cache | Validé en CI (HTTPS simulé via réel `HttpClient`, `CC-08`/`CC-09`/`CC-10`/`CC-15`, zéro fuite dans config/report/fingerprint/logs/SQLite, `UC-E7-a..d`, récupération blob corrompu sans `pickle`) |
| UC-10 - `info` / `ping` / `score` / `validate` | Validé en CI (`test_uc10_file_quality.py` : preuve streaming CSV sans `pandas.read_csv`, `ping`, score 40/35/25 CSV/JSON, coordonnées inversées A2, doublons, `A1` court-circuit, `UC-E10-a..b`, contrat DataFrame vide `DataError`/`quality_score=None`, passage `Pipeline`) |
| Comparaison aux oracles et écarts | 8/8 invariants exacts sur `price_survey_dirty.csv` vs `price_survey_invariants_oracle.json` (`12435` brutes, `5` doublons, `368` outliers IQR, `12062` nettoyées, `0` null `c_maize`, `4` doublons clé) ; 3 écarts contractuels v1.2.2 documentés (`docs/audit/phase-3/t12-use-case-validation-report.md`, T12-7) ; `tests/reference/` intact |
| Matrice exigences / tests | `docs/audit/phase-3/t12-use-case-validation-report.md` (T12-5) + `docs/audit/specifications/traceability-matrix.csv` (65 lignes Phase 3/socle passées à `vérifié (CI PR #345, 9613edc)`, `FR-X-06` en `partiel (UC-7 reproductibilité config/exécution vérifiée en CI ; provenance complète et UC-6/UC-8/UC-9 en attente)`, zéro modification sur `clarification_required`, `G4`/`DE-3`, `QU-5`, `D6`, Phases 4/5) |
| Couverture `kadi.io` lignes / branches | **90 %** (1 840 stmts / 179 miss, 776 branches / 61 partielles ; seuil >= 90 %) |
| Couverture `kadi.processing` lignes / branches | **96 %** (1 897 stmts / 52 miss, 816 branches / 43 partielles ; seuil >= 90 %) |
| Couverture globale | **87 %** (7 580 stmts / 912 miss, 2 652 branches / 290 partielles ; seuil >= 85 % ; artefact `coverage.xml` archivé en CI) |
| Python 3.12 / 3.13 / 3.14 | CI PR #345 (`9613edc` et `aaecc97`) : **3/3 réussis** (`1127 passed, 1 skipped, 4 deselected`) + `Excel optional extra` réussi |
| Ruff / format / Mypy / Import Contracts | CI PR #345 (`9613edc` et `aaecc97`) : `Quality` **7/7 jobs réussis** (`Detect quality scope`, `Ruff targeted`, `Mypy targeted`, `Tests targeted`, `Import Contracts`, `Quality Gate`) + local `doctests` 36/36, `test_ci_quality_scope.py` 18/18 |
| CI UC hors ligne bloquante | Job `offline-integration` dans `.github/workflows/tests.yml` (bloquant, sans `continue-on-error`) : **réussi** sur `9613edc` (`24 passed, 1 warning in 4.67s`) et `aaecc97` (`24 passed, 1 warning in 3.30s`, `DtypeWarning` pandas non bloquant sur `price_survey_dirty.csv`) |
| Job réseau réel et échecs individuels | Conservé séparément (`continue-on-error: true`, `tests/integrations/test_weather_integration.py`) ; terminé sur `9613edc` le 2026-12-26 à 21:34 UTC : `test_forecast_integration` (`PASS`), `test_historical_integration` (`PASS`), `test_phenology_and_hydrology_integration` (`FAIL`, timeout > 60 s / CHIRPS `HTTP 403`), `test_risk_indicators_integration` (`FAIL`, timeout > 60 s / CHIRPS `HTTP 403`) ; run documentaire `aaecc97` en cours lors de la revue |
| Scanner sécurité / Gitleaks | Local : `tests/security` `167 passed` (117 tests AST) ; CI `Secrets Scan` (`Gitleaks`) : **réussi sur `9613edc` et `aaecc97`** |
| Statut des portes G4 / DE-3 / QU-5 | Tous conservés `open` (`kadi.processing` maintenu à `in_progress`, `crops.py` absent) |
| Réserves restantes | `G4`/`DE-3`, `QU-5`, `D6`, `kadi/_legacy/`, `kadi/_sources/`, `kadi.exceptions`, sensibilité réseau externe du job `integration` toléré, étape optionnelle Codecov sans token (`fail_ci_if_error: false`, artefact `coverage.xml` conservé) |
| Approbation du mainteneur | Approuvé et fusionné dans `refactor/v2.0.0` (PR #345, commit `6279dceb54d4ad914630bf0c33037b8c298615ac`) |

**T12 ne sera déclaré terminé qu'après validation de tous les critères applicables, vérification des preuves sur le SHA final et approbation du mainteneur.**

---

## 15. Première séquence opérationnelle

Après approbation du plan et fusion de T11 :

1. Créer `test/phase3-t12-use-case-validation` depuis la dernière tête de `refactor/v2.0.0`.
2. Relever le SHA réel et vérifier la CI de la base.
3. Exécuter T12-0 : inventaire UC-1 / UC-7 / UC-10 et matrice initiale exigences-tests.
4. Compléter les fixtures et les comparateurs avant d'ajouter des assertions fonctionnelles.
5. Traiter UC-1, UC-7 et UC-10 dans des changements limités, chacun avec ses marqueurs et tests ciblés.
6. Mettre en place ou confirmer un job CI bloquant pour les intégrations hors ligne, distinct du job réseau réel toléré.
7. Comparer aux oracles, consigner les écarts, exécuter la matrice Python et compléter le rapport de clôture.
8. Soumettre une PR limitée à T12 et demander une revue mainteneur avant toute promotion de statut.

**Aucune modification de référentiel officiel, aucun changement de contrat public et aucune suppression de code legacy ne doivent être engagés implicitement dans ce lot.**
