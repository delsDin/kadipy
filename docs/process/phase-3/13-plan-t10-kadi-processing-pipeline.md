# T10 - Plan d'implémentation de `kadi.processing.pipeline`

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 |
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| Branche de travail proposée | `feat/processing-pipeline` |
| Phase | Phase 3 - I/O et préparation des données |
| Lot | T10 - `kadi.processing.pipeline` |
| Statut du document | PR #341 ouverte sur `feat/processing-pipeline` (correctifs de revue P1/P2 appliqués localement, en attente de push et revue incrémentale) |
| Environnement de développement | `.kadi_venv` (Python 3.14.4, pandas 3.12/3.13/3.14 en CI, pandas 3.1.2 verrouillé) |
| Référence de code | Base `refactor/v2.0.0` `f30bbcd` (PR #340 T9 fusionnée) ; PR #341 (commit initial `03ad9a7d` + correctifs de revue en cours) |
| Références normatives principales | `processing-contracts.md` §1, §2 et §3.4 ; `EXIGENCE.md` §4.4 ; `USE-CASE.md` UC-7 ; ADR-0003, ADR-0004, ADR-0006 et ADR-0008 |

> **Suivi d'exécution :** les décisions contractuelles `T10-C1` à `T10-C5` (Options 1A, 2A, 3A, 4A, 5A), le maintien transitoire des anciens fichiers `kadi/kidas/` (Option 6A) et la création de la branche `feat/processing-pipeline` depuis `f30bbcd` ont été ratifiés par le mainteneur le 2026-12-26. La PR #341 a été ouverte (commit `03ad9a7d`, contrôles CI bloquants verts sur Python 3.12/3.13/3.14 et extra `.xls` ; 2 échecs réseau non bloquants CHIRPS HTTP 403/timeout consignés en §16). Suite à la première revue, les correctifs P1/P2 (filtrage étendu des secrets et exclusion des query strings persistées, empreinte complète `CategoricalDtype`, suppression du fallback `repr()`, validation stricte du rapport reconstruit depuis le cache et écriture SQLite atomique dans `CacheStorePipelineAdapter`) ont été appliqués et vérifiés localement.

---

## 1. Objectif

Livrer `kadi.processing.pipeline`, un orchestrateur déclaratif et reproductible qui exécute une séquence ordonnée d'opérations publiques de `kadi.processing.clean`, `kadi.processing.validate` et `kadi.processing.normalize` sur un `DataFrame` ou une source prise en charge par `kadi.io`.

Le pipeline doit :

1. décrire les traitements au moyen d'étapes sérialisables et validées ;
2. exécuter les étapes dans l'ordre déclaré, sans mutation du `DataFrame` fourni par l'appelant ;
3. produire un rapport structuré sur l'exécution, les validations et la provenance de la source ;
4. appliquer la politique d'erreur `raise` ou `continue` de chaque étape ;
5. calculer une empreinte déterministe de la configuration et de la source ;
6. exploiter, lorsqu'il est injecté, le cache partagé `kadi.cache.CacheStore` par l'intermédiaire du port `PipelineCachePort` ;
7. ne jamais recréer un cache propre à `kadi.processing`, ne jamais employer `pickle` et ne jamais importer directement `kadi.cache` ou `kadi._types` depuis `kadi.processing`.

Le critère fonctionnel central est UC-7 : le même pipeline reconstruit depuis sa configuration doit produire le même résultat sur une source inchangée ; une seconde exécution éligible au cache ne doit pas relire ni recalculer la source ; une modification de la source ou de la configuration doit provoquer une nouvelle exécution.

## 2. État d'entrée et prérequis

### 2.1 Dépendance à T9

T10 dépend de l'intégration préalable de T9 :

- T7 `kadi.processing.clean` est intégré ;
- T8 `kadi.processing.validate` est intégré ;
- T9 `kadi.processing.normalize` est implémenté dans la PR #340 ;
- `kadi.io` fournit les lecteurs et les protocoles HTTP de la v2 ;
- `kadi.cache.CacheStore` et `kadi._types.ProvenanceEntry` sont déjà présents dans le socle.

**Condition de départ :** PR #340 fusionnée, branche `refactor/v2.0.0` actualisée, SHA de base relevé dans le plan d'exécution T10. Ne pas baser T10 sur le HEAD de la PR #340 tant que celui-ci n'est pas intégré à la branche cible.

### 2.2 État de `kadi.processing` avant T10

À l'entrée du lot, le package expose progressivement les éléments livrés par T7 à T9. `kadi/processing/pipeline.py` n'existe pas encore et les symboles `Pipeline`, `PipelineStep`, `PipelineCachePort`, `PipelineResult`, `PipelineReport` et `StepReport` ne sont pas encore exportés.

Le sous-module `kadi/processing/crops.py` reste différé par les portes de gouvernance G4 / DE-3 et QU-5. T10 ne doit ni créer un fichier `crops.py` vide, ni inventer des tables de cultures, de marchés ou des poids de contenants pour débloquer le pipeline.

### 2.3 État du cache partagé

`kadi/cache.py` fournit déjà :

- `CacheStore`, magasin SQLite partagé ;
- `CacheEntry`, `CachePayload` et `CacheStats` ;
- `ProvenanceEntry` issu de `kadi._types` ;
- expiration par TTL et version de schéma ;
- sérialisation DataFrame par Arrow IPC si `pyarrow` est installé, avec repli JSON `orient="table"` ;
- absence de sérialisation `pickle`.

Le contrat du port T10 prévoit toutefois un échange de métadonnées en plus du `DataFrame`. Le stockage effectif de ces métadonnées doit être résolu avant d'implémenter l'adaptateur (voir §6.3).

## 3. Documents normatifs à consulter

Les documents suivants font autorité pour T10 :

1. `docs/specifications/contracts/processing-contracts.md` : architecture et imports (§1), modèles de résultat (§2), contrat de `pipeline` (§3.4).
2. `docs/specifications/contracts/dataframe-contracts.md` : indépendance des copies, index, ordre des lignes, valeurs manquantes et comparaisons.
3. `docs/specifications/EXIGENCE.md` §4.4 : FR-DA-40 à FR-DA-44.
4. `docs/specifications/USE-CASE.md` : UC-7, y compris A1 (cache), A2 (étape tolérante), A3 (HTTPS), A4 (exécution planifiée) et UC-E7-a à UC-E7-d.
5. `docs/specifications/CORE-CONTRACTS.md` : contrats du cache partagé, provenance et sérialisation sûre, notamment D-CACHE-01 et D-CACHE-02.
6. `docs/adr/ADR-0003-data-module-name.md` : rôle de `kadi.processing` et remplacement de `kadi.kidas`.
7. `docs/adr/ADR-0004-v1-api-compatibility-policy.md` : absence de shims de compatibilité v1.x.
8. `docs/adr/ADR-0006-english-code-and-technical-docs.md` : langue des API et de la documentation technique.
9. `docs/adr/ADR-0008-processing-pipeline-cache-port.md` : port local, adaptateur côté cache, absence de `pickle` et empreinte de cache.
10. `docs/migration.md` : guide v1.2.2 vers v2.0.0, à compléter pour `processing` et `pipeline` dans T10.
11. `docs/audit/quality/module-migration-registry.json` et `module-migration-status.md` : statut, périmètre de tests et exigences de validation du module.
12. `docs/process/phase-3/01-plan-implementation-io-processing.md` et le plan T9 : séquence de Phase 3, règles de migration, limites de la phase et conventions de tests.
13. Le rapport de décision de Phase 2 sur la désérialisation `pickle` : interdiction de réintroduire l'ancien format de cache.

En cas de divergence entre le contrat d'API, un ADR et l'implémentation existante du cache, suspendre la partie concernée, consigner l'écart et obtenir une décision écrite. Ne pas corriger silencieusement le contrat dans le code.

## 4. Architecture et limites de dépendances

### 4.1 Responsabilités

| Composant | Responsabilité T10 |
|---|---|
| `kadi.processing.pipeline` | Définition des étapes, validation de configuration, dispatch explicite, exécution, rapport, fingerprint et orchestration du cache via le port. |
| `kadi.processing.clean` | Opérations de nettoyage déjà livrées en T7. |
| `kadi.processing.validate` | Contrôles et résultats de validation déjà livrés en T8. |
| `kadi.processing.normalize` | Normalisations génériques déjà livrées en T9. |
| `kadi.io` | Lecture des fichiers et des URL HTTPS au moyen de ses fonctions publiques. |
| `kadi.cache` | Adaptateur concret vers `CacheStore`, sans dépendance vers `kadi.processing`. |
| `kadi._types` | Type partagé `ProvenanceEntry`, utilisé par le socle cache uniquement. |
| `kadi.errors` | Exceptions publiques KadiPy propagées par le pipeline. |

### 4.2 Dépendances autorisées

`kadi.processing.pipeline` peut utiliser :

- les fonctions publiques de ses sous-modules frères `clean`, `validate` et `normalize`, au moyen d'un registre explicite ;
- les fonctions et Protocols publics de `kadi.io` ;
- les exceptions de `kadi.errors`.

`kadi.processing` ne doit importer directement aucun des éléments suivants :

- `kadi.cache` ;
- `kadi._types` ;
- `kadi._http` ou `kadi.config` ;
- `kadi.weather` ou `kadi.market` ;
- `kadi.kidas` ou `kadi._legacy`.

Le port `PipelineCachePort` est défini dans `kadi.processing.pipeline`. L'adaptateur concret `CacheStorePipelineAdapter` est défini côté socle, idéalement dans `kadi/cache.py`, et satisfait le Protocol structurellement. Il ne doit pas importer `kadi.processing` pour déclarer cette conformité.

Les contrats `import-linter` doivent autoriser précisément les appels du sous-module `pipeline` vers les trois sous-modules de traitement, sans ouvrir de dépendances inverses ni de dépendances vers le cache ou les modules métier.

### 4.3 Aucune nouvelle infrastructure parallèle

T10 ne doit pas introduire :

- un second fichier SQLite ou un cache `kadi.processing` autonome ;
- un mécanisme de sérialisation ad hoc des DataFrames ;
- une dépendance directe de `kadi.processing` à `CacheStore` ;
- un import dynamique construit à partir du champ `operation` ;
- un accès direct aux fichiers ou au réseau en dehors de `kadi.io` pour lire les données sources, à l'exception du calcul en flux de l'empreinte SHA-256 d'un fichier local nécessaire au fingerprint.

## 5. Surface publique cible

La surface ci-dessous reprend les contrats acceptés de `processing-contracts.md` §2 et §3.4. Elle sert de référence d'implémentation ; les ambiguïtés identifiées au §6 doivent être résolues avant de figer les annotations et les champs supplémentaires éventuels.

### 5.1 `PipelineStep`

Modèle immuable et sérialisable d'une étape déclarative :

```python
@dataclass(frozen=True, slots=True)
class PipelineStep:
    kind: Literal["clean", "validate", "normalize"]
    operation: str
    params: Mapping[str, object]
    on_error: Literal["raise", "continue"] = "raise"

    def to_dict(self) -> dict[str, object]: ...

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> PipelineStep: ...
```

Exigences de conception :

- `kind` doit appartenir strictement à `clean`, `validate` ou `normalize`.
- `operation` doit correspondre à une opération enregistrée pour ce `kind`.
- `on_error` accepte uniquement `raise` ou `continue`.
- `params` doit être validé avant toute lecture de source ; les paramètres doivent être sérialisables de manière déterministe et ne doivent pas porter de secrets.
- La configuration interne ne doit pas conserver de référence mutable appartenant à l'appelant. `to_dict()` renvoie une structure fraîche ; `from_dict()` applique les mêmes validations que le constructeur.
- Les clés inconnues ou les combinaisons incohérentes de `kind` et `operation` doivent être rejetées avec l'exception contractuelle, sans résolution dynamique d'attributs.

### 5.2 `PipelineCachePort`

Protocol structurel local au pipeline :

```python
class PipelineCachePort(Protocol):
    def get_dataframe(
        self,
        namespace: str,
        key: str,
        *,
        expected_schema_version: str,
    ) -> tuple[pd.DataFrame, dict[str, object]] | None: ...

    def set_dataframe(
        self,
        namespace: str,
        key: str,
        df: pd.DataFrame,
        metadata: dict[str, object],
        *,
        schema_version: str,
        source: str,
        simulated: bool,
        fetched_at_utc: datetime,
        ttl_s: float | None,
    ) -> None: ...
```

Règles :

- Le port ne connaît ni SQLite, ni `CacheStore`, ni `ProvenanceEntry`.
- Le namespace utilisé par le pipeline est exactement `processing.pipeline`.
- `expected_schema_version` et `schema_version` correspondent à `Pipeline.SCHEMA_VERSION`.
- `cache=None` désactive le cache : aucun accès caché au système de fichiers ou à un magasin global.
- `cache_ttl_s=None` conserve la sémantique du cache partagé sans expiration ; sinon la valeur doit être un nombre réel fini, non booléen et strictement positif.

### 5.3 `Pipeline`, `PipelineResult` et rapports

```python
class Pipeline:
    SCHEMA_VERSION: str = "2.0.0"

    def __init__(
        self,
        steps: Sequence[PipelineStep],
        *,
        name: str = "pipeline",
    ) -> None: ...

    def to_dict(self) -> dict[str, object]: ...

    @classmethod
    def from_dict(cls, config: Mapping[str, object]) -> Pipeline: ...

    def fingerprint(
        self,
        *,
        source_id: str,
        source_digest: str,
        read_params: Mapping[str, object] | None = None,
    ) -> str: ...

    def run(
        self,
        source: PathInput | pd.DataFrame,
        *,
        read_params: Mapping[str, object] | None = None,
        cache: PipelineCachePort | None = None,
        cache_ttl_s: float | None = None,
        client: HttpRequester | None = None,
        token: str | None = None,
    ) -> PipelineResult: ...
```

Modèles attendus :

- `StepReport`: `name`, `status` (`succeeded`, `failed`, `skipped`), `rows_in`, `rows_out`, `error_type` et `error_message`.
- `PipelineReport`: `pipeline_version`, `source`, `fingerprint`, `cache_hit`, `input_rows`, `output_rows`, `steps` et `validation_ok`.
- `PipelineResult`: `data` et `report`.

Les rapports publics sont des dataclasses `frozen=True, slots=True`. Les collections sont immuables ; les éventuels `to_dict()` renvoient des structures JSON-safe fraîches. Le DataFrame du résultat doit être indépendant du DataFrame fourni en entrée.

### 5.4 Exports

À la livraison T10, `kadi.processing.__init__` expose les symboles suivants, conformément à `processing-contracts.md` :

- `Pipeline` ;
- `PipelineStep` ;
- `PipelineCachePort` ;
- `PipelineResult` ;
- `PipelineReport` ;
- `StepReport`.

Aucun de ces symboles ne doit être réexporté depuis la façade racine `kadi` sans décision explicite distincte. L'adaptateur concret `CacheStorePipelineAdapter` appartient à `kadi.cache`, pas à `kadi.processing`.

## 6. Décisions de contrat à fermer avant l'implémentation

Le contrat public accepté définit le squelette du pipeline, mais certains détails nécessaires à une implémentation sans ambiguïté ne sont pas complètement alignés entre les signatures, les exigences et le cache actuel. Les points ci-dessous constituent des portes T10. Les résoudre dans `processing-contracts.md` et, si nécessaire, dans un change request ou ADR avant le code concerné.

### T10-C1 - Conservation du résultat détaillé des validations

**Écart constaté :** FR-DA-41 demande que le rapport restitue le résultat de chaque contrôle. Le modèle `StepReport` actuellement décrit contient le nom, le statut, les lignes et les erreurs, mais aucun `CheckResult` ou `ValidationReport`. Le champ `PipelineReport.validation_ok` ne suffit pas à restituer les messages et les lignes en échec.

**Proposition à faire ratifier :** ajouter à `StepReport` un champ optionnel immuable représentant le résultat détaillé de validation, par exemple `validation: ValidationReport | None`. Sa conversion `to_dict()` doit préserver les sous-résultats `CheckResult` (nom, statut, positions et messages) sous forme JSON-safe. Ne pas réduire les résultats de validation à un simple booléen.

Le champ et sa représentation sérialisée doivent être approuvés dans le contrat public avant implémentation. Ne pas modifier un modèle public accepté uniquement dans le code.

### T10-C2 - Identité et fingerprint des différentes sources

**Écart constaté :** `Pipeline.fingerprint()` exige `source_id` et `source_digest`. `Pipeline.run()` accepte un chemin, une URL ou un DataFrame, mais ne présente actuellement aucun paramètre `source_digest` ou `source_key` explicite. Pour un fichier local, le digest est calculable en lecture séquentielle. Pour une URL distante, le contenu ne peut pas être vérifié sans appel réseau, ce qui empêcherait un cache hit sans relire la source. Pour un DataFrame en mémoire, il faut définir une empreinte déterministe incluant les éléments pertinents du tableau.

**Proposition à faire ratifier :**

- fichier local : normaliser le chemin et calculer SHA-256 du contenu par lecture en flux avant le lookup du cache ;
- DataFrame : calculer une empreinte déterministe du schéma, des valeurs, de l'index et de leur ordre, avec comportement spécifié pour les valeurs manquantes et les objets non hashables ;
- URL HTTPS : ajouter à `run()` un identifiant de version/digest explicite fourni par l'appelant lorsque le cache est activé. En l'absence de cet identifiant, ne pas prétendre détecter un changement du contenu distant ; désactiver le cache distant ou lever l'erreur contractuelle à ratifier.

Le fingerprint final doit toujours intégrer `SCHEMA_VERSION`, la source normalisée, le digest ou identifiant validé, les paramètres de lecture et les étapes sérialisées. La feuille Excel `sheet` doit différencier deux lectures d'un même classeur.

### T10-C3 - Persistance des métadonnées du port dans `CacheStore`

**Écart constaté :** `PipelineCachePort.set_dataframe()` reçoit `df` et `metadata`, et `get_dataframe()` doit restituer le couple `(DataFrame, metadata)`. Aujourd'hui, `CacheStore.set()` persiste un seul `CachePayload` (`DataFrame` ou valeur JSON) et une `ProvenanceEntry`, mais son API `CacheEntry` ne restitue pas un champ de métadonnées arbitraires associé à un DataFrame.

**Proposition à faire ratifier :** conserver le magasin SQLite unique sans changer le moteur de sérialisation D-CACHE-01. Étudier un enregistrement JSON compagnon, sous le même fingerprint et avec la même version de schéma et le même TTL, pour stocker le rapport et les métadonnées JSON-safe. L'adaptateur ne renvoie un hit que si l'entrée DataFrame et son enregistrement de métadonnées sont tous deux cohérents. Une entrée compagnon incomplète ne doit jamais être interprétée comme un résultat complet.

Une modification du schéma de `CacheStore` est une autre option, mais elle élargit le périmètre du socle et nécessite une décision et des tests dédiés. Ne pas ajouter un second magasin ou sérialiser le DataFrame et le rapport par `pickle`.

### T10-C4 - Sémantique d'une validation non concluante et de `on_error`

**Écart constaté :** `validate()` peut retourner un rapport dont `ok=False` sans lever d'exception. FR-DA-43 décrit l'échec d'une étape et sa politique `on_error`, sans expliciter si une validation non concluante constitue un échec de l'étape. Le statut `skipped` de `StepReport` n'a pas non plus de scénario de production complètement défini.

**Proposition à faire ratifier :** considérer `ValidationReport.ok=False` comme un résultat métier d'échec de validation, l'enregistrer intégralement dans le rapport et appliquer `on_error` à ce résultat. Avec `continue`, conserver le dernier DataFrame valide et exécuter les étapes suivantes ; avec `raise`, lever l'exception KadiPy explicitement approuvée pour une validation échouée. Définir simultanément quand `skipped` est produit, ou retirer ce statut du contrat si aucun scénario autorisé ne l'utilise.

Ne pas confondre un échec de validation des données avec une erreur d'arguments (`ValidationError`).

### T10-C5 - Format canonique de configuration

**Écart constaté :** le contrat exige le round-trip `to_dict()` / `from_dict()`, mais ne détaille pas complètement les clés obligatoires, la version de configuration, la politique des clés inconnues et le sous-ensemble de valeurs admises dans `params`.

**Proposition à faire ratifier :** définir un format versionné et stable contenant au minimum le nom et la liste ordonnée des étapes. Limiter les valeurs de `params` aux types JSON déterministes (objets à clés texte, tableaux, chaînes, booléens, nombres finis et `null`) ou documenter explicitement les conversions autorisées. Rejeter les valeurs non sérialisables plutôt que d'utiliser `repr()` ou une conversion implicite. Exclure les secrets, les objets clients et les objets Python exécutables.

### Conditions de fermeture des portes

- Les cinq décisions sont documentées et approuvées avant la stabilisation des tests contractuels.
- Toute évolution de signature ou de modèle est répercutée dans `processing-contracts.md` et dans la traçabilité des exigences.
- Les tests et le code utilisent uniquement le contrat ratifié ; aucune hypothèse provisoire ne devient implicitement API publique.

## 7. Comportements d'exécution à implémenter

### 7.1 Registre d'opérations autorisées

Construire un registre statique et explicite reliant le couple `(kind, operation)` à une fonction publique connue et à son adaptateur de résultat.

Le registre doit couvrir les opérations publiques prévues par les contrats T7, T8 et T9, sous réserve de leur compatibilité déclarative. Il doit définir pour chaque opération :

- le `kind` attendu ;
- la fonction appelée ;
- les paramètres acceptés et leurs validations ;
- le type de résultat ;
- la manière de produire ou conserver le DataFrame courant ;
- le rapport éventuel à conserver dans `StepReport` ou `PipelineReport`.

Les opérations de validation ne doivent pas être traitées comme des transformations retournant nécessairement un DataFrame. Les fonctions qui retournent un tuple ou un modèle de résultat (`CleaningReport`, `OutlierResult`, `CheckResult`, `ValidationReport`, `QualityScore`) nécessitent un traitement explicite, sans perdre leur information utile.

Interdictions : `getattr()` arbitraire sur un nom fourni dans la configuration, `importlib`, `__import__`, import construit depuis `operation`, exécution de code, expression Python dans `params` ou désérialisation d'objet exécutable.

### 7.2 Lecture de la source

Pour `source` de type chemin ou URL, utiliser exclusivement les fonctions publiques `kadi.io` correspondant au format reconnu :

- CSV : `read_csv` ;
- Excel : `read_excel` ;
- JSON : `read_json` ;
- NetCDF : `read_netcdf` ;
- URL HTTPS : `read_api`, avec le `client` injecté et le `token` transmis uniquement selon le contrat HTTP.

La sélection du lecteur doit être explicite, déterministe et alignée sur les formats effectivement supportés par `kadi.io`. Ne pas réintroduire automatiquement les anciennes extensions ou options de `kadi.kidas`.

Ne pas importer de fonctions privées de `kadi.io` pour détecter les extensions. Si l'absence d'un dispatcher public rend le contrat difficile à respecter, documenter l'écart avant de créer une nouvelle API publique dans `kadi.io`.

Pour `source` de type `pd.DataFrame`, partir d'une copie indépendante. Une exécution sans étape doit également retourner un DataFrame isolé, sans modifier l'objet d'entrée.

### 7.3 Exécution des étapes

- Exécuter les étapes dans l'ordre de la séquence `Pipeline.steps`.
- Mesurer `rows_in` avant l'étape et `rows_out` après son effet sur le DataFrame.
- Conserver l'état précédent tant que l'étape ne fournit pas un résultat valide.
- Une étape de validation observe le DataFrame courant ; elle ne doit pas remplacer ce dernier par un objet de rapport.
- Une opération de nettoyage ou de normalisation doit être adaptée selon son type de retour documenté ; ne jamais choisir arbitrairement le premier élément d'un tuple sans vérifier son contrat.
- En `on_error="continue"`, consigner le statut et l'erreur sûre, conserver le dernier DataFrame valide et continuer selon la politique ratifiée en T10-C4.
- En `on_error="raise"`, interrompre immédiatement le pipeline et propager l'exception KadiPy contractuelle. Ne pas transformer toutes les erreurs en une chaîne générique qui ferait perdre le type et la cause de l'exception.
- Les messages de rapport restent en anglais et n'exposent aucune valeur brute de cellule, chemin avec information sensible, jeton ou en-tête.

### 7.4 Rapport final

Le rapport doit restituer au minimum les champs contractuels :

- version du pipeline ;
- identifiant de source expurgé des secrets ;
- fingerprint ;
- indicateur `cache_hit` ;
- nombre de lignes d'entrée et de sortie ;
- rapports ordonnés de chaque étape ;
- état agrégé de validation (`None` lorsqu'aucune validation n'a été exécutée, sinon résultat agrégé défini par le contrat ratifié).

Le rapport d'une lecture depuis le cache doit être reconstruit depuis les métadonnées persistées. Il ne suffit pas de renvoyer le DataFrame en fabriquant un rapport vide. Le seul indicateur modifié au retour du cache est `cache_hit=True`, sauf évolution contractuelle approuvée.

### 7.5 Gestion des erreurs et des secrets

- Propager les exceptions `ValidationError`, `ConfigurationError`, `DataError` et `SourceUnavailableError` conformément à leur sens.
- Ne pas capturer `BaseException`.
- Ne pas incorporer les paramètres `token`, `headers`, credentials URL ou paramètres confidentiels dans le fingerprint, les métadonnées, les rapports, les logs ou les messages d'erreur.
- Préférer une source URL expurgée et stable pour le champ `PipelineReport.source`.
- Le jeton HTTP passe uniquement par l'argument prévu et le mécanisme Authorization Bearer de `kadi.io` ; aucune authentification dans l'URL.
- Les erreurs d'une opération ne doivent pas faire fuiter les valeurs brutes de cellules ou les paramètres d'accès.

## 8. Fingerprint et invalidation

### 8.1 Composition obligatoire

Le fingerprint SHA-256 repose sur un JSON canonique combinant :

1. `Pipeline.SCHEMA_VERSION` ;
2. `source_id` normalisé ;
3. `source_digest` calculé ou validé ;
4. `read_params` canoniques ;
5. la configuration ordonnée des `PipelineStep` sérialisés.

Utiliser un encodage JSON déterministe (`sort_keys=True`, séparateurs stables, UTF-8) et interdire les nombres non finis. Aucun `default=repr` ni sérialiseur opportuniste.

### 8.2 Cas à vérifier

| Variation | Résultat attendu |
|---|---|
| Même source, même contenu, mêmes paramètres et mêmes étapes | Fingerprint identique. |
| Ordre des clés d'un mapping de paramètres modifié sans changer son contenu | Fingerprint identique. |
| Ordre des étapes modifié | Fingerprint différent. |
| Paramètre d'étape modifié | Fingerprint différent. |
| Contenu d'un fichier local modifié à chemin identique | Fingerprint différent. |
| Feuille Excel `sheet` modifiée | Fingerprint différent. |
| `SCHEMA_VERSION` modifiée | Fingerprint différent. |
| URL ou paramètres de lecture modifiés | Fingerprint différent selon la normalisation ratifiée. |
| Jeton ou en-tête sensible modifié | Aucun secret dans le fingerprint ; identité de contenu et politique d'accès traitées séparément. |

### 8.3 Calcul de l'empreinte locale

- Calculer SHA-256 par lecture binaire en flux, sans charger le fichier entier en mémoire.
- Normaliser le chemin local de façon déterministe.
- Calculer l'empreinte avant le lookup cache, car le contenu doit être vérifié avant de réutiliser une entrée.
- Vérifier les erreurs de lecture et de permission avec les exceptions prévues ; ne pas considérer un échec de hash comme une absence de cache.
- Tester un changement de contenu à chemin identique, y compris si la taille du fichier reste la même.

### 8.4 Sources distantes et DataFrames

Appliquer les décisions T10-C2 avant d'autoriser le cache pour ces deux catégories. Aucun cache HTTPS ne doit être présenté comme automatiquement invalidé par le contenu distant si le pipeline ne dispose que d'une URL inchangée. Pour les DataFrames, la politique de digest doit être stable pour les valeurs manquantes, les types, l'index, l'ordre des colonnes et les objets non hashables.

## 9. Intégration au cache partagé

### 9.1 Comportement du pipeline

Lorsque `cache` est fourni :

1. calculer et valider les éléments du fingerprint ;
2. appeler `get_dataframe(namespace="processing.pipeline", key=fingerprint, expected_schema_version=SCHEMA_VERSION)` ;
3. si l'entrée est complète et valide, ne pas relire la source ni exécuter les étapes ; reconstruire le `PipelineReport` et retourner `cache_hit=True` ;
4. en cas de miss, lire la source, exécuter les étapes et construire le rapport ;
5. enregistrer le DataFrame final et les métadonnées nécessaires au rapport au moyen du port ;
6. appliquer `cache_ttl_s` au stockage conformément à la décision T10-C3.

Sans cache, aucune opération du magasin partagé n'est exécutée.

### 9.2 Adaptateur concret

Créer `CacheStorePipelineAdapter` côté `kadi.cache` ou au point de composition explicitement ratifié. L'option privilégiée est `kadi/cache.py`, car ADR-0008 y place l'adaptateur.

L'adaptateur doit :

- implémenter structurellement `get_dataframe` et `set_dataframe` ;
- appeler le `CacheStore` injecté, sans créer un deuxième magasin ou un chemin SQLite parallèle ;
- construire et transmettre `ProvenanceEntry` à partir des arguments `source`, `simulated` et `fetched_at_utc` ;
- préserver le comportement TTL et schema-version du cache partagé ;
- préserver D-CACHE-01 et D-CACHE-02 ;
- ne jamais importer `kadi.processing` ou `PipelineCachePort` ;
- renvoyer les métadonnées du rapport sans perte ni fuite de secret.

Ne pas implémenter cet adaptateur avant fermeture de T10-C3, car l'API actuelle de `CacheStore` ne stocke pas directement le dictionnaire de métadonnées associé à un payload DataFrame.

### 9.3 Sérialisation

- Réutiliser exclusivement Arrow IPC / JSON `orient="table"` du cache partagé.
- Ne pas ajouter de dépendance ; `pyarrow` reste optionnel.
- Si une entrée Arrow IPC ne peut pas être lue faute de `pyarrow`, préserver le comportement `ConfigurationError` du cache : ne pas supprimer l'entrée comme si elle était corrompue.
- Ne pas migrer, lire ou convertir les anciennes entrées `pickle` de `kadi.kidas.cache`.
- Ne pas supprimer automatiquement les anciens fichiers de cache présents sur les machines des utilisateurs.

## 10. Migration de l'ancien pipeline et de l'ancien cache

### 10.1 Caractériser avant suppression

Auditer les références à :

- `kadi.kidas.pipeline.Pipeline` et ses anciennes méthodes (`add_source`, `add_step`, `run`, `execute`, `config`, `export`, etc.) ;
- `kadi.kidas.cache.Cache` et son stockage SQLite séparé ;
- `pickle` dans le code de production ;
- les consommateurs directs de `kadi.kidas.pipeline`, `kadi.kidas.cache` et des anciens objets `Source`.

Séparer les références de production, les tests historiques et les usages documentaires. Produire une liste des appels directs à migrer et vérifier qu'aucun consommateur actif de `kadi.weather` ou `kadi.market` n'est supprimé par erreur.

### 10.2 Politique de migration

- L'API v2 est déclarative : `Pipeline(steps=[...]).run(source, ...)`.
- Ne pas reproduire le builder fluide v1 (`add_source`, `add_step`, alias français/anglais, `execute`, `load_data`, etc.) comme shims.
- Ne pas conserver `DataPipeline`, `__getattr__`, alias dépréciés ou signatures `**kwargs` pour compatibilité v1.x.
- Ne pas importer l'ancien `Cache` ni reprendre son format `pickle`.
- Ne pas créer de migration automatique des entrées SQLite `kidas_cache.db`.
- Documenter les correspondances utiles dans `docs/migration.md` et signaler explicitement l'absence de reprise des anciens caches.

### 10.3 Suppression conditionnelle

La suppression de `kadi/kidas/pipeline.py` et `kadi/kidas/cache.py` doit être traitée comme une migration coordonnée, après preuve d'absence de consommateurs de production et mise à jour des tests concernés. Ne pas supprimer globalement `kadi/kidas/` ou `kadi/_sources/` sans audit complet des dépendances encore utilisées par d'autres phases.

À la fin du lot, exécuter une recherche statique globale sur le code de production pour vérifier l'absence d'import de l'ancien pipeline/cache et l'absence de toute utilisation de `pickle`. Les mentions historiques dans les documents de migration et les rapports de décision sont permises ; aucun usage d'exécution ne l'est.

## 11. Plan de tests

Respecter l'organisation par catégorie puis par module déjà adoptée dans la Phase 3.

### 11.1 Tests unitaires

Emplacements proposés :

- `tests/unit/processing/test_pipeline.py` ;
- `tests/unit/processing/test_pipeline_cache_adapter.py` pour les tests contractuels de l'adaptateur, ou emplacement cache équivalent approuvé par le scope detector.

Couvrir au minimum :

- construction et validation de `PipelineStep` ;
- `to_dict()` / `from_dict()` de chaque étape et du pipeline ;
- immutabilité des modèles et isolation des mappings imbriqués ;
- validation des `kind`, `operation`, `params` et `on_error` ;
- allowlist complète et rejet des opérations inconnues ;
- correspondance de chaque opération autorisée avec le bon sous-module ;
- exécution séquentielle et ordre des appels ;
- traitement des différents types de retour des fonctions de nettoyage, validation et normalisation ;
- calcul des compteurs de lignes ;
- application des deux politiques d'erreur ;
- construction du rapport et agrégation de `validation_ok` ;
- génération du fingerprint canonique ;
- cas `cache=None`, cache miss, cache hit, TTL et version de schéma ;
- adaptation `CacheStore` / `PipelineCachePort` ;
- filtrage des secrets.

### 11.2 Tests de propriétés

Emplacement proposé : `tests/property/processing/test_pipeline_properties.py`.

Couvrir au minimum :

- stabilité du fingerprint pour une configuration équivalente ;
- changement de fingerprint pour une modification de source, étape, paramètre, feuille Excel ou version ;
- invariance du fingerprint à l'ordre des clés des mappings JSON ;
- round-trip des configurations sérialisables ;
- ordre stable des étapes après reconstruction ;
- isolation du DataFrame initial, y compris sur échec d'étape ;
- comportement stable des valeurs manquantes dans le digest DataFrame ;
- absence de secret dans les représentations sérialisées et rapports.

### 11.3 Tests de sécurité

Emplacement proposé : `tests/security/processing/test_pipeline_security.py`.

Couvrir au minimum :

- rejet de nom d'opération arbitraire et de module injecté ;
- absence d'`eval`, `exec`, `importlib` ou import dynamique piloté par configuration ;
- absence de `pickle` dans le code de production et dans les chemins de sérialisation du pipeline ;
- absence de fuite de `token`, `Authorization`, mot de passe ou clé sensible dans fingerprint, cache, rapport, logs et messages d'erreur ;
- URL HTTPS sans credentials dans l'URL ;
- aucune lecture réseau au moment de l'import ;
- aucun accès au cache lorsque `cache=None`.

### 11.4 Test d'intégration UC-7

Conserver le chemin explicitement prévu par ADR-0008 :

- `tests/integrations/io_processing/test_uc7_pipeline_cache.py`.

Le test UC-7 doit être déterministe et ne doit pas appeler un fournisseur externe. Utiliser des fichiers de fixtures, un `PipelineCachePort` en mémoire ou un `CacheStore` en base SQLite temporaire, et un client HTTP simulé pour les scénarios HTTPS.

Scénarios obligatoires :

1. construire un pipeline avec étapes de nettoyage, validation et normalisation ;
2. l'exécuter sur une source locale via `kadi.io` ;
3. comparer le DataFrame et le rapport à une sortie de référence ;
4. sérialiser le pipeline, le reconstruire et obtenir le même résultat ;
5. relancer le pipeline avec le même fichier et la même configuration : aucun appel au lecteur, cache hit ;
6. modifier le contenu du fichier à chemin identique : cache miss et nouveau traitement ;
7. modifier une étape ou un paramètre : cache miss ;
8. modifier la feuille Excel : fingerprint distinct ;
9. simuler une étape en erreur avec `on_error="continue"` et vérifier que le dernier DataFrame valide est conservé ;
10. simuler une validation non concluante selon T10-C4 et vérifier la politique de rapport/erreur ;
11. exécuter une lecture HTTPS avec `HttpRequester` simulé et prouver que le jeton n'apparaît pas dans le rapport ou le fingerprint ;
12. vérifier le partage du même `CacheStore`, le TTL et le comportement d'une entrée de schéma incompatible.

Si le scope detector ne prend pas en charge le chemin ADR `tests/integrations/io_processing/`, l'ajouter explicitement ou obtenir l'approbation d'un emplacement conforme. Ne pas déplacer silencieusement le test dans un répertoire non détecté par la CI ciblée.

### 11.5 Tests de non-régression

- Exécuter les suites T7, T8 et T9 sans modifier leurs oracles.
- Vérifier les tests de `kadi.io` utilisés par UC-7.
- Mettre à jour ou retirer uniquement les tests qui dépendaient de l'ancienne API `kadi.kidas.pipeline` ou `kadi.kidas.cache`, après migration documentée.
- Ne pas modifier `tests/reference/` sans demande de changement explicite.
- Garder les tests réseau réels hors des tests unitaires et de l'intégration UC-7 ; leur caractère non bloquant ne doit pas masquer un échec de test T10.

## 12. Fichiers et livrables attendus

### 12.1 Production

| Fichier | Action attendue |
|---|---|
| `kadi/processing/pipeline.py` | Création : modèles, Protocol, registre, sérialisation, fingerprint et exécution. |
| `kadi/processing/__init__.py` | Modification : exports T10 et `__all__` trié/maintenu. |
| `kadi/cache.py` | Modification conditionnelle : `CacheStorePipelineAdapter` et exports associés, après résolution T10-C3. |
| `kadi/kidas/pipeline.py` | Suppression conditionnelle après audit des consommateurs et migration. |
| `kadi/kidas/cache.py` | Suppression conditionnelle après audit, en particulier pour retirer l'usage `pickle` de production. |

Ne pas modifier `pyproject.toml` ou `uv.lock` sans nécessité démontrée et décision approuvée. Aucun nouveau paquet tiers n'est attendu.

### 12.2 Tests

| Fichier / répertoire | Action attendue |
|---|---|
| `tests/unit/processing/test_pipeline.py` | Création. |
| `tests/unit/processing/test_pipeline_cache_adapter.py` | Création ou intégration dans l'emplacement unitaire approuvé. |
| `tests/property/processing/test_pipeline_properties.py` | Création. |
| `tests/security/processing/test_pipeline_security.py` | Création. |
| `tests/integrations/io_processing/test_uc7_pipeline_cache.py` | Création selon ADR-0008. |
| `tests/test_ci_quality_scope.py` et configuration du scope detector | Modification si nécessaire pour inclure tous les nouveaux fichiers T10. |

### 12.3 Documentation et audit

| Fichier | Action attendue |
|---|---|
| `docs/specifications/contracts/processing-contracts.md` | Mise à jour des décisions T10-C1 à T10-C5, signatures/champs et sémantique ratifiés. |
| `docs/migration.md` | Ajouter la migration de `kadi.kidas.pipeline` vers `kadi.processing.Pipeline` et de l'ancien cache vers le cache partagé ; expliciter l'absence de reprise `pickle`. |
| `docs/audit/quality/module-migration-registry.json` | Mettre à jour le périmètre, les fichiers, tests et état réellement vérifié. |
| `docs/audit/quality/module-migration-status.md` | Documenter T10, les contrôles et les éventuels blocages de gouvernance. |
| `docs/process/phase-3/13-plan-t10-kadi-processing-pipeline.md` | Compléter le présent plan après exécution, avec SHA réellement vérifié, résultats de tests, CI et décision de clôture. |
| `docs/adr/ADR-0008-processing-pipeline-cache-port.md` | Modifier uniquement si une décision de conception déjà acceptée doit formellement évoluer. |

Les plans internes restent en français. Le code, les identifiants, les docstrings, les commentaires et les messages d'erreur publics restent en anglais conformément à ADR-0006.

## 13. Séquence d'exécution proposée

### T10-0 - Préparation et audit

- [x] Vérifier que la PR #340 est fusionnée dans `refactor/v2.0.0`.
- [x] Actualiser la branche cible et relever le SHA de base réel (`f30bbcd`).
- [x] Créer `feat/processing-pipeline` depuis ce SHA, sans modifier directement la branche cible.
- [x] Relire les contrats, ADR et décisions de cache cités dans ce plan.
- [x] Auditer les imports/consommateurs de `kadi.kidas.pipeline`, `kadi.kidas.cache` et les usages de `pickle`.
- [x] Identifier les tests historiques concernés et les dépendances actives éventuelles de `kadi.weather` ou `kadi.market`.

**Critère de sortie :** inventaire des consommateurs et base de travail validés.

### T10-1 - Fermeture des écarts contractuels

- [x] Ratifier T10-C1 : rapport détaillé des validations (Option 1A).
- [x] Ratifier T10-C2 : fingerprint des fichiers, DataFrames et sources HTTPS (Option 2A).
- [x] Ratifier T10-C3 : stockage et restitution des métadonnées du cache (Option 3A, écriture atomique).
- [x] Ratifier T10-C4 : échec métier de validation et statut `skipped` (Option 4A).
- [x] Ratifier T10-C5 : format canonique de configuration (Option 5A).
- [x] Mettre à jour les contrats et demandes de changement nécessaires avant le code.

**Critère de sortie :** aucune ambiguïté bloquante sur la configuration sérialisée, le résultat de validation, l'identité de source ou le cache.

### T10-2 - Modèles déclaratifs et sérialisation

- [x] Implémenter `PipelineStep` et ses validations.
- [x] Implémenter `StepReport`, `PipelineReport` et `PipelineResult` selon les modèles ratifiés.
- [x] Implémenter `Pipeline.to_dict()` et `Pipeline.from_dict()`.
- [x] Assurer copies défensives et sérialisation JSON-safe.
- [x] Couvrir les round-trips, les valeurs invalides et les champs inconnus.

**Critère de sortie :** les modèles sont déterministes, typés strictement, immuables au niveau contractuel et testés.

### T10-3 - Registre des opérations et exécution sans cache

- [x] Construire le registre d'opérations autorisées.
- [x] Relier chaque opération à son adaptateur de résultat.
- [x] Implémenter l'exécution séquentielle sur un DataFrame en mémoire.
- [x] Appliquer `on_error` et les règles de validation ratifiées.
- [x] Construire le rapport d'exécution, y compris les résultats détaillés de validation.
- [x] Garantir l'isolation du DataFrame initial.

**Critère de sortie :** UC-7 hors cache fonctionne avec des étapes `clean`, `validate` et `normalize` et sans effet de bord sur l'entrée.

### T10-4 - Lecture des sources et fingerprint

- [x] Dispatcher les sources locales vers les lecteurs publics `kadi.io`.
- [x] Gérer les URL HTTPS par `read_api` et le Protocol `HttpRequester` injecté.
- [x] Calculer le SHA-256 local en flux.
- [x] Implémenter la normalisation `source_id` et le JSON canonique du fingerprint.
- [x] Implémenter le digest DataFrame (incluant `CategoricalDtype` et rejet strict des objets personnalisés sans `repr()`) et la clé explicite de source distante selon T10-C2.
- [x] Vérifier l'exclusion des secrets (variantes de clés sensibles dans mappings/séquences et exclusion des query strings des identifiants persistés).

**Critère de sortie :** les scénarios de déterminisme et d'invalidation du fingerprint sont prouvés.

### T10-5 - Port et adaptateur CacheStore

- [x] Définir le Protocol `PipelineCachePort` dans `pipeline.py`.
- [x] Implémenter `CacheStorePipelineAdapter` côté `kadi.cache` sans importer `kadi.processing`.
- [x] Persister/restaurer le DataFrame et les métadonnées conformément à T10-C3 (écriture SQLite atomique et validation stricte du rapport reconstruit).
- [x] Appliquer le namespace `processing.pipeline`, le schema version et le TTL.
- [x] Garantir un vrai cache hit sans lecture de source ni recalcul des étapes.
- [x] Couvrir schéma incompatible, TTL expiré, entrée absente, métadonnées incomplètes ou incohérentes et erreurs du cache.

**Critère de sortie :** le cache partagé fonctionne de bout en bout sans `pickle` ni second magasin.

### T10-6 - Migration et documentation

- [x] Mettre à jour `docs/migration.md`.
- [ ] Migrer les usages actifs de l'ancien pipeline/cache identifiés dans T10-0 (différé au lot dédié de décommissionnement de `kadi.kidas` par Option 6A ratifiée).
- [x] Supprimer les anciens fichiers seulement si aucun consommateur actif ne subsiste (consommateurs actifs identifiés dans `kadi/__init__.py`, `kadi/kidas/__init__.py`, `tests/test_root_api.py` et `tests/test_kidas/` : conservation temporaire documentée par Option 6A).
- [x] Vérifier l'absence d'usage `pickle` dans le code de production v2 (`kadi/processing/` et `kadi/cache.py` ; seul `kadi/kidas/cache.py` subsiste en legacy selon Option 6A).
- [x] Mettre à jour le registre et le statut de migration sans promouvoir prématurément `kadi.processing`.

**Critère de sortie :** documentation cohérente avec l'API réelle, anciens chemins supprimés ou justifiés, aucune compatibilité v1.x accidentelle.

### T10-7 - Validation qualité et revue

- [x] Exécuter les tests unitaires, propriété, sécurité et UC-7.
- [x] Exécuter les suites complètes sur Python 3.12, 3.13 et 3.14 (vérifié en CI GitHub sur `03ad9a7d`, à reconfirmer sur le commit correctif).
- [x] Exécuter `uv lock --check`.
- [x] Exécuter `lint-imports` et vérifier les contrats de couches.
- [x] Exécuter Ruff lint et format sur le périmètre T10.
- [x] Exécuter mypy sur le périmètre T10 avec `--strict`.
- [x] Vérifier la couverture lignes et branches de `kadi.processing.pipeline` et les seuils du dépôt.
- [x] Vérifier le scan secrets et le scan de sécurité statique.
- [x] Vérifier les résultats réels des jobs CI, pas uniquement le statut agrégé d'un workflow contenant des jobs `continue-on-error`.
- [ ] Faire une revue du diff complet avant fusion (revue incrémentale en attente après push du commit correctif).

**Critère de sortie :** tous les contrôles bloquants réussissent ; aucune dette critique ou violation d'ADR n'est ouverte.

## 14. Critères d'acceptation T10

### API et comportement

- [x] Les six symboles T10 sont exposés depuis `kadi.processing` et présents dans `__all__`.
- [x] Les étapes sont ordonnées, validées et sérialisables.
- [x] `from_dict(to_dict(pipeline))` reconstruit une configuration équivalente.
- [x] L'exécution utilise uniquement des opérations enregistrées publiquement.
- [x] Les résultats de nettoyage, normalisation et validation sont traités selon leurs types réels.
- [x] `PipelineResult` contient un DataFrame indépendant et un `PipelineReport` conforme au contrat.
- [x] Les politiques `raise` et `continue` sont testées, y compris pour une validation non concluante.
- [x] Les rapports restituent les résultats de chaque contrôle et la provenance sans données sensibles.

### Cache et reproductibilité

- [x] Le fingerprint SHA-256 est stable pour une configuration et une source identiques.
- [x] Une modification du contenu local, d'une feuille Excel ou d'une étape invalide le cache.
- [x] Le cache hit ne déclenche ni relecture de source ni réexécution des opérations.
- [x] Le cache miss exécute le pipeline puis persiste le DataFrame et son rapport.
- [x] L'adaptateur utilise un seul `CacheStore` et respecte le TTL et la version de schéma.
- [x] Aucun objet `pickle` n'est lu ou écrit.

### Architecture et sécurité

- [x] `kadi.processing` ne dépend pas directement de `kadi.cache` ni de `kadi._types`.
- [x] L'adaptateur côté cache ne dépend pas de `kadi.processing`.
- [x] Aucun import ou appel dynamique piloté par la configuration n'est possible.
- [x] Aucun secret ne figure dans les rapports, les clés, les métadonnées, les logs ou les erreurs.
- [x] Aucune dépendance tierce n'a été ajoutée sans décision approuvée.
- [x] `pyproject.toml` et `uv.lock` sont inchangés sauf justification approuvée.

### Migration et gouvernance

- [x] Le guide de migration couvre le pipeline et l'ancien cache.
- [x] Les anciens fichiers supprimés n'ont plus de consommateurs actifs (aucune suppression prématurée : Option 6A documentée).
- [x] La recherche statique confirme l'absence de code de production v2 utilisant `pickle` (unique résidu legacy : `kadi/kidas/cache.py`, Option 6A).
- [x] G4 / DE-3 et QU-5 restent explicitement ouverts tant que les preuves et décisions attendues ne sont pas disponibles.
- [x] `kadi.processing` n'est pas promu à `quality_validated` sur la seule base de T10 si un sous-module, une porte de gouvernance ou une validation transversale reste incomplet.

## 15. Exclusions explicites

T10 ne comprend pas :

- l'implémentation des référentiels embarqués de cultures ou de marchés ;
- la création de `kadi/processing/crops.py` sans fermeture de G4 / DE-3 ;
- la modification des comportements de T7, T8 ou T9 hors correction strictement nécessaire et approuvée ;
- la refonte de `kadi.cache` ou de sa stratégie de sérialisation D-CACHE-01 ;
- l'ajout de `pickle` ou la conversion automatique des anciens caches ;
- l'introduction d'un nouveau client HTTP ou d'un accès réseau direct dans `kadi.processing` ;
- la migration globale de `kadi.weather` et `kadi.market` ;
- la suppression de `kadi/_sources/` sans audit des consommateurs des phases 4 et 5 ;
- la garantie de compatibilité avec l'API v1.x.

## 16. Décision de clôture

T10 peut être considéré comme livré lorsque le sous-module `kadi.processing.pipeline`, le port et son adaptateur, le scénario UC-7, les contrats, le guide de migration et les contrôles qualité sont tous validés et fusionnés dans `refactor/v2.0.0`.

La livraison de T10 ne ferme pas automatiquement G4 / DE-3 ou QU-5. Le statut final de `kadi.processing` dans le registre de migration doit refléter les sous-modules réellement livrés et les portes encore ouvertes. Ne pas inscrire `quality_validated` tant que les critères de validation transversale et les décisions de gouvernance nécessaires ne sont pas tous satisfaits.

### Relevé d'exécution et de revue PR #341 (2026-12-26)

- **SHA de base T10 (`refactor/v2.0.0`) :** `f30bbcd` (fusion PR #340 T9).
- **Branche de travail et PR :** `feat/processing-pipeline`, PR **#341** ouverte (non fusionnée).
- **Commit initial vérifié en CI GitHub :** `03ad9a7d`.
- **Décisions ratifiées par le mainteneur :** Option 1A (`StepReport.validation: ValidationReport | None = None`), Option 2A (`source_digest` obligatoire sur URL HTTPS mise en cache), Option 3A (`CacheStorePipelineAdapter` dans `kadi/cache.py` avec paire `data:<key>` / `meta:<key>` dans le même namespace, écriture atomique en une transaction SQLite), Option 4A (validation échouée gouvernée par `on_error`, `DataError` en mode `raise`), Option 5A (format versionné strict JSON sans repli `repr()`), Option 6A (retrait de `kadi/kidas/pipeline.py` et `kadi/kidas/cache.py` différé au lot dédié de décommissionnement de `kadi.kidas`).
- **Résultats CI GitHub constatés sur `03ad9a7d` :**
  - Contrôles bloquants : **Secrets Scan** (réussi), **Import contracts** (réussi), **Ruff ciblé** (réussi), **Mypy ciblé** (réussi), **Quality Gate** (réussi).
  - Matrice Python : Python 3.12 (`1138 passed, 1 skipped, 4 deselected`), Python 3.13 (`1138 passed, 1 skipped, 4 deselected`), Python 3.14 (`1138 passed, 1 skipped, 4 deselected`), extra Excel `.xls` (`33 passed`).
  - **Réserve réseau non bloquante (`continue-on-error: true`) :** le job d'intégration réelle `tests/integrations/ -m integration` a rapporté `2 failed, 2 passed, 3 deselected` (2 échecs de timeout / HTTP 403 sur CHIRPS dans `tests/integrations/test_weather_integration.py`, non liés à T10). Les 3 tests hors ligne UC-7 de `tests/integrations/io_processing/` ont bien été exécutés par les jobs bloquants et désélectionnés par le job réseau.
- **Correctifs de revue appliqués localement (avant push incrémental) :**
  - P1 secrets : détection normalisée des variantes (`access_token`, `refresh_token`, `client_secret`, `x-api-key`, `X-Amz-Signature`, `sig`, `aws_access_key_id`, `credential`, etc.) récursivement sur mappings et séquences ; exclusion complète de la query string des URL de `source_id`, `PipelineReport.source` et de la provenance SQLite (tout en intégrant la query non sensible dans le hash SHA-256).
  - P1 empreinte catégorielle : encodage complet de `CategoricalDtype` (`categories`, dtype des catégories et `ordered`) pour les colonnes, l'index et les niveaux de `MultiIndex`.
  - P2 suppression du fallback `repr()` : tri canonique en octets des clés de `Mapping` et rejet par `ValidationError(argument="source")` des objets Python personnalisés non pris en charge (seules les géométries `.wkb` restent acceptées).
  - P2 validation stricte du cache : vérification stricte de `pipeline_version`, `source`, `fingerprint` et des types (booléens stricts, entiers non booléens `>= 0`, statuts autorisés, flottants finis) dans `_report_from_cache_metadata()`.
  - Robustesse adaptateur : écriture atomique de `meta:` et `data:` dans une seule transaction SQLite via `CacheStore._set_many()`.
- **Contrôles locaux vérifiés après correctifs (Python 3.14.4, `.kadi_venv`) :**
  - `ruff check`, `ruff format --check`, `ruff check --select C901` (`max-complexity=10`), `mypy kadi/cache.py kadi/processing/`, `lint-imports` (5/5 contrats), `uv lock --check` : tous verts.
  - Tests ciblés `kadi.processing` + `test_cache_v2` + doctests : `227 passed` ; couverture lignes + branches : `kadi/processing/pipeline.py` 95 %, `kadi/processing` global 97 %, `kadi/cache.py` 90 %.
  - Suite complète `pytest tests/ -q` : `1142 passed, 1 skipped (xlrd absent), 4 deselected (-m integration)`.
- **Code legacy et `pickle` :** aucun `pickle` dans `kadi/processing/` ni `kadi/cache.py`. `kadi/kidas/cache.py` (lignes 15, 242, 270) reste l'unique résidu legacy contenant `pickle`, maintenu temporairement selon l'Option 6A jusqu'au retrait global de `kadi.kidas`.
- **Portes ouvertes et statut module :** `G4` / `DE-3` et `QU-5` restent ouverts (`kadi/processing/crops.py` absent). `kadi.processing` demeure au statut `in_progress` dans `module-migration-registry.json`.
- **État de clôture :** en attente de commit/push du correctif de revue, nouvelle validation CI GitHub et revue incrémentale avant fusion de la PR #341.
