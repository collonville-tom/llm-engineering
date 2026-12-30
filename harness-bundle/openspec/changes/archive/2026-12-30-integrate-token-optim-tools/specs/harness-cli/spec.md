# Spec Delta

## MODIFIED Requirements

### Requirement: Point d'entrée unique et résolution de symlink
Le dépôt `harness-bundle/` SHALL exposer un exécutable unique `harness.sh` compatible Bash 3.2 qui expose cinq sous-commandes symétriques (`install`, `sync`, `check`, `prereqs`, `install-tools`) ainsi qu'une aide `--help` / `-h` globale et par sous-commande. Le script MUST résoudre la racine du bundle même lorsqu'il est invoqué à travers un lien symbolique (par exemple `~/.gemini/config/scripts/harness.sh`).

#### Scenario: Invocation via lien symbolique
- **WHEN** `harness.sh` est exécuté depuis un lien symbolique situé hors du dépôt avec une sous-commande valide
- **THEN** le script résout le répertoire réel de `harness-bundle/` avant de déléguer aux moteurs internes
- **AND** il exécute la sous-commande avec `manifest.json` et `skills-lock.json` issus du dépôt résolu

#### Scenario: Sous-commande absente ou inconnue
- **WHEN** `harness.sh` est invoqué sans argument ou avec une sous-commande inconnue
- **THEN** il affiche un message d'usage concis sur `stderr`
- **AND** il retourne le code de sortie `2`

#### Scenario: Aide globale et par sous-commande
- **WHEN** l'utilisateur invoque `harness.sh --help` ou `harness.sh <sous-commande> --help`
- **THEN** la sortie décrit la sous-commande et ses options supportées sans effectuer d'effet de bord
- **AND** le code de sortie est `0`

### Requirement: Sous-commande `install` hors ligne par défaut
La sous-commande `harness.sh install` SHALL déployer par défaut uniquement les entrées éligibles de `manifest.json` en mode `symlink` vers `${GEMINI_CONFIG_DIR}` (défaut `~/.gemini/config`), sans accès réseau. Les opérations de préflight (`--check-deps`), de restauration de skills tiers (`--with-skills`) et de régénération des skills de base OpenSpec (`--with-openspec-skills`, avec `--openspec-tools` facultatif, ou `--all` combinant les trois) MUST être explicitement activées par option.

#### Scenario: Déploiement par défaut hors ligne en mode symlink
- **WHEN** `harness.sh install --target <dir>` est exécuté sans drapeau réseau
- **THEN** seules les entrées éligibles de `manifest.json` sont liées en symlinks dans `<dir>`
- **AND** aucun `git fetch`, vérification de dépendances ni initialisation OpenSpec n'est déclenché

#### Scenario: Déploiement autonome en mode copy avec sauvegarde
- **WHEN** `harness.sh install --mode copy --target <dir> --replace` est exécuté sur une cible contenant déjà une entrée
- **THEN** l'entrée existante est déplacée vers `<dir>/.backup-<timestamp>/` avant la copie
- **AND** les entrées marquées `symlinkOnly: true` dans `manifest.json` sont ignorées sans erreur

#### Scenario: Simulation sans écriture (`--dry-run`)
- **WHEN** `harness.sh install --dry-run` est exécuté
- **THEN** aucune création, sauvegarde ni suppression n'est effectuée dans la cible
- **AND** les actions prévues sont listées en sortie

#### Scenario: Préflight bloquant avant déploiement (`--check-deps`)
- **WHEN** `harness.sh install --check-deps --deps-profile <profil> --deps-manifest <manifest> --target <dir>` échoue sur une dépendance manquante ou trop ancienne
- **THEN** la commande retourne le code `1`
- **AND** le répertoire cible `<dir>` n'est ni créé ni modifié

#### Scenario: Restauration opt-in des skills tiers (`--with-skills` et `--all`)
- **WHEN** `harness.sh install --with-skills --skills-target <dir> --skills-lockfile <lock>` ou `--all` est exécuté
- **THEN** les skills tiers épinglés dans le lockfile sont restaurés par `git` et vérifiés par SHA-256 (et supprimés s'ils ne sont pas verrouillés lorsque `--prune-skills` est fourni, tout en préservant les skills de base `openspec` / `openspec-*`)
- **AND** avec `--all`, le préflight de dépendances et la régénération des skills de base OpenSpec sont également exécutés

#### Scenario: Régénération opt-in des skills de base OpenSpec (`--with-openspec-skills` et `--all`)
- **WHEN** `harness.sh install --with-openspec-skills` (ou `--all`) est exécuté avec optionnellement `--openspec-tools <csv>` (défaut lu dans `manifest.json["openspecBaseSkills"]["defaultTools"]`, soit `antigravity-cli,agents`)
- **THEN** `openspec init --scope global --tools <tools> --force --no-animation <tmp>` est invoqué avec `OPENSPEC_TELEMETRY=0` dans un répertoire temporaire supprimé en fin d'appel (sans créer de dossier `openspec/` dans le répertoire courant)
- **AND** en mode `--dry-run`, aucune exécution n'est effectuée et l'action prévue est rapportée sous `openspecSkills`

## ADDED Requirements

### Requirement: Sous-commande `install-tools` déclarative et sûre par défaut
La sous-commande `harness.sh install-tools` SHALL fonctionner en lecture seule (`--dry-run`) par défaut pour les profils sélectionnés dans `manifest.json` (défaut `optim`), en ordonnant les dépendances par tri topologique stable sur `dependsOn` (`core` → `toolchain` → `bundle` → `optim` → `harnesses`). Elle MUST ne jamais exécuter de commande d'installation sans `--apply`, et MUST accepter `--profile <csv|all>`, `--os <auto|macos|ubuntu>`, `--emit-script`, `--force`, `--manifest` et `--json`.

#### Scenario: Simulation par défaut sans effet de bord
- **WHEN** `harness.sh install-tools --profile optim` est exécuté sans `--apply`
- **THEN** aucune commande d'installation n'est exécutée sur le système
- **AND** la sortie liste les actions prévues dans l'ordre topologique et les entrées déjà satisfaites ou ignorées

#### Scenario: Génération de script Dockerfile via `--emit-script`
- **WHEN** `harness.sh install-tools --profile all --os ubuntu --emit-script` est exécuté depuis macOS ou Linux
- **THEN** la sortie standard est un script shell autonome débutant par `#!/usr/bin/env bash` et `set -euo pipefail`, avec un préambule `apt-get update` conditionnel si des commandes `apt-get install` sont émises
- **AND** les dépendances sont émises dans l'ordre `dependsOn` (`core` → `toolchain` → `bundle` → `optim` → `harnesses`), et les entrées informatives (`Preinstalled...`, `# ...`, `COPY --from=...`) sont émises en commentaires `# SKIP`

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
