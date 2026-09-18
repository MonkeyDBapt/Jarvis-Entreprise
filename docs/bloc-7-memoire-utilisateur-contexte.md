# Bloc 7 — Mémoire utilisateur / Contexte

## Objectif

Le bloc ajoute une mémoire explicitement dédiée au contexte utilisateur sans mélanger ce contexte avec la mémoire opérationnelle de session.

## Modèle

Les catégories supportées sont :

- profile — informations utilisateur explicitement enregistrées ;
- preference — préférences explicitement enregistrées ;
- project — contexte d'un projet utilisateur ;
- conversation — contexte utilisateur de conversation à plus longue portée.

Chaque entrée porte un user_id et peut porter un project_id. La portée de récupération est donc strictement user:{user_id} ou user:{user_id}:project:{project_id}.

## Contrôles

- aucune extraction automatique de mémoire utilisateur ;
- écriture explicite via UserContextItem ;
- séparation stricte par utilisateur et projet ;
- suppression autorisée uniquement pour le propriétaire de la mémoire ;
- contenu marqué sensible refusé par défaut et soumis à une autorisation explicite ;
- contexte injecté dans une limite de caractères et de résultats ;
- stockage conservé derrière les contrats MemoryStore / MemoryRetriever existants.

## Intégration

InterfaceInput et InterfaceOutput exposent maintenant user_id et project_id. Le pipeline combine le contexte utilisateur pertinent avec la mémoire opérationnelle de session avant injection dans l'orchestrateur.

Le bloc ne remplace pas la Phase 5 : il exploite ses contrats et son stockage existants pour ajouter une couche de contexte utilisateur spécialisée.

## Limites volontairement conservées

- pas d'inférence automatique de préférences ;
- pas de stockage automatique de données sensibles ;
- pas de vector database ou d'embeddings supplémentaires ;
- pas de synchronisation externe ;
- pas de mémoire globale partagée entre utilisateurs.

## Validation

Tests dédiés : tests/test_user_context_memory.py.

La validation GitHub Actions reste la source finale de validation multi-version. Aucun résultat CI n'était disponible pour le commit de consolidation au moment de la clôture du bloc ; le test local n'a pas pu être exécuté depuis cet environnement faute d'accès réseau au dépôt.