---
trigger: always_on
description: Exigences Clean Code & Clean Architecture lors des workflows OpenSpec (cadrage design/tasks et démarche obligatoire en 2 passes lors d'apply).
---

# Clean Code & Clean Architecture (OpenSpec)

S'applique à `openspec propose`, `openspec update change` et `openspec apply`, quel que soit le langage/framework.

## Principes
- **Clean Architecture** : isoler la logique métier/domaine des I/O (vues/contrôleurs minces, persistance, clients externes, templates).
- **Granularité & lisibilité** : fichiers courts groupés par domaine fonctionnel ; fonctions applicatives **≤ 25 lignes**, imbrication faible (≤ 3), mono-responsabilité, zéro duplication significative, zéro gros script inline dans les templates.
- **Filet de sécurité** : avant de refactorer un code existant peu couvert, poser d'abord des tests de caractérisation verts.

## 1. Lors de `openspec propose` / `update change`
- `design.md` : inclure `### Clean Code & Clean Architecture` (organisation cible, frontières de couches, seuil < 25 lignes, tests de caractérisation si besoin).
- `tasks.md` : inclure en tête les tests de caractérisation si du code existant peu couvert est remanié, et avant la vérification finale un groupe **`Passe Clean Code & Clean Architecture`** cochable.

## 2. Lors de `openspec apply` — deux passes obligatoires
1. **Passe 1 (Fonctionnel & tests)** : implémenter selon `design.md`/specs et amener la suite de tests à 100 % au vert.
2. **Passe 2 (Audit & raffinement iso-fonctionnel)** : contrôler sur le diff la taille des méthodes (≤ 25 lignes via AST/inspection), la séparation des couches, l'absence de duplication/scripts inline et l'organisation des tests ; refactorer si besoin puis ré-exécuter toute la suite de tests avant de cocher la passe Clean Code.
