# Guide de contribution à KadiPy

Merci de l'intérêt que vous portez à KadiPy ! Ce guide explique comment
contribuer au projet de façon structurée et cohérente avec les standards
adoptés.

---

## Table des matières

1. [Code de conduite](#code-de-conduite)
2. [Environnement de développement](#environnement-de-développement)
3. [Workflow de contribution](#workflow-de-contribution)
4. [Standards de code](#standards-de-code)
5. [Tests](#tests)
6. [Documentation](#documentation)
7. [Signaler un bug](#signaler-un-bug)
8. [Proposer une fonctionnalité](#proposer-une-fonctionnalité)

---

## Code de conduite

Ce projet est publié sous un esprit de collaboration ouverte et
respectueuse. Toute communication, qu'elle soit dans les issues, les Pull
Requests ou les discussions, doit rester professionnelle et bienveillante.
Les contributions offensantes ou discriminatoires ne seront pas tolérées.

---

## Environnement de développement

### Prérequis

- Python 3.12 ou supérieur
- `uv` (version de référence : `0.11.16`, vérifiable via `uv --version`)
- Git
- Un compte GitHub

### Mise en place avec `uv` (recommandé)

L'environnement virtuel officiel du dépôt est `.kadi_venv` (configuré via `UV_PROJECT_ENVIRONMENT=.kadi_venv`).

1. Clonez le dépôt :

   ```bash
   git clone https://github.com/delsDin/kadipy.git
   cd kadipy
   ```

2. Synchronisez l'environnement verrouillé à partir de `uv.lock` :

   ```bash
   export UV_PROJECT_ENVIRONMENT=.kadi_venv
   uv sync --locked --group dev --extra geo
   ```

   Sous PowerShell :

   ```powershell
   $env:UV_PROJECT_ENVIRONMENT = ".kadi_venv"
   uv sync --locked --group dev --extra geo
   ```

3. Exécutez les commandes standardisées dans l'environnement géré par `uv` :

   ```bash
   uv run --locked --no-sync ruff check kadi/
   uv run --locked --no-sync ruff format --check kadi/
   uv run --locked --no-sync mypy --strict kadi/
   uv run --locked --no-sync python -m pytest
   uv run --locked --no-sync python -m build
   uv lock --check
   uv tree
   ```

### Contrôles qualité : Ruff, `mypy` progressif et CI incrémentale

- **Ruff** (`ruff>=0.17`) assure à la fois le linting (`E`, `F`, `W`, `I`, `B`, `UP`, `D` au style Google) et le formatage (`line-length = 88`, guillemets doubles, LF). Utiliser `uv run --locked ruff check <chemin> --fix` et `uv run --locked ruff format <chemin>` en local en relisant toujours le diff avant commit.
- **mypy** (`mypy>=2.4`) fonctionne en mode progressif par module dans `pyproject.toml` (`[[tool.mypy.overrides]]`). Exécuter `uv run --locked mypy <chemin_module>` sans drapeau global `--strict` afin que la strictness par module s'applique sans masquer les erreurs du module travaillé.
- **CI incrémentale (`.github/workflows/quality.yml`) :**
  - `detect-scope` identifie les modules modifiés via `scripts/ci_detect_quality_scope.py` et `docs/audit/quality/module-migration-registry.json` (y compris renommages, suppressions, fichiers transversaux et fichiers de configuration).
  - `ruff-targeted`, `mypy-targeted` (sur les modules `in_progress`, `quality_validated` ou `integrated`) et `tests-targeted` sont **bloquants** (sans `continue-on-error`).
  - `quality-gate` agrège l'ensemble des jobs requis en un statut stable unique destiné à la protection de branche de `refactor/v2.0.0`.
  - `quality-global-advisory` reste informatif pendant la transition afin de mesurer la dette restante sur tout `kadi/`.
- **Politique d'exception :** aucune désactivation globale ni recours artificiel à `Any`. Toute exception inévitable doit être ciblée (`# type: ignore[code]` ou `# noqa: CODE`) avec justification en commentaire. Les overrides `ignore_missing_imports` dans `pyproject.toml` sont strictement limités aux bibliothèques tierces sans stubs (`chardet`, `netCDF4`, `pandas`, `rasterio`, `rioxarray`, `scipy`, `shapely`, `sklearn`). Les overrides transitoires `ignore_errors = true` ne concernent que les modules encore au statut `not_started` et sont retirés module par module dès leur entrée en migration.
- **import-linter** (`import-linter>=2.0`, verrouillé en `2.17`) vérifie les contrats de dépendance interne définis dans `[tool.importlinter]` de `pyproject.toml` (absence de cycles entre sous-packages de premier niveau, indépendance `kadi.weather` / `kadi.market`, interdiction d'import domaine depuis `kadi.io`). Exécuter `uv run --locked lint-imports` localement ; ce contrôle est **bloquant** sur chaque PR dans `.github/workflows/quality.yml` via `quality-gate`.
- **pre-commit** (`pre-commit>=4.0`, verrouillé en `4.7.0`, configuré dans `.pre-commit-config.yaml`) exécute automatiquement avant chaque commit :
  - `gitleaks` (`v8.30.1`, `--config=.gitleaks.toml --redact=100`) pour bloquer tout secret codé en dur ;
  - `pre-commit-hooks` (`v6.0.0`) : `trailing-whitespace`, `end-of-file-fixer`, `check-merge-conflict`, `check-yaml`, `check-toml`, `check-json`, `check-added-large-files` (`--maxkb=1024`, exclusions ciblées sur `tests/reference/(datasets|outputs)/`) ;
  - `ruff-check` et `ruff-format-check` (hooks locaux utilisant la version verrouillée et la configuration centrale de `pyproject.toml`) ;
  - `mypy-targeted` (hook local appelant `scripts/ci_detect_quality_scope.py --run-mypy-files` pour ne vérifier en mode strict que les modules migrés ou en migration).
  - **Installation des hooks :** `uv run --locked pre-commit install && uv run --locked pre-commit install --hook-type commit-msg`
  - **Exécution manuelle :** `uv run --locked pre-commit run --files <fichiers>` ou `uv run --locked pre-commit run <hook-id> --all-files`.
  - **Si un hook modifie un fichier :** examiner `git diff`, relancer `git add` puis recommiter.
  - **En cas de détection Gitleaks :** ne jamais ignorer ni pousser le secret ; s'il est réel, le révoquer immédiatement et le retirer du code ; s'il s'agit d'un faux positif vérifié, proposer une allowlist ciblée dans `.gitleaks.toml` soumise à approbation du mainteneur.
  - Les hooks locaux complètent la CI sans la remplacer : tous les contrôles critiques restent exécutés indépendamment dans `.github/workflows/quality.yml` et `.github/workflows/secrets-scan.yml`.
- **Avant toute Pull Request :** exécuter `uv lock --check`, `uv run --locked lint-imports`, `uv run --locked ruff check <chemin>`, `uv run --locked ruff format --check <chemin>`, `uv run --locked mypy <chemin>` et `uv run --locked python -m pytest <tests_concernés>`.

### Procédure de mise à jour de `uv.lock`

Ne jamais éditer `uv.lock` manuellement. Toute mise à jour de dépendance doit être intentionnelle et soumise en Pull Request :

1. Identifier la dépendance, le motif, la licence et la compatibilité Python `>=3.12`.
2. Mettre à jour `pyproject.toml` si nécessaire (après approbation selon le processus de changement).
3. Regénérer le verrou avec `uv lock` (ou cibler un paquet : `uv lock --upgrade-package <nom>`).
4. Inspecter le diff de `uv.lock` et l'arbre (`uv tree`).
5. Exécuter `uv sync --locked --group dev --extra geo` puis `uv run --locked --no-sync python -m pytest` et `uv run --locked --no-sync python -m build`.

### Alternative développeurs Conda (`environment.yml`)

Pour les développeurs utilisant Conda (outil secondaire ; `uv` + `uv.lock` restent la référence officielle du projet et de la CI), le fichier `environment.yml` à la racine crée un environnement de développement `kadipy-dev` sous Python `3.12` (canal `conda-forge`) en installant KadiPy en mode éditable depuis `pyproject.toml` (`-e ".[dev]"`).

- **Public visé :** développeurs et contributeurs utilisant Conda (ce fichier ne sert pas à installer KadiPy depuis un canal `conda-forge` pour un utilisateur final, qui utilise `pip install kadipy`).
- **Création et activation :**

  ```bash
  conda env create -f environment.yml
  conda activate kadipy-dev
  python --version
  python -c "import kadi; print(kadi.__file__)"
  ```

- **Exécution des tests et build dans Conda :**

  ```bash
  python -m pytest
  python -m build
  ```

- **Mise à jour après changement de `pyproject.toml` :**

  ```bash
  conda env update -f environment.yml --prune
  ```

- **Suppression de l'environnement :**

  ```bash
  conda deactivate
  conda env remove -n kadipy-dev
  ```

- **Différences et limites connues par rapport à `uv` :**
  - `uv.lock` est propre au flux `uv` et ne verrouille pas les résolutions Conda/pip.
  - Des écarts mineurs de versions résolues peuvent apparaître selon la version de Python (ex. `rioxarray==0.23.0` sous Conda Python 3.12.16 contre `0.25.2` sous `uv` Python 3.14.4, tous deux compatibles avec `>=0.14`).
  - Seule la plateforme `linux-64` a été vérifiée localement ; la matrice CI vérifie Python `3.12`, `3.13` et `3.14`.

---

## Workflow de contribution

Toute modification du code passe par une Pull Request. Voici les étapes
à suivre :

1. Créez une branche dédiée à votre modification (ne travaillez jamais
   directement sur `main` ni sans PR sur `refactor/v2.0.0`).

   **Branches permanentes et réservées :**
   - `main` : production / releases stables (protégée) ;
   - `refactor/v2.0.0` : branche d'intégration de la refactorisation v2.0.0 ;
   - `gh-pages` : site MkDocs géré automatiquement par `docs.yml` ;
   - `data/*` : branches automatisées (ex. `data/fuel-prices-update`).

   **Convention des branches de travail :**
   `<type>/<short-kebab-description>` ou `<type>/<issue-id>-<short-kebab-description>`
   (minuscules ASCII uniquement, sans espaces ni accents, 60 caractères maximum recommandés).
   Types autorisés : `feat`, `fix`, `refactor`, `docs`, `test`, `ci`, `build`, `chore`, `security`.

   ```bash
   git checkout -b feat/io-csv-reader
   ```

   Exemples : `feat/io-csv-reader`, `fix/201-osrm-timeout`, `refactor/io-decoupling`,
   `docs/migration-guide`, `ci/incremental-quality`, `security/remove-sec-001`.

2. Faites vos modifications, en commitant régulièrement avec des messages
   clairs (voir la section suivante).

3. Poussez votre branche vers votre fork :

   ```bash
   git push origin type/description-courte
   ```

4. Ouvrez une Pull Request vers la branche cible (`refactor/v2.0.0` ou `main`)
   en remplissant le modèle structuré `.github/pull_request_template.md`
   (objectif, modules impactés, traçabilité `FR-*`/`UC-*`/`ADR-*`,
   vérifications exécutées et checklist sécurité/gouvernance).
   Les relecteurs requis sont assignés automatiquement via `.github/CODEOWNERS`.
5. Pour toute modification significative d'architecture, d'API publique,
   d'exigence, de formule scientifique, de dépendance ou de sécurité,
   préparez préalablement une demande de changement depuis
   `docs/changes/change-request-template.md` (et un ADR depuis
   `docs/adr/ADR-template.md` si la décision est architecturale).

### Format des messages de commit

Nous utilisons la convention [Conventional Commits](https://www.conventionalcommits.org/)
en **anglais** (conformément à `ADR-0006`), vérifiée localement par le hook
`validate-commit-msg` (`scripts/validate_commit_msg.py`, stage `commit-msg`).
Chaque message doit respecter ce format :

```text
<type>(<scope>): <concise imperative description in English>

Optional body explaining why the change was made.

Optional footer: Closes #123, Refs FR-IO-01, BREAKING CHANGE: ...
```

Les types acceptés sont :

| Type       | Usage                                                        |
|------------|--------------------------------------------------------------|
| `feat`     | Nouvelle fonctionnalité                                      |
| `fix`      | Correction d'un bug                                          |
| `refactor` | Reformulation du code sans changement fonctionnel externe    |
| `docs`     | Modification de la documentation, ADR ou spécifications      |
| `test`     | Ajout ou correction de tests et oracles                      |
| `build`    | Packaging, `pyproject.toml`, `uv.lock`, dépendances, Conda   |
| `ci`       | Workflows GitHub Actions, pre-commit, scripts CI             |
| `perf`     | Amélioration mesurable des performances                      |
| `security` | Correction ou durcissement de sécurité                       |
| `chore`    | Maintenance générale sans impact runtime                     |

**Scopes officiels recommandés :**
- Modules : `core`, `io`, `processing`, `kidas`, `weather`, `market`, `sources`, `utils`
- Transverse / gouvernance : `adr`, `specs`, `ci`, `deps`, `docs`, `tests`, `security`, `governance`, `data`

**Règles de forme :**
- mode impératif en anglais, sans point final, 72 caractères recommandés (100 maximum) ;
- **ne pas mentionner de numéros de tâches, d'étapes, de plans ou de phases** dans le titre du commit (ex. pas de `phase-1`, `task 12`, `step 5`, `P0.4`) : décrire le changement technique avec un scope métier ou technique ; réserver les références d'issues (`Closes #123`, `Refs #123`), d'exigences (`FR-*`) ou d'ADR (`ADR-NNNN`) au corps ou au pied du commit ;
- rupture d'API : utiliser `!` (ex. `refactor(io)!: ...`) et/ou un pied `BREAKING CHANGE: ...` ;
- les messages générés par Git (`Merge ...`, `Revert ...`, `fixup!`, `squash!`) sont automatiquement autorisés ;
- aucun secret ni identifiant réel dans un message de commit.

---

## Standards de code

### PEP 8

Tout le code doit respecter les règles de style PEP 8. Formatez votre
code avec `black` ou `ruff` avant de soumettre une Pull Request :

```bash
black kadi/ tests/
```

### Commentaires

Chaque instruction non triviale doit être commentée avec une explication
claire, en français, de son rôle. Évitez les commentaires redondants
qui se contentent de répéter ce que le code fait.

### Docstrings

Chaque fonction publique et chaque classe doivent avoir une docstring en
français respectant le format Google Style :

```python
def calculer_distance(origine: str, destination: str) -> float:
    """Calcule la distance routière entre deux marchés béninois.

    Utilise l'API OSRM (Project-OSRM) pour obtenir la distance
    réelle par la route. Lève une erreur réseau si l'API est
    inaccessible.

    Args:
        origine (str): Nom du marché d'origine (ex: "Parakou").
        destination (str): Nom du marché de destination (ex: "Cotonou").

    Returns:
        float: Distance en kilomètres.

    Raises:
        requests.Timeout: Si l'API OSRM ne répond pas.
        ValueError: Si l'un des noms de marché est inconnu.

    Exemple:
        >>> calculer_distance("Parakou", "Cotonou")
        408.5
    """
```

---

## Tests

Tout nouveau code doit être accompagné de tests automatisés avec `pytest`.
La configuration `pytest` (`[tool.pytest.ini_options]`, incluant `--strict-markers`)
et la configuration `coverage.py` (`[tool.coverage.run]` avec `branch = true`,
`[tool.coverage.report]`) sont centralisées dans `pyproject.toml` (aucun
`pytest.ini` séparé afin de conserver une source de vérité unique).

- Les appels réseau doivent être simulés à la frontière de transport (`responses`
  ou `requests-mock`) pour garantir l'exécution hors ligne.
- **Marqueurs déclarés :** `unit`, `property`, `integration`, `system`,
  `security`, `performance`, `slow`, `network`, `requirement(id)` (identifiant
  `FR-*` ou `CC-*` d'`EXIGENCE.md`) et `use_case(id)` (`UC-1` à `UC-10` de
  `USE-CASE.md`).

Pour lancer les tests avec `uv` :

```bash
# Suite complète (hors tests d'intégration réseau, exclus par défaut)
uv run --locked python -m pytest

# Un module ou fichier spécifique
uv run --locked python -m pytest tests/test_market/ -v

# Tests d'intégration réseau uniquement
uv run --locked python -m pytest tests/integrations/ -m integration --timeout=60

# Mesure de couverture (lignes et branches)
uv run --locked python -m pytest --cov=kadi --cov-branch --cov-report=term-missing --cov-report=xml
```

---

## Documentation

La documentation est générée automatiquement à partir des docstrings
via `mkdocstrings`. Pour prévisualiser la documentation en local pendant
que vous travaillez :

```bash
mkdocs serve
```

Rendez-vous ensuite sur `http://127.0.0.1:8000/kadipy/`.

Si vous ajoutez un nouveau module ou une nouvelle méthode publique
importante, pensez à mettre à jour le fichier de documentation
correspondant dans `docs/`.

---

## Signaler un bug

Avant de créer une issue, vérifiez qu'un rapport similaire n'existe pas
déjà dans la liste des
[issues ouvertes](https://github.com/delsDin/kadipy/issues).

Les issues vides sont désactivées (`blank_issues_enabled: false`) : utilisez
le formulaire structuré **Bug Report** (`.github/ISSUE_TEMPLATE/bug_report.yml`)
et renseignez :

- La version de KadiPy concernée (`import kadi; print(kadi.__version__)`).
- La version de Python, le système d'exploitation et la méthode d'installation (`uv`, `pip`, `conda`).
- Le module concerné et, si connue, l'exigence (`FR-*`/`CC-*`) ou le cas d'utilisation (`UC-*`).
- Un exemple minimal reproductible et le message d'erreur complet (traceback).
- **Sécurité :** ne jamais inclure de clé API réelle, jeton, mot de passe ou donnée sensible.

---

## Proposer une fonctionnalité

Nous accueillons volontiers les propositions de nouvelles fonctionnalités,
en particulier celles orientées vers les besoins du terrain agricole au
Bénin et en Afrique de l'Ouest.

Utilisez le formulaire structuré **Feature Request**
(`.github/ISSUE_TEMPLATE/feature_request.yml`) en expliquant :

- Le problème concret ou le besoin à résoudre.
- La capacité proposée, le cas d'usage et les utilisateurs concernés.
- La justification, les alternatives considérées et les impacts éventuels sur l'API.

Une discussion préalable en issue est recommandée avant de commencer à
coder une fonctionnalité majeure, afin d'aligner la direction technique.
La soumission d'une proposition ouvre la discussion et ne vaut pas acceptation automatique.

---

Merci pour votre contribution. Chaque amélioration compte pour rendre
KadiPy plus utile aux agriculteurs et aux acteurs du secteur agricole
béninois.
