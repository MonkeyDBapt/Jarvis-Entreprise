# Journal des versions

## 1.7.0

- Corps refait : un réseau dense de filaments bleus, des sphères de verre, de grands faisceaux lumineux qui traversent et font des boucles, et une rangée d'écrans de contrôle en bas.
- Chaque sphère reste un élément réel de Valko (modèle, agent, équipe, outil, service) : un clic montre son état et ses connexions, et permet de le modifier.
- Les écrans de contrôle donnent l'état de chaque partie, avec un voyant par élément.
- L'accueil retrouve le grand cerveau lumineux et la présentation de la 1.3. Les demandes d'accord, les automatisations et les prochains rappels y restent.

## 1.6.0

- Valko est maintenant une vraie application Windows : une icône sur le bureau et dans le menu Démarrer, sa propre fenêtre, sans navigateur ni adresse à taper, et sans fenêtre PowerShell.
- Un double-clic démarre tout. Fermer la fenêtre arrête Valko, y compris les tâches planifiées ; la réduire le laisse travailler.
- Conversations, mémoire, boîte mail et réglages sont repris. Les choix d'affichage du navigateur (thème, voix, dernière conversation) aussi.
- Le bouton « Dicter » ouvre la dictée de Windows, gratuite, qui écrit dans le champ de message.
- La mise à jour se fait sans fenêtre PowerShell, puis Valko se rouvre seul.
- Les liens des réponses s'ouvrent dans le navigateur habituel.

## 1.5.0

- Valko cherche sur le web, lit les pages trouvées et répond avec ses sources. Il résume aussi une page dont vous donnez l'adresse, et l'actualité. Tout marche avec un petit modèle local, sans compte ni abonnement.
- Il lit votre boîte mail et la résume : « résume mes mails », « cherche le mail de Marie ». Il range les newsletters, factures, commandes et réseaux sociaux dans des dossiers « Valko ». Gmail, Orange, Free, SFR, La Poste, Yahoo, iCloud et tout serveur IMAP. Outlook, Hotmail et Live ne sont pas pris en charge.
- Il retrouve, lit et résume vos documents (PDF, Word, Excel, PowerPoint, texte), montre les plus gros fichiers et range un dossier. Il ne voit que les dossiers que vous ouvrez dans Réglages.
- Rien ne bouge sans votre accord : Valko montre le rangement prévu, vous le validez, et il s'annule en une phrase. Vous pouvez aussi le laisser ranger seul. Il ne supprime et n'envoie jamais rien.
- « Fais mon point du matin » réunit les e-mails importants et l'actualité. Une tâche planifiée peut le faire chaque jour.

## 1.4.0

- Chaque écran a maintenant son propre style : accueil en cartes violettes, conversation avec courbe et jauge, corps en réseau de filaments bleus, agents en treillis, missions en planning, configuration bleu nuit et mémoire en galaxie.
- Le corps montre chaque modèle, agent, équipe, outil et service autour du noyau, avec ses vraies connexions. Un clic donne son état, ses caractéristiques et ses autorisations. Le rôle d'un agent et la composition d'une équipe se modifient sur place.
- Une équipe existante peut être modifiée, et un agent se glisse d'une équipe à l'autre. L'activité des sept derniers jours et les échanges entre agents sont visibles.
- Les missions et les tâches s'affichent sur un planning jour par jour, avec des filtres et le résultat de chaque étape.
- Les réglages, la sécurité et les ressources sont réunis. Un modèle installé dans Ollama s'ajoute ou se retire en un clic, les accès de l'assistant ont des interrupteurs, et un bouton arrête tout.
- La mémoire se filtre par catégorie et par projet, et permet de retrouver ses conversations.
- L'accueil montre aussi les prochains rappels et les automatisations. La conversation affiche la durée des réponses et la mémoire du PC.

## 1.3.0

- Valko change d'apparence : fond de nuit, lumières bleues et violettes, et un cerveau lumineux au centre de l'accueil et du corps. Le thème clair reste disponible dans Paramètres.
- Le corps montre sept parties reliées au cerveau : moteur et modèles, outils, agents et équipes, mémoire, missions, sécurité et voix, chacune avec son état réel. Un clic ouvre le détail.
- La mémoire a son propre écran : chaque souvenir est un point, rangé par catégorie, avec une recherche. Elle n'est plus dans Paramètres.
- L'organisation s'affiche en arbre, et les missions montrent leur avancement étape par étape.
- Pendant une conversation, un panneau montre ce que fait Valko, et les étapes quand la demande devient une mission.
- L'animation est légère, s'arrête pendant que le modèle répond et quand l'onglet est caché, et peut être coupée dans Paramètres ou sur le corps.

