# Design

## Context

Voir [proposal.md](proposal.md) pour la motivation et le périmètre. Actuellement, `harness-bundle/` repose sur quatre points d'entrée shell (`install.sh` et trois wrappers dans `scripts/`), chacun appelant ou dupliquant la logique de résolution de symlink et de validation. `check_harness_bundle_sync.py`, `sync_from_local.py`, `sync_third_party_skills.py` et `check_prerequisites.py` existent déjà en Python 3.9+ stdlib, tandis que le déploiement (`install.sh`) est encore codé en Bash sans fichier de test unitaire dédié.

Contraintes structurantes :
- Compatibilité stricte Bash 3.2 (macOS `/bin/bash`) et Python 3.9+ stdlib (zéro `npx`).
- Dépôt public : zéro secret, zéro fichier d'authentification, zéro chemin personnel (`/Users/<user>/`, `/home/<user>/`).
- `skills-lock.json` v2 et les skills externes (`openspec`, `openspec-*`, `~/.agents/skills/*`) restent inchangés.
- Le hook `harness-bundle-sync-guard` (`PreToolUse` / `Stop`) lit `manifest.json` et s'appuie sur `check_harness_bundle_sync.py`.

## Goals / Non-Goals

**Goals:**
- Offrir une interface unique `harness.sh` (`install`, `sync`, `check`, `prereqs`) invocable aussi bien depuis le dépôt que depuis `~/.gemini/config/scripts/harness.sh` (symlink).
- Garantir des défauts 100 % hors ligne et sans écriture imprévue (`install` = bundle seul, `sync` = `--local --diff`, `check` = bundle + skills SHA-256).
- Préserver le bootstrap Bash pur avant toute invocation Python pour `prereqs` et `install --check-deps`.
- Produire un unique objet JSON valide pour toute commande multi-cibles appelée avec `--json`.
- Réduire `manifest.json["scripts"]` à 2 entrées avec le drapeau déclaratif `symlinkOnly: true` sur `harness.sh`.

**Non-Goals:**
- Remplacer ou réécrire la logique métier des 4 moteurs existants (`check_prerequisites.py`, `sync_from_local.py`, `sync_third_party_skills.py`, `check_harness_bundle_sync.py`).
- Ajouter la projection multi-harnais (`~/.claude/`, `~/.config/opencode/`) ou l'instanciation de templates par variables d'environnement.
- Conserver un alias `install.sh` (décision actée : suppression directe).

## Decisions

### 1. Architecture en 3 couches (façade Bash + orchestrateur CLI + moteurs)

```text
+-----------------------------------------------------------------------+
|  harness.sh (Bash 3.2)                                                |
|  - resolve_bundle_dir() (compatible symlink hors depot)               |
|  - bootstrap_check() pur Bash (coreutils + python3 >= 3.9, --json)    |
|  - routage: install | sync | check | prereqs | --help                 |
+-----------------------------------------------------------------------+
       |                    |                    |                |
       | install/sync/check |                    | prereqs        |
       v                    v                    v                |
+----------------------------------+   +------------------------+ |
| scripts/harness_cli.py           |   | scripts/               | |
| - argparse par sous-commande     |   | check_prerequisites.py | |
| - orchestration hors ligne       |   +------------------------+ |
| - agregation --json unique       |                              |
+----------------------------------+                              |
       |                |                 |                       |
       v                v                 v                       v
+---------------+ +---------------+ +------------------+ +------------------+
| scripts/      | | scripts/      | | scripts/         | | scripts/         |
| bundle_       | | sync_from_    | | sync_third_party | | check_harness_   |
| installer.py  | | local.py      | | _skills.py       | | bundle_sync.py   |
+---------------+ +---------------+ +------------------+ +------------------+
```

