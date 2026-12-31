# Proposal

Ticket lié : `collonville-tom/llm-engineering#2` (Temps 1 Lots 1–4 clos : validation terrain locale, matrice hiérarchique et versions figées), alimentant `collonville-tom/llm-engineering#1`, `#6`, `#7`, `#15`, `#16` ainsi que `collonville-tom/dockerfile#2`, `#3` et `#4`.

## Why

Le spike terrain Temps 1 de `#2` a validé et figé 6 harnais CLI V1 cœur (`copilot 1.0.129`, `opencode 2.6.6`, `claude 2.1.358`, `codex 0.180.0` + `codex-acp 2.18.0`, `mistral-vibe 3.2.10`, `aider 0.86.2`), 1 harnais optionnel local-first (`goose 1.64.0`) et le runtime Python `uv-python-3.12` (`3.12.16`). Actuellement, `harness-bundle/manifest.json` ne déclare que `copilot` dans `harnesses` et `uv-python-3.11` dans `toolchain`, ce qui empêche `harness.sh prereqs` et `harness.sh install-tools --os ubuntu --emit-script` de reproduire le socle complet sur un poste vierge ou dans les Dockerfiles multi-target (`dockerfile#2`/`#3`).

## What Changes

- **`harness-bundle/manifest.json` (schéma v1.1 conservé)** :
  - Profil `toolchain` : ajout de **`uv-python-3.12`** (`cpython-3.12.16`, `minVersion: "3.12.0"`, `dependsOn: ["uv"]`, `uv python install 3.12`), requis par `mistral-vibe` (`>=3.12`) et `aider-chat` (`>=3.10,<3.13`).
  - Profil `harnesses` (complétant `copilot 1.0.129`) :
    - **`opencode`** (`2.6.6`, `dependsOn: ["curl"]`) : installation via archive officielle GitHub Release `v2.6.6` vérifiée contre `SHA256SUMS` sur macOS (`~/.local/bin/opencode`) et Ubuntu (`/usr/local/bin/opencode`).
    - **`claude`** (`2.1.358`, `dependsOn: ["npm"]`) : macOS `npm install -g @anthropic-ai/claude-code@2.1.358`, Ubuntu `npm install -g --allow-scripts=@anthropic-ai/claude-code @anthropic-ai/claude-code@2.1.358` (compatibilité `npm 11`), note OAuth sans `--bare` et serveur `claude mcp serve`.
    - **`codex`** (`0.180.0`, `dependsOn: ["npm"]`) : `npm install -g @openai/codex@0.180.0`.
    - **`codex-acp`** (`2.18.0`, `dependsOn: ["npm", "codex"]`) : `npm install -g @agentclientprotocol/codex-acp@2.18.0`.
    - **`mistral-vibe`** (`3.2.10`, binaire `vibe`, compagnons `vibe-acp` et `vibe-app-server`, `dependsOn: ["uv", "uv-python-3.12"]`) : `uv tool install --python 3.12 mistral-vibe==3.2.10`.
    - **`aider`** (`0.86.2`, `dependsOn: ["uv", "uv-python-3.12"]`) : `uv tool install --python 3.12 aider-chat==0.86.2`, note `AIDER_ANALYTICS_DISABLE=true` pour conteneurs isolés.
  - Nouveau profil optionnel **`harnesses-extra`** dans `dependencyProfiles` :
    - **`goose`** (`1.64.0`, `optional: true`, `dependsOn: ["curl"]`) : macOS `brew install block-goose-cli`, Ubuntu archive officielle GitHub Release `aaif-goose/goose` `v1.64.0` vérifiée par empreinte SHA-256 épinglée (`x86_64` et `aarch64`) → `/usr/local/bin/goose`. Isolé dans `harnesses-extra` par défaut afin de ne pas alourdir (+185 MB) le profil `harnesses` cœur tout en restant sélectionnable via `--profile harnesses-extra` ou `--profile all`.
