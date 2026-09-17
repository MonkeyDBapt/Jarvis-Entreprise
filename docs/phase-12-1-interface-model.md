# Phase 12.1 — Modèle d'interface

## Objectif

Définir le contrat architectural commun permettant à JARVIS Enterprise de représenter ses interfaces sans coupler le modèle aux technologies de transport, de présentation ou d'exécution.

## Modèle retenu

`Interface` est un modèle déclaratif indépendant des implémentations concrètes.

| Champ | Rôle |
|---|---|
| `id` | Identifiant stable de l'interface |
| `name` | Nom lisible |
| `kind` | Catégorie d'interface |
| `direction` | Sens des échanges |
| `description` | Description optionnelle |
| `enabled` | État logique d'activation |
| `configuration` | Paramètres propres à l'interface |

### Catégories

- `cli`
- `api`
- `web`
- `voice`
- `messaging`
- `desktop`
- `mobile`
- `internal`
- `other`

### Directions

- `inbound`
- `outbound`
- `bidirectional`

## Frontière architecturale

Le modèle ne contient volontairement ni serveur HTTP, ni transport, ni rendu UI, ni authentification, ni logique d'exécution.

```text
Interface (modèle)
       │
       ├── API adapter
       ├── Web adapter
       ├── Voice adapter
       ├── CLI adapter
       └── Messaging adapter
```

Les implémentations concrètes seront traitées dans les étapes suivantes de la Phase 12.

## Validation

Les tests vérifient :

- les valeurs par défaut ;
- la description d'une interface concrète ;
- le rejet d'un identifiant vide ;
- le rejet d'un nom vide.

Cette étape ne modifie pas les contrats des phases précédentes et ne couple pas JARVIS à une technologie d'interface particulière.
