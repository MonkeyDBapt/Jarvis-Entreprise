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

L'API loopback expose `GET /v1/missions`, `GET /v1/missions/{id}`, `GET /v1/missions/{id}/events`, `POST /v1/missions/{id}/cancel` et `POST /v1/missions/{id}/resume`. La reprise est une action explicite locale, jamais déclenchée automatiquement au démarrage. L'annulation s'applique à une mission en attente ou en cours. Pour une mission en cours, JARVIS demande l'arrêt à la requête qui l'exécute, attend la fin réelle du travail, puis marque la mission `cancelled` et ses étapes restantes `cancelled`. Une étape de capacité dont le résultat n'a pas été enregistré passe à `needs_reconciliation`, car elle a pu agir. L'arrêt n'annule pas ce qu'un outil a déjà fait. Une mission exécutée par un autre processus est refusée.

## Données conservées

Base locale : `.data/missions.sqlite3`. Sur les systèmes POSIX, le fichier de base reçoit des permissions `0600` à sa création.

Le store conserve l'objectif, les prompts des étapes, les dépendances, les statuts, les événements et un extrait borné des résultats. Ces données peuvent contenir des informations privées fournies dans une demande. Elles restent sur la machine tant que le répertoire de données local n'est pas synchronisé ou sauvegardé ailleurs. Elles ne sont pas chiffrées par cette brique ; les protections d'accès au fichier et la politique de rétention doivent être vérifiées avant une utilisation avec des données très sensibles.

Les objectifs et prompts sont tronqués aux limites du store ; les extraits de résultats sont limités à 4 000 caractères. Les secrets ne doivent pas être placés dans les prompts ou les métadonnées de mission.

## Récupération et reprise explicite

Au démarrage de l'API, les baux expirés sont récupérés sans exécuter de travail. Une étape interrompue revient à `pending` uniquement si `replay_safe=true`. Toute étape non déclarée sûre passe à `needs_reconciliation`; la mission reste bloquée jusqu'à une décision explicite de réconciliation.

La reprise s'effectue par `POST /v1/missions/{id}/resume`, réservé aux requêtes loopback de même origine. Avant de prendre le bail, JARVIS vérifie que la mission est en attente, que chaque étape restante est explicitement rejouable, que son agent est toujours enregistré et actif, que l'étape ne porte aucune capacité externe et que le contexte d'autorisation peut être réévalué. Les étapes sont ensuite exécutées séquentiellement dans l'ordre persisté, en conservant les résultats des étapes terminées et en vérifiant chaque nouvelle sortie avant de l'enregistrer. Si une tentative s'interrompt pendant une étape modèle sûre, son bail est libéré et l'étape revient à `pending` pour une nouvelle reprise explicite ; une transition terminale ou une perte du bail n'est jamais écrasée.

Les étapes avec capacité, les étapes dont l'agent n'est plus disponible, les étapes non explicitement sûres et les contextes d'autonomie ou de sélection de modèle non persistés ne sont pas rejoués. Elles nécessitent une réconciliation ou une nouvelle planification. Le contexte de session conversationnelle n'est pas restauré afin d'éviter d'ajouter silencieusement des messages en double à une session existante. La sélection automatique du modèle peut être recalculée à partir de la configuration courante. Une reprise explicite peut relancer un appel au fournisseur de modèle et donc entraîner une nouvelle consommation ou facturation ; l'action de reprise reste volontairement déclenchée par l'utilisateur.

## Limites restantes

- Les étapes incertaines restent bloquées jusqu'à une réconciliation explicite.
- Les permissions et grants de capacités ne sont pas persistés ; les contrôles d'autorisation sont réévalués à la reprise et les étapes de capacité ne sont jamais rejouées.
- Les missions ne déclenchent pas encore des agents isolés dans des processus séparés.
- La reprise est explicite et locale ; aucun worker autonome ne reprend des missions sans intervention de l'utilisateur.

## Validation attendue

La CI doit couvrir la création du conteneur, le partage du service de missions entre orchestrateurs isolés, la persistance SQLite, le suivi d'une mission planifiée complète et la suite existante Python/Windows/Hermes.
