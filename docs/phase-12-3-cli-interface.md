# Phase 12.3 — Interface CLI

## Objectif

Fournir une première interface utilisateur en ligne de commande en réutilisant les contrats neutres de Phase 12.2 et l'orchestrateur existant, sans placer de logique de transport ou de présentation dans le cœur de JARVIS.

## Implémentation

Le module `jarvis.interfaces.cli` fournit :

- un parseur CLI basé sur `argparse` ;
- la normalisation des arguments vers `InterfaceInput` ;
- la conversion vers `OrchestrationRequest` ;
- l'appel asynchrone de `JarvisOrchestrator` ;
- la normalisation de la réponse vers `InterfaceOutput` ;
- un code de sortie `0` en cas de succès et `1` en cas d'erreur.

Le point d'entrée installé est :

```text
jarvis <message> [--model MODEL] [--session-id ID] [--task-id ID]
```

## Frontière architecturale

```text
CLI / terminal
     ↓
jarvis.interfaces.cli
     ↓
InterfaceInput
     ↓
OrchestrationRequest
     ↓
JarvisOrchestrator
     ↓
InterfaceOutput
     ↓
CLI / terminal
```

Le module CLI ne modifie pas les contrats des phases précédentes et ne contient pas de logique spécifique au transport dans le cœur d'orchestration.

## Validation

Les tests couvrent la construction des arguments, la normalisation `InterfaceInput`, la conversion vers `OrchestrationRequest` et l'obligation de fournir un message.

La validation fonctionnelle complète de l'appel réel au modèle reste dépendante de l'environnement Hermes/provider configuré ; elle est distincte des tests unitaires de l'adaptateur CLI.
