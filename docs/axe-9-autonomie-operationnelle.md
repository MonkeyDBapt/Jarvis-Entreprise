# Axe 9 — Autonomie opérationnelle

## Objectif

Permettre à JARVIS d'exécuter de manière autonome uniquement lorsque l'action est explicitement autorisée et que les contraintes de compétence, contexte, risque et gouvernance le permettent.

## Chaîne d'autorité

La chaîne est strictement décroissante en privilège :

1. **Autorité / permission** — l'action doit être explicitement autorisée.
2. **Compétence** — l'autonomie peut progresser uniquement sur la base de preuves d'exécution validées.
3. **Contexte** — sensibilité, réversibilité, périmètre et demande de validation peuvent réduire le niveau.
4. **Risque** — le risque impose un plafond indépendant.
5. **Autonomie configurée** — la gouvernance peut imposer un plafond supplémentaire.
6. **Contrôle / supervision** — les garde-fous finaux peuvent refuser, restreindre, expirer ou exiger une validation.
7. **Exécution** — elle n'intervient qu'après les contrôles précédents.

## Niveaux

- NONE : aucune exécution autonome.
- ASSISTED : proposition/préparation avec contrôle humain.
- SUPERVISED : exécution soumise à supervision ou validation.
- BOUNDED : décision/exécution autonome dans un périmètre borné.
- DELEGATED : mission autonome dans le périmètre explicitement délégué.

## Résolution adaptative

L'évaluation utilise une borne monotone :

**autonomie finale = minimum(autonomie issue de la compétence, plafond de risque, plafond contextuel, plafond configuré)**

Cette valeur n'est calculée qu'après une autorisation positive. Une autorisation négative produit toujours NONE.

## Tests de sécurité

Les scénarios couverts comprennent :

- autorisation + faible risque + compétence démontrée → autonomie BOUNDED ;
- compétence élevée + risque HIGH → autonomie SUPERVISED ;
- absence de permission + compétence élevée → NONE ;
- demande explicite de validation humaine → SUPERVISED ;
- plafond configuré inférieur → autonomie plafonnée.

## Limite volontaire

Le système ne transforme pas automatiquement une supervision en approbation : une requête SUPERVISED reste bloquée par la porte de contrôle tant qu'une validation humaine appropriée n'est pas fournie par un mécanisme dédié.

Aucune permission, aucun privilège et aucune validation ne peut être créé par le moteur d'autonomie.
