# JARVIS Enterprise

## Phase 15 — Premier JARVIS opérationnel

| Étape | Domaine | Statut |
|---|---|---|
| **15.1** | **Point d'entrée JARVIS** | **✅ Validée** |
| **15.2** | **Session utilisateur** | **✅ Validée** |
| **15.3** | **Pipeline de traitement** | **✅ Validée** |
| **15.4** | **Première capacité réellement exécutée** | **✅ Validée** |

La 15.4 fait passer le traitement d'une simple orchestration vers l'exécution effective d'une capacité déclarée, enregistrée, affectée à l'agent et exécutée par `CapabilityExecutor`. Voir [`docs/phase-15-4-premiere-capacite.md`](docs/phase-15-4-premiere-capacite.md).

Parcours opérationnel actuel :

```text
Interface
  ↓
Session utilisateur
  ↓
ProcessingPipeline
  ↓
JarvisOrchestrator
  ↓
CapabilityRegistry
  ↓
CapabilityAssignmentManager
  ↓
CapabilityExecutor
  ↓
response capability
  ↓
InterfaceOutput
```

La première capacité concrète est volontairement minimale : elle valide la frontière d'exécution sans introduire prématurément une capacité métier complexe.

## Phase 14 — Tests système

| Étape | Domaine | Statut |
|---|---|---|
| **14.1** | **Préparation des tests** | **✅ Validée** |
| **14.2** | **Tests des composants intégrés** | **✅ Validée** |
| **14.3** | **Tests des workflows** | **✅ Validée** |
| **14.4** | **Tests agents / capacités / mémoire** | **✅ Validée** |
| **14.5** | **Permissions / autonomie / sécurité** | **✅ Validée** |
| **14.6** | **Résilience / erreurs** | **✅ Validée** |
| **14.7** | **Tests système complets** | **✅ Validée** |
| **14.8** | **Validation / consolidation** | **✅ Validée** |

## Validation and CI

The repository validates package installation and the complete unittest suite through GitHub Actions on Python 3.10, 3.11, 3.12, 3.13 and 3.14.

```bash
python -m pip install -e .
python -m unittest discover -s ./tests -p "test_*.py" -v
```

The workflow is defined in `.github/workflows/tests.yml` and runs on pushes to `main` and pull requests. The latest Phase 15.4 validation run on `main` completed successfully on all five Python versions.

## Current status

**Phase 15.4 — Première capacité réellement exécutée : ✅ validée et intégrée dans `main`.**

**Phase 14 — Tests système : ✅ clôturée / consolidée.**

## Scope boundaries

The CI validates local and simulated system behavior. Real external LLM providers, secrets, external services and external network incidents are outside the CI validation scope.
