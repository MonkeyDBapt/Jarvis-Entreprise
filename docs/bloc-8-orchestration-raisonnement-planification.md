# Bloc 8 — Orchestration / Raisonnement / Planification

## Statut
Implémentation intégrée et soumise à validation CI.

## Cycle
Objectif → analyse → planification → décomposition → sélection des ressources → orchestration → exécution → vérification → résultat.

## Architecture
- Planner: contrat découplé du runtime.
- RuntimePlanner: demande un plan JSON au runtime et applique un repli déterministe.
- RuleBasedPlanner: plan sûr par défaut et plans déclaratifs issus du contexte de tâche.
- ResourceResolver: sélectionne un agent actif par étape via AgentCoordinator.
- MAF: exécute chaque étape.
- OrchestrationVerifier: vérifie chaque sortie avant de poursuivre.
- Les étapes peuvent déclarer une capacité enregistrée avec un payload JSON borné ; le planificateur reçoit la liste réelle des capacités disponibles.

## Contrôle
Le plan n'accorde aucun droit supplémentaire. Les permissions, l'autonomie et la supervision restent appliquées par les couches existantes. Une étape de capacité passe par `execute_capability` et la frontière de sécurité existante ; une action non prise en charge est refusée. Le champ `resource` fourni par le plan n'est jamais une autorisation.

## Intégration
Le ProcessingPipeline transmet le choix explicite de planification lorsqu'il est fourni ; sinon, il laisse `planning=None` afin que le cœur décisionnel choisisse le mode adapté. Les appels directs à JarvisOrchestrator restent rétrocompatibles avec `planning=False`.

## Validation
Tests unitaires dédiés au cycle planifier → affecter → exécuter → vérifier, ainsi que les tests existants du dépôt. La clôture du bloc dépend de la réussite de la CI.

## Limites
La parallélisation et les workflows dynamiques multi-agents ne sont pas activés par défaut. MAF supporte les graphes d'exécuteurs et la concurrence, mais JARVIS ne l'active que lorsqu'un cas d'usage le justifie.