# Bloc 6 — Agents / Organisation

## Statut

**Bloc 6 validé.** La CI GitHub du commit de validation `966d1788` est passée avec succès sur Python 3.10, 3.11, 3.12, 3.13 et 3.14.

## Objectif

Transformer l'infrastructure d'agents existante en mécanisme d'organisation et de coordination réellement exploitable, sans multiplier artificiellement les agents.

## Implémentation

- AgentTask décrit l'objectif, les capacités requises/préférées et le périmètre organisationnel.
- AgentCoordinator filtre les agents actifs puis les classe de manière déterministe.
- AgentAssignmentPlan conserve le résultat de résolution.
- JarvisOrchestrator accepte maintenant une tâche déclarative et délègue sa résolution au coordinateur.
- Le chargement des agents opérationnels est rendu acyclique avec un import différé.

## Architecture

Objectif → AgentTask → AgentCoordinator → Registry / Organisation / Lifecycle → AgentAssignmentPlan → JarvisOrchestrator → MAF / AgentRuntime / capacités

## Principe de spécialisation

La spécialisation est d'abord portée par les capacités et le contexte organisationnel. La création d'un nouvel agent n'est justifiée que lorsqu'une responsabilité durable ou une contrainte opérationnelle le nécessite.

## Validation

Les tests couvrent le filtrage par capacités, les préférences, les contraintes d'équipe et l'absence de candidat. L'ensemble de la suite existante reste verte après intégration.

## Limites volontairement conservées

Le coordinateur résout actuellement un objectif vers un agent. La décomposition automatique d'un objectif complexe en plusieurs agents et la coordination multi-agents parallèle ne sont pas ajoutées sans besoin fonctionnel démontré.
