# Bloc 9 — Autonomie adaptative

## Objectif

L'autonomie est résolue dynamiquement à partir de cinq contraintes cumulatives :

1. Permission : l'autorisation explicite reste indispensable.
2. Compétence démontrée : les validations et succès observés déterminent le niveau de compétence.
3. Contexte : sensibilité, réversibilité, périmètre et demande explicite de validation peuvent réduire l'autonomie.
4. Risque : le niveau de risque impose un plafond indépendant.
5. Plafond configuré : la gouvernance peut toujours limiter l'autonomie maximale.

Le calcul est volontairement monotone en sécurité :
autonomie finale = minimum(permission, compétence, risque, contexte, plafond).

La permission n'est jamais accordée par le mécanisme adaptatif. Une absence d'autorisation produit NONE.

## Progression par compétence

Par défaut :

| Preuves validées | Niveau maximal issu de la compétence |
|---|---|
| 0 | ASSISTED |
| >= 1 | SUPERVISED |
| >= 3 et taux de succès >= 80 % | BOUNDED |
| >= 10, taux >= 90 %, >= 5 succès consécutifs, aucun échec | DELEGATED |

Ces seuils sont configurables via AutonomyThresholds.

## Plafond de risque

| Risque | Plafond |
|---|---|
| LOW | DELEGATED |
| MEDIUM | BOUNDED |
| HIGH | SUPERVISED |
| CRITICAL | ASSISTED |

Un contexte sensible, non réversible, hors périmètre borné ou explicitement soumis à validation humaine réduit également l'autonomie.

## Intégration

Le mécanisme ajoute AdaptiveAutonomyEvaluator sans remplacer AutonomyPolicy, AuthorizationEvaluator, ControlEvaluator ou SupervisionEvaluator.

Il produit une AutonomyPolicy compatible avec la chaîne existante :
Authorization → AdaptiveAutonomy → Control → Supervision → Execution.

Ainsi, les garde-fous existants restent les autorités finales.

## Règle de sécurité

Une autonomie supérieure ne peut jamais :

- créer une permission ;
- contourner une restriction ;
- supprimer une validation humaine ;
- dépasser le risque autorisé ;
- dépasser le plafond configuré.

Toute évolution future des seuils devra conserver ces propriétés.
