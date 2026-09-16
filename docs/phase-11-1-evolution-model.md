# Phase 11.1 — Modèle d'évolution

## Objectif

Définir un contrat déclaratif permettant de décrire une évolution de JARVIS Enterprise sans l'appliquer automatiquement.

## Modèle

```text
EvolutionProposal
├── id
├── title
├── rationale
├── status
└── changes[]
      ├── target
      ├── operation
      ├── identifier
      ├── reason
      ├── before
      └── after
```

Les cibles sont les domaines déjà présents dans l'architecture : organisation, agents, capacités, mémoire, intelligence, communication, permissions, vérification, résilience, orchestration et infrastructure.

## États

`proposed → accepted → applied` constitue le chemin nominal. `rejected` et `rolled_back` représentent les issues contrôlées prévues par le modèle.

## Frontière de sécurité

L'étape 11.1 ne modifie pas le système, n'exécute pas de code et ne contourne aucune permission, vérification ou résilience. L'évaluation, l'autorisation, l'application et le retour arrière sont explicitement reportés aux étapes suivantes.

## Validation

Le modèle vérifie :

- présence d'un identifiant et d'un titre ;
- présence d'au moins une modification ;
- présence d'une opération et d'un identifiant de cible pour chaque modification ;
- calcul déterministe des domaines impactés ;
- caractère inerte de la proposition.

Les tests associés sont dans `tests/test_phase_11_1_evolution_model.py`.
