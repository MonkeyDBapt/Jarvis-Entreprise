# Installation guidée sous Windows

Le lanceur `scripts/start_jarvis.ps1` reste non interactif sur les opérations facultatives, sauf lorsqu'un switch est demandé. Les modèles ne sont jamais téléchargés automatiquement par ces options.

## Installer ou mettre à jour en une commande

Dans PowerShell :

```powershell
irm https://raw.githubusercontent.com/MonkeyDBapt/Jarvis-Entreprise/main/scripts/install.ps1 | iex
```

La commande installe Git, uv et Python avec winget s'ils manquent, télécharge JARVIS ou le met à jour, met Hermes à la version prévue par JARVIS, compile `app\Valko.exe`, crée ses raccourcis sur le bureau et dans le menu Démarrer, puis ouvre l'application. Elle utilise le dossier courant s'il contient JARVIS, sinon la copie trouvée dans `C:\Dev`, le dossier personnel, Documents ou le Bureau, sinon `Jarvis-Entreprise` dans le dossier personnel. Elle s'arrête sans rien modifier si plusieurs copies existent, si le dossier n'est pas sur la branche `main`, ou si la mise à jour écraserait un fichier modifié sur ce PC. Les conversations et les réglages sont gardés.

Elle n'installe ni Ollama ni modèle : voir « Options de configuration explicites ».

## Démarrage habituel

Double-clic sur l'icône **Valko** du bureau ou du menu Démarrer. `Valko.exe` démarre le serveur local sans console et affiche l'interface dans sa propre fenêtre. Fermer la fenêtre arrête le serveur, donc aussi les tâches planifiées ; la réduire laisse Valko travailler. Le journal du serveur est dans `.data\valko.log`.

`Valko.exe` est compilé sur le PC par `scripts\build_app.ps1`, avec le compilateur livré avec Windows et le composant WebView2 de Microsoft (téléchargé depuis nuget.org, empreinte vérifiée). Il n'est pas signé, mais comme il n'est pas téléchargé, SmartScreen ne s'affiche normalement pas. Un antivirus strict ou Smart App Control peut quand même le bloquer : le mode console ci-dessous reste alors utilisable. Sans le moteur WebView2 de Windows, l'interface s'ouvre dans le navigateur.

Depuis la racine du dépôt, le lanceur vérifie l'installation puis ouvre `Valko.exe`. Avec `-Console`, il garde le serveur dans la fenêtre PowerShell et ouvre le navigateur, comme avant la 1.6 :

```powershell
.\scripts\start_jarvis.ps1
.\scripts\start_jarvis.ps1 -Console
```

Si Hermes n'est pas installé, le lanceur indique la commande explicite `-InstallHermes`. Cette option télécharge le runtime Hermes épinglé par le projet, mais ne choisit pas de fournisseur ni de modèle à la place de l'utilisateur.

## Mise à jour

Dans **Paramètres > Mises à jour**, le bouton « Rechercher des mises à jour » compare la version installée à celle publiée sur GitHub. « Installer et redémarrer » lance alors `scripts\update.ps1`, sans fenêtre depuis `Valko.exe` (messages dans `.data\update.log`) ou dans une nouvelle fenêtre depuis le navigateur : téléchargement depuis la branche `main` du dépôt officiel, arrêt du serveur, installation, redémarrage. Si l'installation ou le démarrage échoue, la version précédente est remise en place et relancée. Le bouton n'apparaît que pour une copie clonée avec Git et lancée par `start_jarvis.ps1` ; sinon, les commandes à copier restent affichées. Le lanceur remplace de lui-même un ancien serveur encore ouvert. `.\scripts\start_jarvis.ps1 -Update` met à jour les paquets Python et Hermes après un `git pull` fait à la main.

## Options de configuration explicites

### Configuration guidée d'un modèle

```powershell
.\scripts\start_jarvis.ps1 -ConfigureModel
```

