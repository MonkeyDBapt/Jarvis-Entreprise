# Phase 11.2 — Détection des besoins

## Objectif

Identifier de manière structurée les situations pouvant justifier une évolution de JARVIS Enterprise, sans transformer automatiquement un signal en modification du système.

## Sources prises en charge

Les besoins peuvent être signalés par les domaines déjà construits :

- observabilité ;
- anomalies ;
- performance ;
- capacités ;
- agents ;
- besoins utilisateur ;
- infrastructure.

Chaque signal indique une cible logique déjà connue de JARVIS et apporte des éléments de preuve.

## Modèle

```text
EvolutionSignal
├── source
├── description
├── target
└── evidence[]
        │
        ▼
EvolutionNeedDetector
        │
        ▼
EvolutionNeed
├── id
├── title
├── source
├── target
├── rationale
└── evidence[]
```

## Frontière de contrôle

La détection est volontairement **inerte** :

- elle ne crée pas d'`EvolutionProposal` ;
- elle ne choisit pas une stratégie ;
- elle ne modifie aucun composant ;
- elle n'exécute aucun code ;
- elle ne contourne ni permissions, ni autonomie, ni vérification, ni résilience.

Un signal, notamment une anomalie, constitue donc seulement une **information à examiner**, et non un ordre de modification.

La pertinence de l'évolution et la décision d'agir sont reportées aux étapes 11.3 et 11.4.

## Validation

Les tests associés sont dans `tests/test_phase_11_2_evolution_needs.py`.

Ils vérifient notamment :

- la conversion déterministe d'un signal en besoin ;
- la conservation de la source, de la cible et des preuves ;
- le rejet des signaux incomplets ;
- le caractère inerte du besoin.
