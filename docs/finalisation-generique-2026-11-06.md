# Finalisation du JARVIS générique

Objectif : rendre JARVIS Enterprise installable et utilisable comme assistant généraliste configurable, local-first et contrôlé.

## Règle de travail

- Conserver `main` intact pendant la finalisation.
- Repartir de l'état actuel de `main`, jamais d'une ancienne branche complète.
- Réutiliser les changements utiles après comparaison fichier par fichier.
- Ne jamais activer un outil ou accorder une permission implicitement.
- Distinguer implémentation, CI et validation sur la machine cible.

## Périmètre de finalisation

1. Stabiliser les PR ouvertes et les politiques de sécurité.
2. Rendre cohérent le raccordement entre environnement d'outils, orchestrateur, capacités et pipeline, sans accorder de droits par défaut.
3. Vérifier le catalogue unifié et ses métadonnées sans secrets.
4. Consolider le premier démarrage, le diagnostic, la configuration des modèles et les erreurs runtime.
5. Vérifier sessions, mémoire, routage, planification, agents, autonomie et reprise.
6. Préparer installation, mise à jour, sauvegarde et retour arrière.
7. Mettre à jour README, roadmap et critères de recette.

## Hors périmètre immédiat

Les nouveaux connecteurs et logiciels spécialisés, l'automatisation desktop étendue et les fonctions multimodales générales seront ajoutés dans une phase ultérieure. Le socle doit toutefois exposer des contrats d'intégration sûrs et extensibles.

## Conditions de clôture

- CI complète réussie sur les versions Python prises en charge et Windows.
- Installation reproductible et diagnostic local réussis.
- Conversation réelle avec un fournisseur configuré, suivis et restauration d'historique vérifiés.
- Permissions refusées par défaut et testées.
- Aucun secret dans le dépôt, les logs ou le catalogue.
- Limites restantes classées explicitement comme dépendances utilisateur ou extensions facultatives.
