# Phase 13.3 — Modèle de brique spécialisée

## Objectif

Définir le modèle déclaratif commun d'une brique spécialisée afin que les briques retenues en 13.2 puissent être décrites, référencées et intégrées ultérieurement sans devenir une partie du cœur de JARVIS Enterprise.

Le modèle ne réalise aucune exécution, ne crée aucune permission et ne définit aucun runtime.

## Modèle retenu

`SpecializedBrick` représente une brique spécialisée avec :

| Champ | Rôle |
|---|---|
| `id` | Identifiant stable de la brique |
| `name` | Nom lisible |
| `family` | Famille fonctionnelle de la brique (browser, code, mcp, etc.) |
| `description` | Description fonctionnelle optionnelle |
| `source` | Origine ou source de distribution/référence |
| `version` | Version déclarée de la brique, si connue |
| `capabilities` | Capacités JARVIS que la brique peut contribuer à fournir |
| `requirements` | Contraintes déclaratives d'environnement ou d'intégration |
| `configuration` | Paramètres déclaratifs propres à la brique |

## Principes architecturaux

- Le modèle est déclaratif et indépendant du runtime.
- Une brique reste remplaçable par une autre implémentation de la même capacité.
- `SpecializedBrick` ne remplace pas `Capability`, `Tool` ou `Agent` : il décrit le composant spécialisé qui peut contribuer à fournir ces fonctions.
- Les permissions et l'autonomie restent contrôlées par les couches des phases précédentes.
- L'exécution et l'isolation seront traitées lors des étapes d'intégration.
- Aucun fournisseur ou projet externe n'est imposé par le modèle.

## Correspondance avec les phases précédentes

```text
JARVIS Enterprise
       │
       ├── Agent
       ├── Capability
       ├── Permission / Autonomy
       ├── Communication
       ├── Verification / Observability
       ├── Resilience
       ├── Evolution
       └── Interfaces
                │
                ▼
       SpecializedBrick
                │
        ┌───────┼────────┐
        ▼       ▼        ▼
      Browser  Code      MCP
        │       │        │
        └───────┴────────┘
                │
                ▼
        Adaptateur / intégration
```

## Hors périmètre

- registre des briques ;
- sélection dynamique ;
- téléchargement ou installation ;
- exécution ;
- permissions effectives ;
- adaptateurs concrets ;
- intégration de production des candidats 13.2.

## Validation

Les tests couvrent :

- l'identité et la famille d'une brique ;
- les valeurs par défaut ;
- les métadonnées déclaratives ;
- l'absence de partage involontaire des valeurs mutables par défaut.

**Statut : validée.**
