# Phase 13.7 — Intégration orchestrateur

## Objectif

Connecter les briques spécialisées au point d'orchestration JARVIS sans contourner les frontières établies en 13.3 à 13.6.

## Intégration

`SpecializedBrickOrchestrator` étend `JarvisOrchestrator` et compose :

- `SpecializedBrickRegistry` pour les définitions déclaratives ;
- `SpecializedBrickIntegration` pour la liaison brique/adaptateur ;
- `SpecializedBrickControl` pour l'autorisation et le contrôle d'autonomie ;
- `SpecializedBrickAdapter` comme contrat d'exécution indépendant de l'implémentation.

Le chemin d'exécution est :

```text
JARVIS Orchestrator
       ↓
SpecializedBrickOrchestrator
       ↓
Registry → Adapter boundary → Control
       ↓
SpecializedBrickAdapter
       ↓
Brique spécialisée
```

Le chemin MAF → `AgentRuntime` → Hermes n'est pas modifié. Les briques spécialisées constituent une frontière d'exécution distincte et contrôlée.

## Contrôles

Une exécution spécialisée nécessite une configuration de permissions. Le contrôle vérifie l'autorisation et l'autonomie avant d'appeler l'adaptateur. Une exécution supervisée ou non autorisée est bloquée.

## Validation

Tests dédiés :

- enregistrement brique + adaptateur via l'orchestrateur ;
- exécution autorisée et autonome ;
- refus sans permission ;
- refus lorsque le contrôle humain est requis ;
- refus si le contrôle des permissions n'est pas configuré.

La CI du dépôt reste l'autorité de validation et couvre Python 3.10 à 3.14 ainsi que l'ensemble de la suite `unittest`.

## Statut

**13.7 — Intégration orchestrateur : implémentée et en attente de validation CI finale.**
