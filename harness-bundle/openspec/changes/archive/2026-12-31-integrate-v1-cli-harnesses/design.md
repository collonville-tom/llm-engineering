# Design

## Context

Le spike terrain Temps 1 de `collonville-tom/llm-engineering#2` (Lots 1–4) a qualifié les harnais CLI V1 sur macOS (`Darwin 27.0.0`, `npm 11.21.3`, `uv 0.14.0`) et figé leurs versions exactes ; voir `proposal.md` pour la motivation et les specs delta pour les exigences normatives.

État actuel observé :
- `manifest.json` v1.1 déclare `core`, `toolchain` (avec `uv-python-3.11`), `bundle`, `optim` et `harnesses` (seul `copilot 1.0.129`).
- `scripts/install_tools.py` définit `CANONICAL_PROFILE_ORDER = ("core", "toolchain", "bundle", "optim", "harnesses")`.
- `scripts/check_prerequisites.py` formate la colonne `PROFILE` sur 10 caractères (`<10`), ce qui tronquerait visuellement `harnesses-extra` (15 caractères).
- `agy` (`1.2.17`) reste un binaire propriétaire hôte (hors conteneur / hors `manifest.json`).

## Goals / Non-Goals

**Goals:**
- Déclarer de façon 100 % déclarative dans `manifest.json` les 6 harnais CLI V1 cœur (complétant `copilot`), le prérequis `uv-python-3.12` et le harnais optionnel `goose` (`harnesses-extra`).
- Assurer la génération de scripts shell déterministes et vérifiés SHA-256 pour Ubuntu 26.04 et macOS via `harness.sh install-tools --emit-script`.
- Garantir un alignement lisible dans `harness.sh prereqs --profile all`.

**Non-Goals:**
- Modifier la logique de déploiement de `bundle_installer.py`, le garde-fou `check_harness_bundle_sync.py` ou le nombre de scripts projetés (`["check_harness_bundle_sync.py", "harness.sh"]`).
- Introduire la projection multi-harnais des configurations (`~/.claude/`, `~/.config/opencode/`, etc.), suivie dans `#1`, ou les wrappers Policy-as-Code / routeur ACP (`#7`).

## Decisions

1. **Profil dédié `harnesses-extra` pour `goose 1.64.0`**
   - *Choix* : créer `dependencyProfiles["harnesses-extra"]` contenant `goose` (`optional: true`).
   - *Alternative écartée* : placer `goose` directement dans `harnesses` — alourdirait de ~185 MB chaque image générée par `--profile harnesses` alors que `goose` recoupe `opencode` sur le BYOK/local.
2. **Entrées séparées `codex` et `codex-acp`**
   - *Choix* : déclarer `codex` (`@openai/codex@0.180.0`) et `codex-acp` (`@agentclientprotocol/codex-acp@2.18.0`, `dependsOn: ["npm", "codex"]`).
   - *Alternative écartée* : utiliser `additionalBinaries` — ne permettrait pas d'épingler ni de vérifier indépendamment les deux versions npm (`0.180.0` vs `2.18.0`).
3. **`opencode 2.6.6` via GitHub Release officielle + `SHA256SUMS`**
   - *Choix* : télécharger `opencode-linux-${arch}.tar.gz` (Ubuntu → `/usr/local/bin/opencode`) ou `opencode-darwin-${arch}.zip` (macOS → `$HOME/.local/bin/opencode`) depuis `anomalyco/opencode` `v2.6.6` et vérifier l'empreinte contre `SHA256SUMS`.
   - *Alternative écartée* : Homebrew (`2.5.1`) et npm `opencode-ai` (`1.19.6`) sont tous deux en retard par rapport à la `v2.6.6` validée en local.
4. **`goose 1.64.0` via empreintes SHA-256 épinglées (Ubuntu) et Homebrew (macOS)**
   - *Choix* : sur Ubuntu, vérifier `goose-${arch}-unknown-linux-gnu.tar.gz` avec les digests officiels de la release `aaif-goose/goose` `v1.64.0` (`x86_64`: `a0a1f491f9adf74ed78ba81c0b75465aac3d7ff41dade4ff38c818336ad36b00`, `aarch64`: `a07eded07570c758fa02942dadbdb86a2496c9361fad800a51eeae352fe657e3`) et installer `/usr/local/bin/goose` ; sur macOS, `brew install block-goose-cli`.
   - *Alternative écartée* : script `download_cli.sh` non vérifié par empreinte locale (moins reproductible et moins auditable).
