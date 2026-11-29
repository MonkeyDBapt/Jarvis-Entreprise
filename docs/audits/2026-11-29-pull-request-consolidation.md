# Audit global des Pull Requests — consolidation finale

Date de l'audit : 29 novembre 2026  
Dépôt : `MonkeyDBapt/Jarvis-Entreprise`  
Branche de référence : `main`  
Branche de consolidation : `audit/preflight-hardening-2026-11-20`  
PR de consolidation : [#114](https://github.com/MonkeyDBapt/Jarvis-Entreprise/pull/114)

## 1. Périmètre et méthode

Inventaire effectué via les résultats GitHub des PR avec les états fusionné et non fusionné, puis inspection des métadonnées, branches source, commits, fichiers modifiés et patches des PR non fusionnées pertinentes.

- 110 PR recensées : 79 fusionnées, 30 fermées sans fusion et la PR #114 ouverte en brouillon.
- Les PR fusionnées sont considérées comme intégrées à `main` et servent de référence pour éviter les doublons.
- Les PR fermées sans fusion ont été classées selon leur contenu et leur remplacement effectif, pas seulement selon leur titre.
- Les branches historiques ne sont pas supprimées.
- Aucune fusion dans `main` n'a été effectuée.

## 2. PR fusionnées — conservées dans main

Pour chacune des PR suivantes, la décision est **CONSERVÉE** : son contenu a été fusionné dans `main`. Ces PR servent de référence et ne doivent pas être réimportées dans la consolidation.

| PR | Titre | État initial | Décision | Destination |
|---:|---|---|---|---|
| #2 | test(phase-5): validate memory lifecycle | Fusionnée | CONSERVÉE | main |
| #3 | phase-6.6: validate model control constraints | Fusionnée | CONSERVÉE | main |
| #4 | feat(phase-10.3): add error management | Fusionnée | CONSERVÉE | main |
| #5 | test(phase-14.7): validation système complète | Fusionnée | CONSERVÉE | main |
| #6 | feat(phase-15.4): execute first concrete capability | Fusionnée | CONSERVÉE | main |
| #7 | feat(phase-15.6): first operational agent | Fusionnée | CONSERVÉE | main |
| #8 | feat(phase-15.7): validate user scenarios | Fusionnée | CONSERVÉE | main |
| #9 | fix(phase-15.7): align memory scenario with retrieval | Fusionnée | CONSERVÉE | main |
| #11 | feat(block-5): add safe environment integrations | Fusionnée | CONSERVÉE | main |
| #13 | test(block-5): validate tool integration boundary | Fusionnée | CONSERVÉE | main |
| #15 | feat: complete Block 5 tool execution boundary | Fusionnée | CONSERVÉE | main |
| #16 | feat(bloc-7): add scoped user context memory | Fusionnée | CONSERVÉE | main |
| #18 | feat: integrate Blocks 3 and 8 into main | Fusionnée | CONSERVÉE | main |
| #19 | feat: improve real JARVIS interface | Fusionnée | CONSERVÉE | main |
| #20 | fix: harden operational reliability and security | Fusionnée | CONSERVÉE | main |
| #24 | Step 6 — generic resource and tool execution infrastructure | Fusionnée | CONSERVÉE | main |
| #25 | fix: consolidate memory session isolation and cleanup | Fusionnée | CONSERVÉE | main |
| #26 | feat(memory): safe user-context lifecycle and deduplication | Fusionnée | CONSERVÉE | main |
| #27 | fix: make expired memory restoration effective | Fusionnée | CONSERVÉE | main |
| #28 | fix: make user memory deduplication lifecycle-aware | Fusionnée | CONSERVÉE | main |
| #29 | fix: enforce lifecycle during user context search | Fusionnée | CONSERVÉE | main |
| #30 | Finalisation JARVIS — chat, mémoire, voix et démarrage local | Fusionnée | CONSERVÉE | main |
| #32 | feat(ui): personnalisation persistante des réponses JARVIS | Fusionnée | CONSERVÉE | main |
| #34 | feat(core): automatic model routing from task requirements | Fusionnée | CONSERVÉE | main |
| #36 | feat(ui): add optional browser voice dictation | Fusionnée | CONSERVÉE | main |
| #37 | feat(models): configure and select local model registry | Fusionnée | CONSERVÉE | main |
| #38 | feat(memory): add user and project scope settings | Fusionnée | CONSERVÉE | main |
| #40 | feat(memory): manage explicit user memories from the Web UI | Fusionnée | CONSERVÉE | main |
| #41 | ci: validate JARVIS on Windows | Fusionnée | CONSERVÉE | main |
| #42 | security: enforce secret-free model registry | Fusionnée | CONSERVÉE | main |
| #43 | security: validate external secret references | Fusionnée | CONSERVÉE | main |
| #44 | feat: route selected models through per-model Hermes providers | Fusionnée | CONSERVÉE | main |
| #45 | feat: discover installed Ollama models | Fusionnée | CONSERVÉE | main |
| #46 | feat: add complete user memory export and deletion controls | Fusionnée | CONSERVÉE | main |
| #47 | feat: add integrity-checked memory backup and restore | Fusionnée | CONSERVÉE | main |
| #49 | feat: synchronize specialized registries into generic resource catalog | Fusionnée | CONSERVÉE | main |
| #51 | test/docs: cover Ollama failure cases and align roadmap status | Fusionnée | CONSERVÉE | main |
| #53 | feat: add opt-in configurable memory retention | Fusionnée | CONSERVÉE | main |
| #54 | fix: validate Python version before Windows installation | Fusionnée | CONSERVÉE | main |
| #55 | feat: expose a safe read-only resource catalog API | Fusionnée | CONSERVÉE | main |
| #57 | feat: probe a selected model with secret-safe diagnostics | Fusionnée | CONSERVÉE | main |
| #58 | test: execute the Windows Python preflight without installation | Fusionnée | CONSERVÉE | main |
| #59 | feat: add optional fully local Whisper.cpp and Piper voice | Fusionnée | CONSERVÉE | main |
| #61 | feat: add persistent custom resource metadata catalog | Fusionnée | CONSERVÉE | main |
| #62 | docs: align model registry guide with Ollama discovery | Fusionnée | CONSERVÉE | main |
| #63 | feat: discover models from OpenAI-compatible endpoints | Fusionnée | CONSERVÉE | main |
| #64 | docs: document generic model catalog discovery | Fusionnée | CONSERVÉE | main |
| #67 | docs: align roadmap with generic model catalog discovery | Fusionnée | CONSERVÉE | main |
| #68 | security: bound Ollama model catalog responses | Fusionnée | CONSERVÉE | main |
| #69 | fix: avoid inheriting global endpoint across providers | Fusionnée | CONSERVÉE | main |
| #70 | feat: discover models from Hermes provider catalogs | Fusionnée | CONSERVÉE | main |
| #71 | feat: add opt-in bounded parallel agent steps | Fusionnée | CONSERVÉE | main |
| #72 | feat: add opt-in guided Windows model setup | Fusionnée | CONSERVÉE | main |
| #74 | docs: align roadmap with current implementation and validation status | Fusionnée | CONSERVÉE | main |
| #76 | feat: persist custom tools with safe adapter aliases | Fusionnée | CONSERVÉE | main |
| #77 | feat: persist and explicitly select custom agents | Fusionnée | CONSERVÉE | main |
| #79 | feat: expose custom agent selection in web UI | Fusionnée | CONSERVÉE | main |
| #81 | fix: validate Ollama registry and endpoint before discovery | Fusionnée | CONSERVÉE | main |
| #82 | feat: manage custom-agent profiles from the local web UI | Fusionnée | CONSERVÉE | main |
| #85 | fix: distinguish local and live provider readiness | Fusionnée | CONSERVÉE | main |
| #86 | docs: align current behavior and capability status | Fusionnée | CONSERVÉE | main |
| #87 | security: redact raw Hermes errors from chat responses | Fusionnée | CONSERVÉE | main |
| #88 | fix: bound default Hermes chat execution time | Fusionnée | CONSERVÉE | main |
| #89 | docs: record current audit status and next phases | Fusionnée | CONSERVÉE | main |
| #92 | feat: execute planned capabilities through the security boundary | Fusionnée | CONSERVÉE | main |
| #94 | feat: expose approved tool adapters through orchestrator capabilities | Fusionnée | CONSERVÉE | main |
| #98 | feat: connect the generic tool runtime and stabilize first startup | Fusionnée | CONSERVÉE | main |
| #102 | feat: persist organization and bootstrap agents for planning | Fusionnée | CONSERVÉE | main |
| #103 | feat: connect durable missions to JARVIS runtime and interface | Fusionnée | CONSERVÉE | main |
| #104 | feat: compose dynamic agent teams for planned missions | Fusionnée | CONSERVÉE | main |
| #105 | feat: add central runtime service registry | Fusionnée | CONSERVÉE | main |
| #106 | feat: add centralized capability broker | Fusionnée | CONSERVÉE | main |
| #107 | feat: persist permissions and human approvals | Fusionnée | CONSERVÉE | main |
| #108 | feat(missions): harden Step 6 recovery after runtime interruption | Fusionnée | CONSERVÉE | main |
| #109 | feat(ui): complete JARVIS Enterprise user interface | Fusionnée | CONSERVÉE | main |
| #110 | test(api): cover explicit mission resume endpoint | Fusionnée | CONSERVÉE | main |
| #111 | fix: stabilize UTF-8 and multiline chat input on Windows | Fusionnée | CONSERVÉE | main |
| #112 | fix: surface safe Hermes chat timeout diagnostics | Fusionnée | CONSERVÉE | main |
| #113 | fix: ground JARVIS capability descriptions in runtime evidence | Fusionnée | CONSERVÉE | main |

## 3. PR non fusionnées — analyse et décision

| PR | Titre | État initial | Décision | Destination / justification |
|---:|---|---|---|---|
| #1 | test(phase-4): validate capability execution | Fermée sans fusion | ÉCARTÉE | Validation documentaire uniquement ; la capacité concernée est déjà dans main, aucun code fonctionnel à récupérer. |
| #10 | feat(block-3): build operational browser interface | Fermée sans fusion | CONSERVÉE | Parcours interface/pipeline repris et dépassé par #18 puis #109 dans main. |
| #12 | feat: add Block 5 safe tool integrations | Fermée sans fusion | CONSERVÉE | Fondations d'intégration remplacées par #15, #94 et #98 dans main. |
| #14 | feat: secure Block 5 tool integrations | Fermée sans fusion | CONSERVÉE | Frontière d'exécution et sécurité reprises dans les versions fusionnées #15, #94 et #98. |
| #17 | feat: implement Bloc 8 orchestration planning | Fermée sans fusion | CONSERVÉE | Planification intégrée puis complétée par #18 et #92 dans main. |
| #21 | fix: stabilize generic web chat and sessions | Fermée sans fusion, brouillon | ADAPTÉE / CONSERVÉE | Décision de planification non forcée, sessions persistantes et historique structurés présents dans le parcours actuel ; la représentation actuelle expose user/assistant sans réimporter l'ancien format. Interface complétée par #109. |
| #22 | feat: add central resource registry | Fermée sans fusion | CONSERVÉE | Contrat et registre repris/complétés par #24, #49, #55 et #61 dans main. |
| #23 | feat: automatic resource selection — Step 4 | Fermée sans fusion | REMPLACÉE | Routage et sélection des ressources repris dans la version fusionnée #34 et les évolutions ultérieures du cœur. |
| #33 | feat(core): automatic model routing from task requirements | Fermée sans fusion | REMPLACÉE | Branche dépendante de #32 ; la version propre #34 est fusionnée dans main. |
| #35 | feat(ui): add optional browser voice dictation | Fermée sans fusion | CONSERVÉE | Fonctionnalité et garde-fous de dictée repris par #36 dans main. |
| #48 | feat: discover already-installed Ollama models | Fermée sans fusion | REMPLACÉE | Découverte Ollama intégrée dans #45 ; branche historique non nécessaire. |
| #50 | feat: discover installed Ollama models | Fermée sans fusion | REMPLACÉE | Même tête de branche que plusieurs PR répétées ; #45 est la version fusionnée de référence. |
| #52 | feat: add opt-in configurable memory retention | Fermée sans fusion | REMPLACÉE | Fonctionnalité reprise par #53, fusionnée dans main. |
| #56 | feat: probe a selected model with secret-safe diagnostics | Fermée sans fusion | REMPLACÉE | Version corrigée et fusionnée dans #57. |
| #60 | feat: discover installed Ollama models | Fermée sans fusion | REMPLACÉE | Branche répétée de la découverte Ollama ; #45 et les durcissements #68/#81 sont la référence. |
| #65 | feat: discover installed Ollama models without downloading | Fermée sans fusion | REMPLACÉE | Même tête de branche que #50/#60/#73/#75 ; fonctionnalité déjà intégrée et durcie dans main. |
| #66 | feat: discover installed Ollama models without downloading | Fermée sans fusion | ÉCARTÉE | Aucun fichier modifié retourné par GitHub ; aucune modification récupérable. |
| #73 | feat: discover installed Ollama models without downloading | Fermée sans fusion | REMPLACÉE | Doublon de la branche Ollama déjà intégrée via #45. |
| #75 | feat: discover installed Ollama models without downloads | Fermée sans fusion | REMPLACÉE | Doublon de la branche Ollama déjà intégrée via #45 et ses correctifs. |
| #78 | feat: expose custom agent selection in web UI | Fermée sans fusion | REMPLACÉE | Fonctionnalité reprise dans la PR #79 fusionnée. |
| #80 | feat: discover installed Ollama models without downloads | Fermée sans fusion | REMPLACÉE | Branche répétée, remplacée par #45 et les validations #68/#81. |
| #83 | feat: discover already-installed Ollama models | Fermée sans fusion | REMPLACÉE | Même tête de branche que #80/#84 ; fonctionnalité déjà présente et durcie dans main. |
| #84 | feat: discover installed Ollama models without downloads | Fermée sans fusion | REMPLACÉE | Même tête de branche que #80/#83 ; aucun ajout distinct à reprendre. |
| #90 | feat: execute planned capabilities through the security boundary | Fermée sans fusion | REMPLACÉE | Remplacée par #92, qui contient la version validée et fusionnée. |
| #91 | security: require explicit network tool allowlists | Fermée sans fusion | CONSERVÉE | Garde-fous repris dans la consolidation #98 fusionnée ; ne pas réimporter la branche historique. |
| #93 | fix: wait for server health before opening the Web UI | Fermée sans fusion | CONSERVÉE | Le lanceur PowerShell actuel de main contient déjà l'attente de /health, le contrôle du port et l'ouverture après readiness. |
| #96 | feat: connect the tool environment to the JARVIS runtime | Fermée sans fusion | ADAPTÉE | Branche basée sur une ancienne branche de base, non sur main. Fonctions utiles reprises et renforcées dans #114 : installation dynamique avec rollback, inventaire, contrôle d'accès et exécution normalisée via l'orchestrateur. |
| #97 | docs: add Dodaios comparative audit and JARVIS evolution plan | Fermée sans fusion | CONSERVÉE / ADAPTÉE | Audit documentaire repris dans docs/audits/2026-11-06-comparatif-dodaios-et-plan-evolution.md sur la branche #114, sans importer de code externe. |
| #99 | docs: update JARVIS state after generic core consolidation | Fermée sans fusion | ADAPTÉE | Corrections documentaires utiles reprises dans #114 et alignées sur l'état actuel du dépôt. |
| #101 | feat: add durable mission lifecycle foundation | Fermée sans fusion | REMPLACÉE | Le Mission Manager plus complet est déjà intégré dans main via #102/#103/#108. Sa documentation actuelle est ajoutée dans #114 ; le code ancien n'est pas réimporté. |
| #114 | consolidate: harden runtime and recover useful PR features | Ouverte, brouillon | CONSOLIDATION EN COURS | Branche finale unique ; conserve les hardenings API/SQLite et reprend les fonctions utiles de #96, ainsi que les éléments documentaires #97/#99. |

## 4. Résultat de l'analyse comparative

### Modifications déjà présentes dans main

- Interface navigateur et pipeline opérationnel, sessions persistantes, historique et fonctionnalités UI : #18, #19, #109 et évolutions suivantes.
- Intégrations outils, permissions, allowlists réseau et raccordement runtime : #15, #24, #49, #94 et #98.
- Ressources, sélection et routage des modèles : #34, #45, #49, #55, #61, #63, #68, #69, #70 et #81.
- Dictée vocale : #36.
- Rétention mémoire : #53.
- Diagnostic de modèle : #57.
- Profils d'agents personnalisés : #77, #79 et #82.
- Exécution des capacités planifiées derrière la sécurité : #92.
- Mission Manager persistant et intégration runtime : #102, #103 et #108.
- Registre de services, broker de capacités et permissions persistantes : #105 à #107.
- Interface utilisateur complète et corrections Windows/Hermes : #109 à #112.
- Présentation des capacités fondée sur les preuves runtime : #113.

### Modifications récupérées ou adaptées dans la PR #114

- Limite globale de 1 Mio sur les corps JSON POST et réponse HTTP 413 avant lecture d'un corps trop volumineux.
- Permissions POSIX 0600 sur les bases SQLite mémoire, permissions et audit, ainsi que sur les sidecars WAL/SHM lorsque présents.
- Reprotection du jeton propriétaire existant.
- Installation dynamique d'un outil avec validation de l'identifiant de l'adaptateur et rollback des enregistrements partiels.
- Publication de l'outil dans le registre et le catalogue de ressources.
- Exposition de l'inventaire des outils, contrôle préalable de permission et exécution normalisée via la frontière de sécurité partagée.
- Aucun droit ou affectation d'agent accordé automatiquement.
- Reprise documentaire de l'audit Dodaios et actualisation des guides de consolidation et du Mission Manager.

### Modifications écartées ou remplacées

Les anciennes versions d'interface, d'intégration, de sélection de ressources, de découverte Ollama, de diagnostic modèle, de rétention mémoire, de dictée et de Mission Manager ne sont pas réimportées lorsque main ou une PR fusionnée contient une version plus récente ou plus complète.

Les PR #48, #50, #60, #65, #73 et #75 partagent notamment une même tête de branche pour la découverte Ollama ; #80, #83 et #84 partagent une autre tête de branche répétée. Elles ne représentent donc pas neuf fonctionnalités indépendantes.

## 5. État de validation

La PR #114 était à 38 commits en avance et 0 en retard sur main au contrôle initial, avec 21 fichiers modifiés.

Le workflow GitHub Validation #1114 associé au commit `3a84fc3f0aeb92bcbb8a43d3aa6d114e537a5a48` a été retrouvé terminé avec succès :
- tests : 797 réussis sur chacun des environnements Python 3.10, 3.11, 3.12, 3.13 et 3.14 ;
- Windows / Python 3.12 : 797 tests réussis ;
- Hermes runtime smoke test : succès ;
- aucune conclusion d'échec sur les sept jobs.

Des avertissements de dépréciation Node.js / punycode sont présents dans les journaux, sans échec de job.

Ce résultat valide le commit examiné uniquement. Toute modification ultérieure de la branche doit être revalidée par une nouvelle CI.

## 6. Limites non couvertes par la CI

La CI GitHub ne remplace pas :
- le test du lanceur sur le PC Windows cible ;
- la validation de Hermes réel avec la configuration locale effective ;
- la validation du fournisseur et du modèle réellement configurés ;
- la recette manuelle complète de l'interface dans le navigateur cible.

Ces validations locales restent distinctes de la consolidation du code.

## 7. Décision de consolidation

Une seule PR est techniquement pertinente à ce stade : **#114 vers main**.

Aucune séparation technique supplémentaire n'est démontrée comme nécessaire par l'audit. Les PR historiques restent conservées. La PR #114 doit rester ouverte et en brouillon jusqu'à la validation finale, puis être fusionnée uniquement après autorisation explicite du propriétaire du dépôt.
