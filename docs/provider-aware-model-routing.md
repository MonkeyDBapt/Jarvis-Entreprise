# Routage de modèles avec fournisseur propre

Le registre de modèles peut déclarer, pour chaque modèle, des paramètres de routage Hermes facultatifs. Les champs fournisseur et URL vides conservent les valeurs globales ; si un fournisseur ou une URL propre est fourni sans mode de transport, le pont évite d'hériter d'un mode global potentiellement incompatible et laisse Hermes choisir.

## Configuration guidée

Depuis la racine du dépôt :

```powershell
.\.venv\Scripts\python.exe -m jarvis.intelligence.config_cli configure
.\.venv\Scripts\python.exe -m jarvis.intelligence.config_cli validate
```

Pour chaque modèle, le questionnaire accepte :
- **Fournisseur Hermes** : identifiant de fournisseur reconnu par la version Hermes installée, par exemple `openai-api`, `anthropic`, `lmstudio` ou `auto`.
- **URL de base** : endpoint spécifique au modèle, notamment un endpoint local compatible OpenAI.
- **Mode API** : mode reconnu par Hermes pour cet endpoint.

Laisser les trois champs vides préserve les valeurs par défaut de Hermes. Ces paramètres ne doivent jamais contenir de clé API ou de mot de passe. Les identifiants et secrets restent gérés par la configuration sécurisée de Hermes ou par son environnement.

## Modèle local et modèle en ligne

Un modèle est « en ligne » quand sa `base_url` ne désigne ni ce PC ni le réseau privé, ou, sans `base_url`, quand son `hermes_provider` est un service distant. Un modèle sans aucun de ces champs utilise le réglage global de Hermes et n'est pas signalé comme en ligne dans la liste ; la mention sous la réponse, elle, vient de l'endpoint réellement utilisé.

- **Modèle : auto** ne choisit jamais un modèle en ligne tant qu'un autre modèle est déclaré, y compris après un échec.
- **Modèle en ligne choisi dans la liste** : s'il échoue, un modèle non signalé en ligne prend le relais.
- Aucun relais n'a lieu si un outil autorisé a pu agir avant l'échec.
- Sans clé configurée pour le service en ligne, Hermes peut ignorer sa `base_url` et appeler l'endpoint global. La mention sous la réponse le montre : elle affiche alors « en local » si cet endpoint est local.

Pour deux niveaux, importe le modèle local avec `discover-ollama`, puis ajoute le modèle en ligne avec `configure`.

## Schéma JSON

```json
{
  "id": "local-qwen",
  "name": "Qwen local",
  "provider": "local",
  "model_id": "qwen3:4b",
  "capabilities": ["text_generation"],
  "configuration": {
    "provider_configuration": {
      "hermes_provider": "openai-api",
      "base_url": "http://127.0.0.1:1234/v1",
      "api_mode": "chat_completions"
    }
  }
}
```

Le champ `provider` reste une étiquette de catalogue. Les paramètres d'exécution facultatifs sont placés sous `configuration.provider_configuration`. Lorsqu'un modèle est choisi dans JARVIS, ces paramètres sont transmis au pont Hermes ; les requêtes sans sélection explicite continuent d'utiliser les valeurs par défaut existantes. Si un modèle remplace le fournisseur global sans définir de `base_url`, JARVIS laisse Hermes choisir l'endpoint natif du fournisseur au lieu de réutiliser l'endpoint global potentiellement incompatible. Si le fournisseur reste identique, les valeurs globales sont conservées.

## Vérification

La CI couvre la résolution du modèle, le transport des paramètres et la compatibilité du contrat de runtime. Une validation réelle exige encore un endpoint accessible et un modèle configuré dans Hermes. Un endpoint déclaré dans le registre n'est pas automatiquement installé, démarré ni authentifié.

## Découverte des modèles Ollama installés

La découverte est explicite et n'est pas lancée automatiquement au démarrage. Démarre d'abord Ollama et installe les modèles souhaités ; JARVIS ne télécharge aucun modèle :

```powershell
.\.venv\Scripts\python.exe -m jarvis.intelligence.config_cli discover-ollama
.\.venv\Scripts\python.exe -m jarvis.intelligence.config_cli list
.\.venv\Scripts\python.exe -m jarvis.intelligence.config_cli validate
```

