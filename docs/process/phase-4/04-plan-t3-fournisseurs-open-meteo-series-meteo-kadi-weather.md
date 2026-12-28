# T3 - Fournisseurs Open-Meteo et séries météo

| Champ | Valeur |
|---|---|
| Dépôt | `delsDin/kadipy` |
| Branche cible | `refactor/v2.0.0` |
| Phase | 4 - Agroclimatologie et météo |
| Lot | T3 - Fournisseurs Open-Meteo et séries météo |
| Module principal | `kadi.weather` |
| Environnement | `.kadi_venv` |
| Prérequis | T0, T1 et T2 fusionnés ; `DC-WE-05` formellement ouverte, approuvée et appliquée avant toute implémentation fonctionnelle |
| Statut | Étape 0 (`CR-0003` / `DC-WE-05`) approuvée et appliquée localement le `2026-12-28` sur `docs/phase4-t3-gate-dc-we-05` (PR documentaire à fusionner avant l'implémentation Étapes 1 à 9) |
| Livrable principal | `docs/process/phase-4/04-plan-t3-fournisseurs-open-meteo-series-meteo-kadi-weather.md` |
| Références | Plan Phase 4, plans T1/T2, `weather-contracts.md`, `EXIGENCE.md`, matrice de traçabilité, `ADR-0010` |

## 1. Objectif

Livrer la première chaîne météo v2 exploitable et testable hors réseau :

1. Récupérer les observations historiques et les prévisions quotidiennes depuis Open-Meteo.
2. Isoler le fournisseur derrière les protocoles injectables.
3. Utiliser exclusivement `kadi._http.HttpClient` pour les échanges HTTP.
4. Valider les schémas, unités, dates et valeurs physiques.
5. Construire des séries journalières continues sur des intervalles inclusifs.
6. Appliquer les règles approuvées de traitement des lacunes sans inventer de précipitations.
7. Conserver la provenance des récupérations et des observations.
8. Mettre en cache les réponses avec des TTL explicites et une horloge injectable.
9. Fournir des tests unitaires, de propriétés, de sécurité et d'intégration simulée indépendants de la disponibilité réelle d'Open-Meteo.

T3 ne réalise pas les algorithmes de phénologie, croissance, hydrologie ou sécheresse. Il livre les données normalisées que ces lots consommeront.

## 2. Porte d'entrée obligatoire : `DC-WE-05`

### 2.1 Conflit normatif historique (résolu par `CR-0003` / `DC-WE-05`)

L'orientation scientifique T1 prévoyait l'Option B pour `FR-WE-21` : interpoler les températures minimales et maximales uniquement pour les lacunes consécutives de 1 à 3 jours entre deux observations valides, conserver les précipitations manquantes à `NaN` quelle que soit la longueur de la lacune, et compter ces jours dans `WeatherSeries.missing_precip_days`.

Avant `CR-0003`, `docs/specifications/EXIGENCE.md` indiquait que les lacunes de précipitations de 1 à 3 jours étaient comblées par zéro. Ce conflit normatif a été formellement résolu le `2026-12-28` par l'ouverture, l'approbation du mainteneur et l'application de `CR-0003` (`DC-WE-05`) dans `EXIGENCE.md` (`SHA-256 f0f660da...`), `weather-contracts.md` et les matrices de traçabilité (PR #357, à fusionner avant tout code T3).

### 2.2 Conditions bloquantes

- [x] Créer ou compléter le dossier de changement `DC-WE-05` (`docs/changes/CR-0003-dc-we-05-missing-precipitation-nan.md`), lié à `FR-WE-21`.
- [x] Présenter l'Option B : aucune imputation des précipitations manquantes, conservation de `NaN` et comptage des jours manquants (`missing_precip_days`).
- [x] Justifier la distinction métier : `0 mm` est une mesure valide sans pluie ; `NaN` indique une mesure indisponible.
- [x] Décrire les impacts sur `build_daily_series`, `validate_weather_series`, `WeatherSeries`, les futurs algorithmes (T5/T6/T7) et les tests.
- [x] Obtenir l'approbation formelle du mainteneur (`2026-12-28`, `CR-0003` §7 et `docs/changes/README.md`).
- [x] Appliquer la décision dans `EXIGENCE.md` (`SHA-256 f0f660da...`), `weather-contracts.md`, le registre des décisions et les matrices de traçabilité (`USE-CASE.md` vérifié inchangé).
- [x] Vérifier la cohérence de tous les documents normatifs et archiver la preuve d'approbation (`CR-0003` ; fusion de la PR d'Étape 0 requise avant démarrage du code).

**Point d'arrêt :** tant que `DC-WE-05` n'est pas `approved` et `applied`, aucune implémentation de `series.py` ou de l'adaptation fournisseur qui construit les séries ne commence. L'orientation T1 ne remplace pas cette porte formelle.

## 3. Décisions et contrats applicables

