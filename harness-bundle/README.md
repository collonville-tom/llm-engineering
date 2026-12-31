# `harness-bundle`

## À quoi ça sert

`harness-bundle/` est l'**artefact versionné de consolidation et de redéploiement** de la configuration personnalisée des harnais d'agents IA (règles, skills custom, scripts de garde-fou et templates assainis).

Il sert deux usages complémentaires avec une seule source de vérité Git :
- **Poste de développement (`--mode symlink`)** : les fichiers restent éditables en direct dans le dépôt et sont projetés par liens symboliques dans `~/.gemini/config/` (incluant `~/.gemini/config/scripts/harness.sh` pour invocation universelle depuis n'importe quel projet).
- **Redéploiement autonome / conteneurs (`--mode copy`)** : une seule commande reproduit la configuration sur une autre machine ou dans les images Docker harnais (cf. `collonville-tom/dockerfile#2`, `#3` et `#8`), sans recopie manuelle ni fuite de secrets (les entrées `symlinkOnly: true` comme `harness.sh` y sont ignorées).

## Pourquoi ici (`llm-engineering/harness-bundle/`)

`collonville-tom/llm-engineering` centralise déjà les ressources d'ingénierie IA réutilisables (`gems/`, `notebook/`, `prompt/`, `skills/`). Regrouper tout le socle installable dans un sous-répertoire autonome `harness-bundle/` permet de :
- éviter d'éparpiller `rules/`, `templates/` et `scripts/` à la racine du dépôt ;
- éviter de créer et maintenir un second dépôt ou un paquet `.deb` séparé ;
- consommer le bundle directement par clone ou archive Git **épinglé sur un tag ou un SHA**.

> **Règle de sécurité (dépôt public)** : ce dépôt est public. Aucun secret, token, cookie, fichier d'authentification (`mcp_config.json`, `hosts.yml`, `~/.notebooklm-mcp-cli`, `hooks.json` local, `config.json`, `.harness-bundle-local.json`) ni chemin absolu hôte ne doit y être ajouté. Utiliser `commit-secret-check` avant tout commit.

## Contenu détaillé

```text
harness-bundle/
├── README.md
├── manifest.json
├── skills-lock.json
├── harness.sh
├── rules/
│   ├── harness-bundle-sync.md
│   ├── openspec-clean-code.md
│   ├── openspec-git-workflow.md
│   ├── response-verbosity.md
│   ├── subagent-delegation.md
│   └── token-optimization-tools.md
├── scripts/
│   ├── bundle_installer.py
│   ├── check_harness_bundle_sync.py
│   ├── check_prerequisites.py
│   ├── harness_cli.py
│   ├── install_tools.py
│   ├── sync_from_local.py
│   └── sync_third_party_skills.py
├── skills/
│   ├── commit-secret-check/
│   ├── openspec-archive-delivery/
│   └── pr-independent-reviewer/
├── templates/
│   ├── hooks.template.json
│   └── mcp_config.template.json
└── tests/
    ├── test_check_harness_bundle_sync.py
    ├── test_check_prerequisites.py
    ├── test_harness_cli.py
    ├── test_install_tools.py
    ├── test_sync_from_local.py
    └── test_sync_third_party_skills.py
```

| Élément | Rôle |
|---|---|
| `manifest.json` | Inventaire déclaratif v1.1 du bundle (`rules`, `skills`, `scripts` avec `symlinkOnly`, `skillsLock`, `openspecBaseSkills`, `templates`, `dependencyProfiles`, `dependencies` avec `dependsOn` et exclusions explicites) — source de vérité unique lue par `harness.sh`. |
| `skills-lock.json` | Lockfile versionné (schéma v2) épinglant les **33 skills tiers** retenus par dépôt, `skillPath`, commit SHA exact et empreinte SHA-256 (incluant `ponytail` et `ponytail-audit`, hors skills de base `openspec` / `openspec-*`). |
| `harness.sh` | Point d'entrée CLI unique (Bash 3.2, bootstrap pur Bash) exposant `install`, `sync`, `check`, `prereqs` et `install-tools` avec défauts 100 % hors ligne et aide `--help` par sous-commande. |
| `rules/harness-bundle-sync.md` | Règle globale imposant de synchroniser `harness-bundle/` via `harness.sh` (`sync`, `check`, `install`). |
| `rules/openspec-clean-code.md` | Règle globale Clean Code & Clean Architecture appliquée aux workflows OpenSpec (`propose`, `update`, `apply`). |
| `rules/openspec-git-workflow.md` | Règle globale de workflow Git/GitHub, sobriété tokens et synchronisation GitHub Projects V2. |
| `rules/response-verbosity.md` | Règle globale définissant l'échelle de verbosité ajustable (`V0`–`V3`) à iso-information, avec défauts par rôle d'agent (`V0` sous-agents, `V1` principal/dev, `V2` `mentor`). |
| `rules/subagent-delegation.md` | Règle globale imposant la délégation par défaut aux sous-agents (`invoke_subagent` / `run_workflow`) avec choix du modèle et isolation d'écriture. |
| `rules/token-optimization-tools.md` | Règle globale (`always_on`) encadrant l'usage de `rtk` (`git`/`rg`/tests + `rtk recall <id>`), `mcporter` (pas de `--schema` massif, TLS via `NODE_EXTRA_CA_CERTS`), `Neuledge Context` (`> 50 sections`, limite `.txt` Django) et `Ponytail` / `ponytail-audit` à la demande. |
| `scripts/bundle_installer.py` | Moteur stdlib de déploiement et de vérification (`symlink`/`copy`, filtrage partagé `symlinkOnly`, sauvegardes datées, `dry-run`). |
| `scripts/harness_cli.py` | Orchestrateur CLI Python (`install` avec `--with-openspec-skills`, `sync`, `check`) assurant les défauts hors ligne et l'agrégation en un unique objet JSON valide (`--json`). |
| `scripts/install_tools.py` | Moteur interne de planification, tri topologique `dependsOn`, génération de script Dockerfile (`--emit-script`) et installation opt-in (`--apply`) des outils déclarés dans `manifest.json`. |
| `scripts/check_harness_bundle_sync.py` | Contrôleur CLI (`--check`) et hook Antigravity (`--hook`, `PreToolUse` + `Stop`) bloquant l'édition hors bundle et orientant vers `harness.sh`. |
| `scripts/check_prerequisites.py` | Moteur générique stdlib lisant `manifest.json` v1.1 (profils, versions, pièges terrain, mode `--runtime`, sorties table / `--json` / `--print-install`). |
| `scripts/sync_from_local.py` | Audit et export sécurisé (local → dépôt) avec contrôle anti-secrets (`commit-secret-check`), anti-chemins personnels et assainissement des templates. |
| `scripts/sync_third_party_skills.py` | Moteur `git` + `python3` stdlib (`--capture`, `--check`, `--install`, `--prune`, `--dry-run`, `--json`) avec checkout commit SHA exact et contrôle SHA-256. |
| `tests/test_harness_cli.py` | Suite `unittest` couvrant `bundle_installer.py`, `harness_cli.py` (incluant `--with-openspec-skills`) et `harness.sh` (symlink invocation, défauts hors ligne, `symlinkOnly`, bootstrap, JSON agrégé). |
| `tests/test_install_tools.py` | Suite `unittest` hors ligne couvrant la caractérisation `commit-secret-check` sur `rtk git commit`, le tri topologique `dependsOn`, `--dry-run`, `--emit-script`, `--apply` et les erreurs `rc=2`. |
| `tests/test_check_harness_bundle_sync.py` | Suite `unittest` couvrant le verrou d'immutabilité `PreToolUse`, le hook `Stop` et les messages de remédiation `harness.sh`. |
| `tests/test_check_prerequisites.py` | Suite `unittest` couvrant le parsing de versions, les profils, les pièges CLI/runtime, `harness.sh prereqs` et `harness.sh install --check-deps`. |
| `tests/test_sync_from_local.py` | Suite `unittest` couvrant `--diff`, `--apply`, blocage anti-secrets/chemins personnels, symlinks externes/manquants, templates assainis et `harness.sh sync`/`check`. |
| `tests/test_sync_third_party_skills.py` | Suite `unittest` hors ligne (dépôts Git temporaires) couvrant `--capture`, `--check`, `--install` par SHA, blocage SHA-256, `--prune` et `harness.sh install --with-skills`. |
| `skills/commit-secret-check/` | Skill et script Python (`check_staged_secrets.py`) bloquant la présence de secrets dans les fichiers stagés. |
| `skills/openspec-archive-delivery/` | Skill de livraison complète pour `openspec archive` (sync, archive, push, scan Jenkins, PR, revue indépendante, merge). |
| `skills/pr-independent-reviewer/` | Directives du sous-agent indépendant de revue de Pull Request. |
| `../skills/mentor` *(référence)* | Skill `mentor` laissé à son emplacement historique dans `llm-engineering/skills/` et référencé par `manifest.json` et `harness.sh`. |
| `templates/hooks.template.json` | Modèles portables des hooks (`commit-secret-guard` et `harness-bundle-sync-guard`) utilisant `${HOME}`. |
| `templates/mcp_config.template.json` | Modèle assaini des serveurs MCP avec placeholders d'environnement (`${JENKINS_MCP_URL}`, `${JENKINS_BASIC_AUTH_BASE64}`, `${HOME}`). |

## Projection des scripts (`manifest.json`)

Seuls **2 scripts** sont projetés dans `~/.gemini/config/scripts/` :
- `check_harness_bundle_sync.py` : hook runtime (`symlink` et `copy`).
- `harness.sh` (`"symlinkOnly": true`) : projeté en symlink sur le poste local afin d'appeler `~/.gemini/config/scripts/harness.sh` depuis n'importe quel dépôt sans chemin personnel, et ignoré sans erreur ni dérive en `--mode copy` dans les conteneurs.

Les moteurs Python internes restent dans `harness-bundle/scripts/` hors projection locale.

## Garde-fou de synchronisation (`harness-bundle-sync-guard`)

Le hook `harness-bundle-sync-guard` (adossé à `scripts/check_harness_bundle_sync.py --hook`) protège la cohérence sur deux événements :
- **`PreToolUse`** (`write_file|edit_file`) : refuse l'édition directe d'un fichier non symlinké sous `~/.gemini/config/{rules,skills,scripts}` (hors les skills de base `openspec` / `openspec-*`) et des skills tiers sous `~/.agents/skills/*`.
- **`Stop`** : détecte en fin de tour toute dérive entre `~/.gemini/config/` et `manifest.json` / `templates/` (y compris hooks ou noms de serveurs MCP ajoutés sans entrée correspondante dans `templates/`).

Pour exempter un hook ou serveur MCP strictement local sur une machine, créer `~/.gemini/config/.harness-bundle-local.json` (hors Git) :
```json
{
  "localHooks": ["mon-hook-local"],
  "localMcpServers": []
}
```

## Séparation du cycle de vie

- **Versionné dans `harness-bundle/`** : règles, skills personnalisés, scripts de garde-fou/CLI et templates assainis.
- **Hors bundle (générés par CLI)** : les skills de base `openspec` / `openspec-*`, régénérés à la demande via `harness.sh install --with-openspec-skills` (ou `--all`, qui exécute `openspec init --scope global` dans un répertoire temporaire isolé).
- **Hors Git (locaux / runtime)** : `hooks.json`, `mcp_config.json`, `config.json`, `.harness-bundle-local.json`, identifiants, sessions et caches.

## Préflight des dépendances (`harness.sh prereqs`)

`./harness.sh prereqs` lit `manifest.json` (schéma v1.1) en **lecture seule** (après un bootstrap Bash pur vérifiant les coreutils POSIX et `python3 >= 3.9`) pour vérifier qu'une machine ou un conteneur (`macos` / `ubuntu:26.04`) dispose des outils et versions attendus avant déploiement.

### Profils disponibles
| Profil | Usage |
|---|---|
| `core` | Prérequis minimaux pour `harness.sh` et les téléchargements vérifiés (`bash`, utilitaires POSIX, `shasum`/`sha256sum`, `curl`/`tar`/`ca-certificates`, `git`, `python3`). |
| `toolchain` | Socle dev V1 validé dans `llm-engineering#2` Lot 1 (`node >= 24`, `npm`/`npx`, `uv`/`uvx`, Python 3.11 et 3.12 via `uv`, `rg`, `ast-grep`). |
| `bundle` | Outils requis par les rules, skills et templates (`openspec`, `gh`, `jq`, `nlm`/`notebooklm-mcp`). |
| `optim` | Outils d'économie de tokens validés dans `llm-engineering#3` (`rtk 1.0.1`, `mcporter 0.20.1`, `neuledge-context 2.0.6` / binaire `context`). |
| `harnesses` | Harnais CLI V1 cœur validés dans `llm-engineering#2` (`copilot 1.0.129`, `opencode 2.6.6`, `claude 2.1.358`, `codex 0.180.0`, `codex-acp 2.18.0`, `mistral-vibe 3.2.10` avec `vibe-acp`/`vibe-app-server`, `aider 0.86.2`). |
| `harnesses-extra` | Harnais CLI V1 optionnels local-first (`goose 1.64.0`, ~185 MB, `optional: true`). |

### Exemples d'utilisation
```bash
./harness.sh prereqs                                            # Profils core,bundle (défaut)
./harness.sh prereqs --profile all                              # Contrôle complet
./harness.sh prereqs --profile all --json                       # Sortie JSON structurée
./harness.sh prereqs --os ubuntu --profile all --print-install
./harness.sh prereqs --profile core,bundle --runtime
./harness.sh install --check-deps --deps-profile core,bundle    # Bloque avant copie/symlink si KO
```

Le mode `--runtime` reste séparé du build-time et vérifie sans lire ni afficher aucun secret : auth `gh` (ou `GH_TOKEN`/`GITHUB_TOKEN`), variables MCP Jenkins (`JENKINS_MCP_URL`, `JENKINS_BASIC_AUTH_BASE64`), présence des skills de base `openspec` / `openspec-*` et accessibilité en écriture de `~/.notebooklm-mcp-cli`.

## Installation des outils & Dockerfile (`harness.sh install-tools`)

`./harness.sh install-tools` consomme `manifest.json`, ordonne les dépendances par tri topologique stable via `dependsOn` (`core` → `toolchain` → `bundle` → `optim` → `harnesses` → `harnesses-extra`), et fonctionne en **lecture seule (`--dry-run`) par défaut**.

> **Prérequis & vigilances terrain** :
> - `node.minVersion` est relevé à `24.0.0` (exigé par `mcporter 0.20.1`). Sur Ubuntu/Linux vierge, `node`, `uv`, `gh`, `rtk`, `opencode` et `goose` utilisent des archives officielles vérifiées par `sha256sum -c` (`dockerfileHint` multi-stage conservé sur `uv`).
> - `uv-python-3.12` (`3.12.16`) complète `uv-python-3.11` pour `mistral-vibe` (`>=3.12`) et `aider-chat` (`>=3.10,<3.13`).
> - **`npm 11` (`allowScripts`)** : `claude` sous Ubuntu passe `--allow-scripts=@anthropic-ai/claude-code` (ne jamais configurer `allow-scripts` globalement).
> - **Abonnement Claude & confidentialité Aider** : ne **pas** passer `--bare` à `claude` lorsque l'objectif est d'utiliser l'abonnement OAuth ; définir `AIDER_ANALYTICS_DISABLE=true` (ou `--analytics-disable`) pour `aider` en conteneur isolé.
> - **Hors `manifest.json`** : `agy` (`1.2.17`, binaire propriétaire hôte), `Toad` (`llm-engineering#15`), ainsi que les outils reportés/rejetés V2 (`dsh`, `cline`, `hermes`, `openclaw`, `tau`, `openhands`, `freebuff`, `free-claude-code` — `llm-engineering#16`).

```bash
./harness.sh install-tools --profile optim                                             # Dry-run (défaut)
./harness.sh install-tools --profile optim --apply                                     # Installe manquants + préflight
./harness.sh install-tools --profile harnesses --os ubuntu --emit-script               # Harnais CLI V1 cœur (sans goose)
./harness.sh install-tools --profile core,toolchain,bundle,optim,harnesses --os ubuntu --emit-script
./harness.sh install-tools --profile all --os ubuntu --emit-script                     # Socle complet + harnesses-extra (goose)
```

Exemple de consommation dans un `Dockerfile` Ubuntu :
```dockerfile
RUN --mount=type=bind,source=harness-bundle,target=/tmp/hb \
    /tmp/hb/harness.sh install-tools --profile core,toolchain,bundle,optim --os ubuntu --emit-script \
    | bash -euo pipefail
```

### Reconstruction complète depuis une machine vierge (macOS ou WSL Ubuntu)
```bash
./harness.sh install-tools --profile core,toolchain,bundle,optim --apply
./harness.sh install --all
```

## Synchronisation inverse (`harness.sh sync`)

`./harness.sh sync` exécute par défaut `--local --diff` (lecture seule, sans toucher `skills-lock.json`). La recapture du lockfile (`--skills`) et l'écriture (`--apply`) sont opt-in explicites :

```bash
./harness.sh sync                               # Audit local lecture seule (--local --diff)
./harness.sh sync --apply                       # Exporte, maj manifest/templates, backup + symlink
./harness.sh sync --diff --json                 # Sortie JSON structurée unique
./harness.sh sync --apply --no-templates        # Ignore hooks.json / mcp_config.json
./harness.sh sync --apply --include my-rule.md
./harness.sh sync --skills --diff               # Simule la recapture de skills-lock.json
./harness.sh sync --skills --apply              # Met à jour skills-lock.json depuis ~/.agents
./harness.sh sync --local --skills --diff --json
```

**Garde-fous intégrés (dépôt public)** :
- Réutilise `skills/commit-secret-check/scripts/check_staged_secrets.py` pour bloquer tout secret ou fichier interdit (ainsi que `hosts.yml`, `hooks.json`, `mcp_config.json`, `config.json`, `.harness-bundle-local.json`, fichiers d'auth/cookies).
- Bloque tout chemin personnel absolu (`/Users/<user>/`, `/home/<user>/`) et tout symlink externe/cassé.
- Assainit automatiquement les nouvelles entrées `hooks.json` et `mcp_config.json` (`${HOME}`, placeholders `${PREFIX_KEY}`) avant de les fusionner dans `templates/`.
- Les exclusions locales (`.harness-bundle-local.json`) acceptent `localHooks`, `localMcpServers`, `localRules`, `localSkills` et `localScripts`.

## Utilisation (`install` & `check`)

### Poste de développement (liens symboliques, hors ligne par défaut)
```bash
./harness.sh install                            # Bundle seul (manifest.json) en symlinks
./harness.sh install --dry-run                  # Simule les actions sans rien modifier
./harness.sh install --replace                  # Sauvegarde un fichier/dossier non-symlink avant remplacement
./harness.sh install --with-skills              # Déploie le bundle + restaure les 33 skills tiers verrouillés
./harness.sh install --with-openspec-skills     # Régénère les 7 skills globaux OpenSpec en répertoire temporaire isolé
./harness.sh install --all                      # Active --check-deps + --with-skills + --with-openspec-skills
./harness.sh check                              # Audit global hors ligne (bundle + garde-fou + skills SHA-256)
./harness.sh check --deps --json                # Audit complet avec préflight en un unique JSON valide
```

### Redéploiement autonome ou conteneur (copie)
```bash
./harness.sh install --mode copy --target /path/to/.gemini/config
./harness.sh check --mode copy --target /path/to/.gemini/config --no-skills
```

> Les 33 skills tiers épinglés dans `skills-lock.json` (schéma v2, `ast-grep/agent-skill`, `mattpocock/skills`, `addyosmani/agent-skills`, `DietrichGebert/ponytail` : `ponytail` + `ponytail-audit` sans `ponytail-review`) sont restaurés uniquement via `git` + `python3` stdlib (zéro dépendance `npx`). Options `--prune-skills` (avec `--with-skills`) et `--openspec-tools` (avec `--with-openspec-skills`, défaut `antigravity-cli,agents`).

## Suivi des évolutions

La feuille de route et les évolutions prévues pour ce bundle (versions CLI `collonville-tom/llm-engineering#2`, plugins/MCP `collonville-tom/llm-engineering#3`, modèles SDD, projection multi-harnais et articulation `#8`) sont suivies dans [`collonville-tom/llm-engineering#1`](https://github.com/collonville-tom/llm-engineering/issues/1) et [`#8`](https://github.com/collonville-tom/llm-engineering/issues/8).
