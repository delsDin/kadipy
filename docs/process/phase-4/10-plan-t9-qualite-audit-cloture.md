# T9 - Qualité, audit et clôture de `kadi.weather`

## 1. Informations générales

| Élément | Valeur |
|---|---|
| Projet | KadiPy v2.0.0 |
| Phase | Phase 4 - Weather |
| Lot | T9 |
| Intitulé | Qualité, audit et clôture de `kadi.weather` |
| Branche cible | `refactor/v2.0.0` |
| Branches de travail | PR 1 `docs/phase4-t9-audit-and-legacy-inventory` (audit `T9.0` à `T9.6` sans suppression) ; PR 2 `refactor/phase4-t9-legacy-retirement` (retrait legacy `T9.6`, `mutmut`/`interrogate` `3B`, docs `4A`, `T9.7` CI) ; PR 3 `docs/phase4-t9-closure-decision` (synchronisation `T9.8`, registre `quality_validated` et décision `T9.9`) |
| Lots précédents | T0 à T8 fusionnés et clôturés dans `refactor/v2.0.0` (PR #372 `1106f696790ec5a8196ceb2dd659d4af04361101`) |
| Dépendances préalables | T0 à T8 clôturés ; PR #372 fusionnée le `2026-12-31T15:50:28Z` (`1106f696790ec5a8196ceb2dd659d4af04361101`) ; `CR-0005` / `DC-WE-03` et `CR-0006` / `DC-WE-04` appliquées et implémentées |
| Statut actuel | En cours : PR 1 (`T9.0` à `T9.6` audit et inventaire legacy) exécutée sur `1106f69` selon arbitrages mainteneur `1A+1C-1`, `2A`, `3B`, `4A`, `5A` |
| Périmètre | Audit final de `kadi.weather`, qualité (`ruff`, `mypy --strict`, `import-linter`, `interrogate`, `mutmut`), dépendances legacy, traçabilité et décision de clôture |

## 2. Objet

T9 constitue la dernière étape de consolidation de la migration
`kadi.weather` vers l'architecture v2.0.0. Elle vise à vérifier la
cohérence technique, contractuelle, documentaire et opérationnelle de
l'ensemble du domaine Weather, à traiter les dépendances résiduelles
vers l'ancienne architecture, puis à statuer explicitement sur la
clôture du chantier.

T9 n'est pas une phase de développement fonctionnel supplémentaire.
Toute correction découverte pendant l'audit doit être limitée,
justifiée, testée et tracée. Une évolution fonctionnelle ou une
modification de contrat non prévue doit faire l'objet d'une décision
formelle distincte avant implémentation.

## 3. Objectifs

-   Vérifier que les exigences et décisions approuvées pour
    `kadi.weather` sont effectivement implémentées.
-   Auditer les contrats publics, les imports, les dépendances internes
    et les frontières entre modules.
-   Vérifier les comportements réels et simulés, la provenance des
    données et l'absence de fallback implicite.
-   Identifier toutes les dépendances restantes vers les anciens modules
    Weather.
-   Déterminer, sur preuves, si les anciens modules peuvent être
    supprimés sans régression.
-   Vérifier la qualité du code, les tests, le typage, la documentation
    et les workflows CI.
-   Mettre à jour les matrices de traçabilité et les éléments d'audit
    sans effacer l'historique T0.
-   Prononcer une clôture conditionnelle ou complète, avec réserves
    explicites si nécessaire.

## 4. Conditions d'entrée obligatoires

T9 ne doit commencer qu'après les conditions suivantes :

1.  Le PR de synchronisation documentaire T8 (#372) est fusionné dans
    `refactor/v2.0.0`.
2.  Le commit de fusion et le SHA exact de la branche cible sont
    enregistrés dans le dossier d'audit.
3.  Les décisions normatives CR-0005 / DC-WE-03 et CR-0006 / DC-WE-04
    sont synchronisées avec l'état réel du code.
4.  Les travaux T0 à T8 sont accessibles et leurs preuves de validation
    sont archivées.
5.  La branche de travail est à jour avec `refactor/v2.0.0`.
6.  Aucun changement non lié à T9 n'est introduit dans les PR de cette
    phase.

Si une condition n'est pas satisfaite, T9 reste en attente. Ne pas
compenser une condition manquante par une hypothèse ou une modification
documentaire.

## 5. Périmètre

### Inclus

-   `kadi.weather` et ses modules v2.
-   La façade `Weather` et les objets de résultat associés.
-   Les providers Open-Meteo, CHIRPS et SoilGrids, ainsi que leur
    orchestration.
-   Les traitements hydrologiques, agronomiques et de risque migrés.
-   Le sous-module isolé `kadi.weather.simulation`.
-   Les rapports de localité et les exports CSV/JSON.
-   Les ponts de compatibilité encore autorisés côté `kadi.market`.
-   Les anciens modules `kadi/weather/` et leurs références éventuelles.
-   Les tests unitaires, d'intégration, de propriétés et les contrôles
    qualité.
-   Les contrats, exigences, cas d'utilisation, ADR, CR, DC et matrices
    de traçabilité liés à Weather.

### Exclus

-   La migration complète de `kadi.market` et la clôture de la Phase 5.
-   La modification des décisions métier non approuvées.
-   La calibration empirique des modèles météorologiques ou
    agronomiques.
-   La validation scientifique de paramètres provisoires en l'absence de
    données et d'expertise documentées.
-   La résolution automatique des réserves ouvertes listées à la section
    12.
-   Toute refonte du site vitrine KadiPy, qui reste un chantier séparé.

## 6. Règles d'audit

-   Toute conclusion doit être appuyée par un fichier, un test, un
    résultat CI, une décision ou une preuve externe identifiable.
-   Distinguer explicitement : implémenté, testé localement par
    l'auteur, vérifié en CI, validé scientifiquement et validé par un
    expert métier.
-   Ne jamais présenter un test déclaré par l'auteur comme un test
    exécuté par l'auditeur.
-   Ne pas assimiler une couverture élevée à une validation scientifique
    ou métier.
-   Ne pas supprimer une ancienne API ou un ancien module avant d'avoir
    recherché et analysé tous ses consommateurs.
-   Ne pas modifier les statuts historiques `t0_status` des matrices.
    Les statuts courants doivent être renseignés séparément.
-   Ne pas transformer une réserve en décision implicite.
-   Ne pas utiliser de fallback silencieux, de simulation implicite ou
    de données synthétiques dans un parcours réel.
-   Conserver les conventions du dépôt : environnement `.kadi_venv`,
    `uv`, pytest, Ruff, mypy strict et structure de tests existante.

## 7. Découpage des travaux

### T9.0 - Gouvernance et gel du périmètre

**Travaux**

-   Vérifier la fusion du PR #372 et relever le SHA exact de la cible.
-   Vérifier que les documents de clôture T8 correspondent au code
    fusionné.
-   Établir la liste des exigences, décisions, cas d'utilisation et
    fichiers concernés.
-   Définir le commit de référence utilisé pour chaque résultat d'audit.
-   Geler le périmètre fonctionnel : aucune nouvelle fonctionnalité sans
    CR approuvée.

**Livrables**

-   Référence de branche et SHA d'audit.
-   Liste de contrôle T9.
-   Tableau des exigences et preuves attendues.

**Critères de sortie**

-   Les conditions d'entrée sont satisfaites.
-   Le périmètre et les références d'audit sont explicites.

### T9.1 - Audit des contrats publics et de l'architecture

**Travaux**

-   Examiner `kadi.weather.__all__` et vérifier que les symboles publics
    correspondent aux décisions approuvées.
-   Vérifier les signatures, annotations, valeurs par défaut, exceptions
    et comportements documentés de `Weather`, `WeatherSeries`,
    `CropGrowthParams`, `LocalityReport` et des fonctions d'export.
-   Confirmer que les symboles de simulation restent exclus de
    `kadi.weather.__all__`.
-   Vérifier que le constructeur `Weather` n'effectue aucun accès
    réseau, lecture de cache persistant ou autre I/O implicite.
-   Vérifier que les responsabilités sont correctement réparties entre
    façade, providers, traitements et rapports.
-   Vérifier l'absence de dépendance circulaire entre `kadi.market` et
    `kadi.weather`.
-   Vérifier que les types et protocoles partagés restent dans les
    emplacements architecturaux approuvés.
-   Contrôler les frontières d'import et les règles import-linter.

**Livrables**

-   Rapport d'audit des API publiques.
-   Graphe ou inventaire des dépendances pertinentes.
-   Liste des écarts, avec sévérité et preuve.

**Critères de sortie**

-   Aucun écart bloquant de contrat ou d'architecture.
-   Les écarts non bloquants sont enregistrés et acceptés explicitement.

### T9.2 - Audit des providers, des données et de la provenance

**Travaux**

-   Vérifier les contrats des providers Open-Meteo, CHIRPS et SoilGrids.
-   Contrôler la validation des coordonnées, dates, CRS, unités, index
    temporels et valeurs manquantes.
-   Vérifier les règles de fusion des sources et les comportements
    lorsque certaines sources sont indisponibles.
-   Confirmer que les données de pluie manquantes ne sont pas imputées à
    `0.0 mm`.
-   Confirmer que `0.0 mm` reste une observation valide de jour sec.
-   Vérifier les règles d'interpolation de température et leurs limites
    documentées.
-   Vérifier la propagation de la provenance, des indicateurs de
    simulation et des métadonnées dans les résultats, rapports et
    exports.
-   Vérifier qu'une indisponibilité réelle ne déclenche jamais
    automatiquement une simulation.
-   Vérifier que les données synthétiques ne peuvent pas être confondues
    avec des observations ou prévisions réelles.

**Livrables**

-   Rapport de conformité des providers et de la provenance.
-   Tableau des cas de données manquantes, invalides et de sources
    indisponibles.
-   Références des tests correspondants.

**Critères de sortie**

-   Aucun mélange non signalé entre données réelles et synthétiques.
-   Aucun fallback implicite.
-   Les comportements dégradés sont conformes aux contrats.

### T9.3 - Audit des traitements et des modèles

**Travaux**

-   Vérifier les traitements hydrologiques, agronomiques et les
    indicateurs de risque couverts par T7.
-   Contrôler les validations d'entrée, les cas limites, les erreurs et
    les conventions numériques.
-   Vérifier les exigences SPI, les classes de sécheresse et
    l'estimation de Hurst conformément aux contrats approuvés.
-   Contrôler la gestion des séries incomplètes, des valeurs non finies
    et des échantillons insuffisants.
-   Vérifier que les paramètres provisoires sont identifiés comme tels
    dans le code et la documentation.
-   Vérifier que les résultats expérimentaux ne sont pas présentés comme
    calibrés ou validés scientifiquement sans preuve.

**Point de vigilance**

La calibration empirique DE-6 demeure ouverte. Tant que les données
appariées, les métriques d'évaluation et l'approbation experte ne sont
pas réunies, conserver `calibrated=False` et `experimental=True`
conformément aux décisions existantes.

**Livrables**

-   Rapport d'audit des traitements.
-   Inventaire des paramètres provisoires et de leur statut.
-   Liste des validations scientifiques encore nécessaires.

**Critères de sortie**

-   Les contrats logiciels sont respectés.
-   Les limites scientifiques et expérimentales sont clairement
    exposées.
-   Aucune affirmation de calibration non justifiée.

### T9.4 - Audit de la simulation isolée

**Travaux**

-   Vérifier que la simulation est accessible uniquement via
    `kadi.weather.simulation` selon le contrat approuvé.
-   Vérifier la signature et le comportement de `simulated_weather`.
-   Vérifier l'utilisation d'un générateur aléatoire local et l'absence
    de modification de l'état aléatoire global.
-   Vérifier la reproductibilité pour une même graine, localisation et
    période.
-   Vérifier le comportement lorsque `seed=None` et la disponibilité de
    la graine résolue dans les métadonnées prévues.
-   Vérifier les bornes physiques, les profils saisonniers par zone et
    les métadonnées de provenance.
-   Vérifier la propagation de `simulated=True` dans les résultats,
    rapports et exports.
-   Vérifier que les tests et exemples de simulation sont clairement
    séparés des scénarios de données réelles.

**Livrables**

-   Rapport de conformité de la simulation.
-   Résultats des tests de reproductibilité et de propagation de
    provenance.

**Critères de sortie**

-   La simulation reste explicitement déclenchée, isolée et
    identifiable.
-   Aucun parcours réel ne dépend implicitement de données synthétiques.

### T9.5 - Audit des cas d'utilisation et des exports

**Travaux**

-   Reprendre les scénarios normatifs des cas d'utilisation UC-2, UC-3,
    UC-5, UC-6 et UC-8.
-   Vérifier les préconditions, entrées, résultats attendus, erreurs et
    effets observables.
-   Vérifier la cohérence entre les exemples documentaires et les API
    réellement disponibles.
-   Vérifier les exports CSV et JSON via `kadi.io.write`.
-   Vérifier la stabilité des noms de colonnes, unités, métadonnées et
    indicateurs de simulation.
-   Vérifier que les rapports ne masquent pas les valeurs absentes ou
    les limites des données.

**Livrables**

-   Matrice cas d'utilisation / exigences / tests / preuves.
-   Rapport de conformité des exports et rapports.

**Critères de sortie**

-   Chaque scénario inclus dans T8 dispose de preuves vérifiables.
-   Aucun exemple documentaire ne repose sur une API inexistante ou un
    comportement non contractuel.

### T9.6 - Audit des dépendances legacy et décision de suppression

**Travaux**

1.  Rechercher les imports directs et indirects des anciens modules
    `kadi/weather/`.
2.  Rechercher les références dans `kadi.market`, les autres packages,
    les tests, les scripts, les exemples et la documentation.
3.  Identifier les consommateurs externes potentiels et les engagements
    de compatibilité documentés.
4.  Vérifier que les fonctionnalités nécessaires sont couvertes par les
    modules v2.
5.  Vérifier que les ponts de compatibilité explicitement conservés sont
    limités et documentés.
6.  Vérifier que la suppression ne détruit pas les exceptions ou
    composants explicitement protégés, notamment `kadi.exceptions`,
    `kadi/_legacy/`, `kadi/_sources/` et `tests/reference/`.
7.  Produire une décision argumentée : suppression autorisée,
    suppression partielle ou maintien temporaire.

**Règle impérative**

Ne pas supprimer les anciens modules sur la seule base de l'absence
d'import dans un test isolé. La décision doit reposer sur une recherche
exhaustive dans le dépôt, les règles d'import, les tests, la
documentation et les contrats de compatibilité.

**Livrables**

-   Inventaire des références legacy.
-   Décision de suppression documentée.
-   Si autorisée, PR de suppression dédiée, avec tests de
    non-régression.

**Critères de sortie**

-   Chaque dépendance résiduelle est supprimée, migrée ou justifiée.
-   Aucun élément protégé n'est supprimé sans autorisation explicite.
-   La suppression éventuelle est isolée dans un changement auditable.

### T9.7 - Qualité logicielle, sécurité et non-régression

**Travaux**

Exécuter les contrôles depuis l'environnement et avec les commandes
canoniques du dépôt :

-   Suite complète de tests unitaires.
-   Tests d'intégration compatibles avec les conditions réseau
    disponibles.
-   Tests de propriétés et tests de non-régression.
-   Ruff.
-   mypy en mode strict.
-   import-linter et contrôles de frontières architecturales.
-   Contrôles de packaging et d'installation.
-   Tests avec et sans dépendances optionnelles, notamment `geo` et
    Excel.
-   Tests offline.
-   Contrôles de sécurité et de secrets via les workflows CI configurés.
-   Vérification des versions Python prises en charge : 3.12, 3.13 et
    3.14.

**Précautions**

-   Distinguer les échecs bloquants des indisponibilités réseau non
    bloquantes prévues par le dépôt.
-   Ne pas ignorer un test en échec sans diagnostic et décision
    documentée.
-   Ne pas modifier les seuils de qualité uniquement pour faire passer
    la CI.
-   Consigner le SHA exact de chaque exécution CI.
-   Ne pas déclarer une validation CI à partir d'une exécution locale.

**Livrables**

-   Rapport de tests et de qualité.
-   Liens ou identifiants des workflows CI.
-   Liste des écarts résiduels et décisions associées.

**Critères de sortie**

-   Tous les contrôles bloquants requis sont verts sur le SHA candidat à
    la clôture.
-   Les échecs non bloquants sont expliqués et acceptés explicitement.
-   Aucun défaut P1 ou P2 non résolu.

### T9.8 - Documentation, traçabilité et audit final

**Travaux**

-   Mettre à jour les exigences, cas d'utilisation, décisions, matrices
    et rapports d'audit selon les preuves T9.
-   Conserver les valeurs historiques `t0_status` sans modification.
-   Mettre à jour uniquement les statuts courants et les références de
    preuve.
-   Vérifier la cohérence entre CR, DC, ADR, exigences, tests et code.
-   Vérifier que les réserves ouvertes restent visibles et attribuées.
-   Documenter les limites connues, les paramètres provisoires et les
    validations externes non réalisées.
-   Préparer un rapport final indiquant le SHA audité, les contrôles
    effectués, les résultats et les réserves.

**Livrables**

-   Matrices de traçabilité actualisées.
-   Rapport final T9.
-   Liste des réserves et actions différées.
-   Proposition de statut final du domaine Weather.

**Critères de sortie**

-   Chaque statut courant est justifié par une preuve.
-   Aucun statut historique n'est réécrit.
-   Les documents ne déclarent pas une validation scientifique, métier
    ou externe qui n'a pas eu lieu.

### T9.9 - Décision de clôture

La clôture doit faire l'objet d'une décision explicite, fondée sur le
rapport final.

Trois résultats sont possibles :

**A. Clôture complète**

Possible uniquement si : - les exigences du périmètre sont vérifiées ; -
les dépendances legacy ont été traitées conformément à la décision
approuvée ; - les contrôles qualité bloquants sont verts ; - les
matrices et documents sont cohérents ; - aucune réserve bloquante ne
subsiste.

**B. Clôture technique avec réserves**

Possible si : - l'implémentation et les contrats logiciels du périmètre
sont vérifiés ; - les contrôles bloquants sont verts ; - les réserves
restantes sont explicitement documentées, non bloquantes pour le
périmètre et assorties d'un suivi ; - aucune validation non réalisée
n'est présentée comme acquise.

**C. Clôture refusée**

Obligatoire en présence : - d'un défaut P1 ou P2 non résolu ; - d'une
exigence critique sans preuve ; - d'une dépendance legacy non comprise
; - d'une régression ou d'un échec CI bloquant ; - d'une incohérence
normative importante ; - d'une simulation ou d'un fallback susceptible
d'être confondu avec un parcours réel.

La décision doit être enregistrée dans un document de clôture et
référencer le SHA exact.

## 8. Livrables attendus

Conformément à l'arbitrage `1C-1` approuvé par le mainteneur (`2026-12-31`), les neuf livrables `T9-L1` à `T9-L9` sont consolidés selon l'organisation documentaire existante sous `docs/audit/phase-4/` et `docs/audit/specifications/` :

| Référence | Livrable | Contenu minimal | Fichier cible validé |
|---|---|---|---|
| `T9-L1` | Rapport d'audit architectural | API, imports, frontières, dépendances | `docs/audit/phase-4/t9-weather-audit-report.md` (§2) |
| `T9-L2` | Rapport providers et données | Sources, validation, fusion, provenance | `docs/audit/phase-4/t9-weather-audit-report.md` (§3) |
| `T9-L3` | Rapport traitements et modèles | Contrats, cas limites, statut expérimental | `docs/audit/phase-4/t9-weather-audit-report.md` (§4) |
| `T9-L4` | Rapport simulation | Isolation, reproductibilité, provenance | `docs/audit/phase-4/t9-weather-audit-report.md` (§5) |
| `T9-L5` | Matrice des cas d'utilisation | UC, exigences, tests, preuves | `docs/audit/phase-4/t9-weather-audit-report.md` (§6) |
| `T9-L6` | Inventaire legacy | Références, consommateurs, décision | `docs/audit/phase-4/t9-legacy-retirement-audit.md` |
| `T9-L7` | Rapport qualité | Tests, typage, lint, docstrings, mutation, sécurité, CI | `docs/audit/phase-4/t9-weather-audit-report.md` (§7, complété en PR 2/PR 3) |
| `T9-L8` | Matrices mises à jour | Statuts courants et preuves, historique `t0_status` préservé | `docs/audit/specifications/traceability-matrix.csv`, `docs/audit/phase-4/weather-requirements-tests-matrix.csv` (PR 3) |
| `T9-L9` | Rapport de clôture | Décision, SHA exact, registre, réserves, suites | `docs/audit/phase-4/t9-closure-decision.md` (PR 3) |

## 9. Critères globaux d'acceptation

- [x] PR #372 fusionné et SHA de référence enregistré (`1106f696790ec5a8196ceb2dd659d4af04361101`).
- [x] API publique conforme aux décisions approuvées (`61` symboles `kadi.weather.__all__`, `16` dataclasses `frozen=True, slots=True`, zéro shim v1 sur `Weather`).
- [x] Constructeur `Weather` sans I/O implicite (`FR-WE-70`, `CC-07`).
- [x] Frontières entre `kadi.market` et `kadi.weather` respectées (`import-linter` `5/5`).
- [x] Providers et provenance audités (`T9.2`).
- [x] Gestion des données manquantes conforme aux contrats (`CR-0003`, `CR-0004`, `CR-0005`).
- [x] SPI, classes de sécheresse et Hurst conformes aux exigences T7 (`T9.3`).
- [x] Simulation isolée, reproductible et explicitement identifiée (`T9.4`).
- [x] UC-2, UC-3, UC-5 (contrat météo), UC-6 et UC-8 (côté météo) vérifiés (`T9.5`).
- [x] Exports CSV/JSON vérifiés (`QU-1-A`, `kadi.io.write`).
- [x] Dépendances legacy inventoriées et décision de suppression documentée (`t9-legacy-retirement-audit.md`, exécution physique en PR 2).
- [x] Suppression physique legacy autorisée exécutée, `mutmut` (`>= 70 %` : `76,34 %` à `83,25 %`) et `interrogate` (`100,0 %`) ajoutés et validés, tests, Ruff, mypy strict et import-linter validés (PR `#374`, `ed5dd17c5e491478e8000ae4103981851cc38007`).
- [x] CI bloquante verte sur le SHA candidat (`19/19` checks `success` sur PR `#374`, tête `d4bb3b60d3ffa3c257904ac18f8028e8fd5b4788`).
- [x] Matrices actualisées sans altérer `t0_status` (PR 3, `docs/phase4-t9-closure-decision`).
- [x] Réserves ouvertes conservées et suivies (`DE-6`, paramètres provisoires INRAB, `G4/DE-3`, `QU-5`, `SPEC-006`, `D7`, consultations externes `pending`).
- [x] Rapport final et décision de clôture approuvés (Option B - Clôture technique avec réserves dans `docs/audit/phase-4/t9-closure-decision.md` et promotion `kadi.weather` -> `quality_validated`).

## 10. Réserves et décisions qui restent ouvertes

T9 ne clôture pas automatiquement les éléments suivants :

| Élément | État à préserver | Traitement dans T9 |
|---|---|---|
| `G4 / DE-3` | Ouvert | Vérifier qu'aucune nomenclature de cultures, unité ou table locale non sourcée n'a été introduite. |
| `QU-5` | Ouvert | Vérifier la gouvernance des tables de référence sans inventer de source officielle. |
| `SPEC-006` | Ouvert | Conserver les points `CC-01`, `CC-02` et `FR-DA-30` ouverts tant qu'une décision formelle ne les clôture pas. |
| `D7 / Phase 5` | Ouvert | Ne pas étendre T9 à la migration complète de `kadi.market`. |
| `DE-6` | Calibration empirique ouverte | Maintenir `calibrated=False` et `experimental=True` tant que les preuves et approbations requises manquent. |
| Consultations externes | Non réalisées tant qu'aucune preuve ne les établit | Ne pas déclarer de validation par agronome, climatologue, conseiller terrain ou formateur sans compte rendu vérifiable. |
| Migration complète de `kadi.market` | Différée | Les ponts nécessaires peuvent être audités, mais la Phase 5 reste distincte. |

Les valeurs agronomiques provisoires, notamment les paramètres de
croissance du sorgho, ne doivent pas être promues au rang de références
validées sans source, version, contexte et approbation documentés.

## 11. Gestion des anomalies

Chaque anomalie détectée doit être enregistrée avec :

-   identifiant ;
-   fichier, symbole ou exigence concerné ;
-   SHA observé ;
-   description reproductible ;
-   preuve ou test ;
-   sévérité P1, P2 ou P3 ;
-   impact sur les contrats et les cas d'utilisation ;
-   correction proposée ;
-   tests de vérification ;
-   décision et responsable.

Une correction qui modifie un contrat ou une décision normative doit
être précédée d'une mise à jour formelle des décisions concernées. Les
corrections indépendantes doivent être isolées autant que possible dans
des PR ciblées.

## 12. Ordre d'exécution recommandé

1.  Vérifier la fusion de #372 et figer le SHA de référence.
2.  Réaliser T9.1 et T9.2 avant toute suppression legacy.
3.  Réaliser T9.3, T9.4 et T9.5.
4.  Réaliser T9.6 et soumettre une décision de suppression avant toute
    suppression physique.
5.  Appliquer les corrections autorisées et exécuter T9.7.
6.  Finaliser T9.8 et faire relire les preuves.
7.  Prononcer la décision T9.9.
8.  Mettre à jour le statut global de `kadi.weather` uniquement après
    décision formelle.

## 13. Hors objectifs et garde-fous

-   Ne pas déclarer `kadi.weather` terminé avant l'audit final et la
    décision de clôture.
-   Ne pas confondre la fin de T8 avec la clôture globale du domaine.
-   Ne pas supprimer les anciens modules avant l'inventaire et la
    décision de T9.6.
-   Ne pas supprimer les composants explicitement protégés.
-   Ne pas fermer G4 / DE-3, QU-5, SPEC-006, D7 ou DE-6 par simple
    synchronisation documentaire.
-   Ne pas annoncer une calibration scientifique ou une validation
    métier sans preuve.
-   Ne pas absorber les travaux de Phase 5 dans T9.
-   Ne pas modifier le calendrier de refactorisation de la bibliothèque
    pour faire avancer le site vitrine.
-   Ne pas fusionner une PR d'audit si les preuves et les statuts
    documentaires ne correspondent pas au code audité.

## 14. Définition de terminé

T9 est terminé lorsque :

1.  tous les audits du périmètre ont été réalisés ;
2.  chaque exigence a un statut courant et une preuve ou une réserve
    explicite ;
3.  les dépendances legacy ont fait l'objet d'une décision documentée
    et, si autorisé, d'une suppression testée ;
4.  les contrôles qualité requis sont verts sur le SHA final ;
5.  les matrices et rapports sont cohérents avec le dépôt ;
6.  les réserves hors périmètre sont préservées ;
7.  une décision formelle de clôture a été enregistrée.

La clôture de T9 ne signifie pas que toutes les réserves scientifiques,
métier ou organisationnelles de KadiPy sont résolues. Elle signifie
uniquement que le périmètre technique `kadi.weather` a été audité et que
son état final est établi sans masquer les travaux différés.
