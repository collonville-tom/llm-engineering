# bundle-manifest-projection Specification

## Purpose

Définir le contrat de projection déclarative des scripts dans `manifest.json`, la suppression des scripts shell redondants, la cohérence des références documentaires et de garde-fou, et la préservation de l'immutabilité des skills externes.

## Requirements

### Requirement: Retrait des scripts shell redondants
Après introduction de `harness.sh`, `harness-bundle/` SHALL ne plus conserver `install.sh` ni les trois wrappers shell redondants (`scripts/check_prerequisites.sh`, `scripts/sync_from_local.sh`, `scripts/sync_third_party_skills.sh`).

#### Scenario: Absence de façades shell obsolètes
- **WHEN** l'arborescence de `harness-bundle/` est inspectée après application du change
- **THEN** `install.sh`, `scripts/check_prerequisites.sh`, `scripts/sync_from_local.sh` et `scripts/sync_third_party_skills.sh` n'existent plus
- **AND** `harness.sh` est exécutable à la racine du bundle

### Requirement: Projection minimale des scripts avec support `symlinkOnly`
La section `scripts` de `manifest.json` SHALL projeter uniquement deux entrées : `check_harness_bundle_sync.py` (actif en `symlink` et en `copy`) et `harness.sh` marqué `"symlinkOnly": true` (projeté uniquement en `symlink`). Les moteurs Python internes (`check_prerequisites.py`, `sync_from_local.py`, `sync_third_party_skills.py`, `bundle_installer.py`, `harness_cli.py`) MUST rester dans `harness-bundle/scripts/` hors projection locale.

#### Scenario: Déploiement en mode `symlink` sur poste local
- **WHEN** `harness.sh install --mode symlink --target <dir>` et `harness.sh check --mode symlink --target <dir>` sont exécutés
- **THEN** `<dir>/scripts/check_harness_bundle_sync.py` et `<dir>/scripts/harness.sh` sont liés vers le dépôt
- **AND** les moteurs internes ne sont pas liés dans `<dir>/scripts/`

#### Scenario: Déploiement autonome en mode `copy` (conteneurs)
- **WHEN** `harness.sh install --mode copy --target <dir>` puis `harness.sh check --mode copy --target <dir> --no-skills` sont exécutés
- **THEN** `<dir>/scripts/check_harness_bundle_sync.py` est copié dans `<dir>/scripts/`
- **AND** `harness.sh` (marqué `symlinkOnly: true`) est ignoré sans erreur ni faux positif de dérive

#### Scenario: Cohérence avec le garde-fou de synchronisation
- **WHEN** le garde-fou `check_harness_bundle_sync.py` audite `~/.gemini/config/scripts/` après bascule locale
- **THEN** il valide uniquement les deux symlinks déclarés (`check_harness_bundle_sync.py` et `harness.sh`)
- **AND** les six anciens symlinks retirés de `manifest.json` sont signalés comme dérive s'ils subsistent en local

### Requirement: Cohérence des références et hygiène dépôt public
La documentation, les règles, les messages de remédiation du garde-fou et la configuration OpenSpec SHALL référencer `harness.sh` (et non les quatre anciens scripts supprimés) sans introduire de secret ni de chemin absolu personnel.

#### Scenario: Alignement des références documentaires et hooks
- **WHEN** `README.md`, `rules/harness-bundle-sync.md`, `scripts/check_harness_bundle_sync.py` et `openspec/config.yaml` sont inspectés
- **THEN** toutes les commandes recommandées pointent vers `harness.sh` (`install`, `sync`, `check`, `prereqs`)
- **AND** aucun fichier versionné ne contient de secret ou de chemin personnel (`/Users/<user>/`, `/home/<user>/`)

### Requirement: Immutabilité des skills externes
La refonte de la CLI, du manifeste et du lockfile SHALL préserver l'immutabilité absolue des skills `openspec` / `openspec-*` et des skills tiers sous `~/.agents/skills/*`, la compatibilité Python 3.9+ stdlib et le schéma `skills-lock.json` v2 (31 → 33 entrées). La régénération opt-in des skills OpenSpec passe uniquement par la CLI `openspec`.

#### Scenario: Verrou `PreToolUse` et préservation du lockfile v2
- **WHEN** le garde-fou `PreToolUse` reçoit une tentative d'édition sur un skill `openspec`, `openspec-*` ou sous `~/.agents/skills/`
- **THEN** l'opération est refusée (`"decision": "deny"`)
- **AND** `skills-lock.json` conserve son schéma v2 et épingle exactement 33 skills incluant `ponytail` et `ponytail-audit` (commit SHA complet et SHA-256) sans `ponytail-review`
- **AND** les skills de base `openspec` / `openspec-*` ne sont ni copiés ni modifiés dans `harness-bundle/`

### Requirement: Déclaration et projection de la règle globale de délégation par sous-agents
Le dépôt `harness-bundle/` SHALL inclure et déclarer dans `manifest.json` (`rules`) la règle globale `rules/subagent-delegation.md`, la documenter dans `README.md` et la projeter via `harness.sh install` dans `~/.gemini/config/rules/` sans introduire de secret ni de chemin absolu personnel.

#### Scenario: Déclaration et projection locale de `subagent-delegation.md`
- **WHEN** `harness.sh install --mode symlink` et `harness.sh check` sont exécutés sur un poste de développement
- **THEN** `rules/subagent-delegation.md` est déclarée dans `manifest.json["rules"]`, documentée dans `README.md` et liée dans `~/.gemini/config/rules/subagent-delegation.md`
- **AND** aucun secret ni chemin absolu personnel (`/Users/<user>/`, `/home/<user>/`) n'y figure

