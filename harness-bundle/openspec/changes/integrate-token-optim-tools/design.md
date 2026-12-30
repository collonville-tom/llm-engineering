# Design

## Context

Voir `proposal.md` (Why / Inventaire / What Changes) pour le contexte issu du benchmark `#3` et l'audit des composants déjà présents sur le poste.

État vérifié du dépôt et du poste :
- `harness-bundle/harness.sh` délègue actuellement `install`, `sync`, `check` à `scripts/harness_cli.py` et `prereqs` à `scripts/check_prerequisites.py` (bootstrap Bash 3.2 pur).
- `harness-bundle/manifest.json` (v1.1) comporte `dependencyProfiles` (`core`, `bundle`, `toolchain`, `harnesses`) et 16 entrées `dependencies` (`node.minVersion: "22.0.0"`), mais place `bundle` avant `toolchain` sans `dependsOn` et laisse `node`, `uv` et `gh` non exécutables sur Ubuntu vierge.
- `harness-bundle/skills-lock.json` (v2) épingle 31 skills tiers restaurés par `scripts/sync_third_party_skills.py` en pur `git` + `python3` stdlib.
- `rtk 1.0.1` est installé via Homebrew (`/opt/homebrew/bin/rtk`), sans hook actif ni règle globale ; `commit-secret-check` (`GIT_COMMIT_RE`) couvre déjà `rtk git commit`, et `rtk hook antigravity` renvoie `{"decision":"allow"}` sans réécriture sur le payload CLI (`tool_call.arguments.CommandLine`).
- `openspec 2.4.1` est installé, mais `openspec update` échoue (`rc=1`) sur un `HOME` vierge sans dossier `openspec/` initialisé ; `OPENSPEC_TELEMETRY=0 openspec init --scope global --tools antigravity-cli,agents --force --no-animation <tmp>` génère les 7 skills dans `~/.gemini/config/skills/` et `~/.agents/skills/`, et crée un `openspec/` dans `<tmp>` (à nettoyer aussitôt).
- `opencode 2.6.6` est présent localement mais différé au Lot 2 de `llm-engineering#2`.
- Archives officielles vérifiées : `rtk v1.0.1` (`checksums.txt`), `uv 0.14.0` (`.sha256`), `gh v2.108.0` (`gh_2.108.0_checksums.txt`), `node v26.15.1` (`SHASUMS256.txt`).
- `DietrichGebert/ponytail` expose `skills/ponytail/SKILL.md` et `skills/ponytail-audit/SKILL.md` au commit `c01848810e995f356b91dfcf5d1d24fa8c5dda67`.

## Goals / Non-Goals

**Goals:**
- Fournir une source de vérité unique (`manifest.json` + `skills-lock.json`) permettant à la fois d'équiper le poste local macOS, de générer les scripts Dockerfile Ubuntu 26.04 et de reconstruire un poste vierge (WSL Ubuntu / Linux / macOS) en deux commandes (`install-tools --profile core,toolchain,bundle,optim --apply` puis `install --all`).
- Rendre `harness.sh install-tools` sûr par défaut (`--dry-run`), ordonné topologiquement (`dependsOn`), autonome (`--emit-script --os ubuntu` avec `apt-get update` conditionnel), idempotent (`--apply` saute les dépendances `OK` sauf `--force`) et structuré (`--json`).
- Activer immédiatement et de façon portable l'emploi de `rtk` via une règle `always_on` (sans dépendre d'un hook spécifique à un IDE).

**Non-Goals:**
- Remplacer ou modifier les scripts de build dans `collonville-tom/dockerfile`.
- Intégrer `opencode` (suivi dans `#2` Lot 2), `agy` (hôte) ou les plugins marketplace `gdrive`/`notion`.
- Écrire un wrapper qui contournerait la vérification TLS pour Jenkins (utilisation explicite de la CA système / `NODE_EXTRA_CA_CERTS`).
- Installer `jCodeMunch`, `mcp-cli`, `ponytail-review`, `Context7` ou `context-mode`.

## Decisions

### 1. Sous-commande `harness.sh install-tools` et tri topologique `dependsOn`
- **Choix** : ajouter `install-tools` à `harness.sh` en déléguant à un nouveau moteur interne `scripts/install_tools.py` (non projeté dans `~/.gemini/config/scripts/`). Ordonner les dépendances avec un ordre canonique de profils (`core`, `toolchain`, `bundle`, `optim`, `harnesses`, puis reste) affiné par un tri topologique stable (algorithme de Kahn) sur `dependsOn`.
- **Pourquoi** : évite l'ordre cassé `bundle` → `toolchain` sur machine vierge, préserve le point d'entrée unique (`harness-cli`), réutilise `check_prerequisites.py` sans duplication et signale tout cycle par `ValueError` (`rc=2`).
- **Alternative écartée** : un script `install-optim-tools.sh` autonome qui dupliquerait les versions épinglées.

