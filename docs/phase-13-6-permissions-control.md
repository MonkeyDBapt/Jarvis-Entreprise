# Phase 13.6 — Permissions / contrôle

## Objectif

Encadrer l'exécution des briques spécialisées avec les mécanismes de permission, d'autonomie et de contrôle déjà validés par JARVIS Enterprise.

## Principe

Une brique enregistrée et adaptée n'est pas automatiquement exécutable.

```text
SpecializedBrick
      │
      ▼
SpecializedBrickIntegration
      │
      ▼
AuthorizationEvaluator
      │
      ▼
ControlEvaluator
      │
      ├── DENIED ───────────────► blocage
      ├── APPROVAL_REQUIRED ────► blocage jusqu'au contrôle humain
      ├── SUPERVISED ───────────► blocage jusqu'au contrôle humain
      └── AUTONOMOUS ───────────► SpecializedBrickIntegration.execute()
```

`SpecializedBrickControl` réutilise les contrats existants au lieu de créer une seconde politique de sécurité :

- `PermissionAssignmentRegistry` pour les autorisations explicites et scopées ;
- `AuthorizationEvaluator` avec refus par défaut ;
- `AutonomyPolicy` pour le niveau d'autonomie ;
- `ControlEvaluator` pour combiner autorisation et contrôle humain ;
- `SpecializedBrickIntegration` comme frontière d'exécution.

## Ressource autorisée

Une exécution de capacité spécialisée utilise une ressource déterministe :

`brick:<brick_id>:capability:<capability_id>`

avec le périmètre :

`brick:<brick_id>`.

Aucun wildcard, héritage implicite, escalade ou autorisation par simple présence dans le registre n'est introduit.

## Règles de contrôle

1. Une brique inconnue est rejetée.
2. Une capacité non déclarée par la brique est rejetée par l'intégration.
3. Une permission absente est refusée.
4. Une permission valide sans politique d'autonomie ne rend pas l'action autonome : un contrôle humain est requis.
5. Une autonomie `SUPERVISED` reste soumise au contrôle humain.
6. Seule une autorisation valide associée à une autonomie permettant l'action sans approbation (`BOUNDED` ou `DELEGATED`) permet l'exécution directe.
7. Le contrôle n'accorde jamais lui-même une permission ; il applique les décisions des couches existantes.

## Validation

Les tests dédiés couvrent :

- autorisation + autonomie autonome ;
- refus sans permission ;
- contrôle humain requis lorsque l'autonomie est absente ;
- blocage d'une exécution supervisée ;
- exécution autonome autorisée.

La CI du dépôt reste l'autorité de validation et couvre Python 3.10 à 3.14 ainsi que l'ensemble de la suite `unittest`.

## Statut

**13.6 — Permissions / contrôle : validée.**

Validation CI finale : run `#423`, cinq matrices Python (3.10 à 3.14), toutes terminées avec succès.
