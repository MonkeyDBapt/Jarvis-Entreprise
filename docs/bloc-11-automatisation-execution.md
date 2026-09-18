# Bloc 11 — Automatisation / Exécution réelle

## Objectif
Passer des capacités exécutables isolées à des workflows composables, tout en conservant les permissions, la sécurité et le contrôle humain comme autorités.

## État initial vérifié
Le dépôt disposait déjà de capacités concrètes (response, calculator, time_now), CapabilityExecutor, SecurityControlledExecutor, ToolIntegration, orchestration MAF → AgentRuntime → Hermes, mémoire, observabilité et autonomie adaptative.

Il manquait principalement une couche de workflow d'exécution permettant de composer plusieurs capacités dans un ordre contrôlé, avec arrêt sur erreur et garde-fou de risque.

## Implémentation
src/jarvis/execution/workflow.py fournit WorkflowDefinition, ExecutionStep, ExecutionPolicy et WorkflowExecutor.
Les workflows sont séquentiels, utilisent uniquement des capacités enregistrées et peuvent transmettre une sortie précédente via une référence simple de la forme ${step_id}, sans évaluation de code.

## Chaîne
Workflow → ExecutionPolicy → CapabilityRegistry → SecurityControlledExecutor → CapabilityExecutor → handler / ToolIntegration → résultat

Le bloc n'active ni shell arbitraire, ni accès aux secrets, ni écriture GitHub, ni réseau non borné.

## Validation
Les tests couvrent l'exécution séquentielle, la transmission de sortie, le blocage par risque, le refus explicite de permissions et l'approbation humaine.
