# JARVIS Enterprise

## Bloc 6 — Agents / Organisation

L'infrastructure d'agents est maintenant organisée autour d'une résolution d'objectifs : AgentTask décrit les besoins, AgentCoordinator sélectionne un agent actif adapté à partir des capacités requises/préférées et du contexte organisationnel, puis JarvisOrchestrator exécute la demande. Aucun agent spécialisé n'est créé artificiellement. Voir docs/bloc-6-agents-organisation.md.

## Bloc 5 — Outils / Intégrations

La première couche d'intégrations environnementales est maintenant en place : fichiers sandboxés, informations système en lecture seule, accès GitHub en lecture seule et web GET borné. Les exécutions d'outils passent par une frontière d'intégration protégée par les permissions explicites. Voir docs/bloc-5-outils-integrations.md.

## Bloc 4 — Capacités

Le socle de capacités est maintenant enrichi de trois capacités concrètes à faible risque : response, calculator et time_now. Elles sont enregistrées, affectées à l'agent opérationnel et exécutées derrière le contrôle de sécurité et de permissions. Les capacités à fort impact restent volontairement derrière des garde-fous et intégrations spécialisées.

## Phase 15 — Premier JARVIS opérationnel

| Étape | Domaine | Statut |
|---|---|---|
| 15.1 | Point d'entrée JARVIS | Validée |
| 15.2 | Session utilisateur | Validée |
| 15.3 | Pipeline de traitement | Validée |
| 15.4 | Première capacité réellement exécutée | Validée |
| 15.5 | Mémoire opérationnelle | Validée |
| 15.6 | Premier agent opérationnel | Validée |
| 15.7 | Scénarios utilisateur | Validée |
| 15.8 | Validation / consolidation | Validée / consolidée |

La 15.6 introduit jarvis-assistant comme premier agent opérationnel explicite. Le parcours courant ajoute maintenant la résolution par AgentCoordinator avant l'exécution des capacités.

## Validation and CI

The repository validates package installation and the complete unittest suite through GitHub Actions on Python 3.10, 3.11, 3.12, 3.13 and 3.14.

## Current status

Bloc 6 — Agents / Organisation : implémentation en cours de validation CI.

Phase 15 — Premier JARVIS opérationnel : clôturée / consolidée.

Phase 14 — Tests système : clôturée / consolidée.