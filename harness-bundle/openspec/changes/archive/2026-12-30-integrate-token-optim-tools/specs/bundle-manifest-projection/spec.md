# Spec Delta

## MODIFIED Requirements

### Requirement: Immutabilité des skills externes
La refonte de la CLI, du manifeste et du lockfile SHALL préserver l'immutabilité absolue des skills `openspec` / `openspec-*` et des skills tiers sous `~/.agents/skills/*`, la compatibilité Python 3.9+ stdlib et le schéma `skills-lock.json` v2 (31 → 33 entrées). La régénération opt-in des skills OpenSpec passe uniquement par la CLI `openspec`.

#### Scenario: Verrou `PreToolUse` et préservation du lockfile v2
- **WHEN** le garde-fou `PreToolUse` reçoit une tentative d'édition sur un skill `openspec`, `openspec-*` ou sous `~/.agents/skills/`
- **THEN** l'opération est refusée (`"decision": "deny"`)
- **AND** `skills-lock.json` conserve son schéma v2 et épingle exactement 33 skills incluant `ponytail` et `ponytail-audit` (commit SHA complet et SHA-256) sans `ponytail-review`
- **AND** les skills de base `openspec` / `openspec-*` ne sont ni copiés ni modifiés dans `harness-bundle/`

## ADDED Requirements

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
