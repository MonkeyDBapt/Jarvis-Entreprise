# Phase 15.5 — Mémoire opérationnelle

## Objectif

Faire utiliser réellement la mémoire déjà construite par JARVIS dans le premier parcours opérationnel, sans remplacer son architecture de mémoire consolidée en Phase 5.

## Implémentation

La pipeline opérationnelle utilise désormais `OperationalMemory` avec le backend SQLite existant.

Parcours :

```text
Interface
  ↓
Session utilisateur
  ↓
ProcessingPipeline
  ↓
Mémoire opérationnelle
  ├── recherche dans le scope de session
  └── injection du contexte retrouvé
  ↓
JarvisOrchestrator
  ↓
CapabilityExecutor
  ↓
response capability
  ↓
Mémoire opérationnelle
  └── conservation de l'échange
  ↓
InterfaceOutput
```

Les échanges sont stockés comme mémoires `short_term` avec le `session_id` comme scope. Une session ne récupère donc pas les souvenirs d'une autre session.

## Validation

- persistance SQLite ;
- recherche déterministe ;
- isolation par session ;
- réutilisation du souvenir lors d'une requête ultérieure ;
- intégration au `ProcessingPipeline` ;
- conservation du résultat après exécution de la capacité ;
- test automatisé dédié ;
- validation CI sur les versions Python supportées.

## Limites volontaires

Cette étape n'ajoute ni mémoire sémantique, ni embeddings, ni stratégie complexe de consolidation. Elle rend opérationnels les contrats et composants mémoire déjà validés en Phase 5.

## Statut

**Phase 15.5 — VALIDÉE**, après succès de la suite de tests et de la CI.
