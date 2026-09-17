# Phase 15.1 — Point d'entrée JARVIS

## Objectif

Fournir un point d'entrée utilisateur minimal, stable et testable permettant de transmettre une requête à JARVIS et de récupérer sa réponse, sans contourner l'architecture existante.

## Point d'entrée retenu

Le point d'entrée utilisateur est l'interface CLI `jarvis`, déclarée dans `pyproject.toml` :

```text
jarvis = "jarvis.interfaces.cli:main"
```

Le parcours est :

```text
Utilisateur
   ↓
CLI `jarvis`
   ↓
InterfaceInput
   ↓
OrchestrationRequest
   ↓
JarvisOrchestrator
   ↓
MAF Workflow
   ↓
AgentRuntime / HermesAdapter
   ↓
Hermes
   ↓
réponse
   ↑
CLI
```

## Validation

La frontière CLI est couverte par :

- `tests/test_cli_interface.py` : parsing, normalisation et conversion vers `OrchestrationRequest` ;
- `tests/test_cli_execution.py` : transmission effective de la requête à l'orchestrateur et conversion contrôlée des erreurs runtime en `InterfaceOutput`.

La validation reste indépendante d'un fournisseur LLM externe dans les tests unitaires. L'exécution réelle avec Hermes reste couverte par les validations d'intégration déjà présentes dans le projet.

## Critères de clôture

- [x] point d'entrée CLI déclaré dans le package ;
- [x] message utilisateur transmis à l'orchestrateur ;
- [x] session et tâche conservées à la frontière CLI ;
- [x] réponse d'orchestration retournée à l'interface ;
- [x] erreur runtime convertie en sortie d'interface contrôlée ;
- [x] tests automatisés ajoutés ;
- [ ] validation CI du commit de clôture.
