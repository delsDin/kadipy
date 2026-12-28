# Architecture Decision Records (ADR) - KadiPy 2.0.0

Ce dossier conserve les décisions d'architecture structurantes de KadiPy 2.0.0. Un ADR au statut `Accepted` ne doit pas être réécrit silencieusement : toute évolution ultérieure fait l'objet d'un nouvel ADR qui remplace (`Superseded`) le précédent.

## 1. Registre des décisions d'architecture (`D1` à `D8`)

| ID | Sujet | Statut après P0.8 | ADR | Décideur | Échéance / gate |
|---|---|---|---|---|---|
| `D1` | Nom du dépôt, distribution PyPI et package importable (`kadipy` / `kadi`) | **`Accepted`** (2026-12-13) | [ADR-0001](./ADR-0001-package-and-import-names.md) | Mainteneur | Résolu (P0.8) |
| `D2` | Nom du module d'entrées-sorties (`kadi.io`) | **`Accepted`** (2026-12-13) | [ADR-0002](./ADR-0002-io-module-name.md) | Mainteneur | Résolu (P0.8) |
| `D3` | Nom et périmètre du module de préparation des données (`kadi.processing`) | **`Accepted`** (2026-12-13) | [ADR-0003](./ADR-0003-data-module-name.md) | Mainteneur | Résolu (P0.8) |
| `D4` | Politique de compatibilité avec l'API v1.x (rupture + `docs/migration.md`) | **`Accepted`** (2026-12-13) | [ADR-0004](./ADR-0004-v1-api-compatibility-policy.md) | Mainteneur | Résolu (P0.8) |
| `D5` | Version minimale de Python (`>=3.12` : 3.12 à 3.16) | **`Accepted`** (2026-12-13) | [ADR-0005](./ADR-0005-minimum-python-version.md) | Mainteneur | Résolu (P0.8) |
| `D6` | Intégration CHIRPS v3.0 optionnel derrière l'extra unifié `geo` et séparation stricte de SoilGrids | **`Accepted`** (2026-12-27) | [ADR-0010](./ADR-0010-chirps-and-geo-optional-extra.md) | Mainteneur | Résolu (Phase 4, T1) |
| `D7` | Statut expérimental de la prévision des prix | `Open` (gate Phase 5) | À créer avant Phase 5 | Mainteneur + Responsable coopérative | **Gate avant Phase 5** (`kadi.market`) |
| `D8` | Langue anglaise du code, des docstrings et de la documentation technique | **`Accepted`** (2026-12-13) | [ADR-0006](./ADR-0006-english-code-and-technical-docs.md) | Mainteneur | Résolu (P0.7/P0.8) |
| `G1` | Injection du transport HTTP dans `kadi.io` par protocole local (`HttpRequester`) | **`Accepted`** (2026-12-20) | [ADR-0007](./ADR-0007-io-http-requester-protocol.md) | Mainteneur | Résolu (Phase 3, T1) |
| `G2` | Injection du cache partagé dans `kadi.processing` par port local (`PipelineCachePort`) | **`Accepted`** (2026-12-20) | [ADR-0008](./ADR-0008-processing-pipeline-cache-port.md) | Mainteneur | Résolu (Phase 3, T1) |
| `G3` | Politique NetCDF, géométrie et extras en Phase 3 (imports paresseux, `D6` maintenue ouverte) | **`Superseded by ADR-0010`** (2026-12-28) | [ADR-0009](./ADR-0009-netcdf-and-optional-extras-phase3.md) | Mainteneur | Remplacé en Phase 4, T4 |

---

## 2. Préparation des gates ouverts (`D7`) et historique du gate `D6`

`D6` a été formellement arbitrée et acceptée le `2026-12-27` par le mainteneur dans [ADR-0010](./ADR-0010-chirps-and-geo-optional-extra.md) (Option `D6-C`, extra unifié `geo`, séparation stricte de SoilGrids ; bascule effective dans `pyproject.toml`, `uv.lock`, `kadi.io.netcdf`, `kadi.processing.normalize` et la CI réalisée en Phase 4 T4, remplaçant `ADR-0009`). Conformément au plan P0.8 (section 8), `D7` reste volontairement au statut `Open` jusqu'à sa revue dédiée avant la Phase 5.

### Gate `D6` - Résolu (`Accepted`, 2026-12-27)

- Voir [ADR-0010](./ADR-0010-chirps-and-geo-optional-extra.md) et [docs/audit/phase-4/t1-decisions-and-contracts-review.md](../audit/phase-4/t1-decisions-and-contracts-review.md).

### Gate `D7` - Prévision des prix conservée comme fonctionnalité expérimentale (avant Phase 5)

- **Responsables :** Mainteneur et responsable de coopérative.
- **Condition bloquante :** la Phase 5 (`kadi.market`) ne démarre pas tant que `D7` n'est pas approuvée et consignée dans un ADR dédié.
- **Éléments à examiner lors de la revue D7 :**
  - maturité scientifique et historique minimal requis (20 observations réelles, `FR-MA-51`, face aux séries mensuelles HAPI/WFP constatées en P0.3/P0.4) ;
  - validation temporelle glissante et métriques (`MAE`, `RMSE`, `MAPE`, précision directionnelle, `FR-MA-52`, `FR-MA-54`) ;
  - marquage explicite `experimental=True` et plafond de confiance `0.85` (`FR-MA-53`) ;
  - dépendance de `Market.storage` envers `forecast` (`FR-MA-44`) et politique de stabilité de l'API expérimentale.

---

## 3. Procédure de création et de remplacement d'un ADR

1. Copier [ADR-template.md](./ADR-template.md) sous le nom `ADR-NNNN-titre-en-kebab-case.md` (en incrémentant le numéro séquentiel).
2. Définir le statut initial à `Proposed` (un ADR `Proposed` ne vaut pas décision approuvée).
3. Renseigner le contexte, les options comparées, les conséquences, les impacts et les références exactes (`FR-*`, `CC-*`, `UC-*`).
4. Soumettre la proposition en Pull Request à la revue du mainteneur (`@delsDin`).
5. Après approbation explicite du mainteneur, passer le statut à `Accepted`, dater la décision et mettre à jour le tableau du registre ci-dessus ainsi que [decision-register.md](../audit/specifications/decision-register.md).
6. Pour faire évoluer une décision déjà `Accepted`, créer un nouvel ADR qui remplace l'ancien et indiquer `Superseded by ADR-XXXX` dans l'en-tête de l'ancien ADR sans réécrire son historique.
