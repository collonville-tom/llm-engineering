# harness-cli Specification

## Purpose

Fournir un point d'entrée CLI unique `harness.sh` unifiant l'installation, la synchronisation inverse, l'audit global lecture seule et le préflight des dépendances de `harness-bundle/`, avec des comportements par défaut 100 % hors ligne et une sortie JSON agrégée valide.

## Requirements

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

### Requirement: Sous-commande `sync` locale et lecture seule par défaut
La sous-commande `harness.sh sync` SHALL exécuter par défaut l'audit local en lecture seule (`--local --diff`) sans modifier le dépôt ni interroger `~/.agents/.skill-lock.json`. L'écriture (`--apply`) et la recapture de `skills-lock.json` (`--skills`) MUST être opt-in explicites.

#### Scenario: Audit par défaut sans effet de bord
- **WHEN** `harness.sh sync` est exécuté sans option
- **THEN** seul l'écart local entre `~/.gemini/config/` (ou `--source`) et `harness-bundle/` est rapporté en lecture seule
- **AND** `skills-lock.json` n'est ni lu pour recapture ni modifié, même si `~/.agents/.skill-lock.json` est absent

#### Scenario: Recapture opt-in des skills tiers (`--skills`)
- **WHEN** `harness.sh sync --skills --diff` est exécuté avec `--global-lock` (et optionnellement `--merge-lock` / `--merge-skills-dir`)
- **THEN** la capture est simulée sans réécrire `skills-lock.json`
- **AND** `skills-lock.json` n'est écrit que lorsque `--apply` est explicitement fourni

#### Scenario: Combinaison explicite `--local --skills` en JSON
- **WHEN** `harness.sh sync --local --skills --diff --json` est exécuté
- **THEN** la sortie standard est un unique objet JSON valide contenant les clés `ok`, `mode`, `local` et `skills`
- **AND** le code de sortie vaut `0` si aucune dérive ni blocage n'est détecté, `1` sinon

#### Scenario: Blocage de sécurité dépôt public lors de l'export local
- **WHEN** un élément local candidat à l'export contient un secret, un nom de fichier interdit ou un chemin absolu personnel (`/Users/<user>/`, `/home/<user>/`)
- **THEN** `harness.sh sync --apply` refuse d'exporter cet élément, ne crée pas de symlink vers le dépôt pour cet élément et retourne `1`
- **AND** les autres options locales (`--source`, `--no-templates`, `--include`) restent honorées

### Requirement: Sous-commande `check` globale, lecture seule et hors ligne
La sous-commande `harness.sh check` SHALL vérifier en lecture seule et hors ligne la conformité du déploiement (`manifest.json`, ainsi que la dérive garde-fou/templates en mode `symlink`) et l'intégrité SHA-256 des skills tiers (`skills-lock.json`). La vérification des skills peut être désactivée par `--no-skills`, et le préflight de dépendances est opt-in via `--deps`.

#### Scenario: Audit par défaut hors ligne en mode symlink
- **WHEN** `harness.sh check --target <dir> --skills-target <skills_dir> --skills-lockfile <lock>` est exécuté sans `--deps`
- **THEN** le bundle et les empreintes SHA-256 des skills tiers sont vérifiés sans écriture ni accès réseau
- **AND** le code de sortie est `0` si tout est conforme et `1` en cas de dérive ou d'empreinte invalide

#### Scenario: Désactivation des skills et audit en mode copy
- **WHEN** `harness.sh check --mode copy --target <dir> --no-skills` est exécuté
- **THEN** seules les entrées non `symlinkOnly` de `manifest.json` sont comparées par contenu dans `<dir>`
- **AND** la vérification du lockfile des skills tiers est ignorée

#### Scenario: Sortie `--json` agrégée unique avec `--deps`
- **WHEN** `harness.sh check --deps --deps-profile <profil> --deps-manifest <manifest> --runtime --strict-warnings --json` est exécuté
- **THEN** la sortie standard est un unique objet JSON valide regroupant `ok`, `bundle` et, selon les options actives, `guard`, `skills` et `deps`
- **AND** aucune concaténation de plusieurs objets JSON n'est émise

### Requirement: Sous-commande `prereqs` avec bootstrap Bash pur
La sous-commande `harness.sh prereqs` SHALL exécuter le préflight déclaratif en lecture seule (profils `core,bundle` par défaut) en conservant un bootstrap Bash pur exécuté avant tout appel Python pour vérifier la présence des utilitaires requis (`readlink`, `diff`, `ln`, `cp`, `mv`, `mkdir`, `date`, `git`) et de `python3 >= 3.9`.

#### Scenario: Absence de `python3` détectée au bootstrap (texte et JSON)
- **WHEN** `harness.sh prereqs` ou `harness.sh prereqs --json` est exécuté dans un `PATH` dépourvu de `python3`
- **THEN** le bootstrap échoue avec le code `1` sans invoquer Python
- **AND** en mode `--json`, la sortie est un objet JSON valide contenant `"ok": false`, `"stage": "bootstrap"`, `"missing"` et `"installHint"`

#### Scenario: Relais des options avancées de préflight
- **WHEN** `harness.sh prereqs` est invoqué avec `--profile`, `--os auto|macos|ubuntu`, `--print-install`, `--runtime`, `--strict-warnings`, `--manifest` ou `--json` (ou `harness.sh install --check-deps` avec `--deps-profile`, `--deps-manifest` ou `--json`, et `harness.sh check --deps` ajoutant `--runtime` et `--strict-warnings`)
- **THEN** le préflight produit le diagnostic correspondant en lecture seule sans exécuter d'installation silencieuse

### Requirement: Invariants de portabilité et de sécurité dépôt public
La CLI unifiée `harness.sh` et ses moteurs Python SHALL fonctionner sous Bash 3.2 (macOS `/bin/bash`) et Python 3.9+ (bibliothèque standard uniquement, sans dépendance `npx`) et ne MUST jamais journaliser, versionner ni exporter de secret ou de chemin absolu personnel.

#### Scenario: Exécution portable hors ligne sur macOS et Ubuntu
- **WHEN** la suite de tests est exécutée avec Bash 3.2+ et Python 3.9+ sans accès réseau ni `npx`
- **THEN** l'ensemble des sous-commandes et validations hors ligne s'exécutent sans syntaxe Bash 4+ ni dépendance tierce
- **AND** aucune sortie ni fichier généré dans le dépôt ne contient de secret ou de chemin absolu hôte (`/Users/<user>/`, `/home/<user>/`)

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
