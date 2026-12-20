# 03 — Décision relative à la désérialisation `pickle`

| Champ | Valeur |
|---|---|
| Projet | KadiPy 2.0.0 |
| Sujet | Retrait de la sérialisation et de la désérialisation `pickle` |
| Branche concernée | `refactor/v2.0.0` |
| Phase de décision | Phase 2 — Socle technique |
| Phase d'exécution retenue | Phase 3 — `kadi.io` et `kadi.processing` |
| Statut | Décision retenue |
| Date | 19 décembre 2026 |

## 1. Décision

Le retrait de la désérialisation `pickle` de l'ancien paquet `kadi.kidas` est reporté à la **Phase 3** de la refactorisation.

Aucune réécriture intermédiaire de `kadi/kidas/cache.py` ne sera réalisée pour remplacer `pickle.loads()` : ce module appartient à un paquet destiné à être supprimé et remplacé. La sérialisation `pickle` associée (`pickle.dumps()`) sera donc retirée en même temps que l'ancien mécanisme de cache.

Cette décision ne signifie pas que `pickle` est accepté dans la nouvelle architecture. Il est exclu du socle technique de la Phase 2 et devra être absent de l'ensemble du code de production à l'issue de la migration de la Phase 3.

## 2. Constat technique

L'audit du dépôt a établi les éléments suivants :

- Le nouveau socle technique (`kadi.errors`, `kadi.config`, `kadi.cache`, `kadi._http` et `kadi._types`) ne recourt pas à `pickle`.
- Le nouveau `kadi.cache.CacheStore` utilise Arrow IPC lorsque `pyarrow` est disponible et un repli JSON pour l'écriture des DataFrames lorsque cette dépendance est absente. Les charges utiles non tabulaires sont encodées en JSON.
- L'utilisation restante de `pickle` en production se trouve dans l'ancien `kadi.kidas.cache` : `_pack()` sérialise les DataFrames avec `pickle.dumps()`, puis les compresse ; `_unpack()` décompresse les données et les restaure avec `pickle.loads()`.
- L'ancien `kadi.kidas.pipeline` dépend de ce cache.
- `kadi.io` dépend encore de `kadi.kidas.sources`. Le paquet `kadi.kidas` ne peut donc pas être supprimé avant le découplage de `kadi.io`.

Le maintien temporaire de ce code est limité à l'ancien paquet en cours de remplacement. Il ne doit pas devenir une dépendance du nouveau socle ni des nouveaux composants.

## 3. Raisons de la décision

### 3.1 Éviter de modifier un composant destiné à disparaître

L'ancien `kadi.kidas.cache` ne constitue pas la cible architecturale. Le modifier maintenant pour remplacer son mécanisme de désérialisation créerait une étape transitoire qui serait ensuite supprimée avec le paquet.

La règle retenue est donc la suivante : **ne pas investir dans la modification d'un fichier dont la suppression ou le remplacement est prévu ; réaliser directement son remplacement au moment de la migration.**

### 3.2 Utiliser le cache déjà approuvé

La nouvelle architecture possède déjà `kadi.cache.CacheStore` et son format de stockage documenté. Le futur pipeline de `kadi.processing` devra utiliser ce composant, au lieu de conserver ou de réimplémenter le cache de Kidas.

Créer un deuxième mécanisme de sérialisation ou maintenir temporairement deux caches concurrents irait à l'encontre de la consolidation prévue.

### 3.3 Respecter le périmètre des phases

La Phase 2 construit le socle technique indépendant. La migration de `kadi.kidas` relève de la Phase 3, qui reconstruit `kadi.io` et `kadi.processing`.

Le critère d'absence de `pickle` est donc vérifié à deux niveaux :

- **Fin de Phase 2 :** aucun usage de `pickle` dans les cinq modules du socle technique.
- **Fin de Phase 3 :** aucun usage de `pickle` dans le code de production de `kadi/`.

## 4. Périmètre et calendrier d'exécution

### Phase 2 — Socle technique

À maintenir :

- conserver le contrôle de sécurité interdisant `pickle`, `dill`, `cloudpickle` et `_pickle` dans les cinq modules du socle ;
- conserver l'implémentation de `kadi.cache.CacheStore` et ses formats Arrow IPC / JSON ;
- ne pas modifier `kadi/kidas/cache.py` pour y remplacer `pickle` ;
- ne pas entreprendre de migration des anciens fichiers de cache Kidas.

Le critère de Phase 2 porte sur le socle technique, pas encore sur l'ensemble du code historique qui doit être remplacé en Phase 3.

### Phase 3 — Remplacement de `kadi.kidas`

L'exécution doit suivre cet ordre afin d'éviter de casser les dépendances existantes avant que leurs remplaçants soient disponibles :

