# KadiPy — Inventaire des Issues et Pull Requests ouvertes

| Champ | Valeur |
|---|---|
| Dépôt | [`delsDin/kadipy`](https://github.com/delsDin/kadipy) |
| Date de l'inventaire | 13 décembre 2026 |
| Référence de code | v1.2.2 — commit `5dc02827c2db989b551623ce1624c1959755841d` |
| Éléments recensés | 24 Issues ouvertes et 22 Pull Requests ouvertes |
| Total | **46 éléments** |
| Objet | Préparer la clôture du backlog v1.x et le transfert des éléments utiles vers KadiPy 2.0 |
| Statut | Inventaire préparatoire — aucune Issue ni PR n'a été fermée par cette opération |

> **Périmètre de l'inventaire.** Les éléments ci-dessous étaient ouverts sur GitHub au moment de la consultation. Les labels et descriptions sont rapportés depuis GitHub. Les recommandations de traitement sont des propositions de triage pour la refactorisation, pas des décisions déjà approuvées.

---

## 1. Synthèse

| Catégorie | Nombre | Observation |
|---|---:|---|
| Issues ouvertes | 24 | 21 sont liées à une PR ouverte ; 3 n'ont pas de PR correspondante dans l'inventaire. |
| Pull Requests ouvertes | 22 | 21 sont liées à une Issue ; 1 concerne la mise à jour automatique des prix du carburant. |
| Couples Issue–PR | 21 | Les PR correspondantes portent toutes le label `changes-requested` au moment de l'inventaire. |
| Total | **46** | 24 Issues + 22 PR. |

### Orientation globale proposée

1. **Ne fusionner aucune des 21 PR correctives dans `main` pendant le gel de la v1.2.2.** Les correctifs et leurs tests doivent être évalués pour la v2, puis réimplémentés contre les nouveaux contrats lorsque cela est pertinent.
2. **Reporter les 21 problèmes métier ou de tests liés à une PR** dans la matrice de traçabilité de KadiPy 2.0. Ils sont utiles pour identifier des comportements à ne pas reproduire.
3. **Examiner séparément les Issues #47 et #49**, qui n'ont pas de PR associée : la première décrit un comportement de détection d'encodage ; la seconde demande une possibilité de choisir un emplacement de stockage.
4. **Clôturer l'Issue #282**, qui ne contient que le titre `test` et porte le label `invalid`, après archivage de sa référence.
5. **Examiner la PR #322 hors du runtime de KadiPy** : elle met à jour `config/fuel_prices.json` via une automatisation. La v2 prévoit une configuration locale ou explicite du carburant et exclut la lecture distante à l'exécution. Le workflow et la provenance des données doivent donc être évalués comme outil séparé avant clôture.

---

## 2. Inventaire des 24 Issues ouvertes

Les recommandations suivantes concernent le devenir du problème, indépendamment du devenir de la PR associée.

| Issue | Sujet | Labels GitHub | PR liée | Recommandation préparatoire |
|---:|---|---|---:|---|
| [#295](https://github.com/delsDin/kadipy/issues/295) | Le cache du pipeline sert des données périmées après modification du fichier source local. | `bug`, `kidas`, `verified` | #313 | **REPORTER.** Ajouter un test v2 sur l'invalidation du cache par changement de contenu ou d'empreinte de la source. |
| [#294](https://github.com/delsDin/kadipy/issues/294) | Après un cache hit, l'état interne du pipeline et les rapports ne sont pas synchronisés ; `export()` peut produire un rapport vide. | `bug`, `kidas`, `verified` | #312 | **REPORTER.** Préserver le comportement attendu du rapport lors d'une lecture depuis le cache ; vérifier le contrat de `Pipeline` v2. |
| [#293](https://github.com/delsDin/kadipy/issues/293) | `Validator.check_coords()` lève `TypeError` avec des coordonnées non numériques. | `bug`, `kidas`, `verified` | #311 | **REPORTER.** Ajouter des tests de validation de coordonnées contenant des chaînes invalides. |
| [#292](https://github.com/delsDin/kadipy/issues/292) | `Validator.check_ranges()` lève `TypeError` sur des valeurs non numériques. | `bug`, `kidas`, `verified` | #310 | **REPORTER.** Ajouter des tests de plages numériques sur des colonnes mixtes ; aligner avec `ValidationError`/rapport de validation v2. |
| [#291](https://github.com/delsDin/kadipy/issues/291) | `Normalizer.convert_currency()` est sensible à la casse des codes de devise et aux espaces. | `bug`, `kidas`, `verified` | #309 | **REPORTER.** Ajouter des cas de normalisation des codes de devise. Vérifier les taux et conversions autorisés dans les spécifications v2. |
| [#290](https://github.com/delsDin/kadipy/issues/290) | `Normalizer.std_markets()` attribue des coordonnées à des chaînes courtes ou génériques par correspondance partielle. | `bug`, `kidas`, `needs-revision` | #308 | **REPORTER AVEC RÉVISION.** Conserver les exemples de faux positifs ; spécifier une règle de correspondance exacte ou contrôlée pour les marchés. |
| [#289](https://github.com/delsDin/kadipy/issues/289) | `Weather.historical(metric=...)` retourne toutes les colonnes lorsque la métrique est absente ou inconnue. | `bug`, `weather`, `verified` | #307 | **REPORTER.** Ajouter des tests pour les métriques valides, absentes et inconnues ; une valeur invalide ne doit pas déclencher un résultat trompeur. |
| [#288](https://github.com/delsDin/kadipy/issues/288) | `Phenology.gdd()` rejette certains noms de cultures avec espaces et lève `AttributeError` sur `None`. | `bug`, `weather`, `verified` | #306 | **REPORTER.** Couvrir la normalisation des noms de cultures et la validation des arguments dans le contrat météo v2. |
| [#287](https://github.com/delsDin/kadipy/issues/287) | `Risk.rain_prob()` accepte `days <= 0`, ce qui produit un comportement incorrect avec `head(days)`. | `bug`, `weather`, `verified` | #305 | **REPORTER.** Ajouter un test de validation des horizons ; les valeurs nulles, négatives ou non entières doivent être rejetées. |
| [#286](https://github.com/delsDin/kadipy/issues/286) | `Market.seasonality()` calcule les indices sans normaliser les prix vers XOF/kg. | `bug`, `market`, `verified` | #304 | **REPORTER.** Réutiliser le contrat canonique des prix en XOF/kg prévu pour le module Market et tester les conversions. |
| [#285](https://github.com/delsDin/kadipy/issues/285) | `Advisor._get_price()` et `arbitrage()` ne normalisent pas les prix vers XOF/kg. | `bug`, `market`, `verified` | #303 | **REPORTER.** Ajouter des tests d'arbitrage avec plusieurs unités ; vérifier que le calcul ne dépend pas de l'unité brute reçue. |
| [#284](https://github.com/delsDin/kadipy/issues/284) | `Pricing.fill_gaps()` interpole des lacunes jusqu'à deux fois `max_gap`. | `bug`, `market`, `verified` | #302 | **REPORTER.** Préserver une limite stricte des lacunes interpolées et vérifier les valeurs manquantes en début/fin de série. |
| [#282](https://github.com/delsDin/kadipy/issues/282) | Issue intitulée uniquement `test`, sans description exploitable. | `invalid` | — | **ABANDONNER.** Archiver le lien et fermer comme invalide ; aucun besoin v2 identifiable dans le contenu. |
| [#192](https://github.com/delsDin/kadipy/issues/192) | Le décorateur `@responses.activate` appliqué à une classe désactive silencieusement trois tests de cache WFP. | `market`, `testing`, `needs-revision` | #281 | **REPORTER LE PRINCIPE.** Ne pas reprendre les anciens tests tels quels ; reconstruire les tests d'intégration autour du client et du cache v2. |
| [#178](https://github.com/delsDin/kadipy/issues/178) | `drop_outliers(method='zscore')` peut supprimer toutes les lignes d'une colonne constante ou presque constante. | `bug`, `kidas`, `needs-revision` | #280 | **REPORTER AVEC RÉVISION.** Ajouter des propriétés pour les colonnes constantes, quasi constantes et à faible effectif ; vérifier le contrat de `drop_outliers`. |
| [#251](https://github.com/delsDin/kadipy/issues/251) | CHIRPS accepte un pixel sans observation valide comme une mesure de pluie. | `bug`, `weather`, `verified` | #276 | **REPORTER.** Ajouter des tests `nodata`, `NaN`, infini et valeurs négatives ; ne jamais transformer une absence de mesure en pluie nulle. |
| [#260](https://github.com/delsDin/kadipy/issues/260) | `rain_prob` étiquette la prévision du jour comme celle de demain. | `bug`, `weather`, `needs-revision` | #275 | **REPORTER AVEC RÉVISION.** Spécifier précisément la date de référence, le fuseau horaire et le premier jour de l'horizon prévisionnel. |
| [#250](https://github.com/delsDin/kadipy/issues/250) | La durée de saison peut associer une cessation d'une année à un début de saison de l'année suivante. | `bug`, `weather`, `verified` | #272 | **REPORTER.** Ajouter des tests aux frontières d'année et vérifier la cohérence onset/cessation/durée. |
| [#252](https://github.com/delsDin/kadipy/issues/252) | Le bilan hydrique associe températures et précipitations par position plutôt que par date. | `bug`, `weather`, `verified` | #269 | **REPORTER.** Exiger un alignement temporel par index et tester les séries dont les dates ou l'ordre diffèrent. |
| [#253](https://github.com/delsDin/kadipy/issues/253) | Le passage par le cache augmente artificiellement l'indice de confiance météo. | `bug`, `weather`, `verified` | #268 | **REPORTER.** Le cache doit préserver la confiance et la provenance reçues, sans les améliorer artificiellement. |
| [#254](https://github.com/delsDin/kadipy/issues/254) | Le cache historique ignore la source de précipitations demandée. | `bug`, `weather`, `verified` | #267 | **REPORTER.** Intégrer la source et le type de requête dans l'identité de cache ; tester l'isolation entre fournisseurs. |
| [#255](https://github.com/delsDin/kadipy/issues/255) | La normalisation météo interpole des lacunes de plus de trois jours. | `bug`, `weather`, `verified` | #266 | **REPORTER.** Reprendre la règle de comblement explicitement documentée et tester les lacunes aux seuils 3 et 4 jours. |
| [#47](https://github.com/delsDin/kadipy/issues/47) | `_sniff_encoding()` utilise `utf-8` lorsque la détection échoue sans avertir l'utilisateur. | `bug`, `invalid`, `kidas` | — | **À EXAMINER / REPORTER SI CONFIRMÉ.** Le thème rejoint la détection d'encodage de `kadi.io`, mais le comportement attendu en cas d'échec doit être spécifié avant clôture. |
| [#49](https://github.com/delsDin/kadipy/issues/49) | Permettre à l'utilisateur d'enregistrer les données dans un fichier ou dossier autre que `./.kadi/`. | `enhancement`, `kidas`, `needs-revision` | — | **À DÉCIDER.** Comparer au modèle `Settings`, au cache et aux chemins explicites de `kadi.io`. Créer une exigence v2 si le besoin dépasse les fonctionnalités déjà prévues. |

---

## 3. Inventaire des 22 Pull Requests ouvertes

Les 21 premières PR correctives référencent chacune une Issue de l'inventaire. Leur label `changes-requested` indique qu'une révision était demandée au moment de la consultation ; elles ne sont donc pas considérées comme prêtes à fusionner.

| PR | Sujet | Issue liée | Labels GitHub | Recommandation préparatoire |
|---:|---|---:|---|---|
| [#322](https://github.com/delsDin/kadipy/pull/322) | Mise à jour automatique des prix des carburants via le workflow et `config/fuel_prices.json`. | — | `data`, `automated` | **EXAMINER HORS RUNTIME.** Ne pas fusionner dans le cadre du gel v1.2.2. Examiner le workflow, la source GlobalPetrolPrices et la provenance des données ; déplacer vers `tools/` ou un dépôt séparé si ce processus est conservé. La v2 ne doit pas effectuer de lecture distante de carburant à l'exécution. |
| [#313](https://github.com/delsDin/kadipy/pull/313) | Invalider le cache Pipeline après modification du fichier source local. | #295 | `bug`, `kidas`, `changes-requested` | **FERMER SANS MERGE APRÈS ARCHIVAGE.** Reporter le comportement et les tests dans `data.pipeline` v2. |
| [#312](https://github.com/delsDin/kadipy/pull/312) | Synchroniser l'état du pipeline lors d'un cache hit. | #294 | `bug`, `kidas`, `changes-requested` | **FERMER SANS MERGE APRÈS ARCHIVAGE.** Reporter le contrat de rapport et d'état du pipeline dans `data.pipeline` v2. |
| [#311](https://github.com/delsDin/kadipy/pull/311) | Gérer les coordonnées non numériques dans `Validator.check_coords`. | #293 | `bug`, `kidas`, `changes-requested` | **FERMER SANS MERGE APRÈS ARCHIVAGE.** Réimplémenter et tester dans `data.validate`. |
| [#310](https://github.com/delsDin/kadipy/pull/310) | Gérer les valeurs non numériques dans `Validator.check_ranges`. | #292 | `bug`, `kidas`, `changes-requested` | **FERMER SANS MERGE APRÈS ARCHIVAGE.** Réimplémenter et tester dans `data.validate`. |
| [#309](https://github.com/delsDin/kadipy/pull/309) | Normaliser la casse des codes de devise dans `Normalizer.convert_currency`. | #291 | `bug`, `kidas`, `changes-requested` | **FERMER SANS MERGE APRÈS ARCHIVAGE.** Reporter les tests ; vérifier la liste des devises et la politique de taux explicites v2. |
| [#308](https://github.com/delsDin/kadipy/pull/308) | Éviter les faux positifs dans `Normalizer.std_markets`. | #290 | `bug`, `kidas`, `changes-requested` | **FERMER SANS MERGE APRÈS ARCHIVAGE.** Reporter les exemples négatifs/positifs et redéfinir la stratégie de correspondance des marchés. |
| [#307](https://github.com/delsDin/kadipy/pull/307) | Valider et filtrer strictement `metric` dans `Weather.historical`. | #289 | `bug`, `weather`, `changes-requested` | **FERMER SANS MERGE APRÈS ARCHIVAGE.** Reporter la validation des options dans l'API météo v2. |
| [#306](https://github.com/delsDin/kadipy/pull/306) | Normaliser le nom de culture dans `Phenology.gdd`. | #288 | `bug`, `weather`, `changes-requested` | **FERMER SANS MERGE APRÈS ARCHIVAGE.** Réutiliser le référentiel `data.crops` et le contrat de validation v2. |
| [#305](https://github.com/delsDin/kadipy/pull/305) | Valider le paramètre `days` dans `Risk.rain_prob`. | #287 | `bug`, `weather`, `changes-requested` | **FERMER SANS MERGE APRÈS ARCHIVAGE.** Reporter les cas limites dans les tests de l'horizon de prévision. |
| [#304](https://github.com/delsDin/kadipy/pull/304) | Normaliser les prix en XOF/kg dans `Market.seasonality`. | #286 | `bug`, `market`, `changes-requested` | **FERMER SANS MERGE APRÈS ARCHIVAGE.** Reporter les tests de conversion dans `market.prices`. |
| [#303](https://github.com/delsDin/kadipy/pull/303) | Normaliser les prix en XOF/kg dans `Advisor._get_price` et `arbitrage`. | #285 | `bug`, `market`, `changes-requested` | **FERMER SANS MERGE APRÈS ARCHIVAGE.** Reporter les tests d'arbitrage multi-unités dans `market.advice`. |
| [#302](https://github.com/delsDin/kadipy/pull/302) | Limiter `fill_gaps` à la longueur réelle `max_gap` des lacunes. | #284 | `bug`, `market`, `changes-requested` | **FERMER SANS MERGE APRÈS ARCHIVAGE.** Reporter les tests de lacunes dans `market.prices`. |
| [#281](https://github.com/delsDin/kadipy/pull/281) | Réactiver les tests du client WFP avec cache et couvrir `WFPClient.prices`. | #192 | `market`, `changes-requested` | **FERMER SANS MERGE APRÈS ARCHIVAGE.** Réécrire les tests contre le client WFP et le cache uniques de la v2 ; ne pas reprendre les anciens doubles clients. |
| [#280](https://github.com/delsDin/kadipy/pull/280) | Préserver les colonnes constantes dans `drop_outliers(method='zscore')`. | #178 | `bug`, `kidas`, `changes-requested` | **FERMER SANS MERGE APRÈS ARCHIVAGE.** Reporter les cas de colonnes constantes/quasi constantes dans les tests de `data.clean`. |
| [#276](https://github.com/delsDin/kadipy/pull/276) | Rejeter les pixels CHIRPS sans observation valide. | #251 | `bug`, `weather`, `changes-requested` | **FERMER SANS MERGE APRÈS ARCHIVAGE.** Reporter les cas `nodata` et l'absence de mesure dans les tests du fournisseur CHIRPS. |
| [#275](https://github.com/delsDin/kadipy/pull/275) | Exclure la date du jour des prévisions de `rain_prob`. | #260 | `bug`, `weather`, `changes-requested` | **FERMER SANS MERGE APRÈS ARCHIVAGE.** Reporter après validation des conventions de date et de fuseau horaire. |
| [#272](https://github.com/delsDin/kadipy/pull/272) | Borner la recherche de Sivakumar à l'année civile demandée. | #250 | `bug`, `weather`, `changes-requested` | **FERMER SANS MERGE APRÈS ARCHIVAGE.** Reporter les tests interannuels et confirmer la règle agronomique retenue. |
| [#269](https://github.com/delsDin/kadipy/pull/269) | Aligner les températures du bilan hydrique par date. | #252 | `bug`, `weather`, `changes-requested` | **FERMER SANS MERGE APRÈS ARCHIVAGE.** Reporter l'invariant d'alignement temporel dans `weather.water`. |
| [#268](https://github.com/delsDin/kadipy/pull/268) | Conserver l'indice de confiance dans le cache météo. | #253 | `bug`, `weather`, `changes-requested` | **FERMER SANS MERGE APRÈS ARCHIVAGE.** Reporter la conservation de `confidence` et de la provenance dans le cache v2. |
| [#267](https://github.com/delsDin/kadipy/pull/267) | Isoler le cache météo par type de requête et source. | #254 | `bug`, `weather`, `changes-requested` | **FERMER SANS MERGE APRÈS ARCHIVAGE.** Reporter l'identité de cache incluant source et portée de requête. |
| [#266](https://github.com/delsDin/kadipy/pull/266) | Limiter l'interpolation météo aux lacunes de trois jours. | #255 | `bug`, `weather`, `changes-requested` | **FERMER SANS MERGE APRÈS ARCHIVAGE.** Reporter les tests de seuil et confirmer la règle d'interpolation de la v2. |

---

## 4. Correspondance Issue–PR

Cette table sert de contrôle pour éviter de clôturer une PR sans retrouver l'Issue qu'elle traite, ou de perdre l'Issue au moment de fermer sa PR.

| Issue | PR | Domaine | Thème à conserver pour la v2 |
|---:|---:|---|---|
| #295 | #313 | Data / pipeline | Invalidation du cache lorsque le fichier source change. |
| #294 | #312 | Data / pipeline | État et rapport cohérents après un cache hit. |
| #293 | #311 | Data / validation | Coordonnées non numériques. |
| #292 | #310 | Data / validation | Valeurs non numériques dans les contrôles de plage. |
| #291 | #309 | Data / normalisation | Codes de devise insensibles à la casse et aux espaces. |
| #290 | #308 | Data / marchés | Éviter les faux positifs de correspondance de marché. |
| #289 | #307 | Weather | Rejet des métriques absentes ou inconnues. |
| #288 | #306 | Weather / cultures | Normalisation et validation des noms de cultures. |
| #287 | #305 | Weather / prévision | Validation de l'horizon en jours. |
| #286 | #304 | Market / prix | Conversion des prix en XOF/kg avant saisonnalité. |
| #285 | #303 | Market / arbitrage | Conversion des prix en XOF/kg avant arbitrage. |
| #284 | #302 | Market / prix | Respect de la longueur maximale des lacunes interpolées. |
| #192 | #281 | Market / tests | Collecte effective des tests et séparation des clients WFP. |
| #178 | #280 | Data / nettoyage | Comportement du z-score pour une colonne constante. |
| #251 | #276 | Weather / CHIRPS | Traitement des pixels sans observation valide. |
| #260 | #275 | Weather / prévision | Définition du premier jour de prévision. |
| #250 | #272 | Weather / saison | Cohérence du calcul de saison aux frontières d'année. |
| #252 | #269 | Weather / bilan hydrique | Alignement des séries par date. |
| #253 | #268 | Weather / cache | Préservation de l'indice de confiance. |
| #254 | #267 | Weather / cache | Séparation des entrées selon la source et le type de requête. |
| #255 | #266 | Weather / données | Limitation de l'interpolation des lacunes. |

Les Issues #47, #49 et #282 n'ont pas de PR correspondante parmi les PR ouvertes recensées. La PR #322 n'a pas d'Issue correspondante parmi les Issues ouvertes recensées.

---

## 5. Décision de traitement proposée

### 5.1 Reporter dans KadiPy 2.0

Les 21 couples Issue–PR doivent alimenter au minimum l'un des éléments suivants :

- une exigence fonctionnelle `FR-*` si le comportement attendu relève de l'API ou du produit ;
- une exigence transverse `CC-*` si le comportement concerne plusieurs modules ;
- un cas d'utilisation `UC-*` si le problème affecte un scénario de bout en bout ;
- un test unitaire, de propriété, d'intégration ou de système ;
- un test de caractérisation lorsqu'une comparaison avec la v1.2.2 est pertinente.

Le report ne signifie pas que le code des PR sera copié. Les correctifs doivent être réévalués et implémentés selon l'architecture et les contrats de KadiPy 2.0.

### 5.2 Examiner avant clôture

| Élément | Question à résoudre | Décision après examen |
|---|---|---|
| Issue #47 | En cas d'échec de détection d'encodage, faut-il lever une erreur, émettre un avertissement ou accepter un encodage explicitement choisi ? | Reporter dans FR-IO-02/FR-IO-06 si le comportement est confirmé ; sinon abandonner. |
| Issue #49 | Le besoin de choisir un répertoire concerne-t-il le cache, les données utilisateur ou les fichiers de sortie ? | Créer une exigence distincte si nécessaire ; ne pas confondre chemins de sortie et emplacement du cache. |
| PR #322 | L'automatisation de collecte et la source de prix peuvent-elles être maintenues hors du fonctionnement de la bibliothèque ? | Déplacer vers `tools/` ou un dépôt séparé si elle est conservée ; documenter source, date et validation des données. |

### 5.3 Abandonner

- Issue #282 : absence de description et label `invalid` ; aucun besoin exploitable identifié.
- Toute demande dont le besoin est explicitement remplacé par une exigence v2 ou qui ne relève plus du périmètre doit être clôturée avec un motif précis et un lien vers la spécification de remplacement, le cas échéant.

---

## 6. Procédure de clôture recommandée

La clôture ne doit commencer qu'après validation de cet inventaire et sauvegarde de ses informations dans le dépôt.

1. Ajouter ce document au dépôt sous `docs/audit/open-issues-and-prs.md`.
2. Compléter la colonne de décision avec une approbation explicite : `reporter`, `abandonner` ou `outil externe`.
3. Créer les tâches v2 correspondantes dans GitHub Projects ou les relier aux exigences déjà définies.
4. Fermer les 21 PR correctives sans fusion, en expliquant qu'elles sont archivées dans le cadre de la réécriture v2 et en citant l'Issue/les exigences de remplacement.
5. Fermer ensuite les Issues associées, avec un commentaire pointant vers le document d'inventaire et le ticket ou l'exigence v2.
6. Fermer #282 comme invalide après archivage.
7. Traiter #47 et #49 après décision ; ne pas les fermer automatiquement.
8. Traiter #322 séparément après examen de son workflow et de ses données.
9. Relancer la recherche GitHub `is:open` pour confirmer l'état final et consigner le résultat.

### Modèle de commentaire pour une PR corrective

```text
This pull request is being closed as part of the KadiPy 2.0 architectural rewrite.
Its proposed behavior and relevant test cases have been recorded in the KadiPy 2.0 audit inventory and will be reassessed against the new architecture.
No changes are being merged into the v1.2.2 baseline.
Related issue: #<issue-number>
```

### Modèle de commentaire pour une Issue reportée

```text
This issue is being closed as part of the KadiPy 2.0 backlog reset.
The reported behavior has been recorded for reassessment against the KadiPy 2.0 requirements and tests.
This closure does not mean that the behavior is considered fixed in v1.2.2.
Tracking reference: docs/audit/open-issues-and-prs.md
KadiPy 2.0 requirement/test: <reference-to-be-added>
```

---

## 7. Contrôles avant de considérer l'inventaire terminé

- [ ] Les 24 Issues sont archivées avec leur numéro, leur titre, leurs labels et leur lien.
- [ ] Les 22 PR sont archivées avec leur numéro, leur titre, leurs labels et leur lien.
- [ ] Les 21 correspondances Issue–PR sont vérifiées.
- [ ] Les propositions à reporter sont reliées aux exigences et tests de la v2.
- [ ] Les Issues #47 et #49 ont reçu une décision explicite.
- [ ] La PR #322 a reçu une décision explicite sur son éventuel transfert vers un outil externe.
- [ ] L'Issue #282 est documentée comme invalide.
- [ ] Aucun élément n'a été fermé avant l'archivage et la décision de traitement.
- [ ] Après clôture, une recherche GitHub confirme le nombre d'Issues et PR encore ouvertes.

---

## 8. Source et limites de l'inventaire

- Source : dépôt GitHub [`delsDin/kadipy`](https://github.com/delsDin/kadipy), recherche des Issues ouvertes et des Pull Requests ouvertes.
- Les titres, liens, labels et descriptions résumées proviennent des éléments GitHub consultés le 13 décembre 2026.
- Les recommandations `REPORTER`, `ABANDONNER` et `À EXAMINER` sont des propositions de triage formulées pour préparer KadiPy 2.0.
- Le statut `changes-requested` des PR est rapporté tel qu'affiché par GitHub lors de la consultation ; il ne constitue pas une validation de la correction proposée.
- Cet inventaire ne prouve pas que les bugs sont encore présents dans la v1.2.2 : il archive les problèmes rapportés et les propositions de correctif en attente. La validation de l'état réel du code relève des tests de caractérisation de la Phase 0.

---

**Fin de l'inventaire — KadiPy v1.x vers KadiPy 2.0**