| Sujet | Décision | Conséquence T3 |
|---|---|---|
| Source par défaut | `ADR-0010`, D6-C : Open-Meteo | Historique et prévisions utilisent Open-Meteo par défaut |
| Transport | `kadi._http.HttpClient` | Aucun `requests.get`, `urllib` ou retry local |
| Injection | `WeatherProvider`, `ForecastProvider` | Fournisseur et dépendances injectables |
| Prévisions | `FR-WE-11` | Horizon strict de 1 à 16 jours |
| Unités | `CC-13` | Colonnes anglaises avec unités explicites |
| Dates | `CC-12` | Calendrier local du Bénin ; timestamps de récupération UTC |
| Continuité | `FR-WE-20` | Une ligne par jour, bornes incluses |
| Lacunes | `FR-WE-21` après `DC-WE-05` | Interpolation des seules températures autorisées ; pluie manquante à `NaN` |
| Valeurs physiques | `FR-WE-22` | Rejet des valeurs impossibles et des infinis |
| Température moyenne | `FR-WE-24` | Calcul après traitement des lacunes |
| Provenance | `CC-05`, `CC-06`, `FR-WE-23` | `ProvenanceEntry` et source par jour |
| Cache | `FR-WE-14`, `FR-WE-15` | TTL par appel, horloge contrôlable |
| Réponses invalides | `FR-WE-16` | `SourceUnavailableError` pour schéma fournisseur incorrect |
| Compatibilité | `ADR-0004` | Aucun shim v1.x |
| Dépendances geo | `ADR-0010` | Open-Meteo ne dépend pas de l'extra `geo` |

### 3.1 Séparation T3 / T4

T3 implémente Open-Meteo et les contrats génériques des séries. Sont reportés à T4 :

- `ChirpsProvider`, téléchargement des rasters/COG CHIRPS v3.0 et dépendances de l'extra `geo` ;
- disponibilité des produits CHIRPS Final et `unpublished_dates` spécifiques à CHIRPS ;
- fusion effective CHIRPS / Open-Meteo avec `source="merged"` ;
- `SoilGridsProvider` et migration de sa logique historique ;
- migration coordonnée des dépendances `pyproject.toml` et `uv.lock` prévue par `ADR-0010`, sauf changement formel distinct nécessaire.

T3 peut définir les protocoles communs nécessaires à T4, mais ne doit pas introduire de faux fournisseur CHIRPS ni prétendre que la fusion multi-source est livrée.

## 4. Périmètre

### 4.1 Inclus

- Protocoles `WeatherProvider` et `ForecastProvider` dans `kadi.weather.providers`.
- `OpenMeteoProvider` pour Forecast et Archive.
- Validation des paramètres de requête et des réponses JSON.
- Adaptation des réponses aux colonnes canoniques et conversion des unités.
- Gestion des erreurs via `kadi._http` et les erreurs v2.
- Cache historique et prévisionnel avec TTL par appel.
- `WeatherSeries` immuable et défensif.
- `validate_weather_series` et `build_daily_series`.
- Contrat générique de `merge_precipitation_series` si livrable sans implémenter CHIRPS ; la fusion de production multi-source reste en T4.
- Provenance et compteurs de lacunes.
- Tests unitaires, de propriétés, de sécurité et d'intégration simulée.
- Documentation et matrice exigence / code / test / preuve.

### 4.2 Hors périmètre

- `ChirpsProvider`, `SoilGridsProvider` et dépendances géospatiales optionnelles.
- Fusion automatique ou fallback silencieux entre fournisseurs.
- Algorithmes de saison, GDD, ET0, ruissellement, bilan hydrique, SPI, Markov, Hurst et probabilité de pluie.
- Façade complète `Weather` et parcours UC-2 / UC-3 de bout en bout, réservés à T8.
- Simulation météo, réservée au module isolé après `DC-WE-04` en T8.
- Tables de cultures, marchés et contenants bloquées par `G4 / DE-3` et `QU-5`.
- Suppression globale de `tests/weather/` ou retrait des composants historiques partagés.

## 5. Architecture et responsabilités

```text
kadi/weather/
├── __init__.py
├── location.py              # T2 : Location validée et immuable
├── _benin_boundary.py       # T2 : géométrie ADM0 compilée
├── providers.py             # T3 : protocoles + OpenMeteoProvider
├── series.py                # T3 : validation, continuité, fusion contractuelle
└── session.py               # T2 : Weather sans I/O ; évolution minimale si requise
```

### 5.1 `providers.py`

Définir ou compléter les protocoles conformément au contrat public et implémenter `OpenMeteoProvider`. Le fournisseur accepte `HttpClient`, `CacheStore` et une horloge injectés, expose `source_name = "open-meteo"`, et ne contient aucune logique agroclimatique.

Signatures contractuelles :

```python
class WeatherProvider(Protocol):
    source_name: str

    def fetch_history(
        self,
        location: Location,
        *,
        start: date,
        end: date,
        ttl_s: float = 31_536_000.0,
    ) -> WeatherSeries: ...


class ForecastProvider(Protocol):
    source_name: str

    def fetch_forecast(
        self,
        location: Location,
        *,
        days: int = 7,
        ttl_s: float = 86_400.0,
    ) -> WeatherSeries: ...
```

Ne pas ajouter de paramètres publics non prévus sans justification et décision documentée.

