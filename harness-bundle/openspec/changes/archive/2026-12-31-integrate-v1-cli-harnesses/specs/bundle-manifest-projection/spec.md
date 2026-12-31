# Spec Delta

## ADDED Requirements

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
