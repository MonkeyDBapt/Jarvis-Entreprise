# Outils personnalisés persistants

JARVIS peut charger des définitions d'outils personnalisés depuis un manifeste JSON local. Pour éviter qu'un fichier de configuration devienne un vecteur d'exécution de code, chaque outil personnalisé doit réutiliser un adaptateur intégré et approuvé.

## Fichier et activation

Par défaut, le manifeste est **.data/tools.json**. Tu peux choisir un autre chemin avec la variable d'environnement `JARVIS_CUSTOM_TOOLS_CONFIG`, ou fournir explicitement `custom_tools_path` à `build_tool_environment(...)`. Le manifeste est chargé par la fabrique d'intégration. Depuis la fusion de la PR #98, le pipeline conversationnel construit cet environnement et le raccorde à l'orchestrateur avec un contrôleur de sécurité partagé.

Exemple minimal :

```json
{
  "version": 1,
  "tools": [
    {
      "id": "custom/system-summary",
      "name": "System summary",
      "description": "Read basic host metadata",
      "adapter": "system_info",
      "capabilities": ["system.info"],
      "enabled": true
    }
  ]
}
```

## Adaptateurs autorisés

| Adaptateur | Fonction | Limites conservées |
|---|---|---|
| `file_read` | Lire un fichier texte | Bac à sable de fichiers configuré, limite de taille |
| `http_get` | Lire une ressource Web | HTTPS, hôtes autorisés explicitement, cible publique, redirections désactivées, taille bornée |
| `github_read` | Lire des métadonnées ou fichiers GitHub | Liste de dépôts autorisés lorsqu'elle est configurée, token uniquement depuis l'environnement |
| `system_info` | Lire des informations système limitées | Aucune modification du système |

Un outil personnalisé est un alias vers un de ces adaptateurs : il ne peut pas élargir sa politique réseau ou fichier. Les identifiants doivent commencer par `custom/`. Les capacités sont descriptives et ne donnent pas, à elles seules, de droits d'exécution.

## Branchement explicite à l'orchestrateur

Le pipeline conversationnel construit maintenant l'environnement d'outils à partir de la configuration locale et le raccorde à `JarvisOrchestrator` avec le même `SecurityController`. Les outils sont enregistrés comme capacités exécutables via la frontière de sécurité existante. Cette intégration n'accorde aucune affectation ni permission automatiquement : chaque agent doit recevoir explicitement la capacité et l'autorisation correspondante avant toute exécution.

Exemple de configuration en Python :

```python
from pathlib import Path

from jarvis.integrations import build_tool_environment
from jarvis.orchestrator import JarvisOrchestrator

environment = build_tool_environment(
    filesystem_root=Path(".data/tool-sandbox"),
    web_allowed_hosts={"docs.example.org"},
    github_allowed_repositories={"owner/repository"},
)
orchestrator = JarvisOrchestrator(tool_environment=environment)
```

L'environnement partagé doit conserver le même contrôleur de sécurité que l'orchestrateur. Aucun outil n'est affecté automatiquement à un agent et aucune permission n'est accordée automatiquement. Pour autoriser un outil, il faut affecter explicitement la capacité à un agent et accorder à cet agent l'action et la ressource de permission correspondantes. Les identifiants de sujet utilisés pour l'autorisation proviennent de l'appel d'orchestration de confiance, pas du contenu fourni par le modèle.

## Permissions

Les outils personnalisés sont enregistrés avec l'action `read` et la ressource `tool:<identifiant>`. **Aucun droit n'est accordé automatiquement.** L'appelant doit accorder explicitement la permission au sujet concerné via le contrôleur de sécurité. Un outil désactivé reste inexécutable, même si une permission existe.

## Contrôles de sécurité

- Aucun code Python, script shell, commande, URL, endpoint ou credential n'est accepté dans le manifeste.
- Les clés inconnues sont refusées ; le manifeste est limité à 1 Mio et 100 outils.
- Les identifiants de chemin, les doublons, les noms, les descriptions et les capacités sont validés.
- Un manifeste absent signifie « aucun outil personnalisé » et n'est pas créé automatiquement.
- Une configuration invalide interrompt la construction de l'environnement au lieu d'être ignorée silencieusement.

## Enregistrement dynamique d'adaptateurs revus

Les manifestes persistants restent volontairement limités aux alias des quatre adaptateurs intégrés. Pour un adaptateur nouveau, implémenté et revu dans le code, l'orchestrateur expose une installation dynamique contrôlée via `install_tool(tool, adapter)`. L'adaptateur doit présenter le même identifiant que l'outil ; il est ajouté au registre, à la frontière d'exécution, au catalogue et au registre de capacités. Cette opération ne crée aucune affectation d'agent et n'accorde aucune permission. Une autorisation explicite reste obligatoire avant exécution. Cette API n'est pas un chargeur de code arbitraire et ne rend pas les adaptateurs dynamiques persistants après redémarrage.

## Limites actuelles

Ce mécanisme rend exécutables des alias persistants vers les quatre adaptateurs intégrés, sous réserve d'une affectation explicite et d'une autorisation explicite. Il ne charge pas de plugins Python arbitraires et ne télécharge pas d'extensions. Les profils d'agents personnalisés sont gérés séparément ; leur présence dans le catalogue ne leur attribue pas automatiquement de capacités. L'ajout d'un nouvel adaptateur nécessite une modification de code, une revue des permissions et des tests.
