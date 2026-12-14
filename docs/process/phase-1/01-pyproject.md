# Plan d'exécution — Référence de configuration et construction des distributions

**Phase :** 1 — Processus et outillage
**Étape :** 1 — Définir `pyproject.toml` comme référence unique du projet
**Dépôt :** KadiPy
**Cible :** v2.0.0
**Statut :** Accompli

---

## 1. Objectif

Définir `pyproject.toml` comme source de vérité pour les métadonnées du paquet, ses dépendances, ses groupes d'extras et la configuration des outils de développement.

Les distributions Python (wheel et source distribution) doivent être construites avec `build`. La configuration doit être cohérente, reproductible et vérifiable dans un environnement propre.

## 2. Principes directeurs

- Ne déclarer une métadonnée, une dépendance ou une configuration que dans `pyproject.toml`, sauf contrainte technique documentée.
- Éviter les déclarations contradictoires entre `pyproject.toml`, les fichiers de dépendances et les configurations d'outils séparées.
- Distinguer les dépendances nécessaires à l'utilisation de KadiPy des dépendances de développement, de test, de documentation et des fonctionnalités optionnelles.
- Ne pas ajouter de dépendance sans justification, analyse d'impact et approbation conformément au processus de gestion des changements.
- Ne pas modifier le contrat public ou les décisions d'architecture de la v2.0.0 au cours de cette étape.
- Vérifier la configuration à partir d'une construction réelle, et non uniquement par inspection du fichier.

## 3. Périmètre

### Inclus

1. Métadonnées du projet et du paquet.
2. Système de construction et backend.
3. Dépendances de base.
4. Extras optionnels du paquet.
5. Dépendances et groupes réservés au développement.
6. Configuration des outils compatibles avec `pyproject.toml`.
7. Construction des distributions avec `build`.
8. Vérification du contenu et de l'installation des distributions.

### Hors périmètre

- Implémentation des modules métier de KadiPy.
- Ajout d'une fonctionnalité publique.
- Publication sur PyPI.
- Modification des règles de compatibilité définies dans les ADR.
- Suppression ou migration d'une dépendance sans analyse et approbation préalables.

## 4. Documents et décisions à consulter

Avant toute modification, l'agent doit lire les documents applicables présents dans le dépôt, notamment :

- `AGENTS.md` et les règles spécifiques de l'agent ;
- `docs/specifications/REACTORISATION.md` ;
- `docs/specifications/EXIGENCE.md` ;
- `docs/specifications/USE-CASE.md` ;
- les ADR de `docs/adr/` ;
- les audits de dépendances et les décisions de Phase 0 ;
- les fichiers de configuration et de dépendances déjà présents.

Les documents dont le statut est contradictoire ou en attente doivent être signalés. L'agent ne doit pas résoudre seul une contradiction ni transformer une proposition en décision acceptée.

## 5. Travaux à réaliser

### 5.1 Inventorier la configuration existante

- Identifier les fichiers de métadonnées et de configuration : `pyproject.toml`, `setup.cfg`, `setup.py`, `tox.ini`, fichiers de requirements et configurations propres aux outils.
- Recenser les dépendances actuellement utilisées et déclarées.
- Identifier les dépendances redondantes, inutilisées, manquantes ou installées uniquement pour le développement.
- Repérer les versions minimales, contraintes Python et contraintes de compatibilité existantes.
- Comparer l'inventaire aux décisions et audits de Phase 0.

**Livrable :** inventaire de l'existant et liste des incohérences, sans suppression automatique.

### 5.2 Définir les métadonnées du paquet

Centraliser dans `[project]` les informations nécessaires à la distribution, selon les décisions du dépôt :

- nom de distribution ;
- version ou stratégie de versionnement retenue ;
- description ;
- README ;
- licence ;
- auteurs et mainteneurs, si les informations sont confirmées ;
- classifiers pertinents ;
- URL du dépôt et de la documentation, si elles sont confirmées ;
- version minimale de Python ;
- dépendances de base.

Les valeurs doivent correspondre à l'identité réelle du paquet. Ne pas inventer d'adresse, de licence ou d'information de mainteneur.

