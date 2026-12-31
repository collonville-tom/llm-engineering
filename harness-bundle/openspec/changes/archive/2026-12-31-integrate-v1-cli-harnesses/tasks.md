# Tasks

## 1. Tests de caractérisation & baseline

- [x] 1.1 Exécuter la suite existante (`python3 -m unittest discover -s tests -q` depuis `harness-bundle/`) et vérifier qu'elle est 100 % verte avant toute modification.
- [x] 1.2 Ajouter dans `tests/test_check_prerequisites.py` les tests de caractérisation pour l'alignement `format_dep_rows` avec un nom de profil de 15 caractères (`harnesses-extra`) ainsi que le parsing des 7 nouveaux formats `--version` (`opencode`, `claude`, `codex`, `codex-acp`, `vibe`, `aider`, `goose`) et `cpython-3.12.16`, puis vérifier le résultat via `python3 -m unittest tests/test_check_prerequisites.py -q`.

## 2. Manifeste déclaratif & ajustements moteurs

- [x] 2.1 Mettre à jour `manifest.json` (schéma v1.1 conservé) : ajouter `uv-python-3.12` (`3.12.16`, `dependsOn: ["uv"]`) dans `toolchain`, ajouter `opencode` (`2.6.6`, vérif `SHA256SUMS` macOS/Ubuntu), `claude` (`2.1.358`, `--allow-scripts=@anthropic-ai/claude-code` sur Ubuntu, note sans `--bare` + `claude mcp serve`), `codex` (`0.180.0`), `codex-acp` (`2.18.0`, `dependsOn: ["npm", "codex"]`), `mistral-vibe` (`3.2.10`, compagnons `vibe-acp`/`vibe-app-server`, `dependsOn: ["uv", "uv-python-3.12"]`) et `aider` (`0.86.2`, `dependsOn: ["uv", "uv-python-3.12"]`, note `AIDER_ANALYTICS_DISABLE=true`) dans `harnesses`, et créer le profil `harnesses-extra` contenant `goose` (`1.64.0`, `optional: true`, empreintes SHA-256 épinglées `x86_64`/`aarch64` sur Ubuntu, `brew install block-goose-cli` sur macOS) ; vérifier le JSON valide et l'absence de cycle `dependsOn`.
- [x] 2.2 Étendre `CANONICAL_PROFILE_ORDER` dans `scripts/install_tools.py` pour inclure `"harnesses-extra"` après `"harnesses"`, et ajuster la largeur de colonne `PROFILE` (`<10` → `<16`) dans `format_dep_rows` de `scripts/check_prerequisites.py` ; vérifier par exécution ciblée de `tests/test_install_tools.py` et `tests/test_check_prerequisites.py`.
- [x] 2.3 Compléter `ManifestContractTests` dans `tests/test_check_prerequisites.py` (profils `harnesses`/`harnesses-extra`, `uv-python-3.12`, SHA-256 `opencode`/`goose`, `--allow-scripts` `claude`, projection `scripts` inchangée à 2 entrées, `dependsOn` résolus sans cycle) et `InstallToolsCliTests` dans `tests/test_install_tools.py` (`--emit-script` pour `harnesses` sans `goose`, `harnesses-extra` avec `goose`, et `all` avec syntaxe `/bin/bash -n`, ordre topologique `uv` → `uv-python-3.12` → `mistral-vibe`/`aider`, `codex` → `codex-acp`, et absence de `/Users/` et `/home/`) ; vérifier que les deux fichiers passent au vert.

## 3. Documentation

- [x] 3.1 Mettre à jour `README.md` (tableau des profils `toolchain`, `harnesses`, `harnesses-extra`, exemples `install-tools` / Dockerfile incluant `harnesses`, notes `npm 11 --allow-scripts`, `claude` sans `--bare`, `AIDER_ANALYTICS_DISABLE=true`, exclusion `agy` hôte et renvoi `#15`/`#16`) ; vérifier la cohérence des commandes documentées avec `manifest.json` et l'absence de chemin absolu hôte.

## 4. Passe Clean Code & Clean Architecture

- [x] 4.1 Vérifier par audit AST qu'aucune fonction Python applicative modifiée (`scripts/install_tools.py`, `scripts/check_prerequisites.py`) ne dépasse 25 lignes ni une imbrication de 3, et contrôler l'absence de duplication.
- [x] 4.2 Contrôler l'absence de secrets, de chemins absolus personnels (`/Users/...`, `/home/...`) et toute dérive sur `skills-lock.json` (33 skills inchangés) ou les skills externes (`openspec*`, `~/.agents/skills/*`).
- [x] 4.3 Ré-exécuter l'intégralité de la suite de tests (`python3 -m unittest discover -s tests -q` depuis `harness-bundle/`) et vérifier 100 % de réussite.

## 5. Vérification finale locale

- [x] 5.1 Exécuter `./harness.sh prereqs --profile all` (attendu : 28/28 OK sur le poste macOS) et `./harness.sh check` (bundle, garde-fou et 33 skills OK).
- [x] 5.2 Valider `./harness.sh install-tools --profile harnesses --os ubuntu --emit-script | /bin/bash -n` et `./harness.sh install-tools --profile all --os ubuntu --emit-script | /bin/bash -n` ainsi que l'absence de `/Users/` et `/home/` dans les scripts générés.
- [x] 5.3 Laisser les modifications dans le working tree (aucun commit ni push en fin d'`apply`).

## Workflow follow-up

- Après revue de `tasks.md` et exécution d'`apply`, livrer via `openspec archive` (`openspec-archive-delivery`) et clôturer `collonville-tom/llm-engineering#2`.
