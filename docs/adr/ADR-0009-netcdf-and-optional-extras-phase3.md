# ADR-0009 - Politique NetCDF, géométrie et dépendances optionnelles en Phase 3 (G3)

- **Statut :** Superseded by [ADR-0010](./ADR-0010-chirps-and-geo-optional-extra.md) (effective in Phase 4 T4, `2026-12-28`)
- **Date :** 2026-12-20
- **Décision liée :** G3 (Phase 3, T1 ; ne ferme pas D6)
- **Décideur(s) :** Mainteneur (`@delsDin`)
- **Exigences / UC concernés :** `FR-IO-10`, `FR-IO-30`, `FR-IO-31`, `FR-IO-32`, `FR-IO-33`, `FR-DA-36`, `CC-04`, `CC-07`

## Contexte

L'audit T0 (`docs/audit/phase-3/t0-audit-initial.md`, section 6.1) a établi l'état réel de `pyproject.toml` :

- `xarray>=2023.1`, `netCDF4>=1.6` et `shapely>=2.0` sont actuellement déclarés dans `dependencies` (dépendances de base).
- `rioxarray>=0.14` et `rasterio>=1.3` sont déclarés dans l'extra `[project.optional-dependencies] geospatial`.
- `xlrd<2.0` est déclaré dans l'extra `[project.optional-dependencies] xls`.

En parallèle, `FR-IO-30` et `FR-DA-36` prévoient que `read_netcdf` et `add_geometry` ne cassent pas l'import du paquet et lèvent `ConfigurationError` nommant l'extra requis si le paquet optionnel manque. La porte `D6` (périmètre géospatial complet et CHIRPS) reste ouverte jusqu'à la Phase 4.

## Problème à résoudre

Faut-il modifier `pyproject.toml` dès la Phase 3 pour déplacer `xarray`, `netCDF4` et `shapely` vers un extra (au risque d'anticiper D6 et de perturber `kadi.weather` non encore migré), ou conserver `pyproject.toml` inchangé jusqu'à D6 tout en appliquant dès maintenant la garde d'import paresseux et `ConfigurationError` ?

## Options examinées

1. **Option A : Déplacer `xarray`, `netCDF4` et `shapely` vers un extra optionnel dès Phase 3**
   - Avantages : aligne immédiatement l'installation minimale avec la cible v2 finale.
   - Inconvénients : anticipe partiellement le périmètre de D6 (nom d'extra `geo` vs `geospatial`), modifie les dépendances installées par défaut avant la migration de `kadi.weather` en Phase 4.
2. **Option B (retenue) : Conserver `pyproject.toml` inchangé jusqu'à D6, tout en imposant l'import paresseux et la garde `ConfigurationError` dès Phase 3**
   - Avantages : aucun risque de régression sur `kadi.weather` ni sur la CI existante ; préserve l'indépendance de la porte D6 ; prépare 100 % du code `kadi.io.netcdf` et `kadi.processing.normalize.add_geometry` au basculement ultérieur en extra.
   - Inconvénients : tant que D6 reste ouverte, `xarray`, `netCDF4` et `shapely` restent dans les dépendances de base ; les tests d'absence de dépendance doivent simuler l'absence d'import (comme `pyarrow` dans `tests/unit/test_cache_v2.py`).

## Décision

**Décision acceptée :** Option B.

1. **`pyproject.toml` et `uv.lock` ne sont pas modifiés pour NetCDF/shapely durant la Phase 3 :** `xarray`, `netCDF4` et `shapely` restent dans `dependencies`, l'extra `geospatial` conserve `rioxarray` et `rasterio`, et l'extra `xls` conserve `xlrd<2.0`.
2. **Imports strictement paresseux (`CC-07`) :** ni `kadi.io` ni `kadi.processing` n'importe `xarray`, `netCDF4`, `shapely` ou `xlrd` au chargement des modules. L'import n'a lieu qu'au moment de l'appel explicite à `read_netcdf`, `write_netcdf`, `add_geometry` ou à la lecture d'un fichier `.xls`.
3. **Garde `ConfigurationError` obligatoire (`FR-IO-30`, `FR-DA-36`, `FR-IO-10`) :**
   - Si `xarray` ou `netCDF4` est indisponible à l'appel de `read_netcdf` / `write_netcdf`, lever `ConfigurationError(..., key="xarray", extra="geospatial")` (ou `key="netCDF4", extra="geospatial"`).
   - Si `shapely` est indisponible à l'appel de `add_geometry`, lever `ConfigurationError(..., key="shapely", extra="geospatial")`.
   - Si `xlrd` est indisponible à la lecture d'un fichier `.xls`, lever `ConfigurationError(..., key="xlrd", extra="xls")`.
4. **Tests obligatoires :** tester les deux chemins : exécution fonctionnelle réelle (avec `xarray`/`shapely` installés) ET absence simulée par blocage d'import (`ConfigurationError` + `key` + `extra`).
5. **Statut de D6 :** la porte `D6` (CHIRPS et éventuel renommage `geospatial` -> `geo` + sortie de `xarray`/`netCDF4`/`shapely` des dépendances de base) reste explicitement **`Open`** pour la revue préalable à la Phase 4.

## Justification

Cette décision débloque immédiatement le lot T5 (`kadi.io.netcdf`) et `add_geometry` (T9), garantit l'absence d'import lourd au chargement (`CC-07`) et respecte strictement la gouvernance de la porte D6 sans décision prématurée.

## Conséquences positives

- Déblocage de T5 et T9 sans modifier `pyproject.toml` ni `uv.lock`.
- Zéro chargement de `xarray` ou `shapely` lors de `import kadi.io` ou `import kadi.processing`.
- Transition triviale vers l'extra final lorsque D6 sera tranchée en Phase 4 (un seul nom d'extra centralisé en constante interne).

## Conséquences négatives et compromis

- L'empreinte d'installation de base inclut encore `xarray`, `netCDF4` et `shapely` jusqu'à la résolution de D6.

## Impacts sur l'API, la configuration et la migration

- **API publique :** `read_netcdf` retourne un `pd.DataFrame` tabulaire (`FR-IO-31`) ; `ConfigurationError(key=..., extra=...)` documentée dans `io-contracts.md` et `processing-contracts.md`.
- **Contrats d'import / typage :** annotations sous `if TYPE_CHECKING:` si nécessaire pour éviter tout import runtime de `xarray`/`shapely`.
- **Dépendances (`pyproject.toml`, `uv.lock`) :** aucun changement en Phase 3 ; réexamen complet lors de D6.
- **Guide de migration (`docs/migration.md`) :** documenter `ConfigurationError` (en remplacement de `ImportError` / `CleanError` v1) et les extras `xls` et `geospatial`.

## Actions de suivi

- Implémenter la garde paresseuse dans T3 (`.xls`), T5 (`netcdf`) et T9 (`add_geometry`).
- Réexaminer le déplacement de `xarray`, `netCDF4` et `shapely` hors de `dependencies` et le nom final `geo` vs `geospatial` lors de la revue D6 avant Phase 4.

## Références

- [ADR-0002](./ADR-0002-io-module-name.md)
- [ADR-0003](./ADR-0003-data-module-name.md)
- [t0-audit-initial.md](../audit/phase-3/t0-audit-initial.md)
- [decision-register.md](../audit/specifications/decision-register.md)
