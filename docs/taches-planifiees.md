# Tâches planifiées

Une tâche planifiée est une demande que JARVIS envoie sans vous, une fois ou régulièrement (toutes les heures, tous les jours, toutes les semaines). Elle se crée dans l'écran Missions et passe par le même traitement qu'un message du chat. Ses réponses sont enregistrées dans une conversation à part.

## Limites

- JARVIS doit être ouvert à l'heure prévue. Une exécution manquée est rattrapée une seule fois au démarrage suivant, puis la tâche reprend son horaire.
- 10 tâches au plus, une exécution à la fois, une par heure au plus pour chaque tâche.
- Une tâche régulière s'arrête après trois échecs de suite. Elle se reprend à la main.
- Une exécution coupée par la fermeture de JARVIS n'est pas rejouée.

## Permissions

Pendant une tâche planifiée, le terminal, les fichiers, le navigateur et l'exécution de code de Hermes restent fermés, même s'ils sont ouverts pour l'assistant. La recherche web reste disponible, sauf en profil allégé. Les outils de lecture d'un agent personnalisé suivent leurs permissions habituelles : sans permission, une demande attend dans l'écran Sécurité.

Les demandes que Valko prépare lui-même (web, e-mails, fichiers, point du matin) marchent aussi dans une tâche planifiée, même en profil allégé : voir [autonomie-web-mails-fichiers.md](autonomie-web-mails-fichiers.md). Un rangement demandé par une tâche attend votre accord, sauf si vous avez laissé Valko ranger seul. Une tâche ne peut ni valider ni annuler un rangement.

Le modèle est celui du mode automatique. S'il existe un modèle local déclaré, aucune tâche n'est envoyée à un modèle en ligne.

## API locale

`GET /v1/tasks`, `POST /v1/tasks` (`message`, `first_run_at` avec fuseau horaire, `repeat` : `hourly`, `daily`, `weekly` ou `null`, `agent_id`), `POST /v1/tasks/{id}/pause`, `POST /v1/tasks/{id}/resume`, `DELETE /v1/tasks/{id}`. Les tâches sont enregistrées dans `scheduled-requests.sqlite3`, dans le dossier de données. Chaque exécution figure dans le journal d'audit sous `automation.execute`.
