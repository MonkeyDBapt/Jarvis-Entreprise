# Revue de continuité — Roadmap JARVIS Enterprise (étapes 1 à 12)

## Objet

Ce document relie la roadmap produit aux capacités réellement présentes dans le dépôt. Il distingue explicitement l'implémentation, les validations automatisées et les essais qui nécessitent la machine cible.

**Référence de code :** branche `main` du dépôt `MonkeyDBapt/Jarvis-Entreprise`, après l'intégration du parcours guidé Windows de la PR #72.  
**Règle de preuve :** une fonction présente dans le code ou une CI verte ne prouve pas qu'un fournisseur, un modèle, un microphone, un navigateur ou l'installation locale fonctionne sur le PC cible.

## État par étape produit

| Étape | Domaine | État observé | Limites restantes / validation requise |
|---|---|---|---|
| 1 | Chat générique + interface GPT | CLI, API et interface Web sont présentes. Les sessions et historiques sont persistants ; la création/restauration de session, les erreurs structurées et les préférences de présentation sont intégrées. | Valider la qualité des réponses avec le runtime et le modèle réellement configurés, ainsi que l'interface sur le navigateur cible. |
| 2 | Gestionnaire de ressources | Des registres spécialisés et un catalogue générique synchronisent les métadonnées des modèles, agents, capacités, outils et briques. L'API expose un instantané en lecture seule ; un registre personnalisé accepte des métadonnées descriptives sans code exécutable. | Les profils d'agents personnalisés sont persistants et exécutables lorsqu'ils sont explicitement sélectionnés ; ils ne créent pas de nouveaux droits. Les outils personnalisés peuvent aliaser des adaptateurs approuvés avec leurs permissions propres, mais leur injection automatique dans le pipeline conversationnel principal reste à terminer. Les ressources génériques descriptives ne deviennent pas exécutables par leur seule déclaration. |
| 3 | Gestion des modèles | Registre JSON local validé, sélection explicite dans l'interface, routage par capacités et paramètres Hermes facultatifs par modèle. La découverte explicite couvre les catalogues Ollama, les endpoints compatibles OpenAI et les catalogues accessibles via Hermes ; les modèles sont confirmés avant import. | Pas de découverte automatique au démarrage ni de téléchargement automatique. Certains fournisseurs restent manuels si aucun catalogue compatible n'est accessible. Chaque modèle importé doit être vérifié avec le fournisseur réel. |
| 4 | Sélection automatique | Le cœur décisionnel peut choisir un modèle déclaré compatible avec les capacités requises. La sélection explicite garde la priorité ; les paramètres de fournisseur/endpoint peuvent être propres à chaque modèle. | Le routage dépend d'un registre correct et d'un runtime Hermes configuré. Latence, qualité, charge mémoire et capacités réelles restent à mesurer sur la machine cible. |
| 5 | Fallback / optimisation | Fallback borné et exclusion des ressources en échec présents dans le dépôt. | La résilience face à des pannes et limites de débit réelles reste à vérifier avec les fournisseurs effectivement utilisés. |
| 6 | Outils & environnement | Intégrations initiales contrôlées : fichiers sandboxés, informations système en lecture seule, GitHub en lecture seule et requêtes Web GET bornées. Les permissions et limites d'exécution sont explicites. | Le shell arbitraire, l'écriture GitHub, les messages sortants et les actions à fort impact ne sont pas activés par défaut. Toute extension doit conserver le refus par défaut et les permissions minimales. |
| 7 | Mémoire + contexte | Mémoire opérationnelle de session et mémoire de contexte utilisateur séparées, avec portée utilisateur/projet, consultation, enregistrement et oubli explicites, politiques de rétention opt-in, expiration/purge contrôlées et sauvegarde/restauration SQLite. | Les essais CI utilisent des bases temporaires. La rétention, l'isolation, l'export, la suppression et la restauration doivent encore être vérifiés sur une copie des données réelles du PC cible. |
| 8 | Agents & équipes | Registres et orchestration d'agents présents. Les étapes indépendantes d'un plan peuvent être exécutées en parallèle sur demande explicite, avec limite de concurrence, dépendances et vérification des étapes. | Le parallélisme est désactivé par défaut. Les effets externes et le comportement d'équipe doivent être testés dans un environnement réel contrôlé avant activation. |
| 9 | Application JARVIS complète | Points d'entrée CLI/API/Web, santé/diagnostic, sessions persistantes, préférences, panneau mémoire, sélecteur de modèle et options vocales sont présents. | Vérifier le démarrage, la persistance après redémarrage et les parcours d'interface sur le navigateur et le PC cibles. |
| 10 | Voix / multimodal | Lecture vocale du navigateur et dictée navigateur facultatives ; voies locales Whisper.cpp/Piper disponibles si les exécutables et modèles sont déjà installés et configurés. | Les fichiers audio importés, l'analyse d'images et la conversation multimodale complète ne sont pas intégrés comme fonctions complètes. Les moteurs locaux réels et le comportement hors ligne restent à vérifier sur le PC cible. |
| 11 | Autonomie avancée | Permissions, supervision, journalisation, gestion d'erreurs, dégradation contrôlée et évolution sous approbation sont présents dans les blocs techniques. | L'autonomie ne doit jamais accorder de nouvelles permissions ni autoriser l'auto-modification incontrôlée. Les actions externes réelles restent soumises aux autorisations explicites. |
| 12 | JARVIS générique distribuable | Paquet Python, CLI/API/Web, diagnostic, installation Hermes épinglée, lanceur PowerShell, registre de modèles, découverte guidée et options explicites de configuration/validation Windows sont présents. La PR #72 a passé la CI complète avant fusion. | Le parcours complet n'a pas encore été exécuté sur le PC Windows cible. Le runtime réel dépend d'un fournisseur/modèle accessible ; les secrets et modèles ne sont pas téléchargés automatiquement. |