### 5.2 `series.py`

Valider les données sans les modifier, normaliser l'index journalier, construire le calendrier complet, détecter les doublons, valider les domaines physiques, interpoler les seules lacunes de température autorisées, conserver les précipitations manquantes à `NaN`, calculer `temp_mean_c` et les compteurs, puis produire un `WeatherSeries` défensif. Cette logique doit rester indépendante du réseau.

### 5.3 `session.py`

T2 a livré une construction `Weather` sans effets de bord. T3 ne doit pas dégrader cette garantie. Les changements admis se limitent à la compatibilité des protocoles injectés et au branchement des opérations explicites de récupération. La construction de `Weather(...)` ne doit déclencher ni réseau, ni lecture de fichier, ni initialisation du cache, ni résolution prématurée de configuration. La façade scientifique complète reste T8.

## 6. Contrat Open-Meteo

### 6.1 Endpoints et variables

| Usage | Endpoint | Variables quotidiennes requises |
|---|---|---|
| Prévision | `https://api.open-meteo.com/v1/forecast` | `temperature_2m_min`, `temperature_2m_max`, `precipitation_sum`, `precipitation_probability_max` |
| Historique | `https://archive-api.open-meteo.com/v1/archive` | `temperature_2m_min`, `temperature_2m_max`, `precipitation_sum` |

Les URLs sont centralisées et testables. Les échanges passent par `kadi._http.HttpClient` avec ses règles de timeout, retry borné, HTTPS et erreurs.

### 6.2 Paramètres de requête

- Utiliser `Location` (`latitude=lat`, `longitude=lon`).
- Utiliser les dates ISO `YYYY-MM-DD` et des intervalles historiques inclusifs.
- Demander les variables quotidiennes contractuelles.
- Pour les prévisions, transmettre `forecast_days` après validation.
- Fixer explicitement le fuseau de réponse conforme au calendrier local du Bénin (`Africa/Porto-Novo`) ou une stratégie équivalente vérifiée.
- Ne pas laisser un fuseau implicite modifier le jour civil d'une observation.
- Les variables optionnelles de Penman-Monteith ne sont demandées que lorsqu'un appel les nécessite ; elles ne doivent pas rendre T3 dépendant de T6.

### 6.3 Horizon de prévision

`days=1` et `days=16` sont acceptés. `days=0` et `days=17` sont rejetés. Les booléens, types non entiers et valeurs invalides sont rejetés selon les conventions du dépôt. L'erreur est `kadi.errors.ValidationError(argument="days")`, avant toute requête. Aucun plafonnement silencieux ni correction automatique.

### 6.4 Schéma de réponse

Vérifier la présence de `daily`, `time` et des tableaux requis, l'égalité de leurs longueurs, les dates valides et les types convertibles. Une réponse non JSON, une clé obligatoire absente ou des tableaux incompatibles produisent `SourceUnavailableError(source="open-meteo")`. Ne jamais transformer une réponse invalide en DataFrame vide, série de zéros ou données simulées.

### 6.5 Unités canoniques

| Champ Open-Meteo | Colonne KadiPy | Unité |
|---|---|---|
| `temperature_2m_min` | `temp_min_c` | °C |
| `temperature_2m_max` | `temp_max_c` | °C |
| `precipitation_sum` | `precip_mm` | mm/jour |
| `precipitation_probability_max` | `precip_prob_pct` | % |
| Calcul KadiPy | `temp_mean_c` | °C |

`precip_prob_pct` est le maximum des probabilités horaires de précipitation supérieure au seuil Open-Meteo. Ce champ n'est pas une probabilité d'accumulation journalière et ne doit pas être présenté ni consommé comme tel. Conserver la précision `float64` ; aucun arrondi d'affichage avant les traitements.

### 6.6 Licence et conditions d'utilisation

Documenter séparément la licence ERA5 et les conditions de l'API Open-Meteo hébergée. Mentionner explicitement les restrictions de l'offre gratuite, notamment l'usage non commercial, et les conditions requises pour un déploiement commercial. Ne pas présenter l'accès gratuit comme automatiquement autorisé pour un usage commercial ; référencer les conditions officielles applicables à la livraison.

## 7. Contrat des séries journalières

### 7.1 Index et calendrier

- `DatetimeIndex` nommé `date`, trié, sans doublons et normalisé à minuit.
- Calendrier journalier du Bénin, sans fuseau dans l'index final.
- Intervalle `[start, end]` inclusif.
- Gestion native des années bissextiles.
- Les dates absentes du fournisseur sont matérialisées dans le calendrier avec des valeurs manquantes, pas des mesures inventées.

### 7.2 Colonnes canoniques

| Colonne | Type | Domaine |
|---|---|---|
| `precip_mm` | `float64` | fini `>= 0` ou `NaN` |
| `temp_min_c` | `float64` | `[-5, 55]` ou `NaN` |
| `temp_max_c` | `float64` | `[-5, 55]` ou `NaN`, et `>= temp_min_c` si les deux sont finies |
| `temp_mean_c` | `float64` | moyenne des deux températures |
| `precip_prob_pct` | `float64` | `[0, 100]` ou `NaN`, prévisions seulement |
| `source` | `str` / `object` | identifiant non vide par jour |

