# Phase 14.5 — Permissions / autonomie / sécurité

## Objectif

Valider au niveau système que les contrôles de permission, d'autonomie et de sécurité restent cohérents lorsqu'une capacité est réellement exécutable.

## Parcours validé

```text
Agent
  ↓
Permission / autorisation
  ↓
Autonomie
  ↓
Contrôle de sécurité
  ↓
Affectation de capacité
  ↓
Exécution
```

## Critères

- Une autorisation exacte permet le parcours lorsqu'une règle de sécurité explicite est présente.
- Une absence d'autorisation reste refusée par défaut.
- Une autonomie `BOUNDED` permet l'action sans approbation humaine, mais ne crée aucune permission.
- Une autonomie `SUPERVISED` conserve l'exigence d'approbation même lorsque la permission et la sécurité autorisent l'opération.
- La révocation d'une règle de sécurité bloque immédiatement l'exécution.
- Une capacité non affectée reste non exécutable indépendamment de l'autonomie.

## Validation

La couverture est portée par `tests/test_permissions_autonomy_security_system.py`.

La CI du dépôt exécute cette suite avec l'ensemble des tests sur Python 3.10, 3.11, 3.12, 3.13 et 3.14.

## Conclusion

L'étape 14.5 est validée lorsque la CI du commit contenant ces tests est verte sur les cinq versions Python.
