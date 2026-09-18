# JARVIS Enterprise

## Bloc 5 — Outils / Intégrations

La première couche d'intégrations environnementales est maintenant en place : fichiers sandboxés, informations système en lecture seule, accès GitHub en lecture seule et web GET borné. Les exécutions d'outils passent par une frontière d'intégration protégée par les permissions explicites. Voir [`docs/bloc-5-outils-integrations.md`](docs/bloc-5-outils-integrations.md).

## Bloc 4 — Capacités

Le socle de capacités est maintenant enrichi de trois capacités concrètes à faible risque : `response`, `calculator` et `time_now`. Elles sont enregistrées, affectées à l'agent opérationnel et exécutées derrière le contrôle de sécurité et de permissions. Les capacités à fort impact restent volontairement derrière des garde-fous et intégrations spécialisées.

Voir [`docs/bloc-4-capacites.md`](docs/bloc-4-capacites.md).

## Phase 15 — Premier JARVIS opérationnel

| Étape | Domaine | Statut |
|---|---|---|
| **15.1** | **Point d'entrée JARVIS** | **✅ Validée** |
| **15.2** | **Session utilisateur** | **✅ Validée** |
| **15.3** | **Pipeline de traitement** | **✅ Validée** |
| **15.4** | **Première capacité réellement exécutée** | **✅ Validée** |
| **15.5** | **Mémoire opérationnelle** | **✅ Validée** |
| **15.6** | **Premier agent opérationnel** | **✅ Validée** |
| **15.7** | **Scénarios utilisateur** | **✅ Validée** |
| **15.8** | **Validation / consolidation** | **✅ Validée / consolidée** |

La 15.4 fait passer le traitement d'une simple orchestration vers l'exécution effective d'une capacité déclarée, enregistrée, affectée à l'agent et exécutée par `CapabilityExecutor`. Voir [`docs/phase-15-4-premiere-capacite.md`](docs/phase-15-4-premiere-capacite.md).

La 15.5 rend la mémoire existante réellement utilisable dans le premier parcours opérationnel : recherche limitée au scope de session, injection du contexte retrouvé, puis conservation de l'échange après exécution de la capacité. Voir [`docs/phase-15-5-memoire-operationnel.md`](docs/phase-15-5-memoire-operationnel.md).

La 15.6 introduit `jarvis-assistant` comme premier agent opérationnel explicite et fait passer `ProcessingPipeline` par son cycle de vie, sa capacité `response`, son handler et son autorisation. Voir [`docs/phase-15-6-premier-agent-operationnel.md`](docs/phase-15-6-premier-agent-operationnel.md).

La 15.7 valide les parcours utilisateur représentatifs : nouvelle requête, suivi avec mémoire, isolation des sessions et entrée invalide. Voir [`docs/phase-15-7-scenarios-utilisateur.md`](docs/phase-15-7-scenarios-utilisateur.md).

La 15.8 consolide la validation finale de la Phase 15 après passage de la CI sur Python 3.10 à 3.14. Voir [`docs/phase-15-8-validation-consolidation.md`](docs/phase-15-8-validation-consolidation.md).

Parcours opérationnel actuel :

```text
Interface
  ↓
Session utilisateur
  ↓
ProcessingPipeline
  ↓
OperationalMemory
  ↓
JarvisOrchestrator
  ↓
jarvis-assistant
  ↓
CapabilityRegistry
  ↓
CapabilityAssignmentManager
  ↓
CapabilityExecutor
  ↓
response capability
  ↓
OperationalMemory
  ↓
InterfaceOutput
```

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

The workflow is defined in `.github/workflows/tests.yml` and runs on pushes to `main` and pull requests. The Phase 15.7 final correction was validated successfully on all five Python versions before the Phase 15.8 consolidation.

## Current status

**Phase 15 — Premier JARVIS opérationnel : ✅ clôturée / consolidée.**

**Phase 14 — Tests système : ✅ clôturée / consolidée.**

## Scope boundaries

The CI validates package installation and local/simulated system behavior. Real external LLM providers, secrets, external services and external network incidents are outside the CI validation scope.
