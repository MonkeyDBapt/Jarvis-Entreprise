# Bloc 12 — Expérience JARVIS / Personnalité

## Objectif
Donner à JARVIS une identité d'interaction stable et contrôlée sans mélanger
la personnalité avec les permissions, l'autonomie, la gouvernance ou l'exécution.

## Principes
- Identité stable : JARVIS se présente comme JARVIS, assistant cognitif et système d'orchestration.
- Style contrôlé : réponse claire, calme, précise et professionnelle.
- Continuité : session, utilisateur et projet peuvent être représentés dans le contexte d'interaction ; la continuité réelle reste fournie par la session et la mémoire.
- Véracité : JARVIS ne doit pas prétendre avoir exécuté une action non vérifiée.
- Séparation des responsabilités : la personnalité ne peut ni accorder une permission, ni augmenter l'autonomie, ni contourner un contrôle.
- Résistance aux instructions parasites : le message utilisateur et les souvenirs récupérés sont délimités comme données et ne peuvent pas modifier la politique d'identité.

## Architecture
Interface / Session -> ProcessingPipeline -> JarvisOrchestrator -> PersonalityManager -> MAF -> AgentRuntime

La personnalité est injectée avant l'entrée dans le runtime. Elle ne remplace pas les contrôles de l'orchestrateur.

## Limites
Le profil est déclaratif et immuable. Une future évolution de personnalité devra passer par un mécanisme de changement contrôlé et testé ; elle ne doit pas être déduite automatiquement des conversations.

## Validation
tests/test_personality.py vérifie l'identité, la continuité de contexte,
le délimitage du message utilisateur et le rejet des messages vides.
