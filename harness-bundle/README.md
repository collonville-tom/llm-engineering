# `harness-bundle`

## À quoi ça sert

`harness-bundle/` est l'**artefact versionné de consolidation et de redéploiement** de la configuration personnalisée des harnais d'agents IA (règles, skills custom, scripts de garde-fou et templates assainis).

Il sert deux usages complémentaires avec une seule source de vérité Git :
- **Poste de développement (`--mode symlink`)** : les fichiers restent éditables en direct dans le dépôt et sont projetés par liens symboliques dans `~/.gemini/config/`.
- **Redéploiement autonome / conteneurs (`--mode copy`)** : une seule commande reproduit la configuration sur une autre machine ou dans les images Docker harnais (cf. `collonville-tom/dockerfile#2`, `#3` et `#8`), sans recopie manuelle ni fuite de secrets.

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
├── install.sh
├── rules/
│   ├── harness-bundle-sync.md
│   ├── openspec-clean-code.md
│   └── openspec-git-workflow.md
├── scripts/
│   ├── check_harness_bundle_sync.py
│   ├── check_prerequisites.py
│   ├── check_prerequisites.sh
│   ├── sync_from_local.py
│   ├── sync_from_local.sh
│   ├── sync_third_party_skills.py
│   └── sync_third_party_skills.sh
├── skills/
│   ├── commit-secret-check/
│   ├── openspec-archive-delivery/
│   └── pr-independent-reviewer/
├── templates/
│   ├── hooks.template.json
│   └── mcp_config.template.json
└── tests/
    ├── test_check_prerequisites.py
    ├── test_sync_from_local.py
    └── test_sync_third_party_skills.py