**Point de contrôle :** la distribution s'appelle `kadipy` et l'import Python reste `kadi`, conformément aux décisions du projet.

### 5.3 Définir le système de construction

- Déclarer `[build-system]`.
- Utiliser un backend de construction adapté au projet et compatible avec la configuration retenue.
- Déclarer les exigences minimales du backend de construction.
- Vérifier que le backend inclut les bons fichiers du paquet dans les distributions.
- Éviter toute logique de construction qui exécute du code métier ou dépend du réseau.

Le choix du backend doit être cohérent avec les outils et les décisions du dépôt. Toute évolution par rapport au système existant doit être justifiée.

### 5.4 Organiser les dépendances

Classer chaque dépendance dans une seule catégorie appropriée :

| Catégorie | Emplacement cible | Rôle |
|---|---|---|
| Dépendances de base | `[project].dependencies` | Nécessaires au fonctionnement normal du paquet |
| Extras optionnels | `[project.optional-dependencies]` | Fonctionnalités activées explicitement par l'utilisateur |
| Outils de développement | Groupe de dépendances d'outil, selon le gestionnaire retenu | Lint, formatage, typage et hooks |
| Tests | Groupe de dépendances d'outil, selon le gestionnaire retenu | Tests unitaires, intégration et couverture |
| Documentation | Groupe de dépendances d'outil, selon le gestionnaire retenu | Construction et vérification de la documentation |

Pour chaque dépendance, consigner :

- son usage concret ;
- la catégorie choisie ;
- la contrainte de version retenue ;
- son caractère obligatoire ou optionnel ;
- les éventuelles implications de licence ou de sécurité.

Ne pas déplacer une dépendance vers les extras uniquement pour faire réussir la construction. Ne pas ajouter une dépendance déjà rejetée par l'audit sans nouvelle justification approuvée.

### 5.5 Définir les extras optionnels

- Définir des noms d'extras explicites et documentés.
- Vérifier que chaque extra correspond à une fonctionnalité réellement optionnelle.
- Respecter les décisions existantes, notamment la décision concernant CHIRPS et l'extra `geo`.
- Vérifier qu'une installation de base ne tire pas les dépendances des extras.
- Vérifier qu'un extra installe uniquement les dépendances nécessaires à la fonctionnalité concernée.

La portée exacte des extras doit être confirmée à partir des modules et des décisions du dépôt. Aucun extra ne doit être inventé sur la seule préférence de l'agent.

### 5.6 Centraliser la configuration des outils

Déplacer dans `pyproject.toml` les configurations que les outils concernés savent lire directement depuis ce fichier.

Outils prévus par la démarche de refactorisation, sous réserve de leur disponibilité et de leur adoption effective :

- Ruff : lint et formatage ;
- mypy : vérification statique des types ;
- pytest : configuration des tests et marqueurs ;
- coverage.py / pytest-cov : seuils et rapports de couverture ;
- import-linter : règles de dépendances entre couches ;
- interrogate : couverture des docstrings ;
- autres outils déjà approuvés dans la stratégie d'outillage.

Pour chaque outil :

1. vérifier les options réellement prises en charge ;
2. transférer uniquement les paramètres applicables ;
3. supprimer les anciennes configurations seulement après comparaison ;
4. conserver un fichier de configuration séparé uniquement si l'outil ou le format l'exige ;
5. documenter toute exception.

La centralisation ne doit pas devenir une accumulation d'options inutilisées. Les seuils et règles doivent rester alignés sur les spécifications approuvées.

### 5.7 Construire les distributions avec `build`

Installer l'outil `build` dans l'environnement de développement, puis construire les deux formats de distribution :

```bash
python -m build
```

La commande doit produire :

- une wheel (`.whl`) ;
- une source distribution (`.tar.gz`).

Ne pas publier ces fichiers pendant cette étape.

### 5.8 Vérifier les artefacts construits

Contrôler au minimum :

- la présence des deux distributions ;
- la présence des modules et fichiers nécessaires ;
- l'absence de fichiers locaux, secrets, caches, environnements virtuels et données de test non destinées à la distribution ;
- la cohérence des métadonnées embarquées ;
- la cohérence des dépendances déclarées dans les métadonnées ;
- l'installation de la wheel dans un environnement virtuel propre ;
- l'import du paquet sous le nom `kadi` ;
- l'absence de dépendance accidentelle à l'arborescence du dépôt.

