# Bloc 5 — Outils / Intégrations

## Objectif

Fournir à JARVIS des frontières d'intégration réutilisables pour agir sur son environnement, sans contourner les capacités, permissions et contrôles existants.

## Intégrations initiales

| Intégration | Accès initial | Garde-fou |
|---|---|---|
| Fichiers | lecture ; écriture optionnelle | sandbox explicite + écriture désactivée par défaut |
| Système | informations hôte en lecture seule | aucune exécution de commande |
| Web | GET HTTP(S) borné | blocage des cibles locales/privées + redirections désactivées + taille/timeout |
| GitHub | métadonnées et fichiers en lecture | API GitHub uniquement + token runtime optionnel + aucun secret persistant |

## Frontière outil

`ToolIntegration` relie les outils déclaratifs du registre à des adaptateurs exécutables. Toute exécution exige :

1. un outil enregistré ;
2. un adaptateur enregistré ;
3. une autorisation explicite ;
4. une ressource/action correspondant aux métadonnées de l'outil.

Le refus par défaut reste appliqué.

## Périmètre volontairement exclu

Ne sont pas activés dans ce bloc :

- shell / commandes arbitraires ;
- suppression ou déplacement de fichiers hors sandbox ;
- écriture GitHub ;
- navigation automatisée avec session ;
- envoi de messages ;
- accès aux secrets du système ;
- appels réseau non bornés.

Ces intégrations pourront être ajoutées séparément derrière des politiques et contrôles spécifiques.

## Configuration d'environnement

Une fabrique `build_tool_environment` permet désormais d'assembler les quatre intégrations dans une frontière unique. Elle enregistre les adaptateurs mais **n'accorde aucune permission** : le sujet doit être explicitement autorisé avant chaque exécution. GitHub peut être limité à une allowlist de dépôts et son token reste uniquement fourni au runtime. Le web exige une allowlist d'hôtes HTTPS.

## Validation

Les tests couvrent les frontières de sandbox, l'autorisation explicite, l'accès GitHub en lecture seule, le blocage des cibles locales et la taille/limitation des accès.

La CI du dépôt reste la validation d'intégration de référence sur Python 3.10 à 3.14.