```

| Élément | Rôle |
|---|---|
| `manifest.json` | Inventaire déclaratif v1.1 du bundle (`rules`, `skills`, `scripts`, `skillsLock`, `templates`, `dependencyProfiles`, `dependencies` et exclusions explicites) — source de vérité unique lue par `install.sh`. |
| `skills-lock.json` | Lockfile versionné (schéma v2) épinglant les skills tiers retenus par dépôt, `skillPath`, commit SHA exact et empreinte SHA-256 (zéro métadonnée machine, hors les skills de base `openspec` / `openspec-*`). |
| `install.sh` | Installateur idempotent piloté par `manifest.json` (`--mode symlink\|copy`, `--target`, `--check`, `--dry-run`, `--replace`, `--check-deps`, `--with-third-party-skills`, `--skills-target`). |
| `rules/harness-bundle-sync.md` | Règle globale imposant de synchroniser `harness-bundle/` via `sync_from_local.sh`, `sync_third_party_skills.sh` et `install.sh`. |
| `rules/openspec-clean-code.md` | Règle globale Clean Code & Clean Architecture appliquée aux workflows OpenSpec (`propose`, `update`, `apply`). |
| `rules/openspec-git-workflow.md` | Règle globale de workflow Git/GitHub, sobriété tokens et synchronisation GitHub Projects V2. |
| `scripts/check_harness_bundle_sync.py` | Contrôleur CLI (`--check`) et hook Antigravity (`--hook`, `PreToolUse` + `Stop`) bloquant l'édition hors bundle et orientant vers `sync_from_local.sh`. |
| `scripts/check_prerequisites.sh` | Point d'entrée Bash pur du préflight (bootstrap POSIX/`python3>=3.9`) déléguant à `check_prerequisites.py`. |
| `scripts/check_prerequisites.py` | Moteur générique stdlib lisant `manifest.json` v1.1 (profils, versions, pièges terrain, mode `--runtime`, sorties table / `--json` / `--print-install`). |
| `scripts/sync_from_local.sh` | Wrapper Bash pur de synchronisation inverse (`--diff` / `--apply`) résolvant son symlink avant délégation à `sync_from_local.py`. |
| `scripts/sync_from_local.py` | Audit et export sécurisé (local → dépôt) avec contrôle anti-secrets (`commit-secret-check`), anti-chemins personnels et assainissement des templates. |
| `scripts/sync_third_party_skills.sh` | Wrapper Bash pur pour verrouiller, vérifier et restaurer les skills tiers épinglés dans `skills-lock.json`. |
| `scripts/sync_third_party_skills.py` | Moteur `git` + `python3` stdlib (`--capture`, `--check`, `--install`, `--prune`, `--dry-run`, `--json`) avec checkout commit SHA exact et contrôle SHA-256. |
| `tests/test_check_prerequisites.py` | Suite `unittest` couvrant le parsing de versions, les profils, les pièges CLI/runtime, le wrapper Bash et `install.sh --check-deps`. |
| `tests/test_sync_from_local.py` | Suite `unittest` couvrant `--diff`, `--apply`, blocage anti-secrets/chemins personnels, symlinks externes/manquants, templates assainis et `install.sh` dynamique. |
| `tests/test_sync_third_party_skills.py` | Suite `unittest` hors ligne (dépôts Git temporaires) couvrant `--capture`, `--check`, `--install` par SHA, blocage SHA-256, `--prune` et `install.sh --with-third-party-skills`. |
| `skills/commit-secret-check/` | Skill et script Python (`check_staged_secrets.py`) bloquant la présence de secrets dans les fichiers stagés. |
| `skills/openspec-archive-delivery/` | Skill de livraison complète pour `openspec archive` (sync, archive, push, scan Jenkins, PR, revue indépendante, merge). |
| `skills/pr-independent-reviewer/` | Directives du sous-agent indépendant de revue de Pull Request. |
| `../skills/mentor` *(référence)* | Skill `mentor` laissé à son emplacement historique dans `llm-engineering/skills/` et référencé par `manifest.json` et `install.sh`. |
| `templates/hooks.template.json` | Modèles portables des hooks (`commit-secret-guard` et `harness-bundle-sync-guard`) utilisant `${HOME}`. |
| `templates/mcp_config.template.json` | Modèle assaini des serveurs MCP avec placeholders d'environnement (`${JENKINS_MCP_URL}`, `${JENKINS_BASIC_AUTH_BASE64}`, `${HOME}`). |

## Garde-fou de synchronisation (`harness-bundle-sync-guard`)

Le hook `harness-bundle-sync-guard` (adossé à `scripts/check_harness_bundle_sync.py --hook`) protège la cohérence sur deux événements :
- **`PreToolUse`** (`write_file|edit_file`) : refuse l'édition directe d'un fichier non symlinké sous `~/.gemini/config/{rules,skills,scripts}` (hors les skills de base `openspec` / `openspec-*`).
- **`Stop`** : détecte en fin de tour toute dérive entre `~/.gemini/config/` et `manifest.json` / `templates/` (y compris hooks ou noms de serveurs MCP ajoutés sans entrée correspondante dans `templates/`).

Pour exempter un hook ou serveur MCP strictement local sur une machine, créer `~/.gemini/config/.harness-bundle-local.json` (hors Git) :
```json
{
  "localHooks": ["mon-hook-local"],
  "localMcpServers": []
}
```

## Séparation du cycle de vie

- **Versionné dans `harness-bundle/`** : règles, skills personnalisés, scripts de garde-fou et templates assainis.
- **Hors bundle (générés par CLI)** : les skills de base `openspec` / `openspec-*`, gérés et régénérés par `openspec update`.
- **Hors Git (locaux / runtime)** : `hooks.json`, `mcp_config.json`, `config.json`, `.harness-bundle-local.json`, identifiants, sessions et caches.

## Préflight des dépendances

`scripts/check_prerequisites.sh` lit `manifest.json` (schéma v1.1) en **lecture seule** pour vérifier qu'une machine ou un conteneur (`macos` / `ubuntu:26.04`) dispose des outils et versions attendus avant déploiement.

### Profils disponibles
| Profil | Usage |
|---|---|
| `core` | Prérequis minimaux pour `install.sh` et les scripts de garde-fou (`bash`, utilitaires POSIX, `shasum`/`sha256sum`, `git`, `python3`). |
| `bundle` | Outils requis par les rules, skills et templates (`openspec`, `gh`, `jq`, `nlm`/`notebooklm-mcp`). |
| `toolchain` | Socle dev V1 validé dans `llm-engineering#2` Lot 1 (`node`, `npm`/`npx`, `uv`/`uvx`, Python 3.11 via `uv`, `rg`, `ast-grep`). |
| `harnesses` | Harnais CLI validés progressivement (`copilot`, puis ajouts dans `manifest.json` au fil de `#2`). |

### Exemples d'utilisation
```bash
./scripts/check_prerequisites.sh                                # Profils core,bundle (défaut)
./scripts/check_prerequisites.sh --profile all                  # Contrôle complet
./scripts/check_prerequisites.sh --profile all --json           # Sortie JSON structurée
./scripts/check_prerequisites.sh --os ubuntu --profile all --print-install
./scripts/check_prerequisites.sh --profile core,bundle --runtime
./install.sh --check-deps --deps-profile core,bundle            # Bloque avant copie/symlink si KO
```

