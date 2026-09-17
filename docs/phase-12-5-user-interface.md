# Phase 12.5 — Interface utilisateur

## Objectif

Fournir une interface utilisateur navigateur minimale permettant d'utiliser JARVIS Enterprise sans exposer les détails internes de l'organisation, de l'orchestration ou du runtime.

## Interface

L'interface utilisateur est déclarative côté présentation et indépendante du runtime. Elle fournit :

- une zone de saisie de message ;
- l'envoi vers `POST /v1/requests` ;
- la conservation locale d'un `session_id` ;
- l'affichage de la réponse ;
- l'affichage d'une erreur d'interface ;
- une présentation responsive sans dépendance frontend externe.

## Architecture

```text
Navigateur
    ↓
Interface utilisateur
    ↓
HTTP API — POST /v1/requests
    ↓
InterfaceInput / InterfaceOutput
    ↓
JarvisOrchestrator
    ↓
MAF → AgentRuntime → Hermes
```

La présentation ne connaît ni MAF, ni Hermes, ni les composants internes de JARVIS. Elle réutilise uniquement le contrat HTTP déjà validé en 12.4.

## Validation

Les tests vérifient :

- disponibilité de l'interface sur `GET /` ;
- type de contenu HTML UTF-8 ;
- présence des éléments essentiels de l'interface ;
- utilisation de `/v1/requests` ;
- conservation de la compatibilité avec `/health` et `POST /v1/requests` ;
- absence de dépendance frontend externe.

## Périmètre

Cette étape fournit une première interface utilisateur fonctionnelle. Les fonctions avancées de présentation, authentification, autorisation, temps réel, historique riche, personnalisation et déploiement seront ajoutées uniquement lorsqu'elles seront nécessaires aux phases correspondantes.

**Statut : validée.**
