# Proposal

**Ticket lié** : `collonville-tom/llm-engineering#8` (dans la continuité de `#1`)

## Why

Aujourd'hui, `harness-bundle/` expose quatre scripts shell distincts aux options qui se recoupent (`install.sh`, `scripts/check_prerequisites.sh`, `scripts/sync_from_local.sh`, `scripts/sync_third_party_skills.sh`). Cela alourdit l'usage quotidien pour les développeurs, les agents IA, les hooks et les futurs Dockerfiles (`collonville-tom/dockerfile#2`, `#3`, `#8`). Regrouper ces opérations derrière une façade unique `harness.sh` avant la consommation en conteneur fige une interface CLI cohérente et durable sous forme de specs OpenSpec.

## What Changes

- Ajout du point d'entrée unique `harness-bundle/harness.sh` (compatible Bash 3.2) exposant 4 sous-commandes symétriques (`install`, `sync`, `check`, `prereqs`) et une aide `--help` globale et par sous-commande.
- Adoption d'un **profil par défaut 100 % hors ligne et sûr** :
  - `install` déploie uniquement le bundle déclaré dans `manifest.json` (opt-in `--with-skills`, `--check-deps`, `--all`).
  - `sync` exécute `--local --diff` en lecture seule (opt-in `--skills` pour recapturer `skills-lock.json` et `--apply` pour appliquer).
  - `check` réalise un audit global lecture seule hors ligne (bundle, garde-fou/templates et empreintes SHA-256 des skills tiers ; opt-in `--deps`).
  - `prereqs` conserve le bootstrap Bash pur (`readlink`, `diff`, `ln`, `cp`, `mv`, `mkdir`, `date`, `git`, `python3 >= 3.9`, y compris en `--json`) et expose le préflight détaillé (`core,bundle` par défaut).
- Agrégation JSON valide (un seul objet JSON) pour les exécutions multi-cibles (`check --json`, `sync --json`).
- **BREAKING** : suppression directe de `install.sh` (aucun Dockerfile ne le consomme encore, pas d'alias mince) et des 3 wrappers redondants (`scripts/check_prerequisites.sh`, `scripts/sync_from_local.sh`, `scripts/sync_third_party_skills.sh`).
- **BREAKING** : réduction de la projection `manifest.json["scripts"]` de 7 à 2 entrées (`check_harness_bundle_sync.py` en `symlink` + `copy`, et `harness.sh` avec `symlinkOnly: true`, exclu en `--mode copy`). Les 3 moteurs Python internes restent dans `harness-bundle/scripts/` hors projection locale.
- Ajout des modules internes `scripts/bundle_installer.py` et `scripts/harness_cli.py` pour isoler l'orchestration CLI et le déploiement piloté par `manifest.json`.
- Absorption demandée dans ce change `#8` : ajout de la règle globale `rules/subagent-delegation.md` (déclarée dans `manifest.json["rules"]`, documentée dans `README.md` et projetée dans `~/.gemini/config/rules/`).
- Mise à jour des références (`manifest.json`, `README.md`, `rules/harness-bundle-sync.md`, messages de remédiation de `scripts/check_harness_bundle_sync.py`, action `verify-bundle-quality` de `openspec/config.yaml`) et nettoyage des 6 anciens symlinks devenus obsolètes dans `~/.gemini/config/scripts/`.
- Adaptation et enrichissement de la suite de tests `unittest` hors ligne (dont tests de caractérisation préalables).

## Capabilities

### New Capabilities
- `harness-cli`: Interface CLI unifiée `harness.sh` (`install`, `sync`, `check`, `prereqs`), bootstrap Bash pur, comportements hors ligne par défaut, agrégation `--json` valide et invariants de portabilité/sécurité.
- `bundle-manifest-projection`: Contrat de projection des scripts dans `manifest.json` (`symlinkOnly: true`), retrait des wrappers shell redondants, cohérence des références et immutabilité des skills externes.

### Modified Capabilities
<!-- Aucune spécification existante dans openspec/specs/ à modifier. -->

## Impact

- **Fichiers supprimés** : `install.sh`, `scripts/check_prerequisites.sh`, `scripts/sync_from_local.sh`, `scripts/sync_third_party_skills.sh`.
- **Fichiers créés** : `harness.sh`, `scripts/harness_cli.py`, `scripts/bundle_installer.py`, `rules/subagent-delegation.md`, `tests/test_harness_cli.py`.
- **Fichiers modifiés** : `manifest.json`, `README.md`, `rules/harness-bundle-sync.md`, `scripts/check_harness_bundle_sync.py`, `openspec/config.yaml`, `tests/test_check_prerequisites.py`, `tests/test_sync_from_local.py`, `tests/test_sync_third_party_skills.py`, `tests/test_check_harness_bundle_sync.py`.
- **Poste local** : bascule vers `~/.gemini/config/scripts/{check_harness_bundle_sync.py,harness.sh}` et suppression des 6 symlinks obsolètes.
- **Dépendances** : aucune nouvelle dépendance externe (Bash 3.2, coreutils POSIX, `git`, Python 3.9+ stdlib uniquement ; aucune dépendance `npx`). Le format `skills-lock.json` v2 reste inchangé.

## Hors périmètre

- **Sécurité dépôt public** : aucun secret, token, fichier d'authentification (`mcp_config.json`, `hooks.json` local, `hosts.yml`, `config.json`, `.harness-bundle-local.json`) ni chemin personnel (`/Users/<user>/`, `/home/<user>/`) ne peut être introduit ni versionné.
- **Immutabilité des skills externes** : les skills de base `openspec` / `openspec-*` et tous les skills tiers sous `~/.agents/skills/*` restent strictement en lecture seule ; aucune modification directe n'est effectuée.
- **Projection multi-harnais** (`~/.claude/skills/`, `~/.config/opencode/`, etc.) et **politique de release / tags Git** : restent suivies dans `collonville-tom/llm-engineering#1`.
- **Versions CLI et plugins d'économie de tokens** : restent suivis dans `#2` et `#3`.
- **Instanciation de templates par variables d'environnement** (`envsubst` ou équivalent) et **format `skills-lock.json` v2** : inchangés dans ce change.
