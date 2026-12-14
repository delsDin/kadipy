# Plan d’exécution — Tâche 6 : Configuration de pytest et de la couverture

**Phase :** 1 — Processus et outillage
**Projet :** KadiPy v2.0.0
**Statut :** Accompli (Option 2 validée : centralisation dans `pyproject.toml`)
**Emplacement recommandé :** `docs/process/phase-1/06-pytest-coverage.md`

---

## 1. Objectif

Centraliser la configuration de pytest dans `pytest.ini` afin de rendre l’exécution des tests cohérente, explicite et reproductible. Configurer également la mesure de couverture du paquet `kadi/`, en tenant compte de la stratégie de développement incrémental module par module.

À l’issue de cette tâche :

- pytest connaît les répertoires de tests et les règles communes d’exécution ;
- les marqueurs permettent de relier les tests aux exigences et de sélectionner les catégories de tests ;
- la couverture mesure le code de `kadi/`, y compris les branches ;
- les commandes locales et celles de la CI utilisent les mêmes conventions ;
- les contrôles ciblés peuvent être appliqués au module traité par une PR, tandis que le contrôle global reste informatif pendant la transition.

## 2. Principes directeurs

1. **Configuration centralisée :** `pytest.ini` est la référence pour les options propres à pytest.
2. **Couverture distincte :** configurer Coverage.py dans `pyproject.toml` ou, si une séparation est justifiée, dans `.coveragerc`. Ne pas dupliquer les mêmes paramètres dans plusieurs fichiers.
3. **Traçabilité :** les marqueurs d’exigences doivent reprendre les identifiants réellement définis dans les documents approuvés (`EXIGENCE.md` et `USE-CASE.md`).
4. **Progressivité :** ne pas imposer immédiatement un seuil global de couverture si l’état initial du dépôt ne le justifie pas.
5. **Périmètre ciblé :** les PR peuvent exécuter les tests du ou des modules concernés, sans remplacer les tests d’intégration nécessaires.
6. **Validation globale :** conserver une commande permettant d’exécuter toute la suite et de mesurer la couverture de l’ensemble du paquet.
7. **Pas de faux succès :** ne pas masquer les échecs des tests ciblés avec `continue-on-error: true`.
8. **Pas de modification implicite des contrats :** les tests et marqueurs ne doivent pas redéfinir les exigences fonctionnelles.

## 3. Documents et éléments à examiner

Avant toute modification, consulter :

- `pyproject.toml` et `uv.lock` ;
- `pytest.ini`, `pyproject.toml` ou `.coveragerc` existants ;
- l’arborescence actuelle des tests ;
- les workflows GitHub Actions ;
- `docs/specifications/EXIGENCE.md` ;
- `docs/specifications/USE-CASE.md` ;
- `docs/specifications/REACTORISATION.md` ;
- les décisions d’architecture applicables dans `docs/adr/` ;
- les plans de Phase 1 relatifs à `uv`, Ruff, mypy et à la CI incrémentale.

Si les documents de spécification présentent des statuts contradictoires, signaler le conflit et demander l’arbitrage du mainteneur. Ne pas décider seul quelle version fait autorité.

## 4. Périmètre

### Inclus

- inventaire de la configuration pytest et des tests ;
- configuration des chemins, options et marqueurs dans `pytest.ini` ;
- définition des conventions de nommage et de sélection des tests ;
- configuration de Coverage.py ;
- commandes locales reproductibles avec `uv` ;
- adaptation des workflows CI à la validation incrémentale ;
- vérification de la couverture ciblée et globale ;
- documentation des commandes et des règles.

### Exclus

- réécriture générale des tests fonctionnels ;
- modification des exigences métier ;
- ajout de marqueurs ou de seuils non approuvés ;
- exclusion de code de la couverture dans le seul but d’augmenter le pourcentage ;
- changement du gestionnaire d’environnement ou du verrouillage des dépendances ;
- activation immédiate d’un seuil global bloquant sans mesure de référence et approbation.

