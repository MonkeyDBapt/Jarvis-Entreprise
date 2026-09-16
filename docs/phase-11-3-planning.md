# Phase 11.3 — Planification

## Statut

**Validée.**

## Objectif

Transformer un besoin d'évolution détecté en un plan explicite et contrôlable avant toute décision d'acceptation ou toute application de changement.

## Périmètre

La planification couvre :

1. l'objectif ;
2. l'analyse du besoin ;
3. l'impact attendu ;
4. les domaines affectés et contraintes de compatibilité ;
5. les dépendances ;
6. les changements prévus ;
7. les risques et leurs mitigations ;
8. les validations nécessaires ;
9. la stratégie de retour arrière.

## Architecture

```text
EvolutionNeed
      │
      ▼
EvolutionPlanner
      │
      ▼
EvolutionPlan
 ├── objectif
 ├── analyse
 ├── impact
 ├── dépendances
 ├── changements
 ├── risques / mitigations
 ├── validations
 └── rollback
```

Le plan est **déclaratif et inerte**. Il ne peut ni accepter, ni appliquer, ni exécuter une évolution. L'application reste réservée aux étapes ultérieures de la Phase 11 et doit continuer à respecter les couches de permissions, vérification et résilience déjà consolidées.

## Contrats

- `EvolutionImpact` décrit l'impact et les contraintes de compatibilité.
- `EvolutionRisk` décrit un risque, son niveau et sa mitigation.
- `EvolutionPlanningInput` regroupe les informations nécessaires à la planification.
- `EvolutionPlan` matérialise le plan complet.
- `EvolutionPlanner` construit le plan à partir d'un `EvolutionNeed` sans mutation du système.

## Validation

Les tests de `tests/test_evolution_planning.py` vérifient notamment :

- la conservation de l'identité du besoin source ;
- la matérialisation de l'impact, des dépendances et des risques ;
- la présence des validations et du rollback ;
- le caractère inerte du plan ;
- le rejet d'un plan incomplet.

La validation CI doit rester le critère final de clôture de l'étape.
