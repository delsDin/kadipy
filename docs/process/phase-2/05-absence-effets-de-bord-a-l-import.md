# Étape 5 — Garantir l’absence d’effets de bord à l’import

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 |
| Phase | Phase 2 — Socle technique |
| Branche cible | `refactor/v2.0.0` |
| Exigence principale | `CC-07` |
| Statut | Accompli (2026-12-20, PR vers `refactor/v2.0.0`) |
| Date | 2026-12-20 |

## 1. Objectif

Garantir que l’import de `kadi` et des cinq modules du socle technique ne déclenche aucune opération externe ou persistante et ne modifie pas la configuration globale de l’application hôte.

Les imports concernés sont :

- `kadi` ;
- `kadi.errors` ;
- `kadi.config` ;
- `kadi.cache` ;
- `kadi._http` ;
- `kadi._types`.

L’initialisation des ressources doit rester explicite et différée jusqu’à l’appel d’une fonction ou d’une méthode prévue à cet effet.

## 2. Principes à respecter

1. **Aucune E/S à l’import :** aucun fichier ne doit être lu ou écrit par la logique d’initialisation de KadiPy ; aucun répertoire ne doit être créé.
2. **Aucun accès à la configuration de l’environnement :** `os.environ` ne doit être consulté qu’au moment de l’appel explicite à `kadi.config.load()` lorsque l’argument `env` n’est pas fourni.
3. **Aucun accès réseau :** aucun socket ni client HTTP ne doit établir de connexion à l’import.
4. **Aucune initialisation SQLite :** aucune connexion ni création de base ne doit avoir lieu avant une opération explicite sur le cache.
5. **Aucune configuration implicite du processus hôte :** l’import ne doit pas modifier le niveau, les handlers ou les autres paramètres des loggers de l’application.
6. **Chargement paresseux :** l’import de `kadi` ne doit pas charger prématurément les modules métier, les modules legacy ou les dépendances optionnelles.
7. **Initialisation explicite :** les opérations nécessaires sont déclenchées par des appels explicites, par exemple `load()`, une opération de `CacheStore` ou une requête via `HttpClient`.

Les opérations internes normales du mécanisme d’import Python (chargement du code des modules) ne sont pas assimilées à une lecture de données métier par KadiPy. Les tests doivent cibler les accès réalisés par le code d’initialisation du paquet, sans bloquer le chargeur de modules lui-même.

## 3. Documents et éléments de référence

- `docs/specifications/EXIGENCE.md` — exigence `CC-07` et critères associés.
- `docs/specifications/CORE-CONTRACTS.md` — section 2, invariant 4, et contrats de `kadi.config`, `kadi.cache` et `kadi._http`.
- `docs/specifications/DEMARCHE-REFACTORISATION.md` — section 4.5 et Phase 2, étape 5.
- `kadi/__init__.py` — initialisation du paquet racine et résolution paresseuse des exports.
- `kadi/config.py` — chargement explicite de la configuration.
- `kadi/cache.py` — initialisation différée de SQLite.
- `kadi/_http.py` — création et utilisation explicites du client HTTP.
- `tests/security/test_core_security.py` — tests de sécurité existants liés à `CC-07`.

Les contrats déjà approuvés dans `CORE-CONTRACTS.md` restent la référence. Toute modification de ces contrats doit suivre la procédure de demande de changement prévue par le projet.

## 4. Périmètre

### Inclus

- Le paquet racine `kadi` et sa configuration du logger.
- Les cinq modules du socle technique.
- Les mécanismes de chargement paresseux des exports publics.
- Les tests de sécurité qui démontrent l’absence d’E/S, d’accès réseau, de lecture de l’environnement et de modification indue de l’état global.

### Exclu

- La réécriture des composants `kadi.io` et `kadi.processing`, qui relève de la Phase 3.
- La migration ou la modification de `kadi.kidas`.
- La modification des exemples et notebooks, qui seront supprimés puis réimplémentés dans la phase finale prévue à cet effet.
- La création d’un nouveau mécanisme global de configuration ou de journalisation.
- Toute modification de fichiers identifiés comme devant être supprimés ou remplacés avant leur suppression ou leur remplacement.

## 5. Travaux à réaliser

### 5.1 Supprimer la configuration automatique du logger à l’import

Dans `kadi/__init__.py` :