## 5. Étape 1 — Auditer l’existant

1. Recenser les répertoires et fichiers de tests.
2. Identifier les tests unitaires, d’intégration, de régression et les tests nécessitant le réseau ou des services externes.
3. Repérer les conventions de nommage (`test_*.py`, classes et fonctions de test).
4. Relever les marqueurs déjà utilisés et les éventuels marqueurs inconnus.
5. Identifier les tests associés aux cas d’utilisation UC-1 à UC-5 et aux exigences documentées.
6. Examiner les paramètres pytest et Coverage.py déjà présents.
7. Relever les commandes utilisées localement et dans les workflows CI.
8. Exécuter la suite actuelle et conserver les résultats comme état initial.

**Livrable :** inventaire de la configuration et des écarts constatés.

## 6. Étape 2 — Centraliser pytest dans `pytest.ini`

Créer ou mettre à jour `pytest.ini` à la racine du dépôt.

La configuration doit couvrir les éléments suivants, après vérification de leur pertinence dans le dépôt :

- `testpaths` : répertoires de tests réellement présents ;
- `python_files`, `python_classes` et `python_functions` : conventions de découverte ;
- `addopts` : options communes, sans options locales propres à un développeur ;
- `markers` : déclaration de tous les marqueurs utilisés ;
- règles de filtrage des avertissements, uniquement si elles sont justifiées ;
- éventuelles règles d’async ou de plugins, uniquement si le projet les utilise.

Exemple indicatif, à adapter à l’arborescence réelle :

```ini
[pytest]
testpaths = tests
python_files = test_*.py
python_classes = Test*
python_functions = test_*
addopts = -ra
markers =
    unit: tests unitaires
    integration: tests d'intégration
    slow: tests nécessitant un temps d'exécution important
    network: tests nécessitant un accès réseau
    requirement: test lié à une exigence documentée
```

Cet exemple ne constitue pas une décision sur les marqueurs définitifs. En particulier, un marqueur générique `requirement` ne suffit pas à identifier une exigence : les identifiants réels doivent être portés de manière traçable, par exemple via des marqueurs dédiés approuvés ou une convention documentée.

### 6.1 Marqueurs d’exigences

Établir une correspondance vérifiable entre les identifiants d’exigences et les tests.

Pour chaque marqueur d’exigence :

- vérifier que l’identifiant existe dans `EXIGENCE.md` ;
- préciser les tests qui le portent ;
- ne pas réutiliser un identifiant supprimé ou non approuvé ;
- éviter de créer des marqueurs pour des exigences supposées ;
- conserver la distinction entre une exigence validée, partiellement validée et non validée.

Les marqueurs doivent être déclarés dans `pytest.ini` afin d’éviter les avertissements liés aux marqueurs inconnus.

## 7. Étape 3 — Configurer Coverage.py

Choisir un seul emplacement de référence pour la configuration de Coverage.py :

- de préférence `[tool.coverage.*]` dans `pyproject.toml`, si cela correspond à l’organisation retenue pour les outils ;
- ou `.coveragerc` si une séparation explicite est nécessaire.

Ne pas maintenir deux configurations concurrentes.

La configuration doit notamment définir :

- le périmètre mesuré : le paquet `kadi/` ;
- la mesure des branches ;
- les règles d’exclusion limitées aux cas réellement non exécutables ou non pertinents ;
- les formats de rapport utiles : terminal et XML pour la CI, éventuellement HTML pour l’analyse locale ;
- le comportement des rapports lorsqu’il manque des données.

Exemple indicatif pour `pyproject.toml` :

```toml
[tool.coverage.run]
branch = true
source = ["kadi"]

[tool.coverage.report]
show_missing = true
skip_covered = false
```

Les options exactes doivent être vérifiées avec la version de Coverage.py verrouillée dans `uv.lock`.

### 7.1 Seuil de couverture

