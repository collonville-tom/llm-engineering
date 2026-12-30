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
La refonte de la CLI et de `manifest.json` SHALL préserver l'immutabilité absolue des skills de base `openspec` / `openspec-*` et des skills tiers sous `~/.agents/skills/*`, ainsi que la compatibilité Python 3.9+ stdlib et le format `skills-lock.json` v2.

#### Scenario: Verrou `PreToolUse` et préservation du lockfile v2
- **WHEN** le garde-fou `PreToolUse` reçoit une tentative d'édition sur un skill `openspec`, `openspec-*` ou sous `~/.agents/skills/`
- **THEN** l'opération est refusée (`"decision": "deny"`)
- **AND** `skills-lock.json` conserve son schéma v2 et ses 31 entrées épinglées inchangées

### Requirement: Déclaration et projection de la règle globale de délégation par sous-agents
Le dépôt `harness-bundle/` SHALL inclure et déclarer dans `manifest.json` (`rules`) la règle globale `rules/subagent-delegation.md`, la documenter dans `README.md` et la projeter via `harness.sh install` dans `~/.gemini/config/rules/` sans introduire de secret ni de chemin absolu personnel.

#### Scenario: Déclaration et projection locale de `subagent-delegation.md`
- **WHEN** `harness.sh install --mode symlink` et `harness.sh check` sont exécutés sur un poste de développement
- **THEN** `rules/subagent-delegation.md` est déclarée dans `manifest.json["rules"]`, documentée dans `README.md` et liée dans `~/.gemini/config/rules/subagent-delegation.md`
- **AND** aucun secret ni chemin absolu personnel (`/Users/<user>/`, `/home/<user>/`) n'y figure
