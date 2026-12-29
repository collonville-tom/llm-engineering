---
trigger: always_on
description: Garde-fous Git/GitHub, transitions manuelles OpenSpec et sobriété des appels d'outils (délègue la procédure détaillée d'archive au skill openspec-archive-delivery).
---

# Workflow Git, GitHub & Sobriété OpenSpec

S'applique dans tout dépôt Git lors des workflows OpenSpec (`explore`, `propose`, `update change`, `apply`, `archive`). Zéro action manuelle Git/GitHub côté utilisateur hors raffinement et validations verbales.

## Garde-fous absolus
- **Immutabilité des skills externes** : ne **jamais** modifier les skills générés par `openspec` (`openspec`, `openspec-*`) ni les skills tiers (`~/.agents/skills/`). Toute surcouche vit dans `harness-bundle/` ou `openspec/config.yaml`.
- **Redirection `openspec archive`** : pour toute demande `openspec archive` / `opsx archive`, **`openspec-archive-delivery` remplace `openspec-archive-change`** (même si le skill routeur `openspec` mentionne `openspec-archive-change` ou propose d'enchaîner plusieurs étapes). Ne jamais charger `openspec-archive-change` sauf demande explicite d'archivage local brut sans Git/PR.
- **Transitions strictement manuelles** : ne **jamais** enchaîner automatiquement d'une phase à la suivante (`explore` → `propose` → `apply` → `archive`). S'arrêter à la fin de chaque phase et attendre l'instruction explicite nommant la suivante.
- **Entérinement différé** : `propose`, `update change` et `apply` ne font **ni commit ni push** en fin de phase (ils laissent leurs fichiers dans le working tree). Le commit d'une phase est créé au **démarrage** de la suivante.
- **Push & merge** : aucun `git push` hors `openspec archive` ; jamais de commit/push direct sur `main`/`master`/`develop` sans accord explicite ; jamais de `git add -A` (stager uniquement le périmètre) ; `gh pr merge` toujours en **`--merge`** (jamais `--squash`), autorisé automatiquement uniquement si verdict indépendant **`VALIDÉE`** (0 bloquant + Jenkins `SUCCESS` sur `HEAD`).

## Phases OpenSpec
1. **`openspec explore`** : lecture seule sur code et Git. Sur accord verbal, consigner le raffinement dans le ticket GitHub `#<N>` (`gh issue edit` / `comment`), retirer `needs-refinement` si validé et synchroniser le projet GitHub associé (`Status` → `Ready`, `Refinement` → `Ready` si présents).
2. **`openspec propose` / `update change`** : sur working tree propre, synchroniser la branche de base (`develop` si sur `origin`, sinon branche par défaut : `git checkout <base> && git pull --ff-only`), créer `<type>/<change-name>`, générer et valider (`openspec validate "<name>" --strict`). Si un ticket `#<N>` est lié, passer son `Status` à `In Progress` dans le projet GitHub associé. Aucun commit ni push.
3. **`openspec apply`** : en début de phase, committer les artefacts non committés (`docs(openspec): propose|update <name>`), s'assurer que le ticket `#<N>` est en `In Progress` dans le projet GitHub associé, implémenter en 2 passes (fonctionnel+tests puis Clean Code), cocher `tasks.md`. Aucun commit, aucun push, ne pas lancer `archive`.
4. **`openspec archive`** : lire et exécuter intégralement le skill **`~/.gemini/config/skills/openspec-archive-delivery/SKILL.md`** sans charger `openspec-archive-change` (commit code → sync implicite & archive → push + scan Jenkins + PR → revue indépendante `pr-independent-reviewer` → ticket `needs-refinement` ajouté au projet GitHub si remarques mineures → merge `--merge` si `VALIDÉE` + clôture ticket & passage en `Done` dans le projet GitHub + retour sur base).

## Synchronisation GitHub Project (obligatoire)
S'applique à **toute** création ou mise à jour de ticket GitHub (OpenSpec ou hors OpenSpec) dès qu'un GitHub Project V2 ouvert est associé au dépôt courant :
- **Détection** : interroger `gh repo view --json projectsV2` et cibler les projets avec `closed == false` (extraire `<owner>` depuis `resourcePath` et `<number>`). Si aucun projet ouvert n'est associé, ne rien créer et poursuivre.
- **À la création d'un ticket (`gh issue create`)** : ajouter immédiatement l'issue au projet associé (`gh project item-add <num> --owner <owner> --url <issue-url>`), puis renseigner les champs disponibles (`gh project field-list` / `gh project item-edit`) :
  - `Status` → `Backlog` (ou première colonne d'entrée disponible si `Backlog` n'existe pas).
  - `Catégorie` (si le champ existe) → option la plus adaptée au ticket.
- **Au fil du cycle de vie** (si le champ `Status` existe) : `Ready` après raffinement validé (`Refinement` → `Ready` si présent), `In Progress` dès le démarrage (`propose`/`apply`), `Done` à la clôture du ticket.

## Sobriété tokens & appels d'outils
- **`openspec` CLI** : après lecture initiale de `openspec/config.yaml`, filtrer les sorties JSON répétitives (`openspec instructions ... --json` via `jq`/`python` en excluant `context`, `instruction`, `template` déjà connus).
- **Tests** : privilégier les modes concis (`manage.py test --verbosity=0`, `pytest -q`, etc.) et n'activer la verbosité qu'en cas d'échec.
- **GitHub (`gh`)** : pour explorer/trier, lister sans `body` (`gh issue list --json number,title,labels`), puis lire le détail (`gh issue view <N>`) uniquement sur les candidats retenus.
- **Jenkins MCP** : toujours passer un paramètre `tree` compact (`fullName,color,lastBuild[number,result]`) et ne lire `getBuildLog` (`limit: -40`) qu'en cas d'échec.
- **Lecture fichiers** : utiliser `StartLine`/`EndLine` sur les fichiers longs et regrouper les appels indépendants en parallèle.
- **Skills & anti-secrets** : avant tout commit, exécuter directement `/usr/bin/python3 ~/.gemini/config/skills/commit-secret-check/scripts/check_staged_secrets.py` (ne lire `commit-secret-check/SKILL.md` qu'en cas d'alerte) ; ne jamais lire `pr-independent-reviewer/SKILL.md` dans l'agent principal (déléguer sa lecture au sous-agent Flash).
