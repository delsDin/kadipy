# Registre des décisions ouvertes - KadiPy 2.0.0 (P0.7)

> **Branche :** `refactor/v2.0.0`  
> **Date :** 2026-12-13  
> **Règle de gouvernance :** aucune proposition ci-dessous n'est considérée comme approuvée sans validation explicite du décideur désigné. Les décisions d'architecture approuvées feront l'objet d'un ADR dans `docs/adr/`.

---

## 1. Décisions d'architecture (`D1` à `D8`)

| ID | Sujet | Type | Proposition actuelle | Options | Impact | Décideur | Expert consulté | Statut | ADR / preuve | Échéance |
|---|---|---|---|---|---|---|---|---|---|---|
| `D1` | Nom du paquet Python | Architecture | Conserver `kadi` comme exception de marque (`kadipy` sur PyPI) | `kadi` (retenue) ; renommer en `kadipy` | API publique, imports, migration, PyPI | Mainteneur | Aucun | `approved` | [ADR-0001](../../adr/ADR-0001-package-and-import-names.md) | Résolu |
| `D2` | Nom du module d'entrées-sorties | Architecture | `kadi.io`, toujours qualifié | `kadi.io` (retenue) ; `kadi.files` | API publique, lisibilité, risque de confusion avec stdlib `io` | Mainteneur | Aucun | `approved` | [ADR-0002](../../adr/ADR-0002-io-module-name.md) | Résolu |
| `D3` | Nom du module de préparation des données | Architecture | `kadi.processing` | `kadi.data` ; `kadi.processing` (retenue) | API publique, séparation sémantique nette avec `kadi.io` | Mainteneur | Aucun | `approved` | [ADR-0003](../../adr/ADR-0003-data-module-name.md) | Résolu |
| `D4` | Compatibilité ascendante v1 | Architecture / Produit | Aucune compatibilité ascendante ; guide de migration (`docs/migration.md`) | Aucune (retenue) ; shims dépréciés en v2.0 | Utilisateurs v1.x, coût de maintenance, version majeure SemVer | Mainteneur | Utilisateurs pilotes | `approved` | [ADR-0004](../../adr/ADR-0004-v1-api-compatibility-policy.md) | Résolu |
| `D5` | Version minimale de Python | Architecture | Python `>=3.12` (cible 3.12, 3.13, 3.14, 3.15, 3.16) | `>=3.10` (rejetée, EOL 2026-10-01) ; `>=3.11` ; `>=3.12` (retenue) | Syntaxe typage, `tomllib` stdlib, matrice CI, dépendances | Mainteneur | Aucun | `approved` | [ADR-0005](../../adr/ADR-0005-minimum-python-version.md) | Résolu |
| `D6` | Intégration CHIRPS et géospatial | Architecture | Extra optionnel `geo` (`xarray`, `netCDF4`, `shapely`, `rioxarray`, `rasterio`) | Extra `geo` ; retrait complet de CHIRPS | Taille d'installation, empreinte RSS (P0.4), `FR-IO-30`, `FR-WE-13` | Mainteneur | Agronome | `open` | Gate Phase 4 ([docs/adr/README.md](../../adr/README.md)) | Avant Phase 4 |
| `D7` | Modèle de prévision des prix | Architecture / Produit | Conserver étiqueté `experimental=True`, hors promesse de stabilité | Conserver expérimental ; extra `ml` ; retirer | `FR-MA-50..54`, `scikit-learn`, dépendance de `storage` (`FR-MA-44`) | Mainteneur | Responsable coopérative | `open` | Gate Phase 5 ([docs/adr/README.md](../../adr/README.md)) | Avant Phase 5 |
| `D8` | Langue des docstrings, commentaires et documentation (`SPEC-002`) | Architecture / Gouvernance | Anglais pour le code, les docstrings, commentaires, messages d'erreur et documentation technique v2.0.0 ; `.agents/rules/rule.md` mis à jour en conséquence | Tout anglais (technique) + pilotage FR ; code EN + docstrings FR | Règles `ruff`/`interrogate`, `CC-11`, `.agents/rules/rule.md` | Mainteneur | Aucun | `approved` | [ADR-0006](../../adr/ADR-0006-english-code-and-technical-docs.md) | Résolu |

---

## 2. Décisions métier et scientifiques (`DE-1` à `DE-7`)

