# Intégration du Mission Manager au runtime

## Objectif

Le Mission Manager devient un service détenu par le runtime du processus. Il suit les exécutions planifiées de JARVIS sans remplacer le moteur décisionnel, l'orchestrateur MAF, l'AgentCoordinator ou les contrôles de capacités.

## Cycle de vie

Au démarrage de l'API locale :

1. le conteneur de services est créé ;
2. l'API initialise explicitement le Mission Manager, qui ouvre le store SQLite dédié ;
3. avant de servir les requêtes, le Mission Manager récupère les baux expirés des anciennes instances ;
4. il crée les orchestrateurs de requête en leur injectant le même Mission Manager ;
5. à l'arrêt du serveur, le conteneur ferme le store.

Chaque requête conserve son propre orchestrateur et son propre workflow MAF. Seul le service de missions est partagé.

## Exécution planifiée

Quand le moteur décisionnel choisit le mode planifié :

1. JARVIS prépare et résout le plan à partir des agents enregistrés, des affectations et des capacités autorisées ;
2. le Mission Manager enregistre la mission et ses étapes ;
3. une instance runtime acquiert un bail ;
4. chaque étape passe à `running` avant son exécution ;
5. une étape vérifiée est enregistrée comme terminée ;
6. une étape dont la vérification échoue est mise en révision avant la révision du plan ;
7. la mission est terminée lorsque toutes les étapes sont terminées.

Un heartbeat renouvelle le bail pendant les opérations longues. En cas d'erreur pendant une étape, les opérations en cours sont mises en attente de réconciliation plutôt que rejouées automatiquement.

## Consultation locale

L'API loopback expose `GET /v1/missions`, `GET /v1/missions/{id}`, `GET /v1/missions/{id}/events` et `POST /v1/missions/{id}/cancel`. L'interface Web affiche l'historique des missions et permet de demander leur annulation. L'annulation est autorisée uniquement pour une mission en attente. Une mission active est refusée tant qu'un mécanisme d'arrêt coopératif ne permet pas de confirmer l'interruption réelle de ses actions.

## Données conservées

Base locale : `.data/missions.sqlite3`. Sur les systèmes POSIX, le fichier de base reçoit des permissions `0600` à sa création.

Le store conserve l'objectif, les prompts des étapes, les dépendances, les statuts, les événements et un extrait borné des résultats. Ces données peuvent contenir des informations privées fournies dans une demande. Elles restent sur la machine tant que le répertoire de données local n'est pas synchronisé ou sauvegardé ailleurs. Elles ne sont pas chiffrées par cette brique ; les protections d'accès au fichier et la politique de rétention doivent être vérifiées avant une utilisation avec des données très sensibles.

Les objectifs et prompts sont tronqués aux limites du store ; les extraits de résultats sont limités à 4 000 caractères. Les secrets ne doivent pas être placés dans les prompts ou les métadonnées de mission.

## Limites restantes

- La récupération des baux est exécutée au démarrage de l'API. Une étape en cours n'est remise en attente que si son indicateur replay_safe a été explicitement défini à true ; les autres étapes restent bloquées pour réconciliation. Cette récupération ne lance pas elle-même les étapes. Il n'existe pas encore de worker capable de reconstruire le contexte d'exécution complet et de reprendre automatiquement une mission persistée.
- Les étapes incertaines sont bloquées jusqu'à une réconciliation explicite.
- Les permissions et grants de capacités ne sont pas persistés par cette intégration.
- Les missions ne déclenchent pas encore des agents isolés dans des processus séparés.

## Validation attendue

La CI doit couvrir la création du conteneur, le partage du service de missions entre orchestrateurs isolés, la persistance SQLite, le suivi d'une mission planifiée complète et la suite existante Python/Windows/Hermes.
