# Phase 13.2 — Sélection / évaluation des briques spécialisées

## Objectif

Transformer l'inventaire 13.1 en une sélection technique exploitable, en évaluant les candidats selon :

- adéquation fonctionnelle au besoin ;
- compatibilité avec l'architecture JARVIS Enterprise ;
- compatibilité Python / environnement actuel ;
- licence et réutilisabilité ;
- maturité et maintenance ;
- capacité à rester derrière les contrats et adaptateurs JARVIS ;
- coût d'intégration et risque de couplage.

Cette étape ne réalise pas encore l'intégration de production des briques sélectionnées.

## Contraintes héritées

- JARVIS Enterprise reste propriétaire de ses contrats et de son architecture.
- Les briques externes restent remplaçables.
- Les couches des phases 1 à 12 ne sont pas contournées.
- Les permissions, la vérification, la résilience et les interfaces restent les frontières de contrôle.
- Le projet cible actuellement Python `>=3.10,<3.15` et la CI valide Python 3.10 à 3.14.

## Critères de décision

| Critère | Signification |
|---|---|
| Fonctionnel | Couvre directement le besoin spécialisé |
| Architecture | S'intègre derrière une capacité/interface JARVIS sans imposer son architecture |
| Compatibilité | Compatible avec l'environnement Python et les contraintes du dépôt |
| Licence | Licence permettant l'utilisation et l'adaptation prévues, à confirmer à chaque intégration |
| Maturité | Projet actif, documentation et écosystème suffisants |
| Isolation | Peut être exécuté/encadré sans contourner permissions et contrôle |
| Remplaçabilité | Peut être remplacé par un autre adaptateur sans modifier les couches supérieures |

## Sélection retenue

| ID | Besoin | Candidat retenu pour intégration future | Décision | Motif principal |
|---|---|---|---|---|
| B01 | Web / recherche | SearXNG / adaptateur de moteur de recherche | Retenu comme famille cible | Découple la recherche du fournisseur et peut être consommé via une API ; l'implémentation concrète sera choisie lors de 13.3 |
| B02 | Navigateur | Browser Use | Retenu | Bibliothèque spécialisée directement orientée navigation/automatisation Web ; MIT et Python >=3.11, donc compatible avec une partie de la matrice actuelle |
| B03 | Code / développement | OpenHands Software Agent SDK | Retenu | SDK modulaire dédié aux agents de développement et à l'exécution de tâches de code ; MIT ; Python >=3.12 |
| B04 | Outils / services | MCP Python SDK | Retenu | Protocole standardisé pour exposer/consommer outils, ressources et prompts ; MIT ; Python >=3.10 |
| B05 | Fichiers / documents | Docling | Retenu comme famille cible | Couvre l'extraction/transformation documentaire ; l'intégration sera encapsulée derrière une capacité documentaire |
| B06 | Terminal / exécution | OpenHands SDK/workspace + frontière d'exécution JARVIS | Retenu sous contrôle JARVIS | Les primitives d'exécution sont utiles mais ne doivent jamais devenir l'autorité de permission ; JARVIS conserve le contrôle |
| B07 | Vision | Adaptateur de modèles/outils de vision | Retenu comme abstraction, pas comme projet unique | Le besoin dépend du modèle utilisé ; aucun couplage à un fournisseur unique à ce stade |
| B08 | Audio / voix | faster-whisper + moteur TTS interchangeable | Retenu comme architecture de briques | STT et TTS sont deux responsabilités différentes ; elles doivent rester remplaçables derrière des interfaces JARVIS |
| B09 | Données / bases | SQLAlchemy / adaptateurs spécialisés | Retenu comme base d'intégration | Couche d'accès générique adaptée à plusieurs bases ; les connecteurs concrets resteront derrière les capacités data |
| B10 | Services externes | Clients HTTP/API via adaptateurs JARVIS | Retenu | Besoin transversal ; pas de framework monolithique imposé |
| B11 | Canaux / environnement | OpenClaw | Candidat secondaire, non intégré | Potentiel important pour outils/canaux/intégrations, mais chevauche plusieurs responsabilités JARVIS ; nécessite une analyse d'isolation et de périmètre avant adoption |
| B12 | Skills spécialisées | MCP + mécanisme de skills JARVIS | Retenu | MCP fournit le contrat d'outils externe ; JARVIS conserve le registre, les permissions et la sélection |