- **`harness-bundle/scripts/install_tools.py`** : extension de `CANONICAL_PROFILE_ORDER` à `("core", "toolchain", "bundle", "optim", "harnesses", "harnesses-extra")`.
- **`harness-bundle/scripts/check_prerequisites.py`** : élargissement de la colonne `PROFILE` dans `format_dep_rows` (`<10` → `<16`) pour aligner `harnesses-extra` dans la sortie tabulaire.
- **`harness-bundle/README.md`** : documentation de `uv-python-3.12`, des profils `harnesses` et `harnesses-extra`, des exemples `install-tools` / Dockerfile et des vigilances terrain (`npm 11 --allow-scripts`, `claude` sans `--bare`, `AIDER_ANALYTICS_DISABLE=true`).
- **Tests hors ligne (`tests/test_check_prerequisites.py`, `tests/test_install_tools.py`)** : parsing des 7 nouveaux formats `--version` et de `uv-python-3.12`, contrat `manifest.json` (`harnesses`, `harnesses-extra`, SHA-256 Linux `opencode`/`goose`, `--allow-scripts` `claude`, `dependsOn` sans cycle), alignement tabulaire `format_dep_rows`, validation syntaxe Bash 3.2 (`/bin/bash -n`) et ordre topologique des scripts émis pour `harnesses`, `harnesses-extra` et `all`.

## Capabilities

### New Capabilities
*(Aucune nouvelle capacité séparée : ce change étend les deux contrats durables existants `bundle-manifest-projection` et `harness-cli`.)*

### Modified Capabilities
- `bundle-manifest-projection`: Déclaration de `uv-python-3.12` (`toolchain`), des 6 harnais CLI V1 cœur complétant `copilot` dans `harnesses` et du profil optionnel `harnesses-extra` (`goose`) dans `manifest.json`, avec vérification SHA-256 Linux (`opencode`, `goose`) et compatibilité `npm 11` (`claude`).
- `harness-cli`: Extension de l'ordre canonique de `install-tools` à `harnesses-extra` et garantie d'émission filtrée (`harnesses` sans `goose`, `all` incluant `uv-python-3.12` avant `mistral-vibe`/`aider`, `codex` avant `codex-acp` et `goose` en fin de script).

## Impact

- **Fichiers impactés dans `harness-bundle/`** : `manifest.json`, `scripts/install_tools.py`, `scripts/check_prerequisites.py`, `README.md`, `tests/test_check_prerequisites.py`, `tests/test_install_tools.py`.
- **Consommateurs aval** : `collonville-tom/llm-engineering#1` (artefact réinstallable), postes vierges macOS / WSL Ubuntu et `collonville-tom/dockerfile#2`, `#3`, `#4` (via `harness.sh install-tools --emit-script`).
- **Compatibilité** : aucun changement cassant sur les défauts hors ligne existants ni sur la projection `scripts` (strictement limitée à `check_harness_bundle_sync.py` et `harness.sh`).

## Hors périmètre

- **Sécurité dépôt public** : aucun secret, token, fichier d'authentification ni chemin absolu hôte (`/Users/...`, `/home/...`) ne doit être versionné.
- **Immutabilité des skills externes** : aucune modification de `skills-lock.json` (reste à 33 skills) ni des skills `openspec`, `openspec-*` ou `~/.agents/skills/*`.
- **Harnais hôte propriétaire** : `agy` (`1.2.17`, poste hôte uniquement, exclu de `manifest.json`).
- **Outils retirés, exclus, reportés V2 ou rejetés** : `Gemini CLI` (retiré), `Toad` (`#15`), `dsh`, `cline`, `hermes`, `openclaw`, `tau`, `openhands`, `freebuff` et `free-claude-code` (`#16`).
- **Chantiers aval séparés** : projection multi-harnais des configs/skills (`#1`), routeur ACP et wrappers Policy-as-Code (`#7`), collecte d'observabilité OTLP (`#6`), hooks `RTK` multi-harnais et construction des Dockerfiles externes (`collonville-tom/dockerfile#2`/`#3`/`#4`).