Les colonnes optionnelles de rayonnement, vent et humidité ne sont présentes que lorsqu'elles sont demandées et documentées.

### 7.3 Validation physique

Lever `ValidationError` avec la colonne ou l'argument fautif pour les températures finies hors de `[-5, 55]`, `temp_min_c > temp_max_c`, précipitations négatives, probabilités hors de `[0, 100]`, valeurs infinies, dates invalides, doublons ou types non normalisables. Distinguer une donnée manquante dans une réponse structurellement valide d'un champ requis absent.

### 7.4 Politique des lacunes après `DC-WE-05`

| Variable | Lacune | Traitement |
|---|---:|---|
| `temp_min_c` / `temp_max_c` | 1 à 3 jours | interpolation linéaire entre deux observations valides |
| Températures | 4 jours ou plus | conserver `NaN` |
| Températures | bord de série sans deux bornes valides | conserver `NaN` |
| `precip_mm` | toute longueur | conserver `NaN`, jamais `0.0` |
| `precip_prob_pct` | toute longueur | conserver `NaN`, aucune imputation implicite |

`filled_temp_gap_days` compte les valeurs de température effectivement interpolées selon une convention documentée. `missing_precip_days` compte les jours du calendrier final où `precip_mm` est manquant. Une mesure `0.0 mm` reste valide et ne doit jamais être confondue avec une absence de mesure.

### 7.5 Température moyenne

Calculer `temp_mean_c = (temp_min_c + temp_max_c) / 2.0` après interpolation. Si l'une des deux températures manque, `temp_mean_c` reste manquante.

## 8. Résultat `WeatherSeries`

Respecter le modèle public du contrat :

```python
@dataclass(frozen=True, slots=True)
class WeatherSeries:
    data: InitVar[pd.DataFrame]
    location: Location
    start_date: date
    end_date: date
    source: str
    unpublished_dates: tuple[date, ...]
    filled_temp_gap_days: int
    missing_precip_days: int
    simulated: bool
    input_provenance: tuple[ProvenanceEntry, ...]
    _data: pd.DataFrame = field(init=False, repr=False, compare=False)

    def __post_init__(self, data: pd.DataFrame) -> None: ...

    def to_dataframe(self) -> pd.DataFrame: ...
```

Règles : `frozen=True`, `slots=True`, copie défensive à la construction, aucun attribut public `.data` mutable, et `to_dataframe()` retourne une copie profonde neuve. Modifier le DataFrame d'entrée ou une copie retournée ne modifie ni le résultat ni le cache de session. Les métadonnées doivent concorder avec les données. `input_provenance` est un tuple ; `simulated=False` pour Open-Meteo réel. L'égalité compare les champs publics et le contenu tabulaire, pas l'identité mémoire. Ne pas remplacer ce modèle par un wrapper générique.

## 9. Cache et comportement temporel

| Donnée | TTL par défaut | Paramètre |
|---|---:|---|
| Prévision | 86 400 s (24 h) | `ttl_s` surchargeable |
| Historique | 31 536 000 s (365 j) | `ttl_s` surchargeable |

- Utiliser `kadi.cache.CacheStore`, jamais le cache SQLite historique.
- Injecter l'horloge pour rendre les expirations déterministes.
- Rejeter les TTL booléens, négatifs ou non finis selon les conventions du projet.
- La clé distingue au minimum type de requête, localité, dates ou horizon, variables et paramètres influant sur la réponse.
- Une entrée valide est servie sans HTTP ; une entrée expirée déclenche une nouvelle récupération.
- Une erreur réseau ne crée pas une entrée cache valide.
- Ne pas servir une entrée expirée comme fraîche et ne pas partager une entrée entre localités ou périodes différentes.
- Ne pas muter un résultat déjà retourné lors d'une nouvelle requête.
- Respecter ADR-0008 : aucun `pickle`.

## 10. Provenance et traçabilité

Chaque récupération produit un `ProvenanceEntry` avec `source="open-meteo"`, un timestamp UTC timezone-aware, l'identité de l'endpoint et les paramètres utiles sans secret. `simulated=False`. La série expose `input_provenance` et la colonne `source` identifie la source des observations. Aucun secret, jeton ou en-tête d'autorisation ne doit apparaître dans les logs, la provenance, les erreurs ou les clés de cache. Ne pas fabriquer de provenance CHIRPS ou fusionnée en T3.

## 11. Gestion des erreurs

| Situation | Comportement |
|---|---|
| `days` hors `[1, 16]` | `ValidationError(argument="days")` avant requête |
| `start > end` | `ValidationError` avant requête |
| Coordonnées invalides | rejet par `Location` / `ValidationError` |
| Timeout ou transport | erreur v2 cohérente, sans fallback |
| HTTP non réussi | erreur normalisée par `kadi._http` / `SourceUnavailableError` selon contrat |
| Réponse non JSON | `SourceUnavailableError(source="open-meteo")` |
| Clé ou variable obligatoire absente | `SourceUnavailableError(source="open-meteo")` |
| Longueurs incompatibles | `SourceUnavailableError(source="open-meteo")` |
| Valeur physique impossible | `ValidationError` |
| Cache expiré | nouvelle requête |
| Cache valide | résultat sans requête |
| Extra `geo` absent | aucun effet sur Open-Meteo |

