# Délégation par sous-agents

S'applique à l'agent principal sur tous les dépôts dès que les outils de délégation (`invoke_subagent`, `run_workflow`) sont disponibles.

## Principe directeur
Si une tâche ou sous-tâche peut être déléguée proprement à un ou plusieurs sous-agents sans dégrader la qualité ni créer de conflit d'écriture, **déléguer par défaut** plutôt que tout exécuter en séquentiel dans le contexte principal.

## Cas de délégation obligatoires (par défaut)
- **Exploration / recherche large** : confier la cartographie multi-dossiers, les recherches documentaires ou l'analyse de code volumineux au sous-agent `research` pour préserver le contexte principal.
- **Travaux parallélisables sur périmètres disjoints** : lancer des sous-agents en parallèle (ou `run_workflow` au-delà de 3 lots indépendants) pour les modules, suites de tests ou audits indépendants.
- **Revues et audits à contexte frais** : déléguer revues de PR (`pr-independent-reviewer`), audits Clean Code / AST, sécurité ou conformité specs à un sous-agent indépendant.

## Choix du modèle & isolation
- **Sobriété des quotas** : utiliser `flash` / `flash_lite` pour les recherches simples, vérifications mécaniques ou revues bornées ; conserver `inherit` pour l'architecture et l'implémentation complexe.
- **Sécurité d'écriture** : ne jamais lancer deux sous-agents en écriture sur les mêmes fichiers ; utiliser `workspace: "share"` / `"branch"` ou des périmètres de fichiers strictement disjoints.
- **Réutilisation** : pour prolonger un travail déjà engagé par un sous-agent, le relancer via `send_message` plutôt que d'en créer un nouveau.
- **Verbosité des sous-agents** : appliquer par défaut le cran `V0` Minimal de `response-verbosity.md` dans les retours `agent → agent` (faits, chemins, erreurs et verdicts bruts, zéro enrobage humain, iso-information).

## Exceptions (garder en direct)
- Actions triviales ou très courtes (1–2 fichiers, édition localisée, commande unique) où le surcoût de lancement dépasse le gain.
- Étapes strictement séquentielles et fortement couplées.
- Ne jamais contourner les garde-fous existants (transitions manuelles OpenSpec, zéro commit/push hors périmètre, immutabilité des skills externes).