## Évaluation des candidats principaux

### Browser Use

- Licence : MIT.
- Python : `>=3.11,<4.0` dans le `pyproject` actuel.
- Positionnement : automatisation/navigation Web par agent.
- Compatibilité JARVIS : bonne derrière une capacité navigateur et un adaptateur.
- Limite : la CI JARVIS conserve Python 3.10 ; l'utilisation devra donc être conditionnée à un environnement/runtime compatible, sans imposer Browser Use au socle global.

**Décision : retenu pour 13.3, avec validation d'environnement isolé.**

### OpenHands Software Agent SDK

- Licence : MIT.
- Le SDK actuel supporte Python 3.12+.
- Positionnement : SDK modulaire pour agents logiciels, outils et workspaces.
- Compatibilité JARVIS : forte pour la capacité de développement/code, mais il ne doit pas devenir le runtime général de JARVIS.
- Limite : dépendances et environnement plus lourds que le cœur actuel.

**Décision : retenu comme runtime spécialisé code, isolé derrière une capacité/adaptateur.**

### MCP Python SDK

- Licence : MIT.
- Python : `>=3.10`, avec classification Python 3.10 à 3.14.
- Positionnement : clients/serveurs MCP, outils, ressources et prompts, transports standard.
- Compatibilité JARVIS : très forte pour la couche B04/B12 ; MCP reste un mécanisme d'interopérabilité et non l'autorité de gouvernance.

**Décision : retenu comme standard d'interopérabilité des outils spécialisés.**

### OpenClaw

- Licence : MIT.
- Projet multi-plateforme orienté assistant, outils, canaux et plugins.
- Risque architectural : périmètre très large et chevauchement potentiel avec les couches déjà construites dans JARVIS.

**Décision : ne pas l'intégrer maintenant. Le conserver comme source spécialisée à évaluer si un besoin concret de canal/gateway apparaît.**

## Décisions d'architecture

1. **Aucune brique spécialisée ne devient le cœur de JARVIS.**
2. **MCP est retenu comme mécanisme d'interopérabilité**, pas comme système de gouvernance.
3. **OpenHands est limité au domaine code/développement** et exécuté derrière les contrôles JARVIS.
4. **Browser Use est limité au domaine navigateur/Web** et exécuté dans un environnement compatible/isolé.
5. **OpenClaw reste hors intégration immédiate** afin d'éviter un chevauchement architectural inutile.
6. Pour les domaines où aucun projet unique n'est suffisamment déterminant (vision, audio, APIs, données), JARVIS retient d'abord une **abstraction remplaçable**, puis sélectionne l'implémentation lors de l'étape d'intégration.
7. Aucun ajout de dépendance de production n'est effectué en 13.2 : les dépendances seront ajoutées uniquement avec les tests et contrôles de l'étape d'intégration.

## Résultat de la sélection

### Sélection principale

- **MCP** → interopérabilité outils/services/skills.
- **OpenHands SDK** → capacité spécialisée code/développement.
- **Browser Use** → capacité spécialisée navigateur/Web.
- **Abstractions JARVIS** → vision, audio, données, APIs, documents et exécution lorsque plusieurs implémentations sont possibles.

### Candidats conservés sans intégration immédiate

- **OpenClaw** → veille/candidat pour certains canaux et gateways.
- Les implémentations concrètes de recherche Web, documents, vision, audio et certains connecteurs data/API seront finalisées pendant l'étape d'intégration correspondante.

## Hors périmètre

- installation des briques ;
- ajout de dépendances de production ;
- création des adaptateurs ;
- modification de l'orchestrateur ;
- attribution de permissions effectives ;
- activation de capacités externes ;
- tests d'intégration spécifiques aux briques.

## Critère de sortie

13.2 est considérée comme complète lorsque les familles de 13.1 disposent d'une décision d'intégration, d'une abstraction ou d'un statut de conservation, avec les risques principaux identifiés et sans introduire de dépendance fonctionnelle dans le cœur JARVIS.

**Statut : validée.**
