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

## Exécution parallèle bornée (opt-in)

Les plans peuvent désormais exécuter en parallèle les étapes indépendantes lorsqu'une tâche déclare explicitement `metadata["parallel"] = true`. Le plafond est configurable par tâche entre 2 et 4 exécutions simultanées (défaut 3). Les dépendances bloquent l'étape tant que ses prérequis ne sont pas terminés. Les résultats sont consolidés dans l'ordre du plan et chaque étape conserve sa vérification.

Le parallélisme reste désactivé par défaut. Chaque exécution utilise une instance MAF isolée, car une instance de workflow ne permet pas plusieurs exécutions concurrentes. Si plusieurs étapes d'une même vague échouent à la vérification, le plan échoue explicitement plutôt que de tenter une révision ambiguë. La CI de la PR #71 a validé cette implémentation sur Python 3.10–3.14, Windows et le smoke test Hermes. Cela ne remplace pas un test sur le PC cible.

## Limites volontairement conservées

La coordination parallèle n'est activée que pour les tâches qui la demandent explicitement. La répartition automatique n'invente pas d'agents spécialisés : les agents disponibles et leurs capacités/permissions restent la source de vérité. Les exécutions parallèles avec effets externes doivent être autorisées et évaluées séparément selon leur risque.
