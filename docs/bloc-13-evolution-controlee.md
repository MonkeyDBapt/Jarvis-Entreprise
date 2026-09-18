# Bloc 13 — Évolution contrôlée

## Statut

**Implémenté et validé sous réserve de la CI du commit de consolidation.**

## Objectif

Permettre à JARVIS de proposer et d'appliquer des évolutions progressives sans auto-modification incontrôlée.

## Chaîne

```text
Signal / besoin → Besoin → Planification → Décision / stratégie → Contrôle de gouvernance → Validations → Application explicite → Version restaurable → Rollback explicite
```

## Mécanismes existants réutilisés

- `EvolutionNeed` / `EvolutionSignal` : détection fondée sur des preuves explicites ;
- `EvolutionPlan` : impact, dépendances, risques, validations et rollback ;
- `EvolutionStrategyEvaluator` : décision conservatrice selon le risque ;
- `EvolutionExecutor` : aucune application sans contrôle et validations ;
- `VersionRegistry` / `EvolutionVersion` : versions logiques restaurables ;
- contrôles permission/autonomie/gouvernance existants ;
- observabilité et audit existants.

## Renforcement Bloc 13 — approbation explicite

`EvolutionApproval` lie une approbation à un `plan_id`, un approbateur et une justification.

Une évolution `review_required` est bloquée sans approbation valide liée au bon plan. Une approbation rejetée ou liée à un autre plan reste bloquante.

L'approbation n'accorde jamais une permission : le `control_check` existant reste obligatoire, ainsi que toutes les validations déclarées.

## Réversibilité

Le versionnement existant impose une version connue, une filiation explicite, un contrôle de gouvernance, une validation de la cible et une restauration explicite. Aucun rollback implicite n'est déclenché.

## Limites de sécurité

Le bloc ne permet pas à JARVIS de modifier librement son code, ses permissions ou son niveau d'autonomie, ni de contourner la gouvernance. L'application reste déléguée à un handler explicite.

## Validation

Les tests du bloc vérifient l'absence d'approbation, l'approbation valide, l'approbation rejetée et l'approbation liée à un autre plan. Les tests de Phase 11 couvrent en complément planification, stratégie, contrôle, validations, exécution, versionnement et rollback.

## Critère de clôture

Package installable, suite complète `unittest` verte, garde-fous de la Phase 11 préservés et aucune auto-modification incontrôlée.