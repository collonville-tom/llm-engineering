
# Synchronisation obligatoire de `harness-bundle`

`llm-engineering/harness-bundle/` est la **source de vérité unique** de toute personnalisation d'agent ou de harnais IA (`rules/`, `skills/` custom, `scripts/`, `templates/`).

## Avant et après toute modification de configuration agent/harnais
S'applique à `~/.gemini/config/` (Antigravity) ainsi qu'aux autres harnais (`~/.agents/skills/`, `~/.claude/`, `~/.config/opencode/`, `~/.copilot/`, `~/.vibe/`) :

1. **Éditer dans `harness-bundle/`** (ou dans `templates/` assainis pour `hooks.json` et `mcp_config.json`, **zéro secret / zéro chemin personnel** — le dépôt est public).
2. **Mettre à jour les métadonnées** (`manifest.json` — qui pilote directement `harness.sh` — et `README.md`) dès qu'une règle, un skill, un script ou un template est ajouté, renommé ou supprimé.
3. **Exporter automatiquement les nouveautés ou surcharges locales** (depuis le dépôt via `./harness.sh` ou partout sur le poste via `~/.gemini/config/scripts/harness.sh`) avec :
   - `harness.sh sync --diff` (défaut, audit lecture seule : vérifie qu'il n'existe que des symlinks valides et repère les dérives templates) ;
   - `harness.sh sync --apply` (copie sécurisée vers `harness-bundle/`, mise à jour de `manifest.json` et des templates assainis, sauvegarde puis création du symlink — bloqué automatiquement en cas de secret, fichier sensible ou chemin personnel `/Users/<user>/` / `/home/<user>/`).
4. **Verrouiller et restaurer les skills tiers** (`~/.agents/skills/`, hors les skills de base `openspec` / `openspec-*`) dans `harness-bundle/skills-lock.json` via `harness.sh sync --skills --apply` (recapture opt-in), `harness.sh check` (vérification SHA-256) et `harness.sh install --with-skills` (épinglage commit SHA exact + SHA-256).
5. **Resynchroniser et vérifier** en exécutant `harness.sh install` puis `harness.sh check` (0 dérive, hors ligne par défaut).
6. **Tracer les évolutions structurantes** dans le ticket `collonville-tom/llm-engineering#1`.

## Immutabilité des skills externes
- Les skills installés par une source externe (`openspec`, `openspec-*` générés par la CLI OpenSpec, et tous les skills tiers sous `~/.agents/skills/*`) sont en **lecture seule absolue** : ne jamais les éditer directement.
- Tout comportement complémentaire ou règle de redirection doit être posé dans une **surcouche versionnée** (`harness-bundle/rules/`, `harness-bundle/skills/` ou `openspec/config.yaml`).

## Exclusions explicites
- Secrets, identifiants et fichiers locaux (`mcp_config.json`, `hosts.yml`, `config.json`, caches/sessions, et entrées listées dans `.harness-bundle-local.json` : `localHooks`, `localMcpServers`, `localRules`, `localSkills`, `localScripts`).
- Les skills de base générés par la CLI `openspec` (`openspec` et `openspec-*`).
