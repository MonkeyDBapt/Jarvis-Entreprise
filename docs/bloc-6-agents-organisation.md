# Bloc 6 — Agents / Organisation

## Objectif

Transformer l'infrastructure d'agents existante en mécanisme d'organisation et de coordination réellement exploitable, sans multiplier artificiellement les agents.

## État initial

Le dépôt possédait déjà :
- le modèle Organization → Pole → Team → Agent ;
- un registre d'agents ;
- l'affectation aux équipes ;
- le cycle de vie ;
- la sélection déclarative ;
- un premier agent opérationnel jarvis-assistant ;
- l'intégration à JarvisOrchestrator.

Le manque principal était la résolution d'un objectif opérationnel vers le meilleur agent actif disponible.

## Implémentation

Le bloc ajoute :
- AgentTask : objectif déclaratif avec exigences et préférences ;
- AgentAssignmentPlan : résultat explicite de résolution ;
- AgentCoordinator : sélection déterministe d'un agent actif ;
- intégration de cette résolution dans OrchestrationRequest.task et JarvisOrchestrator.resolve_agent().

### Critères

Les capacités requises sont des contraintes fortes.
Les capacités préférées servent à départager les candidats.
Le rôle, le pôle et l'équipe peuvent restreindre le périmètre.
Un agent inactif n'est jamais sélectionné.
Aucun nouvel agent spécialisé n'est créé automatiquement par le coordinateur.

## Architecture

Objectif
↓
AgentTask
↓
AgentCoordinator
↓
AgentRegistry + Organisation + Lifecycle
↓
AgentAssignmentPlan
↓
JarvisOrchestrator
↓
MAF / AgentRuntime / capacités

## Principe de spécialisation

La spécialisation est désormais portée par les capacités déclarées et le contexte organisationnel avant de justifier la création de nouveaux agents.
Le système peut donc commencer avec un petit nombre d'agents réels et ajouter un agent uniquement lorsqu'une spécialisation durable, une séparation de responsabilité ou une contrainte opérationnelle le justifie.

## Validation

Les tests du coordinateur couvrent :
- filtrage par capacités requises ;
- préférence de capacités ;
- contrainte d'équipe ;
- absence d'agent satisfaisant.

La CI existante reste la validation finale du dépôt.