# Tasks

## 1. Tests de caractérisation préalables

- [ ] 1.1 Vérifier que la suite existante est verte (`python3 -m unittest discover -s harness-bundle/tests -q`) avant toute modification et relever le nombre de tests de base.
- [ ] 1.2 Ajouter un test de caractérisation hors ligne confirmant que `skills/commit-secret-check/scripts/check_staged_secrets.py` intercepte `rtk git commit` de la même façon que `git commit`, et vérifier qu'il passe.

## 2. Manifeste, règle globale et skills verrouillés

- [ ] 2.1 Mettre à jour `harness-bundle/manifest.json` : ajouter `curl` (`core`), `dependsOn`, `openspecBaseSkills`, `dependencyProfiles["optim"]`, relever `node.minVersion` à `24.0.0`, remplacer les hints Ubuntu de `node`/`uv`/`gh` par des archives officielles vérifiées SHA-256 (`dockerfileHint` conservé pour `uv`), ajouter `rtk` (`1.0.1`), `mcporter` (`0.20.1`) et `neuledge-context` (`2.0.6`, binaire `context`, note sur la limite `.txt` Django), déclarer `rules/token-optimization-tools.md` dans `rules`, laisser `scripts` inchangé (`check_harness_bundle_sync.py`, `harness.sh`), et vérifier JSON + contrat dans `tests/test_check_prerequisites.py`.
- [ ] 2.2 Créer `harness-bundle/rules/token-optimization-tools.md` (`trigger: always_on`) couvrant `rtk` (`git`/`rg`/tests + `rtk recall <id>` sur échec, compatibilité `commit-secret-check`), `mcporter` (proscrire `list <serveur> --schema` sur gros serveurs, CA TLS via `NODE_EXTRA_CA_CERTS` pour Jenkins), `Neuledge Context` (vérification `> 50 sections`, limite `.txt` Django) et `Ponytail` / `ponytail-audit` à la demande ; vérifier l'absence de secrets et de chemins personnels.
- [ ] 2.3 Ajouter `ponytail` (`skills/ponytail/SKILL.md`) et `ponytail-audit` (`skills/ponytail-audit/SKILL.md`) depuis `DietrichGebert/ponytail` au commit `c01848810e995f356b91dfcf5d1d24fa8c5dda67` dans `harness-bundle/skills-lock.json` avec leurs `computedHash` SHA-256 (total 33 skills, sans `ponytail-review`), et mettre à jour `tests/test_sync_third_party_skills.py`.
- [ ] 2.4 Mettre à jour `harness-bundle/README.md` (arborescence, table des règles, profil `optim`, `harness.sh install-tools` en local et exemple `RUN` Dockerfile, reconstruction machine vierge en 2 commandes avec `--with-openspec-skills` / `--all`, relèvement Node 24+, 33 skills verrouillés) et vérifier l'absence de références obsolètes ou chemins personnels.

## 3. Moteur `install_tools.py`, bootstrap OpenSpec et sous-commande `harness.sh install-tools`

- [ ] 3.1 Créer `harness-bundle/scripts/install_tools.py` (non projeté dans `~/.gemini/config/scripts/`) séparant logique pure (`classify_install_cmd`, `topological_order`, `plan_actions`, `render_shell_script`, `format_text`, `format_json`) et I/O (`subprocess.run` sur `--apply`, appel à `check_prerequisites.build_report`) ; vérifier le comportement par défaut `--dry-run`, tri topologique `dependsOn` (+ erreur cycle `rc=2`), `--emit-script --os ubuntu|macos` (préambule `apt-get update` conditionnel), `--apply` (+ `--force`), `--profile`, `--json` et codes retour `0`/`1`/`2`.
- [ ] 3.2 Partager `openspecBaseSkills` dans `scripts/check_prerequisites.py` (et mettre à jour sa remédiation) et `scripts/check_harness_bundle_sync.py`, ajouter `--with-openspec-skills` / `--openspec-tools` (inclus dans `--all`, exécution isolée en `TemporaryDirectory` avec `OPENSPEC_TELEMETRY=0`) dans `scripts/harness_cli.py`, et brancher la 5e sous-commande `install-tools` dans `harness-bundle/harness.sh` (bootstrap Bash 3.2 pur et `--help`).
- [ ] 3.3 Ajouter `harness-bundle/tests/test_install_tools.py` (100 % hors ligne avec mocks `subprocess` couvrant classification, tri topologique + cycle `rc=2`, `--dry-run`, `--emit-script` macOS/ubuntu + `apt-get update` conditionnel + skip des hints + `bash -n`, `--apply` avec saut des `OK` et `--force`, `--json` unique, profil inconnu `rc=2`), et compléter `tests/test_harness_cli.py` (`install-tools --help`, symlink externe, `--with-openspec-skills` / `--all` avec faux binaire `openspec` et zéro pollution CWD) et `tests/test_check_prerequisites.py`. Vérifier que tous les tests passent.

## 4. Déploiement local sur le poste macOS

- [ ] 4.1 Exécuter `./harness-bundle/harness.sh install-tools --profile optim --apply` pour installer `mcporter@0.20.1` et `@neuledge/context@2.0.6` (`rtk 1.0.1` déjà présent → sauté), puis vérifier `rtk --version`, `mcporter --version` et `context --version`.
- [ ] 4.2 Exécuter `./harness-bundle/harness.sh install --mode symlink --with-skills --with-openspec-skills` pour projeter `rules/token-optimization-tools.md`, restaurer `ponytail` + `ponytail-audit` sous `~/.agents/skills/` (33 skills SHA-256 valides) et valider la régénération OpenSpec globale sans créer de dossier `openspec/` à la racine du dépôt.
- [ ] 4.3 Tester la génération Dockerfile (`--profile optim` et `--profile all`, `--os ubuntu --emit-script`) et vérifier que les scripts débutent par `#!/usr/bin/env bash` / `set -euo pipefail`, respectent l'ordre `core` → `toolchain` → `bundle` → `optim` → `harnesses`, passent `/bin/bash -n` et ne contiennent aucun chemin personnel.

## 5. Passe Clean Code & Clean Architecture

- [ ] 5.1 Auditer par AST que chaque fonction Python applicative créée ou modifiée (`install_tools.py`, `harness_cli.py`, `check_prerequisites.py`, `check_harness_bundle_sync.py`) fait ≤ 25 lignes avec imbrication ≤ 3, zéro duplication (`openspecBaseSkills` partagé) et séparation nette logique pure / I/O ; refactorer si nécessaire.
- [ ] 5.2 Contrôler l'absence de secrets et de chemins absolus personnels (`/Users/...`, `/home/...`) via `/usr/bin/python3 harness-bundle/skills/commit-secret-check/scripts/check_staged_secrets.py` et `rg '/Users/|/home/'` sur le périmètre modifié.
- [ ] 5.3 Ré-exécuter l'intégralité de la suite de tests (`python3 -m unittest discover -s harness-bundle/tests -q`) et confirmer 100 % au vert.

## 6. Vérification finale

- [ ] 6.1 Exécuter `./harness-bundle/harness.sh check --deps --deps-profile core,bundle,toolchain,optim` et `./harness-bundle/harness.sh sync --diff`, et confirmer 0 dérive et `ok=True`.
- [ ] 6.2 Tester `rtk git status` dans le dépôt et vérifier qu'aucun dossier `openspec/` parasite ni commit d'implémentation ou push n'a été créé (modifications laissées dans le working tree pour `openspec archive`).
