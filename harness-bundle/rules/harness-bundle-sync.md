
# Synchronisation obligatoire de `harness-bundle`

`llm-engineering/harness-bundle/` est la **source de vérité unique** de toute personnalisation d'agent ou de harnais IA (`rules/`, `skills/` custom, `scripts/`, `templates/`).

## Avant et après toute modification de configuration agent/harnais
S'applique à `~/.gemini/config/` (Antigravity) ainsi qu'aux autres harnais (`~/.agents/skills/`, `~/.claude/`, `~/.config/opencode/`, `~/.copilot/`, `~/.vibe/`) :

1. **Éditer dans `harness-bundle/`** (ou dans `templates/` assainis pour `hooks.json` et `mcp_config.json`, **zéro secret / zéro chemin personnel** — le dépôt est public).
2. **Mettre à jour les métadonnées** (`manifest.json`, `install.sh`, `README.md`) dès qu'une règle, un skill, un script ou un template est ajouté, renommé ou supprimé.
3. **Resynchroniser et vérifier** en exécutant `harness-bundle/install.sh` puis `harness-bundle/install.sh --check` (0 dérive).
4. **Tracer les évolutions structurantes** dans le ticket `collonville-tom/llm-engineering#1`.

## Exclusions explicites
- Secrets, identifiants et fichiers locaux (`mcp_config.json`, `hosts.yml`, `config.json`, caches/sessions, et hooks/MCP spécifiques listés dans `.harness-bundle-local.json`).
- Les 6 skills de base générés par la CLI `openspec` (`openspec-*`).
