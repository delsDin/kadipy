# CR-NNNN - Titre court de la demande de changement

- **Statut :** Proposed <!-- Draft | Proposed | Approved | Rejected | Implemented -->
- **Date de création :** AAAA-MM-JJ
- **Auteur :** <!-- Nom ou handle GitHub -->
- **Décideur :** Mainteneur (`@delsDin`)
- **Type de changement :** <!-- Architecture | API publique | Exigence | Formule / Oracle | Dépendance | Sécurité | CI / Qualité -->
- **Références liées :** <!-- Issue #..., FR-*, CC-*, UC-*, ADR-NNNN -->

## 1. Besoin et justification

Décrire le problème constaté ou le besoin métier/technique justifiant le changement, en distinguant les faits vérifiés dans le dépôt des propositions.

## 2. Comportement actuel vs comportement proposé

- **Comportement actuel :** ...
- **Comportement proposé :** ...

## 3. Périmètre exact et fichiers concernés

Lister les fichiers, modules, signatures publiques ou documents normatifs impactés :

- `...`

## 4. Analyse d'impact

| Domaine | Impact évalué | Mesure prévue |
|---|---|---|
| API publique et signatures | Aucun / Mineur / Rupture | |
| Comportement métier / scientifique | | |
| Données de référence et oracles (`tests/reference/`) | | |
| Dépendances (`pyproject.toml`, `uv.lock`) | | |
| Tests et couverture (`pytest`, `mypy`, `ruff`, `import-linter`) | | |
| Sécurité et secrets (`gitleaks`, permissions CI) | | |
| Documentation et matrice de traçabilité | | |

## 5. Risques et alternatives examinées

- **Alternatives écartées :** ...
- **Risques identifiés et atténuation :** ...

## 6. Plan de vérification avant intégration

- [ ] `uv lock --check` (si dépendances modifiées)
- [ ] `uv run --locked lint-imports`
- [ ] `uv run --locked ruff check <cibles>` et `ruff format --check <cibles>`
- [ ] `uv run --locked mypy <cibles>`
- [ ] `uv run --locked python -m pytest <tests_concernés>`
- [ ] Mise à jour des documents normatifs, de la traçabilité et de `CONTRIBUTING.md` / `docs/migration.md` si applicable

## 7. Décision du mainteneur

- **Décision :** <!-- En attente | Approuvé | Rejeté | Approuvé sous conditions -->
- **Date :** AAAA-MM-JJ
- **Conditions ou commentaires :** ...
- **PR / Commit d'implémentation :** <!-- #... / SHA -->