| ID | Sujet | Type | Proposition actuelle | Options | Impact | Décideur | Expert consulté | Statut | ADR / preuve | Échéance |
|---|---|---|---|---|---|---|---|---|---|---|
| `DE-1` | Bornes de la zone d'étude (Bénin) | Scientifique / Métier | Lat `6,0°` à `12,5° N`, Lon `0,7°` à `3,9° E` | Bornes proposées ; limites administratives officielles IGN/GADM | `FR-WE-02`, `FR-DA-22` (rejet de localités frontalières) | Mainteneur | Agronome / géomaticien | `open` | Source cartographique attendue | Avant Phase 4 |
| `DE-2` | Seuils agro-climatiques (`7,5° N`, `9,0° N`) et classes SPI (`SPEC-004`) | Scientifique | Seuils `7,5° N` et `9,0° N` ; classes SPI `FR-WE-62` à corriger | Maintenir seuils + corriger SPI selon McKee et al. (1993) ; réviser seuils | `FR-WE-03`, `FR-WE-30..31`, `FR-WE-62`, `FR-MA-46` | Mainteneur | Expert climat / agronome | `open` | Référence scientifique attendue | Avant Phase 4 |
| `DE-3` | Référentiel des cultures et poids des contenants | Métier | Choisir une source unique (FAO ou INSAE) | FAO ; INSAE Bénin ; table mixte versionnée avec provenance par ligne | `FR-DA-31`, `FR-DA-34`, `FR-MA-06`, `FR-MA-08` | Mainteneur | Agronome / statisticien agricole | `open` | Table versionnée attendue | Avant Phase 3 |
| `DE-4` | Format et priorité de configuration du carburant | Métier / Technique | `fuel.toml` (`price_xof_l`, `updated_on`), priorité argument > env > fichier, sans repli (`SPEC-003`) | `fuel.toml` ; `fuel.json` ; variable env seule | `FR-MA-34`, `FR-MA-35`, sécurité (plus de lecture GitHub à l'exécution) | Mainteneur | Planificateur logistique | `proposed` | Schéma à figer avant Phase 5 | Avant Phase 5 |
| `DE-5` | Coefficients de perte de qualité par culture | Scientifique / Métier | Valeurs historiques v1.2.2 à revalider | Conserver valeurs v1.2.2 avec avertissement ; recalibrer avec spécialiste post-récolte | `FR-MA-36`, `FR-MA-37`, coût logistique UC-5 | Mainteneur | Spécialiste post-récolte | `open` | Preuve/source post-récolte attendue | Avant Phase 5 |
| `DE-6` | Pondération prévision / Markov de la probabilité de pluie | Scientifique | 70 % prévision / 30 % Markov | Conserver 70/30 documenté ; recalibrer par horizon J+1..J+7 | `FR-WE-66`, `FR-MA-39` | Mainteneur | Expert climat / agronome | `open` | Justification attendue | Avant Phase 4 |
| `DE-7` | Paramètres de stockage et de portefeuille | Métier / Économique | `3 200 XOF/t/mois`, `1,5 %`, `0,04`, `0,7` à justifier ou remplacer | Paramètres obligatoires sans défaut ; défauts documentés dans `kadi.market.defaults` | `FR-MA-43`, `FR-MA-45`, `FR-MA-48`, `UC-4` | Mainteneur | Expert économique / coopérative | `open` | Calibration locale attendue | Avant Phase 5 |

---

## 3. Questions utilisateur ouvertes (`QU-1` à `QU-5`)

| ID | Sujet | Type | Proposition actuelle | Options | Impact | Décideur | Expert / rôle consulté | Statut | Preuve | Échéance |
|---|---|---|---|---|---|---|---|---|---|---|
| `QU-1` | Format imprimable pour la fiche de localité (UC-6) | Produit / Usage | CSV et JSON uniquement en v2.0.0 | CSV + JSON ; ajouter HTML/PDF ou Markdown imprimable | `FR-X-05`, `UC-6`, dépendances | Mainteneur | Conseiller de terrain | `open` | Consultation non réalisée | Avant Phase 4 |
| `QU-2` | Refus de décision faute de prix réel (UC-4) | Produit / Sûreté | Refus explicite (`SourceUnavailableError` / `DataError`), aucune estimation silencieuse | Maintenir refus strict ; autoriser mode estimé explicite | `CC-01`, `FR-MA-04`, `UC-4` | Mainteneur | Responsable de coopérative | `open` | Consultation non réalisée | Avant Phase 5 |
| `QU-3` | Origine des facteurs routiers et pertes qualité (UC-5) | Métier / Usage | Valeurs de référence par défaut surchargeables par argument (`FR-MA-37`) | Défauts surchargeables ; saisie obligatoire par le planificateur | `FR-MA-36`, `FR-MA-37`, `UC-5` | Mainteneur | Planificateur logistique | `open` | Consultation non réalisée | Avant Phase 5 |
| `QU-4` | Public autorisé pour le mode simulation (UC-8) | Produit / Sûreté | Accessible via `simulated=True` explicite sur les façades | Argument public documenté ; module séparé réservé formation/démos | `CC-05`, `FR-WE-73`, `FR-MA-05`, `UC-8` | Mainteneur | Formateur et mainteneur | `open` | Consultation non réalisée | Avant Phase 4 |
| `QU-5` | UC dédié à la mise à jour des tables de référence | Maintenance / Produit | Hors UC-1..UC-10 pour l'instant | Ajouter `UC-11` dédié ; gérer via procédure de contribution/DC | Maintenance `crops`, `markets`, contenants (`DE-3`) | Mainteneur | Mainteneur et agronome | `open` | Consultation non réalisée | Avant Phase 3 |

