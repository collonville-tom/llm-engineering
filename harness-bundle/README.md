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
├── install.sh
├── rules/
│   ├── harness-bundle-sync.md
│   ├── openspec-clean-code.md
│   └── openspec-git-workflow.md
├── scripts/
│   └── check_harness_bundle_sync.py
├── skills/
│   ├── commit-secret-check/
│   ├── openspec-archive-delivery/
│   └── pr-independent-reviewer/
└── templates/
    ├── hooks.template.json
    └── mcp_config.template.json
```

| Élément | Rôle |
|---|---|
| `manifest.json` | Inventaire déclaratif du bundle (`rules`, `skills`, `scripts`, `templates` et exclusions explicites). |
| `install.sh` | Installateur idempotent supportant `--mode symlink\|copy`, `--target`, `--check`, `--dry-run` et `--replace`. |
| `rules/harness-bundle-sync.md` | Règle globale imposant de synchroniser `harness-bundle/` à chaque modification de conf Antigravity ou harnais. |
| `rules/openspec-clean-code.md` | Règle globale Clean Code & Clean Architecture appliquée aux workflows OpenSpec (`propose`, `update`, `apply`). |
| `rules/openspec-git-workflow.md` | Règle globale de workflow Git/GitHub, sobriété tokens et synchronisation GitHub Projects V2. |
| `scripts/check_harness_bundle_sync.py` | Contrôleur CLI (`--check`) et hook Antigravity (`--hook`, `PreToolUse` + `Stop`) bloquant l'édition hors bundle et signalant toute dérive. |
| `skills/commit-secret-check/` | Skill et script Python (`check_staged_secrets.py`) bloquant la présence de secrets dans les fichiers stagés. |
| `skills/openspec-archive-delivery/` | Skill de livraison complète pour `openspec archive` (sync, archive, push, scan Jenkins, PR, revue indépendante, merge). |
| `skills/pr-independent-reviewer/` | Directives du sous-agent indépendant de revue de Pull Request. |
| `../skills/mentor` *(référence)* | Skill `mentor` laissé à son emplacement historique dans `llm-engineering/skills/` et référencé par `manifest.json` et `install.sh`. |
| `templates/hooks.template.json` | Modèles portables des hooks (`commit-secret-guard` et `harness-bundle-sync-guard`) utilisant `${HOME}`. |
| `templates/mcp_config.template.json` | Modèle assaini des serveurs MCP avec placeholders d'environnement (`${JENKINS_MCP_URL}`, `${JENKINS_BASIC_AUTH_BASE64}`, `${HOME}`). |

## Garde-fou de synchronisation (`harness-bundle-sync-guard`)

Le hook `harness-bundle-sync-guard` (adossé à `scripts/check_harness_bundle_sync.py --hook`) protège la cohérence sur deux événements :
- **`PreToolUse`** (`write_file|edit_file`) : refuse l'édition directe d'un fichier non symlinké sous `~/.gemini/config/{rules,skills,scripts}` (hors les 6 skills de base `openspec-*`).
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
- **Hors bundle (générés par CLI)** : les 6 skills de base `openspec-*`, gérés et régénérés par `openspec update`.
- **Hors Git (locaux / runtime)** : `hooks.json`, `mcp_config.json`, `config.json`, `.harness-bundle-local.json`, identifiants, sessions et caches.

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