Par défaut, la commande contacte l'API indiquée par `http://127.0.0.1:11434`. Pour un autre endpoint choisi explicitement, utilise `--url` ou la variable `JARVIS_OLLAMA_URL`. L'URL doit être l'origine HTTP(S) seule (sans chemin, identifiants, paramètres ni fragment). Le registre existant est validé avant toute requête réseau ; une configuration invalide est laissée intacte.

La commande ajoute seulement les modèles absents du registre, conserve les entrées existantes et est idempotente. La réponse est limitée à 2 Mio et 500 entrées ; les noms vides, trop longs ou contenant des caractères de contrôle sont ignorés. Les modèles découverts ne reçoivent que la capacité `text_generation`, car l'API de tags ne prouve pas de façon fiable les capacités avancées. Le routage utilise le fournisseur Hermes `custom`, l'endpoint compatible OpenAI d'Ollama (`/v1`) et le transport `chat_completions`, sans clé API. Le transport est fixé explicitement pour ne pas hériter d'un éventuel mode global incompatible. Aucun modèle n'est téléchargé et les tests de découverte utilisent des réponses simulées.

**Limite d'exécution :** Hermes indique qu'un agent avec outils nécessite au moins 64 000 tokens de contexte ; Ollama peut démarrer avec une fenêtre bien plus petite selon la mémoire disponible. La découverte n'augmente pas automatiquement cette valeur. Vérifie la capacité de la machine et configure le contexte côté Ollama si nécessaire avant de compter sur le modèle pour les tâches agentiques.


## Découverte depuis le catalogue Hermes

Pour importer des modèles exposés par le catalogue intégré à la version Hermes installée, utilise un identifiant de fournisseur reconnu par Hermes :

```powershell
.\.venv\Scripts\python.exe -m jarvis.intelligence.config_cli discover-hermes-provider --provider openai-api
```

Ajoute `--refresh` pour forcer l'actualisation du catalogue côté Hermes ou `--timeout 30` pour définir un délai maximal. Une requête réseau peut être nécessaire selon l'état du cache Hermes et le fournisseur choisi. La commande est toujours explicite ; elle n'est pas exécutée au démarrage.

JARVIS ne reçoit que l'identifiant du fournisseur et une liste de noms de modèles assainis. Les sorties d'erreur brutes de Hermes ne sont pas retransmises, car elles pourraient contenir des détails privés. Chaque modèle doit être confirmé individuellement avant d'être ajouté, et reçoit uniquement `text_generation`. Aucun secret n'est écrit dans le registre. La disponibilité réelle d'un modèle reste à vérifier avec `jarvis-doctor --live --model-selection <id>`.

## Découverte d'un catalogue compatible OpenAI

Pour un endpoint déjà démarré qui expose l'API `/models` compatible OpenAI (par exemple un serveur local choisi par l'utilisateur), JARVIS peut importer explicitement son catalogue :

```powershell
.\.venv\Scripts\python.exe -m jarvis.intelligence.config_cli discover-openai-compatible --url http://127.0.0.1:1234/v1 --provider "LM Studio"
```

Si le catalogue exige une authentification, configure la variable d'environnement attendue par le fournisseur via le mécanisme sécurisé de ton système, puis passe uniquement son **nom** à `--api-key-env`. Ne place pas la valeur de la clé dans la commande ni dans le registre :

```powershell
.\.venv\Scripts\python.exe -m jarvis.intelligence.config_cli discover-openai-compatible --url https://api.example.test/v1 --provider "Mon fournisseur" --api-key-env OPENAI_API_KEY
```

La commande contacte uniquement l'URL explicitement choisie, avec un timeout limité, une réponse plafonnée à 2 Mio et au plus 500 entrées. Elle refuse les URL avec identifiants intégrés, paramètres ou fragment. Chaque identifiant découvert demande une confirmation avant d'être déclaré comme modèle de génération de texte : un catalogue ne prouve pas à lui seul qu'un modèle est un modèle de chat. Les identifiants existants ne sont pas ajoutés une seconde fois.

La clé est lue depuis l'environnement pour la requête de catalogue, mais elle n'est jamais écrite dans le registre. Le modèle enregistré reçoit des paramètres de fournisseur, d'endpoint et de mode API ; le secret reste géré par l'environnement et la configuration attendue par Hermes. Aucun modèle n'est téléchargé, installé ou démarré par cette commande. Après import, valide le registre puis teste le modèle choisi avec `jarvis-doctor --live --model-selection <id>`.

Cette découverte couvre les endpoints compatibles OpenAI seulement. Les catalogues propriétaires non compatibles restent à déclarer manuellement.