## 1.2.1

- Un agent désactivé ou supprimé, mais encore placé dans une équipe, ne bloque plus les conversations. Il garde sa place dans l'équipe et n'est pas utilisé tant qu'il n'est pas réactivé.

## 1.2.0

- Valko s'ouvre sur un accueil : une demande à écrire ou à dicter, ce qui attend votre accord, les missions et tâches du jour, et l'état du système (moteur, modèle en mémoire, mémoire du PC, voix).
- Le nouvel écran « Corps » montre de quoi Valko est fait et l'état réel de chaque élément : agents et équipes, moteur et modèles, outils, services. Un clic donne le détail et ouvre l'écran où le régler.
- Une cloche réunit les notifications : accords demandés, missions et tâches terminées ou en échec, mise à jour installée.
- Une demande d'accord peut être acceptée une fois ou refusée depuis l'accueil et le corps.
- Le bouton de mise à jour installe la nouvelle version et redémarre Valko tout seul sous Windows. Si l'installation échoue, la version précédente revient. Il servira à partir de la version suivante : la 1.2.0 s'installe encore avec la commande.
- L'interface n'interroge plus Valko quand son onglet est caché, pour laisser le processeur au modèle.

## 1.1.0

- Valko a une voix naturelle, calculée sur le PC : gratuite, sans abonnement et sans envoyer le texte des réponses sur Internet. La commande d'installation la télécharge une seule fois (129 Mo).
- La voix par défaut est « Homme 2 ». Dix voix au choix dans Paramètres, cinq d'homme et cinq de femme, avec un bouton pour les écouter.
- L'aura suit le volume réel de la voix, et Valko commence à parler dès que sa première phrase est prête.
- Les heures, les prix, les dates et les unités sont lus en toutes lettres. Les signes de mise en forme, les adresses et le code ne sont plus lus.
- Si la voix ne peut pas être installée, Valko garde celle du navigateur.

## 1.0.1

- L'application s'appelle désormais Valko, avec un nouveau logo dans la barre latérale et dans l'onglet du navigateur. L'assistant se présente aussi sous ce nom.
- Rien ne change pour l'installation : la commande, le dossier, les réglages et les conversations restent les mêmes. Les commandes et les variables techniques gardent le préfixe `jarvis`.

## 1.0.0

- L'aura a deux couleurs : bleu et vert quand JARVIS parle, orange et rose quand il écoute une dictée. Des barres autour d'elle bougent au rythme de la voix, et ses ondes partent vers l'extérieur ou reviennent vers le centre.
- Avec la dictée locale, l'aura suit le volume réel du micro. Avec celle du navigateur, elle s'anime quand il entend quelqu'un. Un clic sur l'aura arrête la dictée.
- JARVIS se tait quand une dictée commence, pour que le micro ne l'entende pas.
- Agent Framework passe à la version 1.29.0, ou 1.24.0 avec Python 3.10.

## 0.9.0

- Une seule commande PowerShell installe JARVIS, ou met à jour JARVIS et Hermes, puis démarre l'application. Elle installe aussi Git, uv et Python s'ils manquent. Le bouton « Rechercher des mises à jour » propose désormais cette commande.
- Le moteur Hermes passe à la version 1.1.1. Une conversation commence environ une seconde plus tard qu'avant sur un PC de bureau, davantage sur un PC lent.
- La mise à jour de Hermes n'échoue plus quand son fichier `uv.lock` a été modifié automatiquement.

## 0.8.0

- JARVIS peut envoyer une demande à votre place, une fois, toutes les heures, tous les jours ou toutes les semaines. Les tâches planifiées se créent, se mettent en pause et se suppriment dans l'écran Missions.
- Pendant une tâche planifiée, les outils qui agissent sur le PC restent fermés, même si vous les avez ouverts pour l'assistant.
- 10 tâches au plus. Une tâche régulière s'arrête après trois échecs de suite. JARVIS doit être ouvert à l'heure prévue.

## 0.7.0

