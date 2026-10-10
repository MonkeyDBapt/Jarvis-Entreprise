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

## Cycle de vie et validation

- Les doublons strictement identiques ne créent pas de nouvelle entrée lorsqu'ils partagent utilisateur, projet, catégorie et niveau de sensibilité.
- Une mise à jour explicite conserve l'identifiant et la date de création, actualise la date de modification et refuse les changements de propriétaire ou de projet.
- Les informations distinctes ou placées dans un autre périmètre restent séparées ; aucune fusion sémantique automatique n'est effectuée.
- Une restauration explicite retire une date d'expiration déjà dépassée (ou un état explicitement expiré) afin que la mémoire redevienne récupérable ; une date d'expiration future est conservée.
- Les tests dédiés sont dans `tests/test_user_context_memory.py` et `tests/test_memory_lifecycle.py`. La CI GitHub Actions doit confirmer leur réussite sur les versions Python prises en charge avant fusion.

- La déduplication ne considère que les mémoires actives et non expirées : une entrée archivée ou expirée ne doit pas empêcher l'enregistrement d'une nouvelle entrée active identique.
- La recherche du contexte utilisateur filtre elle-même les mémoires archivées ou expirées, même si un récupérateur personnalisé les retourne ; la sécurité du cycle de vie ne dépend donc pas uniquement du backend de recherche.
