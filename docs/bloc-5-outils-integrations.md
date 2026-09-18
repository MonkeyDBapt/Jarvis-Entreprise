# Bloc 5 — Outils / Intégrations

## Verdict d'inventaire

Le dépôt possédait déjà quatre intégrations concrètes de faible risque :

- filesystem ;
- GitHub REST read-only ;
- système hôte read-only ;
- HTTP(S) read-only.

Le manque réel était la frontière Tool → intégration, avec contrôle explicite des permissions, afin que ces intégrations soient utilisables par les capacités sans créer une seconde voie d'exécution.

## État

| Intégration | État | Périmètre |
|---|---|---|
| Fichiers | 🟢 | lecture sandboxée ; écriture désactivée par défaut |
| GitHub | 🟢 | métadonnées + fichiers en lecture |
| Système | 🟢 | informations hôte non destructives |
| Web / HTTP | 🟢 | HTTPS + allowlist d'hôtes + blocage des réseaux privés |
| APIs spécifiques | 🟡 | ajouter au besoin derrière la même frontière |
| Shell / terminal | 🔴 | reporté ; sandbox et politique de commandes nécessaires |
| Navigateur | 🔴 | reporté ; moteur navigateur et contrôles dédiés |
| Écriture réseau / services | 🔴 | reporté ; secrets, scopes, confirmation et audit nécessaires |
| Calendrier / messagerie | 🔴 | reporté ; connecteurs et permissions dédiées |
| Domotique | 🔴 | reporté ; périmètre de sécurité spécifique |

## Architecture

La frontière validée est :

    JARVIS
      ↓
    CapabilityExecutor
      ↓
    capability handler
      ↓
    ToolIntegrationBoundary
      ↓
    ToolRegistry + SecurityController
      ↓
    Tool adapter
      ↓
    Service externe

ToolRegistry reste déclaratif. ToolIntegrationBoundary est le point de contrôle de l'outil. Les outils ne sont ni automatiquement autorisés ni automatiquement affectés à un agent.

make_tool_capability_handler() permet d'intégrer un outil derrière CapabilityExecutor, ce qui conserve la séparation validée lors du Bloc 4.

## Sécurité

- default-deny ;
- permissions explicites tool:* ;
- filesystem limité à un sandbox configuré ;
- résolution réelle des chemins pour bloquer les sorties de périmètre ;
- web limité à HTTPS et à une allowlist d'hôtes ;
- blocage des adresses privées/locales et des redirections ;
- GitHub limité aux endpoints de lecture de dépôt et contenu ;
- token GitHub optionnel et non persisté par l'intégration ;
- aucune commande shell ;
- aucune écriture distante ;
- aucune autorisation implicite.

GitHub documente les endpoints de lecture de contenu et les permissions nécessaires aux tokens à granularité fine. citeturn2search0turn0search1

## Validation

Les tests couvrent notamment :

- sandbox filesystem ;
- refus d'écriture par défaut ;
- refus des chemins hors sandbox ;
- informations système non destructives ;
- refus HTTP local/non autorisé ;
- GitHub read-only ;
- default-deny ;
- maintien de la frontière Capability → Tool.

## Conclusion

Le Bloc 5 — première tranche est techniquement couvert : les intégrations utiles et à faible risque sont disponibles, protégées et raccordables aux capacités existantes.

Les outils à fort impact restent volontairement hors périmètre jusqu'à la mise en place de contrôles spécialisés.
