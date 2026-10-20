# Revue de continuité — Roadmap JARVIS Enterprise (étapes 1 à 12)

## Objet

Ce document fait le lien entre la roadmap produit en 12 étapes et les blocs/phases techniques déjà présents dans le dépôt. Il évite de reconstruire une capacité existante uniquement parce que son numéro diffère.

Les statuts ci-dessous décrivent le code et la documentation observés dans le dépôt. Ils ne constituent pas une preuve de bon fonctionnement d'un fournisseur de modèle réel ou de l'installation Windows de l'utilisateur.

## État par étape produit

| Étape | Domaine | État observé | Limites restantes / validation requise |
|---|---|---|---|
| 1 | Chat générique + interface GPT | Interface Web et API présentes ; les sessions persistantes et l'historique sont implémentés. Cette branche ajoute la liste de sessions, la restauration structurée et des erreurs HTTP distinctes. | Valider le comportement avec le runtime et le modèle réellement configurés. Les tests CI ne valident pas la qualité sémantique du modèle. |
| 2 | Gestionnaire de ressources | Registres et contrats de ressources présents dans les phases techniques. | Vérifier la cohérence d'ensemble avec les ressources réellement installées et configurées. |
| 3 | Gestion des modèles | Registre local JSON validé, chargement automatique à l'initialisation, sélection explicite depuis l'interface et routage par capacités. | Le registre est déclaré manuellement et dépend d'une configuration Hermes fonctionnelle ; la découverte automatique des modèles installés et la validation de chaque fournisseur restent à faire. |
| 4 | Sélection automatique | Le cœur décisionnel déduit les capacités requises (texte, raisonnement, usage d'outils) et choisit le modèle enregistré compatible lorsqu'aucun modèle n'est imposé et qu'un registre de modèles est configuré. La sélection explicite garde la priorité. | La sélection automatique dépend d'un registre correctement peuplé ; les choix sur un fournisseur réel, la latence et la charge mémoire doivent encore être validés sur l'environnement cible. |
| 5 | Fallback / optimisation | Fallback borné et exclusion de ressources en échec présents dans le dépôt. | La résilience face à des fournisseurs réels doit être vérifiée dans l'environnement cible. |
| 6 | Outils & environnement | Intégrations génériques initiales : fichiers sandboxés, informations système en lecture seule, GitHub en lecture seule et Web GET borné. | Le shell arbitraire, l'écriture GitHub, les messages sortants et les actions à fort impact sont volontairement désactivés ou hors périmètre. |
| 7 | Mémoire + contexte | Mémoire opérationnelle de session et mémoire de contexte utilisateur séparées ; portée utilisateur/projet, contrôle du cycle de vie, expiration et déduplication présents. | La mémoire utilisateur est explicite : l'extraction automatique, les embeddings et la synchronisation externe ne sont pas activés. |
| 8 | Agents & équipes | AgentTask, AgentCoordinator et JarvisOrchestrator permettent la sélection d'un agent actif selon les capacités et le contexte. Les étapes d'un plan peuvent être résolues séparément. | La coordination parallèle d'équipes d'agents n'est pas activée. Il ne faut pas la déclarer terminée sur la seule base de la sélection d'un agent. |
| 9 | Application JARVIS complète | CLI, API, interface navigateur, état de santé, mémoire, conversations persistantes, préférences de présentation, portée mémoire utilisateur/projet, panneau explicite de gestion des souvenirs et sélecteur de modèle sont présents. La dictée et la lecture vocale du navigateur sont facultatives. | L'import direct de fichiers et l'ensemble des fonctions d'une application grand public restent hors du périmètre validé. L'interface doit encore être vérifiée sur le navigateur cible. |
| 10 | Voix / multimodal | Lecture vocale facultative des réponses et dictée vocale déclenchée manuellement via les API du navigateur. Le texte reconnu reste modifiable avant envoi. | La reconnaissance vocale peut utiliser un service externe et n'est pas garantie locale. La transcription locale, le traitement audio entrant, l'analyse d'images et le multimodal complet restent à implémenter/valider. Le comportement doit être vérifié sur le navigateur cible. |
| 11 | Autonomie avancée | Autonomie adaptative, contrôle des permissions, supervision et évolution contrôlée avec approbation et rollback existent dans les blocs techniques. | L'autonomie ne donne jamais de nouvelles permissions et ne permet pas l'auto-modification incontrôlée ; ce sont des garanties à conserver, pas des lacunes à supprimer. |
| 12 | JARVIS générique distribuable | Paquet Python, points d'entrée CLI/API/Web, diagnostic jarvis-doctor, installation Hermes épinglée, script PowerShell et exemple de registre de modèles présents. | Le script PowerShell et le registre de modèles doivent être vérifiés sur le PC Windows cible. Le runtime réel dépend d'Hermes et d'un fournisseur/modèle accessible ; aucun secret ni modèle n'est téléchargé automatiquement. |

## Validation et niveaux de preuve

1. **Tests automatisés** : valident les contrats, les composants et les parcours simulés.
2. **CI GitHub Actions** : valide la suite unittest sur Python 3.10 à 3.14 et exécute un smoke test d'installation/bridge Hermes.
3. **Runtime réel** : nécessite un fournisseur/modèle configuré ; le smoke test Hermes ne prouve pas à lui seul que le modèle répond correctement aux demandes utilisateur.
4. **Installation Windows cible** : doit être vérifiée sur la machine réelle. Le dépôt ne permet pas de contrôler à distance les applications, les ressources disponibles ou la configuration locale de cette machine.

## Règles de clôture

- Ne pas refaire les audits des phases déjà consolidées sans nouvel indice d'anomalie.
- Ne pas annoncer une étape « terminée » si sa limite est seulement documentée et non implémentée.
- Ne pas considérer la CI comme un substitut à un essai avec un fournisseur réel.
- Privilégier les tests ciblés et reproductibles pour chaque correction.
- Maintenir les permissions restrictives, le refus par défaut et l'exécution locale par défaut.
