# Plan d'execution - Tache 12 : Definir les regles de nommage des branches et des commits

**Phase :** 1 - Processus et outillage
**Projet :** KadiPy v2.0.0
**Statut :** Accompli
**Emplacement :** `docs/process/phase-1/12-branch-and-commit-conventions.md`

---

## 1. Objectif

Formaliser, unifier et rendre verifiables les conventions de nommage des branches Git et des messages de commit pour le developpement de KadiPy v2.0.0.

A l'issue de cette tache :

- les branches permanentes, de refactorisation, de fonctionnalites, de correctifs et d'automatisation suivent une nomenclature claire et sans ambiguite ;
- les messages de commit respectent une convention Conventional Commits unifiee (types, scopes officiels, langue, rupture d'API `BREAKING CHANGE`) ;
- la coherence entre `CONTRIBUTING.md`, `ADR-0006`, les workflows CI (dont `update_fuel_prices.yml`) et l'historique reel de `refactor/v2.0.0` est etablie ;
- un controle leger et optionnel (hook `commit-msg` ou verification documentee) peut etre active si le mainteneur le valide, sans bloquer les merges GitHub ni les commits automatises legitimes.

## 2. Principes directeurs

1. **Conformite a l'existant utile :** tenir compte des branches deja actives (`main`, `refactor/v2.0.0`, `gh-pages`, `data/fuel-prices-update`) et des conventions deja adoptees sur `refactor/v2.0.0`.
2. **Clarte et simplicite :** des regles faciles a retenir et a appliquer par un contributeur humain comme par un agent.
3. **Coherence linguistique (`ADR-0006`) :** trancher explicitement avec le mainteneur l'incoherence constatee dans `CONTRIBUTING.md` (qui mentionne encore « description courte en francais » alors que `refactor/v2.0.0` utilise des messages Conventional Commits en anglais).
4. **Aucune reecriture d'historique :** les regles s'appliquent uniquement aux nouvelles branches et aux nouveaux commits. Ne jamais reecrire les commits existants ni modifier les anciennes branches ou tags (`v1.2.2`).
5. **Compatibilite avec l'automatisation :** ne pas casser le workflow existant `update_fuel_prices.yml` (`data/fuel-prices-update`, `feat(data): ...`) ni les commits de merge GitHub.

## 3. Documents et elements a examiner

Avant toute modification, consulter :

- `CONTRIBUTING.md` (sections « Workflow de contribution » et « Format des messages de commit ») ;
- `docs/adr/ADR-0001-package-and-import-names.md` a `ADR-0006-english-code-and-technical-docs.md` ;
- `.agents/rules/rule.md` (sections 3, 9 et 12) ;
- `.github/workflows/update_fuel_prices.yml`, `tests.yml`, `quality.yml`, `secrets-scan.yml` ;
- `.pre-commit-config.yaml` ;
- `git branch -a` et `git log -n 10 --oneline`.

## 4. Perimetre

### Inclus

- audit des pratiques actuelles de nommage des branches et commits ;
- definition de la taxonomie des branches (permanentes, integration, travail, automatisation) ;
- definition des regles Conventional Commits (types, scopes officiels KadiPy v2.0.0, longueur, langue, `BREAKING CHANGE`, references d'issues/exigences) ;
- evaluation d'une verification automatique locale (`commit-msg` pre-commit) et/ou CI (PR title / commit lint) ;
- mise a jour de `CONTRIBUTING.md` et creation d'une reference concise si necessaire ;
- validation des regles sur des exemples conformes et non conformes.

### Exclus

- reecriture de l'historique Git existant (`rebase`, `filter-repo`, `push --force`) ;
- suppression de branches distantes existantes sans demande explicite du mainteneur ;
- modification des tags historiques (`v1.2.2`) ;
- ajout d'une dependance Node.js ou d'un outil lourd (`commitlint` npm) non justifie dans un depot Python.

## 5. Etape 1 - Auditer les pratiques actuelles

1. Relever les branches permanentes et speciales existantes :
   - `main` : branche de production protegee ;
   - `refactor/v2.0.0` : branche d'integration de la refactorisation v2.0.0 ;
   - `gh-pages` : publication GitHub Pages (`docs.yml`) ;
   - `data/fuel-prices-update` : branche automatisee (`update_fuel_prices.yml`).
2. Relever les patterns de branches de travail observes (`feat/...`, `fix/...`, `refactor/...`, `test/...`, `docs/...`).
3. Relever la contradiction entre `CONTRIBUTING.md` (`type(scope): description courte en francais`) et l'historique recent de `refactor/v2.0.0` (`docs(specifications): ...`, `fix(phase-0): ...`, `chore(phase-0): ...` en anglais).

## 6. Etape 2 - Definir la convention de nommage des branches

### 6.1 Branches permanentes et reservees

| Branche | Role | Regle |
|---|---|---|
| `main` | Production / releases stables | Protegee, pas de commit direct |
| `refactor/v2.0.0` | Integration de la refactorisation v2.0.0 | Protegee, merges par PR validees (`quality-gate`) |
| `gh-pages` | Site de documentation MkDocs | Geree exclusivement par `docs.yml` (`mike`) |
| `data/*` | Branches automatisees de mise a jour de donnees | Ex. `data/fuel-prices-update` (`update_fuel_prices.yml`) |

### 6.2 Branches de travail (PR)

Format recommande :

```text
<type>/<description-kebab-case>
```

Ou, lorsqu'une issue GitHub est directement liee :

```text
<type>/<issue-id>-<description-kebab-case>
```

Types autorises :

- `feat/` : nouvelle fonctionnalite ou module (`feat/io-csv-reader`) ;
- `fix/` : correction de bug (`fix/201-osrm-timeout`) ;
- `refactor/` : refactorisation architecturale ou migration de module (`refactor/io-decoupling`) ;
- `docs/` : documentation, ADR, specifications, guides (`docs/migration-guide`) ;
- `test/` : ajout ou renforcement de tests ou oracles (`test/uc2-spi-oracle`) ;
- `ci/` : workflows GitHub Actions, outillage qualite (`ci/incremental-quality`) ;
- `build/` : packaging, `pyproject.toml`, `uv.lock`, environnements (`build/uv-lockfile`) ;
- `chore/` : maintenance generale (`chore/phase-1-closure`) ;
- `security/` : correctif ou durcissement securite (`security/remove-sec-001`).

Regles de forme :

- minuscules ASCII uniquement (`a-z`, `0-9`, `-`, `/`) ;
- pas d'espaces, pas d'accents, pas de caracteres speciaux ni de majuscules ;
- nom court et explicite (<= 60 caracteres recommande) ;
- suppression de la branche apres fusion de la PR.

## 7. Etape 3 - Definir la convention de messages de commit

### 7.1 Format Conventional Commits

```text
<type>(<scope>): <description concise>

[corps optionnel expliquant le pourquoi]

[pied(s) optionnel(s) : Refs #..., Closes #..., BREAKING CHANGE: ...]
```

### 7.2 Types autorises

| Type | Usage |
|---|---|
| `feat` | Nouvelle fonctionnalite |
| `fix` | Correction d'anomalie |
| `refactor` | Refactorisation sans changement fonctionnel externe |
| `docs` | Documentation, ADR, specifications, guides |
| `test` | Ajout ou modification de tests et oracles |
| `build` | Build, `pyproject.toml`, `uv.lock`, dependances, Conda |
| `ci` | Workflows GitHub Actions, pre-commit, scripts CI |
| `perf` | Amelioration mesurable de performances |
| `security` | Correction ou durcissement de securite |
| `chore` | Maintenance generale sans impact runtime |

### 7.3 Scopes officiels recommandes

- Modules package : `core`, `io`, `processing`, `kidas`, `weather`, `market`, `sources`, `utils`
- Transverse / gouvernance : `adr`, `specs`, `ci`, `deps`, `docs`, `tests`, `security`, `governance`, `data`

Le scope est recommande mais optionnel pour les changements globaux.

### 7.4 Regles de redaction

- Langue : **anglais** (recommande pour coherence avec `ADR-0006` et les commits de `refactor/v2.0.0`, a confirmer par le mainteneur) ;
- mode imperatif, minuscule au debut de la description, sans point final ;
- première ligne <= 72 caractères (tolérance 100 max pour les commits composites) ;
- **ne pas mentionner de numéros de tâches, d'étapes, de plans ou de phases** dans le titre du commit (ex. `phase-1`, `task 12`, `step 5`, `P0.4`) : utiliser un scope technique décrivant le changement ; réserver les références (`Refs #123`, `Closes #123`, `FR-*`, `ADR-NNNN`) au corps ou au pied du commit ;
- rupture d'API : utiliser `!` apres le type/scope (ex. `refactor(io)!: ...`) et/ou un pied `BREAKING CHANGE: ...` ;
- references : `Refs #123`, `Closes #123`, `FR-*`, `ADR-NNNN` dans le corps ou le pied ;
- aucun secret, jeton ou donnee sensible dans un message de commit.

## 8. Etape 4 - Evaluer la verification automatique (optionnelle)

Evaluer deux options avec le mainteneur :

- **Option A (Simple et recommandee) :** documenter la convention dans `CONTRIBUTING.md` et `.github/pull_request_template.md`, sans ajouter de dependance externe ; optionnellement ajouter un hook local Python stdlib `commit-msg` (dans `scripts/` + `.pre-commit-config.yaml`, `stages: [commit-msg]`) qui valide le format Conventional Commits tout en ignorant les messages `Merge ...`, `Revert ...` et `fixup!`.
- **Option B (Documentation seule) :** documenter les regles dans `CONTRIBUTING.md` et les verifier en revue de PR sans hook `commit-msg`.

## 9. Etape 5 - Mettre a jour la documentation et verifier

1. Mettre a jour `CONTRIBUTING.md` (sections branches et commits, exemples conformes et non conformes, suppression de l'incoherence de langue si l'anglais est confirme).
2. Si Option A avec hook est retenue :
   - implementer un validateur Python stdlib minimal + tests unitaires ;
   - verifier son fonctionnement sur des messages valides, invalides et de merge ;
   - installer le stage `commit-msg` (`uv run --locked pre-commit install --hook-type commit-msg`).
3. Verifier que `pre-commit` passe sur tous les fichiers modifies et que la baseline `v1.2.2` reste intacte.

## 10. Criteres d'acceptation

- [x] Les pratiques existantes et l'incoherence de langue dans `CONTRIBUTING.md` ont ete auditees.
- [x] Les regles de nommage des branches (permanentes, travail, automatisation) sont definies et approuvees.
- [x] Les regles Conventional Commits (types, scopes officiels, langue anglaise, `BREAKING CHANGE`, longueur) sont definies et approuvees.
- [x] La compatibilite avec `update_fuel_prices.yml` et les merges GitHub est preservee (verifiee par tests unitaires).
- [x] Le choix sur la verification automatique (Option A : documentation + hook local `commit-msg`) est approuve et applique.
- [x] `CONTRIBUTING.md` est mis a jour sans contradiction avec `ADR-0006`.
- [x] Les verifications locales (`pre-commit`, tests unitaires, `ruff`, `mypy`, baseline `v1.2.2`) passent.
- [x] Le mainteneur a approuve les choix et livrables.

## 11. Gestion des ecarts

Pour tout ecart (commit automatise rejete, faux positif de regex sur un merge, contradiction avec un workflow existant), consigner :

- la regle ou le hook concerne ;
- le message ou nom de branche en cause ;
- la correction proposee et la decision du mainteneur.

## 12. Livrables attendus

- regles de nommage des branches et commits documentees dans `CONTRIBUTING.md` ;
- (si Option A avec hook validee) script de validation `commit-msg`, tests unitaires et entree `.pre-commit-config.yaml` ;
- compte rendu de cloture dans le present document.

## 13. Rapport de cloture

Le rapport final precisera :

1. les fichiers crees ou modifies ;
2. la convention de branches retenue ;
3. la convention de commits retenue (types, scopes, langue) ;
4. l'option retenue pour la verification automatique ;
5. les resultats des verifications locales ;
6. les points restant ouverts.

## 14. Coherence avec les autres taches de Phase 1

- Complete `.github/pull_request_template.md` et `.github/CODEOWNERS` (Tache 11), `.pre-commit-config.yaml` (Tache 8) et `ADR-0006`.
- Garantit un historique lisible et exploitable pour le changelog et le guide de migration `docs/migration.md` (exige par `ADR-0004`).

---

## 15. Compte rendu d'execution (Phase 1, 2026-12-14)

1. **Fichiers crees ou modifies** : `scripts/validate_commit_msg.py`, `tests/test_validate_commit_msg.py`, `.pre-commit-config.yaml`, `pyproject.toml`, `scripts/ci_detect_quality_scope.py`, `docs/audit/quality/module-migration-registry.json`, `CONTRIBUTING.md`, `docs/process/phase-1/12-branch-and-commit-conventions.md`.
2. **Convention de branches retenue** : branches permanentes (`main`, `refactor/v2.0.0`, `gh-pages`, `data/*`) et branches de travail `<type>/<short-kebab-description>` ou `<type>/<issue-id>-<short-kebab-description>` (minuscules ASCII, types `feat`, `fix`, `refactor`, `docs`, `test`, `ci`, `build`, `chore`, `security`).
3. **Convention de commits retenue** : Conventional Commits en **anglais** (`ADR-0006`), 10 types (`feat`, `fix`, `refactor`, `docs`, `test`, `build`, `ci`, `perf`, `security`, `chore`), scopes officiels documentes, mode imperatif sans point final, 100 caracteres max, `!` / `BREAKING CHANGE:`, bypass automatique pour `Merge`, `Revert`, `fixup!`, `squash!`, `amend!`.
4. **Verification automatique (Option A)** : hook local Python stdlib `validate-commit-msg` (`scripts/validate_commit_msg.py`, stage `commit-msg` dans `.pre-commit-config.yaml`, installe dans `.git/hooks/commit-msg`).
5. **Verifications locales** : `pre-commit validate-config` OK, `pre-commit install --hook-type commit-msg` OK, `ruff check` & `ruff format --check` OK, `mypy scripts/validate_commit_msg.py` (strict via `pyproject.toml`) OK, `pytest tests/test_validate_commit_msg.py tests/test_ci_quality_scope.py -q` OK, `uv lock --check` OK, `lint-imports` (`3 kept, 0 broken`), baseline `v1.2.2` intacte.
6. **Points restant ouverts** : aucun pour la Phase 1.

## 15. Compte rendu d'execution (Phase 1, 2026-12-14)

1. **Fichiers crees ou modifies** : `scripts/validate_commit_msg.py`, `tests/test_validate_commit_msg.py`, `.pre-commit-config.yaml`, `pyproject.toml`, `scripts/ci_detect_quality_scope.py`, `docs/audit/quality/module-migration-registry.json`, `CONTRIBUTING.md`, `docs/process/phase-1/12-branch-and-commit-conventions.md`.
2. **Convention de branches retenue** : branches permanentes (`main`, `refactor/v2.0.0`, `gh-pages`, `data/*`) et branches de travail `<type>/<short-kebab-description>` ou `<type>/<issue-id>-<short-kebab-description>` (minuscules ASCII, types `feat`, `fix`, `refactor`, `docs`, `test`, `ci`, `build`, `chore`, `security`).
3. **Convention de commits retenue** : Conventional Commits en **anglais** (`ADR-0006`), 10 types (`feat`, `fix`, `refactor`, `docs`, `test`, `build`, `ci`, `perf`, `security`, `chore`), scopes officiels documentes, mode imperatif sans point final, 100 caracteres max, `!` / `BREAKING CHANGE:`, bypass automatique pour `Merge`, `Revert`, `fixup!`, `squash!`, `amend!`.
4. **Verification automatique (Option A)** : hook local Python stdlib `validate-commit-msg` (`scripts/validate_commit_msg.py`, stage `commit-msg` dans `.pre-commit-config.yaml`, installe dans `.git/hooks/commit-msg`).
5. **Verifications locales** : `pre-commit validate-config` OK, `pre-commit install --hook-type commit-msg` OK, `ruff check` & `ruff format --check` OK, `mypy scripts/validate_commit_msg.py` (strict via `pyproject.toml`) OK, `pytest tests/test_validate_commit_msg.py tests/test_ci_quality_scope.py -q` OK, `uv lock --check` OK, `lint-imports` (`3 kept, 0 broken`), baseline `v1.2.2` intacte.
6. **Points restant ouverts** : aucun pour la Phase 1.
