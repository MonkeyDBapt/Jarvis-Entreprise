# Phase 12.6 — Adaptateurs / intégrations

## Objectif

Valider et consolider les frontières d'interface construites en Phase 12 afin que les interfaces externes restent séparées des composants internes de JARVIS et convergent vers les contrats et l'orchestrateur communs.

## Intégrations validées

```text
CLI ───────────────┐
                   ├─> InterfaceInput / InterfaceOutput ─> OrchestrationRequest ─> JarvisOrchestrator
HTTP API ──────────┤
                   │
Browser UI ─> HTTP API
```

- **CLI** : transforme les arguments en `InterfaceInput`, puis en `OrchestrationRequest`.
- **API** : transforme HTTP/JSON en `InterfaceInput`, puis en `OrchestrationRequest`, et transforme la réponse de l'orchestrateur en `InterfaceOutput`.
- **UI navigateur** : reste une couche de présentation et utilise exclusivement `POST /v1/requests`; elle ne dépend pas directement de l'orchestrateur ou du runtime.
- Les contrats d'interface restent indépendants du transport et du runtime.
- Aucun adaptateur d'interface ne dépend directement d'Hermes.

## Principes d'intégration

1. Une interface externe ne contourne pas `JarvisOrchestrator`.
2. Les données d'interface sont normalisées avant l'entrée dans l'orchestration.
3. Les réponses sont normalisées avant de repartir vers l'interface.
4. Le runtime Hermes reste derrière `AgentRuntime` / `HermesAdapter`.
5. Une interface peut être remplacée sans modifier le runtime d'agents.

## Validation

Les tests d'intégration vérifient :

- convergence CLI et API vers le même contrat d'orchestration ;
- propagation des identifiants de session/tâche/corrélation lorsqu'ils sont supportés ;
- passage API → orchestrateur via `ApiApplication` ;
- UI → `/v1/requests` sans dépendance directe au runtime ;
- absence de dépendance d'interface vers Hermes dans les frontières validées.

## Périmètre

Cette étape ne crée pas de nouveau transport ni de nouvelle technologie frontend. Authentification, autorisation réseau, temps réel, streaming, OpenAPI et déploiement restent hors périmètre et seront traités lorsqu'ils seront requis.

**Statut : validée.**
