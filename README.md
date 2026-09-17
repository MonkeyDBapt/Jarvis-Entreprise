# JARVIS Enterprise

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

La 14.1 définit le périmètre des parcours système, les préconditions, les critères d'acceptation et la stratégie de tests de bout en bout, sans modifier le comportement fonctionnel existant. Voir [`docs/phase-14-1-preparation-tests.md`](docs/phase-14-1-preparation-tests.md).

La 14.2 valide les frontières principales entre orchestration, runtime, agents, capacités, mémoire, communication, contrôle, observabilité, résilience et interfaces. Voir [`docs/phase-14-2-tests-composants-integres.md`](docs/phase-14-2-tests-composants-integres.md).

La 14.4 valide le parcours intégré agent actif → capacité autorisée et exécutée → conservation du résultat en mémoire → recherche → injection du contexte mémoire dans l'orchestration. Voir [`docs/phase-14-4-tests-agents-capacites-memoire.md`](docs/phase-14-4-tests-agents-capacites-memoire.md).

La 14.5 valide la chaîne permission → autonomie → sécurité → exécution, notamment le refus par défaut, la révocation et la distinction entre autorisation d'action et niveau d'autonomie. Voir [`docs/phase-14-5-permissions-autonomie-securite.md`](docs/phase-14-5-permissions-autonomie-securite.md).

La 14.6 valide la chaîne anomalie → erreur → récupération → dégradation/arrêt sécurisé, ainsi que l'absence de mutation implicite de l'agent lors d'une défaillance. Voir [`docs/phase-14-6-resilience-errors.md`](docs/phase-14-6-resilience-errors.md).

La 14.7 valide le système complet et sa non-régression sur la suite de tests automatisés. Voir [`docs/phase-14-7-tests-systeme-complets.md`](docs/phase-14-7-tests-systeme-complets.md).

La 14.8 formalise la clôture et la consolidation de la Phase 14. Voir [`docs/phase-14-8-validation-consolidation.md`](docs/phase-14-8-validation-consolidation.md).

## Validation and CI

The repository validates package installation and the complete unittest suite through GitHub Actions on Python 3.10, 3.11, 3.12, 3.13 and 3.14.

```bash
python -m pip install -e .
python -m unittest discover -s ./tests -p "test_*.py" -v
```

The workflow is defined in `.github/workflows/tests.yml` and runs on pushes to `main` and pull requests. The latest Phase 14.7 validation run on `main` completed successfully on all five Python versions.

## Phase 14 final status

**Phase 14 — Tests système : ✅ clôturée / consolidée.**

## Scope boundaries

The CI validates local and simulated system behavior. Real external LLM providers, secrets, external services and external network incidents are outside the CI validation scope.
