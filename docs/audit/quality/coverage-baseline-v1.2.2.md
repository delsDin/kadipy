# Référence initiale de couverture de code `kadi/` (Phase 1, baseline v1.2.2)

**Date :** 2026-12-14
**Branche :** `refactor/v2.0.0`
**Configuration :** `[tool.pytest.ini_options]` et `[tool.coverage.*]` dans `pyproject.toml`
**Commande exécutée :** `uv run --locked python -m pytest tests/ --cov=kadi --cov-branch --cov-report=term -q`

## 1. Résumé global mesuré

- **Tests exécutés :** `562 passed, 4 deselected` (`4` tests `@pytest.mark.integration` exclus par défaut).
- **Instructions (`Stmts`) :** `4736` (`983` non couvertes).
- **Branches (`Branch`) :** `1324` (`284` partielles).
- **Couverture totale (lignes + branches) :** **77 %**.
- **Seuil CI actuel ([tests.yml](../../../.github/workflows/tests.yml)) :** `--cov-fail-under=70` (conservé pendant la transition ; aucun nouveau seuil arbitraire n'est imposé avant migration des modules).

## 2. Zones principales sous 75 % (dette v1.2.2 identifiée)

| Fichier | Instructions | Manquantes | Branches | Partielles | Couverture |
|---|---:|---:|---:|---:|---:|
| `kadi/weather/phenology.py` | 233 | 100 | 74 | 14 | 54 % |
| `kadi/kidas/sources/__init__.py` | 18 | 7 | 2 | 0 | 55 % |
| `kadi/weather/__init__.py` | 15 | 5 | 2 | 0 | 59 % |
| `kadi/kidas/sources/api_source.py` | 109 | 36 | 20 | 2 | 66 % |
| `kadi/weather/data.py` | 244 | 71 | 66 | 14 | 68 % |
| `kadi/weather/session.py` | 157 | 47 | 36 | 10 | 69 % |
| `kadi/weather/hydrology.py` | 154 | 38 | 20 | 1 | 73 % |

## 3. Règles d'exclusion `coverage.py` (`pyproject.toml`)

Exclusions strictement limitées aux blocs non exécutables ou de typage :
- `pragma: no cover`
- `if TYPE_CHECKING:`
- `if __name__ == .__main__.:`

## 4. Critères de passage vers un seuil global supérieur

Un relèvement du seuil bloquant global (au-delà de 70 %) ne sera décidé par le mainteneur qu'après migration des modules en Phases 2 à 5 et mesure consolidée sur la nouvelle architecture v2.0.0.
