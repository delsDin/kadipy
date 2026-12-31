# Demandes de changement (Change Requests) - KadiPy 2.0.0

Ce dossier regroupe les demandes de changement formelles (`CR-NNNN`) soumises au mainteneur avant toute modification significative portant sur l'architecture, l'API publique, les exigences, les formules scientifiques, les oracles de référence, les dépendances ou la sécurité (conformément à `AGENTS.md` section 4 et `.agents/rules/rule.md` section 12).

## Quand ouvrir une demande de changement ?

Une demande de changement est requise avant implémentation pour :

- toute modification ou création d'interface publique (signatures, noms de modules/classes/fonctions, valeurs par défaut, types de retour) ;
- toute modification d'une exigence approuvée (`FR-*`, `CC-*`) ou d'un cas d'utilisation (`UC-*`) ;
- toute modification d'une formule scientifique, d'un seuil, d'un paramètre métier ou d'un oracle de référence (`tests/reference/`) ;
- tout ajout, suppression ou changement majeur de dépendance ou d'outil CI ;
- toute dérogation temporaire à une règle qualité ou de sécurité.

Si le changement porte sur une décision d'architecture structurante ou remplace un ADR existant, créer également un ADR à partir de [docs/adr/ADR-template.md](../adr/ADR-template.md).

## Procédure

1. Copier [change-request-template.md](./change-request-template.md) sous le nom `CR-NNNN-titre-en-kebab-case.md`.
2. Initialiser le statut à `Draft` puis `Proposed` une fois l'analyse d'impact complétée.
3. Soumettre la demande au mainteneur (`@delsDin`) et attendre l'approbation explicite avant toute implémentation.
4. Une fois le changement implémenté et vérifié, passer le statut à `Implemented` et référencer le commit ou la Pull Request associée.

## Registre des demandes de changement

| ID | Titre | Type | Statut | Date | Décideur |
|---|---|---|---|---|---|
| [`CR-0001` (`DC-WE-01`)](./CR-0001-dc-we-01-benin-adm0-study-area.md) | Remplacer la boîte englobante provisoire du Bénin par le polygone national ADM0 UN SALB / HDX | Exigence / Architecture | `Implemented` (normatif PR #354 `e201b04` ; code T2 PR #355 `34a5960`) | 2026-12-27 | Mainteneur (`@delsDin`) |
| [`CR-0002` (`DC-WE-02`)](./CR-0002-dc-we-02-agroclimatic-zoning-transitional.md) | Introduire le régime agroclimatique `transitional` pour la zone `centre` | Exigence / Scientifique | `Approved` (normatif PR #354 `e201b04` ; `Location` T2 implémentée PR #355 `34a5960` ; `season` T5 en attente) | 2026-12-27 | Mainteneur (`@delsDin`) |
| [`CR-0003` (`DC-WE-05`)](./CR-0003-dc-we-05-missing-precipitation-nan.md) | Conserver les précipitations manquantes à `NaN` sans comblement par zéro (`FR-WE-21`) | Exigence / Scientifique | `Implemented` (normatif PR #357 `3606709` ; code T3 PR #358 `9a12bc4`) | 2026-12-28 | Mainteneur (`@delsDin`) |
| [`CR-0004` (`DC-WE-06`)](./CR-0004-dc-we-06-fao56-water-stress-balance.md) | Adopter le bilan hydrique journalier FAO-56 Chapitre 8 (`RAW`, `Ks`, `ETa`, demande non satisfaite, percolation profonde), l'amorçage AMC pré-période et le rejet strict des précipitations manquantes (`FR-WE-54`, `FR-WE-56`, `FR-WE-58`, `UC-3`) | Exigence / API publique / Scientifique | `Implemented` (normatif PR #365 `bea7670` ; amendement `1A-i`/`2A`/`3A`/`4A` et code T6 fusionnés PR #364 `bb25898`) | 2026-12-29 | Mainteneur (`@delsDin`) |
| [`CR-0005` (`DC-WE-03`)](./CR-0005-dc-we-03-spi-wmo-mckee-classes.md) | Adopter le SPI stratifié par mois calendaire OMM (`WMO-No. 1090`), les 7 classes de McKee et al. (1993), l'exclusion stricte des mois incomplets et les règles de données manquantes Hurst (`FR-WE-60`, `FR-WE-61`, `FR-WE-62`, `FR-WE-65`, `UC-2`) | Exigence / Scientifique | `Implemented` (normatif PR #367 `02fad73` ; code T7 et durcissement `Option A` fusionnés PR #368 `ce27741`, tête `61947d9`) | 2026-12-30 / 2026-12-31 | Mainteneur (`@delsDin`) |
| [`CR-0006` (`DC-WE-04`)](./CR-0006-dc-we-04-isolated-weather-simulation.md) | Isoler la simulation météorologique dans `kadi.weather.simulation.simulated_weather` sans paramètre `simulated` sur `Weather(...)` (`FR-WE-73`, `UC-2`, `UC-8`) | Exigence / API publique / Sûreté | `Implemented` (normatif PR #370 `4b7a2e0` ; code T8 et durcissement post-revue fusionnés PR #371 `055b7b1`, tête `6a83044`) | 2026-12-31 | Mainteneur (`@delsDin`) |
