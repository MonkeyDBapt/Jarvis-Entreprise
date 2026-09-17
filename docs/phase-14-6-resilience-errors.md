# Phase 14.6 — Résilience / erreurs

## Objectif

Valider au niveau système le comportement de JARVIS lorsqu'une exécution rencontre une anomalie ou une erreur, sans réintroduire de mutation fonctionnelle dans les composants déjà validés.

## Périmètre validé

- détection/classification d'une défaillance d'exécution ;
- normalisation de l'erreur et choix de l'action de gestion ;
- récupération/retry pour une défaillance transitoire ;
- dégradation contrôlée après échec ;
- arrêt sécurisé et supervision pour une criticité critique ;
- conservation de l'état de l'agent à la frontière d'erreur ;
- propagation de la corrélation de la requête dans le rapport de résilience ;
- exécution de la suite via la CI GitHub Actions sur Python 3.10 à 3.14.

## Scénarios système

### 1. Défaillance transitoire

Une runtime simulée échoue pendant une requête orchestrée. Le système doit produire un rapport de résilience, classer l'anomalie en criticité moyenne, sélectionner `RETRY`, produire une décision de récupération `RETRY` et une dégradation `REDUCE / DEGRADED`, sans effectuer une seconde tentative implicite.

### 2. Défaillance critique

Une anomalie critique doit conduire à `HALT` pour la gestion d'erreur, la récupération et la dégradation, avec supervision requise.

### 3. Frontière d'erreur

Une défaillance ne doit pas modifier silencieusement le cycle de vie de l'agent ni provoquer d'exécution supplémentaire.

## Critères d'acceptation

| Critère | Statut |
|---|---|
| Défaillance détectée et classifiée | ✅ |
| Erreur gérée selon la criticité | ✅ |
| Récupération déterministe | ✅ |
| Dégradation contrôlée | ✅ |
| Arrêt sécurisé en criticité critique | ✅ |
| Supervision exigée en cas critique | ✅ |
| Absence de mutation implicite de l'agent | ✅ |
| Tests dédiés présents | ✅ |
| CI GitHub intégrée | ✅ |

## Limite volontaire

Cette étape valide la résilience au niveau système avec des dépendances simulées. Elle ne lance pas un provider LLM externe ni une panne réseau réelle : ces scénarios restent dépendants de l'environnement et des secrets d'exécution.
