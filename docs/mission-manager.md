# Mission Manager — première fondation persistante

## Statut

Première implémentation isolée sur la branche `feat/durable-mission-manager-2026-11-07`.

Cette brique n'est pas encore branchée au pipeline conversationnel, au démarrage du serveur, à l'interface Web ou au runtime des agents. Elle ne doit donc pas être présentée comme un système de missions opérationnel de bout en bout.

## Responsabilités

Le Mission Manager conserve l'état durable des missions et de leurs étapes. Il ne remplace pas `JarvisOrchestrator`, `AgentCoordinator`, MAF ou Hermes, et n'exécute aucun outil.

- création et consultation d'une mission ;
- étapes ordonnées avec dépendances vérifiées ;
- états explicites et transitions atomiques ;
- historique append-only des événements ;
- bail d'exécution associé à une instance JARVIS ;
- heartbeat et récupération des baux expirés ;
- quarantaine d'une étape dont l'effet externe est incertain ;
- réconciliation explicite avant toute reprise ;
- annulation prudente : une étape en cours n'est jamais considérée comme arrêtée sans preuve.

## Persistance

Le stockage dédié utilise SQLite, séparé de la mémoire conversationnelle :

- `missions` : état et ownership ;
- `mission_steps` : état et checkpoints des étapes ;
- `mission_events` : journal append-only.

Chemin par défaut : `.data/missions.sqlite3`. Le chemin peut être fourni explicitement à `MissionStore`.

Les données JSON sont bornées en taille. Les résultats fournis au store doivent déjà être expurgés de toute donnée sensible par leur appelant ; le store ne prétend pas détecter ou supprimer tous les secrets.

## Règles de reprise

- Une mission expirée sans étape en cours revient à `pending`.
- Une mission expirée avec une étape `running` passe à `waiting_reconciliation`.
- Une étape incertaine n'est jamais rejouée automatiquement.
- La réconciliation actuelle accepte uniquement une décision explicite `completed` ou `failed`.
- Une fois l'étape incertaine confirmée comme terminée, les étapes restantes peuvent être reprises après une nouvelle acquisition de bail.

## Limites actuelles

1. Aucun appel depuis `ProcessingPipeline` ou `JarvisOrchestrator`.
2. Aucun worker séparé ni isolation système.
3. Aucun Capability Broker ou grant de capacité à durée limitée.
4. Aucun service d'approbation humaine/API.
5. Aucun endpoint HTTP ni écran de suivi des missions.
6. Aucun démarrage automatique du gestionnaire dans l'application.
7. La CI est nécessaire pour valider les tests sur les versions Python prises en charge ; la recette PC Windows reste distincte.

## Étape suivante

Intégrer cette brique au runtime applicatif avec un cycle de vie unique par processus, exposer des consultations sécurisées et relier la création de mission au plan validé de JARVIS. L'intégration doit préserver les registres existants et ne doit pas transformer le Mission Manager en second orchestrateur.
