# Phase 15.2 — Session utilisateur

## Objectif

Fournir une session utilisateur interactive minimale permettant d'enchaîner plusieurs requêtes tout en conservant un identifiant de session stable.

## Architecture

```text
Utilisateur
   ↓
jarvis-session
   ↓
UserSession
   ├── session_id stable
   └── une requête InterfaceInput par message
        ↓
Interface CLI
        ↓
JarvisOrchestrator
```

## Comportement

- une session reçoit un `session_id` unique à sa création ;
- chaque message crée un nouveau `request_id` ;
- le même `session_id` est propagé à chaque requête ;
- un `task_id` explicite peut être propagé lorsqu'il est fourni ;
- `/exit`, `/quit`, `exit` et `quit` terminent la session ;
- les erreurs d'exécution restent encapsulées dans `InterfaceOutput` et n'arrêtent pas implicitement la session.

La session ne stocke pas encore l'historique conversationnel et ne redéfinit pas la mémoire de JARVIS : elle fournit uniquement la frontière de session et la continuité d'identité nécessaires au premier JARVIS opérationnel.

## Point d'entrée

Le package expose désormais :

```text
jarvis        → session CLI mono-requête de 15.1
jarvis-session → session interactive de 15.2
```

## Validation

`tests/test_user_session.py` vérifie :

- stabilité du `session_id` sur plusieurs requêtes ;
- unicité des `request_id` ;
- propagation du `task_id` ;
- commandes de sortie ;
- compteur de requêtes de session.

La CI GitHub Actions du commit `fafc25317629117fd4107af64806a082c672f8a6` est terminée avec succès sur Python 3.10, 3.11, 3.12, 3.13 et 3.14 (run `#464`).

## Critères de clôture

- [x] session utilisateur créée ;
- [x] `session_id` stable ;
- [x] nouveaux `request_id` par message ;
- [x] transmission au contrat d'interface ;
- [x] continuité vers l'interface CLI existante ;
- [x] commande de sortie ;
- [x] tests automatisés ;
- [x] validation CI du commit de clôture.

**Statut : Phase 15.2 — VALIDÉE.**
