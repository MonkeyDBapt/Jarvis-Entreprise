# Phase 12.2 — Contrats / entrées-sorties

## Objectif

Définir le contrat neutre utilisé à la frontière des interfaces afin que les adaptateurs puissent convertir leurs entrées et sorties vers un format JARVIS commun, sans imposer de transport, de présentation ou de technologie d'exécution.

## Modèle retenu

Deux contrats immuables sont définis :

| Contrat | Rôle |
|---|---|
| `InterfaceInput` | Représente une donnée normalisée entrant dans JARVIS |
| `InterfaceOutput` | Représente une donnée normalisée sortant de JARVIS |

### Champs communs / de corrélation

- `interface_id` : identifie l'interface concernée ;
- `request_id` : identifie une requête d'entrée ou permet de rattacher une sortie à celle-ci ;
- `correlation_id` : permet de relier plusieurs échanges ;
- `session_id` : rattache l'échange à une session lorsque disponible ;
- `metadata` : informations auxiliaires non spécifiques au transport.

### Entrée

`InterfaceInput` contient un `payload` sous forme de mapping et génère un `request_id` si aucun identifiant n'est fourni.

### Sortie

`InterfaceOutput` contient un `payload`, un indicateur `success` et une erreur optionnelle. Le contrat impose une cohérence stricte : une sortie réussie ne peut pas porter d'erreur et une sortie en échec doit en fournir une.

## Frontière architecturale

```text
Transport / présentation
        │
        ▼
Interface adapter
        │
        ▼
InterfaceInput
        │
        ▼
JARVIS
        │
        ▼
InterfaceOutput
        │
        ▼
Interface adapter
        │
        ▼
Transport / présentation
```

Les contrats ne contiennent volontairement aucune logique HTTP, CLI, Web, voix, authentification, rendu ou exécution.

## Validation

Les tests vérifient :

- la création et les valeurs par défaut d'une entrée ;
- la création d'une sortie réussie ;
- le rejet d'une sortie en échec sans erreur ;
- le rejet d'une sortie réussie avec erreur ;
- le rejet d'un identifiant d'interface vide ;
- le rejet d'un payload qui n'est pas un mapping.

Cette étape ne modifie pas les contrats des phases précédentes et fournit la frontière nécessaire aux adaptateurs des étapes suivantes.
