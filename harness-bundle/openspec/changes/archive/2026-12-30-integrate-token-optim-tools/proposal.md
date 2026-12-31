# Proposal

Ticket lié : `collonville-tom/llm-engineering#3` (benchmark Tier 1 exécuté et validé), alimentant `collonville-tom/llm-engineering#1` ainsi que `collonville-tom/dockerfile#2` / `#3`.

## Why

Le benchmark `#3` a qualifié quatre outils d'économie de tokens compatibles avec le profil isolé `dockerfile#2` (`RTK 1.0.1`, `mcporter 0.20.1`, `Ponytail` au commit `c018488`, et `@neuledge/context 2.0.6`), mais ils ne sont encore ni déclarés dans `manifest.json` / `skills-lock.json`, ni installables de manière reproductible pour macOS et Ubuntu 26.04. En parallèle, `rtk` est présent localement sans hook actif ni règle globale, si bien qu'aucune commande `git`, `rg` ou test ne passe effectivement par lui aujourd'hui.

Enfin, la reconstruction d'un environnement identique depuis une machine vierge (macOS, WSL Ubuntu ou Dockerfile) échoue aujourd'hui sur trois manques : l'ordre de déclaration dans `manifest.json` place `bundle` avant `toolchain` (sans `dependsOn`), plusieurs entrées Ubuntu (`node`, `uv`, `gh`) ne sont pas exécutables directement en shell, et les 7 skills de base `openspec` / `openspec-*` ne sont pas régénérés par `harness.sh install`.

## Inventaire des composants installés sur le poste

| Catégorie | Déjà installé aujourd'hui | Couvert machine vierge ? | Traitement dans ce change |
|---|---|---|---|
| **CLI `core`** (5 + `curl`) | `bash 3.2.57`, `posix-coreutils`, `checksum`, `git 2.54.0`, `python3 3.9.6`, `curl`/`tar` | Partiel (`curl`/`tar` implicites) | Ajout explicite de `curl` (`curl` + `tar` + `ca-certificates` Ubuntu) |
| **CLI `toolchain`** (6) | `node 26.15.1`, `npm`/`npx 11.21.3`, `uv`/`uvx 0.14.0`, `uv-python-3.11 (3.11.18)`, `rg 16.0.0`, `ast-grep 0.51.4` | Non (`node`/`uv` non exécutables en shell Ubuntu) | `node.minVersion: "24.0.0"`, `dependsOn`, archives officielles Linux SHA-256 pour `node` et `uv` (`dockerfileHint` conservé pour `uv`) |
| **CLI `bundle`** (4) | `openspec 2.4.1`, `gh 2.108.0`, `jq 1.7.1`, `notebooklm-mcp-cli 0.21.4` (`nlm`, `notebooklm-mcp`) | Partiel (`bundle` avant `toolchain` ; `gh` dépend du dépôt APT) | Tri topologique `dependsOn` (`core` → `toolchain` → `bundle` → `optim` → `harnesses`) + archive Linux SHA-256 pour `gh` |
| **CLI `optim`** (3) | `rtk 1.0.1` déjà présent ; `mcporter 0.20.1` et `@neuledge/context 2.0.6` (`context`) absents | Non | Nouveau profil `optim` intégrant `rtk` et installant `mcporter` + `context` |
| **CLI `harnesses`** | `copilot 1.0.129` (dans `manifest.json`) ; `opencode 2.6.6` (hors manifeste) ; `agy` (hôte propriétaire) | `copilot` oui ; `opencode` non ; `agy` hors bundle | `opencode 2.6.6` maintenu dans `llm-engineering#2` Lot 2 ; `agy` exclu (prérequis hôte) |
| **Règles / skills custom / scripts** | 5 règles, 4 skills custom (`commit-secret-check`, `mentor`, `openspec-archive-delivery`, `pr-independent-reviewer`), 2 scripts | Oui (`harness.sh install`) | +1 règle `rules/token-optimization-tools.md` (6 règles au total) |
| **Skills tiers verrouillés** | 31 skills dans `~/.agents/skills/` | Oui (`harness.sh install --with-skills`) | +2 skills (`ponytail`, `ponytail-audit` → 33 skills dans `skills-lock.json`) |
| **Skills de base OpenSpec (7)** | `openspec` + 6 `openspec-*` dans `~/.gemini/config/skills/` et `~/.agents/skills/` | Non (`openspec update` échoue sans `openspec/` initialisé) | Section `openspecBaseSkills` + `harness.sh install --with-openspec-skills` (inclus dans `--all`) |
| **Exclus (hôte / auth)** | Plugins marketplace (`gdrive`, `notion`), `hooks.json`, `mcp_config.json`, `config.json`, `.harness-bundle-local.json`, tokens | Hors dépôt public | Exclus par sécurité ; templates assainis fournis dans `templates/` |

