# Audit des dependances internes et contrats `import-linter` (Phase 1)

**Date :** 2026-12-14
**Branche :** `refactor/v2.0.0`
**Outil verrouille :** `import-linter==2.17` (`grimp==3.21`) dans `uv.lock`
**Commande :** `uv run --locked lint-imports`

## 1. Cartographie initiale des dependances internes (`kadi/`)

Analyse AST sur les 42 fichiers Python de `kadi/` (40 fichiers reguliers + 2 fichiers dans le namespace `kadi._utils` sans `__init__.py`) :

| Package source | Packages internes importes |
|---|---|
| `kadi` (`__init__.py`) | `kadi.io`, `kadi.kidas`, `kadi.market`, `kadi.weather` |
| `kadi._sources` | `kadi.config`, `kadi.exceptions` |
| `kadi._utils` | `kadi.exceptions` |
| `kadi.cache` | `kadi.config`, `kadi.exceptions` |
| `kadi.io` | `kadi.kidas.sources.*` (6 imports legacy v1.2.2) |
| `kadi.kidas` | `kadi.exceptions` |
| `kadi.market` | `kadi._sources`, `kadi.config` |
| `kadi.weather` | `kadi._sources`, `kadi._utils`, `kadi.cache`, `kadi.config`, `kadi.exceptions` |

- **Cycles directs ou indirects :** aucun cycle detecte (0 au niveau sous-packages, 0 au niveau modules).
- **Note `grimp` :** `kadi/_utils/` ne contient pas de `__init__.py` en v1.2.2, ce qui explique les `40 files, 98 dependencies` analyses par `import-linter`.

## 2. Fiches de justification des contrats retenus (`pyproject.toml`)

### Contrat 1 : `no-circular-dependencies-between-top-level-packages`

| Element | Detail |
|---|---|
| Identifiant | `no-circular-dependencies-between-top-level-packages` |
| Type | `acyclic_siblings` |
| Perimetre | `ancestors = ["kadi"]`, `depth = 1` |
| Regle | Aucun cycle entre sous-packages freres de premier niveau sous `kadi` |
| Fondement | `.agents/rules/rule.md` section 8 ("Ne pas creer de dependance circulaire") |
| Etat initial | Conforme (`KEPT`, 0 cycle) |
| Transition | Aucune exception requise (bloquant des la Phase 1) |
| Validation | `uv run --locked lint-imports` (`KEPT`, 0.22s), approuve par le mainteneur |

### Contrat 2 : `weather-and-market-independence`

| Element | Detail |
|---|---|
| Identifiant | `weather-and-market-independence` |
| Type | `independence` |
| Perimetre | `kadi.weather`, `kadi.market` |
| Regle | `kadi.weather` et `kadi.market` ne doivent jamais s'importer mutuellement |
| Fondement | Separation des domaines agroclimatologie et marches (`docs/specifications/REACTORISATION.md`) |
| Etat initial | Conforme (`KEPT`, 0 violation) |
| Transition | Aucune exception requise (bloquant des la Phase 1) |
| Validation | `uv run --locked lint-imports` (`KEPT`), approuve par le mainteneur |

### Contrat 3 : `io-must-not-import-domain-modules`

| Element | Detail |
|---|---|
| Identifiant | `io-must-not-import-domain-modules` |
| Type | `forbidden` |
| Perimetre | `source_modules = ["kadi.io"]`, `forbidden_modules = ["kadi.weather", "kadi.market"]` |
| Regle | `kadi.io` ne doit pas importer les modules metier `kadi.weather` ni `kadi.market` |
| Fondement | `ADR-0002`, `ADR-0003`, `.agents/rules/rule.md` section 8 |
| Etat initial | Conforme (`KEPT`, 0 violation sur `weather` et `market`) |
| Transition | Ajouter `kadi.processing` a `forbidden_modules` des sa creation en Phase 3 (ADR-0003) et retirer la dette legacy `kadi.io -> kadi.kidas` en Phase 2 |
| Validation | `uv run --locked lint-imports` (`KEPT`) + test controle de violation (`BROKEN`, exit code 1) |

## 3. Violation heritee v1.2.2 suivie (Phase 2)

- **Origine :** `kadi/io/__init__.py` reexporte actuellement 6 modules legacy de `kadi.kidas.sources.*` (`api_source`, `base`, `csv_source`, `excel_source`, `json_source`, `netcdf_source`).
- **Regle cible :** `ADR-0002` et `.agents/rules/rule.md` section 8 (`kadi.io` ne depend d'aucun autre module interne `kadi`).
- **Traitement :** non corrige en Phase 1 (conformement a l'Option 1 qui conserve le code legacy v1.2.2 intact en Phase 1). Sera supprime lors de la reecriture de `kadi.io` en Phase 2, puis `kadi.processing` (ADR-0003) sera ajoute a `forbidden_modules` en Phase 3.

## 4. Procedure en cas de violation sur une PR

1. Executer `uv run --locked lint-imports` en local pour lire la chaine d'imports exacte.
2. Corriger la dependance en respectant les ADR (`ADR-0002`, `ADR-0003`) ou deplacer le code partage dans un composant adapte apres validation du mainteneur.
3. Ne jamais affaiblir un contrat ni ajouter d'exclusion silencieuse pour faire passer la CI.