### 2. Classification stricte et commandes Linux SHA-256 exécutables
- **Choix** : `classify_install_cmd(cmd)` classe une commande comme `runnable` sauf si elle est vide ou commence par `#`, `Preinstalled` ou `COPY --from=`. En `--emit-script`, les entrées non exécutables deviennent `# SKIP (<id>): <cmd>` ; en `--emit-script --os ubuntu`, un préambule `export DEBIAN_FRONTEND=noninteractive` + `apt-get update` est émis uniquement si au moins une commande contient `apt-get install`.
- **Portabilité Linux vierge** : `curl` (`curl`, `tar`, `ca-certificates`) est déclaré dans `core`. Les commandes Ubuntu de `node` (`26.15.1`), `uv` (`0.14.0`, `dockerfileHint` multi-stage conservé), `gh` (`2.108.0`) et `rtk` (`1.0.1`) exécutent un `bash -ec '...'` avec `mktemp -d` nettoyé par `trap`, téléchargement selon `uname -m`, vérification `sha256sum -c` officielle et installation dans `/usr/local` (`/usr/local/bin/`).

### 3. Bootstrap déclaratif et isolé des skills de base OpenSpec (`openspecBaseSkills`)
- **Choix** : centraliser `{cli, defaultTools, skills}` dans `manifest.json["openspecBaseSkills"]` (partagé avec `check_prerequisites.py`, `check_harness_bundle_sync.py` et `harness_cli.py`, avec fallback sur les constantes existantes pour rétrocompatibilité des fixtures). Exposer `--with-openspec-skills` (et `--openspec-tools`) dans `harness.sh install`, inclus dans `--all`.
- **Isolation CWD** : exécuter `openspec init --scope global --tools <tools> --force --no-animation <tmp>` avec `OPENSPEC_TELEMETRY=0` dans un `tempfile.TemporaryDirectory`, évitant toute création de dossier `openspec/` parasite dans le dépôt appelant. Corriger également le message de remédiation de `check_prerequisites.py` (`openspec update` → `harness.sh install --with-openspec-skills`).
- **Immutabilité** : les 7 skills générés ne sont jamais copiés ni modifiés dans `harness-bundle/`.

### 4. Activation de `RTK` par règle globale `always_on` (`rules/token-optimization-tools.md`)
- **Choix** : créer `rules/token-optimization-tools.md` avec frontmatter `trigger: always_on`.
- **Pourquoi** : `rtk hook antigravity` ne réécrit pas le payload CLI observé (`tool_call.arguments.CommandLine`) ; une règle explicite garantit l'usage immédiat de `rtk git ...`, `rtk rg ...`, `rtk test ...` (+ `rtk recall <id>` sur échec) sans risquer de casser les hooks `commit-secret-guard` / `harness-bundle-sync-guard`.

### 5. Sélection `ponytail` + `ponytail-audit` et `node.minVersion: 24.0.0`
- **Choix** : épingler les deux skills de `DietrichGebert/ponytail` au commit SHA complet `c01848810e995f356b91dfcf5d1d24fa8c5dda67` dans `skills-lock.json` v2 (31 → 33 entrées, sans `ponytail-review`), relever `node.minVersion` à `24.0.0` (`mcporter 0.20.1`), et inclure `neuledge-context` (`2.0.6`, binaire `context`) avec mention de la limite `.txt` Django et du seuil `> 50 sections`.

### Clean Code & Clean Architecture
- **Frontières de couches** :
  - `scripts/install_tools.py` sépare : (1) *logique pure* (`classify_install_cmd`, `topological_order`, `plan_actions`, `render_shell_script`, `format_text`, `format_json`) ; (2) *adaptateurs I/O* (`run_install_command`, appel à `check_prerequisites.build_report`).
  - `scripts/harness_cli.py` reste un mince routeur délégant à `install_tools.py` et à deux petits helpers dédiés (`_resolve_openspec_tools`, `_install_openspec_skills`).
  - `harness.sh` conserve le bootstrap Bash 3.2 pur avant `install-tools`.
