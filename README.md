# JARVIS Enterprise

| 10.6 | Dégradation contrôlée | ✅ Validée |
| 10.7 | Intégration orchestrateur | ✅ Validée |
| **10.8** | **Validation / consolidation** | **✅ Validée** |

The resilience layer is integrated at the orchestration boundary through `OrchestratorResilience`. Failures can be normalized through anomaly detection, error handling, bounded recovery and controlled degradation decisions while preserving original exception semantics. The integration does not perform implicit retry, sleep/backoff, shutdown, capability disabling, permission revocation or infrastructure mutation. See [`docs/phase-10-7-orchestrator-integration.md`](docs/phase-10-7-orchestrator-integration.md) and [`docs/phase-10-8-validation-consolidation.md`](docs/phase-10-8-validation-consolidation.md).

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

La Phase 11.7 ajoute un registre de versions logiques et un mécanisme de rollback explicite. Une restauration exige une cible connue, un contrôle de gouvernance et une validation de la cible avant d'appeler le mécanisme de restauration fourni par l'appelant. Voir [`docs/phase-11-7-versioning-rollback.md`](docs/phase-11-7-versioning-rollback.md).

La Phase 11.8 consolide l'intégration de la chaîne d'évolution, vérifie sa compatibilité avec les phases 1 à 10 et clôture la Phase 11 sans ajouter de mutation fonctionnelle implicite. Voir [`docs/phase-11-8-integration-validation-consolidation.md`](docs/phase-11-8-integration-validation-consolidation.md).

La Phase 11.6 a validé la non-régression de la suite complète et la compatibilité des garde-fous d'évolution avec les phases 1 à 10. La CI du commit de validation a réussi sur Python 3.10, 3.11, 3.12 et 3.13. Voir [`docs/phase-11-6-validation-regression.md`](docs/phase-11-6-validation-regression.md).

## Phase 12 — Interfaces

**En cours — 12.7 validée.**

| Étape | Domaine | Statut |
|---|---|---|
| **12.1** | **Modèle d'interface** | **✅ Validée** |
| **12.2** | **Contrats / entrées-sorties** | **✅ Validée** |
| **12.3** | **Interface CLI** | **✅ Validée** |
| **12.4** | **Interface API** | **✅ Validée** |
| **12.5** | **Interface utilisateur** | **✅ Validée** |
| **12.6** | **Adaptateurs / intégrations** | **✅ Validée** |
| **12.7** | **Sécurité / contrôle** | **✅ Validée** |

Le modèle `Interface` est déclaratif et indépendant des technologies de transport, de présentation et d'exécution. Il définit un identifiant stable, un nom, une catégorie, une direction, une description optionnelle, un état d'activation et une configuration extensible. Voir [`docs/phase-12-1-interface-model.md`](docs/phase-12-1-interface-model.md).

Les contrats `InterfaceInput` et `InterfaceOutput` définissent la frontière normalisée des données entrant et sortant de JARVIS. Ils restent indépendants du transport et portent les identifiants nécessaires à la corrélation (`request_id`, `correlation_id`, `session_id`) ainsi que les métadonnées. Une sortie impose une cohérence explicite entre `success` et `error`. Voir [`docs/phase-12-2-interface-contracts.md`](docs/phase-12-2-interface-contracts.md).

L'interface CLI fournit le point d'entrée `jarvis` et conserve le contrat de session vers l'orchestrateur. L'interface API expose une frontière HTTP minimale avec `POST /v1/requests` et `GET /health`, en réutilisant les contrats d'entrée/sortie et l'orchestrateur JARVIS. Voir [`docs/phase-12-4-api-interface.md`](docs/phase-12-4-api-interface.md).

L'interface utilisateur fournit une première interface navigateur sans dépendance frontend externe. Elle est servie par la même frontière HTTP, conserve un `session_id` local et utilise exclusivement le contrat `POST /v1/requests`. Voir [`docs/phase-12-5-user-interface.md`](docs/phase-12-5-user-interface.md).

L'étape 12.6 vérifie que les interfaces CLI et API convergent vers le même contrat d'orchestration, que l'API traverse effectivement l'orchestrateur et que l'interface navigateur reste découplée du runtime. Voir [`docs/phase-12-6-adapters-integrations.md`](docs/phase-12-6-adapters-integrations.md).

L'étape 12.7 ajoute une frontière de sécurité dédiée aux interfaces. Elle réutilise le `SecurityController` existant avec une politique de refus par défaut, impose un contexte de sécurité explicitement authentifié et permet l'autorisation par sujet et interface sans confondre identité déclarée et authentification réseau. Voir [`docs/phase-12-7-security-control.md`](docs/phase-12-7-security-control.md).

## Validation and CI

The repository validates package installation and the complete unittest suite through GitHub Actions on Python 3.10, 3.11, 3.12, 3.13 and 3.14.

```bash
python -m pip install -e .
python -m unittest discover -s ./tests -p "test_*.py" -v
```

## Scope boundaries