### Requirement: Profil déclaratif `optim` et reproductibilité machine vierge dans `manifest.json`
`manifest.json` SHALL déclarer `optim`, `curl` dans `core`, `dependsOn` optionnel, `openspecBaseSkills` comme source de vérité unique, et `node.minVersion` à `24.0.0`, tout en fournissant des commandes Linux vérifiées SHA-256. La projection `scripts` MUST rester strictement limitée à `check_harness_bundle_sync.py` et `harness.sh`.

#### Scenario: Déclaration des dépendances d'économie de tokens, `dependsOn` et versions épinglées
- **WHEN** `manifest.json` est chargé par `check_prerequisites.py`, `check_harness_bundle_sync.py` et `install_tools.py`
- **THEN** le profil `optim` contient `rtk` (`1.0.1`), `mcporter` (`0.20.1`) et `neuledge-context` (`2.0.6`, binaire `context`), `core` contient `curl` (`tar`, `ca-certificates` Ubuntu), toutes les références `dependsOn` pointent vers des IDs existants sans cycle, et `openspecBaseSkills` liste les 7 skills de base avec `defaultTools: ["antigravity-cli", "agents"]`
- **AND** `node.minVersion` vaut `24.0.0`, les commandes `ubuntu` de `node` (`26.15.1`), `uv` (`0.14.0`, `dockerfileHint` multi-stage conservé), `gh` (`2.108.0`) et `rtk` (`1.0.1`) vérifient leurs empreintes SHA-256 officielles, et `scripts` projetés restent exactement `["check_harness_bundle_sync.py", "harness.sh"]`

### Requirement: Déclaration et projection de la règle `token-optimization-tools.md`
Le dépôt `harness-bundle/` SHALL inclure, déclarer dans `manifest.json["rules"]`, documenter dans `README.md` et projeter via `harness.sh install` la règle `rules/token-optimization-tools.md` (frontmatter `trigger: always_on`), sans secret ni chemin absolu personnel.

#### Scenario: Déclaration, contenu opérationnel et projection locale
- **WHEN** `harness.sh install --mode symlink` et `harness.sh check` sont exécutés sur un poste de développement
- **THEN** `rules/token-optimization-tools.md` est déclarée dans `manifest.json["rules"]`, documentée dans `README.md` et liée dans `~/.gemini/config/rules/token-optimization-tools.md`
- **AND** la règle prescrit `rtk` pour `git`/`rg`/tests (avec `rtk recall <id>` sur échec), proscrit `mcporter list <serveur> --schema` sur gros serveurs (CA TLS via `NODE_EXTRA_CA_CERTS` pour Jenkins), documente la limite `.txt` Django de `Neuledge Context` et réserve `ponytail` / `ponytail-audit` à un usage à la demande sans secret ni chemin personnel

### Requirement: Déclaration des harnais CLI V1 validés et de `uv-python-3.12` dans `manifest.json`
`manifest.json` (v1.1) SHALL déclarer `uv-python-3.12` (`toolchain`), les harnais CLI V1 cœur validés dans `#2` (`harnesses`) et le profil optionnel `harnesses-extra` (`goose`). Les archives Linux MUST vérifier leur SHA-256, `claude` Ubuntu MUST activer `--allow-scripts` (`npm 11`), `scripts` projetés et `skills-lock.json` MUST rester inchangés, sans secret ni chemin hôte.

#### Scenario: Déclaration de `uv-python-3.12`, `harnesses` et `harnesses-extra`
- **WHEN** `manifest.json` est chargé par `check_prerequisites.py` et `install_tools.py`
- **THEN** `toolchain` contient `uv-python-3.12` (`pinnedVersion: "3.12.16"`, `minVersion: "3.12.0"`, `dependsOn: ["uv"]`)
- **AND** `harnesses` contient `copilot` (`1.0.129`), `opencode` (`2.6.6`), `claude` (`2.1.358`), `codex` (`0.180.0`), `codex-acp` (`2.18.0`, `dependsOn: ["npm", "codex"]`), `mistral-vibe` (`3.2.10`, binaire `vibe`, `additionalBinaries: ["vibe-acp", "vibe-app-server"]`, `dependsOn: ["uv", "uv-python-3.12"]`) et `aider` (`0.86.2`, `dependsOn: ["uv", "uv-python-3.12"]`)
- **AND** `dependencyProfiles` déclare `harnesses-extra` contenant `goose` (`1.64.0`, `optional: true`, `dependsOn: ["curl"]`)

#### Scenario: Vérification SHA-256 Linux et compatibilité `npm 11`
- **WHEN** les commandes d'installation `ubuntu` des nouveaux harnais sont inspectées
- **THEN** `opencode` vérifie son archive `v2.6.6` contre `SHA256SUMS` officiel via `sha256sum -c` (et `shasum -a 256 -c` sur macOS)
- **AND** `goose` vérifie son archive `v1.64.0` via empreintes SHA-256 épinglées pour `x86_64` et `aarch64`
- **AND** `claude` passe `--allow-scripts=@anthropic-ai/claude-code` sur Ubuntu pour la compatibilité `npm 11`

#### Scenario: Invariants dépôt public, compatibilité et immutabilité des skills externes
- **WHEN** `manifest.json`, `README.md` et les moteurs Python sont audités après application du change
- **THEN** toutes les références `dependsOn` pointent vers des IDs existants sans cycle
- **AND** la projection `scripts` reste exactement `["check_harness_bundle_sync.py", "harness.sh"]` et `skills-lock.json` conserve 33 skills inchangés
- **AND** aucun secret ni chemin absolu hôte (`/Users/<user>/`, `/home/<user>/`) n'apparaît dans les fichiers versionnés, et la compatibilité Bash 3.2 / Python 3.9+ stdlib est préservée
