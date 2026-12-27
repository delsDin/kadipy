# 09 - Matrice exigences / tests / couverture

> **Suivi d'exécution :** Fusionné dans `refactor/v2.0.0` ([PR #346](https://github.com/delsDin/kadipy/pull/346), SHA `f2cb35115e8904cbc38c247f83c247dbf0c263e0`). L'audit initial a été exécuté sur `refactor/v2.0.0` au SHA complet `6279dceb54d4ad914630bf0c33037b8c298615ac` (`6279dce`, fusion de la PR #345) depuis la branche `docs/phase3-requirements-tests-coverage-audit`. Livrables produits : `docs/audit/specifications/traceability-matrix.csv` (preuves localisables `fichier::test_name`, statuts harmonisés sur les 81 exigences du périmètre audité : 63 vérifiées en CI bloquante, 9 partielles sous portes ouvertes/multi-phases, 3 `à clarifier`, et 6 exigences du périmètre audité restant au statut `test à concevoir` en raison de dépendances fonctionnelles ou de cas d'usage prévus dans les phases ultérieures ; 95 lignes `kadi.weather`/`kadi.market` hors périmètre intactes) et `docs/audit/phase-3/requirements-tests-coverage-report.md`. À la suite de cet audit, la [PR #347](https://github.com/delsDin/kadipy/pull/347) (`96bd8a59986be19e837e108417e9b229904e1d4a`) a normalisé les `OSError` dans `kadi/io/__init__.py::_resolve_info_target` et ajouté 3 tests ciblés dans `tests/unit/io/test_dispatch.py`, portant la couverture combinée lignes+branches de `kadi.io` sans `xlrd` de `89,91 %` à `90,40 %` (`90,82 %` lignes seules), strictement au-dessus du seuil de `90,00 %` (actualisation consignée dans `docs/audit/phase-3/requirements-tests-coverage-report.md`).

## 1. Objectif

Établir une traçabilité vérifiable entre les exigences de KadiPy v2.0.0, les cas d’usage, les tests automatisés et les éléments de couverture disponibles.

La matrice doit permettre de répondre, pour chaque exigence, aux questions suivantes :

1. Quelle exigence est concernée et quel est son périmètre normatif ?
2. Quel cas d’usage ou scénario permet de la vérifier ?
3. Quel test automatisé apporte la preuve, et où se trouve-t-il ?
4. Le test a-t-il été exécuté localement, dans la CI bloquante ou dans un job réseau toléré ?
5. Quel résultat et quelle couverture sont effectivement démontrés ?
6. Quelles limites, dépendances ou preuves manquantes empêchent une validation complète ?

La matrice est un outil d’audit et de décision. Elle ne doit pas transformer une absence de preuve en preuve positive, ni confondre couverture du code et satisfaction des exigences.

## 2. Périmètre

### Inclus

- Les exigences de la Phase 3 « I/O + processing » de KadiPy v2.0.0.
- Les identifiants d’exigence et les liens normatifs vers les cas d’usage.
- Les tests unitaires et d’intégration pertinents, avec leurs chemins exacts.
- Les résultats des contrôles CI associés à un SHA précis.
- Les métriques de couverture disponibles et leur périmètre de calcul.
- Les exigences partiellement vérifiées, non vérifiées ou nécessitant une clarification.
- La cohérence entre la matrice, les rapports d’audit et les plans de travail de la Phase 3.

### Exclus

- Toute modification du comportement de production qui ne serait pas nécessaire à la correction d’une preuve manquante ou erronée.
- La réouverture implicite de décisions déjà ratifiées dans les ADR.
- La modification des exigences ou de leur rattachement normatif pour faire artificiellement augmenter le taux de validation.
- La clôture de G4/DE-3 ou QU-5 sans preuve et décision dédiées.
- Les travaux des Phases 4 et 5.
- Toute modification de `tests/reference/`, notamment des fixtures et oracles de référence protégés.
- Toute modification des composants protégés ou préservés : `kadi/_legacy/`, `kadi.exceptions` et `kadi/_sources/`, sauf décision distincte et explicite.

## 3. Sources de vérité à examiner

Avant toute modification, relire les versions présentes sur la branche cible des éléments suivants :

- `docs/audit/specifications/traceability-matrix.csv` : matrice canonique de traçabilité.
- Les spécifications et registres d’exigences de la Phase 3.
- Les cas d’usage et leurs critères d’acceptation.
- Les rapports d’audit de la Phase 3, notamment le rapport T12 s’il est toujours applicable.
- Les ADR applicables, en particulier celles qui encadrent la compatibilité v2, la sérialisation et le cache.
- Les configurations de tests, de couverture et les workflows GitHub Actions.
- Les tests effectivement présents dans `tests/unit/`, `tests/property/`, `tests/security/`, `tests/integration/io_processing/` et `tests/integration/processing/`.

Les informations issues d’un ancien commit ou d’un ancien rapport doivent être revalidées sur le SHA audité. Ne pas recopier un résultat CI ancien comme preuve du commit courant.

## 4. Principes de traçabilité

### 4.1 Une exigence conserve son identité

- Conserver les identifiants d’exigence existants.
- Préserver les rattachements normatifs existants aux cas d’usage, notamment les valeurs multiples de `use_case_id`.
- Ne pas retirer un cas d’usage du rattachement d’une exigence simplement parce qu’il n’est pas encore testé.
- Ne pas fusionner deux exigences distinctes pour simplifier la matrice.
- Toute modification du texte ou du périmètre d’une exigence doit être justifiée et traçable.

### 4.2 Une preuve doit être localisable

Chaque exigence déclarée vérifiée doit pointer vers au moins un test ou une preuve d’acceptation identifiable :

- chemin du fichier de test ;
- nom exact du test ou identifiant de scénario ;
- exigence et comportement vérifiés ;
- type de test : unitaire, intégration offline, intégration réseau ou autre preuve explicitement documentée ;
- commit/SHA et exécution CI qui confirment le résultat, lorsque la validation CI est exigée.

Une description générale telle que « couvert par les tests » n’est pas une preuve suffisante.

### 4.3 La couverture du code n’est pas la couverture des exigences

Distinguer au minimum :

- **Couverture des exigences** : proportion d’exigences disposant d’une preuve de test adéquate.
- **Couverture des cas d’usage** : proportion des cas d’usage disposant de scénarios et de résultats vérifiables.
- **Couverture du code** : métriques mesurées par l’outil de couverture sur le périmètre réellement exécuté.
- **Couverture des branches** : métrique distincte, uniquement si elle est effectivement activée et publiée.

Un taux global de couverture du code ne démontre pas qu’une exigence métier est satisfaite. Inversement, un test fonctionnel pertinent peut démontrer une exigence même si la couverture globale du dépôt reste inférieure à 100 %.

### 4.4 La preuve CI est attachée à un commit précis

- Associer chaque statut CI à un SHA complet.
- Distinguer les jobs bloquants des jobs non bloquants.
- Ne pas qualifier de « vérifiée en CI » une exigence uniquement testée localement.
- Ne pas considérer un job réseau avec `continue-on-error: true` comme un contrôle bloquant.
- Consigner séparément les échecs dus à une dépendance externe, sans les masquer ni les assimiler à une réussite fonctionnelle.

## 5. Structure attendue de la matrice

Réutiliser le schéma de `traceability-matrix.csv` autant que possible. Ne pas ajouter de colonnes redondantes sans besoin démontré. Vérifier d’abord les colonnes existantes et leur signification.

Les informations suivantes doivent être disponibles dans la matrice ou dans un rapport référencé par celle-ci :

| Information | Contenu attendu |
|---|---|
| Identifiant | ID stable de l’exigence. |
| Exigence | Formulation normative et périmètre vérifiable. |
| Cas d’usage | Identifiants normatifs inchangés. |
| Test(s) | Chemin et nom du ou des tests associés. |
| Type de preuve | Unitaire, intégration offline, réseau ou autre preuve explicitée. |
| Résultat | Réussi, échoué, non exécuté ou partiel, selon les résultats observés. |
| Niveau de validation | Non testé, testé localement, validé par CI bloquante, partiel ou clarification requise, en cohérence avec les statuts déjà utilisés. |
| Référence CI | Workflow/job, URL ou identifiant d’exécution et SHA audité. |
| Couverture code | Métrique disponible et périmètre correspondant, sans l’utiliser comme substitut à une preuve fonctionnelle. |
| Limites | Cas non couverts, dépendances externes, hypothèses et preuves encore attendues. |

Si le CSV ne peut pas accueillir proprement les détails de plusieurs tests ou de plusieurs exécutions CI, conserver une matrice compacte et placer les détails dans un rapport Markdown référencé. Ne pas créer de cellule contenant un historique illisible.

## 6. Déroulement de l’exécution

### Étape 1 - Geler le périmètre audité

- Identifier la branche, le SHA de base et le SHA exact à auditer.
- Vérifier que la branche est bien celle de la refactorisation v2.0.0.
- Délimiter les exigences relevant de la Phase 3.
- Relever les exigences explicitement hors périmètre ou encore ouvertes.
- Noter les décisions ADR applicables.

**Livrable intermédiaire :** périmètre d’audit daté et associé à un SHA.

### Étape 2 - Inventorier les exigences

- Lire toutes les lignes pertinentes de la matrice canonique.
- Vérifier l’unicité et la stabilité des identifiants.
- Contrôler la cohérence des champs obligatoires.
- Préserver les rattachements `use_case_id` normatifs.
- Identifier les exigences sans cas d’usage, sans test, avec preuve partielle ou avec statut ambigu.
- Signaler les doublons, contradictions et formulations non vérifiables sans les corriger silencieusement.

**Livrable intermédiaire :** inventaire des exigences et liste des anomalies de traçabilité.

### Étape 3 - Inventorier les tests

- Parcourir les tests unitaires et d’intégration de la Phase 3.
- Relever le chemin et le nom exact de chaque test pertinent.
- Associer chaque test aux comportements réellement vérifiés, pas seulement au module dans lequel il se trouve.
- Identifier les tests qui couvrent plusieurs exigences et les exigences qui nécessitent plusieurs tests.
- Distinguer les tests déterministes offline des tests qui dépendent d’un service externe.
- Vérifier que les tests de référence lisent les fixtures/oracles sans les modifier.

**Livrable intermédiaire :** inventaire test → exigence → cas d’usage.

### Étape 4 - Évaluer la qualité des preuves

Pour chaque association exigence/test :

- vérifier que les assertions portent sur le comportement attendu ;
- confirmer que les cas nominaux, limites et erreurs pertinents sont couverts ;
- vérifier que le test échouerait si le comportement exigé était absent ou incorrect ;
- repérer les tests trop indirects, trop permissifs ou dépendants d’un état externe ;
- marquer comme partielle toute preuve qui ne couvre qu’une portion de l’exigence.

Une simple exécution sans assertion pertinente ne suffit pas à valider une exigence.

**Livrable intermédiaire :** évaluation argumentée des preuves et des lacunes.

### Étape 5 - Consolider les résultats CI

- Examiner les exécutions GitHub Actions du SHA audité.
- Relever le résultat des jobs bloquants : qualité, contrats d’import, tests ciblés, Ruff, mypy et intégration offline, selon le workflow applicable.
- Vérifier les matrices Python réellement configurées.
- Consigner séparément les jobs réseau tolérés.
- Pour chaque échec réseau, conserver le nom du test, le résultat, le contexte d’exécution et les indices présents dans les logs ; ne pas attribuer une cause exclusive sans preuve suffisante.
- Vérifier que le rapport cité correspond bien au commit mentionné.

Dans la configuration connue de la Phase 3, le job `offline-integration` est bloquant et doit exécuter les suites offline prévues avec l’exclusion des tests marqués `network`. Le job réseau réel reste séparé et toléré par `continue-on-error: true`. Toute évolution de cette configuration doit être vérifiée dans le workflow effectivement présent sur la branche.

**Livrable intermédiaire :** tableau des résultats CI par SHA et par job.

### Étape 6 - Consolider les métriques de couverture

- Identifier l’outil, la configuration et le périmètre réel de collecte.
- Relever les métriques publiées par la CI, notamment les métriques par module si elles sont disponibles.
- Vérifier que les fichiers de couverture correspondent au même SHA et à la même suite de tests que les résultats cités.
- Distinguer couverture lignes et couverture branches si les deux existent.
- Relever les exclusions configurées et leur justification.
- Ne pas modifier un seuil, une exclusion ou le périmètre de collecte dans le seul but d’améliorer le chiffre affiché.
- Ne pas comparer des pourcentages issus de périmètres ou de configurations différents sans le préciser.

La couverture globale connue sur un ancien run ne doit pas être présentée comme la couverture du SHA courant. Toute valeur doit être accompagnée de son commit, de son périmètre et de sa source.

**Livrable intermédiaire :** synthèse des métriques de couverture avec limites d’interprétation.

### Étape 7 - Mettre à jour la matrice

- Corriger uniquement les informations obsolètes ou démontrablement incorrectes.
- Ajouter les liens manquants entre exigences, tests et preuves.
- Conserver les statuts partiels et les exigences nécessitant une clarification.
- Promouvoir une exigence au statut validé uniquement si ses critères d’acceptation sont couverts et si le niveau de preuve requis est disponible.
- Associer le statut CI au SHA exact.
- Ne pas marquer une exigence comme validée sur la seule base d’un taux de couverture global.
- Ne pas modifier les identifiants normatifs ni les rattachements de cas d’usage sans décision explicite.

**Livrable intermédiaire :** matrice corrigée et relisible en diff.

### Étape 8 - Rédiger le rapport de synthèse

Créer ou mettre à jour un rapport d’audit de la Phase 3, par exemple :

`docs/audit/phase-3/requirements-tests-coverage-report.md`

Le rapport doit contenir :

1. le périmètre et le SHA audité ;
2. la méthode et les sources consultées ;
3. le bilan des exigences par statut ;
4. les liens exigences → cas d’usage → tests ;
5. les résultats CI bloquants et non bloquants, séparément ;
6. les métriques de couverture et leur périmètre ;
7. les exigences partiellement couvertes ou non couvertes ;
8. les limites et risques résiduels ;
9. les décisions attendues et les éléments explicitement hors périmètre.

Le rapport ne doit pas déclarer la Phase 3 entièrement terminée si des exigences ou portes de validation restent ouvertes.

### Étape 9 - Vérifier la cohérence documentaire

- Comparer le rapport et le CSV ligne par ligne pour les exigences citées.
- Vérifier que chaque référence de test existe réellement.
- Vérifier que les SHA et résultats CI sont exacts.
- Rechercher les formulations contradictoires entre matrice, rapport et plan de phase.
- Vérifier qu’aucune exigence ouverte n’a été promue par erreur.
- Vérifier que les documents ne prétendent pas que les tests réseau tolérés sont bloquants.
- Vérifier que les métriques de couverture ne sont pas présentées comme une preuve fonctionnelle.

**Livrable intermédiaire :** contrôle de cohérence documentaire validé.

### Étape 10 - Revue finale du diff

- Vérifier `git diff --check`.
- Examiner les modifications du CSV pour détecter toute suppression ou modification injustifiée.
- Confirmer l’absence de modification de `tests/reference/`.
- Confirmer l’absence de changement de code de production non prévu dans le périmètre.
- Vérifier les contrôles qualité et les tests pertinents sur le commit final.
- Faire relire les changements avant toute approbation ou fusion.

## 7. Règles de statut

Utiliser les statuts déjà définis par la matrice. Ne pas introduire de nouveaux libellés sans harmonisation préalable.

Interprétation minimale à respecter :

| Situation constatée | Traitement attendu |
|---|---|
| Aucun test identifié | Non testé / statut équivalent existant. |
| Test écrit mais preuve CI non disponible | Ne pas déclarer vérifié par CI. |
| Test local réussi uniquement | Conserver un statut de validation locale, si la matrice le prévoit. |
| Test pertinent et job CI bloquant réussi sur le SHA audité | Peut être déclaré vérifié en CI, sous réserve de couvrir l’intégralité du critère d’acceptation. |
| Une partie seulement du critère est testée | Partiel, avec description précise de ce qui manque. |
| Exigence ambiguë ou critères insuffisamment définis | `clarification_required` ou statut équivalent existant. |
| Échec d’un job réseau toléré | Consigner le résultat et son impact ; ne pas le convertir en réussite ni en échec d’un contrôle bloquant. |
| Couverture du code élevée sans test ciblant l’exigence | Ne pas valider l’exigence sur cette seule base. |

## 8. Critères d'acceptation

La tâche est terminée lorsque :

- [x] Le périmètre de la Phase 3 est explicite et associé au SHA audité (`6279dceb54d4ad914630bf0c33037b8c298615ac`).
- [x] Chaque exigence du périmètre conserve un identifiant stable (176/176 IDs inchangés).
- [x] Les associations aux cas d'usage restent conformes à la spécification normative (`use_case_id` strictement inchangés).
- [x] Les tests cités existent et leurs noms sont exacts (vérifié automatiquement par AST sur `tests/`).
- [x] Chaque exigence déclarée vérifiée possède une preuve pertinente et localisable (`fichier::test_name` dans `traceability-matrix.csv` et inventaire détaillé dans `docs/audit/phase-3/requirements-tests-coverage-report.md`).
- [x] Les preuves partielles, absentes ou ambiguës sont signalées comme telles (9 partielles, 3 `à clarifier`, et 6 exigences du périmètre audité restant au statut `test à concevoir` en raison de dépendances fonctionnelles ou de cas d'usage prévus dans les phases ultérieures).
- [x] Les résultats CI sont rattachés au SHA exact (`6279dceb54d4ad914630bf0c33037b8c298615ac`, PR #345 `9613edc49294df0123aab3d44541139eb96124ac` / `aaecc97002a10fcee58f088eb2f325329bf88473`, et PR #346 `5f0496d724bd96155a189198229cdc7fb4798c0f` : `Secrets Scan` `52015930651`, `Quality` `52015930710`, `Tests` `52015930655`).
- [x] Les jobs bloquants et les jobs réseau tolérés sont clairement séparés.
- [x] Les métriques de couverture indiquent leur périmètre, leur source et le commit correspondant (`6279dce` lors de la PR #346 : `kadi.core` `91,96 %`, `kadi.io` `89,91 %` combiné sans `xlrd` / `90,27 %` lignes, `kadi.processing` `96,42 %`, global `87,10 %` ; puis actualisées sur `96bd8a5` après la PR #347 : `kadi.io` `90,40 %` combiné / `90,82 %` lignes, global `87,23 %` combiné / `88,10 %` lignes).
- [x] Aucun taux de couverture du code n'est utilisé comme substitut à la validation fonctionnelle.
- [x] La matrice et le rapport sont cohérents (vérification automatisée ligne par ligne).
- [x] Les exigences ouvertes et les portes de validation non résolues restent ouvertes (`G4`/`DE-3`, `QU-5`, `D6`, `SPEC-006`, `kadi.processing` à `in_progress`).
- [x] `tests/reference/` et les composants protégés n'ont pas été modifiés (`git diff kadi/ tests/reference/` vide).
- [x] Le diff final ne contient aucune modification hors périmètre (strictement documentaire ; PR #346 approuvée et fusionnée dans `refactor/v2.0.0` au SHA `f2cb35115e8904cbc38c247f83c247dbf0c263e0`).

## 9. Risques et mesures de prévention

| Risque | Mesure de prévention |
|---|---|
| Validation excessive d’une exigence sur la base d’un test trop indirect | Examiner les assertions et les critères d’acceptation, pas seulement le nom du test. |
| Confusion entre couverture de code et couverture fonctionnelle | Présenter les métriques dans des sections distinctes et maintenir une preuve par exigence. |
| Résultat CI attribué au mauvais commit | Enregistrer le SHA complet pour chaque exécution citée. |
| Job réseau toléré interprété comme bloquant | Afficher séparément le statut et la politique de tolérance du job. |
| Modification involontaire du périmètre normatif | Préserver les ID et `use_case_id`, et demander une décision dédiée pour tout changement. |
| Ancienne métrique réutilisée comme métrique actuelle | Vérifier la date, le SHA, la suite exécutée et le fichier de couverture. |
| Suppression d’une lacune pour obtenir une matrice entièrement verte | Conserver les états partiels et `clarification_required` jusqu’à résolution démontrée. |
| Changement de fixtures de référence pendant l’audit | Maintenir `tests/reference/` en lecture seule. |

## 10. Livrables attendus

1. `docs/audit/specifications/traceability-matrix.csv` mis à jour uniquement si des corrections factuelles sont justifiées.
2. `docs/audit/phase-3/requirements-tests-coverage-report.md`, ou rapport existant équivalent mis à jour.
3. Un inventaire clair des exigences sans preuve complète et des décisions attendues.
4. Les références exactes aux exécutions CI et aux SHA utilisés comme preuves.

Le plan lui-même ne constitue pas une preuve de validation. Les statuts ne seront modifiés qu’après examen des tests, des résultats CI et des métriques réellement disponibles.

## 11. Décision de clôture

La tâche peut être proposée à l’approbation lorsque tous les critères d’acceptation applicables sont satisfaits et que les lacunes restantes sont explicitement documentées.

La clôture de cette tâche ne vaut pas clôture automatique de la Phase 3. En particulier, G4/DE-3, QU-5, les exigences `clarification_required` et les preuves encore partielles conservent leur statut jusqu’à résolution indépendante et vérifiable.