1. **Découpler `kadi.io` de `kadi.kidas.sources`.** Implémenter les sources prévues dans `kadi.io` et supprimer ses imports vers l'ancien paquet.
2. **Construire `kadi.processing`.** Réimplémenter les composants de nettoyage, validation, normalisation et pipeline dans l'architecture cible.
3. **Brancher le pipeline sur `kadi.cache.CacheStore`.** Ne pas recopier l'ancien cache SQLite compressé avec `pickle`.
4. **Mettre à jour les exports publics.** Faire pointer les exports concernés vers `kadi.io` et `kadi.processing` plutôt que vers `kadi.kidas`.
5. **Remplacer les tests Kidas.** Supprimer les tests propres à l'ancienne implémentation et créer les tests équivalents pour les nouveaux composants. Préserver les comportements toujours requis, notamment l'isolation des clés de cache entre feuilles d'un même classeur Excel.
6. **Supprimer `kadi.kidas`.** Une fois qu'aucun module de la nouvelle architecture ne dépend encore de ce paquet, supprimer l'ancien paquet, y compris `kadi/kidas/cache.py` et son code `pickle`.
7. **Renforcer le contrôle de sécurité.** Étendre `tests/security/test_core_security.py` afin qu'il vérifie l'absence des mécanismes de sérialisation interdits dans tous les fichiers Python exécutables du paquet de production `kadi/`, et non plus seulement dans les cinq modules du socle.

## 5. Compatibilité des anciens caches

Aucune compatibilité de lecture avec les caches Kidas sérialisés en `pickle` ne sera implémentée dans la nouvelle version.

En conséquence :

- le nouveau `CacheStore` ne tentera pas de désérialiser les anciennes entrées `pickle` ;
- aucune migration automatique des anciens BLOB SQLite ne sera réalisée ;
- une ancienne entrée de cache ne doit jamais être chargée avec `pickle` pour la convertir ;
- les anciens fichiers de cache ne doivent pas être supprimés automatiquement par la migration ;
- l'absence de compatibilité des caches doit être indiquée dans la documentation de migration de KadiPy 2.0.0, conformément à la décision générale de ne pas garantir la compatibilité ascendante.

Les caches étant des données régénérables, leur abandon est préférable à l'introduction d'un chemin de désérialisation non sûr ou d'un mécanisme de migration supplémentaire.

## 6. Tests et critères d'acceptation

La décision sera considérée comme exécutée lorsque les contrôles suivants seront satisfaits :

- [ ] `kadi.io` ne dépend plus de `kadi.kidas`.
- [ ] `kadi.processing` utilise `kadi.cache.CacheStore` pour le cache du pipeline.
- [ ] Les exports publics ne pointent plus vers `kadi.kidas`.
- [ ] Le paquet `kadi.kidas` a été supprimé.
- [ ] Les tests associés à Kidas ont été remplacés par des tests couvrant les nouveaux composants et les comportements toujours requis.
- [ ] Le contrôle de sécurité parcourt tous les fichiers Python de production sous `kadi/`.
- [ ] Aucun import ni appel à `pickle`, `dill`, `cloudpickle` ou `_pickle` ne subsiste dans le code de production.
- [ ] Aucun mécanisme alternatif de désérialisation non sûr (`marshal`, `shelve` ou `eval`) n'est introduit.
- [ ] Les tests de cache Arrow IPC et JSON passent, y compris les cas où `pyarrow` est absent.
- [ ] La documentation de migration précise que les anciens caches Kidas ne sont pas repris.

Exemples de vérifications à exécuter dans l'environnement du projet (`.kadi_venv`) après la migration :

```bash
uv run --locked pytest tests/security/test_core_security.py
uv run --locked pytest tests/unit/test_cache_v2.py
uv run --locked ruff check kadi tests
uv run --locked mypy --strict kadi
```

Le test de sécurité doit être la vérification de référence pour l'absence de sérialisation interdite ; une simple recherche textuelle ne suffit pas à elle seule.

## 7. Conséquences

**Avantages :**

- évite une modification temporaire d'un fichier destiné à être supprimé ;
- supprime le cache historique et son mécanisme `pickle` au cours d'une migration unique ;
- réutilise le cache central déjà approuvé ;
- évite toute désérialisation des anciens fichiers de cache ;
- rend le contrôle de sécurité global vérifiable par les tests.

**Contraintes assumées :**

- le code historique Kidas conserve son usage de `pickle` jusqu'à sa suppression en Phase 3 ;
- la Phase 3 doit respecter l'ordre de découplage de `kadi.io`, de reconstruction de `kadi.processing`, puis de suppression de `kadi.kidas` ;
- les anciens caches ne seront pas réutilisables dans KadiPy 2.0.0.

## 8. Conclusion

La désérialisation `pickle` n'est pas réécrite pendant la Phase 2. Elle disparaîtra en Phase 3 avec l'ancien paquet `kadi.kidas`, au moment où le pipeline sera reconstruit sur `kadi.cache.CacheStore`.

Cette décision évite de modifier un composant voué à la suppression, tout en maintenant une exigence stricte : **aucune désérialisation `pickle` dans la nouvelle architecture et aucune utilisation de `pickle` dans le code de production à la clôture de la Phase 3.**