- **Granularité & lisibilité** : toutes les fonctions Python applicatives créées ou modifiées **≤ 25 lignes** (contrôlé par AST), imbrication **≤ 3**, mono-responsabilité, zéro duplication (`openspecBaseSkills` lu depuis `manifest.json`).
- **Filet de sécurité (tests de caractérisation)** : avant de modifier `harness.sh`, `harness_cli.py`, `check_prerequisites.py` ou `manifest.json`, exécuter la suite existante (45 tests verts) et ajouter un test de caractérisation `commit-secret-check` sur `rtk git commit`. Tous les nouveaux tests sont 100 % hors ligne (mocks `subprocess` et faux binaire `openspec`).

## Impacts détaillés

- `harness-bundle/manifest.json` : `curl` (`core`), `dependsOn`, `openspecBaseSkills`, profil `optim`, `node.minVersion: "24.0.0"`, commandes Ubuntu SHA-256 (`node`, `uv`, `gh`, `rtk`), entrées `rtk`/`mcporter`/`neuledge-context`, règle `token-optimization-tools.md` ; `scripts` inchangé.
- `harness-bundle/skills-lock.json` : 31 → 33 entrées (`ponytail`, `ponytail-audit`).
- `harness-bundle/rules/token-optimization-tools.md` : nouvelle règle globale (`trigger: always_on`).
- `harness-bundle/scripts/install_tools.py` : nouveau moteur interne (non projeté).
- `harness-bundle/scripts/harness_cli.py` et `harness-bundle/harness.sh` : `install-tools` + `--with-openspec-skills` / `--openspec-tools`.
- `harness-bundle/scripts/check_prerequisites.py` et `harness-bundle/scripts/check_harness_bundle_sync.py` : lecture partagée `openspecBaseSkills` + remédiation mise à jour.
- `harness-bundle/README.md` : arborescence, règle, profil `optim`, `install-tools`, parcours machine vierge en 2 commandes, 33 skills.

## Risks / Trade-offs

- **[Risk] Archives Linux SHA-256 dépendantes de l'accès réseau au build et de `tar`/`sha256sum`/`curl`** → Mitigation : `curl` (`ca-certificates`, `curl`, `tar`) déclaré en `core` avant toute entrée `dependsOn: ["curl"]`, `set -euo pipefail`, nettoyage `mktemp -d`.
- **[Risk] `openspec init --scope global` crée un `openspec/` parasite dans `[path]` et inscrit le chemin dans `~/.local/share/openspec/projects.json`** → Mitigation : exécution dans un `TemporaryDirectory` dédié immédiatement supprimé (zéro pollution du CWD) et `OPENSPEC_TELEMETRY=0`.
- **[Risk] `rtk test` tronque le traceback sur échec de test** → Mitigation : règle `token-optimization-tools.md` imposant `rtk recall <id>`.
- **[Risk] `mcporter list <serveur> --schema` peut injecter ~28k tokens** → Mitigation : règle explicite proscrivant `--schema` global sur gros serveurs.
- **[Risk] `Neuledge Context` retourne vide pour les `.txt` de Django** → Mitigation : note explicite dans `manifest.json` et dans la règle ; contrôle `> 50 sections`.
- **[Risk] `node.minVersion: "24.0.0"` refuse Node 22** → Mitigation : requis par `mcporter 0.20.1` ; documenté dans `README.md`.

## Migration Plan

1. Mettre à jour `manifest.json`, `skills-lock.json`, `rules/token-optimization-tools.md`, `install_tools.py`, `harness_cli.py`, `check_prerequisites.py`, `check_harness_bundle_sync.py`, `harness.sh`, `README.md` et les tests (100 % hors ligne).
2. Exécuter localement `./harness-bundle/harness.sh install-tools --profile optim --apply` pour installer `mcporter@0.20.1` et `@neuledge/context@2.0.6` (`rtk 1.0.1` déjà présent → sauté).
3. Exécuter `./harness-bundle/harness.sh install --mode symlink --with-skills --with-openspec-skills` pour projeter `token-optimization-tools.md`, restaurer `ponytail` + `ponytail-audit` et vérifier la régénération OpenSpec sans pollution CWD.
4. Valider `harness.sh check --deps --deps-profile core,bundle,toolchain,optim` et `harness.sh install-tools --profile all --os ubuntu --emit-script | /bin/bash -n`.
5. **Rollback** : `npm uninstall -g mcporter @neuledge/context`, suppression de `ponytail` / `ponytail-audit` via `--prune-skills`, et `git checkout develop`.
