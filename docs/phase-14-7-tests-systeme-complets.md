# Phase 14.7 — Tests système complets

## Objectif
Valider le système JARVIS dans son ensemble à partir des composants et contrôles construits des phases 1 à 13 et consolidés au début de la phase 14.

## Périmètre
- installation du package et chargement des interfaces publiques ;
- exécution de la suite de tests complète ;
- intégration orchestration / runtime / adaptateurs ;
- agents, capacités, mémoire et contexte ;
- permissions, autonomie et sécurité ;
- communication, routage et observabilité ;
- anomalies, résilience, récupération et arrêt sécurisé ;
- non-régression des contrats existants.

## Validation CI
La validation doit être exécutée par GitHub Actions via `.github/workflows/tests.yml` sur Python 3.10, 3.11, 3.12, 3.13 et 3.14.

Commande exécutée par la CI :

```bash
python -m pip install -e .
python -m unittest discover -s ./tests -p "test_*.py" -v
```

## Critères d'acceptation
- tous les jobs CI requis sont réussis ;
- aucun échec de test ;
- aucune régression des parcours validés précédemment ;
- aucune dépendance à un fournisseur LLM externe pour la validation ;
- aucune modification fonctionnelle introduite uniquement pour faire passer les tests ;
- la validation couvre le système existant et ses frontières principales.

## Limites
La CI valide le comportement local et simulé du système. Les dépendances externes réelles, secrets, fournisseurs LLM et incidents réseau externes ne sont pas couverts par cette étape.

## Statut
⏳ Validation CI en cours.
