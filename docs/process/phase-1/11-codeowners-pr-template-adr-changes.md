# Plan d'execution - Tache 11 : Gouvernance GitHub, CODEOWNERS, modele de PR, ADR et modeles de demande de changement

**Phase :** 1 - Processus et outillage
**Projet :** KadiPy v2.0.0
**Statut :** Accompli
**Emplacement :** `docs/process/phase-1/11-codeowners-pr-template-adr-changes.md`

---

## 1. Objectif

Formaliser les artefacts de gouvernance et de tracabilite des changements pour KadiPy v2.0.0 :

- definir les proprietaires de code et de documents normatifs dans `.github/CODEOWNERS` ;
- fournir un modele de Pull Request structure dans `.github/pull_request_template.md` ;
- completer le dossier `docs/adr/` deja initialise en Phase 0 (sans alterer les ADR `Accepted` `ADR-0001` a `ADR-0006`) avec un modele standard d'ADR (`docs/adr/ADR-template.md`) ;
- creer des modeles de demande de changement (Change Request) et d'analyse d'impact alignes sur la gouvernance definie dans `AGENTS.md`, `.agents/rules/rule.md` et les specifications approuvees.

A l'issue de cette tache :

- toute modification sensible (architecture, API publique, securite, CI, specifications, oracles de reference) identifie automatiquement le ou les relecteurs responsables via `CODEOWNERS` ;
- chaque Pull Request s'appuie sur une checklist claire reliant le changement aux exigences (`FR-*`/`CC-*`), cas d'utilisation (`UC-*`), ADR, tests et controles CI (`quality-gate`) ;
- les contributeurs et agents disposent de modeles reutilisables pour proposer un nouvel ADR ou une demande de changement avant implementation.

## 2. Principes directeurs

1. **Respect de l'existant approuve :** `docs/adr/` existe deja depuis P0.8 (`README.md`, `ADR-0001` a `ADR-0006`). Ne jamais reecrire ni ecraser un ADR au statut `Accepted`.
2. **Autorite humaine :** aucun modele ni automatisation ne remplace l'approbation explicite du mainteneur (`@delsDin`).
3. **Handles GitHub reels :** ne declarer dans `.github/CODEOWNERS` que des comptes ou equipes GitHub qui existent reellement et disposent des droits d'ecriture sur `delsDin/kadipy`. Ne jamais inventer d'equipes fictives.
4. **Langue coherente (`ADR-0006`) :** les interfaces publiques GitHub (`.github/pull_request_template.md`, commentaires techniques) suivent la politique retenue avec le mainteneur (anglais recommande, coherent avec `.github/ISSUE_TEMPLATE/`), tandis que les documents internes de pilotage et de gouvernance peuvent etre en francais.
5. **Modeles utiles et concis :** demander uniquement les informations exploitables pour la revue, la tracabilite et la securite (sans lourdeur administrative inutile).
6. **Aucune contradiction documentaire :** en cas de conflit entre les regles de gouvernance, signaler l'ecart et demander l'arbitrage du mainteneur.

## 3. Documents et elements a examiner

Avant toute modification, consulter :

- `AGENTS.md` (sections 2, 3, 4 et 7) ;
- `.agents/rules/rule.md` (sections 1, 2, 4, 5 et 12) ;
- `docs/adr/README.md` et `docs/adr/ADR-0001` a `ADR-0006` ;
- `docs/audit/specifications/specification-approval.md` et `decision-register.md` ;
- `.github/ISSUE_TEMPLATE/` (`bug_report.yml`, `feature_request.yml`, `config.yml`) ;
- `.github/workflows/quality.yml`, `tests.yml`, `secrets-scan.yml` ;
- `CONTRIBUTING.md` ;
- `docs/process/phase-1/10-github-actions-issue-templates.md`.

## 4. Perimetre

### Inclus