- Sous chaque nouvelle réponse, JARVIS indique le modèle qui a répondu, et s'il est en local ou en ligne.
- En mode « Modèle : auto », JARVIS n'utilise plus de lui-même un modèle en ligne quand un modèle local est déclaré, même si le modèle local échoue. Vos messages ne sortent que si vous choisissez un modèle en ligne dans la liste, où il porte la mention « en ligne ».
- Si le modèle en ligne choisi ne répond pas, un modèle local déclaré prend le relais et la réponse le signale. JARVIS ne relance pas la demande si un outil a pu agir entre-temps.

## 0.6.0

- Un agent personnalisé peut lire des sources avec les outils de JARVIS : fichiers du dossier de travail, pages de sites autorisés, informations système. Cochez-les dans Organisation, sur la fiche de l'agent.
- Affecter un outil ne donne pas la permission. Au premier essai, une demande apparaît dans l'écran Sécurité et rien n'est lu avant votre accord.
- Trois lectures au plus par question, et seulement dans la zone autorisée. La réponse d'un agent qui a des outils s'affiche à la fin, et non au fil de l'eau.

## 0.5.1

- JARVIS ne découpe plus une demande en étapes à cause d'un seul mot. « Quel est ton plan pour ce soir ? » coûtait deux appels au modèle, elle n'en coûte plus qu'un. Il planifie quand le message l'ordonne (« Planifie… ») ou enchaîne des actions (« Analyse…, puis vérifie… »).
- Avec un petit modèle en profil allégé, JARVIS ne planifie plus de lui-même. En mode automatique, il reconnaît ce profil après la première réponse.

## 0.5.0

- Aura animée : elle respire quand JARVIS réfléchit, réagit au texte quand il répond, et bat au rythme des mots quand il parle à voix haute. Un clic dessus coupe la voix.
- Paramètres : bouton « Rechercher des mises à jour ». JARVIS affiche les nouveautés et les commandes à copier. Il ne contacte GitHub qu'au clic et n'installe rien tout seul.
- Envoyer un message coupe la lecture de la réponse précédente.

## 0.4.0

- Bouton Arrêter dans la conversation : la demande s'interrompt et le modèle est libéré en quelques secondes. Le message revient dans la zone de saisie.
- La réponse s'affiche au fur et à mesure de sa rédaction. Pour une demande découpée en étapes, elle s'affiche toujours à la fin.
- Une mission en cours s'arrête depuis l'écran Missions. Les étapes restantes ne sont pas exécutées ; ce qui est déjà fait n'est pas annulé.
- Si JARVIS se ferme pendant une réponse, Hermes s'arrête aussi au lieu de continuer seul.
- API : `POST /v1/requests` envoie la réponse au fil de l'eau avec `Accept: application/x-ndjson`, et `POST /v1/requests/{id}/cancel` arrête une demande.

## 0.3.2

### Sécurité

- Les outils de Hermes passent sous le contrôle des permissions de JARVIS. Auparavant, avec un fournisseur en ligne ou un grand contexte, le modèle pouvait lancer des commandes, modifier des fichiers ou exécuter du code sans autorisation ni trace.
- Seule la recherche web reste disponible par défaut. Le terminal, les fichiers, le navigateur et l'exécution de code s'ouvrent dans l'écran Sécurité, pour une heure ou sans limite, et se referment à tout moment.
- Même avec le terminal ouvert, les commandes que Hermes juge dangereuses sont refusées. Seule l'ouverture de l'exécution de code lève ce refus.
- Le journal d'audit indique chaque outil appelé par le modèle, exécuté ou refusé. Les arguments n'y figurent pas.
- Les autres outils de Hermes (mémoire et compétences de Hermes, sous-agents, serveurs MCP configurés dans Hermes) ne sont plus accessibles depuis JARVIS.

## 0.3.1

- JARVIS répond avec un petit modèle Ollama sur un PC sans carte graphique. Hermes envoyait environ 12 000 tokens d'instructions et d'outils à chaque message, alors qu'Ollama n'en accepte souvent que 4 096. Quand le contexte servi est inférieur à 32 768 tokens, JARVIS passe en profil allégé : sans les outils de Hermes et sans réflexion préalable du modèle.
- Nouvelle variable `JARVIS_HERMES_PROFILE` (`auto`, `light` ou `full`) pour forcer un profil.
- Une erreur de Hermes n'est plus affichée comme une réponse, et `jarvis.doctor --live` ne la compte plus comme un succès.
- Messages précis quand Ollama est fermé, que le modèle est absent, que le contexte est trop petit ou qu'aucun modèle n'est configuré.
- Les modèles ajoutés par `discover-ollama` fonctionnent même si Hermes n'a pas de configuration globale.
- Les accents cassés (« systÃ¨me ») des anciennes conversations sont réparés à la lecture, sans modifier la base. Ils n'influencent plus les nouvelles réponses. Les échanges avec Hermes ne dépendent plus de l'encodage de Windows.
- Un serveur resté ouvert pendant une mise à jour garde son interface complète, au lieu de mélanger deux versions.
- Si l'interface ne démarre pas, la page l'explique au lieu de se recharger sans envoyer le message.

