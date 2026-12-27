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
| [`CR-0001` (`DC-WE-01`)](./CR-0001-dc-we-01-benin-adm0-study-area.md) | Remplacer la boîte englobante provisoire du Bénin par le polygone national ADM0 UN SALB / HDX | Exigence / Architecture | `Approved` (normatif appliqué ; code prévu en T2) | 2026-12-27 | Mainteneur (`@delsDin`) |
| [`CR-0002` (`DC-WE-02`)](./CR-0002-dc-we-02-agroclimatic-zoning-transitional.md) | Introduire le régime agroclimatique `transitional` pour la zone `centre` | Exigence / Scientifique | `Approved` (normatif appliqué ; code prévu en T2/T5) | 2026-12-27 | Mainteneur (`@delsDin`) |
