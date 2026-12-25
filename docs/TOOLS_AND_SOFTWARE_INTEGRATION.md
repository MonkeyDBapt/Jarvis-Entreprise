# JARVIS Enterprise — runtime des outils et intégration logicielle

## Objectif

Le runtime d'outils fournit une frontière commune et contrôlée pour les intégrations. Installer un logiciel sur le poste ne le rend pas automatiquement exécutable par JARVIS.

## Composants présents

- `Tool` : définition déclarative d'un outil, de ses capacités, de sa configuration et de ses schémas.
- `ToolRegistry` : registre spécialisé des définitions d'outils.
- `ToolIntegrationBoundary` : frontière d'exécution qui vérifie les permissions.
- `ToolEnvironment` : regroupe le registre, les adaptateurs, le catalogue de ressources et le contrôleur de sécurité.
- `ResourceCatalog` : index de découverte des ressources ; il ne remplace pas les registres spécialisés.
- `JarvisOrchestrator.list_tools()` : inventaire des outils enregistrés.
- `JarvisOrchestrator.can_execute_tool(subject_id, tool_id)` : vérification de disponibilité et de permission.
- `JarvisOrchestrator.execute_tool(subject_id, tool_id, payload)` : exécution via la frontière de sécurité, avec résultat normalisé.
- `JarvisOrchestrator.install_tool(tool, adapter)` : enregistrement d'un adaptateur revu, publication dans le catalogue et enregistrement comme capacité, sans affectation ni permission automatique.
- `ToolEnvironment.install_tool(tool, adapter)` : enregistrement bas niveau d'un adaptateur et de son descripteur, sans grant.

Le pipeline construit l'environnement d'outils et le raccorde à l'orchestrateur. L'environnement et l'orchestrateur partagent le même `SecurityController`. Une configuration ou une inscription dans le catalogue ne donne jamais, à elle seule, le droit d'exécuter un outil.

## Outils intégrés

| Identifiant | Fonction | Limites |
|---|---|---|
| `file_read` | Lecture de fichiers texte | Racine sandboxée, lecture bornée |
| `http_get` | Lecture HTTPS | Hôtes explicitement autorisés ; refus par défaut si la liste est vide |
| `github_read` | Lecture de dépôts et fichiers GitHub | Dépôts explicitement autorisés ; jeton lu depuis l'environnement |
| `system_info` | Lecture d'informations système limitées | Lecture seule |

Configuration facultative :

- `JARVIS_WORKSPACE` : racine du bac à sable de fichiers.
- `JARVIS_TOOL_ALLOWED_HOSTS` : liste séparée par virgules des hôtes Web autorisés.
- `JARVIS_TOOL_ALLOWED_GITHUB_REPOSITORIES` : liste séparée par virgules des dépôts `owner/repository` autorisés.
- `JARVIS_GITHUB_TOKEN` : jeton facultatif consommé par l'adaptateur GitHub.

La création de l'environnement n'accorde aucun droit. Les permissions doivent être accordées explicitement au sujet concerné via le contrôleur de sécurité. L'enregistrement d'une capacité n'affecte pas automatiquement cette capacité à un agent.

## Contrat d'un adaptateur

Un adaptateur doit exposer un identifiant stable `tool_id` correspondant à `Tool.id`, une méthode `execute(payload)`, des entrées/sorties bornées et aucun contournement de la frontière de permission.

L'enregistrement dynamique vérifie la correspondance entre l'identifiant de l'outil et celui de l'adaptateur. En cas d'échec, l'enregistrement est annulé. L'adaptateur doit être implémenté et revu avant son installation. Un manifeste ou un nom de paquet ne constitue pas du code exécutable.

## Parcours d'intégration d'un logiciel

1. Identifier le logiciel, sa version, son éditeur et sa source officielle.
2. Examiner licence, plateformes, dépendances, mises à jour et historique de sécurité.
3. Vérifier si une API, un SDK, un protocole ou un adaptateur existe déjà.
4. Choisir le mode d'intégration : API/SDK, CLI strictement allowlistée, API locale, navigateur, import/export ou simple métadonnée.
5. Définir les capacités, permissions, risques, dépendances et paramètres nécessaires.
6. Revoir l'adaptateur et ses permissions ; ne jamais exécuter automatiquement du code téléchargé.
7. Enregistrer l'outil initialement sans permission.
8. Accorder uniquement les droits nécessaires au sujet concerné.
9. Tester succès, refus, erreur, timeout, compatibilité et effets de bord.
10. Documenter la provenance, la version, les preuves de test et le retour arrière.

## Limites actuelles

Ne sont pas fournis par cette couche à eux seuls :

- inventaire persistant des logiciels installés sur le poste ;
- résolution automatique des dépendances ou installation/mise à jour d'applications ;
- chargement isolé et sécurisé de code tiers arbitraire ;
- protocole général de function-calling modèle-vers-outils dans Hermes/MAF ;
- sélection automatique de tout outil depuis une demande en langage naturel ;
- contrôle réel et générique du bureau (Office, navigateur, éditeur d'image, etc.).

Ces fonctions nécessitent des intégrations distinctes, des permissions explicites et des tests spécifiques. Un logiciel ne doit pas être décrit comme intégré simplement parce que ses métadonnées sont cataloguées ou que son installateur est présent.
