# Phase 11.7 — Versionnement / rollback

## Objectif

Fournir à l'évolution contrôlée un mécanisme explicite permettant de :

- identifier une version restaurable ;
- conserver sa filiation et son empreinte d'état ;
- refuser une version inconnue ou déjà courante ;
- imposer les contrôles de gouvernance avant restauration ;
- imposer la validation de la cible avant restauration ;
- exécuter la restauration uniquement via un callback explicite ;
- conserver la trace logique de la version remplacée.

## Architecture

```text
EvolutionDecision
      |
      v
ControlledExecution
      |
      v
VersionRegistry
      |
      +--> EvolutionVersion
      |
      +--> control_check
      |
      +--> validation_check
      |
      +--> restore(target)
      |
      v
RollbackResult
```

Le versionnement est volontairement séparé de Git : Git fournit l'historique du code, tandis que `EvolutionVersion` décrit une version logique restaurable du système. La restauration concrète reste fournie par l'appelant et ne peut pas être déclenchée implicitement.

## Garanties

1. Une version possède un identifiant stable et immuable.
2. Une version parente doit être connue avant l'enregistrement d'une nouvelle version.
3. Les identifiants de version sont uniques dans le registre.
4. Une cible inconnue ne peut pas être restaurée.
5. Une cible déjà courante ne déclenche aucune restauration.
6. Le contrôle de gouvernance est obligatoire.
7. La validation de la cible est obligatoire.
8. L'échec d'un contrôle ou d'une validation laisse l'état courant inchangé.
9. Une restauration réussie rend la cible courante et marque l'ancienne version comme `superseded`.
10. Le mécanisme n'accorde aucune permission et n'effectue aucune mutation implicite.

## Validation

Les tests de `tests/test_evolution_versioning.py` couvrent :

- unicité et filiation des versions ;
- cible inconnue ;
- blocage par gouvernance ;
- blocage par validation ;
- rollback réussi ;
- retour sur la version courante sans effet.

La CI doit confirmer la suite complète sur les versions Python supportées avant clôture de l'étape.
