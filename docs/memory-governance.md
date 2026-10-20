# Gouvernance de la mémoire utilisateur

Les commandes d'export et de suppression complète sont réservées à l'API liée à une adresse loopback. Elles concernent uniquement les entrées de mémoire dont `context_domain=user` et dont `user_id` correspond exactement au profil demandé. Elles ne suppriment pas l'historique des conversations ni la mémoire opérationnelle de JARVIS.

## Export JSON

Depuis l'interface Web, renseigne l'identifiant du profil puis utilise **Exporter le profil JSON**. L'export inclut toutes les mémoires non sensibles de ce profil, y compris celles qui sont archivées ou expirées, et tous ses projets. Les données sensibles sont exclues.

Endpoint local :

```http
GET /v1/memories/export?user_id=local-user
```

## Suppression d'un projet

Le bouton **Effacer ce projet** supprime uniquement les mémoires du projet courant. Les mémoires du profil global et les autres projets sont conservés.

```http
DELETE /v1/memories?user_id=local-user&project_id=project-1&confirm=true&scope=project
```

## Suppression complète du profil

Le bouton **Effacer tout le profil** supprime les mémoires globales et celles de tous les projets de l'identifiant utilisateur. L'interface demande une confirmation explicite ; l'API exige également `confirm=true`. La suppression est irréversible. L'API exige explicitement `scope=profile` ou `scope=project` pour éviter toute ambiguïté.

```http
DELETE /v1/memories?user_id=local-user&confirm=true&scope=profile
```

Les deux routes de suppression renvoient le nombre d'entrées supprimées. Les mémoires archivées et expirées sont incluses afin d'éviter une suppression incomplète. Les contrôles de portée empêchent de supprimer les entrées d'un autre identifiant utilisateur.

## Limites

- L'identifiant utilisateur est un espace logique local, pas un système d'authentification multi-utilisateur.
- Les routes de gestion mémoire sont refusées si l'API n'est pas liée à `127.0.0.1`, `localhost` ou `::1`.
- L'export et la suppression ne couvrent pas l'historique des sessions, les fichiers externes ou les sauvegardes de la base de données.
- La suppression ne doit être considérée comme validée qu'après un test sur la base locale réelle et vérification de la portée choisie.

## Rétention configurable (opt-in)

Par défaut, aucune durée de rétention n'est appliquée automatiquement. Pour activer une expiration par catégorie, définis une ou plusieurs variables d'environnement **avant de démarrer JARVIS** :

```powershell
$env:JARVIS_MEMORY_RETENTION_DAYS_PROFILE = "365"
$env:JARVIS_MEMORY_RETENTION_DAYS_PREFERENCE = "730"
$env:JARVIS_MEMORY_RETENTION_DAYS_PROJECT = "180"
$env:JARVIS_MEMORY_RETENTION_DAYS_CONVERSATION = "30"
```

Chaque variable est facultative. Une durée doit être un entier de 1 à 36 500 jours. Une catégorie non configurée conserve le comportement actuel, sans expiration automatique. La politique est appliquée aux souvenirs utilisateur explicites créés ou mis à jour après le démarrage ; les souvenirs existants ne sont pas réécrits en masse. Les expirations manuelles restent prioritaires.

Une mémoire arrivée à expiration n'est plus récupérée dans le contexte. Elle reste toutefois dans SQLite tant qu'une purge explicite n'a pas été lancée. Inspecter d'abord :

```powershell
jarvis-memory-retention inspect
```

La commande affiche le nombre d'entrées expirées sans les supprimer. Après vérification, la suppression irréversible exige une confirmation :

```powershell
jarvis-memory-retention purge --confirm
```

La purge porte sur **toutes les entrées expirées ou explicitement marquées comme expirées dans la base mémoire**, pas uniquement sur les souvenirs utilisateur. Elle n'efface pas les entrées actives. Fais une sauvegarde préalable si les données ont de la valeur :

```powershell
jarvis-memory-backup backup
```

Le contrôle et la purge sont testés sur une base temporaire par la CI. Ils ne remplacent pas la validation sur la base réelle de l'utilisateur.