5. **Compatibilité `npm 11` pour `claude 2.1.358`**
   - *Choix* : passer `--allow-scripts=@anthropic-ai/claude-code` sur Ubuntu dans `manifest.json`, avec une `note` documentant l'usage OAuth sans `--bare` et `claude mcp serve`.
   - *Alternative écartée* : `curl https://claude.ai/install.sh | bash` (non épinglable par version/checksum aussi simplement que npm).
6. **`uv-python-3.12` (`3.12.16`) dans `toolchain`**
   - *Choix* : ajouter `uv-python-3.12` (`checkType: "command"`, `uv python list --only-installed`, regex `cpython-(3\.12\.\d+)`, `dependsOn: ["uv"]`) en parallèle de `uv-python-3.11` (`notebooklm-mcp-cli` reste sur 3.11 ; `mistral-vibe` et `aider` dépendent de `["uv", "uv-python-3.12"]`).
7. **Largeur de colonne `PROFILE` dans `check_prerequisites.py`**
   - *Choix* : passer `<10` à `<16` dans `format_dep_rows` pour préserver la lisibilité tabulaire avec `harnesses-extra`.

### Clean Code & Clean Architecture
- **Frontières de couches** : les données déclaratives (versions, commandes OS, `dependsOn`, notes) restent intégralement confinées dans `manifest.json` ; la logique pure (`topological_order`, `plan_actions`, `format_dep_rows`) reste découplée des I/O (`run_probe_cmd`, `run_install_command`).
- **Granularité & seuil ≤ 25 lignes** : aucune nouvelle fonction applicative n'est ajoutée ; les deux retouches Python sont minimales (`CANONICAL_PROFILE_ORDER` constante d'une ligne dans `install_tools.py`, largeur `<16` dans `format_dep_rows` — 10 lignes, imbrication ≤ 2). L'audit AST confirmera ≤ 25 lignes et imbrication ≤ 3 sur les fichiers touchés.
- **Filet de sécurité (tests de caractérisation)** : les tests existants (`test_check_prerequisites.py`, `test_install_tools.py`) vérifient déjà le comportement de base ; des assertions dédiées à l'alignement `format_dep_rows`, aux 7 nouveaux formats `--version` et au filtrage `harnesses` / `harnesses-extra` seront ajoutées avant toute modification de code.

### Impacts documentaires, garde-fous et portabilité
- **`manifest.json`** : +8 entrées dépendances (`uv-python-3.12`, `opencode`, `claude`, `codex`, `codex-acp`, `mistral-vibe`, `aider`, `goose`), +1 profil (`harnesses-extra`), `schemaVersion` maintenu à `"1.1"`.
- **`skills-lock.json`** : strictement inchangé (33 skills tiers).
- **`README.md`** : mise à jour du tableau des profils (`toolchain`, `harnesses`, `harnesses-extra`), des exemples de reconstruction/Dockerfile et des notes sécurité (`--allow-scripts`, `claude --bare`, `AIDER_ANALYTICS_DISABLE=true`).
- **Garde-fous** : `check_harness_bundle_sync.py` et la projection `scripts` (`check_harness_bundle_sync.py`, `harness.sh`) restent inchangés.
- **Portabilité macOS / Ubuntu 26.04** : commandes compatibles Bash 3.2, `x86_64` / `aarch64` (`uname -m`), `shasum -a 256` (macOS) / `sha256sum` (Ubuntu), Python 3.9+ stdlib uniquement, zéro secret et zéro chemin absolu personnel.

## Risks / Trade-offs

- **Rotation des empreintes `goose` lors d'un futur bump** → documenter le digest officiel GitHub Release dans le commit de mise à jour ; vérifié dès les tests contractuels `manifest.json`.
- **Évolution de la politique `allowScripts` de `npm 11+`** → cibler uniquement `@anthropic-ai/claude-code` (pas de configuration globale `--location=user`).
- **Absence de téléchargement réel en CI hors ligne** → compensée par la validation syntaxique `/bin/bash -n` du script généré, les assertions SHA-256 et la vérification locale sur le poste macOS lors de `apply`.
