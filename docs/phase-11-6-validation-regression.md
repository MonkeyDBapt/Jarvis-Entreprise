# Phase 11.6 — Validation / régression

## Statut

**Validée sous réserve de la CI du commit de consolidation.**

## Objectif

Vérifier que les éléments de la Phase 11 construits jusqu'à 11.5 restent cohérents entre eux et n'introduisent pas de régression dans les phases précédemment consolidées.

## Périmètre de validation

La validation couvre :

- Phase 11.1 — modèle d'évolution ;
- Phase 11.2 — détection des besoins ;
- Phase 11.3 — planification ;
- Phase 11.4 — décision / stratégie ;
- Phase 11.5 — exécution contrôlée et contrôle de gouvernance ;
- les contrats et tests des phases 1 à 10 déjà consolidées ;
- l'installation du package ;
- la suite complète `unittest` ;
- la matrice CI Python 3.10, 3.11, 3.12 et 3.13.

## Critères de réussite

1. Le package s'installe sans erreur.
2. La suite complète de tests est découverte et exécutée.
3. Aucun test existant des phases 1 à 10 ne régresse.
4. Les tests spécifiques à l'évolution restent valides.
5. Les garde-fous de 11.5 restent effectifs :
   - `proceed` ne s'applique qu'après contrôle de gouvernance et validations réussies ;
   - `defer`, `review_required` et `reject` bloquent l'application ;
   - une validation absente ou échouée bloque l'application ;
   - un contrôle de gouvernance refusé bloque l'application ;
   - l'application n'est pas réessayée implicitement.
6. La CI GitHub est verte sur toutes les versions Python supportées.

## Résultats attendus

Une validation réussie doit démontrer que la Phase 11.5 s'insère dans l'architecture existante sans contourner les frontières de permissions, autonomie, vérification, observabilité ou résilience.

Aucune mutation fonctionnelle supplémentaire n'est introduite par 11.6 : cette étape est un **gate de validation / régression**.

## Commandes de référence

```bash
python -m pip install -e .
python -m unittest discover -s ./tests -p "test_*.py" -v
```

## Décision de clôture

La Phase 11.6 est considérée comme validée lorsque la CI du commit de consolidation est `completed / success` et que les critères ci-dessus sont satisfaits. Toute régression détectée doit être corrigée avant la clôture.
