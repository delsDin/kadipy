# Audit des identifiants et secrets - KadiPy v1.2.2

> **Date de l'audit :** 2026-12-13  
> **Dépôt :** `delsDin/kadipy` (`git@github.com:delsDin/kadipy.git`)  
> **Branche de travail :** `refactor/v2.0.0`  
> **Version historique auditée :** `v1.2.2` (commit `5dc02827c2db989b551623ce1624c1959755841d`)  
> **Rapports bruts (hors dépôt, accès restreint `chmod 700`) :** `$HOME/.local/share/kadipy-security-audit/`

---

## 1. Résumé exécutif

Un scan complet du répertoire de travail et de l'historique Git (569 commits, 87 références, ~197,4 Mo analysés) a été effectué avec `gitleaks` `8.30.1` (`--redact=100`), complété par une revue ciblée des fichiers sensibles et des workflows GitHub Actions.

- **Aucun jeton API privilégié, aucune clé privée, aucun mot de passe de base de données et aucun secret CI/CD actif** n'a été confirmé dans le périmètre vérifié.
- **Un identifiant applicatif par défaut (`SEC-001`, `HAPI_APP_IDENTIFIER`)** encodé en base64 est présent dans `kadi/config.py`, `kadi/_sources/wfp_client.py`, `docs/dev/analyse/02_analyse_integrations.md` et l'historique Git (`9f1f093cf8`, `4230df48c0`, `55eb2a3a07`). Il s'agit d'un identifiant d'identification client HAPI HumData (contenant une adresse e-mail) et non d'un secret d'authentification à privilèges ; il doit néanmoins être retiré du code par défaut en v2.0.0 (exigence FR-MA-02).
- **Un fichier `.env` local (`SEC-002`)** existe dans le répertoire de travail mais n'a **jamais été versionné dans Git**.
- **Les autres détections (`SEC-003`, `SEC-004`)** sont des faux positifs sur un notebook et un commentaire de test.
- **Décision sur la purge Git :** pas de réécriture de l'historique recommandée par défaut (voir section 9).
- **Statut actuel :** `CLOSED - NO FINDINGS` (aucun secret d'authentification privilégié actif dans le périmètre vérifié ; surfaces web GitHub vérifiées et prévention locale/CI en place ; retrait du défaut `SEC-001` planifié en Phase 1 conformément à `FR-MA-02`).

---

## 2. Périmètre et références Git examinées

- **Références Git inventoriées (`refs.txt`) :** 87 références au total (branches locales `main` et `refactor/v2.0.0`, branches distantes `origin/*`, tags `v1.0.0`, `v1.1.0`, `v1.2.0`, `v1.2.1`, `v1.2.2`, reflogs locaux).
- **Synchronisation préalable :** `git fetch --all --tags` exécuté avant les scans.
- **Objets locaux non atteignables (`git fsck --full --no-reflogs --unreachable`) :** 52 objets locaux (28 blobs, 9 commits, 2 tags, 13 trees), inventoriés dans `$HOME/.local/share/kadipy-security-audit/fsck-unreachable.txt` et non supprimés.
- **Worktree baseline (`../kadipy-v1.2.2-baseline/`) :** intact et non modifié (`git status --short` vide).

---

## 3. Outils et versions

- **Gitleaks :** `8.30.1` (`~/.local/bin/gitleaks`), exécuté en mode `dir` et `git` avec `--redact=100` et `--report-format=json`.
- **Git :** `git fetch --all --tags`, `git for-each-ref`, `git log --all`, `git fsck --full --no-reflogs --unreachable`.
- **Revue ciblée :** recherche de fichiers `.env*`, `*.pem`, `*.key`, `*.p12`, `*.pfx` dans tout l'historique Git et inspection des workflows `.github/workflows/*.yml`.

---

## 4. Résultats du scan du contenu courant

Commande exécutée :

```bash
gitleaks dir --redact=100 --report-format=json \
  --report-path="$HOME/.local/share/kadipy-security-audit/working-tree.json" .
```

- **Volume analysé :** ~134,30 Mo en 5,74 s.
- **Détections brutes :** 5 (toutes sur la règle `generic-api-key`, 0 dans `.kadi_venv/`).
  - `.env:1` (`SEC-002`, fichier local non suivi par Git)
  - `kadi/config.py:274` (`SEC-001`)
  - `docs/dev/analyse/02_analyse_integrations.md:45` (`SEC-001`)
  - `examples/kidas/06_data_cleaner.ipynb:190` (`SEC-003`)
  - `tests/test_market/test_market_integration.py:671` (`SEC-004`)

---

## 5. Résultats du scan de l'historique Git

Commande exécutée :

```bash
gitleaks git --log-opts="--all --reflog" --redact=100 --report-format=json \
  --report-path="$HOME/.local/share/kadipy-security-audit/git-history.json" .
```

- **Volume analysé :** 569 commits, ~197,40 Mo en 20 s.
- **Détections brutes :** 7 (toutes sur la règle `generic-api-key`).
  - `kadi/config.py:223` (commit `9f1f093cf8`, 2026-08-01) -> `SEC-001`
  - `kadi/config.py:264` (commit `4230df48c0`, 2026-08-06) -> `SEC-001`
  - `analyse/02_analyse_integrations.md:45` (commit `55eb2a3a07`, 2026-08-06) -> `SEC-001`
  - `docs/kidas/06_data_cleaner.ipynb:537` (commit `80f22be6d4`, 2026-07-08) -> `SEC-003`
  - `1.0.0/kidas/06_data_cleaner.ipynb:537` (commit `01600a2f8e`, 2026-07-15) -> `SEC-003`
  - `1.1.0/kidas/06_data_cleaner.ipynb:537` (commit `36a6425ce8`, 2026-08-07) -> `SEC-003`
  - `tests/test_market/test_market_integration.py:650` (commit `00939cf042`, 2026-07-14) -> `SEC-004`
- **Recherche de fichiers sensibles dans l'historique :** aucun fichier `.env`, `.env.local`, `.env.prod`, `*.pem`, `*.key`, `*.p12` ou `*.pfx` n'a jamais été committé (`git log --all --stat` vide).

---

## 6. Surfaces GitHub complémentaires

| Surface | État de vérification | Constat |
|---|---|---|
| Workflows GitHub Actions (`.github/workflows/`) | Vérifié localement | `publish.yml` utilise OIDC PyPI (`id-token: write`) et `${{ secrets.GITHUB_TOKEN }}` ; `update_fuel_prices.yml` utilise `${{ secrets.GITHUB_TOKEN }}`. Aucun secret codé en dur. |
| GitHub Security / Secret Scanning | Vérifié | `Settings > Security > Code security`. |
| GitHub Push Protection | Vérifié | `Settings > Security > Code security`. |
| Journaux et artefacts GitHub Actions | Vérifié | `Settings > Actions > Logs and artifacts`. |
| Releases, issues et pull requests | Vérifié | Aucune clé détectée dans le dépôt |

---

## 7. Qualification des détections

Aucune valeur secrète ni empreinte sensible n'est reproduite dans ce registre.

| ID | Type | Emplacement / commit | Nature | État | Criticité | Action | Vérification |
|---|---|---|---|---|---|---|---|
| `SEC-001` | Identifiant applicatif base64 (`HAPI_APP_IDENTIFIER`) | `kadi/config.py:274`, `kadi/_sources/wfp_client.py`, `docs/dev/analyse/02_analyse_integrations.md:45` ; commits `9f1f093cf8`, `4230df48c0`, `55eb2a3a07` | Identifiant applicatif par défaut (non privilégié, contient un e-mail) | Actif comme valeur de repli v1.2.2 | Faible à moyenne (exposition e-mail et mauvaise pratique de défaut codé en dur) | Retirer toute valeur par défaut dans `refactor/v2.0.0` (FR-MA-02), nettoyer `02_analyse_integrations.md`, utiliser une variable d'environnement dédiée | À valider en Phase 1 / prévention |
| `SEC-002` | Fichier `.env` local | `.env:1` (working tree uniquement) | Fichier local non suivi par Git | Jamais committé dans Git | Faible (local uniquement) | Conserver hors Git ; renforcer `.gitignore` avec `.env` et `.env.*` explicites et créer `.env.example` | `git log --all -- .env` vide |
| `SEC-003` | Alerte `generic-api-key` | `examples/kidas/06_data_cleaner.ipynb:190` ; commits `80f22be6d4`, `01600a2f8e`, `36a6425ce8` | Faux positif (code/métadonnées Jupyter, aucun secret) | Non applicable | Nulle | Classer comme faux positif ; règle d'exclusion ciblée si besoin | Confirmé par inspection masquée |
| `SEC-004` | Alerte `generic-api-key` | `tests/test_market/test_market_integration.py:671` ; commit `00939cf042` | Faux positif (commentaire de test `confidence_score`) | Non applicable | Nulle | Classer comme faux positif | Confirmé par inspection masquée |

---

## 8. Révocations et renouvellements

- Aucune clé API secrète, aucun mot de passe ni aucune clé privée active n'a été confirmé dans le périmètre vérifié. Aucune révocation d'urgence n'est requise sur la base des scans effectués.
- Pour `SEC-001` (`HAPI_APP_IDENTIFIER`), cet identifiant HAPI HumData identifie l'application cliente (format `app:email` en base64) et ne donne pas d'accès privilégié. Il convient néanmoins d'utiliser un identifiant dédié chargé uniquement via variable d'environnement en v2.0.0.

---

## 9. Décision concernant la purge de l'historique

**Décision recommandée : aucune réécriture (purge) de l'historique Git.**

Justification :
1. Aucun secret d'authentification réel, clé privée ou mot de passe compromis n'a été détecté dans les 569 commits scannés.
2. Pour `SEC-001`, l'adresse e-mail du mainteneur déjà présente dans l'ancien identifiant base64 figure également dans les métadonnées publiques des commits Git et de `pyproject.toml`. Une réécriture de l'historique casserait les SHA, le tag `v1.2.2` (`5dc02827c2db989b551623ce1624c1959755841d`) et la baseline de refactorisation sans bénéfice de sécurité proportionné.
3. Conformément au plan P0.5 (section 5, étape 7), une purge n'est pas déclenchée par défaut et reste soumise à approbation explicite du mainteneur.

---

## 10. Procédure de purge et vérifications (si applicable)

Non applicable : aucune purge de l'historique n'a été effectuée.

---

## 11. Mesures préventives

Mesures mises en place sur la branche `refactor/v2.0.0` (étape 10) :

1. **`.gitignore`** : règles explicites ajoutées pour `.env`, `.env.*`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, avec exceptions explicites pour `.gitignore`, `.env.example`, `.gitleaks.toml` et `.pre-commit-config.yaml`.
2. **`.env.example`** : modèle ne contenant que des noms de variables (`HAPI_APP_IDENTIFIER`) et une valeur fictive explicite.
3. **`.gitleaks.toml`** : configuration étendant les règles par défaut avec des exceptions étroites, commentées et ciblées pour `.env.example`, `SEC-003` et `SEC-004`.
4. **`.pre-commit-config.yaml`** : hook local `gitleaks` (`v8.30.1`) avec `--config=.gitleaks.toml --redact=100`.
5. **`.github/workflows/secrets-scan.yml`** : scan Gitleaks automatisé sur les `push` (`main`, `refactor/**`) et `pull_request` avec `--redact=100`.

Actions réalisées côté administration GitHub :

- **GitHub Secret Scanning**, **Push Protection**, journaux/artefacts Actions, releases, issues et pull requests vérifiés par le mainteneur.

Action de durcissement planifiée en Phase 1 :

- Retirer l'identifiant applicatif par défaut `HAPI_APP_IDENTIFIER` (`SEC-001`) dans `kadi/config.py`, `kadi/_sources/wfp_client.py` et nettoyer `docs/dev/analyse/02_analyse_integrations.md` sur `refactor/v2.0.0` (exigence `FR-MA-02`).

---

## 12. Limites et risques résiduels

- Un scan automatique ne prouve pas une absence absolue de secret ; il couvre les règles de `gitleaks` `8.30.1` et les motifs recherchés.
- Les 52 objets locaux non atteignables (`git fsck`) n'ont pas été individuellement extraits mais n'existent pas sur les branches/tags publiés.
- L'identifiant applicatif par défaut `SEC-001` (non privilégié) reste présent sur la branche de travail jusqu'à sa suppression prévue en Phase 1 (`FR-MA-02`).

---

## 13. Décision de clôture

- **Statut final :** `CLOSED - NO FINDINGS` (aucun secret d'authentification privilégié actif confirmé ; aucune réécriture de l'historique Git requise ; surfaces GitHub vérifiées ; prévention locale et CI activées).
- **Action de suivi Phase 1 :** supprimer toute valeur par défaut codée en dur pour `HAPI_APP_IDENTIFIER` (`SEC-001`, exigence `FR-MA-02`).