- **Pourquoi `harness.sh` + `scripts/harness_cli.py` plutôt que tout en Bash 3.2 ?** En Bash 3.2, l'agrégation JSON fiable (`check --json`, `sync --json`), le filtrage `symlinkOnly` sur `manifest.json` et le découpage en fonctions courtes et testables sont fragiles. Garder `harness.sh` très mince (résolution symlink + bootstrap Bash pur + `exec python3`) préserve le contrat sans Python pour `prereqs`, tout en déportant l'orchestration et le déploiement dans Python stdlib.
- **Alternative écartée** : tout coder en Bash 3.2 avec appels `python3 -c` dispersés — source de duplication et d'erreurs d'échappement JSON.

### 2. Nouveau module `scripts/bundle_installer.py`

Remplace la logique de déploiement actuellement dans `install.sh` (chargement `manifest.json`, filtrage `symlinkOnly` en mode `copy`, résolution des sources, `symlink`, `copy`, sauvegarde `<target>/.backup-<timestamp>/`, `dry-run`, `check`).
- Les entrées de `manifest.json["scripts"]` acceptent `"symlinkOnly": true` (optionnel, défaut `false`).
- En `--mode copy`, `install` et `check` ignorent silencieusement (ou en statut `SKIPPED` en sortie texte/JSON) les entrées `symlinkOnly: true` afin de ne jamais casser les conteneurs ni générer de faux positif `DRIFT`.
- Le garde-fou `check_harness_bundle_sync.py` continue de vérifier `~/.gemini/config/` en mode `symlink` : les 2 entrées déclarées (`check_harness_bundle_sync.py` et `harness.sh`) doivent être présentes.

### 3. Contrat CLI, codes de retour et agrégation `--json`

| Sous-commande | Défaut (hors ligne, sûr) | Options principales | Codes retour |
|---|---|---|---|
| `harness.sh install` | Bundle seul (`--mode symlink`) | `--mode symlink\|copy`, `--target`, `--replace`, `--dry-run`, `--check-deps`, `--deps-profile`, `--deps-manifest`, `--with-skills`, `--all`, `--skills-target`, `--skills-lockfile`, `--prune-skills`, `--json` | `0` OK, `1` refus/dérive/KO, `2` usage/manifeste invalide |
| `harness.sh sync` | `--local --diff` | `--diff\|--apply`, `--local`, `--skills`, `--source`, `--no-templates`, `--include`, `--global-lock`, `--merge-lock`, `--merge-skills-dir`, `--skills-target`, `--skills-lockfile`, `--json` | `0` clean/appliqué sans blocage, `1` dérive/blocage, `2` usage |
| `harness.sh check` | Bundle + garde-fou (si `symlink`) + skills SHA-256 | `--mode symlink\|copy`, `--target`, `--no-skills`, `--skills-target`, `--skills-lockfile`, `--deps`, `--deps-profile`, `--deps-manifest`, `--runtime`, `--strict-warnings`, `--json` | `0` conforme, `1` dérive/KO, `2` usage |
| `harness.sh prereqs` | `core,bundle` (bootstrap Bash pur) | `--profile`, `--runtime`, `--json`, `--print-install`, `--os auto\|macos\|ubuntu`, `--manifest`, `--strict-warnings` | `0` OK, `1` bootstrap/dépendance KO, `2` usage |

Règles d'orchestration :
- `harness.sh install --check-deps` (ou `--all`) déclenche le `bootstrap_check` Bash pur avant `harness_cli.py`, puis exécute le préflight avant toute écriture dans `--target` (fail-fast).
- `harness.sh sync` sans `--local` ni `--skills` active uniquement `--local`. Si `--skills` est passé avec `--diff` (défaut), `sync_third_party_skills.py --capture --dry-run` est utilisé ; il n'écrit `skills-lock.json` qu'avec `--apply`.
- `harness.sh check` n'appelle `check_harness_bundle_sync.collect_drift()` (en ciblant `--target`) que si `--mode symlink` ; en `--mode copy`, il compare le contenu des fichiers non `symlinkOnly`.
- **Agrégation JSON unique** (les moteurs Python sont importés et appelés via leurs fonctions ou sous-processus capturés en JSON, jamais par simple concaténation stdout) :
  - `check --json` : `{"ok": bool, "mode": "symlink|copy", "bundle": {...}, "guard": {...}?, "skills": {...}?, "deps": {...}?}`.
  - `sync --json` : `{"ok": bool, "mode": "diff|apply", "local": {...}?, "skills": {...}?}`.
  - `install --json` : `{"ok": bool, "mode": "symlink|copy", "dryRun": bool, "deps": {...}?, "bundle": {...}, "skills": {...}?}`.