- supprimer la modification du niveau du logger `kadi` exécutée au chargement du paquet ;
- supprimer l’ajout automatique d’un `StreamHandler` et de son formatter ;
- conserver `set_verbosity()` comme opération explicite de configuration du niveau de journalisation, si cette API reste conforme au contrat public ;
- s’assurer que les modules peuvent obtenir leur logger sans imposer de configuration à l’application hôte.

La bibliothèque ne doit pas décider à la place de l’application où, à quel niveau et sous quel format les messages sont journalisés. L’utilisation éventuelle d’un `NullHandler` devra être évaluée explicitement au regard du contrat d’absence de modification de l’état global ; elle ne doit pas être ajoutée automatiquement sans décision.

### 5.2 Renforcer les tests d’import

Compléter `tests/security/test_core_security.py` sans remplacer les tests existants qui restent pertinents.

Les tests doivent notamment vérifier, dans des sous-processus isolés :

- que l’import de `kadi` et des cinq modules techniques ne crée aucun fichier ni répertoire dans un répertoire utilisateur temporaire ;
- que l’import ne lit pas les variables d’environnement ;
- qu’aucune connexion réseau n’est tentée ;
- qu’aucune connexion SQLite n’est ouverte ;
- que l’import ne change pas le niveau, les handlers ou la propagation du logger `kadi` déjà configuré par l’application hôte ;
- que l’import de `kadi` ne charge pas prématurément `kadi._legacy`, `kadi.weather`, `kadi.market`, `kadi.io` ou `kadi.kidas` ;
- que les imports ne déclenchent pas le chargement d’une dépendance optionnelle uniquement nécessaire à une fonctionnalité non utilisée.

Les interceptions doivent être installées après le préchargement des modules de la bibliothèque standard et des dépendances nécessaires au scénario, afin de ne pas confondre leur propre initialisation avec les effets de bord de KadiPy. Les tests doivent surveiller les opérations pertinentes sans neutraliser le mécanisme d’import Python.

### 5.3 Vérifier le caractère explicite des opérations

Vérifier que les opérations sont déclenchées uniquement à l’appel prévu :

- `kadi.config.load()` peut lire l’environnement et le fichier TOML explicitement demandé, mais ne crée pas le répertoire de cache ;
- `CacheStore(...)` ne crée ni répertoire ni base SQLite ; la première opération effective du cache initialise les ressources nécessaires ;
- la construction d’un `HttpClient` ne réalise aucune requête ; une requête n’est envoyée qu’à l’appel de `get()` ou `post()`.

Ces vérifications ne doivent pas conduire à modifier le comportement fonctionnel déjà couvert par les contrats approuvés.

## 6. Critères d’acceptation

L’étape est considérée comme terminée lorsque tous les critères suivants sont satisfaits :

- [x] `import kadi` ne lit ni n’écrit de données, ne crée aucun répertoire et ne tente aucune connexion réseau ou SQLite.
- [x] L’import de chacun des cinq modules techniques respecte les mêmes garanties.
- [x] Aucun accès à `os.environ` n’a lieu à l’import.
- [x] L’import ne modifie pas la configuration d’un logger préexistant de l’application hôte.
- [x] Aucun module métier ou legacy visé par les tests n’est chargé prématurément.
- [x] Les dépendances optionnelles ne sont pas importées tant que la fonctionnalité correspondante n’est pas sollicitée.
- [x] Les tests de sécurité liés à `CC-07` passent dans un sous-processus propre.
- [x] Les tests unitaires concernés passent et les contrôles de style ne signalent aucune régression.
- [x] Le comportement explicite de `load()`, `CacheStore` et `HttpClient` reste conforme aux contrats approuvés.

## 7. Commandes de vérification

Depuis la racine du dépôt, avec l’environnement de développement `.kadi_venv` :

```bash
.kadi_venv/bin/python -m pytest tests/security/test_core_security.py -q
```

Contrôles de style sur les fichiers concernés :

```bash
uv run --locked ruff check kadi/__init__.py tests/security/test_core_security.py
uv run --locked ruff format --check kadi/__init__.py tests/security/test_core_security.py
```

Après validation des tests ciblés, exécuter la suite complète :

```bash
.kadi_venv/bin/python -m pytest -q
```

Les résultats des commandes doivent être consignés dans le rapport de clôture. Ne pas annoncer la réussite d’un contrôle qui n’a pas été exécuté.

## 8. Gestion des écarts

Si un test révèle un effet de bord :