- audit de l'existant dans `.github/`, `docs/adr/` et `docs/` ;
- creation de `.github/CODEOWNERS` ;
- creation de `.github/pull_request_template.md` ;
- verification de `docs/adr/` et creation de `docs/adr/ADR-template.md` ;
- creation des modeles de demande de changement (Change Request + analyse d'impact) ;
- validation syntaxique et verification de coherence avec les workflows et `pre-commit` ;
- mise a jour de `CONTRIBUTING.md` et de la documentation de gouvernance.

### Exclus

- modification du contenu normatif des ADR `Accepted` (`ADR-0001` a `ADR-0006`) ;
- creation d'equipes GitHub inexistantes dans `CODEOWNERS` ;
- modification des regles de protection de branche dans GitHub sans verification manuelle par le mainteneur ;
- ajout d'une automatisation qui approuve, fusionne ou ferme des PR automatiquement.

## 5. Etape 1 - Auditer l'existant

1. Verifier la presence ou l'absence de `.github/CODEOWNERS` et `.github/pull_request_template.md`.
2. Verifier l'etat de `docs/adr/` (`README.md`, `ADR-0001` a `ADR-0006`, convention de nommage `ADR-NNNN-kebab-case.md`).
3. Verifier s'il existe deja un dossier ou des modeles de demande de changement dans `docs/`.
4. Identifier les zones sensibles du depot devant apparaitre dans `CODEOWNERS` :
   - racine et gouvernance (`AGENTS.md`, `.agents/`, `pyproject.toml`, `uv.lock`) ;
   - workflows et securite (`.github/`, `.pre-commit-config.yaml`, `.gitleaks.toml`) ;
   - architecture et specifications (`docs/adr/`, `docs/specifications/`, `docs/audit/`) ;
   - code source (`kadi/`) et jeux/oracles de reference (`tests/reference/`).
5. Confirmer avec le mainteneur le ou les identifiants GitHub valides a utiliser (par defaut `@delsDin`).

## 6. Etape 2 - Creer `.github/CODEOWNERS`

Creer `.github/CODEOWNERS` avec une couverture claire, lisible et maintenable :

- regle par defaut `* @delsDin` pour garantir qu'aucun fichier ne reste sans proprietaire ;
- regles explicites par zone critique (workflows CI/CD, securite, `pyproject.toml` / `uv.lock`, `docs/adr/`, `docs/specifications/`, `tests/reference/`, `kadi/io/`, `kadi/weather/`, `kadi/market/`, `scripts/`), preparees pour accueillir ulterieurement des co-mainteneurs ou experts metier (agronome, responsable cooperative) si le projet s'elargit ;
- commentaires en tete rappelant la syntaxe GitHub CODEOWNERS (derniere regle correspondante prioritaire) et la necessite de n'utiliser que des handles reels.

## 7. Etape 3 - Creer `.github/pull_request_template.md`

Creer un modele de PR structure couvrant :

1. **Summary and Motivation :** objectif du changement et lien vers l'issue (`Closes #...` ou `Refs #...`).
2. **Type of Change :** bug fix, feature, refactor, documentation, CI/tooling, security, ADR / specification change.
3. **Affected Modules and Scope :** `kadi.io`, `kadi.processing` (ex-`kidas`), `kadi.weather`, `kadi.market`, `kadi` core, tests, docs/CI.
4. **Traceability :** exigences (`FR-*`/`CC-*`), cas d'utilisation (`UC-*`), ADR concernes (`ADR-NNNN`) ou demande de changement associee.
5. **Verification Performed :** commandes reelles executees (`uv lock --check`, `lint-imports`, `ruff check`, `ruff format --check`, `mypy`, `pytest`) et resultat observe.
6. **Impact and Governance Checklist :**
   - aucun secret, jeton ou identifiant reel expose ;
   - aucune modification non justifiee des oracles ou donnees de reference v1.2.2 (`tests/reference/`) ;
   - conformite aux ADR acceptes (`ADR-0001` a `ADR-0006`) et aux gates ouverts (`D6`, `D7`) ;
   - mise a jour de la documentation, des tests et de `docs/audit/quality/module-migration-registry.json` si applicable ;
   - revue explicite des changements d'API publique ou de dependances.

## 8. Etape 4 - Completer `docs/adr/`

1. Conserver intactes les decisions `Accepted` (`ADR-0001` a `ADR-0006`) et `docs/adr/README.md`.
2. Creer `docs/adr/ADR-template.md` reprenant exactement la structure deja utilisee par les ADR existants (`Statut`, `Date`, `Decideur`, `Decision associee`, `Contexte`, `Options envisagees`, `Decision`, `Consequences`, `Criteres de verification`, `References`).
3. Referencer `ADR-template.md` dans `docs/adr/README.md` avec la procedure de creation d'un nouvel ADR (notamment pour les gates `D6` et `D7` avant les Phases 4 et 5) et de remplacement (`Superseded`).

## 9. Etape 5 - Creer les modeles de demande de changement (Change Request)

Creer un emplacement dedie et clair (par exemple `docs/changes/README.md` et `docs/changes/change-request-template.md`, emplacement a confirmer par le mainteneur) couvrant le processus de la section 12 de `.agents/rules/rule.md` :

- **Identifiant et metadonnees :** `CR-NNNN`, date, auteur, statut (`Draft`, `Proposed`, `Approved`, `Rejected`, `Implemented`), decideur.
- **Nature du changement :** architecture, API publique, exigence (`FR-*`/`CC-*`), formule scientifique/oracle, dependance, securite ou CI.
- **Justification et contexte :** probleme constate, lien vers issue, ADR ou specification concernee.
- **Description precise des modifications envisagees :** fichiers, signatures publiques, comportements avant/apres.
- **Analyse d'impact :** API publique, compatibilite, donnees/oracles, tests, performances, securite, documentation et matrice de tracabilite.
- **Alternatives et risques :** options ecartees, risques identifies et mesures d'attenuation.
- **Plan de verification et criteres d'acceptation :** tests et controles requis avant integration.
- **Decision du mainteneur :** approbation explicite, date et conditions eventuelles.

## 10. Etape 6 - Integrer a la validation et a la documentation

1. Ajouter `.github/CODEOWNERS` et `.github/pull_request_template.md` aux chemins surveilles si pertinent (`docs/audit/quality/module-migration-registry.json`).
2. Verifier que `pre-commit` (`gitleaks`, `trailing-whitespace`, `end-of-file-fixer`, `check-merge-conflict`) passe sur tous les nouveaux fichiers.
3. Mettre a jour `CONTRIBUTING.md` pour mentionner le modele de PR, le role de `CODEOWNERS`, la procedure de proposition d'ADR et le modele de demande de changement.
4. Verifier qu'aucun lien interne ni aucune reference documentaire n'est cassee.

## 11. Criteres d'acceptation

- [x] L'existant dans `.github/`, `docs/adr/` et `docs/` a ete audite.
- [x] `.github/CODEOWNERS` existe et n'utilise que des identifiants GitHub reels et approuves (`@delsDin`).
- [x] `.github/pull_request_template.md` existe (en anglais, coherent avec `ADR-0006`) et couvre tracabilite, securite, tests et gouvernance.
- [x] `docs/adr/` conserve intactes les 6 ADR `Accepted` (`ADR-0001` a `ADR-0006`) et dispose de `docs/adr/ADR-template.md`.
- [x] `docs/adr/README.md` documente la procedure de creation et de remplacement d'un ADR.
- [x] Le modele de demande de changement (`docs/changes/change-request-template.md`) et son guide d'usage (`docs/changes/README.md`) existent en francais et couvrent l'analyse d'impact requise par `.agents/rules/rule.md`.
- [x] `pre-commit` passe sur tous les fichiers crees ou modifies.
- [x] `CONTRIBUTING.md` reference les nouveaux modeles et regles de gouvernance.
- [x] La baseline `v1.2.2` reste intacte.
- [ ] Le mainteneur a approuvé l'ensemble des livrables : syntaxe de `.github/CODEOWNERS` validée dans GitHub ; chargement automatique de `.github/pull_request_template.md` différé jusqu'à la fusion dans `main` (branche par défaut).

## 12. Gestion des ecarts

Pour chaque ecart (syntaxe `CODEOWNERS` rejetee par GitHub, handle invalide, incoherence entre modele de PR et protections de branche, contradiction entre `ADR-template.md` et les ADR existants), consigner :

- le fichier concerne ;
- l'anomalie constatee ;
- l'impact sur la gouvernance ;
- la correction proposee et la decision du mainteneur.

## 13. Livrables attendus

- `.github/CODEOWNERS` ;
- `.github/pull_request_template.md` ;
- `docs/adr/ADR-template.md` et mise a jour de `docs/adr/README.md` ;
- `docs/changes/README.md` et `docs/changes/change-request-template.md` ;
- mise a jour de `CONTRIBUTING.md` ;
- compte rendu de cloture dans le present document.

## 14. Rapport de cloture

Le rapport final devra preciser :

1. les fichiers crees ou modifies ;
2. les regles et identifiants declares dans `.github/CODEOWNERS` ;
3. les sections retenues dans `.github/pull_request_template.md` ;
4. l'etat de `docs/adr/` et la conformite de `ADR-template.md` aux ADR existants ;
5. l'emplacement et le contenu des modeles de demande de changement ;
6. les resultats des verifications locales (`pre-commit`, coherence des liens, baseline `v1.2.2`) ;
7. les verifications restantes cote GitHub apres push (`CODEOWNERS` sans erreur de syntaxe dans l'onglet GitHub, affichage automatique du modele de PR) ;
8. les decisions restant a approuver.

## 15. Coherence avec les autres taches de Phase 1

- `CODEOWNERS` et `.github/pull_request_template.md` completent `.github/ISSUE_TEMPLATE/` (Tache 10) et le job obligatoire `quality-gate` (Taches 5, 7, 8 et 10).
- `docs/adr/ADR-template.md` prepare directement la resolution des gates ouverts `D6` (avant Phase 4) et `D7` (avant Phase 5).
- Le modele de demande de changement materialise concretement le processus impose par la section 12 de `.agents/rules/rule.md` et la section 4 de `AGENTS.md`.

---

## 16. Compte rendu d'execution (Phase 1, 2026-12-14)

1. **Fichiers crees ou modifies** : `.github/CODEOWNERS`, `.github/pull_request_template.md`, `docs/adr/ADR-template.md`, `docs/adr/README.md`, `docs/changes/README.md`, `docs/changes/change-request-template.md`, `docs/audit/quality/module-migration-registry.json`, `CONTRIBUTING.md`, `docs/process/phase-1/11-codeowners-pr-template-adr-changes.md`.
2. **Regles `.github/CODEOWNERS`** : regle par defaut `* @delsDin` plus zones explicites (gouvernance, `.github/`, securite, `docs/adr/`, `docs/changes/`, `docs/specifications/`, `docs/audit/`, `tests/reference/`, `kadi/io/`, `kadi/kidas/`, `kadi/weather/`, `kadi/market/`), avec uniquement le handle reel `@delsDin`.
3. **Sections de `.github/pull_request_template.md`** (en anglais, conforme a `ADR-0006`) : Summary and Motivation, Type of Change, Affected Modules and Scope, Traceability (`FR-*`, `UC-*`, `ADR-*`, `CR-*`), Verification Performed, Governance and Security Checklist.
4. **Etat de `docs/adr/`** : les 6 ADR `Accepted` (`ADR-0001` a `ADR-0006`) sont restees strictement intactes ; `docs/adr/ADR-template.md` reprend leur structure exacte et `docs/adr/README.md` documente la procedure de creation et de remplacement (`Superseded`).
5. **Modeles de demande de changement (`docs/changes/`, en francais)** : `docs/changes/README.md` (critere de declenchement, procedure et registre) et `docs/changes/change-request-template.md` (justification, avant/apres, perimetre, tableau d'analyse d'impact sur 7 domaines, risques/alternatives, plan de verification et decision du mainteneur).
6. **Verifications locales** : `pre-commit run` vert sur l'ensemble des 9 fichiers crees/modifies, `uv lock --check` OK, `lint-imports` (`3 kept, 0 broken`), `pytest tests/test_ci_quality_scope.py` (`15 passed`), baseline `v1.2.2` intacte, absence de tiret cadratin verifiee.
7. **Verifications restantes cote GitHub** : apres le push sur `refactor/v2.0.0`, verifier que GitHub affiche la coche verte de syntaxe sur `.github/CODEOWNERS` et charge automatiquement `.github/pull_request_template.md` a l'ouverture d'une nouvelle PR.
8. **Decisions restant a approuver** : aucune pour la Phase 1.
