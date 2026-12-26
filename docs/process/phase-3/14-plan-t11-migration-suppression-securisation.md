# T11 - Plan de migration, suppression et sécurisation

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 |
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| Phase | 3 - I/O et préparation des données |
| Lot | T11 - Migration, suppression et sécurisation |
| Document de référence | `docs/process/phase-3/01-plan-implementation-io-processing.md`, section 8, T11 |
| Branche de travail proposée | `refactor/phase3-t11-legacy-retirement` |
| Baseline examinée | `refactor/v2.0.0`, commit `ab6637fcb85f1ea5ea6650f09a4943df2505bde8` (`ab6637f`, PR #342 fusionnée) |
| Environnement | `.kadi_venv` (Python 3.14.4, pandas 3.1.2 verrouillé) |
| Statut du plan | Fusionné dans `refactor/v2.0.0` (PR #343, commit `3f9718c5963a15761b7ff6ecb46b41f3ac9eeb2b`) |
| Références normatives | ADR-0003, ADR-0004, ADR-0008, `processing-contracts.md`, `io-contracts.md`, `module-migration-registry.json` |

> **Suivi d'exécution :** les décisions `T11-G2` (Option 2A : report `WeatherSession`/`MarketSession` aux Phases 4/5), `T11-G3` (Option 3B : préservation de `kadi/exceptions.py`), `T11-G4`/`G5`/`G6` (préservation `kadi/_legacy/`, `kadi/_sources/`, données utilisateur), `T11-G7` (Option 4A : `retired_paths` CI) et Option 5A (retrait navigation `mkdocs.yml` + bandeaux d'archive) ont été ratifiées par le mainteneur le 2026-12-26. La PR #343 a été approuvée et fusionnée dans `refactor/v2.0.0` au SHA `3f9718c5963a15761b7ff6ecb46b41f3ac9eeb2b` (`3f9718c`). Sur le SHA final de la PR (`31f67dc`, SHA de code/tests `1490cf0`), les contrôles CI bloquants sont tous au vert : 117 tests du scanner AST (0 P1 restant), matrices Python 3.12, 3.13 et 3.14 toutes réussies (`1112 passed, 1 skipped, 4 deselected`, couverture globale `86,98 %`), `Excel optional extra`, `Import Contracts`, `Detect quality scope`, `Mypy targeted`, `Ruff targeted`, `Tests targeted`, `Quality Gate` et `Gitleaks`. Le job d'intégration réseau réel (`continue-on-error: true`, non bloquant) s'est terminé avec une conclusion GitHub `success`, mais sa sortie `pytest` réelle dans les logs CI est `2 failed, 2 passed, 5 deselected` (échecs sur `test_phenology_and_hydrology_integration` et `test_risk_indicators_integration` causés par des expirations de délai et des réponses `HTTP 403` externes CHIRPS). Les réserves hors T11 (`kadi/_legacy/`, `kadi.exceptions`, `WeatherSession`/`MarketSession`, `G4`/`DE-3`, `QU-5`, `kadi.processing` à `in_progress`) restent explicitement ouvertes.

---

## 1. Objectif

Terminer le remplacement de l'ancien package `kadi.kidas` par les interfaces v2, retirer ses points d'entrée publics et ses tests historiques devenus obsolètes, puis renforcer les contrôles de sécurité pour qu'aucun mécanisme dangereux de désérialisation ne subsiste dans le code de production.

T11 doit aboutir à une architecture dans laquelle :

- `kadi.io` est l'unique surface v2 de lecture, d'inspection et d'écriture des sources prises en charge ;
- `kadi.processing` porte le nettoyage, la validation, la normalisation générique et le pipeline déclaratif ;
- `kadi.cache.CacheStore` et `CacheStorePipelineAdapter` remplacent l'ancien cache Kidas ;
- le package `kadi.kidas` n'est plus présent ni importable ;
- les exports et alias racine qui exposent encore les anciennes classes Kidas sont supprimés ;
- les tests v2 remplacent les tests historiques utiles sans perte silencieuse de couverture ;
- les fichiers Python de production sont inspectés par un contrôle de sécurité global contre la désérialisation non sûre ;
- le registre, la configuration Mypy, les contrats d'import et le détecteur de portée CI reflètent l'état réel.

T11 ne clôture pas automatiquement toute la Phase 3. Les portes `G4` / `DE-3`, `QU-5` et les validations transversales restent indépendantes de la suppression de Kidas.

## 2. État d'entrée et constats à revalider

### 2.1 Modules v2 déjà livrés

| Élément | État à l'entrée de T11 | Conséquence |
|---|---|---|
| `kadi.io` | CSV, Excel, JSON, NetCDF, API et fonctions génériques livrés. Le registre indique `quality_validated`. | Utiliser uniquement ses fonctions et contrats publics pour les sources fichier/API. |
| `kadi.processing` | `clean.py`, `validate.py`, `normalize.py` et `pipeline.py` livrés. `crops.py` reste différé par `G4` / `DE-3`. | Migrer vers les API présentes. Ne pas réintroduire les tables natives cultures/marchés non ratifiées. |
| `kadi.cache` | Cache partagé SQLite et `CacheStorePipelineAdapter` disponibles. | Ne pas conserver un cache parallèle dans `processing` ou dans un nouveau module. |
| `ADR-0008` | Port local `PipelineCachePort` approuvé ; adaptateur concret côté `kadi.cache`. | Conserver cette frontière et l'absence de `pickle`. |

### 2.2 Package historique `kadi.kidas`

L'arborescence examinée contient les éléments suivants :

```text
kadi/kidas/
├── README.md
├── __init__.py
├── cache.py
├── cleaner.py
├── normalizer.py
├── pipeline.py
├── validator.py
└── sources/
    ├── __init__.py
    ├── api_source.py
    ├── base.py
    ├── csv_source.py
    ├── excel_source.py
    ├── json_source.py
    └── netcdf_source.py
```

Les fichiers et symboles sont à réinventorier avant suppression. La liste ci-dessus est une photographie de la baseline, pas une autorisation de suppression automatique.

Constats spécifiques :

- `kadi.kidas.__init__` expose encore les classes `Source`, `CSVSource`, `ExcelSource`, `JSONSource`, `NetCDFSource`, `APISource`, `Cleaner`, `Validator`, `Normalizer`, `Cache`, `Pipeline` et `load_clean`.
- Le même fichier contient une table `_DEPRECATED_KIDAS` et un `__getattr__` qui rétablit d'anciens noms avec `DeprecationWarning`.
- `kadi.kidas.pipeline` dépend des sources, des classes historiques de traitement et du cache Kidas.
- `kadi.kidas.cache` crée son propre stockage SQLite sous `~/.kadi/kidas_cache/kidas_cache.db` et contient `pickle.dumps` / `pickle.loads`.
- `tests/test_kidas/conftest.py` instancie le cache Kidas en fixture automatique et le substitue dans l'ancien pipeline.

### 2.3 Points d'entrée racine

`kadi/__init__.py` utilise PEP 562 pour résoudre paresseusement des exports. À la baseline examinée, les symboles suivants sont encore redirigés vers `kadi.kidas` :

- `Cleaner`
- `Validator`
- `Normalizer`
- `Cache`
- `Pipeline`

`__all__` les publie également. La table `_DEPRECATED` contient aussi les alias de traitement `DataCleaner`, `DataValidator`, `DataNormalizer`, `DataCache` et `DataPipeline`, en plus des alias historiques `MarketSession` et `WeatherSession`.

`tests/test_root_api.py` vérifie encore la présence de plusieurs exports Kidas et le fonctionnement des alias dépréciés. Ces assertions doivent être révisées à partir de la décision explicite sur la surface publique v2, pas supprimées sans remplacement.

### 2.4 Registre, typage et règles d'import

Les fichiers suivants sont concernés :

- `docs/audit/quality/module-migration-registry.json` contient une entrée `kadi.kidas` pointant sur `kadi/kidas` et `tests/test_kidas` ;
- `docs/audit/quality/module-migration-status.md` décrit Kidas comme module legacy à remplacer ;
- `pyproject.toml` contient encore un override Mypy `ignore_errors = true` pour `kadi.kidas` et `kadi.kidas.*` ;
- les contrats `import-linter` citent `kadi.kidas`, notamment comme dépendance interdite pour les modules v2 ;
- `scripts/ci_detect_quality_scope.py` résout les fichiers `kadi/**/*.py` via le registre et échoue explicitement lorsqu'un fichier de production n'est pas enregistré ;
- `tests/test_ci_quality_scope.py` possède un scénario de renommage/suppression qui attend encore la reconnaissance de `kadi.kidas`.

La gestion des chemins supprimés doit donc être conçue avant la suppression de l'entrée du registre. Il ne faut pas créer une situation où la suppression du package fait échouer le détecteur de portée ou, à l'inverse, désactive les tests ciblés.

### 2.5 Consommateurs et éléments à préserver

Les inventaires et tests existants identifient plusieurs zones adjacentes qui ne doivent pas être supprimées par effet de bord :

| Élément | Décision de périmètre T11 |
|---|---|
| `kadi/_sources/` | Préserver. Les clients Open-Meteo, CHIRPS, SoilGrids, WFP et change sont partagés avec `kadi.weather` et `kadi.market`. Ne pas supprimer le dossier globalement. |
| `kadi/_legacy/` | Préserver en T11. Le registre identifie des consommateurs `kadi._sources`, `kadi.market` et `kadi.weather`. Son retrait doit être coordonné avec les phases météo/marché. |
| `kadi.exceptions` | Ne pas supprimer le module complet sans audit. Il reste utilisé par des composants legacy hors Kidas. Retirer seulement les alias ou classes dont l'absence de consommateur est prouvée et approuvée. |
| `examples/kidas/` | Ne pas réécrire les notebooks dans T11. Leur réécriture est hors périmètre de la Phase 3 ; les traiter comme exemples historiques v1.2.2 jusqu'à la phase de finalisation. |
| `docs/en/kidas/` et `docs/fr/kidas/` | Auditer la navigation et le versionnement documentaire. Ne pas laisser ces pages présentées comme documentation v2 active. Les archiver ou les retirer de la navigation selon la configuration de la documentation. |
| `tests/reference/` | Préserver strictement les données et oracles gelés. Toute modification exige une demande de changement approuvée. |

**Point de gouvernance important :** `kadi/_legacy/` est décrit dans le registre comme devant disparaître avant la publication v2.0.0, mais ses consommateurs météo/marché n'ont pas encore été migrés. T11 ne doit pas le supprimer artificiellement. Il faut créer ou mettre à jour une décision de suivi qui planifie son retrait avant la release, dans les phases correspondantes. Tant que ce point reste ouvert, T11 ne peut pas être présenté comme la suppression de tous les composants transitoires du dépôt.

## 3. Références normatives et ordre de priorité

1. `docs/specifications/REACTORISATION.md` : architecture cible et correspondance des modules.
2. `docs/specifications/EXIGENCE.md` : exigences `FR-IO-*`, `FR-DA-*` et `CC-*`.
3. `docs/specifications/USE-CASE.md` : scénarios `UC-1`, `UC-7` et `UC-10`.
4. `docs/specifications/DEMARCHE-REFACTORISATION.md` : séquence des phases et critères de sortie.
5. `docs/specifications/contracts/io-contracts.md` : contrat public de `kadi.io`.
6. `docs/specifications/contracts/processing-contracts.md` : contrat public de `kadi.processing`.
7. `docs/specifications/contracts/dataframe-contracts.md` : invariants DataFrame.
8. `docs/adr/ADR-0003-data-module-name.md` : remplacement de l'ancien module de données par `kadi.processing`.
9. `docs/adr/ADR-0004-v1-api-compatibility-policy.md` : rupture de compatibilité v1.x, absence de shims et guide de migration obligatoire.
10. `docs/adr/ADR-0008-processing-pipeline-cache-port.md` : port de cache et interdiction du cache parallèle/pickle.
11. `docs/process/phase-3/01-plan-implementation-io-processing.md`, T11 : périmètre et critères de sortie de la Phase 3.
12. `docs/migration.md` : guide utilisateur v1.2.2 vers v2.0.0.
13. `docs/audit/quality/module-migration-registry.json` et `module-migration-status.md` : vérité de la CI sur l'état de migration.

En cas de contradiction, ne pas modifier silencieusement un contrat ou un ADR. Consigner le point, identifier le lot impacté et obtenir une décision du mainteneur avant de changer le comportement public.

## 4. Objectifs fonctionnels et de sécurité

### 4.1 Remplacement des API Kidas

Chaque API encore exposée par `kadi.kidas` doit être classée dans une matrice de migration :

- remplacée par une API v2 identifiée ;
- remplacée par une composition explicite de plusieurs API v2 ;
- retirée volontairement conformément à `ADR-0004` ;
- différée car son équivalent dépend d'une décision ouverte (`G4` / `DE-3`, `QU-5`, ou autre décision identifiée).

Aucune API ne doit disparaître sans ligne de matrice et justification.

### 4.2 Suppression effective

À la clôture de T11 :

- `kadi/kidas/` ne doit plus exister dans l'arbre de production ;
- aucun import actif, export racine, découverte dynamique ou dépendance de packaging ne doit référencer le package ;
- `tests/test_kidas/` ne doit plus constituer une suite active ;
- aucun shim `__getattr__`, alias ou avertissement de dépréciation ne doit réintroduire l'API Kidas ;
- les mentions historiques peuvent subsister dans les documents de migration, les notes d'architecture et les tests qui vérifient explicitement l'absence du package.

### 4.3 Sécurité de la sérialisation

- Aucun import ou appel à `pickle` ne doit subsister dans le code de production.
- Aucun autre mécanisme de désérialisation d'objets arbitraires non approuvé ne doit être introduit comme substitut.
- Le pipeline conserve le contrat `PipelineCachePort` et l'adaptateur `CacheStorePipelineAdapter`.
- Les données du cache v2 restent stockées selon la décision existante `D-CACHE-01` : Arrow IPC si disponible, sinon JSON canonique `orient="table"`.
- Les secrets, en-têtes d'authentification et jetons ne doivent pas entrer dans les fingerprints, métadonnées, rapports ou logs.

### 4.4 Protection des données locales des utilisateurs

T11 ne doit :

- ni ouvrir un ancien cache `~/.kadi/kidas_cache/kidas_cache.db` ;
- ni tenter de désérialiser son contenu ;
- ni convertir automatiquement ses enregistrements ;
- ni supprimer automatiquement le fichier, le répertoire ou d'autres données locales de l'utilisateur.

Le guide de migration explique que l'ancien cache ne sera plus consommé par v2 et que les résultats peuvent être recalculés dans le nouveau cache. Toute suppression locale reste une action explicite et contrôlée par l'utilisateur.

## 5. Matrice de migration de l'ancienne API

La matrice ci-dessous est le point de départ. T11 doit la compléter avec les symboles réellement utilisés dans le dépôt et les comportements attendus par les utilisateurs.

| Ancienne API v1.2.2 | Destination v2 | Changement à documenter |
|---|---|---|
| `Source` | Pas de classe de source générique publique à conserver ; fonctions de `kadi.io` | Le contrat v2 est fonctionnel, explicite et sans objet source mutable. |
| `CSVSource` | `kadi.io.read_csv`, `write_csv`, `ping`, `info` | Paramètres explicites ; pas de `Source.read()` ni de configuration implicite. |
| `ExcelSource` | `list_sheets`, `read_excel`, `write_excel`, `ping`, `info` | Sélection de feuille explicite et support `.xls` via l'extra dédié. |
| `JSONSource` | `read_json`, `write_json`, `ping`, `info` | Validation stricte de la structure JSON selon le contrat v2. |
| `NetCDFSource` | `read_netcdf`, `write_netcdf`, `info` | Retour tabulaire contractuel ; ne pas promettre l'ancien `xarray.DataArray` / `to_df()` sans contrat correspondant. |
| `APISource` | `read_api`, `write_api`, `ping` avec client/requester injecté | Transport HTTPS et authentification explicites ; aucun client réseau créé implicitement à l'import. |
| `Cleaner` | `kadi.processing.clean`, `drop_duplicates`, `impute`, `drop_outliers`, etc. | Fonctions non mutantes avec rapports et types de retour v2. |
| `Validator` | `check_schema`, `check_ranges`, `check_coordinates`, `check_unique`, `check_reference`, `score`, `validate` | Rapports structurés (`CheckResult`, `ValidationReport`, `QualityScore`) au lieu des tuples/dictionnaires historiques. |
| `Normalizer` | `snake_case_columns`, `convert_units`, `convert_currency`, `to_crop_code`, `to_market`, `add_geometry` | Les mappings et taux sont explicites. Ne pas reconstituer de référentiels intégrés non ratifiés. |
| `Pipeline` | `kadi.processing.Pipeline`, `PipelineStep`, `PipelineResult` | Configuration déclarative versionnée, opérations allowlistées, erreurs structurées, cache injecté. |
| `Cache` | `kadi.cache.CacheStore` et `CacheStorePipelineAdapter` | Cache partagé ; aucun accès direct SQLite dans `kadi.processing` ; aucun chargement des anciens blobs pickle. |
| `load_clean` | Composition explicite d'un `Pipeline` ou appel des fonctions `processing` adaptées | Ne pas créer un alias global `load_clean` uniquement pour préserver l'ancien nom. |
| `DataSource`, `CSVDataSource`, `DataCleaner`, `DataPipeline`, etc. | Aucun shim v2 | Suppression conformément à `ADR-0004`. |

### 5.1 Comportements volontairement non repris

Les éléments suivants ne doivent pas être recréés implicitement pendant T11 :

- chargement de données depuis une classe `Source` avec configuration mutable ;
- cache automatique activé par défaut dans l'ancien pipeline ;
- reprise ou conversion des caches `pickle` ;
- alias bilingues ou noms dépréciés ;
- dictionnaires codés en dur de cultures ou marchés dont la provenance/licence n'est pas validée ;
- replis silencieux ou données simulées non spécifiées.

En particulier, la présence d'une ancienne méthode `std_crops` ou `std_markets` ne justifie pas de réintroduire des tables natives dans `kadi.processing`. `G4` / `DE-3` reste la source de vérité pour ces référentiels. Tant que les données ne sont pas ratifiées, l'utilisateur doit fournir un mapping explicite ou utiliser uniquement les comportements génériques documentés.

## 6. Décisions et gates à ratifier avant suppression

### T11-G1 - Inventaire exhaustif des consommateurs

**Question :** existe-t-il encore des imports directs, imports dynamiques, exports ou appels à `kadi.kidas` en dehors de son propre package et de ses tests historiques ?

**Preuve attendue :** inventaire de `git grep`, recherche AST/imports et recherche des noms publics dans tout `kadi/`, `tests/`, scripts, documentation et configuration du packaging.

**Règle :** aucune suppression tant qu'un consommateur actif n'est pas migré ou explicitement classé hors périmètre avec décision approuvée.

### T11-G2 - Surface publique du package racine

**Question :** quels noms de traitement doivent rester accessibles à la racine `kadi` ?

**Proposition :** les API de traitement sont importées depuis `kadi.processing`. La racine ne doit plus rediriger `Cleaner`, `Validator`, `Normalizer`, `Cache` ou l'ancien `Pipeline` vers `kadi.kidas`. Ne pas ajouter automatiquement de réexports racine pour les nouveaux symboles `processing` ; le contrat public doit rester explicite.

Les alias de traitement `DataCleaner`, `DataValidator`, `DataNormalizer`, `DataCache` et `DataPipeline` doivent être supprimés conformément à `ADR-0004`.

Les alias `WeatherSession` et `MarketSession` sont également des alias historiques. Leur maintien éventuel doit être traité avec les lots météo/marché et une décision explicite ; ne pas les conserver silencieusement au motif que ces modules ne sont pas encore migrés.

### T11-G3 - Exceptions historiques

**Question :** quelles classes de `kadi.exceptions` sont encore utilisées par `kadi.weather`, `kadi.market` ou `kadi._sources` ?

**Règle :** effectuer une recherche consommateur par consommateur. Les noms dépréciés liés à Kidas sont retirés s'ils n'ont plus de consommateur et si leur remplacement par `kadi.errors` est sémantiquement valide. Ne pas supprimer le module `kadi.exceptions` ni changer les classes des domaines non migrés sans preuve et décision dédiée.

### T11-G4 - `kadi._legacy` et calendrier de retrait

**Constat :** `kadi/_legacy/` contient encore les aides v1 de configuration/cache et le registre identifie `kadi._sources`, `kadi.market` et `kadi.weather` comme consommateurs.

**Décision de périmètre proposée :** pas de suppression physique de `kadi/_legacy/` dans T11. Ouvrir ou mettre à jour une décision de suivi pour son retrait coordonné aux phases 4/5, avec critère de blocage avant publication v2.0.0. Cette dette ne doit pas être confondue avec le retrait de `kadi.kidas`.

### T11-G5 - `kadi/_sources/`

Préserver les clients partagés encore consommés par météo et marché. Un fichier individuel ne peut être supprimé que si ses consommateurs sont migrés et si la suppression est couverte par un lot approuvé. T11 ne doit pas transformer le remplacement de `kadi.kidas.sources` en suppression du namespace `kadi._sources`.

### T11-G6 - Cache Kidas et données utilisateur

Ratifier que l'ancien cache n'est ni lu, ni converti, ni supprimé par le code v2. Le guide peut expliquer comment l'utilisateur choisit de le supprimer lui-même après sauvegarde, mais aucun script de migration automatique ne doit exister.

### T11-G7 - Détection CI des chemins retirés

Avant d'enlever l'entrée `kadi.kidas` du registre, traiter le cas des changements `D` portant sur `kadi/kidas/*.py`. Le détecteur de portée actuel exige qu'un fichier `kadi/**/*.py` soit associé à un module du registre.

**Proposition :** ajouter au registre un bloc explicite `retired_paths` et le gérer dans `scripts/ci_detect_quality_scope.py`. La règle doit reconnaître les suppressions de `kadi/kidas/**`, déclencher les tests v2 de remplacement et refuser la réintroduction de nouveaux fichiers sous ce préfixe. Ajouter des tests unitaires de scope pour suppression, renommage et réintroduction.

Ne pas enlever l'entrée `kadi.kidas` du registre avant que ce mécanisme soit testé. Un registre avec une entrée fantôme ou un détecteur qui ignore les suppressions n'est pas acceptable comme solution durable.

## 7. Tâches d'exécution

### T11.0 - Baseline et gel du périmètre

1. Vérifier que `refactor/v2.0.0` est à jour, sans modification locale et que son SHA est relevé dans le rapport d'exécution.
2. Vérifier l'intégration de T2 à T10 et la disponibilité des modules `kadi.io`, `kadi.processing` et du cache partagé.
3. Exécuter la baseline ciblée puis la suite complète applicable, sans modifier de tests ni d'oracles.
4. Relever les résultats distinctement pour Python 3.12, 3.13 et 3.14 lorsqu'ils sont disponibles.
5. Relever les résultats CI existants, y compris les jobs réseau non bloquants, sans assimiler un job `continue-on-error` à une validation fonctionnelle complète.
6. Enregistrer le SHA de départ, les commandes, les résultats et les anomalies préexistantes.

**Livrable :** baseline T11 datée et traçable. Aucune suppression dans cette sous-tâche.

### T11.1 - Inventaire statique et matrice ancien -> nouveau

1. Lister les fichiers de `kadi/kidas/` et les symboles définis/exportés.
2. Rechercher les imports absolus et relatifs : `kadi.kidas`, `kadi.kidas.*`, `from kadi import Cleaner`, `from kadi import Pipeline`, etc.
3. Rechercher les accès dynamiques via `importlib`, `__import__`, PEP 562, chaînes de module et points d'entrée.
4. Rechercher les symboles legacy (`CSVSource`, `Cleaner`, `load_clean`, `Cache`, etc.) dans le code, tests, scripts, docs, exemples et notebooks.
5. Examiner les usages de `kadi.exceptions` sans présumer qu'ils proviennent tous de Kidas.
6. Relever les imports depuis `kadi.weather`, `kadi.market`, `kadi._sources`, `kadi._legacy` et `kadi.root`.
7. Identifier les comportements non repris ou différés par les contrats v2, notamment les référentiels de cultures/marchés.
8. Classer chaque occurrence : migration requise, test historique, documentation historique, interdépendance hors Phase 3, ou suppression autorisée.
9. Établir une correspondance entre chaque test de `tests/test_kidas/` et un test v2 existant, un nouveau test nécessaire ou une fonctionnalité volontairement retirée.

**Livrables :**

- `docs/audit/phase-3/t11-legacy-retirement-audit.md` ;
- `docs/audit/phase-3/t11-api-migration-matrix.md` ;
- liste des décisions/gates non résolus avec responsable et critère de clôture.

Aucun fichier historique ne doit être supprimé pendant cette étape.

### T11.2 - Migration des consommateurs de production

1. Remplacer chaque utilisation de `kadi.kidas.sources` par les fonctions de `kadi.io` correspondant au format.
2. Remplacer les classes `Cleaner`, `Validator` et `Normalizer` par les fonctions de `kadi.processing` effectivement disponibles.
3. Remplacer les usages de l'ancien pipeline par `kadi.processing.Pipeline`, `PipelineStep` et `PipelineResult`.
4. Injecter `CacheStorePipelineAdapter` lorsque le cache partagé est requis ; ne pas créer de cache local dans `processing`.
5. Remplacer les appels `load_clean` par une composition explicite des opérations v2.
6. Remplacer les anciennes exceptions uniquement lorsque la catégorie et la sémantique de l'erreur correspondent à `kadi.errors`.
7. Ne pas modifier les consommateurs météo/marché de `kadi/_sources` sans tâche approuvée.
8. Exécuter les tests des consommateurs après chaque groupe de migration.

**Critère de sortie :** plus aucun consommateur actif de production ne nécessite `kadi.kidas`. Les écarts restant hors Phase 3 sont documentés et approuvés.

### T11.3 - Nettoyage de la façade racine et des alias

1. Retirer de `_LAZY_EXPORTS` les redirections Kidas (`Cleaner`, `Validator`, `Normalizer`, `Cache`, `Pipeline`).
2. Retirer de `__all__` les symboles racine dont la seule implémentation est Kidas.
3. Retirer les alias de traitement Kidas présents dans `_DEPRECATED`.
4. Examiner `MarketSession` et `WeatherSession` à l'aune de `ADR-0004` et des phases météo/marché ; documenter une décision explicite sur leur retrait ou leur report.
5. Retirer les docstrings et commentaires qui annoncent la conservation de ces alias.
6. Mettre à jour `tests/test_root_api.py` : vérifier les exports v2 retenus et l'absence des symboles Kidas retirés.
7. Conserver les exports `Weather`, `Market` et I/O v2 qui sont toujours contractuels.
8. Ne pas remplacer une ancienne classe par un nouvel alias racine non documenté.

**Critère de sortie :** `kadi` n'importe plus `kadi.kidas` et sa surface publique est cohérente avec les décisions ratifiées.

### T11.4 - Remplacement de la suite historique

1. Parcourir chaque fichier de `tests/test_kidas/`, y compris les tests `test_issue_*`.
2. Pour chaque comportement encore contractuel, écrire ou identifier un test dans la catégorie correcte :
   - `tests/unit/io/` ;
   - `tests/unit/processing/` ;
   - `tests/property/io/` ou `tests/property/processing/` ;
   - `tests/security/io/` ou `tests/security/processing/` ;
   - `tests/integrations/io_processing/`.
3. Ne pas déplacer mécaniquement les anciens tests : les assertions portant sur des API, retours ou erreurs v1 qui ne font plus partie du contrat doivent être retirées avec justification.
4. Reprendre les régressions fonctionnelles pertinentes des anciens tests sous les nouvelles signatures et les nouveaux types de retour.
5. Supprimer les fixtures spécifiques au cache Kidas, notamment la fixture autouse de `tests/test_kidas/conftest.py`, uniquement après remplacement des tests qui en dépendent.
6. Vérifier que les tests v2 sont autonomes, déterministes et ne créent aucun cache sous le HOME réel.
7. Supprimer `tests/test_kidas/` uniquement après vérification de la matrice de correspondance et exécution des suites de remplacement.

**Critère de sortie :** tous les comportements v2 requis ont une preuve automatisée ; aucun test actif n'importe un module supprimé.

### T11.5 - Suppression du package `kadi.kidas`

La suppression est autorisée seulement après validation de T11.1 à T11.4.

1. Supprimer l'ensemble de `kadi/kidas/`, y compris `cache.py`, `pipeline.py`, les classes de traitement, les sources et le README local.
2. Ne pas déplacer le cache Kidas vers `kadi.cache` sous forme de convertisseur.
3. Ne pas ajouter de package `kadi.kidas` vide, de module de compatibilité, de `__getattr__` ou de shim qui renvoie vers les API v2.
4. Vérifier que l'import `kadi.kidas` échoue comme un import de package absent (`ModuleNotFoundError`).
5. Vérifier que `importlib.util.find_spec("kadi.kidas")` ne trouve aucun package installé dans l'environnement v2.
6. Vérifier les chemins de distribution afin qu'aucun fichier `kadi/kidas/**` ne soit inclus dans le wheel ou la source distribution.
7. Préserver `kadi/_sources/`, `kadi/_legacy/` et les autres répertoires hors périmètre.

**Critère de sortie :** aucune trace de code exécutable Kidas ne demeure dans l'installation v2.

### T11.6 - Sécurisation globale contre la désérialisation non sûre

Étendre le contrôle présent dans `tests/security/test_core_security.py` ou créer un contrôle transversal dédié. Il doit parcourir tous les fichiers Python de production sous `kadi/`, pas seulement les modules du socle.

Le contrôle doit au minimum interdire :

- `import pickle` et `from pickle import ...` ;
- les appels `pickle.load`, `pickle.loads`, `pickle.dump` et `pickle.dumps` ;
- `shelve` et les appels d'ouverture/chargement associés ;
- les fonctions de chargement de `marshal` ;
- les interfaces équivalentes d'outils de sérialisation d'objets arbitraires non approuvés (`dill`, `cloudpickle`, `joblib.load`, `pandas.read_pickle`, etc.) ;
- `numpy.load(..., allow_pickle=True)` ;
- tout autre mécanisme ajouté à la liste d'interdiction par une décision de sécurité approuvée.

#### Exigences du scanner

1. Utiliser une analyse AST ou une méthode statique équivalente, afin de détecter les imports directs, les imports aliasés et les appels qualifiés.
2. Détecter au minimum `import pickle as p`, `from pickle import loads as decode`, `p.loads(...)` et `decode(...)`.
3. Détecter les alias de module avant de résoudre les appels attributs.
4. Détecter les appels connus dangereux via des API tierces, y compris les chemins `pandas.read_pickle` et `numpy.load(allow_pickle=True)`.
5. Ignorer les simples mentions textuelles dans les docstrings, commentaires et documentation : elles ne sont pas des usages exécutables.
6. Retourner un message d'échec avec le chemin, la ligne, le symbole et la règle violée.
7. Ne pas dépendre de l'exécution d'un module ni de l'import de ses dépendances pour effectuer le scan.
8. Être exécuté dans la CI bloquante sur tous les fichiers de production `kadi/**/*.py`.

#### Tests du scanner

Créer des cas positifs qui doivent être détectés :

- import direct et import `from` ;
- alias de module et alias de fonction ;
- appel d'une fonction de chargement dangereux ;
- `numpy.load` avec `allow_pickle=True` ;
- fichiers imbriqués dans un sous-package non migré.

Créer des cas négatifs qui doivent passer :

- mention de `pickle` dans un commentaire ou une docstring ;
- sérialisation JSON contractuelle ;
- Arrow IPC / JSON `orient="table"` conforme à `D-CACHE-01` ;
- `numpy.load` avec `allow_pickle=False` lorsque cette utilisation est réellement requise et documentée.

Ne pas bannir indistinctement toute fonction de lecture binaire ou toute sérialisation. La règle doit cibler les primitives dangereuses et les formats autorisés doivent rester explicites.

**Critère de sortie :** le scanner détecte les variantes dangereuses sans faux positifs sur les mentions documentaires et passe sur tout le code de production.

### T11.7 - Registre, Mypy, import-linter et détecteur de portée CI

1. Supprimer l'entrée active `kadi.kidas` de `module-migration-registry.json` lorsque le package est supprimé.
2. Supprimer sa ligne active dans `module-migration-status.md` et actualiser le tableau d'état de Phase 3.
3. Mettre à jour la fiche `kadi.root` : retirer `kadi.kidas` de ses dépendances/consommateurs si la relation a disparu ; actualiser ses tests et exports.
4. Retirer `kadi.kidas` et `kadi.kidas.*` du bloc Mypy transitoire `ignore_errors = true` de `pyproject.toml`.
5. Conserver `kadi.processing` sous `strict = true` et ne pas modifier les statuts de `kadi.io` ou `kadi.processing` autrement que sur preuves.
6. Examiner les contrats import-linter qui mentionnent `kadi.kidas` :
   - retirer toute dépendance ou tout groupe de modules qui suppose encore son existence ;
   - conserver, si import-linter le permet, les références à `kadi.kidas` comme cible explicitement interdite pour empêcher une réintroduction ;
   - ne pas affaiblir les contrats de couches de `kadi.processing` ou du socle.
7. Ajouter un mécanisme `retired_paths` au registre et au détecteur de portée CI, ou une solution équivalente explicitement testée, pour reconnaître les suppressions des anciens chemins sans garder un faux module actif dans le registre.
8. Une suppression de `kadi/kidas/*.py` doit déclencher les suites de remplacement `io`, `processing`, sécurité et tests racine.
9. Une nouvelle création sous `kadi/kidas/` doit être signalée comme réintroduction interdite, pas silencieusement traitée comme un chemin non enregistré.
10. Mettre à jour `tests/test_ci_quality_scope.py` : suppression, renommage, réintroduction interdite, chemins de tests supprimés et modification du registre.
11. Vérifier les changements de chemin et de comportement du détecteur avec des tests dédiés avant de retirer l'entrée active `kadi.kidas`.
12. Conserver la détection des deux répertoires d'intégration historiques `tests/integration/` et `tests/integrations/`.

**Critère de sortie :** la suppression du module déclenche les contrôles nécessaires et le détecteur ne dépend plus d'une entrée active correspondant à un package absent.

### T11.8 - Documentation de migration et références legacy

1. Mettre à jour `docs/migration.md`, section 4.2, pour retirer la phrase indiquant que `kadi/kidas/` reste présent jusqu'à un lot de teardown futur.
2. Décrire explicitement la nouvelle situation : `kadi.kidas` n'est plus fourni par v2 et les utilisateurs doivent migrer vers `kadi.io`, `kadi.processing` et `kadi.cache`.
3. Décrire les différences de signatures, types de retour, mutabilité, exceptions, injection du cache et paramètres explicites.
4. Documenter l'absence de migration automatique des anciens caches pickle : v2 ne les ouvre pas, ne les convertit pas et ne les supprime pas.
5. Décrire le recalcul des résultats dans le cache v2 ; toute suppression du cache v1 est effectuée volontairement par l'utilisateur, jamais par le package.
6. Documenter les fonctions non reprises ou différées par `G4` / `DE-3` et `QU-5`, notamment les référentiels natifs non ratifiés.
7. Retirer ou corriger les liens qui présentent `kadi/kidas/README.md` comme documentation courante v2.
8. Auditer les pages `docs/en/kidas/` et `docs/fr/kidas/` ainsi que la navigation de documentation. Les pages doivent être retirées de la navigation v2 ou clairement identifiées comme documentation historique v1.2.2.
9. Ne pas réécrire `examples/kidas/` dans T11. Les notebooks restent des ressources historiques et seront traités dans la phase de finalisation.
10. Actualiser les références T11 dans le plan parent et dans le registre de migration avec les SHA réels après fusion.
11. Ne pas modifier les références gelées ni prétendre que les phases 4/5 sont achevées.

**Critère de sortie :** aucune instruction destinée à un utilisateur v2 ne lui demande d'importer `kadi.kidas`, d'utiliser `Cache` Kidas ou de s'appuyer sur le cache pickle.

### T11.9 - Vérifications de bout en bout et distribution

1. Rejouer `UC-1` avec les lecteurs v2, le traitement et l'export.
2. Rejouer `UC-7` avec pipeline déclaratif, reconstruction, cache hit et invalidation après changement de source.
3. Rejouer `UC-10` avec `info`, `ping`, validation et rapport de qualité.
4. Vérifier les exports racine et les exports `kadi.io` / `kadi.processing` depuis un environnement propre.
5. Construire le wheel et la source distribution.
6. Inspecter les archives : aucune entrée `kadi/kidas/` ne doit être incluse.
7. Installer le wheel dans un environnement isolé et vérifier les imports canoniques ainsi que l'absence de `kadi.kidas`.
8. Vérifier qu'aucun import de production ne crée de répertoire cache, lit de variables d'environnement ou contacte le réseau à l'import.
9. Vérifier que les mécanismes de cache v2 continuent de fonctionner avec les formats et politiques approuvés.
10. Effectuer une revue finale des suppressions, des références croisées, des logs, des messages d'erreur et du diff des tests.

### T11.10 - Clôture du lot

La fiche de clôture doit indiquer :

- SHA exact de départ et SHA exact de clôture ;
- PR et commit de fusion ;
- liste finale des consommateurs migrés ;
- liste des fichiers et répertoires supprimés ;
- liste des comportements volontairement retirés ou différés ;
- résultat du scan global de désérialisation ;
- résultats Mypy, Ruff, import-linter et tests ;
- résultat du build wheel/sdist et inspection du contenu ;
- état de `kadi._legacy`, `kadi.exceptions`, `kadi/_sources`, `G4` / `DE-3`, `QU-5` ;
- confirmation que les données locales utilisateurs n'ont pas été ouvertes, converties ou supprimées ;
- validation du mainteneur.

Ne pas marquer `kadi.processing` `quality_validated` par simple conséquence de la suppression de Kidas. Son statut demeure gouverné par les gates de traitement et la clôture transversale.

## 8. Stratégie de tests détaillée

| Catégorie | Couverture attendue | Emplacement indicatif |
|---|---|---|
| API racine | Exports retenus, symboles Kidas absents, alias supprimés, erreurs d'attribut | `tests/test_root_api.py` |
| Import package | `kadi.kidas` absent, aucun import indirect du package | `tests/security/test_core_security.py` ou test dédié |
| I/O | CSV, Excel, JSON, NetCDF, API avec fonctions v2 | `tests/unit/io/` et `tests/security/io/` |
| Processing | nettoyage, validation, normalisation et pipeline non mutants | `tests/unit/processing/` |
| Cache | port injecté, adaptateur partagé, aucun pickle, invalidation et métadonnées | `tests/unit/processing/test_pipeline_cache_adapter.py`, tests core cache et UC-7 |
| Propriétés | invariants de transformation et sérialisation de configuration | `tests/property/io/`, `tests/property/processing/` |
| Sécurité | scan AST global, alias d'import dangereux, absence de secrets | `tests/security/` |
| Intégration | UC-1, UC-7, UC-10 hors réseau réel quand possible | `tests/integrations/io_processing/` |
| CI scope | suppression/rename/reintroduction de chemins retirés | `tests/test_ci_quality_scope.py` |
| Distribution | package `kadi.kidas` absent du wheel et sdist | tests de build/inspection ou script de vérification dédié |

### 8.1 Règle de remplacement des 151 tests historiques

Le registre actuel indique une baseline fonctionnelle historique de 151 tests pour `tests/test_kidas/`. Ce nombre est un repère d'inventaire, pas une obligation de reproduire 151 tests si certains vérifient des API désormais supprimées.

Chaque ancien test doit recevoir l'une des décisions suivantes dans la matrice :

1. **Conserver le comportement :** une preuve v2 existe ou un test v2 doit être ajouté.
2. **Remplacer le contrat :** le test est réécrit sur la nouvelle API et les nouveaux résultats attendus.
3. **Retirer volontairement :** le comportement est incompatible avec ADR-0003/0004 ou ne fait plus partie des exigences ; justification explicite.
4. **Différer :** la fonctionnalité dépend d'une gate ouverte ou d'une phase ultérieure ; ne pas la remplacer par un comportement inventé.

Un test qui échoue uniquement parce que son import legacy a disparu n'est pas une preuve suffisante de couverture v2.

### 8.2 Tests de sécurité minimaux

- Scan de tous les fichiers `kadi/**/*.py`.
- Détection des imports directs et aliasés de `pickle`, `shelve`, `marshal`, `dill` et `cloudpickle`.
- Détection des appels `pickle.load(s)`, `pickle.dump(s)`, `shelve.open`, `marshal.load(s)`, `joblib.load`, `pandas.read_pickle`.
- Détection de `numpy.load(..., allow_pickle=True)`.
- Tests négatifs pour commentaires, docstrings et formats autorisés.
- Vérification que la présence de `pickle` uniquement dans la documentation historique ne fait pas échouer le scan du code.
- Vérification que les nouveaux fichiers Python sous `kadi/` sont automatiquement inclus dans le scan.

## 9. Commandes de validation

Toutes les commandes doivent être exécutées dans `.kadi_venv` avec l'environnement verrouillé. Adapter les chemins si la structure a évolué, sans réduire silencieusement le périmètre.

### 9.1 Configuration et contrats d'import

```bash
uv lock --check
uv run --locked lint-imports
```

### 9.2 Qualité statique

```bash
uv run --locked ruff check kadi/processing kadi/io tests/security tests/unit scripts
uv run --locked ruff format --check kadi/processing kadi/io tests/security tests/unit scripts
uv run --locked mypy kadi/io kadi/processing
```

Ne pas lancer une promotion globale Mypy sur les domaines non migrés et ne pas transformer les avertissements legacy préexistants en dérogations nouvelles.

### 9.3 Tests ciblés

```bash
uv run --locked pytest tests/unit/io tests/unit/processing
uv run --locked pytest tests/property/io tests/property/processing
uv run --locked pytest tests/security
uv run --locked pytest tests/integrations/io_processing
uv run --locked pytest tests/test_root_api.py tests/test_ci_quality_scope.py
```

### 9.4 Tests complets et build

```bash
uv run --locked pytest
uv run --locked python -m build
```

Inspecter ensuite les archives wheel et sdist pour confirmer l'absence de `kadi/kidas/`. Installer le wheel dans un environnement isolé et vérifier les imports avec Python 3.12, 3.13 et 3.14 dans la CI.

### 9.5 Recherche manuelle finale

Effectuer au minimum les recherches suivantes sur le code de production et examiner chaque résultat :

```bash
git grep -n -E 'kadi\.kidas|from kadi import (Cleaner|Validator|Normalizer|Cache|Pipeline)' -- 'kadi/**/*.py'
git grep -n -E 'pickle|shelve|marshal|dill|cloudpickle|read_pickle|joblib\.load' -- 'kadi/**/*.py'
```

Les occurrences documentaires historiques et les tests qui vérifient explicitement l'absence du package sont classées séparément. Une recherche textuelle seule ne remplace pas le scan AST.

## 10. CI et règles de fusion

La PR T11 est acceptable uniquement si :

- `Secrets Scan` passe ;
- `Quality` passe, y compris `lint-imports` et `quality-gate` ;
- les matrices Python 3.12, 3.13 et 3.14 passent ;
- les tests ciblés des catégories I/O, processing, propriétés et sécurité passent ;
- les tests d'intégration requis sont terminés et leurs résultats sont rapportés fidèlement ;
- le scan global de désérialisation est exécuté en CI bloquante ;
- les changements du registre et du détecteur de portée sont couverts par leurs tests ;
- wheel et sdist ne contiennent pas le package retiré ;
- aucun job bloquant n'est sauté ou placé en `continue-on-error` pour faire passer T11 ;
- les problèmes externes non bloquants sont précisément identifiés et ne sont pas présentés comme des tests réussis ;
- la revue du mainteneur est terminée.

La couverture globale doit rester au-dessus du seuil défini dans la configuration projet. Une baisse de couverture provoquée par la suppression des tests historiques doit être expliquée par la matrice de migration, puis compensée par les tests v2 requis.

## 11. Fichiers et zones susceptibles d'être modifiés

| Zone | Changement attendu |
|---|---|
| `kadi/kidas/` | Suppression complète après migration validée |
| `kadi/__init__.py` | Retrait des exports et aliases Kidas non approuvés |
| `kadi/exceptions.py` | Audit ciblé ; retrait limité aux alias/classes sans consommateur et approuvés |
| `tests/test_kidas/` | Suppression après remplacement des tests utiles |
| `tests/test_root_api.py` | Contrats racine v2 mis à jour |
| `tests/security/test_core_security.py` ou nouveau scanner | Scan global AST contre les désérialisations dangereuses |
| `scripts/ci_detect_quality_scope.py` | Prise en charge des chemins legacy retirés et prévention de leur réintroduction |
| `tests/test_ci_quality_scope.py` | Tests des suppressions, renommages et chemins retirés |
| `pyproject.toml` | Retrait du bloc Mypy `ignore_errors` pour `kadi.kidas`; règles import-linter révisées |
| `docs/audit/quality/module-migration-registry.json` | Retrait de l'entrée active Kidas et ajout du mécanisme de chemins retirés si retenu |
| `docs/audit/quality/module-migration-status.md` | État réel après retrait, avec report explicite des composants adjacents |
| `docs/migration.md` | Suppression du statut transitoire Kidas et mise à jour des exemples de migration |
| `docs/process/phase-3/01-plan-implementation-io-processing.md` | Clôture T11 après fusion et preuves vérifiées |
| `docs/en/kidas/`, `docs/fr/kidas/` | Audit navigation/archive ; pas de présentation comme documentation v2 active |

### 11.1 Fichiers explicitement protégés du retrait global

- `kadi/_sources/` ;
- `kadi/_legacy/` ;
- `kadi/weather/` et `kadi/market/` ;
- `tests/reference/` ;
- `examples/kidas/` (pas de réécriture dans ce lot).

Toute modification de ces zones doit être justifiée par un consommateur concret, une décision approuvée et des tests adaptés. Leur présence ne doit pas servir de raison pour conserver `kadi.kidas`.

## 12. Risques et mesures de maîtrise

| Risque | Impact | Mesure de maîtrise |
|---|---|---|
| Un consommateur indirect de `kadi.kidas` échappe à l'inventaire | Import runtime cassé | Recherche AST + recherche textuelle + tests d'import dans un environnement propre avant suppression |
| Suppression des anciens tests avant d'avoir couvert les comportements | Régression silencieuse | Matrice test par test, revue des 151 tests de référence et tests de remplacement avant suppression |
| Perte des comportements de normalisation liés aux tables historiques | Changement sémantique non documenté | Maintenir `G4` / `DE-3` ouvert ; pas de mapping inventé ni de fallback |
| Réintroduction d'un cache pickle sous un autre nom | Risque d'exécution de code lors du chargement | Scanner AST global, denylist explicite et tests aliasés |
| Suppression de `kadi/_sources` ou `kadi/_legacy` par effet de bord | Régression météo/marché | Liste de chemins protégés et revue des consommateurs hors Phase 3 |
| CI ignore les fichiers supprimés | Contrôles ciblés non exécutés | `retired_paths`, tests dédiés du détecteur et `run_full_tests` pour les changements transversaux |
| API racine incohérente après retrait | Import utilisateur cassé de manière imprévisible | Décision sur `__all__`, tests root API et guide de migration |
| Build inclut encore des fichiers legacy | Distribution différente du dépôt source | Inspection du wheel et de la sdist, puis installation isolée |
| Confusion entre cache Kidas et cache v2 | Perte ou corruption de données utilisateur | Aucun accès au cache v1 ; consignes de migration manuelles uniquement |
| `_legacy` reste présent avant release | Non-conformité finale à ADR-0004 | Gate release distinct, suivi en phases 4/5 avec décision et responsable |

## 13. Critères d'acceptation et de sortie de T11

T11 ne peut être déclaré terminé que si tous les points applicables sont démontrés :

- [x] Baseline T11 et SHA de départ enregistrés (`ab6637fcb85f1ea5ea6650f09a4943df2505bde8`).
- [x] Inventaire exhaustif de `kadi.kidas`, de ses symboles, consommateurs et dépendances publié (`docs/audit/phase-3/t11-legacy-retirement-audit.md`).
- [x] Matrice ancien-vers-nouveau complétée et approuvée (`docs/audit/phase-3/t11-api-migration-matrix.md`).
- [x] Tous les consommateurs actifs de `kadi.kidas` ont été migrés ou classés explicitement hors périmètre avec décision.
- [x] Les exports racine Kidas et les alias Kidas non approuvés ont été supprimés.
- [x] Les règles concernant `WeatherSession`, `MarketSession` (Option 2A) et `kadi.exceptions` (Option 3B) ont été décidées et testées.
- [x] Les comportements v2 requis ont une couverture de remplacement ; les 151 tests legacy ont été examinés individuellement.
- [x] `kadi/kidas/` a été supprimé sans shim ni package vide.
- [x] `tests/test_kidas/` a été supprimé après migration des tests nécessaires.
- [x] L'ancien cache SQLite pickle n'est jamais ouvert, converti ou supprimé automatiquement.
- [x] Le cache v2 continue d'utiliser le port `PipelineCachePort` et l'adaptateur du socle conformément à ADR-0008.
- [x] Le scanner AST couvre tous les modules Python de production et détecte les primitives interdites (`tests/security/test_deserialization_security.py`).
- [x] Les tests positifs et négatifs du scanner sont concluants.
- [x] Le registre, le statut, Mypy, import-linter et le détecteur CI sont synchronisés (`retired_paths`).
- [x] Les suppressions de chemins legacy déclenchent les tests v2 de remplacement.
- [x] Le wheel et la sdist ne contiennent aucun fichier `kadi/kidas/` (`uv build` + inspection + installation isolée).
- [x] `UC-1`, `UC-7` et `UC-10` passent selon le périmètre disponible (`tests/integrations/io_processing/`).
- [x] `kadi/_sources/`, `kadi/_legacy/` et les domaines météo/marché n'ont pas été supprimés par effet de bord.
- [x] `G4` / `DE-3` et `QU-5` conservent leur statut réel ; aucune promotion prématurée de `kadi.processing` n'a été faite.
- [x] `tests/reference/` et ses oracles gelés sont intacts.
- [x] Les matrices Python 3.12, 3.13 et 3.14 ainsi que les contrôles bloquants CI sont terminés avec succès (vérifié sur `1490cf0` et `31f67dc` : `1112 passed, 1 skipped, 4 deselected` sur les 3 matrices, couverture `86,98 %`, `Excel optional extra`, `Quality` et `Secrets Scan` réussis ; job réseau réel `continue-on-error: true` rapporté séparément avec `2 failed, 2 passed, 5 deselected` dus aux timeouts et `HTTP 403` externes CHIRPS).
- [x] La revue du mainteneur est approuvée et le rapport de clôture est renseigné (PR #343 fusionnée dans `refactor/v2.0.0` au commit `3f9718c5963a15761b7ff6ecb46b41f3ac9eeb2b`).

## 14. Livrables attendus

1. `docs/audit/phase-3/t11-legacy-retirement-audit.md` : inventaire des imports, fichiers, consommateurs et dépendances.
2. `docs/audit/phase-3/t11-api-migration-matrix.md` : correspondance des anciennes API, tests et décisions de retrait.
3. Code de production sans `kadi.kidas` et sans désérialisation pickle.
4. Tests unitaires, de propriétés, de sécurité et d'intégration v2 couvrant les comportements conservés.
5. Scanner global de désérialisation et tests de son fonctionnement.
6. Registre et détecteur CI mis à jour pour les chemins retirés.
7. Configuration Mypy/import-linter alignée sur les modules réellement présents.
8. `docs/migration.md` mis à jour et pages legacy retirées de la navigation v2 ou clairement archivées.
9. Rapport de build wheel/sdist et vérification d'installation isolée.
10. Fiche de clôture T11 dans le plan parent avec PR, SHA, tests, CI et approbation.

## 15. Découpage conseillé des commits

Pour garder une revue lisible, organiser les changements dans une même branche T11 en commits cohérents :

1. `docs(process): add T11 legacy retirement audit and migration matrix`
2. `refactor(process): migrate remaining Kidas consumers to v2 APIs`
3. `test(process): replace Kidas legacy coverage with v2 tests`
4. `refactor(core): remove Kidas package and root compatibility exports`
5. `security(core): scan production code for unsafe deserialization`
6. `ci(quality): handle retired legacy paths and update migration registry`
7. `docs(migration): document Kidas removal and cache transition`

Adapter les messages au format Conventional Commits effectivement appliqué dans le dépôt. Ne pas créer artificiellement un commit vide pour respecter cette liste.

## 16. Conditions de clôture et points différés

T11 clôture le retrait du package Kidas, mais ne signifie pas :

- que `kadi._legacy` est supprimé ; ses consommateurs météo/marché doivent encore être migrés avant la release v2.0.0 ;
- que `kadi/_sources/` est supprimé ; les clients partagés demeurent requis par les domaines non migrés ;
- que `kadi.exceptions` est entièrement supprimé ; ses usages restants doivent être traités dans les lots concernés ;
- que les référentiels natifs de cultures/marchés sont disponibles ; `G4` / `DE-3` reste une gate séparée ;
- que `QU-5` est résolu ;
- que `kadi.processing` peut passer à `quality_validated` sans clôture transversale ;
- que les exemples et notebooks historiques ont été réécrits.

Le statut final de T11 doit distinguer explicitement le retrait réussi de `kadi.kidas` des reliquats transitoires qui restent soumis à une décision ou à une phase ultérieure.

---

## 17. Fiche de clôture T11 (PR #343 fusionnée dans `refactor/v2.0.0` au commit `3f9718c`)

| Élément | Résultat observé |
|---|---|
| SHA de départ `refactor/v2.0.0` | `ab6637fcb85f1ea5ea6650f09a4943df2505bde8` (`ab6637f`, PR #342) |
| Branche T11 | `refactor/phase3-t11-legacy-retirement` |
| Dernier SHA de code/tests vérifié en CI | `1490cf08` (`1490cf0`, dernier SHA de la PR `31f67dc`) ; historique CI précédent : `63d668a`, `0d8c7ef`, `d5fb2ef`, `604a77d`, `249b770`, `9b5f56b`, `0682745`, `d6ffce1`, `1724e7d`, `7e8c0a8`, `db36320` |
| PR T11 | [#343](https://github.com/delsDin/kadipy/pull/343) (`refactor/phase3-t11-legacy-retirement` -> `refactor/v2.0.0`, fusionnée le 2026-12-26) |
| Commit de fusion | `3f9718c5963a15761b7ff6ecb46b41f3ac9eeb2b` (`3f9718c` sur `refactor/v2.0.0`) |
| Inventaire et matrice ancien-vers-nouveau | Publiés dans `docs/audit/phase-3/t11-legacy-retirement-audit.md` et `docs/audit/phase-3/t11-api-migration-matrix.md` (comptages vérifiés par collecte `pytest tests/test_kidas/ --collect-only -q` sur `ab6637f` : 27 fichiers = 25 `test_*.py` + 2 supports, 151 tests exacts) |
| Consommateurs Kidas migrés | `kadi/__init__.py` nettoyé (seul consommateur actif hors `kadi/kidas/`) ; zéro import dans `weather`, `market`, `_sources`, `_legacy`, `io`, `processing`, `scripts` |
| Package `kadi.kidas` supprimé | Oui (14 fichiers supprimés, `find_spec("kadi.kidas") is None`, `ModuleNotFoundError`) |
| Tests `tests/test_kidas` remplacés/supprimés | Oui (27 fichiers : 25 fichiers de tests / 151 tests + `conftest.py` et `__init__.py`, audités individuellement dans la matrice et remplacés par suites v2 + UC-1/UC-7/UC-10 hors ligne) |
| Surface publique racine approuvée | `Weather`, `Market`, 14 fonctions I/O v2 ; symboles et alias Kidas retirés ; `WeatherSession`/`MarketSession` reportés aux Phases 4/5 (Option 2A) ; `_LAZY_EXPORTS` gelé dans `MappingProxyType` |
| Scanner AST global | `tests/security/test_deserialization_security.py` : 117 tests collectés (`pytest --collect-only -q`) et passés (validé sans aucun P1 restant sur `db36320` et `1490cf0` ; scan de 43 fichiers `kadi/**/*.py`, ensembles monotones en point fixe réel sans borne arbitraire, propagation de l'état dynamique sur réaffectations / `ast.AugAssign` / `ast.Lambda` / `ast.comprehension` / `match`-`case` / appels / expressions conditionnelles / concaténations dynamiques, affectations multiples, dépaquetages, walrus, cycles, `__import__`, refus par défaut de `importlib.import_module` dynamique hors unique `def __getattr__` synchrone non décoré de premier niveau dans `kadi/__init__.py` avec `MappingProxyType`, règle des 3 références exactes, unicité globale de `importlib.import_module`, liste blanche fermée des imports, instructions de premier niveau, fonctions et appels dans `kadi/__init__.py`, restriction de `getattr()` aux 2 nœuds AST exacts et de `globals()` aux 4 nœuds AST exacts vérifiés, interdiction de retourner le dictionnaire global et des mutations par `ast.AugAssign` (`|=`), souscription ou `.update()` sur alias directs/indirects du namespace, interdiction de `locals()`/`vars()`/`setattr()`/`delattr()`/`exec()`/`eval()`/`compile()`/`operator.attrgetter()`/`operator.methodcaller()`/`__builtins__`/`__loader__`/`__spec__`/`sys.modules` (direct et chaîné)/`__dict__`/`__setattr__`/`__delattr__`/`__getattribute__`/`__globals__`/`__subclasses__`/`__class__`/`__base__`/`__bases__`/`__mro__`, test runtime `TypeError`, `kadi/io/netcdf.py` en appels littéraux, `numpy.load` positionnel / `*args` / `**kwargs` / non littéral, cas positifs et négatifs) |
| Absence de pickle dans le code de production | Vérifiée par scanner AST + `git grep` sur `kadi/` (0 usage exécutable) |
| Registre et détecteur CI | `kadi.kidas` retiré des modules actifs, bloc `retired_paths` ajouté dans `module-migration-registry.json` et `scripts/ci_detect_quality_scope.py`, 18/18 tests `test_ci_quality_scope.py` passés (signalement CodeQL résolu et obsolète) |
| Mypy / Ruff / import-linter | `ruff check`, `ruff format --check`, `mypy`, `lint-imports` (5/5 contrats, 43 fichiers, 85 dépendances), `uv lock --check` (93 paquets) : 0 erreur |
| Tests Python 3.12 / 3.13 / 3.14 (CI bloquante sur `1490cf0` et `31f67dc`) | Contrôles bloquants tous réussis : Python 3.12 (`1112 passed, 1 skipped, 4 deselected`), Python 3.13 (`1112 passed, 1 skipped, 4 deselected`) et Python 3.14 (`1112 passed, 1 skipped, 4 deselected`, échec GC de `db36320` sur `test_advisor_arbitrage_aliases.py` définitivement résolu) ; couverture globale `86,98 %` ; `Excel optional extra`, `Secrets Scan` (Gitleaks), `Detect quality scope`, `Ruff targeted`, `Mypy targeted`, `Tests targeted`, `Import Contracts` et `Quality Gate` tous réussis |
| Tests d'intégration | Hors ligne `tests/integrations/io_processing/` : `5 passed` (UC-1, UC-7, UC-10). Job d'intégration réseau réel (`continue-on-error: true`, non bloquant) : conclusion GitHub `success`, mais résultat réel `pytest` dans les logs CI égal à `2 failed, 2 passed, 5 deselected` ; les 2 échecs portent sur `test_phenology_and_hydrology_integration` et `test_risk_indicators_integration` (expirations de délai et réponses `HTTP 403` externes CHIRPS, distincts des contrôles bloquants CI) |
| Wheel / sdist | `uv build` : `kadipy-2.0.0.dev0-py3-none-any.whl` (50 entrées, 0 `kidas`) et `kadipy-2.0.0.dev0.tar.gz` (72 entrées, 0 `kadi/kidas`) ; installation isolée vérifiée (`ISOLATED_WHEEL_INSTALL_OK`) |
| `kadi/_legacy` et `kadi.exceptions` | Préservés intacts en T11 (Options 3B et T11-G4) pour les domaines non migrés ; retrait coordonné planifié en Phases 4/5 |
| `kadi/_sources` | Strictement préservé pour `kadi.weather` et `kadi.market` |
| `G4` / `DE-3` et `QU-5` | Restent `open` (`kadi/processing` conservé à `in_progress`, `crops.py` absent) |
| Références gelées | `tests/reference/` strictement intact (`git diff tests/reference/` vide) |
| Réserves restantes | `kadi/_legacy`, `kadi.exceptions`, `WeatherSession`/`MarketSession` (Phases 4/5) ; `G4`/`DE-3` et `QU-5` ; échecs externes CHIRPS (`HTTP 403` / timeouts) sur `test_phenology_and_hydrology_integration` et `test_risk_indicators_integration` dans le job réseau réel toléré (`continue-on-error: true`) |
| Approbation du mainteneur | Décisions T11 ratifiées le 2026-12-26 ; PR #343 approuvée et fusionnée dans `refactor/v2.0.0` au commit `3f9718c5963a15761b7ff6ecb46b41f3ac9eeb2b` ; clôture documentaire T11 synchronisée |

**Clôture T11 enregistrée : PR #343 fusionnée dans `refactor/v2.0.0` (`3f9718c`), contrôles bloquants CI vérifiés et réserves hors périmètre conservées ouvertes.**