Le questionnaire demande les identifiants du modèle et les paramètres de routage facultatifs. Il ne demande pas et n'enregistre pas de clé API. Les secrets restent gérés par la configuration Hermes ou par les variables d'environnement.

### Découverte des modèles Ollama déjà installés

```powershell
.\scripts\start_jarvis.ps1 -DiscoverOllama
```

Ollama doit déjà être installé, démarré et accessible. La commande importe les modèles existants depuis son endpoint local ; elle ne télécharge aucun modèle. Si l'endpoint n'est pas accessible ou si le registre est invalide, le lanceur s'arrête avec un diagnostic.

### Validation réelle du fournisseur

```powershell
.\scripts\start_jarvis.ps1 -ValidateProviderLive
```

Cette option exécute `jarvis-doctor --live` avant le démarrage de l'interface. Elle peut contacter le fournisseur réellement configuré et consommer du quota ou des ressources. Elle est donc distincte du contrôle local `jarvis-doctor`, qui ne prouve pas qu'une réponse de modèle est possible.

Le contrôle `jarvis-doctor` sans `--live` valide uniquement l'état local (imports, dossier de données, registre et présence du runtime Hermes). Son résultat est libellé **« JARVIS local readiness: READY (provider not probed…) »** : il ne confirme pas qu'un modèle peut répondre. Seul le contrôle `--live` indique que la requête de test au fournisseur configuré a réussi. Même ce test ne remplace pas un essai de conversation avec chaque modèle que tu comptes utiliser.

### Délai maximal d'une requête de chat

Chaque appel au runtime Hermes utilise par défaut un délai maximal de **300 secondes**. Pour l'adapter à un modèle local plus lent ou à un fournisseur distant, définis la variable d'environnement dans le même terminal avant de démarrer JARVIS :

```powershell
$env:JARVIS_HERMES_TIMEOUT_SECONDS = "600"
.\scripts\start_jarvis.ps1
```

La valeur configurée doit être comprise entre 1 et 3 600 secondes. Si une requête fournit explicitement son propre délai, celui-ci est prioritaire. Le diagnostic `jarvis-doctor --live` utilise son option `--timeout` (30 secondes par défaut).

### Petit modèle Ollama sans carte graphique

Hermes envoie environ 12 000 tokens d'instructions et d'outils avec chaque message. Sur un PC sans carte graphique, Ollama n'accepte souvent que 4 096 tokens. JARVIS lit le contexte réellement servi par Ollama et passe en **profil allégé** sous 32 768 tokens : les réponses arrivent, mais Hermes n'utilise plus aucun outil, même ceux ouverts dans l'écran Sécurité.

Pour retrouver la recherche web et les outils que tu as ouverts, augmente « Context length » dans les réglages d'Ollama (32 768 ou plus) si le PC a assez de mémoire. La variable `JARVIS_HERMES_PROFILE` force un profil : `auto` (par défaut), `light` ou `full`.

### Combinaison possible

Les options peuvent être combinées lorsqu'elles sont pertinentes :

```powershell
.\scripts\start_jarvis.ps1 -InstallHermes -ConfigureModel -DiscoverOllama -ValidateProviderLive
```

N'utilise pas `-DiscoverOllama` si Ollama n'est pas installé et démarré. Si tu utilises un fournisseur non-Ollama, passe plutôt par `-ConfigureModel` et configure le fournisseur dans Hermes.

## Prévalidation sans installation

```powershell
.\scripts\start_jarvis.ps1 -CheckPythonOnly
```

Cette vérification ne crée pas d'environnement virtuel, ne configure pas de modèle et ne lance pas le serveur.


## Vérification du démarrage de l'interface

Le lanceur vérifie si le port 8080 héberge déjà JARVIS. Si oui, il affiche l'interface existante sans lancer un second serveur. Sinon, il démarre le serveur, attend une réponse valide de `/health`, puis affiche l'interface. Si le port est occupé par un autre service, il s'arrête avec un message explicite.