Reconstruction cible depuis une machine vierge :
```bash
./harness-bundle/harness.sh install-tools --profile core,toolchain,bundle,optim --apply
./harness-bundle/harness.sh install --all
```

## What Changes

- **Profil déclaratif `optim` et reproductibilité machine vierge dans `manifest.json`** :
  - Ajout de `curl` (`curl`, `tar`, `ca-certificates` Ubuntu) dans `core`.
  - Ajout du champ optionnel `dependsOn` sur les dépendances et du profil `dependencyProfiles["optim"]` épinglant `rtk` (`1.0.1`), `mcporter` (`0.20.1`) et `neuledge-context` (`2.0.6`, binaire `context`).
  - Relèvement de `node.minVersion` de `22.0.0` à `24.0.0` (prérequis runtime de `mcporter 0.20.1`) et commandes Ubuntu exécutables avec vérification SHA-256 pour `node` (`26.15.1`), `uv` (`0.14.0`, `dockerfileHint` multi-stage conservé), `gh` (`2.108.0`) et `rtk` (`1.0.1`).
  - Ajout de la section déclarative `openspecBaseSkills` (`cli`, `defaultTools`, `skills`), source de vérité unique partagée avec `check_prerequisites.py`, `check_harness_bundle_sync.py` et `harness_cli.py`.
- **Cinquième sous-commande `harness.sh install-tools`** *(moteur interne `scripts/install_tools.py`, non projeté dans `~/.gemini/config/scripts/`)* :
  - Mode par défaut lecture seule (`--dry-run`) sans exécution de commande.
  - Tri topologique stable via `dependsOn` (`core` → `toolchain` → `bundle` → `optim` → `harnesses`), détection de cycle (`rc=2`).
  - Mode `--emit-script --os <auto|macos|ubuntu> --profile <csv|all>` émettant un script shell autonome (`set -euo pipefail`, préambule `apt-get update` conditionnel sur Ubuntu) prêt pour Dockerfile ou WSL Ubuntu.
  - Mode `--apply` (avec `--force` optionnel et sortie `--json` unique) installant uniquement les dépendances manquantes ou obsolètes puis relançant la vérification préflight.
- **Bootstrap opt-in des skills de base OpenSpec dans `harness.sh install`** :
  - Ajout de `--with-openspec-skills` (et `--openspec-tools`, défaut `antigravity-cli,agents`), également activé par `--all`, supportant `--dry-run`.
  - Invocation isolée `OPENSPEC_TELEMETRY=0 openspec init --scope global --tools <tools> --force --no-animation <tmp>` dans un répertoire temporaire supprimé aussitôt (zéro pollution `openspec/` dans le CWD) ; `harness.sh install` sans drapeau reste 100 % hors ligne et inchangé.
- **Skills tiers verrouillés (`skills-lock.json`)** :
  - Ajout de `ponytail` (`skills/ponytail/SKILL.md`) et `ponytail-audit` (`skills/ponytail-audit/SKILL.md`) depuis `DietrichGebert/ponytail` au commit `c01848810e995f356b91dfcf5d1d24fa8c5dda67` (passage de 31 à 33 skills épinglés par SHA-256).
- **Règle globale `rules/token-optimization-tools.md`** (`trigger: always_on`, déclarée dans `manifest.json["rules"]`, documentée dans `README.md`) :
  - Encadre l'usage effectif de `rtk` sur `git`, `rg` et tests (avec appel `rtk recall <id>` sur échec et compatibilité `commit-secret-check`).
  - Fixe les garde-fous de `mcporter` (proscrire `list <serveur> --schema` sur gros serveurs ; CA interne via `NODE_EXTRA_CA_CERTS` pour Jenkins HTTPS sans désactiver TLS).
  - Documente l'usage offline de `Neuledge Context` (contrôle `> 50 sections`, limite connue sur les `.txt` de Django) et l'usage **à la demande** de `Ponytail` / `ponytail-audit` (subordonné à `openspec-clean-code.md`).
