# Synchronisation du catalogue générique des ressources

Le ResourceCatalog est un index de découverte commun. Il ne remplace pas les registres spécialisés, qui restent les sources de vérité pour leurs domaines.

## Utilisation

Importer synchronize_resource_catalog depuis jarvis.core, puis appeler la fonction avec le catalogue et les registres spécialisés disponibles : modèles, agents, capacités, outils et briques spécialisées.

Chaque registre passé est synchronisé comme un instantané :
- les ressources actuelles sont ajoutées ou remplacées ;
- les ressources retirées du registre sont retirées du catalogue pour ce domaine ;
- les identifiants sont namespacés (model/…, agent/…, capability/…, tool/…, brick/…) pour éviter les collisions ;
- les ressources d'autres domaines, comme service/…, file/… ou environment/…, sont conservées.

Un argument None signifie « ne pas modifier ce domaine ». Un registre vide signifie « synchroniser ce domaine comme vide » et retire ses anciennes entrées du catalogue. L'opération est explicite : aucune synchronisation implicite, exécution d'outil ou attribution de permission ne se produit.

## Données exposées et confidentialité

Le catalogue reçoit uniquement des métadonnées de découverte : identifiant namespacé, nom, description, capacités, type de modèle, étiquette de fournisseur, rôle d'agent, niveau de risque et action de permission connue. Les configurations brutes, URL d'endpoint, credentials, références de secrets et paramètres arbitraires ne sont jamais copiés.

Les ressources désactivées restent visibles avec enabled=false, mais ne sont pas renvoyées par find_capability, qui ne retourne que les ressources activées. Le catalogue n'accorde aucun droit : les permissions restent gérées par le système de sécurité existant.

## Validation

La CI couvre les cinq types de registres, les identifiants namespacés, la répétition sans doublons, la suppression des entrées périmées, la conservation des ressources hors périmètre et l'absence de copie des secrets. Le catalogue reste un instantané : les appelants doivent relancer la synchronisation après toute modification d'un registre.