1. identifier précisément le module et l’opération exécutée à l’import ;
2. déterminer si l’effet est nécessaire à l’import ou s’il peut être différé ;
3. privilégier le déplacement de l’opération vers une fonction ou une méthode explicitement appelée ;
4. ajouter un test de non-régression reproduisant le problème ;
5. vérifier que la correction ne modifie pas un contrat déjà approuvé sans demande de changement.

Ne pas résoudre un échec en désactivant le test ou en affaiblissant `CC-07`. Si le problème relève d’un arbitrage architectural, le documenter et obtenir une décision avant de modifier le contrat.

## 9. Livrables

- `kadi/__init__.py` sans configuration automatique du logger à l’import ;
- `tests/security/test_core_security.py` complété avec les tests nécessaires à `CC-07` ;
- résultats des tests ciblés et de la suite complète ;
- rapport de clôture indiquant les fichiers modifiés, les commandes exécutées, leurs résultats et les éventuelles réserves.

## 10. Rapport de clôture

| Élément | Résultat |
|---|---|
| Configuration du logger à l’import | Supprimée dans `kadi/__init__.py` (Option 1 approuvée par le mainteneur : aucun `setLevel`, aucun `StreamHandler`, aucun `NullHandler` à l’import ; `set_verbosity()` conservée comme opération explicite) |
| Surveillance des accès fichiers et répertoires | Validé (`test_importing_core_modules_creates_no_files_or_dirs`, `test_importing_kadi_root_creates_no_kadi_dir`, `test_importing_kadi_and_core_modules_performs_no_mkdir_or_writes`, `test_importing_kadi_and_core_modules_performs_no_data_file_reads` : blocage de `mkdir`/`makedirs`, des ouvertures en écriture et de toute lecture initiée depuis `kadi/` via `open`, `io.open`, `Path.open`, `Path.read_text`, `Path.read_bytes` ou `tomllib.load`, sans bloquer le chargeur de modules Python `importlib`) |
| Surveillance de `os.environ` | Validé (`test_importing_core_modules_does_not_read_env_vars`) |
| Surveillance des connexions réseau | Validé (`test_importing_kadi_and_core_modules_opens_no_network_or_sqlite`) |
| Surveillance des connexions SQLite | Validé (`test_importing_kadi_and_core_modules_opens_no_network_or_sqlite`, `test_core_resource_initialization_is_explicit_and_deferred`) |
| État des loggers de l’application hôte | Validé (`test_importing_kadi_preserves_host_logger_configuration`, cas préconfiguré et cas par défaut) |
| Chargement paresseux des modules | Validé (`test_importing_kadi_and_core_does_not_load_optional_or_domain_modules`, zéro chargement métier/legacy/dépendance optionnelle) |
| Tests `CC-07` | Réussi : `.kadi_venv/bin/python -m pytest tests/security/test_core_security.py -q` (10 passed) |
| Contrôles statiques et architecture | Réussis : `ruff check` et `ruff format --check` (2 files already formatted), `mypy` (0 issue sur les 5 modules du socle), `lint-imports` (4 kept, 0 broken) |
| Suite de tests complète | Réussi : `.kadi_venv/bin/python -m pytest --doctest-modules kadi/__init__.py kadi/errors.py kadi/config.py kadi/cache.py kadi/_http.py kadi/_types.py tests/ -q` (635 passed, 4 deselected) |
| Verdict | Clôturée (2026-12-20, branche `fix/import-side-effects`) |

### Fichiers modifiés dans cette étape

- `kadi/__init__.py`
- `tests/security/test_core_security.py`
- `docs/process/phase-2/05-absence-effets-de-bord-a-l-import.md`

### Réserves éventuelles

- Aucune réserve bloquante sur le périmètre `CC-07`. Les 4 tests désélectionnés par défaut correspondent aux tests marqués `integration`, conformément à `pyproject.toml` (`addopts = '-ra --strict-markers -m "not integration"'`), exécutés séparément en CI par le job `integration` (`.github/workflows/tests.yml`, `-m integration`).
- La surveillance des lectures de fichiers à l'import cible les opérations initiées par le code Python de `kadi/` (`open`, `io.open`, `Path.open`, `Path.read_text`, `Path.read_bytes`, `tomllib.load`) afin de ne pas bloquer le chargement normal des fichiers `.py`/`.pyc` par `importlib` ni les appels internes des bibliothèques tierces préchargées.
