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

## API de découverte en lecture seule

L'endpoint local `GET /v1/resources` renvoie un instantané trié par identifiant avec `id`, `kind`, `name`, `description`, `capabilities`, `constraints`, `metadata` et `enabled`. Il reconstruit le catalogue à chaque requête : les changements du registre local de modèles sont donc visibles à la requête suivante.

Le snapshot expose les modèles déclarés, l'agent opérationnel JARVIS, les capacités intégrées et les outils par défaut. Depuis la fusion de la PR #98, l'API charge également les définitions activées des agents personnalisés et des outils personnalisés configurés avant la synchronisation. Les métadonnées de configuration privée et les secrets ne sont pas sérialisés. Cette route reste strictement en lecture seule : elle n'exécute aucun outil et ne modifie aucune permission.

**Limite actuelle :** cette intégration rend visibles les définitions personnalisées configurées, mais elle ne constitue pas un inventaire transactionnel de toutes les instances runtime ni un système de grants persistants. Le catalogue ne doit pas être traité comme une autorité d'exécution ou d'autorisation.


## Outils ajoutés dynamiquement au runtime

Un adaptateur déjà implémenté et revu peut être enregistré en mémoire via `JarvisOrchestrator.install_tool(tool, adapter)`. Son descripteur est ajouté au catalogue de l'orchestrateur et sa capacité est enregistrée sans affectation ni permission automatique. Cette inscription dynamique n'est pas un manifeste persistant : elle est reconstruite par le code qui initialise le runtime et ne doit pas être confondue avec l'inventaire descriptif persistant exposé par `GET /v1/resources`.

## Registre persistant de métadonnées personnalisées

L'API peut aussi exposer des ressources descriptives fournies par l'utilisateur dans `.data/resources.json`. Le chemin peut être remplacé par la variable `JARVIS_CUSTOM_RESOURCES_CONFIG`. Le fichier est facultatif : son absence ne crée aucun fichier et ne modifie pas le fonctionnement du runtime.

Exemple minimal :

```json
{
  "version": 1,
  "resources": [
    {
      "id": "custom/calendar",
      "kind": "service",
      "name": "Calendrier local",
      "description": "Métadonnées de découverte du calendrier",
      "capabilities": ["calendar.read"],
      "enabled": true
    }
  ]
}
```

Les identifiants doivent commencer par `custom/`. Les types autorisés sont `service`, `file`, `memory`, `internet`, `environment` et `other`. Les espaces réservés aux modèles, agents, capacités et outils restent gérés par leurs registres spécialisés.

Le schéma est volontairement strict : aucune URL, configuration arbitraire, référence de secret, credential ou code exécutable n'est accepté. La taille du fichier est limitée à 1 Mio, à 500 ressources, 32 capacités par ressource, 120 caractères pour le nom et 500 pour la description. Les entrées sont uniquement descriptives : les enregistrer ne lance aucun service, ne rend pas un outil exécutable et n'accorde aucune permission.

La CI vérifie la validation du schéma, les limites, les doublons, les identifiants sûrs et l'intégration dans `GET /v1/resources`. Le fichier réel de l'utilisateur n'est pas modifié par les tests.
