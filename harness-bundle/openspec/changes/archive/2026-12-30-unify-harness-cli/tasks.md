# Tasks

## 1. Tests de caractérisation (filet de sécurité)

- [x] 1.1 Ajouter dans `tests/test_harness_cli.py` des tests de caractérisation vérifiant le comportement actuel de `install.sh` (`--mode symlink`, `--mode copy`, `--replace` avec backup `.backup-<timestamp>`, `--dry-run`, `--check` et refus sans `--replace`) et vérifier que `python3 -m unittest tests/test_harness_cli.py -q` passe au vert sur l'existant.
- [x] 1.2 Vérifier par `python3 -m unittest discover -s tests -q` que la ligne de base existante (préflight, sync inverse, skills tiers, garde-fou et caractérisation) est 100 % au vert avant toute suppression ou refonte.

## 2. Moteur de déploiement & orchestrateur CLI Python

- [x] 2.1 Créer `scripts/bundle_installer.py` (Python 3.9+ stdlib, fonctions <= 25 lignes) implémentant le chargement de `manifest.json`, le filtrage partagé `symlinkOnly: true` selon le mode (`symlink` vs `copy`), la résolution de source, l'installation `symlink`/`copy`, la sauvegarde `<target>/.backup-<timestamp>/`, `dry-run` et `check`, puis vérifier par tests unitaires dédiés dans `tests/test_harness_cli.py`.
- [x] 2.2 Créer `scripts/harness_cli.py` (Python 3.9+ stdlib, fonctions <= 25 lignes) implémentant `argparse` et l'orchestration des sous-commandes `install` (défaut bundle seul hors ligne, opt-in `--with-skills`, `--check-deps`, `--all`, `--prune-skills`), `sync` (défaut `--local --diff`, opt-in `--skills`, `--apply`, combinaison explicite `--local --skills`), `check` (défaut hors ligne bundle + garde-fou en `symlink` + skills SHA-256, opt-in `--no-skills`, `--deps`) et l'agrégation en un unique objet JSON valide pour `--json`.
- [x] 2.3 Vérifier dans `tests/test_harness_cli.py` les contrats de codes de retour (`0`/`1`/`2`), les défauts 100 % hors ligne (aucun accès réseau ni lecture de `~/.agents/.skill-lock.json` par défaut), le comportement `symlinkOnly: true` en `symlink` vs `copy` et la validité JSON (`json.loads`) sur les sorties multi-cibles `install --json`, `sync --json` et `check --json`.

## 3. Point d'entrée unifié `harness.sh` (Bash 3.2)

- [x] 3.1 Créer `harness-bundle/harness.sh` exécutable et compatible Bash 3.2 avec `resolve_bundle_dir()` (suivi portable de chaîne de symlinks via `cd -P`), `bootstrap_check()` en Bash pur (coreutils + `python3 >= 3.9`, sortie texte et `--json` avec `"stage":"bootstrap"`), aide `--help`/`-h` globale et par sous-commande, et routage vers `scripts/harness_cli.py` (`install`, `sync`, `check`) et `scripts/check_prerequisites.py` (`prereqs`) ; exécuter `bootstrap_check()` également pour `install --check-deps` / `--all`.
- [x] 3.2 Vérifier par tests d'intégration hors ligne dans `tests/test_harness_cli.py` l'exécution de `harness.sh` via symlink hors dépôt, le code `2` sur sous-commande absente ou inconnue, l'aide `--help` par sous-commande, le blocage `bootstrap` sans `python3` (texte et JSON) et l'absence de syntaxe Bash 4+ (`bash -n harness.sh` et `/bin/bash`).

## 4. Suppression des anciens scripts & synchronisation des métadonnées, docs et garde-fous

- [x] 4.1 Supprimer directement `install.sh`, `scripts/check_prerequisites.sh`, `scripts/sync_from_local.sh` et `scripts/sync_third_party_skills.sh`, puis vérifier leur absence dans le dépôt.
- [x] 4.2 Mettre à jour `manifest.json` (`scripts` réduit à `check_harness_bundle_sync.py` et `harness.sh` avec `"symlinkOnly": true`, description du profil `core` alignée sur `harness.sh`), `scripts/check_harness_bundle_sync.py` (messages de remédiation vers `harness.sh`), `rules/harness-bundle-sync.md`, `README.md` et l'étape 4 de `lifecycle.actions.verify-bundle-quality` dans `openspec/config.yaml`, puis vérifier qu'aucune référence opérationnelle aux 4 scripts supprimés ne subsiste.
- [x] 4.3 Adapter `tests/test_check_prerequisites.py`, `tests/test_sync_from_local.py`, `tests/test_sync_third_party_skills.py` et `tests/test_check_harness_bundle_sync.py` pour tester via `harness.sh` (et remplacer les tests de caractérisation de l'ancien `install.sh` par des tests couvrant `harness.sh install`), tout en vérifiant que `skills-lock.json` v2 et les verrous d'immutabilité sur `openspec*` et `~/.agents/skills/*` restent inchangés.
- [x] 4.4 Basculer le poste local avec `./harness.sh install --mode symlink`, supprimer les 6 symlinks obsolètes dans `~/.gemini/config/scripts/` (`check_prerequisites.{sh,py}`, `sync_from_local.{sh,py}`, `sync_third_party_skills.{sh,py}`) et vérifier que `ls -l ~/.gemini/config/scripts/` n'expose plus que `check_harness_bundle_sync.py` et `harness.sh`.
- [x] 4.5 Créer et projeter la règle globale `rules/subagent-delegation.md` (absorbée dans ce change sur demande explicite), la déclarer dans `manifest.json` et `README.md`, et vérifier sa synchronisation locale via `./harness.sh check` (0 dérive).

## 5. Passe Clean Code & Clean Architecture

- [x] 5.1 Exécuter un contrôle AST Python sur `scripts/bundle_installer.py`, `scripts/harness_cli.py` et tout fichier Python modifié afin de confirmer que chaque fonction applicative fait <= 25 lignes et présente une imbrication <= 3 ; refactorer si nécessaire sans changement fonctionnel.
- [x] 5.2 Inspecter le diff complet pour vérifier la séparation stricte des couches (façade shell mince / orchestrateur CLI / logique et I/O), l'absence de duplication significative (ex. filtrage `symlinkOnly` partagé entre `install` et `check`) et la lisibilité des tests, puis ré-exécuter `python3 -m unittest discover -s tests -q` à 100 % au vert.

## 6. Vérification finale & hygiène dépôt public

- [x] 6.1 Vérifier la synchronisation et l'audit hors ligne sur le poste local via `./harness.sh check` et `./harness.sh sync --diff` (code retour `0`, 0 dérive, 0 faux positif `Stop` hook) ainsi que `~/.gemini/config/scripts/harness.sh check --no-skills --json` (JSON unique valide).
- [x] 6.2 Exécuter `/usr/bin/python3 ~/.gemini/config/skills/commit-secret-check/scripts/check_staged_secrets.py` (et contrôle regex d'absence de chemin absolu personnel `/Users/<user>/`, `/home/<user>/` sur les fichiers du change) et confirmer 0 alerte.
- [x] 6.3 Valider le change OpenSpec avec `openspec validate "unify-harness-cli" --strict` et confirmer qu'aucun commit ni push n'a été effectué en fin d'apply.

## Workflow follow-up

- Après revue et validation de l'implémentation, lancer `openspec archive` (exécuté via `openspec-archive-delivery` : commit, sync implicite des specs, archivage, push, scan Jenkins, PR GitHub, revue indépendante, merge `--merge` et clôture de `#8`).
