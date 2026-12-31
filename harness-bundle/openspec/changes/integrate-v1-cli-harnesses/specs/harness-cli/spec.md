# Spec Delta

## MODIFIED Requirements

### Requirement: Sous-commande `install-tools` déclarative et sûre par défaut
`harness.sh install-tools` SHALL fonctionner en `--dry-run` par défaut (profil défaut `optim`), trier les dépendances via `dependsOn` (`core` → `toolchain` → `bundle` → `optim` → `harnesses` → `harnesses-extra`), ne rien exécuter sans `--apply`, et accepter `--profile <csv|all>`, `--os <auto|macos|ubuntu>`, `--emit-script`, `--force`, `--manifest` et `--json`.

#### Scenario: Simulation par défaut sans effet de bord
- **WHEN** `harness.sh install-tools --profile optim` est exécuté sans `--apply`
- **THEN** aucune commande d'installation n'est exécutée sur le système
- **AND** la sortie liste les actions prévues dans l'ordre topologique et les entrées déjà satisfaites ou ignorées

#### Scenario: Génération de script Dockerfile via `--emit-script`
- **WHEN** `harness.sh install-tools --profile all --os ubuntu --emit-script` est exécuté depuis macOS ou Linux
- **THEN** la sortie standard est un script shell autonome débutant par `#!/usr/bin/env bash` et `set -euo pipefail`, avec un préambule `apt-get update` conditionnel si des commandes `apt-get install` sont émises
- **AND** les dépendances sont émises dans l'ordre `dependsOn` (`core` → `toolchain` → `bundle` → `optim` → `harnesses` → `harnesses-extra`), et les entrées informatives (`Preinstalled...`, `# ...`, `COPY --from=...`) sont émises en commentaires `# SKIP`

#### Scenario: Filtrage et ordre des profils `harnesses` et `harnesses-extra`
- **WHEN** `harness.sh install-tools --profile harnesses --os ubuntu --emit-script` puis `--profile all --os ubuntu --emit-script` sont exécutés
- **THEN** le script `harnesses` passe la syntaxe `/bin/bash -n`, inclut `copilot`, `opencode`, `claude`, `codex`, `codex-acp`, `mistral-vibe` et `aider` (avec `codex` avant `codex-acp`) et n'inclut pas `goose`
- **AND** le script `all` place `uv` avant `uv-python-3.12`, `uv-python-3.12` avant `mistral-vibe` et `aider`, et émet `goose` sous `harnesses-extra` en fin de script
- **AND** aucun script généré ne contient de secret ou de chemin absolu personnel (`/Users/<user>/`, `/home/<user>/`)

#### Scenario: Exécution opt-in via `--apply` et re-vérification préflight
- **WHEN** `harness.sh install-tools --profile optim --apply` est exécuté avec des outils manquants
- **THEN** seules les dépendances non `OK` disposant d'une commande exécutable sont installées dans l'ordre topologique (sauf si `--force` est fourni)
- **AND** une vérification préflight est relancée en fin d'exécution pour calculer le code de sortie (`0` si conforme, `1` en cas d'échec)

#### Scenario: Sortie JSON agrégée unique et erreurs de paramètres ou cycle
- **WHEN** `harness.sh install-tools` est invoqué avec `--json`
- **THEN** la sortie standard est un unique objet JSON valide contenant `ok`, `mode`, `os`, `profiles`, `actions`, `skipped` et `verification`
- **AND** un profil inconnu, un manifeste invalide ou un cycle `dependsOn` retourne le code de sortie `2`

#### Scenario: Invariants de sécurité et portabilité
- **WHEN** `harness.sh install-tools` est exécuté et testé hors ligne avec commandes simulées
- **THEN** il fonctionne sous Bash 3.2 et Python 3.9+ (stdlib uniquement) sans accès réseau implicite
- **AND** aucune sortie ni aucun script généré ne contient de secret ou de chemin absolu personnel (`/Users/<user>/`, `/home/<user>/`)