1. Mesurer d’abord la couverture actuelle.
2. Examiner les modules non couverts et les raisons de cette absence.
3. Définir une référence initiale documentée.
4. Proposer un seuil uniquement après cette mesure.
5. Faire approuver le seuil par le mainteneur avant de le rendre bloquant.

Ne pas confondre couverture des lignes et couverture des branches. Un pourcentage élevé ne prouve pas, à lui seul, la qualité ou la pertinence des tests.

## 8. Étape 4 — Définir les commandes d’exécution

Les commandes doivent utiliser l’environnement et le verrouillage définis dans les tâches précédentes.

Exemples à adapter aux dépendances et scripts réellement déclarés :

```bash
# Tous les tests
uv run --locked python -m pytest

# Tests unitaires
uv run --locked python -m pytest -m unit

# Tests d'intégration
uv run --locked python -m pytest -m integration

# Tests liés à une exigence (après définition de la convention)
uv run --locked python -m pytest -m "<marqueur_approuve>"

# Couverture globale
uv run --locked python -m pytest \
  --cov=kadi \
  --cov-branch \
  --cov-report=term-missing \
  --cov-report=xml
```

Les marqueurs `unit` et `integration` ne doivent être utilisés que si les tests correspondants sont effectivement identifiés et marqués.

Documenter les commandes réellement retenues dans le README ou dans la documentation de développement, sans multiplier les commandes équivalentes.

## 9. Étape 5 — Adapter la CI à la stratégie incrémentale

La CI doit distinguer la validation ciblée du module et la validation globale du paquet.

### 9.1 PR portant sur un module

Pour une PR qui modifie `kadi/market/`, par exemple :

- exécuter les tests du module `market` ;
- exécuter les tests d’intégration directement nécessaires ;
- exécuter les tests transversaux affectés par les changements ;
- produire un rapport de couverture ciblé si son interprétation est fiable ;
- faire échouer le job en cas d’échec d’un test obligatoire.

La détection des modules doit être automatisée et fondée sur les fichiers modifiés. Ne pas coder en dur un seul module dans le workflow.

### 9.2 Modifications transversales

Pour une PR touchant notamment :

- les fixtures communes ;
- les utilitaires partagés ;
- la configuration pytest ou Coverage.py ;
- les dépendances ;
- les mécanismes de chargement ou d’initialisation ;
- les contrats d’interface communs ;

déterminer les modules et tests impactés. Si l’impact ne peut pas être déterminé de manière fiable, exécuter la suite globale.

### 9.3 Contrôle global pendant la transition

Tant que tous les modules ne sont pas encore conformes :

- conserver un job de tests globaux et de couverture globale ;
- le rendre informatif si des tests hérités échouent pour des raisons déjà recensées et acceptées ;
- publier les résultats et conserver leur historique ;
- ne pas masquer les échecs du périmètre ciblé par la PR.

Le caractère informatif du contrôle global ne doit pas être confondu avec une absence de suivi des échecs.

### 9.4 Passage au contrôle global bloquant

Lorsque tous les modules et tests concernés ont été migrés et validés :

- rendre la suite globale obligatoire ;
- rendre le rapport de couverture global obligatoire selon le seuil approuvé ;
- supprimer progressivement les exceptions temporaires ;
- mettre à jour les protections de branche pour exiger le job agrégateur stable.

Les noms des jobs requis dans les protections de branche doivent rester stables, même si les jobs internes évoluent.

## 10. Étape 6 — Vérifier la cohérence et la reproductibilité

Dans un environnement propre :

1. synchroniser les dépendances avec `uv sync --locked` ;
2. vérifier que pytest découvre les tests attendus ;
3. vérifier que tous les marqueurs sont reconnus ;
4. exécuter les tests unitaires ;
5. exécuter les tests d’intégration selon leurs prérequis ;
6. exécuter la suite complète ;
7. produire les rapports de couverture ;
8. vérifier que la couverture porte bien sur `kadi/` ;
9. vérifier que les fichiers de rapport ne sont pas ajoutés au dépôt par erreur ;
10. comparer les résultats locaux à ceux de la CI.

