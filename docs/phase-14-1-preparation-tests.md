# Phase 14.1 — Préparation des tests système

## Objectif

Préparer la validation système de JARVIS Enterprise à partir de l'état consolidé des phases 1 à 13, sans modifier le comportement fonctionnel des composants déjà validés.

## Périmètre

La préparation couvre les chaînes et frontières déjà présentes :

```text
Interfaces (CLI / API / UI)
        ↓
Contrats / sécurité d'interface
        ↓
Orchestrateur JARVIS
        ↓
Organisation / agents / capacités
        ↓
Mémoire / intelligence / communication
        ↓
Permissions / autonomie / supervision
        ↓
Briques spécialisées
        ↓
Runtime AgentRuntime → Hermes
        ↓
Vérification / observabilité / résilience
```

## Préconditions vérifiées

- Phases 1 à 12 clôturées et consolidées.
- Phase 13 clôturée et consolidée.
- Suite de tests Python déjà intégrée à la CI.
- CI configurée sur Python 3.10, 3.11, 3.12, 3.13 et 3.14.
- Installation editable du package avant exécution des tests.
- Découverte explicite des tests via `python -m unittest discover -s ./tests -p "test_*.py" -v`.

## Stratégie de tests système

Les tests de la Phase 14 doivent compléter les tests unitaires et d'intégration existants. Ils doivent privilégier les parcours de bout en bout entre frontières, sans dépendre d'un fournisseur LLM externe lorsque cela peut être évité.

Axes à préparer :

1. parcours utilisateur → interface → contrat → orchestrateur ;
2. routage vers les composants fonctionnels ;
3. utilisation contrôlée des capacités et briques spécialisées ;
4. application des permissions, de l'autonomie et de la supervision ;
5. continuité mémoire / contexte lorsque le parcours le requiert ;
6. communication et événements inter-composants ;
7. propagation, détection et traitement des erreurs ;
8. observabilité et traçabilité du parcours ;
9. vérification de non-régression des frontières MAF → `AgentRuntime` → Hermes ;
10. comportement nominal et refus contrôlés sur les parcours sensibles.

## Critères de préparation

La préparation est considérée comme valide lorsque :

- les scénarios système peuvent être identifiés sans ambiguïté ;
- chaque scénario est rattachable aux composants et contrôles concernés ;
- les tests système peuvent réutiliser les doubles/mocks existants lorsque nécessaire ;
- les tests restent déterministes et ne requièrent pas de secret ou de service externe non configuré ;
- la CI existante reste le mécanisme de validation automatisée ;
- aucun changement fonctionnel n'est introduit uniquement pour préparer les tests.

## Limites

Cette étape ne valide pas encore les scénarios système eux-mêmes. Elle prépare leur périmètre, leurs préconditions et leurs critères d'acceptation. L'implémentation et l'exécution des scénarios relèvent des étapes suivantes de la Phase 14.

## Statut

**14.1 — Préparation des tests : validée.**
