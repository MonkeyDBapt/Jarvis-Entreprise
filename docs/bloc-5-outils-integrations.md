# Bloc 5 — Outils / Intégrations

## Objectif

Connecter JARVIS au monde extérieur sans créer une seconde voie d'exécution.

Architecture cible :

    JARVIS
      ↓
    Capability
      ↓
    Tool
      ↓
    Service externe

Le Bloc 4 a déjà validé ToolRegistry comme registre déclaratif, sans exécution directe. Les intégrations du Bloc 5 réutilisent donc CapabilityExecutor et le contrôle de sécurité existants.

## Inventaire

| Intégration | État | Décision |
|---|---|---|
| GitHub | 🟢 première brique read-only | Implémentée via REST, token optionnel |
| Fichiers | 🟢 lecture bornée | Implémentée avec allowlist de dossiers |
| Web / HTTP | 🟢 lecture HTTPS bornée | Implémentée avec allowlist d'hôtes + blocage réseau privé |
| APIs génériques | 🟡 infrastructure HTTP réutilisable | Les APIs spécifiques seront ajoutées au besoin |
| Shell / terminal | 🔴 non activé | Reporté : impact élevé, sandbox et politique de commandes nécessaires |
| Navigateur / automatisation web | 🔴 non activé | Reporté : moteur navigateur + garde-fous nécessaires |
| Écriture fichiers | 🔴 non activée | Reportée : confirmation, quotas et journalisation nécessaires |
| Calendrier / messagerie | 🔴 non activés | Reportés : secrets/connecteurs et scopes dédiés nécessaires |
| Domotique | 🔴 non activée | Reportée : périmètre et sécurité spécifiques |

## Architecture

Les intégrations sont des adaptateurs de ressources. Elles ne contournent pas l'exécution des capacités.

- ToolRegistry conserve les définitions.
- ToolIntegration associe un adaptateur concret à un outil.
- SecurityController applique le default-deny avant l'appel outil.
- make_tool_capability_handler() permet de brancher un outil derrière CapabilityExecutor.
- Aucun outil n'est automatiquement autorisé ni automatiquement affecté à un agent.

## Intégrations initiales

### Fichiers

file_read :

- lecture uniquement ;
- racines autorisées obligatoires ;
- résolution réelle du chemin pour empêcher les sorties de périmètre via .. ou symlink ;
- taille maximale de 1 MiB ;
- encodage explicitement sélectionnable.

### HTTP

http_get :

- HTTPS uniquement ;
- allowlist d'hôtes obligatoire ;
- résolution DNS puis refus des adresses privées, locales et réservées ;
- taille maximale de 2 MiB ;
- timeout borné ;
- aucune méthode d'écriture.

### GitHub

github_read :

- lecture seule ;
- métadonnées de dépôt ou contenu d'un fichier ;
- API GitHub uniquement ;
- token JARVIS_GITHUB_TOKEN optionnel pour les ressources nécessitant une authentification ;
- aucun endpoint d'écriture exposé.

L'API GitHub officielle fournit les endpoints de lecture des métadonnées et contenus de dépôts. citeturn2search0turn2search1

## Sécurité

Le modèle reste default-deny. Un outil n'est utilisable qu'après autorisation explicite sur sa ressource tool:*.

Les tokens ne sont jamais codés en dur. Les tokens GitHub à granularité fine doivent être limités aux permissions minimales nécessaires ; GitHub documente les permissions requises par endpoint. citeturn0search1turn0search10

## Validation

La suite dédiée couvre :

- lecture de fichier autorisé ;
- rejet d'un fichier hors racine ;
- rejet d'un accès via symlink hors racine ;
- refus HTTP d'un hôte non autorisé ;
- refus d'une adresse locale ;
- refus GitHub des opérations d'écriture ;
- refus d'outil sans permission ;
- échec fermé si aucun adaptateur n'est enregistré.

## Limites

Les outils à fort impact restent désactivés. Leur ajout doit être traité comme une intégration spécialisée avec ses propres permissions, sandbox, quotas, validation et tests.

**Bloc 5 — première tranche d'intégrations read-only validée architecturalement.**