Vérifier également que les commandes fonctionnent avec les versions Python officiellement prises en charge par le projet, dans la mesure où les dépendances de test les supportent.

## 11. Étape 7 — Documenter les conventions

Documenter :

- l’emplacement de la configuration pytest ;
- l’emplacement de la configuration Coverage.py ;
- les répertoires de tests ;
- la signification de chaque marqueur ;
- la convention de traçabilité des exigences ;
- les commandes de test ciblé et global ;
- les commandes de génération des rapports ;
- les règles CI pendant la transition ;
- les conditions de passage à une validation globale bloquante.

Toute nouvelle convention doit être cohérente avec les spécifications et décisions approuvées.

## 12. Critères d’acceptation

La tâche est terminée lorsque :

- [x] La configuration commune pytest est centralisée à la racine (`[tool.pytest.ini_options]` dans `pyproject.toml`, Option 2 validée par le mainteneur afin d'éviter toute duplication avec `01-pyproject.md`).
- [x] Les chemins de tests correspondent à l’arborescence réelle (`testpaths = ["tests"]`).
- [x] Les conventions de découverte sont vérifiées (`test_*.py`, `Test*`, `test_*`).
- [x] Tous les marqueurs utilisés sont déclarés (`--strict-markers` activé).
- [x] Les marqueurs d’exigences correspondent à des identifiants documentés et approuvés (`requirement(id)` pour `FR-*`/`CC-*` et `use_case(id)` pour `UC-1` à `UC-10`).
- [x] Les tests peuvent être sélectionnés par catégorie et par exigence lorsque cette convention est adoptée (`unit`, `property`, `integration`, `system`, `security`, `performance`, `slow`, `network`).
- [x] Coverage.py mesure le paquet `kadi/` (`[tool.coverage.run]` dans `pyproject.toml`).
- [x] La couverture des branches est activée (`branch = true`).
- [x] Les exclusions de couverture sont justifiées et documentées (`pragma: no cover`, `if TYPE_CHECKING:`, `if __name__ == .__main__.:`).
- [x] La référence initiale de couverture est enregistrée (`docs/audit/quality/coverage-baseline-v1.2.2.md` : 77 % lignes + branches, `562 passed, 4 deselected`).
- [x] Aucun seuil global arbitraire n’est rendu bloquant (seuil existant `--cov-fail-under=70` conservé dans `tests.yml`).
- [x] Les commandes locales utilisent `uv` et le verrouillage attendu (`uv run --locked python -m pytest`).
- [x] La CI exécute les tests ciblés sur le périmètre concerné par la PR (`tests-targeted` dans `.github/workflows/quality.yml`).
- [x] Les changements transversaux déclenchent une validation suffisamment large (`scripts/ci_detect_quality_scope.py`).
- [x] Les échecs du périmètre ciblé restent bloquants (`quality-gate`).
- [x] Le contrôle global est publié et suivi pendant la transition (`tests.yml` + artefact `coverage-xml-py312`).
- [x] Les résultats sont reproductibles dans un environnement propre (`uv sync --locked`).
- [x] La documentation de développement est mise à jour (`CONTRIBUTING.md`, `.gitignore`).

## 13. Gestion des écarts

Tout écart doit être consigné avec :

- le fichier ou module concerné ;
- le comportement observé ;
- la règle ou exigence concernée ;
- l’impact sur les tests et la couverture ;
- la correction proposée ;
- le caractère temporaire ou définitif de l’écart ;
- l’approbation du mainteneur lorsque la décision modifie une règle du projet.

Ne pas ajouter une exclusion, un marqueur, un seuil ou une exception CI uniquement pour faire passer le workflow.

## 14. Livrables attendus

- `pytest.ini` configuré ;
- configuration Coverage.py dans l’emplacement retenu ;
- éventuelles adaptations des workflows CI ;
- documentation des marqueurs et des commandes ;
- rapport de couverture de référence ;
- inventaire des écarts et exceptions temporaires ;
- compte rendu de validation.

## 15. Rapport de clôture

Le rapport de clôture doit indiquer :

1. les fichiers créés ou modifiés ;
2. les paramètres pytest retenus et leur justification ;
3. les marqueurs ajoutés, supprimés ou conservés ;
4. la convention de traçabilité des exigences ;
5. l’emplacement et les paramètres de Coverage.py ;
6. les résultats des tests ciblés et globaux ;
7. la couverture des lignes et des branches observée ;
8. les jobs CI exécutés et leur état réel ;
9. les écarts restant ouverts ;
10. les décisions nécessitant l’arbitrage du mainteneur.

Ne déclarer la tâche terminée que lorsque les critères d’acceptation sont vérifiés et que les éventuels écarts bloquants ont été résolus ou explicitement acceptés.

---

## 16. Règle de cohérence avec les autres tâches de Phase 1

Cette tâche complète les configurations de `pyproject.toml`, `uv.lock`, Ruff, mypy et la CI incrémentale.

- `pyproject.toml` reste la référence des métadonnées, dépendances et configurations d’outils qui y sont centralisées.
- `uv.lock` conserve le verrouillage des dépendances.
- `pytest.ini` centralise les options propres à pytest.
- Coverage.py possède une seule configuration de référence.
- La CI applique les contrôles ciblés aux modules concernés et conserve une validation globale pendant la transition.
- Aucun outil ni workflow ne doit introduire une deuxième définition contradictoire des mêmes règles.

---

## 17. Compte rendu d'exécution (Phase 1, 2026-12-14)

1. **Fichiers créés ou modifiés** : `pyproject.toml`, `.gitignore`, `docs/audit/quality/coverage-baseline-v1.2.2.md`, `CONTRIBUTING.md`, `docs/process/phase-1/06-pytest-coverage.md`.
2. **Paramètres pytest retenus (Option 2 validée)** : centralisés dans `[tool.pytest.ini_options]` de `pyproject.toml` (sans `pytest.ini` séparé pour préserver une source de vérité unique avec `01-pyproject.md`), avec `pythonpath = ["."]`, `testpaths = ["tests"]`, `python_files = ["test_*.py"]`, `python_classes = ["Test*"]`, `python_functions = ["test_*"]`, `timeout = 30`, `addopts = '-ra --strict-markers -m "not integration"'`.
3. **Marqueurs déclarés** : `unit`, `property`, `integration`, `system`, `security`, `performance`, `slow`, `network`, `requirement(id)` et `use_case(id)`.
4. **Traçabilité** : `@pytest.mark.requirement("FR-...")` / `@pytest.mark.requirement("CC-...")` et `@pytest.mark.use_case("UC-...")`.
5. **Coverage.py** : `[tool.coverage.run]` (`source = ["kadi"]`, `branch = true`) et `[tool.coverage.report]` (`show_missing = true`, `skip_covered = false`, exclusions minimales) dans `pyproject.toml` ; rapports ignorés dans `.gitignore` (`.coverage`, `.coverage.*`, `coverage.xml`, `htmlcov/`, `.pytest_cache/`).
6. **Résultats mesurés** : `562 passed, 4 deselected`, couverture globale (lignes + branches) de **77 %** (`4736` instructions / `983` manquantes, `1324` branches / `284` partielles), archivée dans `docs/audit/quality/coverage-baseline-v1.2.2.md`.
7. **CI** : `tests-targeted` bloquant dans `.github/workflows/quality.yml` + suite globale multi-versions (`3.12`, `3.13`, `3.14`) et artefact `coverage-xml-py312` dans `.github/workflows/tests.yml`.
8. **Écarts ouverts** : aucun ; la tâche 6 est clôturée.
