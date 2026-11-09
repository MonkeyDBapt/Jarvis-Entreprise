# Registre centralisé des services

## Objectif

Le registre centralise la découverte et le suivi du cycle de vie des services réellement utilisés par le runtime JARVIS. Il référence les instances et initialiseurs existants ; il ne duplique pas les adaptateurs, les moteurs d'exécution ou les processus externes.

## Composants intégrés

| Service | Gestion | Enregistrement |
|---|---|---|
| `tool_environment` | JARVIS | Instance partagée créée par `RuntimeServiceContainer` |
| `mission_manager` | JARVIS | Initialisation différée à la première utilisation explicite |
| `hermes_runtime` | Externe | Adaptateur observé ; le registre ne lance ni n'arrête Hermes |
| MAF | Bibliothèque / moteur d'exécution | Pas un service long-vivant indépendant ; reste piloté par l'orchestrateur et les workflows |

Les orchestrateurs et workflows par requête ne sont pas enregistrés comme services globaux : ils restent isolés pour éviter le partage concurrent d'un workflow.

## États

- `available` : instance enregistrée et disponible.
- `unavailable` : service connu mais non disponible, ou contrôle de santé négatif.
- `error` : initialisation ou contrôle de santé en erreur.
- `stopped` : service non initialisé ou arrêté.
- `initializing` : initialisation en cours.

Les détails d'exception ne sont pas exposés dans les snapshots ; seul le type d'erreur est conservé.

## Utilisation

```python
from jarvis.runtime import ServiceRegistry

registry = ServiceRegistry()
registry.register("cache", factory=create_cache)
# Aucun démarrage au moment de l'enregistrement.
cache = registry.initialize("cache")
services = registry.discover()
health = registry.check_health("cache")
registry.stop("cache")
```

Une initialisation est toujours explicite. Avant de démarrer un service, le registre vérifie que toutes ses dépendances sont déjà disponibles. Il ne démarre jamais implicitement une dépendance manquante. Les cycles et dépendances inconnues sont signalés.

Un service externe peut être enregistré avec `managed_externally=True`. Le registre peut en vérifier la santé, mais refuse de l'initialiser. Son arrêt dans le registre ne termine pas le processus externe ; il retire uniquement son état local.

## Cycle de vie du runtime

`RuntimeServiceContainer` possède une instance unique de `ServiceRegistry`. Il enregistre l'environnement d'outils existant, l'adaptateur Hermes (surveillance uniquement) et un initialiseur différé pour le gestionnaire de missions. La propriété `mission_manager` déclenche explicitement son initialisation lors du premier besoin. À la fermeture du conteneur, les services gérés par JARVIS sont arrêtés dans l'ordre inverse des dépendances. Hermes reste géré par son installation/runtime externe.

La fermeture du conteneur ne démarre aucun service et ne tue aucun processus externe.

## Santé et découverte

- `discover()` retourne un instantané trié des services enregistrés.
- `get(id)` retourne uniquement une instance déjà disponible ; cette méthode n'initialise jamais de service.
- `check_health(id)` exécute le contrôle déclaré sans démarrer ni redémarrer le service.
- `check_all_health()` contrôle tous les services enregistrés.

Les snapshots sont des métadonnées opérationnelles et ne contiennent ni configuration sensible, ni chemin local, ni sortie brute d'un processus externe.

## Tests

Les suites `tests/test_service_registry.py` et `tests/test_runtime_service_container_registry.py` couvrent l'enregistrement, la découverte, l'absence de démarrage implicite, les dépendances, les cycles, les erreurs d'initialisation, les contrôles de santé, l'intégration du conteneur, les services externes et l'ordre d'arrêt.

La CI du dépôt exécute la suite sur Python 3.10 à 3.14 et sur Windows. La validation CI ne remplace pas un contrôle réel des services présents sur une machine utilisateur.
