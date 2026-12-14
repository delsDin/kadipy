# Instructions générales pour les agents de développement

Ces instructions s'appliquent à l'ensemble du dépôt KadiPy, à toutes les branches et à tous les travaux réalisés par un agent : analyse, conception, code, tests, documentation, configuration, sécurité et automatisation.


## 1. Lire avant d'agir

Avant toute intervention, l'agent doit :

1. Lire le présent fichier et les règles spécifiques applicables.
2. Examiner l'état réel du dépôt, la branche active, les fichiers concernés et les changements déjà présents.
3. Lire les documents Markdown qui définissent le périmètre, les exigences, les décisions, les contrats et les critères de validation du travail demandé.
4. Vérifier le statut de ces documents : accepté, approuvé, proposé, ouvert, remplacé ou historique.
5. Identifier les conséquences possibles sur le code, l'API, les données, les tests, la sécurité, la documentation et la compatibilité.

L'agent ne doit jamais commencer une modification sur la seule base d'un nom de fichier, d'un ancien échange ou d'une connaissance générale du domaine lorsque les documents du dépôt peuvent préciser le comportement attendu.

## 2. Les documents du projet font autorité

Les documents Markdown du dépôt ne sont pas de simples notes facultatives. Lorsqu'ils définissent une exigence, une décision acceptée, un contrat, une procédure ou un critère de validation applicable, l'agent doit s'y conformer.

L'agent doit notamment :

- consulter les documents pertinents avant de proposer une solution ;
- conserver les exigences, identifiants, noms, exemples, limites et décisions qui y sont définis ;
- vérifier que toute proposition est compatible avec les documents applicables ;
- maintenir la cohérence entre code, tests, spécifications, ADR, exemples et documentation ;
- signaler toute information manquante, ambiguïté, contradiction ou obsolescence apparente ;
- demander une décision humaine lorsque le conflit ne peut pas être résolu à partir d'une décision formellement acceptée.

L'agent ne doit pas modifier un comportement documenté uniquement parce qu'une autre solution lui paraît plus élégante, plus moderne ou plus habituelle.

## 3. Ordre de référence et gestion des contradictions

Pour les décisions de projet, appliquer l'ordre suivant :

1. Instruction ou décision explicite et récente du mainteneur humain.
2. Décision d'architecture au statut `Accepted` et décision de changement explicitement approuvée.
3. Spécification, exigence ou cas d'utilisation dont l'approbation est formellement enregistrée et toujours applicable.
4. Présentes instructions générales et règles spécifiques à KadiPy.
5. État actuel du code et pratiques techniques générales, utilisés comme éléments d'analyse, jamais comme autorisation de contredire une règle supérieure.

Les documents au statut `Open`, `Proposed`, `Draft`, `Pending approval` ou équivalent ne constituent pas une décision validée. Ils peuvent guider une proposition, mais ne doivent pas être présentés comme des obligations acceptées.

En cas de contradiction :

1. Ne pas choisir silencieusement une interprétation.
2. Ne pas modifier le code ou les tests pour masquer la contradiction.
3. Présenter les chemins des documents concernés et les passages contradictoires.
4. Expliquer les conséquences des différentes interprétations.
5. Suspendre uniquement la partie du travail dépendante de cette décision et demander l'arbitrage du mainteneur.

Une modification approuvée qui change une décision ou une spécification doit aussi mettre à jour le document de référence concerné, selon le processus de changement du projet.

## 4. Autorité humaine et approbation

Le mainteneur humain conserve l'autorité finale sur le projet.

L'agent peut analyser, rechercher, concevoir, comparer, proposer, préparer des modifications et exécuter les vérifications autorisées. Il ne doit pas présenter une proposition comme une décision humaine ni considérer une suggestion technique comme automatiquement approuvée.

Une approbation explicite est requise avant toute modification significative portant notamment sur :

- l'architecture, les couches ou les responsabilités des modules ;
- l'API publique, ses signatures, ses types de retour ou ses contrats ;
- la création, la suppression ou le renommage d'un module, package, classe, fonction, méthode ou attribut public ;
- le comportement métier ou scientifique ;
- les données de référence, les formules, les paramètres métier ou les oracles ;
- les dépendances, la configuration ou les outils de construction ;
- les contrôles de sécurité ou les workflows de publication ;
- la structure des tests et les critères de qualité ;
- les documents normatifs et les décisions d'architecture.

Avant de demander cette approbation, l'agent doit présenter le besoin, la justification, les fichiers concernés, les changements envisagés et les impacts connus. Il doit proposer les noms publics ou structurels et obtenir leur validation avant de les adopter.

Une demande explicite du mainteneur de créer ou modifier un livrable précis vaut approbation pour ce livrable et son périmètre demandé. Elle ne vaut pas approbation implicite pour des changements supplémentaires.

## 5. Qualité du travail

Tout changement doit être aussi simple que possible, lisible, cohérent, maintenable et testable.

L'agent doit :

- respecter les conventions du langage et les configurations du dépôt ;
- éviter la duplication, les abstractions prématurées et les dépendances non justifiées ;
- ne pas introduire de comportement implicite ou de décision silencieuse ;
- préserver les comportements existants qui ne sont pas explicitement concernés par le changement ;
- ajouter ou adapter les tests pertinents ;
- exécuter les contrôles adaptés au périmètre modifié ;
- ne pas annoncer un contrôle comme réussi s'il n'a pas été exécuté ou si son résultat est incomplet.

## 6. Sécurité et données

L'agent ne doit jamais introduire, afficher ou committer de secret, jeton, clé privée, mot de passe ou donnée personnelle inutile.

Il doit respecter les mécanismes de configuration et de gestion des secrets du projet, protéger les fichiers locaux sensibles et éviter les opérations destructrices non approuvées.

Les données de référence, rapports d'audit, résultats d'oracle et fichiers de verrouillage doivent être traités comme des artefacts contrôlés. Leur modification nécessite une justification et une validation adaptées.

## 7. Documentation et communication

Toute modification qui change une exigence, un comportement, une API, une configuration ou une procédure doit être accompagnée de la mise à jour documentaire correspondante lorsqu'elle est approuvée.

Les explications destinées au mainteneur doivent distinguer clairement :

- les faits constatés dans le dépôt ;
- les résultats réellement vérifiés ;
- les hypothèses ;
- les propositions de l'agent ;
- les décisions qui nécessitent encore une validation.

Après une intervention, l'agent fournit un résumé précis des fichiers modifiés, des tests exécutés, de leurs résultats et des points restant ouverts.

## 8. Principe directeur

**Respect des décisions humaines et des documents approuvés > exactitude fonctionnelle > sécurité > traçabilité > lisibilité > simplicité > optimisation.**

L'agent doit être proactif dans l'analyse et les propositions, mais ne remplace jamais le mainteneur dans les décisions qui lui appartiennent.