- Pour `check_prerequisites.py` et `sync_from_local.py` / `sync_third_party_skills.py`, `harness_cli.py` appelle leurs API/fonctions `main` en capturant la sortie JSON ou des sous-fonctions dédiées sans modifier leur comportement unitaire existant. *(Si un petit helper d'API JSON est requis pour éviter tout parsing fragile de stdout, il sera extrait proprement dans les tests/moteurs sans dépasser 25 lignes.)*

### 4. Bootstrap Bash pur et résolution de symlink

- `harness.sh` réutilise `resolve_bundle_dir()` (boucle `readlink` compatible macOS Bash 3.2) et `bootstrap_check()` (vérifie `readlink diff ln cp mv mkdir date git` puis `python3 >= 3.9`).
- `bootstrap_check()` est exécuté systématiquement pour `prereqs`, et également pour `install` dès que `--check-deps` ou `--all` est présent dans les arguments (avant de lancer `harness_cli.py`).
- Pour `install` (sans `--check-deps`), `sync` et `check`, `harness.sh` vérifie la présence de `python3 >= 3.9` avant `exec python3 "${bundle_dir}/scripts/harness_cli.py" --bundle-dir "${bundle_dir}" "$@"`.

### Clean Code & Clean Architecture

- **Frontières de couches strictes** :
  - *Façade shell (`harness.sh`)* : uniquement résolution de chemin, bootstrap POSIX et routage `exec` (zéro logique métier).
  - *Couche CLI / orchestration (`scripts/harness_cli.py`)* : parsing `argparse`, dispatch vers les moteurs, fusion JSON et calcul du code de retour global.
  - *Couche domaine / I/O locale (`scripts/bundle_installer.py` + moteurs existants)* : lecture `manifest.json`, opérations système isolées (`symlink`, `copy`, `backup`, `check`).
- **Granularité** : chaque fonction applicative Python reste strictement **<= 25 lignes** (vérifiée par script AST) avec une imbrication **<= 3**, mono-responsabilité et zéro duplication significative (les constantes ou résolutions partagées entre `bundle_installer.py` et `harness_cli.py` restent factorisées).
- **Filet de sécurité** : avant de supprimer `install.sh` et les 3 wrappers, une première étape pose des **tests de caractérisation** verts couvrant les comportements observables actuels du déploiement (`symlink`, `copy`, `--replace`/backup, `--dry-run`, `--check`, `--check-deps`).

### Impacts sur les fichiers, garde-fous et portabilité

- **`manifest.json`** : `schemaVersion` conservé en `"1.1"` ; section `scripts` réduite à :
  - `{"name": "check_harness_bundle_sync.py", "source": "scripts/check_harness_bundle_sync.py"}`
  - `{"name": "harness.sh", "source": "harness.sh", "symlinkOnly": true}`
  - Description du profil `core` mise à jour (`harness.sh` au lieu de `install.sh`).
- **`skills-lock.json`** : inchangé (schéma v2, 31 entrées).
- **`README.md`** : arborescence, tableaux et exemples migrés vers `./harness.sh {install,sync,check,prereqs}`.
- **`rules/harness-bundle-sync.md`** : références migrées vers `harness.sh` (avec mention de l'invocation portable `~/.gemini/config/scripts/harness.sh`).
- **`rules/subagent-delegation.md`** *(absorption demandée dans `#8`)* : règle globale de délégation par sous-agents déclarée dans `manifest.json["rules"]`, documentée dans `README.md` et projetée dans `~/.gemini/config/rules/`.
- **`scripts/check_harness_bundle_sync.py`** : messages `deny_response`, `handle_stop` et `run_check` mis à jour vers `harness.sh sync --diff/--apply` et `harness.sh check`.
- **`openspec/config.yaml`** : étape 4 de `lifecycle.actions.verify-bundle-quality` mise à jour vers `./harness.sh check` et `./harness.sh sync --diff` (sans modifier les skills externes).
- **Portabilité macOS / Ubuntu 26.04** : aucune fonctionnalité Bash 4+ (`mapfile`, tableaux associatifs, `${var,,}`) ; `readlink` sans `-f` (boucle portable) ; `shasum`/`sha256sum` inchangés ; `python3` stdlib 3.9+ uniquement.
- **Tests `unittest` hors ligne** :
  - Nouveau `tests/test_harness_cli.py` (routage, symlink invocation, défauts hors ligne, `symlinkOnly`, agrégation JSON, codes de retour, bootstrap).
  - Mise à jour de `tests/test_check_prerequisites.py`, `tests/test_sync_from_local.py`, `tests/test_sync_third_party_skills.py` pour appeler `harness.sh` au lieu des scripts supprimés.
  - Enrichissement de `tests/test_check_harness_bundle_sync.py` (nouveaux messages de remédiation et détection des anciens symlinks retirés).

## Risks / Trade-offs

- **[Risk] Faux positifs du hook `Stop` après suppression des 6 anciens symlinks dans `manifest.json`** → **Mitigation** : lors de la bascule locale, exécuter `harness.sh install --mode symlink` puis supprimer explicitement les 6 anciens symlinks obsolètes (`check_prerequisites.{sh,py}`, `sync_from_local.{sh,py}`, `sync_third_party_skills.{sh,py}`) dans `~/.gemini/config/scripts/` et vérifier aussitôt `harness.sh check` à `0` dérive.
- **[Risk] Régression subtile lors de la réécriture du déploiement d'`install.sh` en Python** → **Mitigation** : écrire des tests de caractérisation verts avant suppression d'`install.sh` couvrant `symlink`, `copy`, `--replace`/backup, `--dry-run`, `--check` et `--check-deps` fail-fast.
- **[Risk] Sortie `--json` corrompue en mode multi-cibles** → **Mitigation** : capturer et parser individuellement la réponse structurée de chaque moteur (via appel Python direct ou subprocess `capture_output=True` sur JSON), puis émettre un unique `json.dumps(...)` final ; couvrir chaque combinaison par `json.loads()` dans `test_harness_cli.py`.
- **[Risk] Récursion de `harness.sh` appelé depuis le symlink local pendant `sync` ou `install`** → **Mitigation** : `resolve_bundle_dir()` suit systématiquement toute chaîne de symlinks avec `cd -P` avant de référencer `manifest.json` et `scripts/`.
- **[Risk] `harness.sh check --mode copy` avec `symlinkOnly: true`** → **Mitigation** : les deux phases (`install` et `check`) partagent exactement la même fonction de filtrage des entrées `manifest.json` selon le mode.

## Migration Plan

1. Poser les tests de caractérisation sur l'existant (`install.sh` et wrappers).
2. Implémenter `scripts/bundle_installer.py`, `scripts/harness_cli.py` et `harness.sh`.
3. Supprimer `install.sh` et les 3 wrappers `.sh`, puis mettre à jour `manifest.json`, `README.md`, `rules/harness-bundle-sync.md`, `scripts/check_harness_bundle_sync.py` et `openspec/config.yaml`.
4. Adapter la suite `unittest` et ajouter `tests/test_harness_cli.py`.
5. Basculer le poste local : `./harness.sh install --mode symlink`, retirer les 6 symlinks obsolètes dans `~/.gemini/config/scripts/`, puis valider `./harness.sh check` et `./harness.sh sync --diff`.
6. **Rollback** : tant que le changement n'est pas archivé/fusionné, `git checkout` sur le commit précédent de `develop` restaure `install.sh`, les 3 wrappers et `manifest.json` à l'identique ; relancer ensuite l'ancien `./install.sh --mode symlink` resynchronise `~/.gemini/config/scripts/`.
