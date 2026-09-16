# Phase 11.5 — Exécution contrôlée

## Statut

**Validée.**

## Objectif

Introduire la frontière d'exécution effective d'une évolution sans mélanger planification, décision et application.

## Principe

```text
EvolutionDecisionRecord
        │
        ▼
EvolutionExecutor
        │
        ├── décision autorisée ?
        ├── contrôle gouvernance / autorisation ?
        ├── validations déclarées réussies ?
        │
        └── application explicite
                 │
                 ▼
          résultat d'exécution
```

## Politique d'exécution

- `proceed` peut atteindre le handler d'application uniquement après réussite du contrôle de gouvernance et de toutes les validations fournies.
- `defer`, `review_required` et `reject` bloquent l'application.
- Un contrôle de gouvernance refusé bloque l'application.
- Une absence de validation bloque l'application.
- L'application est exécutée une seule fois par appel de l'exécuteur.

## Frontières de sécurité

11.5 :

- n'accorde aucune permission ;
- dépend d'un contrôle explicite fourni par la couche de permissions/autonomie/gouvernance ;
- ne contourne pas l'autonomie ou la gouvernance ;
- n'effectue aucun retry implicite ;
- ne déclenche aucun rollback implicite ;
- ne choisit pas lui-même les changements à appliquer ;
- délègue la mutation effective au handler `apply` explicitement fourni.

Le retour arrière reste décrit par le plan/stratégie et doit être géré par une étape gouvernée appropriée en cas de besoin.

## Résultats

`EvolutionExecutionResult` distingue :

- `executed` — application effectuée ;
- `blocked` — décision ou contrôle insuffisant pour appliquer ;
- `failed_validation` — une ou plusieurs validations n'ont pas réussi.

## Validation

`tests/test_evolution_execution.py` vérifie :

- l'application après contrôle et validations réussis ;
- le blocage lorsque le contrôle de gouvernance refuse ;
- le blocage en cas de validation échouée ;
- le blocage des décisions `defer`, `review_required` et `reject` ;
- le blocage lorsqu'aucune validation n'est fournie.

La CI GitHub reste le critère final de validation.
