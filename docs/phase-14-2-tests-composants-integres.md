# Phase 14.2 — Tests des composants intégrés

## Objectif

Valider que les composants construits et consolidés pendant les phases 1 à 13 continuent à fonctionner ensemble à leurs frontières réelles, sans dépendre d'un fournisseur LLM externe.

## Périmètre validé

Les tests existants couvrent les frontières principales suivantes :

- orchestration MAF → `AgentRuntime` → runtime simulé, avec propagation des paramètres de session, tâche, modèle, itérations et timeout ;
- résolution d'agent et respect du cycle de vie ;
- résolution et contrôle des modèles avant exécution ;
- capacités : registre, affectation et exécution ;
- briques spécialisées : registre, adaptateur et exécution ;
- interfaces et adaptateurs ;
- mémoire/contextualisation ;
- communication et routage ;
- permissions, autonomie et contrôle ;
- observabilité : métriques, traces, audit et santé ;
- anomalies et résilience ;
- interfaces CLI/API/UI et leurs contrats.

## Validation automatisée

La CI officielle reste le mécanisme de validation reproductible. Elle installe le package en editable puis exécute explicitement toute la suite `tests/test_*.py` sur Python 3.10, 3.11, 3.12, 3.13 et 3.14.

Commande CI :

```bash
python -m pip install -e .
python -m unittest discover -s ./tests -p "test_*.py" -v
```

Les tests d'intégration déjà présents sont notamment :

- `tests/test_maf_orchestrator.py`
- `tests/test_brick_integration.py`
- `tests/test_capability_assignment.py`
- ainsi que les suites dédiées aux interfaces, mémoire, communication, contrôle, observabilité et résilience.

## Critères d'acceptation

La validation de 14.2 exige :

1. aucune rupture entre les composants consolidés des phases précédentes ;
2. aucune dépendance obligatoire à un service LLM externe pour les tests ;
3. absence de régression dans la chaîne MAF → `AgentRuntime` → Hermes ;
4. respect des contrôles de capacités, permissions et autonomie ;
5. traçabilité et état d'observabilité conservés pendant les parcours testés ;
6. suite CI complète réussie sur toutes les versions Python supportées ;
7. aucune modification fonctionnelle introduite uniquement pour faire passer les tests.

## Résultat attendu

La phase 14.2 est validée uniquement après réussite de la CI sur le commit de validation et vérification de l'absence d'anomalie bloquante.

## Statut

**14.2 — Tests des composants intégrés : en cours de validation CI.**
