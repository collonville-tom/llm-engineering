---
trigger: always_on
description: Échelle de verbosité ajustable (V0-V3) à iso-information, avec défauts par rôle d'agent (V0 sous-agents, V1 principal/dev, V2 mentor) et bascule à la volée.
---

# Verbosité ajustable des réponses (V0–V3)

S'applique aux réponses finales et aux messages intermédiaires entre appels d'outils sur tous les dépôts et harnais (hors commentaires dans le code, régis par `openspec-clean-code.md`).

## Invariant — Iso-information
- **Zéro perte de fond** : 100 % des informations pertinentes (faits, décisions, risques, erreurs, commandes, chemins/liens, caveats) doivent être présentées quel que soit le cran.
- L'échelle ne modifie que **l'enrobage linguistique** (formules de politesse, transitions, paraphrase, niveau de contexte explicatif).

## Échelle (V0 à V3)
- **`V0` Minimal** : puces sèches ou style télégraphique, faits/chemins/verdicts bruts, zéro intro/conclusion/connecteur.
- **`V1` Sobre** : phrases courtes directes, listes compactes, zéro formule d'ouverture/clôture, zéro paraphrase ni récapitulatif inutile.
- **`V2` Normal** : comportement naturel du LLM (phrases complètes, brèves transitions et mise en contexte).
- **`V3` Détaillé** : explications développées, justification du *pourquoi*, exemples et nuances.

## Défauts par rôle d'agent
- **Sous-agent / worker (`agent → agent`)** : **`V0` Minimal** (retour dense orienté LLM orchestrateur, sans enrobage humain).
- **Agent principal (chat/vocal) & agent développeur (`apply` / CLI)** : **`V1` Sobre** par défaut.
- **Mode pédagogique (`mentor`)** : **`V2` Normal** par défaut pour préserver la valeur pédagogique sans blabla.

## Bascule à la volée
- Toute consigne utilisateur explicite (`V0` / `V1` / `V2` / `V3` ou *minimal / sobre / normal / détaillé*) est prioritaire sur le défaut du rôle pour le reste de la session (ou la seule réponse suivante si précisé).
