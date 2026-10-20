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

Le champ `provider` reste une étiquette de catalogue. Les paramètres d'exécution facultatifs sont placés sous `configuration.provider_configuration`. Lorsqu'un modèle est choisi dans JARVIS, ces paramètres sont transmis au pont Hermes ; les requêtes sans sélection explicite continuent d'utiliser les valeurs par défaut existantes.

## Vérification

La CI couvre la résolution du modèle, le transport des paramètres et la compatibilité du contrat de runtime. Une validation réelle exige encore un endpoint accessible et un modèle configuré dans Hermes. Un endpoint déclaré dans le registre n'est pas automatiquement installé, démarré ni authentifié.

## Découverte des modèles Ollama installés

La découverte est explicite et n'est pas lancée automatiquement au démarrage. Démarre d'abord Ollama et installe les modèles souhaités ; JARVIS ne télécharge aucun modèle :

```powershell
.\.venv\Scripts\python.exe -m jarvis.intelligence.config_cli discover-ollama
.\.venv\Scripts\python.exe -m jarvis.intelligence.config_cli list
.\.venv\Scripts\python.exe -m jarvis.intelligence.config_cli validate
```

Par défaut, la commande contacte l'API indiquée par `http://127.0.0.1:11434`. Pour un autre endpoint choisi explicitement, utilise `--url` ou la variable `JARVIS_OLLAMA_URL`. Les URL avec identifiants intégrés, paramètres ou fragment sont refusées.

La commande ajoute seulement les modèles absents du registre, conserve les entrées existantes et est idempotente. Les modèles découverts ne reçoivent que la capacité `text_generation`, car l'API de tags ne prouve pas de façon fiable les capacités avancées. Le routage utilise le fournisseur Hermes `custom`, l'endpoint compatible OpenAI d'Ollama (`/v1`) et le transport `chat_completions`, sans clé API. Le transport est fixé explicitement pour ne pas hériter d'un éventuel mode global incompatible. Aucun modèle n'est téléchargé et les tests de découverte utilisent des réponses simulées.

**Limite d'exécution :** Hermes indique qu'un agent avec outils nécessite au moins 64 000 tokens de contexte ; Ollama peut démarrer avec une fenêtre bien plus petite selon la mémoire disponible. La découverte n'augmente pas automatiquement cette valeur. Vérifie la capacité de la machine et configure le contexte côté Ollama si nécessaire avant de compter sur le modèle pour les tâches agentiques.