## Validation et niveaux de preuve

1. **Tests automatisés :** valident les contrats, composants, politiques et parcours simulés.
2. **CI GitHub Actions :** la suite du projet couvre Python 3.10 à 3.14, la compatibilité Windows (Python 3.12), la syntaxe PowerShell, le préflight non mutatif et un smoke test d'installation/bridge Hermes.
3. **Validation après fusion :** chaque fusion déclenche une nouvelle exécution sur `main`. Son résultat doit être consulté avant de déclarer la validation du commit fusionné terminée.
4. **Runtime réel :** nécessite un fournisseur/modèle configuré ; le smoke test Hermes ne prouve pas à lui seul que le modèle répond correctement aux demandes utilisateur.
5. **Installation Windows cible :** doit être vérifiée sur la machine réelle. La CI ne contrôle ni les ressources locales, ni les modèles installés, ni les réglages du navigateur ou du microphone.

## Interventions humaines encore nécessaires

Ces validations ne peuvent pas être exécutées fidèlement depuis le dépôt GitHub :

1. **Installation et démarrage :** exécuter `scripts/start_jarvis.ps1` sur le PC cible et confirmer que l'interface s'ouvre et que les sessions persistent après redémarrage.
2. **Fournisseur réel :** exécuter `jarvis-doctor --live` depuis l'environnement du projet ; cette opération peut contacter un service distant et consommer du quota.
3. **Modèle local :** confirmer RAM, CPU/GPU et espace disque avant de choisir un modèle ; ne pas télécharger de modèle volumineux à l'aveugle.
4. **Voix :** tester la dictée, la synthèse vocale et les moteurs locaux réellement installés ; confirmer le fonctionnement hors ligne si c'est une exigence.
5. **Mémoire :** tester consultation/enregistrement/oubli, isolation utilisateur/projet, export JSON, suppression complète, sauvegarde et restauration sur une copie ; arrêter JARVIS avant toute restauration.
6. **Confidentialité et coût :** vérifier que le fournisseur utilisé correspond au choix local/distant et qu'aucun secret n'est ajouté au dépôt.

## Priorités techniques restantes

| Priorité | Travail | Critère de clôture |
|---|---|---|
| P0 | Validation sur le PC cible | Installation, redémarrage, fournisseur réel, sessions, interface, mémoire et voix vérifiés ; compte rendu conservé. |
| P1 | Validation des fournisseurs et modèles | Essais réels des modèles déclarés ; capacités, erreurs, délais et fallback vérifiés sans secrets dans Git. |
| P1 | Gouvernance de la mémoire | Les politiques sont testées sur une copie de la base locale, y compris isolation, suppression et restauration. |
| P1 | Voix entièrement locale | Les exécutables/modèles installés fonctionnent hors ligne sur le PC cible et aucun repli distant silencieux n'a lieu. |
| P2 | Ressources personnalisées exécutables | Définir un contrat d'extension sûr pour agents/outils personnalisés, avec permissions, validation, registre persistant, sandbox et tests d'échec. Le catalogue descriptif actuel ne suffit pas. |
| P2 | Entrées multimodales | Import sécurisé de fichiers, images et audio avec limites de taille, validation de type, permissions, traitement adapté au modèle et tests. |
| P2 | Équipes d'agents en conditions réelles | Vérifier dépendances, concurrence, annulation, limites de ressources, consolidation et effets externes dans un environnement contrôlé. |
| P3 | Distribution générique | Installation propre sur machine neuve, configuration minimale, mise à jour et retour arrière documentés et testés. |

## Règles de clôture

- Ne pas refaire les audits déjà clos sans anomalie concrète.
- Ne pas confondre « présent dans le code », « CI réussie » et « testé sur le PC cible ».
- Ne jamais stocker des credentials dans Git.
- Garder le modèle local et les services externes optionnels ; aucune dépendance distante ne doit être présentée comme locale.
- Toute nouvelle fonction doit avoir des tests, une documentation à jour et un statut de validation explicite.