Aucun fallback vers CHIRPS, zéro, valeur par défaut ou série synthétique lors d'un échec Open-Meteo.

## 12. Plan d'exécution détaillé

### Étape 0 - Préparation et portes formelles

- [x] Vérifier que T0, T1 et T2 sont présents sur `refactor/v2.0.0`.
- [x] Vérifier les SHA de fusion T2 et l'état de la branche (PR #354 `e201b04`, PR #355 `34a5960`, PR #356 `9cdaba7`).
- [x] Vérifier l'état réel de `DC-WE-05` dans le dossier de changement et le registre.
- [x] Ouvrir, approuver et appliquer `DC-WE-05` (`CR-0003`) dans les documents normatifs (`EXIGENCE.md` SHA-256 `f0f660da...`).
- [x] Vérifier la cohérence de `FR-WE-21` dans `EXIGENCE.md`, `USE-CASE.md` (inchangé), `weather-contracts.md` et les matrices.
- [x] Confirmer que D6-C et ADR-0010 restent applicables.
- [x] Rappeler `G4 / DE-3`, `QU-5`, `SPEC-006`, `D7`, consultations externes, `DC-WE-03` et `DC-WE-04`.
- [x] Archiver les preuves avant le premier changement fonctionnel (`docs/changes/CR-0003-dc-we-05-missing-precipitation-nan.md` ; fusion PR d'Étape 0 avant code).

**Point d'arrêt :** si `DC-WE-05` n'est pas appliquée, arrêter avant toute implémentation de `series.py` ou de construction des séries.

### Étape 1 - Baseline et inventaire

- [ ] Activer `.kadi_venv` et relever versions Python/dépendances.
- [ ] Exécuter les tests fournisseurs et séries existants.
- [ ] Exécuter `tests/weather/` sans suppression ni déplacement massif.
- [ ] Relever passed, failed, skipped, deselected, warnings et durée.
- [ ] Exécuter Ruff, format check, mypy strict ciblé, import-linter et couverture.
- [ ] Examiner `HttpClient`, `CacheStore`, `Settings`, `ProvenanceEntry` et erreurs v2.
- [ ] Inventorier les oracles déjà gelés dans `tests/reference/`.
- [ ] Identifier les tests à conserver, migrer, remplacer ou déclarer obsolètes.
- [ ] Produire une baseline T3 distincte des chiffres T0/T2.

**Sortie :** baseline reproductible et inventaire des écarts.

### Étape 2 - Protocoles fournisseurs

- [ ] Relire les signatures `WeatherProvider` et `ForecastProvider`.
- [ ] Vérifier l'importabilité de `Location`, `WeatherSeries` et `ProvenanceEntry` sans effet de bord.
- [ ] Définir les dépendances injectées et leur cycle de vie.
- [ ] Ne pas imposer l'implémentation CHIRPS en T3.
- [ ] Ajouter des tests de conformité d'un faux fournisseur.

**Sortie :** protocoles stables, indépendants du réseau.

### Étape 3 - Client Open-Meteo

- [ ] Implémenter Forecast et Archive.
- [ ] Construire les paramètres de requête de manière déterministe.
- [ ] Utiliser exclusivement `kadi._http.HttpClient`.
- [ ] Centraliser validation des dates, coordonnées et horizons.
- [ ] Demander les variables quotidiennes contractuelles.
- [ ] Valider le JSON avant de construire un DataFrame.
- [ ] Convertir les champs vers les unités canoniques.
- [ ] Normaliser les dates selon le calendrier du Bénin.
- [ ] Construire la provenance UTC.
- [ ] Normaliser les erreurs de transport et réponses invalides.
- [ ] Tester les réponses de référence et les réponses malformées.

**Sortie :** `OpenMeteoProvider` opérationnel avec transport injectable.

### Étape 4 - Cache

- [ ] Utiliser `CacheStore` et ses contrats existants.
- [ ] Définir des clés distinctes Forecast / Archive.
- [ ] Appliquer TTL par défaut et surchargeables.
- [ ] Injecter une horloge déterministe.
- [ ] Tester cache froid, chaud et expiration.
- [ ] Vérifier qu'une erreur réseau ne crée pas de cache de succès.
- [ ] Vérifier l'isolation des localités, périodes, horizons et variables.
- [ ] Vérifier l'absence de `pickle` et de cache `_legacy`.

**Sortie :** cache vérifiable sans réseau réel et conforme à ADR-0008.

### Étape 5 - `WeatherSeries` et validation

- [ ] Implémenter le résultat immuable avec `InitVar` et stockage privé.
- [ ] Garantir les copies défensives à la construction et à la lecture.
- [ ] Implémenter `validate_weather_series`.
- [ ] Valider types, index, doublons, unités et domaines physiques.
- [ ] Préserver les valeurs manquantes légitimes.
- [ ] Vérifier la non-mutation des entrées.
- [ ] Tester l'égalité de résultats tabulaires équivalents.

**Sortie :** modèle de série immuable et validateur indépendant du fournisseur.

### Étape 6 - Construction journalière

- [ ] Implémenter `build_daily_series` selon la signature contractuelle.
- [ ] Normaliser `start` et `end` et vérifier leur ordre.
- [ ] Construire le calendrier quotidien complet, bornes incluses.
- [ ] Réindexer sans inventer de mesures.
- [ ] Interpoler uniquement les lacunes de température de 1 à 3 jours entre deux observations valides.
- [ ] Laisser les lacunes de température de 4 jours ou plus et les lacunes de bord à `NaN`.
- [ ] Conserver toutes les précipitations manquantes à `NaN` après application de `DC-WE-05`.
- [ ] Calculer `temp_mean_c` après interpolation.
- [ ] Calculer et vérifier les compteurs de lacunes.
- [ ] Associer source et provenance.
- [ ] Ajouter des tests de propriétés sur continuité, compteurs et non-imputation.

**Sortie :** séries quotidiennes déterministes et explicites sur les valeurs manquantes.

### Étape 7 - Intégration limitée

- [ ] Faire retourner `WeatherSeries` par le fournisseur selon les protocoles.
- [ ] Vérifier dates, source, provenance et compteurs.
- [ ] Vérifier que le fournisseur ne contient aucune logique scientifique.
- [ ] Vérifier que `Weather(...)` reste sans I/O.
- [ ] Vérifier que le réseau n'est sollicité qu'à l'appel opérationnel.
- [ ] Tester faux `HttpClient`, faux cache et horloge injectée.
- [ ] Limiter les modifications de `session.py` au strict nécessaire.

**Sortie :** chaîne Open-Meteo testable avec dépendances simulées.

### Étape 8 - Documentation et traçabilité

- [ ] Documenter endpoints, variables, unités, limites et conditions d'utilisation.
- [ ] Documenter la signification de `precip_prob_pct`.
- [ ] Documenter la politique des lacunes issue de `DC-WE-05`.
- [ ] Documenter TTL, clés de cache et provenance.
- [ ] Mettre à jour `weather-requirements-tests-matrix.csv` avec les tests exacts.
- [ ] Distinguer implémenté, partiel, bloqué et non applicable.
- [ ] Mettre à jour les plans T3 et Phase 4 sans marquer T4 terminé.
- [ ] Conserver les réserves et consultations externes ouvertes.

**Sortie :** documentation synchronisée et traçabilité démontrable.

### Étape 9 - Audit, CI et clôture

- [ ] Exécuter les tests ciblés localement dans `.kadi_venv`.
- [ ] Exécuter les tests complets pertinents.
- [ ] Vérifier Python 3.12, 3.13 et 3.14 en CI.
- [ ] Vérifier Ruff, format, mypy strict ciblé, import-linter, couverture et sécurité.
- [ ] Vérifier que les tests simulés bloquants sont verts.
- [ ] Exécuter les tests réseau réels séparément avec timeout explicite.
- [ ] Ne pas déclarer réussi un test ignoré, expiré ou échoué sous `continue-on-error`.
- [ ] Archiver les logs et résultats du SHA exact.
- [ ] Revoir le diff exact, commentaires et threads.
- [ ] Clôturer T3 seulement après correction des findings bloquants et preuve de DoD.

**Sortie :** lot fusionnable avec preuves de tests, qualité, sécurité et traçabilité.

## 13. Stratégie de tests

### 13.1 Organisation cible

```text
tests/
├── unit/
│   └── weather/
│       ├── test_providers.py
│       ├── test_open_meteo_provider.py
│       ├── test_series.py
│       └── test_weather_series.py
├── property/
│   └── weather/
│       ├── test_series_properties.py
│       └── test_gap_filling_properties.py
├── security/
│   └── test_weather_io.py
└── integrations/
    └── test_open_meteo_transport.py
```

Chemins indicatifs à confronter à l'arborescence réelle. Ne pas créer de doublons. Conserver `tests/weather/` tant que chaque test historique n'a pas été migré, remplacé ou déclaré obsolète avec justification. T3 ne justifie pas la suppression du répertoire complet.

### 13.2 Tests unitaires Open-Meteo

Couvrir : construction des requêtes Forecast/Archive ; mapping des variables et unités ; dates inclusives ; horizons 1 et 16 acceptés, 0 et 17 rejetés ; booléens et types incorrects ; `daily`, `time` ou variables requises absents ; tableaux de tailles différentes ; dates invalides ou dupliquées ; réponse non JSON ; erreurs HTTP et timeout ; absence de fallback ; provenance UTC ; source stable `open-meteo`.

### 13.3 Tests de séries

Couvrir : calendrier continu et bornes inclusives ; période invalide ; index non trié et doublons ; lacunes de 1, 2, 3 et 4 jours ; lacunes en début et fin ; interpolation indépendante des températures ; `temp_mean_c` après interpolation ; précipitations `NaN` conservées ; zéro mesuré conservé ; compteurs exacts ; valeurs négatives, infinies et hors plage ; `temp_min_c > temp_max_c` ; probabilités hors `[0, 100]` ; absence de mutation du DataFrame source.

### 13.4 Immutabilité

Vérifier que modifier le DataFrame donné au constructeur ne modifie pas `WeatherSeries`, qu'une copie retournée par `to_dataframe()` ne modifie pas le résultat, que deux appels retournent des objets indépendants, que le cache n'est pas mutable par l'appelant et que métadonnées et données restent cohérentes.

### 13.5 Cache

Couvrir miss, hit, expiration, TTL personnalisé, clés distinctes par localité/période/horizon, erreur non mise en cache comme succès, horloge contrôlée, absence de cache SQLite historique et absence de `pickle`.

### 13.6 Sécurité et effets de bord

- Importer `kadi.weather` sans réseau, lecture/écriture fichier ou accès environnemental non autorisé.
- Construire `Location` et `Weather` sans I/O.
- Vérifier qu'aucun fournisseur n'est appelé avant une méthode opérationnelle.
- Vérifier qu'aucune dépendance `geo` n'est importée par Open-Meteo.
- Vérifier l'absence de secrets dans logs, erreurs et métadonnées.
- Vérifier l'absence d'import des modules historiques interdits dans les nouveaux modules T3.

### 13.7 Réseau réel

Les tests avec transport simulé sont les tests bloquants de référence. Les tests réseau réels sont complémentaires. En cas d'échec, relever endpoint, statut, délai et erreur ; distinguer panne fournisseur, réseau, rate limit et défaut KadiPy ; ne pas activer de fallback silencieux ; ne pas déclarer le test réussi si le job est `continue-on-error`.

## 14. Matrice exigences / preuves

| Exigence | Élément T3 | Preuve attendue |
|---|---|---|
| `FR-WE-10` | `OpenMeteoProvider.fetch_history` / `fetch_forecast` | Transport simulé et réponses de référence |
| `FR-WE-11` | Validation de `days` entre 1 et 16 | Tests 0, 1, 16, 17 et types invalides |
| `FR-WE-14` | Cache des fournisseurs | Tests cache froid/chaud et expiration |
| `FR-WE-15` | TTL par défaut et surchargeable | Horloge contrôlée |
| `FR-WE-16` | Validation du schéma | JSON invalide, clés absentes, tailles incompatibles |
| `FR-WE-20` | `build_daily_series` | Calendrier sans trou |
| `FR-WE-21` | Lacunes et politique DC-WE-05 | Tests d'interpolation et absence d'imputation pluie |
| `FR-WE-22` | `validate_weather_series` | Tests des domaines physiques |
| `FR-WE-23` | Source par jour et contrat de fusion | Provenance mono-source ; fusion effective multi-source en T4 |
| `FR-WE-24` | `temp_mean_c` | Tests arithmétiques et données manquantes |
| `CC-05` | Champ `simulated` | `False` pour Open-Meteo réel |
| `CC-06` | `input_provenance` | Structure et UTC |
| `CC-07` | Import sans I/O | Sous-processus et surveillance |
| `CC-08` à `CC-10` | Transport `kadi._http` | Timeout, HTTPS et retry borné |
| `CC-12` | Dates et timestamps | Fuseau local / UTC |
| `CC-13` | Colonnes avec unités explicites | Tests de schéma |

Ne pas marquer `FR-WE-23` entièrement terminée tant que la fusion réelle CHIRPS / Open-Meteo n'est pas livrée en T4. Distinguer la provenance mono-source de la fusion multi-source.

## 15. Critères d'acceptation

- [x] `DC-WE-05` (`CR-0003`) est formellement `approved` et `applied` (`2026-12-28`, fusion PR Étape 0 requise avant démarrage du code T3).
- [ ] `OpenMeteoProvider` implémente les protocoles contractuels.
- [ ] Tous les appels HTTP passent par `kadi._http`.
- [ ] Forecast et Archive sont couverts par des tests simulés.
- [ ] Horizon strict de 1 à 16 jours.
- [ ] Réponses invalides rejetées selon le contrat.
- [ ] Colonnes et unités canoniques respectées.
- [ ] Dates conformes aux conventions du contrat.
- [ ] Séries continues sur bornes inclusives.
- [ ] Températures interpolées uniquement dans les cas autorisés.
- [ ] Précipitations manquantes conservées à `NaN` et comptées.
- [ ] `WeatherSeries` immuable et défensif.
- [ ] Provenance et sources conservées.
- [ ] TTL par défaut et personnalisés vérifiés.
- [ ] Aucun fallback implicite vers CHIRPS, zéro ou simulation.
- [ ] `Weather(...)` conserve sa garantie zéro I/O.
- [ ] Aucun import circulaire ou dépendance interdite.
- [ ] Matrice de traçabilité fondée sur des preuves réelles.
- [ ] Tests ciblés et CI Python 3.12/3.13/3.14 verts.
- [ ] Échecs réseau non bloquants correctement qualifiés.
- [ ] Aucun finding P1/P2 non résolu.

## 16. Risques et maîtrise

| Risque | Effet | Mesure |
|---|---|---|
| `DC-WE-05` non appliquée | Contradiction normative | Bloquer le code jusqu'à approbation et synchronisation |
| Confusion `0.0` / `NaN` | Biais pluviométrique | Tests explicites et compteur de manquants |
| Décalage de fuseau | Mauvais jour d'observation | Fuseau explicite et tests de dates civiles |
| Réponse API incomplète | Série corrompue | Validation avant conversion |
| Rate limit / timeout | Échecs intermittents | `kadi._http`, timeout et retry borné |
| Cache mal indexé | Données d'une autre requête | Clés complètes et tests d'isolation |
| Cache expiré présenté comme frais | Données anciennes | Horloge contrôlée et tests d'expiration |
| Mutation d'un DataFrame | Corruption des résultats/cache | Copies défensives |
| `requests` direct | Transport non gouverné | Import-linter et tests |
| Confusion probabilité horaire/journalière | Interprétation incorrecte | `precip_prob_pct` documenté |
| CHIRPS anticipé | Dépendances et périmètre instables | Reporter à T4 |
| Suppression de tests historiques | Régression | Migration test par test |

## 17. Règles de réalisation et de revue

- Travailler dans `.kadi_venv`.
- Respecter Ruff, pytest et mypy strict sur le périmètre migré.
- Noms de classes, fonctions, variables et modules en anglais.
- Docstrings techniques en anglais, style Google, conformément à ADR-0006.
- Pas de shim de compatibilité v1.x et pas de `pickle`.
- Pas de transport HTTP direct hors `kadi._http`.
- Ne pas modifier `kadi.market` dans ce lot.
- Ne pas retirer les modules historiques partagés.
- Ne pas supprimer `tests/weather/` en bloc.
- Toute modification de signature publique doit être confrontée à `weather-contracts.md`.
- Toute modification d'extra ou de dépendance doit être coordonnée avec ADR-0010 et T4.
- Chaque PR précise exigences couvertes, tests, décisions appliquées et réserves.
- La revue porte sur le SHA exact, les fichiers, le diff, les commentaires, les threads et les logs CI.

## 18. Réserves à conserver ouvertes

T3 ne clôt pas :

- `G4 / DE-3` : référentiels de cultures, nomenclature et poids de contenants ;
- `QU-5` : gouvernance des référentiels ;
- `SPEC-006` : clarifications `CC-01`, `CC-02` et `FR-DA-30` ;
- `D7` : modèle de prévision de prix, porte de Phase 5 ;
- `DC-WE-03` : classes SPI, porte avant T7 ;
- `DC-WE-04` : simulation isolée, porte avant T8 ;
- consultations agronome / climatologue, géomaticien et conseiller terrain selon les sujets ;
- CHIRPS v3.0, SoilGrids et extra `geo`, périmètre T4.

`kadi.weather` demeure `not_started` dans le registre de migration tant que le lot complet n'est pas accepté. Une réserve ne se clôture que par décision explicite et preuve documentée. La clôture de T3 ne vaut pas validation scientifique externe.

## 19. Définition de terminé (DoD)

- [x] Porte `DC-WE-05` (`CR-0003`) satisfaite et preuve conservée (`2026-12-28`, PR Étape 0 à fusionner avant code T3).
- [ ] Baseline T3 archivée.
- [ ] Protocoles fournisseurs conformes au contrat.
- [ ] `OpenMeteoProvider` implémenté sur `kadi._http`.
- [ ] Cache conforme aux TTL et sans `pickle`.
- [ ] `WeatherSeries` immuable et défensif.
- [ ] Validation et séries conformes à `FR-WE-20` à `FR-WE-24`.
- [ ] Tests unitaires, propriétés, sécurité et intégration simulée ajoutés.
- [ ] Tests historiques pertinents préservés ou migrés avec traçabilité.
- [ ] Documentation Open-Meteo, licence et unités mise à jour.
- [ ] Matrice exigences / tests / preuves mise à jour.
- [ ] Ruff, format, mypy ciblé, import-linter et couverture vérifiés.
- [ ] CI Python 3.12, 3.13 et 3.14 verte.
- [ ] Résultats des tests réseau réels correctement qualifiés.
- [ ] Revue finale sans finding P1/P2 ouvert.
- [ ] Réserves et consultations externes toujours visibles.
- [ ] PR fusionnée dans `refactor/v2.0.0` avec SHA et preuves archivés.

## 20. Ordre de livraison recommandé

1. `DC-WE-05` : dossier de changement, approbation et application normative.
2. Baseline T3 et inventaire des contrats existants.
3. Protocoles fournisseurs et tests de conformité.
4. `OpenMeteoProvider` et tests du transport simulé.
5. Cache et tests TTL.
6. `WeatherSeries` et validation des données.
7. Construction journalière et politique des lacunes.
8. Intégration minimale avec les dépendances injectées de `Weather`.
9. Documentation, matrice de traçabilité et audit.
10. Revue finale et fusion.

L'ordre est intentionnel : la politique des données manquantes est approuvée avant le code, le fournisseur est testé avant l'intégration et les séries restent indépendantes du réseau.
