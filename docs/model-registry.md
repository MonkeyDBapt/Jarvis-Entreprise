# Configuration locale du registre de modèles

## Objectif

JARVIS peut choisir automatiquement un modèle compatible lorsque le registre local est renseigné. Il peut aussi utiliser un modèle choisi explicitement depuis les réglages de l'interface Web.

Le registre décrit des modèles que le runtime Hermes sait déjà appeler. Les commandes de découverte Ollama et des endpoints compatibles OpenAI peuvent importer des modèles déjà présents sur un service choisi, sans les télécharger. Le registre ne configure pas les credentials du fournisseur et ne stocke aucune clé API.

## Installation de la configuration

Le moyen recommandé évite d'éditer le JSON à la main. Depuis le terminal de l'environnement virtuel, lance :

```powershell
.\.venv\Scripts\python.exe -m jarvis.intelligence.config_cli configure
.\.venv\Scripts\python.exe -m jarvis.intelligence.config_cli list
.\.venv\Scripts\python.exe -m jarvis.doctor
```

Le questionnaire demande le nom du modèle, son identifiant exact accepté par Hermes, une étiquette de fournisseur, le type et les capacités déclarées. Il n'enregistre aucun credential. Si plusieurs modèles sont disponibles, le questionnaire permet de les ajouter un par un. Les capacités doivent correspondre aux fonctions réellement prises en charge.

Le fichier par défaut est **.data/models.json**. Pour utiliser un autre emplacement, définis la variable d'environnement **JARVIS_MODELS_CONFIG** avant de lancer JARVIS. Le fichier **config/models.example.json** reste disponible comme exemple manuel ; si tu le copies, remplace l'identifiant d'exemple avant utilisation. Pour importer des modèles déjà installés dans Ollama, utilise `python -m jarvis.intelligence.config_cli discover-ollama`. Pour un endpoint explicitement choisi qui expose un catalogue compatible OpenAI, utilise `python -m jarvis.intelligence.config_cli discover-openai-compatible --url http://127.0.0.1:1234/v1 --provider "LM Studio"`. Les deux commandes sont explicites et ne téléchargent aucun modèle. Guide détaillé : [routage et découverte](provider-aware-model-routing.md).

## Schéma

- `id` : identifiant stable unique dans JARVIS ; c'est celui utilisé par le sélecteur de l'interface.
- `name` : nom lisible.
- `provider` : étiquette du fournisseur déjà configuré dans Hermes, par exemple `local` ou le nom d'un service.
- `model_id` : identifiant transmis à Hermes pour exécuter le modèle.
- `model_type` : `llm`, `reasoning`, `embedding`, `reranking` ou `multimodal`.
- `capabilities` : valeurs parmi `text_generation`, `reasoning`, `tool_use`, `vision`, `audio_input`, `audio_output`, `embeddings` et `reranking`.
- `description` : description facultative.
- `configuration` : objet de configuration déclarative facultatif ; n'y place jamais de clé, jeton ou mot de passe.
- `configuration.secret_refs` : références externes uniquement, par exemple `env:JARVIS_PROVIDER_API_KEY`, `keyring:jarvis/provider` ou `secret://coffre/nom`. Les valeurs brutes sont rejetées. Ces références ne sont pas résolues automatiquement par le runtime à ce stade ; elles documentent une source externe et ne remplacent pas la configuration du fournisseur dans Hermes.

Déclare uniquement les capacités réellement prises en charge. Une capacité déclarée à tort peut conduire le routeur à sélectionner un modèle inadapté.

## Comportement

- Sans fichier de registre ou sans modèles déclarés, JARVIS continue d'utiliser le modèle par défaut de Hermes ; le routage automatique du registre reste désactivé.
- Avec un registre valide, le sélecteur de l'interface affiche les modèles capables de générer du texte.
- Le choix « Automatique (JARVIS) » permet au cœur décisionnel de sélectionner un modèle compatible selon les capacités déduites de la demande.
- Un modèle choisi explicitement est prioritaire sur la sélection automatique.
- Le registre est chargé au démarrage de l'orchestrateur et validé strictement. Les clés inconnues et les capacités non reconnues sont rejetées.

## Vérification

```powershell
jarvis-doctor
jarvis-doctor --live
```

Le premier diagnostic vérifie le fichier et le registre sans contacter le fournisseur. Le second envoie une vraie requête au modèle par défaut configuré dans Hermes ; il peut nécessiter un fournisseur actif et peut consommer des ressources ou du quota. Il ne remplace pas un test de chaque modèle listé.

## Limites actuelles

La découverte automatique au démarrage est volontairement désactivée. `discover-ollama` interroge l'endpoint Ollama choisi ; `discover-openai-compatible` interroge l'endpoint `/models` d'une base HTTP(S) explicitement choisie. Les deux importent uniquement des modèles déjà disponibles et ne les téléchargent pas. Pour les catalogues compatibles OpenAI, chaque modèle doit être confirmé manuellement avant d'être déclaré comme modèle de génération de texte. Les catalogues Hermes propriétaires et les fournisseurs non compatibles restent à déclarer manuellement. Les identifiants doivent correspondre à une configuration Hermes fonctionnelle. Le routage et le sélecteur Web ne garantissent pas qu'un fournisseur répond réellement avant le premier appel.

## Tester un modèle précis

Pour vérifier une vraie requête vers un modèle enregistré, utilise son identifiant stable JARVIS (pas son identifiant fournisseur) :

```powershell
jarvis-models list
jarvis-doctor --live --model-selection local-qwen
```

Cette commande envoie une vraie requête au modèle sélectionné. Elle peut consommer du temps, de la mémoire ou un quota fournisseur. Elle applique les overrides Hermes définis pour ce modèle ; les paramètres absents continuent d'utiliser les valeurs globales Hermes. L'outil refuse les modèles sans capacité `text_generation`.

Les erreurs de fournisseur sont résumées sans recopier le stderr brut, car celui-ci peut contenir des secrets ou des endpoints privés. En cas d'échec, vérifie localement la configuration et les journaux Hermes ; ne partage pas de clés ou de tokens.
