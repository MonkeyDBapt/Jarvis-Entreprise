# Phase 13.1 — Inventaire des briques spécialisées

## Objectif

Établir l'inventaire des besoins spécialisés de JARVIS Enterprise et des familles de briques externes susceptibles de les couvrir.

Cette étape est un inventaire : elle ne sélectionne pas définitivement les technologies, n'installe aucune brique et ne modifie pas les responsabilités des couches déjà consolidées.

## Principes

- JARVIS Enterprise conserve la maîtrise de son architecture et de ses contrats.
- Les briques externes sont considérées comme des composants spécialisés remplaçables.
- Une brique spécialisée ne doit pas contourner les couches existantes de capacités, permissions, communication, vérification ou interfaces.
- Une intégration future devra passer par une abstraction/adaptateur JARVIS lorsque la technologie externe impose son propre modèle d'exécution.
- Aucun projet externe n'est intégré dans le dépôt à cette étape.

## Inventaire fonctionnel

| ID | Besoin spécialisé | Fonction recherchée | Famille de brique candidate | État 13.1 |
|---|---|---|---|---|
| B01 | Web / recherche | Accès, recherche et collecte d'informations sur le Web | Moteur web / recherche | Inventorié |
| B02 | Navigateur | Navigation et automatisation d'interfaces Web | Browser Use et équivalents | Inventorié |
| B03 | Code / développement | Lecture, modification, exécution et validation de code | OpenHands SDK et équivalents | Inventorié |
| B04 | Outils / services | Connexion normalisée à des outils et services externes | MCP / serveurs MCP | Inventorié |
| B05 | Fichiers / documents | Lecture, transformation et production de documents | Outils documentaires / parsers | Inventorié |
| B06 | Terminal / exécution | Exécution contrôlée de commandes et tâches système | Sandbox / runtime d'exécution | Inventorié |
| B07 | Vision | Analyse d'images, captures et autres entrées visuelles | Modèles / outils de vision | Inventorié |
| B08 | Audio / voix | Entrée et sortie vocales, transcription et synthèse | STT / TTS / audio | Inventorié |
| B09 | Données / bases | Accès et traitement de données structurées ou bases de données | Connecteurs / drivers / outils data | Inventorié |
| B10 | Services externes | Interaction avec APIs et services tiers | Connecteurs / clients API | Inventorié |
| B11 | Canaux / environnement | Connexion à certains canaux ou environnements externes | Gateways / intégrations spécialisées | Inventorié |
| B12 | Skills spécialisées | Fonctionnalités ciblées réutilisables par les agents | Skills / plugins / modules | Inventorié |

## Candidats déjà identifiés

Les travaux antérieurs du projet ont déjà identifié plusieurs familles/projets comme candidats potentiels :

- **OpenHands SDK** : développement et agents orientés code.
- **Browser Use** : navigation et automatisation Web.
- **MCP** : connecteurs et exposition d'outils/services.
- **OpenClaw** : candidat pour certaines fonctions d'assistant, outils, canaux et intégrations ; son intégration n'est pas retenue comme acquise à ce stade.

Ces éléments sont des candidats d'inventaire, pas des choix d'intégration de la Phase 13.1.

## Correspondance avec l'architecture existante

```text
JARVIS Enterprise
        │
        ├── Organisation / Agents
        ├── Capacités
        ├── Mémoire
        ├── Intelligence
        ├── Communication
        ├── Permissions / Autonomie
        ├── Vérification / Observabilité
        ├── Résilience
        ├── Évolution
        └── Interfaces
                │
                ▼
        Briques spécialisées
                │
        ┌───────┼────────┬─────────┐
        ▼       ▼        ▼         ▼
      Web    Browser    Code      MCP
       │       │         │         │
       └───────┴─────────┴─────────┘
                 │
                 ▼
          Adaptateurs JARVIS
```

La Phase 13 ne remplace donc aucune des couches précédentes : elle ajoute des capacités spécialisées derrière les frontières déjà établies.

## Hors périmètre de 13.1

- sélection finale d'une technologie ;
- comparaison détaillée des projets ;
- validation de licence ;
- installation ou téléchargement ;
- ajout de dépendances de production ;
- création d'adaptateurs ;
- intégration dans l'orchestrateur ;
- attribution de permissions d'exécution ;
- tests d'intégration spécifiques.

Ces travaux sont réservés aux étapes suivantes de la Phase 13.

## Critère de sortie

13.1 est considérée comme complète lorsque les besoins spécialisés connus sont cartographiés, que les familles de briques candidates sont identifiées et que la séparation entre inventaire, sélection et intégration est explicitement conservée.

**Statut : validée.**
