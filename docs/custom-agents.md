# Agents personnalisés persistants

JARVIS peut charger des profils d'agents déclarés localement. Ils réutilisent le runtime Hermes existant : le manifeste ne charge aucun code, script ou adaptateur et ne confère aucun droit.

## Fichier et sélection

Le fichier par défaut est `.data/agents.json`. Le chemin peut être remplacé par la variable d'environnement `JARVIS_CUSTOM_AGENTS_CONFIG`. Un manifeste absent signifie qu'aucun agent personnalisé n'est disponible ; il n'est pas créé automatiquement.

Exemple :

```json
{
  "version": 1,
  "agents": [
    {
      "id": "custom/researcher",
      "name": "Researcher",
      "role": "research assistant",
      "description": "Summarize supplied sources and identify uncertainty.",
      "capabilities": ["research.summarize", "analysis"],
      "model": "qwen3:4b",
      "enabled": true
    }
  ]
}
```

Pour sélectionner un agent dans le CLI :

```powershell
.\.venv\Scripts\python.exe -m jarvis.interfaces.cli "Analyse ces sources" --agent-id custom/researcher
```

L'API peut transmettre le même identifiant dans le champ `agent_id` de la requête, par exemple `{"message":"Analyse ces sources","agent_id":"custom/researcher"}`. L'interface Web propose également un sélecteur d'agents personnalisés ; la liste `GET /v1/agents` n'est exposée que lorsque l'API est liée à une adresse loopback. Le modèle déclaré dans le profil est utilisé comme valeur par défaut ; un modèle explicitement choisi dans la requête ou via `model_selection_id` reste prioritaire. Le choix est explicite ; les agents personnalisés ne sont pas activés automatiquement et ne changent pas le comportement par défaut. Un agent désactivé ou absent est refusé. Depuis Personnalisation, la section « Gérer les agents personnalisés » permet de créer, modifier, désactiver et supprimer des profils ; les changements sont validés et enregistrés atomiquement dans le manifeste. Cette gestion n'est disponible que sur une API liée à loopback et les requêtes de modification avec une origine navigateur différente sont refusées.

## Champs acceptés

- `id` : identifiant unique, obligatoirement dans l'espace de noms `custom/`.
- `name`, `role`, `description` : métadonnées textuelles bornées.
- `capabilities` : étiquettes descriptives, sans octroi de permission. Les identifiants `file_read`, `http_get` et `system_info` affectent en plus l'outil de lecture correspondant.
- `model` : identifiant de modèle facultatif ; les secrets et URL sont interdits.
- `enabled` : booléen, vrai par défaut.

Le registre refuse les clés inconnues, les identifiants invalides ou dupliqués, les textes contenant des URL/motifs de secrets, les caractères de contrôle, les fichiers de plus de 1 Mio et plus de 100 agents. Les agents désactivés sont validés puis exclus du chargement.

## Outils de lecture

Quand un outil est affecté, JARVIS décrit au modèle comment le demander. Le modèle répond alors par une ligne JSON, JARVIS vérifie la permission `read` sur `tool:<outil>` pour cet agent, exécute la lecture et renvoie le contenu au modèle. Trois lectures au plus par question.

Sans permission, rien n'est lu : une demande est créée dans l'écran Sécurité et la réponse l'indique. `file_read` reste limité au dossier de travail (`JARVIS_WORKSPACE`, par défaut `workspace` dans le dossier de données), `http_get` aux hôtes de `JARVIS_TOOL_ALLOWED_HOSTS`. `github_read` n'est pas proposé, car son exécution n'est pas encore branchée.

Le contenu lu est présenté au modèle comme des données. Un petit modèle peut toutefois mal formuler sa demande de lecture ; il répond alors sans l'outil.

## Limites

Les profils personnalisés sont des identités d'exécution génériques pour le runtime Hermes. Le rôle, la description et les capacités déclarées sont transmis comme métadonnées de profil ; ils ne créent pas de nouveaux outils ni ne modifient les permissions. Seule exception : les trois outils de lecture ci-dessus. Les outils personnalisés restent dans le registre séparé `.data/tools.json` et exigent leurs propres permissions. Les équipes d'agents et la création automatique d'agents ne sont pas incluses ici. La gestion Web des profils ne crée aucun outil et n'accorde aucune permission ; les capacités restent déclaratives.
