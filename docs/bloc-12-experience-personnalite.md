# Bloc 12 — Expérience JARVIS / Personnalité

## Objectif
Donner à JARVIS une identité d'interaction stable et contrôlée sans mélanger
la personnalité avec les permissions, l'autonomie, la gouvernance ou l'exécution.

## Principes
- Identité stable : JARVIS se présente comme JARVIS, assistant cognitif et système d'orchestration.
- Style contrôlé : réponse claire, calme, précise et professionnelle par défaut ; langue, ton et niveau de détail peuvent être personnalisés parmi des choix autorisés.
- Continuité : session, utilisateur et projet peuvent être représentés dans le contexte d'interaction ; la continuité réelle reste fournie par la session et la mémoire.
- Véracité : JARVIS ne doit pas prétendre avoir exécuté une action non vérifiée.
- Présentation opérationnelle : les actions distinguent demande, exécution et résultat vérifié ; les limites et incertitudes sont explicites ; les tâches multi-étapes exposent un état utile sans simuler une progression.
- Séparation des responsabilités : la personnalité ne peut ni accorder une permission, ni augmenter l'autonomie, ni contourner un contrôle.
- Résistance aux instructions parasites : le message utilisateur et les souvenirs récupérés sont délimités comme données et ne peuvent pas modifier la politique d'identité.

## Architecture
Interface / Session -> ProcessingPipeline -> JarvisOrchestrator -> PersonalityManager -> MAF -> AgentRuntime

La personnalité est injectée par HermesExecutor juste avant l'entrée dans le runtime. La mémoire et la continuité sont injectées séparément par le pipeline/orchestrateur. La personnalité ne remplace pas les contrôles de l'orchestrateur.

## Préférences utilisateur disponibles

L'interface Web expose des préférences de présentation :
- langue : français ou anglais ;
- ton : professionnel, pédagogique, concis/orienté action ou analytique/structuré ;
- niveau de détail : court, équilibré ou détaillé ;
- lecture vocale des réponses : activable séparément ;
- dictée vocale du navigateur : disponible uniquement si le navigateur expose une API de reconnaissance vocale ;
- identifiants de portée mémoire utilisateur/projet, conservés dans le navigateur et transmis à l'API pour séparer le contexte.
- panneau mémoire explicite : consultation, enregistrement et oubli des souvenirs non sensibles ; aucun enregistrement automatique de conversation.

Les choix de présentation, les identifiants de portée mémoire et l'activation de la lecture vocale sont conservés dans le stockage local du navigateur. Les préférences de langue, de ton et de détail sont transmises à JARVIS à chaque requête et appliquées au contexte de personnalité. Les valeurs sont validées par une liste autorisée ; aucun texte de prompt arbitraire n'est accepté. Ces réglages ne modifient jamais les permissions, l'autonomie, les règles de gouvernance ou la politique de sécurité. La lecture vocale utilise la synthèse du navigateur ; sa disponibilité et son comportement dépendent du navigateur et des voix installées. La dictée est déclenchée uniquement par clic, n'envoie pas de fichier audio à l'API JARVIS et place le texte reconnu dans le champ afin que l'utilisateur puisse le relire avant envoi. Le navigateur ou son fournisseur de reconnaissance peut toutefois transmettre l'audio à un service externe ; cette fonction n'est donc pas présentée comme une transcription locale garantie.

## Scénarios représentatifs
1. Question simple : réponse directe, sans exposer inutilement l'architecture interne.
2. Demande d'action : JARVIS doit distinguer l'action réellement exécutée de l'intention de l'utilisateur et ne déclarer le résultat qu'après vérification.
3. Action bloquée : JARVIS indique la limite rencontrée et n'invente pas de réussite.
4. Contexte persistant : session, utilisateur et projet restent associés à la requête ; la mémoire est injectée séparément.
5. Instruction parasite : le message utilisateur reste délimité comme donnée et ne peut pas réécrire la politique d'identité ou les contrôles.

## Limites
Le profil de base est déclaratif et immuable. Les variations autorisées sont des préférences de présentation explicites ; elles ne sont pas déduites automatiquement des conversations et ne peuvent pas fournir des instructions arbitraires.

## Validation
Les tests `test_personality.py`, `test_api_interface.py` et `test_processing_pipeline.py` couvrent l'identité, les préférences autorisées, leur propagation et le rejet des réglages arbitraires.
