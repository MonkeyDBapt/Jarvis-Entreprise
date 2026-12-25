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


## État après fusion — 6 novembre 2026

La PR #98 a été fusionnée dans `main` (commit `dfdfdf47de74be402312872a28bea8cd7edd1451`) après réussite du run CI `42218066279` : tests Python 3.10–3.14, compatibilité Windows/PowerShell et smoke test Hermes. Les PR #91 et #93 ont été fermées comme remplacées par la consolidation. La PR #94 était déjà fusionnée. La PR #96 reste volontairement non fusionnée car elle cible une branche ancienne et divergente. L'audit Dodaios de la PR #97 est repris comme document dans le dépôt courant ; sa branche historique ne doit pas être fusionnée telle quelle.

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

- PR #91 : fermée sans fusion séparée ; sa politique deny-by-default est incluse dans la PR #98 fusionnée.
- PR #93 : fermée sans fusion séparée ; son correctif de démarrage Windows est inclus dans la PR #98 fusionnée.
- PR #94 : déjà fusionnée ; son intégration est reprise et complétée dans la PR #98.
- PR #96 : branche très divergente (19 commits en avance et 142 en retard sur `main` lors de la comparaison) ; non fusionnée telle quelle. Seuls les éléments compatibles de raccordement du pipeline ont été repris.
- PR #97 : document seulement ; audit repris dans `docs/audits/2026-11-06-comparatif-dodaios-et-plan-evolution.md` sur une branche propre basée sur le `main` post-fusion.
- PR #98 : fusionnée après CI complète réussie ; le runtime d'outils, les refus par défaut et le lanceur Windows sont maintenant dans `main`.

Les branches historiques de phases et de blocs ont été comparées à `main`. Plusieurs fonctionnalités qu'elles contenaient sont déjà présentes dans `main` ; leur fusion complète réintroduirait des versions anciennes et n'est pas retenue.

### Changements présents sur cette branche

- Un seul `SecurityController` est partagé entre le pipeline, l'orchestrateur et l'environnement d'outils.
- Les adaptateurs enregistrés sont exposés à l'orchestrateur comme capacités.
- Aucune affectation agent/capacité et aucune permission ne sont accordées automatiquement.
- Les allowlists Web et GitHub absentes ou vides signifient refus de tout accès.
- Le lanceur Windows attend la réponse de `/health` avant d'ouvrir l'interface et détecte un serveur déjà actif.
- Les fonctionnalités déjà présentes du pipeline (agents personnalisés, sélection de modèles, préférences et sessions) sont conservées.

### Travaux encore nécessaires avant une clôture produit

1. La consolidation PR #98 est intégrée et validée par CI ; reste la recette réelle sur PC Windows.
2. Terminer l'inventaire générique des ressources : inclure les registres réellement actifs et les profils personnalisés, sans exposer de secrets (issue #39).
3. Définir un stockage durable des affectations et autorisations ; le contrôleur actuellement construit par requête est en mémoire et ne constitue pas encore une gouvernance persistante.
4. Terminer la gestion des outils et permissions dans l'interface, sans activer de connecteurs supplémentaires à ce stade.
5. Définir et tester la reprise durable des missions longues si cette autonomie fait partie du niveau de produit attendu ; l'audit Dodaios propose un gestionnaire de missions séparé, mais il n'est pas implémenté par cette branche.
6. Consolider la distribution, la mise à jour et le retour arrière sur une installation propre.
7. Effectuer la recette Windows réelle : installation, configuration d'un fournisseur/modèle, conversation libre, suivis, redémarrage, historique, mémoire et diagnostic live.

### Intervention utilisateur incompressible

La validation d'un fournisseur réel et de l'installation sur le PC cible ne peut pas être démontrée depuis GitHub. Elle nécessitera l'accès à la machine, le choix/configuration d'un fournisseur ou modèle et l'exécution de `jarvis-doctor --live`, puis une conversation réelle. Aucun secret ne doit être ajouté au dépôt.


## Addendum de consolidation — 29 novembre 2026

La PR #114 est utilisée comme PR de consolidation à tester avant toute fusion dans `main`.

- Les protections API/SQLite et leurs tests sont conservés.
- Les fonctionnalités du Mission Manager sont déjà intégrées dans `main` dans une version plus récente que l'ancienne PR #101 ; seule une documentation actualisée est reprise.
- L'environnement d'outils est déjà branché au pipeline dans `main`. Les fonctions complémentaires de l'ancienne PR #96 (installation dynamique contrôlée, inventaire, vérification d'autorisation et exécution normalisée) sont adaptées sur la branche de consolidation, avec des tests dédiés.
- Les corrections documentaires utiles de la PR #99 et l'audit comparatif de la PR #97 sont conservés ou actualisés dans la branche de consolidation.
- Les branches historiques #96, #97, #99 et #101 ne doivent pas être fusionnées directement : elles sont divergentes ou dépassées. Leur contenu utile est repris séparément, sans reprendre leur historique Git.

La PR #114 reste en brouillon tant que la CI complète sur son dernier commit et la recette locale ne sont pas validées. La validation PC Windows, fournisseur/modèle réel, interface et runtime Hermes reste distincte de la CI.
