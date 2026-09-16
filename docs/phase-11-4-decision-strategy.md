# Phase 11.4 — Décision / stratégie

## Statut

**Validée.**

## Objectif

Transformer un plan d'évolution explicite en une décision et une stratégie déclaratives, déterministes et contrôlables, sans appliquer la modification.

## Principe

```text
EvolutionPlan
     │
     ▼
EvolutionStrategyEvaluator
     │
     ▼
EvolutionDecisionRecord
     ├── decision
     ├── rationale
     ├── approvals
     ├── validations
     └── rollback
```

La stratégie conserve les domaines impactés et les validations/retour arrière déjà définis par 11.3.

## Politique de décision

- **LOW** → `proceed` : le plan peut passer à l'étape gouvernée suivante ; aucune application n'est effectuée ici.
- **MEDIUM** → `defer` : les validations déclarées doivent être terminées avant de poursuivre.
- **HIGH / CRITICAL** → `review_required` : une revue explicite de la gouvernance de l'évolution est requise.

Cette politique est volontairement conservatrice et déterministe. Elle ne donne aucun droit supplémentaire et ne contourne pas les permissions, l'autonomie, la vérification ou la résilience.

## Frontière de sécurité

11.4 ne :

- modifie aucun composant du système ;
- n'exécute aucun changement ;
- n'accorde aucune permission ;
- ne déclenche aucun rollback ;
- ne transforme pas `proceed` en application automatique.

L'application effective reste une responsabilité d'une étape ultérieure de la Phase 11, avec les contrôles existants.

## Validation

`tests/test_evolution_strategy.py` vérifie :

- la décision déterministe pour les niveaux de risque ;
- l'obligation de revue pour les risques élevés/critiques ;
- la conservation du plan et des domaines affectés ;
- le caractère inerte de la décision.

La CI GitHub reste le critère final de validation de l'étape.
