# Mission Manager — état et intégration actuels

## Rôle

Le Mission Manager conserve l'état durable des missions et de leurs étapes. Il complète le cœur décisionnel et l'orchestrateur JARVIS ; il ne constitue pas un second moteur de décision et ne remplace ni AgentCoordinator, ni MAF, ni Hermes.

## Persistance et cycle de vie

- Stockage SQLite dédié, séparé de la mémoire conversationnelle.
- Fichier par défaut : `.data/missions.sqlite3`, sous le répertoire de données runtime.
- Tables distinctes pour missions, étapes et événements.
- Transitions d'état explicites et historisées.
- Dépendances d'étapes et mises à jour transactionnelles.
- Bail d'exécution par instance, heartbeat et récupération prudente des baux expirés.
- Mise en attente de réconciliation lorsqu'une étape en cours a un effet externe incertain.
- Aucune reprise automatique d'une action externe dont le résultat est inconnu.

Les données persistées doivent être bornées et les résultats contenant des données sensibles doivent être expurgés par l'appelant avant stockage.

## Branchement dans le runtime

Le service runtime initialise le Mission Manager à la première utilisation explicite et ferme son stockage lors de l'arrêt du service. L'orchestrateur reçoit ce gestionnaire depuis les services runtime et utilise ses transitions pendant l'exécution et la reprise des missions planifiées.

L'API locale expose les opérations de consultation et de gestion des missions, notamment la liste, le détail, les événements, l'annulation et la reprise. Ces routes sont réservées aux requêtes same-origin de la boucle locale ; elles ne constituent pas une API distante ouverte.

## Récupération et sécurité

- Une mission expirée sans étape active peut revenir à l'état en attente.
- Une mission expirée avec une étape en cours nécessite une réconciliation.
- Une étape incertaine n'est pas rejouée automatiquement.
- L'annulation d'une mission ne prouve pas qu'un effet externe déjà déclenché a été annulé.
- Les contrôles de permission et les limites de l'orchestrateur restent applicables aux opérations exécutées.

## Vérifications

La suite de tests du dépôt couvre le stockage, les transitions, les dépendances, les baux, les heartbeats, la récupération, l'annulation et les scénarios d'échec. La CI valide le comportement automatisé sur les versions Python prises en charge et la compatibilité Windows.

La validation CI ne prouve pas à elle seule le comportement du runtime réel sur le PC cible. La recette locale doit notamment vérifier la création du fichier SQLite, le redémarrage, la consultation des missions et les parcours d'annulation/reprise.

## Limites à distinguer

Le Mission Manager apporte la persistance et le suivi du cycle de vie. Il ne garantit pas à lui seul l'idempotence d'un service externe, ne peut pas rendre atomiques les transactions SQLite et les effets distants, et ne doit pas rejouer une action dont le résultat externe est incertain.
