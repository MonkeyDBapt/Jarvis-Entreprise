# Phase 13.4 — Registre des briques spécialisées

## Objectif

Introduire un registre central des définitions de briques spécialisées, cohérent avec les registres déjà utilisés par JARVIS Enterprise pour les agents, capacités et outils.

Le registre référence des objets `SpecializedBrick` déclaratifs. Il ne déclenche aucune exécution, n'installe aucune dépendance et n'accorde aucune permission.

## Contrat

`SpecializedBrickRegistry` fournit :

- `register(brick)` pour enregistrer une brique sous son identifiant stable ;
- `get(brick_id)` pour récupérer une brique connue ;
- `unregister(brick_id)` pour retirer et retourner une brique ;
- `contains(brick_id)` pour tester sa présence ;
- `list_bricks()` pour obtenir les briques dans l'ordre d'enregistrement ;
- `len(registry)` pour connaître le nombre de briques enregistrées.

Un identifiant déjà présent est rejeté par `ValueError`. Un identifiant inconnu produit `KeyError` pour `get` et `unregister`.

## Cohérence avec l'architecture existante

Le registre suit le même modèle que les registres d'agents, capacités et outils : index en mémoire par identifiant stable, indépendant de l'exécution. Il constitue une couche de référence et ne remplace ni les capacités, ni les outils, ni les mécanismes de permissions, de contrôle ou d'autonomie.

## Données de la Phase 13

Les éléments inventoriés en 13.1 et évalués en 13.2 ne sont pas automatiquement enregistrés comme instances actives. La 13.4 établit d'abord le mécanisme de registre ; les enregistrements concrets et leurs adaptateurs relèvent des étapes d'intégration appropriées.

Cette séparation évite de transformer une sélection documentaire en activation technique.

## Validation spécifique

Tests ajoutés dans `tests/test_brick_registry.py` :

- enregistrement et récupération ;
- rejet des identifiants dupliqués ;
- conservation de l'ordre ;
- désenregistrement ;
- gestion des identifiants inconnus.

La CI doit confirmer la compatibilité du registre avec la matrice Python du projet. Aucun changement de dépendance de production n'est nécessaire pour cette étape.

## Critère de sortie

13.4 est considérée comme complète lorsque le registre est implémenté, exporté depuis le cœur, couvert par des tests et cohérent avec les registres existants, sans activation implicite de briques externes.

**Statut : validée.**