Exemple de vérification dans un environnement propre :

```bash
python -m venv .venv-package-check
. .venv-package-check/bin/activate
python -m pip install --upgrade pip
python -m pip install dist/*.whl
python -c "import kadi; print(kadi.__file__)"
```

Sur Windows, adapter l'activation de l'environnement virtuel à PowerShell ou à l'invite de commandes.

La vérification doit aussi être effectuée sur la source distribution : construire la wheel à partir de la sdist ou l'installer dans un environnement propre, afin de confirmer que la sdist contient les éléments nécessaires.

## 6. Critères d'acceptation

L'étape est terminée uniquement si tous les critères applicables sont satisfaits :

- [ ] `pyproject.toml` contient les métadonnées de distribution de référence.
- [ ] Le backend de construction et ses exigences sont déclarés.
- [ ] Les dépendances de base sont distinguées des extras et des outils de développement.
- [ ] Chaque dépendance déclarée possède un usage identifié et justifié.
- [ ] Les extras sont cohérents avec les fonctionnalités réellement optionnelles et les décisions du projet.
- [ ] Les configurations des outils sont centralisées lorsque cela est pris en charge.
- [ ] Les configurations séparées restantes sont justifiées.
- [ ] `python -m build` construit une wheel et une source distribution sans erreur.
- [ ] Les métadonnées des deux distributions sont cohérentes.
- [ ] La wheel s'installe dans un environnement propre.
- [ ] L'import `kadi` fonctionne après installation.
- [ ] La source distribution peut être reconstruite ou installée correctement.
- [ ] Aucun fichier sensible ou artefact local indésirable n'est inclus.
- [ ] Les tests pertinents passent.
- [ ] Les modifications sont documentées et relues conformément au processus de changement.

## 7. Commandes de contrôle indicatives

```bash
# Examiner la configuration et l'état du dépôt
git status --short
git diff -- pyproject.toml

# Construire les distributions
python -m build

# Examiner le contenu de la wheel
python -m zipfile -l dist/*.whl

# Examiner le contenu de la source distribution
tar -tzf dist/*.tar.gz

# Vérifier les métadonnées de la distribution installée
python -m pip show kadipy

# Exécuter les tests du projet
python -m pytest
```

Les commandes doivent être adaptées au système et à l'environnement du projet. Les commandes de contrôle ne remplacent pas l'analyse des résultats.

## 8. Gestion des écarts

Si une exigence documentaire est contradictoire, incomplète ou techniquement impossible à appliquer :

1. suspendre uniquement la décision concernée ;
2. décrire le document, la section et la règle concernés ;
3. expliquer l'impact technique ;
4. proposer une ou plusieurs options sans les appliquer ;
5. demander l'arbitrage du mainteneur ;
6. mettre à jour les documents de référence après approbation, si nécessaire.

Toute modification de dépendance, de métadonnée importante, de backend ou de contrat de distribution doit suivre le processus de demande de changement prévu pour la v2.0.0.

## 9. Livrables attendus

- `pyproject.toml` centralisé et validé ;
- inventaire des dépendances et décisions de classement ;
- justification des configurations séparées éventuellement conservées ;
- wheel et source distribution de test (non publiées) ;
- résultat des contrôles de contenu et d'installation ;
- mise à jour des documents de processus si une décision ou une règle a changé.

## 10. Rapport de clôture

À la fin de l'étape, fournir un rapport concis contenant :

- les fichiers créés, modifiés ou supprimés ;
- les décisions appliquées et leurs références documentaires ;
- les dépendances ajoutées, retirées ou reclassées, avec justification ;
- les commandes exécutées et leurs résultats ;
- les artefacts construits ;
- les critères d'acceptation satisfaits ou non satisfaits ;
- les écarts et arbitrages encore nécessaires ;
- la confirmation qu'aucune publication n'a été effectuée.

**Règle de clôture :** ne pas déclarer l'étape terminée si la construction réussit mais que l'installation et la vérification des distributions n'ont pas été effectuées.
