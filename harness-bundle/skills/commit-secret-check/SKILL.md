---
name: commit-secret-check
description: >-
  Vérifie qu'aucune donnée sensible (clé API, token, mot de passe, clé privée,
  fichier .env de production ou d'identifiants) n'est intégrée aux fichiers
  stagés avant un commit Git. Autorise uniquement les pseudo-secrets explicites
  dédiés aux tests. À lire uniquement en cas d'alerte du script check_staged_secrets.py (code
  retour 1) ou lors d'une demande explicite d'audit de sécurité / anti-secrets ;
  pour un commit standard, exécuter directement
  `/usr/bin/python3 ~/.gemini/config/skills/commit-secret-check/scripts/check_staged_secrets.py`.
---

# Vérification anti-secrets avant commit (`commit-secret-check`)

Ce skill vérifie qu'aucune donnée sensible réelle n'est sur le point d'être committée dans Git, tout en autorisant les **pseudo-secrets explicitement dédiés aux tests** et les fichiers modèles (`.env.example`, `test.env`).

## Politique de sécurité

- **Strictement interdits au commit** :
  - Fichiers d'environnement locaux ou de production : `.env`, `.env.local`, `.env.prod`, `.env.production`, `.env.staging`, etc.
  - Clés privées et certificats : `*.pem`, `*.key`, `*.p12`, `*.pfx`, `id_rsa`, `id_ed25519`, etc.
  - Fichiers d'identifiants : `credentials.json`, `client_secret*.json`, `service-account*.json`, `kubeconfig`, `secrets.yaml`, `.netrc`, `.pypirc`.
  - Vrais secrets dans le code ou la configuration : clés API (Google `AIza...`, OAuth `GOCSPX-...`, AWS `AKIA...`, OpenAI/Anthropic, Stripe live), tokens (GitHub `ghp_...`, GitLab `glpat-...`, Slack `xox...`, JWT réels), mots de passe réels, URLs avec identifiants réels.
- **Autorisés** :
  - Fichiers modèles sans secrets : `.env.example`, `.env.sample`, `.env.template`.
  - Fichiers de test dédiés (`test.env`, `.env.test`, `tests/...`) contenant **uniquement des pseudo-secrets explicites** (ex. `test-secret-key`, `fake-api-token`, `dummy-client-secret`, `mock-token`, `changeme`, `placeholder`).

## Procédure de vérification

### 1. Exécuter le contrôle automatisé
Lancer le script d'analyse sur l'index Git stagé :

```bash
/usr/bin/python3 ~/.gemini/config/skills/commit-secret-check/scripts/check_staged_secrets.py
```

- Code retour `0` : aucun motif interdit détecté automatiquement.
- Code retour `1` : bloquer le commit et traiter chaque alerte signalée.

### 2. Effectuer une revue sémantique rapide du diff stagé
Même si le script passe au vert, inspecter brièvement :
```bash
git diff --cached --name-status
git diff --cached
```

Vérifier les cas que les regex ne couvrent pas totalement :
- Identifiants internes (client secret Keycloak/OIDC, URLs avec mot de passe, comptes de service, webhooks privés).
- Données personnelles ou jetons copiés par erreur dans un fixture de test.
- Cohérence de `.gitignore` si un nouveau fichier local sensible (ex. `.env`) a été créé.

### 3. Remédiation en cas de détection
Si une donnée sensible est détectée :
1. **Ne pas committer.**
2. Retirer le fichier de l'index si nécessaire : `git reset HEAD <fichier>`.
3. Ajouter le fichier sensible dans `.gitignore` s'il doit rester local.
4. Remplacer toute valeur codée en dur par une variable d'environnement (avec entrée documentée dans `.env.example`) ou par un pseudo-secret explicite dans un fichier de test (`test-...`, `fake-...`, `dummy-...`).
5. Si le secret avait déjà été committé ou poussé auparavant, avertir l'utilisateur qu'une **révocation / rotation** du secret est indispensable.
6. Relancer le script pour confirmer le retour à `0`.
