# Outils personnalisés persistants

JARVIS peut charger des définitions d'outils personnalisés depuis un manifeste JSON local. Pour éviter qu'un fichier de configuration devienne un vecteur d'exécution de code, chaque outil personnalisé doit réutiliser un adaptateur intégré et approuvé.

## Fichier et activation

Par défaut, le manifeste est **.data/tools.json**. Tu peux choisir un autre chemin avec la variable d'environnement `JARVIS_CUSTOM_TOOLS_CONFIG`, ou fournir explicitement `custom_tools_path` à `build_tool_environment(...)`. Le manifeste est chargé par cette fabrique d'intégration ; il n'est pas encore injecté automatiquement dans tous les agents du pipeline conversationnel principal.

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
| `github_read` | Lire des métadonnées ou fichiers GitHub | Liste de dépôts autorisés obligatoire ; absence ou liste vide = refus de tous les dépôts ; token uniquement depuis l'environnement |
| `system_info` | Lire des informations système limitées | Aucune modification du système |

Un outil personnalisé est un alias vers un de ces adaptateurs : il ne peut pas élargir sa politique réseau ou fichier. Les identifiants doivent commencer par `custom/`. Les capacités sont descriptives et ne donnent pas, à elles seules, de droits d'exécution.

## Permissions

Les outils personnalisés sont enregistrés avec l'action `read` et la ressource `tool:<identifiant>`. **Aucun droit n'est accordé automatiquement.** L'appelant doit accorder explicitement la permission au sujet concerné via le contrôleur de sécurité. Un outil désactivé reste inexécutable, même si une permission existe.

## Contrôles de sécurité

- Aucun code Python, script shell, commande, URL, endpoint ou credential n'est accepté dans le manifeste.
- Les clés inconnues sont refusées ; le manifeste est limité à 1 Mio et 100 outils.
- Les identifiants de chemin, les doublons, les noms, les descriptions et les capacités sont validés.
- Un manifeste absent signifie « aucun outil personnalisé » et n'est pas créé automatiquement.
- Une configuration invalide interrompt la construction de l'environnement au lieu d'être ignorée silencieusement.

## Limites actuelles

Ce mécanisme rend exécutables des alias persistants vers les adaptateurs intégrés lorsque les permissions sont accordées. Les profils d'agents personnalisés sont désormais persistants, sélectionnables et gérables depuis l'interface. En revanche, les outils personnalisés ne sont pas encore injectés automatiquement dans le pipeline conversationnel principal. Aucun plugin Python arbitraire n'est chargé et aucune extension n'est téléchargée. L'ajout d'un nouvel adaptateur nécessite une modification de code, une revue des permissions et des tests.
