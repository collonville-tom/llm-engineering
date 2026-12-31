---
trigger: always_on
description: Usage opérationnel et garde-fous des outils d'économie de tokens (RTK, mcporter, Neuledge Context, Ponytail).
---

# Outils d'économie de tokens

S'applique à tous les harnais lorsque ces outils sont installés (profil `optim` et `skills-lock.json`).

## RTK (`rtk`)
- **Usage par défaut** : préfixer les commandes verbeuses `git` (`status`, `diff`, `log`, `add`, `commit`, etc.), `rg` et les suites de tests par `rtk` dès qu'il est disponible dans le `PATH`.
- **Échec tronqué** : `rtk test` abrège les tracebacks derrière `[full output: rtk recall <id>]`. Exécuter immédiatement `rtk recall <id>` sur tout échec avant de diagnostiquer.
- **Garde-fou secrets** : `commit-secret-check` couvre `rtk git commit` au même titre que `git commit`. Ne jamais contourner la vérification des fichiers stagés.

## mcporter (`mcporter`)
- **Découverte économe** : privilégier `mcporter list` et `mcporter call <serveur>.<outil> ... | jq`.
- **Interdit sur gros serveurs** : ne **jamais** exécuter `mcporter list <serveur> --schema` sur un serveur volumineux (ex. `notebooklm`, ~28k tokens).
- **TLS interne (Jenkins HTTPS)** : s'appuyer sur le magasin CA système ou `NODE_EXTRA_CA_CERTS`. Ne **jamais** désactiver la vérification TLS.

## Neuledge Context (`context`)
- **Usage hors ligne** : adapté aux documentations structurées (Java/Javadoc, Markdown, RST, AsciiDoc). Passer le préfixe de registre explicite et `--tag <tag>` à `context add`.
- **Contrôle qualité & limite connue** : vérifier `> 50 sections` après indexation. Les documentations `.txt` brutes non structurées (ex. Django) peuvent ressortir vides.

## Ponytail (`ponytail`, `ponytail-audit`)
- **À la demande uniquement** : ne charger `ponytail` ou `ponytail-audit` que lorsqu'une réduction de bloat ou un audit global lecture seule est pertinent. Ne pas charger `ponytail-review` (hors bundle).
- **Priorité Clean Code** : en cas de tension, `openspec-clean-code.md` (fonctions applicatives ≤ 25 lignes, imbrication ≤ 3) prime.
