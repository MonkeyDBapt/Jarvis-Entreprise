# Phase 15.7 — Scénarios utilisateur

## Objectif

Valider le premier JARVIS opérationnel du point de vue d'un utilisateur, sur des parcours représentatifs et déterministes, sans introduire de nouvelle architecture.

## Scénarios couverts

### 1. Nouvelle requête

Une requête utilisateur valide traverse l'interface, la session, la pipeline, l'agent opérationnel, l'orchestrateur, le runtime simulé, la capacité `response` et la mémoire opérationnelle, puis produit une `InterfaceOutput` réussie.

### 2. Requête de suivi avec mémoire

Deux requêtes dans la même session permettent de vérifier que le contexte précédemment mémorisé est réinjecté dans la seconde requête.

### 3. Isolation des sessions

Une requête enregistrée dans une session ne doit pas apparaître dans le contexte d'une autre session.

### 4. Entrée utilisateur invalide

Une entrée vide ou composée uniquement d'espaces doit être rejetée proprement et produire une sortie d'erreur contrôlée, sans exécution du runtime.

## Validation technique

Les scénarios sont automatisés dans `tests/test_phase_15_7_scenarios.py` avec un runtime simulé. Cela rend la validation indépendante d'un fournisseur LLM externe et déterministe dans la CI.

Les scénarios vérifient notamment :

- succès du parcours opérationnel ;
- transmission du modèle ;
- exécution du premier agent ;
- injection de mémoire dans une session existante ;
- isolation entre sessions ;
- rejet contrôlé d'une entrée invalide.

Le scénario mémoire a été aligné avec la formulation réellement produite par le mécanisme de récupération dans le correctif `d165937c08a892cdddd67084e65c4049acd4c9f1`.

La validation GitHub Actions du commit correctif et de la consolidation de Phase 15 est réussie sur Python 3.10, 3.11, 3.12, 3.13 et 3.14.

## Limites

Cette étape ne valide pas la qualité sémantique d'un LLM réel. Elle valide le comportement système observable du premier parcours utilisateur. Les tests avec fournisseur réel restent hors périmètre de la CI conformément aux limites de la Phase 15.

## Statut

**Phase 15.7 — VALIDÉE.**
