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


## Audit initial du dépôt — 6 novembre 2026

### Socle déjà présent dans `main`

Les documents de référence et l'arborescence confirment que le dépôt contient déjà :
- CLI, API HTTP et interface Web locale ;
- pipeline conversationnel, sessions et historique SQLite ;
- cœur décisionnel, planification, vérification et exécution MAF ;
- registre et routage des modèles, découverte explicite des catalogues ;
- agents opérationnels et profils personnalisés persistants ;
- capacités intégrées, mémoire opérationnelle et mémoire utilisateur ;
- permissions, autonomie adaptative, supervision, observabilité et résilience ;
- sauvegarde/restauration mémoire, rétention optionnelle et voix locale facultative ;
- diagnostic `jarvis-doctor` et lanceur Windows.

Les phases 14 et 15 sont documentées comme consolidées. Cette mention ne remplace pas une recette réelle sur une nouvelle machine.

### Branches et PR comparées

- PR #91 : politique deny-by-default pour les allowlists réseau ; CI réussie sur Python 3.10–3.14, Windows et Hermes sur son dernier commit observé.
- PR #93 : attente de la santé HTTP avant ouverture du navigateur ; CI historique échouée, changement repris dans la branche de finalisation.
- PR #94 : exposition des adaptateurs via l'orchestrateur ; branche basée sur le `main` actuel, changement repris dans la branche de finalisation.
- PR #96 : branche très divergente (19 commits en avance et 142 en retard sur `main` lors de la comparaison) ; non fusionnée telle quelle. Seuls les éléments compatibles de raccordement du pipeline ont été repris.
- PR #97 : audit comparatif Dodaios et plan d'évolution ; document seulement, CI réussie sur le run vérifié.
- PR #98 : branche de consolidation du runtime d'outils, des refus par défaut et du lanceur Windows. Elle reste à valider avant toute fusion.

Les branches historiques de phases et de blocs ont été comparées à `main`. Plusieurs fonctionnalités qu'elles contenaient sont déjà présentes dans `main` ; leur fusion complète réintroduirait des versions anciennes et n'est pas retenue.

### Changements présents sur cette branche

- Un seul `SecurityController` est partagé entre le pipeline, l'orchestrateur et l'environnement d'outils.
- Les adaptateurs enregistrés sont exposés à l'orchestrateur comme capacités.
- Aucune affectation agent/capacité et aucune permission ne sont accordées automatiquement.
- Les allowlists Web et GitHub absentes ou vides signifient refus de tout accès.
- Le lanceur Windows attend la réponse de `/health` avant d'ouvrir l'interface et détecte un serveur déjà actif.
- Les fonctionnalités déjà présentes du pipeline (agents personnalisés, sélection de modèles, préférences et sessions) sont conservées.

### Travaux encore nécessaires avant une clôture produit

1. Valider la CI complète de la PR #98, puis faire examiner et fusionner les changements selon le processus du dépôt.
2. Terminer l'inventaire générique des ressources : inclure les registres réellement actifs et les profils personnalisés, sans exposer de secrets (issue #39).
3. Définir un stockage durable des affectations et autorisations ; le contrôleur actuellement construit par requête est en mémoire et ne constitue pas encore une gouvernance persistante.
4. Terminer la gestion des outils et permissions dans l'interface, sans activer de connecteurs supplémentaires à ce stade.
5. Définir et tester la reprise durable des missions longues si cette autonomie fait partie du niveau de produit attendu ; l'audit Dodaios propose un gestionnaire de missions séparé, mais il n'est pas implémenté par cette branche.
6. Consolider la distribution, la mise à jour et le retour arrière sur une installation propre.
7. Effectuer la recette Windows réelle : installation, configuration d'un fournisseur/modèle, conversation libre, suivis, redémarrage, historique, mémoire et diagnostic live.

### Intervention utilisateur incompressible

La validation d'un fournisseur réel et de l'installation sur le PC cible ne peut pas être démontrée depuis GitHub. Elle nécessitera l'accès à la machine, le choix/configuration d'un fournisseur ou modèle et l'exécution de `jarvis-doctor --live`, puis une conversation réelle. Aucun secret ne doit être ajouté au dépôt.
