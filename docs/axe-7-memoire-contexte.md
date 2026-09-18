# Axe 7 — Mémoire et contexte réels

## Objectif

Rendre la mémoire utilisateur et le contexte réellement exploitables dans les conversations et projets, tout en conservant les frontières de sécurité et de portée existantes.

## État vérifié

- SQLite fournit une persistance locale durable.
- La mémoire opérationnelle est scindée par session.
- La mémoire utilisateur est séparée par `user:{user_id}` et `user:{user_id}:project:{project_id}`.
- Lorsqu'un projet est actif, la récupération combine le contexte du projet et le contexte global de l'utilisateur, sans ouvrir les autres projets.
- Le contexte récupéré est borné par nombre de résultats et taille maximale avant injection.
- Le pipeline combine mémoire opérationnelle et contexte utilisateur avant l'orchestration.
- L'orchestrateur injecte le contexte dans le message transmis au runtime, donc le contexte récupéré atteint effectivement le moteur d'exécution.
- Les écritures utilisateur restent explicites ; aucune extraction automatique n'est introduite.
- La suppression d'une mémoire utilisateur vérifie son propriétaire.
- Le contexte sensible doit maintenant être autorisé explicitement à l'écriture **et** à la récupération ; par défaut il est exclu de la recherche et de l'injection.

## Limites

- La récupération est lexicale et déterministe ; aucun embedding/vector store n'est ajouté dans cet axe.
- La pertinence sémantique reste limitée par le matching lexical.
- Le pipeline ne transforme pas automatiquement chaque échange en mémoire utilisateur durable.
- La séparation d'identité repose sur le `user_id` fourni par la couche d'interface/contrôle ; cette identité ne doit pas être considérée comme une autorisation autonome.

## Tests ajoutés

- séparation utilisateur/projet ;
- filtrage par catégorie ;
- écriture sensible avec autorisation explicite ;
- récupération sensible refusée par défaut puis autorisée explicitement ;
- suppression limitée au propriétaire ;
- limite de taille du contexte ;
- vérification que le contexte récupéré atteint réellement le prompt transmis au runtime.

## Validation CI

La suite GitHub Actions est configurée pour tester Python 3.10 à 3.14 et découvrir `tests/test_*.py`. Les nouveaux tests sont donc inclus automatiquement.

La CI du dernier commit n'est pas encore observable depuis le connecteur au moment de cette consolidation ; aucun succès CI n'est déclaré ici sans résultat vérifiable.
