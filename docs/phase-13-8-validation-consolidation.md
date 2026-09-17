# Phase 13.8 — Validation / consolidation

## Objectif

Vérifier et clôturer la Phase 13 — Briques spécialisées après les étapes 13.1 à 13.7, sans introduire de fonctionnalité hors périmètre.

## Périmètre vérifié

La chaîne complète est :

```text
Inventaire
   ↓
Sélection / évaluation
   ↓
SpecializedBrick
   ↓
SpecializedBrickRegistry
   ↓
SpecializedBrickAdapter / Integration
   ↓
Permission / Autonomy / Control
   ↓
SpecializedBrickOrchestrator
   ↓
Exécution contrôlée
```

Les frontières existantes sont conservées :

- les briques restent déclaratives et remplaçables ;
- le registre ne donne pas de droit d'exécution ;
- l'adaptation reste séparée de l'implémentation ;
- les permissions et l'autonomie sont évaluées avant l'exécution ;
- le contrôle humain ne peut pas être contourné ;
- la chaîne MAF → `AgentRuntime` → Hermes n'est pas modifiée.

## Validation automatisée

La CI GitHub Actions est la source d'autorité pour la validation automatisée.

Le dernier run avant consolidation (`#434`, commit `cf7395e0`) a terminé avec succès les cinq matrices Python 3.10, 3.11, 3.12, 3.13 et 3.14. L'installation du package et la suite complète `unittest` sont exécutées dans chaque matrice.

Le job Python 3.14 a exécuté **360 tests**, tous réussis (`OK`). Les tests dédiés aux briques spécialisées couvrent notamment :

- modèle de brique ;
- registre ;
- intégration / adaptateurs ;
- permissions / contrôle ;
- intégration à l'orchestrateur ;
- refus sans permission ;
- refus lorsque le contrôle humain est requis.

## Vérification de cohérence

Les étapes 13.5 à 13.7 confirment que l'intégration ne crée pas de nouvelle politique de sécurité et ne couple pas le modèle déclaratif à un runtime externe. Les contrôles existants des phases précédentes sont réutilisés.

Aucune anomalie bloquante n'a été constatée dans l'état validé de la Phase 13. Aucun élément fonctionnel existant n'a besoin d'être supprimé ou remplacé pour clôturer cette phase.

## CI

Le workflow `.github/workflows/tests.yml` :

- se déclenche sur `push` vers `main` et sur pull request ;
- installe le package en mode editable ;
- exécute la suite complète `unittest` ;
- couvre Python 3.10 à 3.14.

Le dernier run vérifié avant cette consolidation est **SUCCESS** sur les cinq versions.

Les avertissements GitHub Actions concernant la transition Node.js 20 → 24 concernent les versions des actions `actions/checkout@v4` et `actions/setup-python@v5`; ils n'affectent pas la validation Python et ne constituent pas un obstacle à la clôture de la Phase 13.

## Consolidation

La Phase 13 est maintenant considérée comme stable et clôturée. Les fonctionnalités supplémentaires, nouveaux adaptateurs ou nouvelles briques restent hors de cette étape et devront être traités dans les phases suivantes ou dans des étapes dédiées.

## Statut

**13.8 — Validation / consolidation : validée.**

**Phase 13 — Briques spécialisées : clôturée / consolidée.**
