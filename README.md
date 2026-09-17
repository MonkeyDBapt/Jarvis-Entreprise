# JARVIS Enterprise

## Phase 10 — Anomalies / résilience

| Étape | Domaine | Statut |
|---|---|---|
| 10.6 | Dégradation contrôlée | ✅ Validée |
| 10.7 | Intégration orchestrateur | ✅ Validée |
| **10.8** | **Validation / consolidation** | **✅ Validée** |

## Phase 11 — Évolution

**Clôturée / consolidée.**

| Étape | Domaine | Statut |
|---|---|---|
| 11.1 | Modèle d'évolution | ✅ Validée |
| 11.2 | Détection des besoins | ✅ Validée |
| 11.3 | Planification | ✅ Validée |
| 11.4 | Décision / stratégie | ✅ Validée |
| 11.5 | Exécution contrôlée | ✅ Validée |
| 11.6 | Validation / régression | ✅ Validée |
| 11.7 | Versionnement / rollback | ✅ Validée |
| **11.8** | **Intégration / validation / consolidation** | **✅ Validée** |

## Phase 12 — Interfaces

**Clôturée / consolidée.**

| Étape | Domaine | Statut |
|---|---|---|
| **12.1** | **Modèle d'interface** | **✅ Validée** |
| **12.2** | **Contrats / entrées-sorties** | **✅ Validée** |
| **12.3** | **Interface CLI** | **✅ Validée** |
| **12.4** | **Interface API** | **✅ Validée** |
| **12.5** | **Interface utilisateur** | **✅ Validée** |
| **12.6** | **Adaptateurs / intégrations** | **✅ Validée** |
| **12.7** | **Sécurité / contrôle** | **✅ Validée** |
| **12.8** | **Validation / consolidation** | **✅ Validée** |

La Phase 12 consolide une frontière d'interfaces indépendante du runtime. Les interfaces CLI, API et navigateur convergent vers les contrats normalisés et l'orchestrateur JARVIS. Les adaptateurs restent séparés des implémentations de runtime.

La sécurité d'interface réutilise le `SecurityController` de la Phase 8 avec une politique de refus par défaut et exige un contexte explicitement authentifié. L'identité fournie par un payload n'est pas considérée comme une authentification réseau.

La Phase 12.8 vérifie la cohérence de la chaîne 12.1 → 12.7, sa compatibilité avec les phases 1 à 11 et l'absence de mutation fonctionnelle implicite. Voir [`docs/phase-12-8-validation-consolidation.md`](docs/phase-12-8-validation-consolidation.md).

## Phase 13 — Briques spécialisées

**Clôturée / consolidée.**

| Étape | Domaine | Statut |
|---|---|---|
| 13.1 | Inventaire | ✅ Validée |
| 13.2 | Sélection / évaluation | ✅ Validée |
| 13.3 | Modèle de brique | ✅ Validée |
| 13.4 | Registre des briques | ✅ Validée |
| 13.5 | Intégration / adaptateurs | ✅ Validée |
| 13.6 | Permissions / contrôle | ✅ Validée |
| 13.7 | Intégration orchestrateur | ✅ Validée |
| **13.8** | **Validation / consolidation** | **✅ Validée** |

La Phase 13 ajoute une frontière de briques spécialisées déclaratives et remplaçables. Les briques passent par un registre, une frontière d'adaptation et les contrôles de permission/autonomie existants avant toute exécution. L'intégration à l'orchestrateur ne modifie pas la chaîne MAF → `AgentRuntime` → Hermes.

La Phase 13.8 vérifie la cohérence de la chaîne 13.1 → 13.7, la compatibilité avec les phases 1 à 12, la présence des tests dédiés, l'intégration CI et l'absence de mutation fonctionnelle implicite. Voir [`docs/phase-13-8-validation-consolidation.md`](docs/phase-13-8-validation-consolidation.md).

## Phase 14 — Tests système

| Étape | Domaine | Statut |
|---|---|---|
| **14.1** | **Préparation des tests** | **✅ Validée** |
| **14.2** | **Tests des composants intégrés** | **⏳ Validation CI / suite suivante** |
| **14.3** | **Tests des workflows** | **⏳ À valider** |
| **14.4** | **Tests agents / capacités / mémoire** | **✅ Validée** |
| **14.5** | **Permissions / autonomie / sécurité** | **✅ Validée** |
| **14.6** | **Résilience / erreurs** | **⏳ Validation CI** |

La 14.1 définit le périmètre des parcours système, les préconditions, les critères d'acceptation et la stratégie de tests de bout en bout, sans modifier le comportement fonctionnel existant. Voir [`docs/phase-14-1-preparation-tests.md`](docs/phase-14-1-preparation-tests.md).

La 14.4 valide le parcours intégré agent actif → capacité autorisée et exécutée → conservation du résultat en mémoire → recherche → injection du contexte mémoire dans l'orchestration. Voir [`docs/phase-14-4-tests-agents-capacites-memoire.md`](docs/phase-14-4-tests-agents-capacites-memoire.md).

La 14.5 valide la chaîne permission → autonomie → sécurité → exécution, notamment le refus par défaut, la révocation et la distinction entre autorisation d'action et niveau d'autonomie. Voir [`docs/phase-14-5-permissions-autonomie-securite.md`](docs/phase-14-5-permissions-autonomie-securite.md).

La 14.6 valide la chaîne anomalie → erreur → récupération → dégradation/arrêt sécurisé, ainsi que l'absence de mutation implicite de l'agent lors d'une défaillance. Voir [`docs/phase-14-6-resilience-errors.md`](docs/phase-14-6-resilience-errors.md).

## Validation and CI

The repository validates package installation and the complete unittest suite through GitHub Actions on Python 3.10, 3.11, 3.12, 3.13 and 3.14.

```bash
python -m pip install -e .
python -m unittest discover -s ./tests -p "test_*.py" -v
```

The workflow is defined in `.github/workflows/tests.yml` and runs on pushes to `main` and pull requests.

## Scope boundaries