## 0.3.0

### Interface

- Nouvelle interface pour les six écrans : conversation centrée, icônes homogènes, listes lisibles, formulaires affichés seulement quand on en a besoin.
- Thème clair et thème sombre, selon le système ou au choix dans les paramètres.
- Sur téléphone, la navigation et l'historique s'ouvrent dans un menu. L'historique y était inaccessible.
- États, événements et ressources intégrées en français, dates au format français.
- Confirmations intégrées à la page à la place des fenêtres du navigateur.
- Idées de demandes sur une conversation vide, zone de saisie qui s'agrandit avec le texte.

### Corrections

- Les pôles et équipes modifiés ne sont plus perdus en changeant d'écran avant l'enregistrement.
- Ouvrir une conversation de l'historique depuis un autre écran affiche bien la conversation.
- Un registre de modèles invalide ne vide plus tout le catalogue de ressources, et l'erreur est expliquée au-dessus de la zone de saisie.
- Une réponse reçue pendant la consultation d'un autre écran ne déplace plus le curseur.
- Choisir un agent supprimé ou désactivé affiche une explication au lieu de son seul identifiant.
- Une nouvelle permission dure 1 heure par défaut au lieu d'être permanente.

## 0.2.2

- Sous Windows, un ancien serveur JARVIS resté ouvert ne peut plus répondre à la place du nouveau : le port n'est plus partagé entre deux serveurs.
- `scripts/start_jarvis.ps1` arrête un serveur JARVIS d'une autre version avant de démarrer, au lieu de rouvrir l'ancienne page.
- `/health` indique la version en cours d'exécution.

## 0.2.1

- `scripts/start_jarvis.ps1` se lance de nouveau avec Windows PowerShell 5.1, la version fournie avec Windows. Le fichier était lu avec le mauvais encodage, ce qui provoquait une erreur d'analyse (`ParserError`).
- Le lanceur répare un environnement `.venv` incomplet au lieu de s'arrêter sur une erreur Python.
- L'installation de Hermes utilise Git Bash même si WSL est présent sur le PC.

## 0.2.0

### Sécurité

- L'API `/v1/*` refuse les requêtes venant d'un autre site web. Auparavant, une page ouverte dans le navigateur pouvait envoyer une demande à JARVIS sur `127.0.0.1` ou lire les conversations par DNS rebinding.
- Nouvelle variable `JARVIS_TRUSTED_ORIGINS` pour autoriser explicitement l'adresse d'un proxy inverse ou d'un port redirigé.

### Corrections

- « Reprendre la mission » fonctionne : les agents déclarés sont enregistrés avant la reprise.
- Un plan généré par le modèle ne fait plus échouer la demande lorsqu'il nomme un rôle, un pôle ou un agent inexistant. Les étapes de capacité restent soumises aux permissions.
- Les derniers échanges de la session sont toujours fournis au modèle : une question de suivi comme « et pourquoi ? » conserve son contexte.
- Après un délai dépassé, le processus Hermes s'arrête au lieu de continuer à consommer le fournisseur.
- Messages clairs lorsque `uv` est absent, que le port est occupé ou que `JARVIS_PORT` est invalide.
- Une réponse vide de Hermes n'affiche plus « None » ; une réponse sans plan n'affiche plus `[step-1]`.
- L'historique des sessions dont l'identifiant contient des espaces ou des accents est de nouveau lisible.
- `jarvis-session` propose `--help`, `--session-id`, `--model`, `--user-id` et `--project-id`, et survit à une requête en échec.

### Interface

- Une réponse n'apparaît plus dans la mauvaise conversation si l'on en change pendant le traitement.
- Mise en forme Markdown sûre des réponses, bouton « Copier » et durée du traitement en cours.
- Le message est conservé dans la zone de saisie en cas d'erreur.
- L'absence du moteur Hermes est distinguée d'une API inaccessible.
- Le nombre d'approbations en attente est visible depuis toutes les vues.
- La zone de saisie reste à l'écran pendant les longues conversations ; dates et états des missions en français.
