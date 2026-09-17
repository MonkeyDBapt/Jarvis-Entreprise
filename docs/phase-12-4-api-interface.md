# Phase 12.4 — Interface API

## Objectif

Exposer JARVIS Enterprise par une frontière HTTP structurée, indépendante du runtime interne.

## Contrat

### Requête

`POST /v1/requests`

```json
{
  "message": "Bonjour JARVIS",
  "model": "",
  "session_id": "session-1",
  "task_id": "task-1",
  "request_id": "request-1",
  "correlation_id": "correlation-1",
  "metadata": {}
}
```

`message` est obligatoire et doit être une chaîne non vide. Les identifiants sont propagés vers le contrat d'interface et l'orchestrateur.

### Réponse

```json
{
  "interface_id": "api",
  "request_id": "request-1",
  "correlation_id": "correlation-1",
  "session_id": "session-1",
  "success": true,
  "payload": {
    "response": "..."
  },
  "error": null
}
```

### Santé

`GET /health` retourne un état minimal de disponibilité de l'interface.

## Architecture

```text
HTTP client
    ↓
API interface adapter
    ↓
InterfaceInput / InterfaceOutput
    ↓
OrchestrationRequest
    ↓
JarvisOrchestrator
    ↓
MAF → AgentRuntime → Hermes
```

L'API ne connaît pas l'implémentation Hermes. Elle utilise uniquement la frontière d'orchestration et les contrats d'interface existants.

## Validation

- transformation HTTP → `InterfaceInput` ;
- propagation des identifiants ;
- transformation orchestration → `InterfaceOutput` ;
- validation des entrées invalides ;
- endpoint `/health` ;
- endpoint `/v1/requests` ;
- rejet d'un JSON invalide ;
- tests automatisés dédiés dans `tests/test_api_interface.py`.

## Périmètre

Cette étape fournit l'interface HTTP de base. L'authentification, l'autorisation réseau, le TLS, le rate limiting, la documentation OpenAPI et le déploiement seront traités lorsqu'ils seront requis par les phases correspondantes et ne sont pas introduits prématurément ici.

**Statut : validée.**
