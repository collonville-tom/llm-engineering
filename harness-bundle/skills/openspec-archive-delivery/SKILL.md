---
name: openspec-archive-delivery
description: >-
  À utiliser en priorité pour toute demande "openspec archive", "opsx archive" ou d'archivage d'un change OpenSpec (remplace openspec-archive-change, réservé au seul archivage local brut sans Git). Procédure complète de livraison : commit d'implémentation, synchronisation implicite des specs, archivage OpenSpec, push de la branche de travail, indexation Jenkins, création de PR GitHub, revue indépendante par sous-agent spécialisé (`pr-independent-reviewer`, modèle léger par défaut), création automatique d'un ticket `needs-refinement` sur remarques mineures, merge `--merge` automatique si `VALIDÉE` + Jenkins `SUCCESS`, clôture du ticket lié et retour propre sur la branche de base.
---

# Livraison complète `openspec archive`

À exécuter **uniquement** lorsque l'utilisateur demande explicitement `openspec archive` (jamais enchaîné automatiquement après `apply`). Ce skill **remplace** `openspec-archive-change` pour le workflow complet : **ne pas lire `openspec-archive-change/SKILL.md`**.

## 1. Entériner l'implémentation (début de phase)
1. Vérifier `git status -s`. S'il reste des fichiers d'implémentation/tests et `openspec/changes/<change-name>/tasks.md` non committés :
   - Confirmer que la suite de tests passe au vert (ne jamais committer sur tests rouges).
   - Stager explicitement uniquement les fichiers du périmètre + `openspec/changes/<change-name>/tasks.md` (jamais `git add -A` ; prévenir si des fichiers hors périmètre existent).
   - Contrôler les fichiers stagés avec `/usr/bin/python3 ~/.gemini/config/skills/commit-secret-check/scripts/check_staged_secrets.py` (ne lire `commit-secret-check/SKILL.md` qu'en cas d'alerte).
   - Committer en Conventional Commits : `<type>(<scope>): <résumé concis>` avec corps en puces.

## 2. Synchronisation implicite & archivage OpenSpec
1. La demande d'`openspec archive` vaut feu vert pour synchroniser les delta specs dans `openspec/specs/` (sauf blocage/conflit → stopper et prévenir).
2. Fusionner les delta specs dans `openspec/specs/`, valider `openspec validate --specs --strict`, puis archiver dans `openspec/changes/archive/<YYYY-MM-DD>-<change-name>/`.
3. Stager uniquement `openspec/changes/<change-name>/`, `openspec/changes/archive/<YYYY-MM-DD>-<change-name>/` et `openspec/specs/`, puis committer :
   - `docs(openspec): archive <change-name>`.

## 3. Push, indexation Jenkins & ouverture de la PR (GitHub)
1. Vérifier que la branche courante n'est **pas** une branche de base (`main`, `master`, `develop`).
2. Exécuter `git push -u origin <branche-courante>`.
3. Si le dépôt dispose d'un pipeline multibranch Jenkins (MCP `jenkins`), déclencher immédiatement `scanMultibranchPipeline` pour lancer le build de `<branche-courante>` sans attendre le polling.
4. Vérifier `gh pr view --json number,url,state`. Si aucune PR ouverte n'existe, créer la PR vers la branche de base (`develop` si présente sur `origin`, sinon branche par défaut `main`/`master`) via `gh pr create` avec titre clair, résumé concis et `Closes #<N>` si un ticket GitHub est lié.

## 4. Revue indépendante spécialisée (conversation vierge)
1. **Ne pas lire `pr-independent-reviewer/SKILL.md` dans l'agent principal** : définir le sous-agent `pr-independent-reviewer` (`define_subagent`, `EnableWriteTools: true`, **`EnableMCPTools: true`**) avec un `SystemPrompt` court lui ordonnant de lire lui-même intégralement `~/.gemini/config/skills/pr-independent-reviewer/SKILL.md` avant toute action et d'en appliquer strictement toutes les directives (indépendance, grille 5 axes, contrôle Jenkins MCP, publication GitHub et restitution structurée).
2. Lancer `invoke_subagent` (`TypeName: "pr-independent-reviewer"`, `Model: "flash"` par défaut pour limiter les tokens, sauf demande d'un autre modèle) en ne transmettant **que des faits objectifs** : dépôt, numéro/URL de PR, archive `openspec/changes/archive/<YYYY-MM-DD>-<change-name>/`, specs synchronisées, ticket `#<N>`, nom du pipeline Jenkins.
3. Le sous-agent audite les 5 axes (dont build Jenkins **`SUCCESS`** sur le `headRefOid` exact), publie sa revue (`--approve`/`--request-changes` avec repli `--comment`) avec verdict **`VALIDÉE`** ou **`MODIFICATIONS DEMANDÉES`**, sans merger ni fermer le ticket.

## 5. Remarques mineures, décision de merge & nettoyage
1. **Remarques mineures → ticket `needs-refinement` obligatoire** : dès qu'au moins une remarque mineure (non bloquante) est remontée, créer automatiquement un ticket GitHub (`gh issue create --label needs-refinement` + `enhancement` si disponible, bandeau `Statut : À raffiner`, lien PR source, liste actionnable), puis l'ajouter immédiatement au(x) GitHub Project(s) V2 ouvert(s) associé(s) au dépôt (`gh repo view --json projectsV2`, `gh project item-add`, `gh project item-edit` : `Status` → `Backlog` et `Catégorie` adaptée si le champ existe).
2. **Publication de secours** : si `gh pr review` du sous-agent a expiré (ex. timeout), publier son corps de revue en `--comment` avant le merge.
3. **Cas A — `VALIDÉE` (0 bloquant ET build Jenkins `SUCCESS` sur `HEAD` exact)** :
   - Fusionner avec merge commit standard (jamais `--squash`) : `gh pr merge <PR> --merge --delete-branch`.
   - Vérifier que le ticket lié `#<N>` est fermé ; sinon exécuter `gh issue close <N> --reason completed` avec commentaire citant la PR.
   - Si un GitHub Project V2 ouvert est associé au dépôt, synchroniser `#<N>` dans ce projet (l'ajouter s'il est absent et passer `Status` → `Done` via `gh project item-edit`).
   - Revenir sur la branche de base propre : `git checkout <base> && git pull --ff-only` et supprimer la branche locale (`git branch -d <branche-courante>` si encore présente).
4. **Cas B — `MODIFICATIONS DEMANDÉES` (≥ 1 bloquant ou Jenkins non `SUCCESS`)** :
   - **Ne pas fusionner la PR** et **ne pas clôturer `#<N>`**.
5. **Rapport de synthèse final** : afficher lien/statut de la PR, verdict indépendant, build Jenkins (numéro, lien, commit, statut), synthèse des 5 axes, statut du ticket lié et lien de l'éventuel ticket `needs-refinement`. Suggérer `/compact` ou une nouvelle conversation avant le ticket suivant.