Le mode `--runtime` reste séparé du build-time et vérifie sans lire ni afficher aucun secret : auth `gh` (ou `GH_TOKEN`/`GITHUB_TOKEN`), variables MCP Jenkins (`JENKINS_MCP_URL`, `JENKINS_BASIC_AUTH_BASE64`), présence des skills de base `openspec` / `openspec-*` et accessibilité en écriture de `~/.notebooklm-mcp-cli`.

## Synchronisation inverse (local → dépôt)

`scripts/sync_from_local.sh` vérifie qu'il n'existe dans `~/.gemini/config/{rules,skills,scripts}` que des liens symboliques valides vers `harness-bundle/` (hors les skills de base `openspec` / `openspec-*` et les exclusions de `.harness-bundle-local.json`) et ré-exporte automatiquement les nouveautés ou surcharges locales :

```bash
./scripts/sync_from_local.sh --diff                    # Audit lecture seule (défaut)
./scripts/sync_from_local.sh --apply                   # Exporte, maj manifest/templates, backup + symlink
./scripts/sync_from_local.sh --diff --json             # Sortie JSON structurée
./scripts/sync_from_local.sh --apply --no-templates    # Ignore hooks.json / mcp_config.json
./scripts/sync_from_local.sh --apply --include my-rule.md
```

**Garde-fous intégrés (dépôt public)** :
- Réutilise `skills/commit-secret-check/scripts/check_staged_secrets.py` pour bloquer tout secret ou fichier interdit (ainsi que `hosts.yml`, `hooks.json`, `mcp_config.json`, `config.json`, `.harness-bundle-local.json`, fichiers d'auth/cookies).
- Bloque tout chemin personnel absolu (`/Users/<user>/`, `/home/<user>/`) et tout symlink externe/cassé.
- Assainit automatiquement les nouvelles entrées `hooks.json` et `mcp_config.json` (`${HOME}`, placeholders `${PREFIX_KEY}`) avant de les fusionner dans `templates/`.
- Les exclusions locales (`.harness-bundle-local.json`) acceptent `localHooks`, `localMcpServers`, `localRules`, `localSkills` et `localScripts`.

## Skills tiers verrouillés (`skills-lock.json`)

`skills-lock.json` épingle les skills tiers externes (`ast-grep/agent-skill`, `mattpocock/skills`, `addyosmani/agent-skills`) par **commit SHA exact** et **empreinte SHA-256** (les skills de base `openspec` / `openspec-*` restent gérés par `openspec update`). La restauration s'exécute uniquement via **`git` + `python3`** (zéro dépendance `npx` ou registre npm) :

```bash
./scripts/sync_third_party_skills.sh --check                    # Audit SHA-256 lecture seule
./scripts/sync_third_party_skills.sh --install                  # Restaure au commit exact (vérif SHA-256)
./scripts/sync_third_party_skills.sh --install --prune          # Retire aussi les skills tiers non verrouillés
./scripts/sync_third_party_skills.sh --capture                  # Met à jour skills-lock.json depuis ~/.agents
./install.sh --with-third-party-skills                          # Déploie le bundle + skills tiers
./install.sh --check --with-third-party-skills                  # Vérifie bundle + skills tiers
```

## Utilisation

### Poste de développement (liens symboliques)
```bash
./install.sh                # Crée ou met à jour les symlinks dans ~/.gemini/config
./install.sh --check        # Vérifie l'absence de dérive
./install.sh --dry-run      # Simule les actions sans rien modifier
./install.sh --replace      # Sauvegarde un fichier/dossier non-symlink avant remplacement
```

### Redéploiement autonome ou conteneur (copie)
```bash
./install.sh --mode copy --target /home/user/.gemini/config
./install.sh --mode copy --target /home/user/.gemini/config --check
```

## Suivi des évolutions

La feuille de route et les évolutions prévues pour ce bundle (versions CLI `collonville-tom/llm-engineering#2`, plugins/MCP `collonville-tom/llm-engineering#3`, `skills-lock.json`, modèles SDD, projection multi-harnais et articulation `#8`) sont suivies dans [`collonville-tom/llm-engineering#1`](https://github.com/collonville-tom/llm-engineering/issues/1).