- **Déploiement local sur le poste macOS lors de `apply`** : installation de `mcporter@0.20.1` et `@neuledge/context@2.0.6` (`rtk 1.0.1` déjà présent), restauration des skills `ponytail` et `ponytail-audit`, projection en symlink de `token-optimization-tools.md`, validation de `--with-openspec-skills` et audit global via `harness.sh check --deps --deps-profile core,bundle,toolchain,optim`.

## Capabilities

### New Capabilities
*(Aucune nouvelle capacité séparée : les évolutions étendent directement les deux contrats durables existants `harness-cli` et `bundle-manifest-projection`.)*

### Modified Capabilities
- `harness-cli`: Ajout de la 5e sous-commande `install-tools` (tri topologique `dependsOn`, `--dry-run`, `--emit-script` avec `apt-get update` conditionnel, `--apply`, `--force`, `--os`, `--profile`, `--json`) et de `--with-openspec-skills` / `--openspec-tools` dans `install` (inclus dans `--all`).
- `bundle-manifest-projection`: Ajout de `curl` (`core`), `dependsOn`, `openspecBaseSkills`, profil `optim`, `node.minVersion` à `24.0.0` et archives Linux SHA-256 (`node`, `uv`, `gh`, `rtk`) dans `manifest.json`, extension de `skills-lock.json` de 31 à 33 skills (`ponytail`, `ponytail-audit`), et déclaration/projection de `rules/token-optimization-tools.md`.

## Impact

- **Fichiers impactés dans `harness-bundle/`** : `manifest.json`, `skills-lock.json`, `rules/token-optimization-tools.md`, `harness.sh`, `scripts/harness_cli.py`, `scripts/check_prerequisites.py`, `scripts/check_harness_bundle_sync.py`, nouveau moteur `scripts/install_tools.py`, `README.md`, tests (`tests/test_install_tools.py`, `tests/test_harness_cli.py`, `tests/test_check_prerequisites.py`, `tests/test_sync_third_party_skills.py`).
- **Consommateurs aval** : `collonville-tom/llm-engineering#1` (artefact exporté), postes vierges macOS / WSL Ubuntu, et `collonville-tom/dockerfile#2` / `#3` (construction via `install-tools --emit-script` / `--apply`).
- **Compatibilité** : aucun changement cassant sur les défauts hors ligne existants (`install`, `sync`, `check`, `prereqs`) ni sur la projection `scripts` (`check_harness_bundle_sync.py`, `harness.sh`).

## Hors périmètre

- **Sécurité dépôt public** : aucun secret, token, fichier d'authentification (`mcp_config.json`, `hooks.json` local, `config.json`, `.harness-bundle-local.json`) ni chemin personnel (`/Users/...`, `/home/...`) ne peut être versionné.
- **Immutabilité des skills externes** : aucune modification directe ni copie versionnée des skills `openspec`, `openspec-*` ou `~/.agents/skills/*`.
- **Harnais non qualifiés / hôtes** : `opencode 2.6.6` (différé dans `llm-engineering#2` Lot 2), `agy` (binaire hôte propriétaire) et plugins marketplace (`gdrive`, `notion`).
- **Outils écartés par `#3`** : `jCodeMunch` (NO-GO V1), `mcp-cli` (NO-GO), `ponytail-review` (recouvrement `pr-independent-reviewer` et tension avec le seuil AST ≤ 25 lignes), `Context7` (cloud opt-in hors socle isolé), `context-mode` (en attente).
- **Dockerfiles externes** : la construction et le commit des Dockerfiles dans `collonville-tom/dockerfile` restent hors périmètre (ce change fournit la CLI et le script généré côté `harness-bundle/`).
- **Hooks multi-harnais `RTK`** : la validation des hooks `RTK` sur `OpenCode`, `Claude Code` et `Gemini CLI` reste suivie dans le Lot 2 de `collonville-tom/llm-engineering#2`.
