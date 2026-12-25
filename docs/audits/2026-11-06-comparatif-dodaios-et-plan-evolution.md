# Audit comparatif JARVIS Enterprise / Dodaios

**Date :** 6 novembre 2026  
**Dépôt de référence :** `MonkeyDBapt/Jarvis-Entreprise`  
**Branche de travail initiale :** `audit/dodaios-comparatif-2026-11-06` (document repris dans une branche propre basée sur le `main` post-fusion)  
**Référence observée avant fusion :** `c5ee6991c160e6ee6b6f53033c477b04b2823a43`  
**Référence `main` après fusion PR #98 :** `dfdfdf47de74be402312872a28bea8cd7edd1451`  
**Périmètre :** audit documentaire et inspection ciblée du code source. Ce document est documentaire ; aucun code applicatif Dodaios n'est importé.

## 1. Conclusion exécutive

JARVIS Enterprise doit rester le projet maître. L'audit ne justifie ni remplacement global par Dodaios, ni fusion des deux architectures.

JARVIS possède déjà un cœur d'orchestration, une sélection organisationnelle d'agents, une planification, une résolution de ressources, MAF, Hermes, un registre de capacités, une frontière de sécurité, des mécanismes de vérification et de l'observabilité. Plusieurs mécanismes sont explicitement décrits et validés dans les documents du dépôt.

Dodaios est une référence pertinente pour approfondir la gestion des missions longues, l'isolation des workers, la délégation des outils via un broker de capacités, les cycles de revue/correction et le contrôle du bureau. Ces domaines doivent être étudiés comme des améliorations ciblées, non comme des remplacements automatiques.

**Décision :** conserver les fondations JARVIS, compléter les lacunes démontrées et adopter une intégration incrémentale, testée et réversible.

## 2. Références JARVIS inspectées

Les constats ci-dessous reposent sur les fichiers consultés dans la branche `main` à la date de l'audit.

| Fichier | Éléments examinés |
|---|---|
| `src/jarvis/orchestrator/maf_orchestrator.py` | Orchestrateur MAF, coordinateur, registres d'agents et de capacités, exécuteur contrôlé, planification, vérification et observabilité |
| `src/jarvis/orchestrator/planning.py` | `ExecutionPlan`, `PlanStep`, dépendances, capacités requises/préférées, résolution des agents |
| `src/jarvis/core/security.py` | Autorisation explicite par sujet/action/ressource, refus par défaut, contrôle avant exécution |
| `src/jarvis/runtime/hermes_adapter.py` | Isolation du runtime Hermes, timeouts, validation et réduction des erreurs exposées |
| `src/jarvis/runtime/hermes_bridge.py` | Pont de processus Hermes, sélection fournisseur/modèle, validation du catalogue |
| `scripts/setup_hermes.sh` | Version Hermes épinglée et installation isolée |
| `docs/etat-actuel-et-reste-a-faire.md` | État déclaré, limites et validations PC cible |
| `docs/custom-tools.md` | Outils personnalisés, adaptateurs approuvés, permissions et limites d'injection |
| `docs/resource-catalog.md` | Catalogue de découverte commun et limites des registres persistants |
| `docs/bloc-6-agents-organisation.md` | Organisation, sélection d'agents et parallélisme opt-in |
| `docs/bloc-13-evolution-controlee.md` | Gouvernance, approbation explicite, versionnement et rollback |

Les références Dodaios inspectées comprennent notamment :

- `dodaios/missions/workers/worker_tool_broker.py`
- `docs/adr/0025-mission-scoped-worker-tool-broker.md`
- `tests/missions/test_worker_tool_broker.py`
- `docs/adr/0031-mission-scoped-tool-preauthorization.md`
- `dodaios/missions/kontrollierer/orchestrator.py`
- `docs/adr/0023-hybrid-native-computer-use.md`

Les chemins Dodaios doivent être revalidés sur la révision exacte retenue avant toute extraction de code.

## 3. État technique observé dans JARVIS

### 3.1 Orchestration et agents — déjà présents

Le code de `maf_orchestrator.py` construit un `JarvisOrchestrator` avec notamment :

- registre et cycle de vie des agents ;
- organisation et affectation ;
- `AgentCoordinator` ;
- registre et affectation des capacités ;
- `CapabilityExecutor` ;
- `SecurityController` et `SecurityControlledExecutor` ;
- routeur de modèles facultatif ;
- routeur de communication facultatif ;
- journalisation, métriques, traces, audit et contrôles de santé ;
- planificateur, résolveur de ressources et vérificateur.

Le plan d'exécution décrit dans `planning.py` contient déjà les identifiants d'agents/capacités, les capacités requises et préférées, les dépendances, le rôle, le pôle, l'équipe et le payload de capacité.

Le Bloc 6 documente une exécution parallèle opt-in, limitée et désactivée par défaut. Il serait redondant de reconstruire ces mécanismes à partir de Dodaios.

### 3.2 Sécurité des capacités — fondation existante

`SecurityController` applique une politique de refus par défaut : une opération n'est autorisée que si le triplet sujet/action/ressource a été explicitement accordé.

`SecurityControlledExecutor.execute` vérifie l'autorisation immédiatement avant l'exécution de la capacité.

Les outils personnalisés sont des alias vers des adaptateurs intégrés approuvés. Leur manifeste ne permet pas d'injecter du code arbitraire, d'élargir les politiques réseau/fichier ou d'accorder automatiquement des droits.

**Limite documentée :** `docs/custom-tools.md` indique que le manifeste rend les outils disponibles via la fabrique d'environnement, mais que l'injection automatique dans tous les agents du pipeline conversationnel principal n'est pas encore réalisée.

### 3.3 Catalogue des ressources — ne pas le confondre avec un moteur d'exécution

Le `ResourceCatalog` est un index de découverte. Il ne remplace pas les registres spécialisés, ne lance aucun outil et n'accorde aucune permission.

Les ressources personnalisées descriptives ne sont pas, par leur seule présence, exécutables. Les agents et outils personnalisés créés uniquement en mémoire ne constituent pas encore des registres persistants partagés avec l'API.

La future gestion des missions doit donc s'appuyer sur les registres et contrats d'exécution réels, pas uniquement sur les métadonnées du catalogue.

### 3.4 Hermes — conserver, puis auditer la mise à niveau

Le script `scripts/setup_hermes.sh` épingle actuellement `v2026.9.14`.

L'adaptateur JARVIS appelle le runtime dans son environnement isolé via `uv` et un pont JSON. Le pont utilise directement `AIAgent`, `run_conversation` et certaines interfaces de configuration/catalogue Hermes.

Toute mise à niveau doit vérifier la compatibilité de ces interfaces, les sessions persistantes, les fournisseurs, les modèles, les erreurs et les timeouts. La version amont plus récente ne doit pas être adoptée sur la seule base de son numéro de version.

### 3.5 État et limites PC cible

Le document d'état JARVIS daté du 22 octobre 2026 distingue explicitement les fonctionnalités présentes dans le dépôt de celles validées sur le PC cible.

Il signale notamment que l'installation d'Hermes et la disponibilité locale ne prouvent pas qu'un fournisseur répond, que la validation réelle nécessite un test live et que les entrées multimodales générales et la conversation audio bidirectionnelle complète restent à intégrer.

Cette distinction doit être conservée dans les futurs rapports et critères d'acceptation.

## 4. Comparaison fonctionnelle et décisions

| Domaine | État JARVIS observé | Apport de Dodaios à étudier | Décision |
|---|---|---|---|
| Intelligence centrale | Décision, planification et orchestration déjà présentes | Supervision des missions et workers | Conserver JARVIS |
| Agents et équipes | Organisation, sélection, capacités et parallélisme borné | Cycle de vie de workers pour missions longues | Améliorer sans dupliquer AgentCoordinator |
| Missions persistantes | Plan et exécution présents ; gestion de mission longue à caractériser davantage | Missions en arrière-plan, étapes, états, reprise et revue | Priorité de conception |
| Outils et capacités | Registres, adaptateurs et sécurité explicite | Broker de capacités à portée de mission | Priorité de conception |
| Permissions | Refus par défaut et contrôle avant exécution | Autorisations temporaires et révocables des workers | Étudier l'adaptation au contrôleur existant |
| Vérification | Vérificateur d'orchestration et vérification des étapes | Revue worker/reviewer et cycles correctifs | Amélioration ciblée |
| Mémoire | Mémoire gouvernée et explicitement gérée | Mémoire liée aux missions/agents | Complément éventuel, sans remplacement |
| Computer Use | Pas de capacité complète confirmée dans l'état courant | Interaction avec le bureau et navigateur | Ajouter ultérieurement comme module à permissions strictes |
| Interface/voix | Interface Web, dictée et lecture facultatives ; multimodal incomplet | Expérience desktop et interaction multimodale plus intégrées | S'inspirer, sans importer l'application entière |
| Évolution | Gouvernance, approbation, versionnement et rollback | Boucles d'amélioration et construction de capacités | Conserver la gouvernance JARVIS |

## 5. Architecture cible proposée

Cette architecture est une proposition de conception, pas une description de fonctionnalités déjà implémentées.

1. **JARVIS Intelligence** : comprendre la demande, choisir la stratégie, sélectionner les ressources, planifier et superviser.
2. **Mission Manager** : suivre les missions longues, leurs étapes, dépendances, états, échéances, annulations, reprises et livrables.
3. **Agent Coordinator** : sélectionner les agents et équipes à partir des registres et de l'organisation existants.
4. **Mission/Worker Runtime** : exécuter une étape dans un contexte isolé lorsque son risque et sa nature le justifient.
5. **Capability Broker** : fournir aux workers un accès indirect et limité aux capacités autorisées, sans leur transmettre de secrets.
6. **Security Boundary** : rester l'autorité finale sur chaque opération ; le broker ne doit jamais accorder une permission à lui seul.
7. **Verifier/Reviewer** : contrôler le résultat et décider si une reprise bornée est possible.
8. **Observability** : tracer mission, étape, agent, capacité, autorisation, résultat, erreur et approbation.
9. **Human Approval** : arrêter le flux avant toute action qui exige une validation humaine.
10. **Memory** : enregistrer uniquement les éléments autorisés, utiles et rattachés à la bonne portée.

### Règles non négociables

- Aucun worker ne reçoit directement un secret fournisseur ou un jeton personnel.
- Aucun worker ne peut élargir ses propres permissions.
- Le broker n'est pas une seconde autorité de sécurité : le contrôleur JARVIS reste la source de décision.
- Les accès de mission doivent être limités par identité, mission, capacité, portée, durée et révocation.
- Les appels d'outils restent contrôlés au moment de leur exécution ; une autorisation préparée ne contourne pas le contrôle final.
- Une approbation humaine est liée à une action/mission précise et n'accorde pas implicitement d'autres droits.
- Les opérations avec effets externes doivent être idempotentes lorsque possible, ou signalées comme non rejouables.
- Annulation et expiration ne garantissent pas l'annulation d'un effet externe déjà réalisé.
- Les reprises sont bornées et ne doivent pas répéter aveuglément une opération non idempotente.
- Chaque livrable doit être vérifié et conservé avec sa provenance.

## 6. Plan de travail recommandé

### P0 — Audit de conception et contrats (avant tout code)

- Cartographier les chemins exacts d'exécution des capacités dans le pipeline conversationnel.
- Déterminer où les outils personnalisés sont construits, injectés et autorisés.
- Identifier les modèles de tâches, traces, événements, tâches persistantes et stockage déjà disponibles.
- Définir les états de mission et d'étape, les transitions permises et les états terminaux.
- Définir l'identité d'un worker et le format d'un grant de capacité.
- Définir les garanties d'annulation, expiration, reprise et idempotence.
- Produire des ADR ciblés avant implémentation.

**Sortie attendue :** contrats d'API internes, diagrammes de séquence, décisions d'architecture et matrice de risques.

### P1 — Mission Manager minimal

Construire d'abord un gestionnaire de missions persistant sans Computer Use et sans autonomie supplémentaire.

Capacités attendues :
- créer une mission à partir d'un plan validé ;
- conserver l'état et l'historique ;
- suivre les dépendances ;
- reprendre après redémarrage sans rejouer une étape terminée ;
- annuler une mission ;
- marquer explicitement les étapes non rejouables ;
- exposer un état consultable en lecture seule.

### P2 — Capability Broker sécurisé

- Grants courts, limités à une mission, un worker et une capacité.
- Vérification de l'identité et du périmètre à chaque appel.
- Révocation, expiration et protection contre le rejeu.
- Aucune exposition de credentials.
- Délégation finale à la frontière de sécurité JARVIS.
- Journal d'audit complet.
- Tests de refus par défaut et de contournement.

### P3 — Revue, reprise et fiabilité

- Revue des livrables par critères explicites.
- Nombre maximal de tentatives.
- Préservation des étapes réussies.
- Pas de répétition automatique des actions externes non idempotentes.
- Gestion des timeouts, workers perdus, processus interrompus et résultats incomplets.
- Tests d'injection de panne et de redémarrage.

### P4 — Outils personnalisés dans le pipeline

- Connecter les outils personnalisés aux agents via les contrats existants.
- Réutiliser les adaptateurs approuvés.
- Appliquer les permissions du sujet/agent au moment de l'appel.
- Ajouter les tests d'absence de droit, outil désactivé, capacité inconnue, payload invalide et fuite de secrets.

### P5 — Computer Use et multimodal

À traiter après la stabilisation des missions et du broker :
- module séparé ;
- permissions spécifiques par application et action ;
- confirmation humaine pour les opérations sensibles ;
- contrôle visuel post-action ;
- journalisation des captures et données sensibles ;
- tests sur les systèmes réellement ciblés.

### P6 — Mise à niveau Hermes

- Comparer la version épinglée aux versions amont ;
- vérifier les interfaces utilisées par `hermes_adapter.py` et `hermes_bridge.py` ;
- tester Windows et Linux, sessions, modèles, fournisseurs, erreurs et timeouts ;
- tester sur une branche isolée ;
- modifier le pin uniquement après validation.

## 7. Critères d'acceptation obligatoires

Une étape n'est pas considérée comme terminée uniquement parce que le code compile.

### Missions
- création, consultation, annulation et transitions d'état testées ;
- persistance après redémarrage ;
- aucune réexécution des étapes terminées ;
- reprise bornée et documentée ;
- dépendances respectées.

### Sécurité
- refus par défaut ;
- accès hors mission refusé ;
- grant expiré ou révoqué refusé ;
- worker non autorisé refusé ;
- payload hors contrat refusé ;
- aucun secret dans les prompts, journaux ou résultats ;
- approbation liée à la bonne action et au bon plan ;
- aucun contournement par appel direct au runtime.

### Fiabilité
- worker indisponible ;
- timeout ;
- processus interrompu ;
- résultat incomplet ;
- erreur de vérification ;
- annulation pendant une étape ;
- action externe non idempotente ;
- reprise après redémarrage.

### Qualité
- tests unitaires et intégration ;
- CI sur les versions Python prises en charge ;
- tests Windows/Linux lorsque concernés ;
- documentation et état du projet mis à jour ;
- validation réelle sur la machine cible pour les fonctions dépendantes du matériel ou du fournisseur.

## 8. Risques et points non tranchés

1. **Isolation réelle :** un worker en processus séparé n'est pas nécessairement isolé au niveau système. Le niveau d'isolation doit être défini selon les outils et les données accessibles.
2. **Rejeu :** une mission persistée ne suffit pas à rendre une opération externe sûre à rejouer.
3. **Permissions :** les grants de mission ne doivent pas remplacer les permissions globales JARVIS.
4. **Secrets :** les credentials doivent rester dans le service d'exécution approuvé.
5. **Stockage :** le choix entre SQLite, stockage événementiel ou autre doit être déterminé après inspection des services persistants déjà présents.
6. **Dépendances Dodaios :** ne pas importer son code ou ses dépendances sans examiner les versions, la licence, les vulnérabilités, la maintenance et les tests.
7. **Licence JARVIS :** aucun fichier `LICENSE` n'a été trouvé à la racine lors de l'inspection ciblée. Clarifier la licence du projet avant toute redistribution de code.
8. **Hermes :** la compatibilité de la version amont doit être prouvée par tests, pas déduite des notes de version.

## 9. Ce qui n'a pas été fait

- Aucun code applicatif modifié par l'audit comparatif lui-même.
- Aucun composant Dodaios copié.
- Aucun paquet ajouté ou mis à jour.
- Aucun changement de version Hermes.
- La validation applicative de la consolidation est effectuée séparément dans la PR #98 ; ce document ne revendique pas de tests propres supplémentaires.
- Aucun Computer Use ajouté.
- Aucun déploiement sur la machine cible.

Le présent document constitue une base de décision et de préparation. Les étapes d'implémentation doivent être menées séparément, avec tests et revue de chaque changement.

## 10. Sources de code

### JARVIS Enterprise
- [Orchestrateur MAF](https://github.com/MonkeyDBapt/Jarvis-Entreprise/blob/main/src/jarvis/orchestrator/maf_orchestrator.py)
- [Planification](https://github.com/MonkeyDBapt/Jarvis-Entreprise/blob/main/src/jarvis/orchestrator/planning.py)
- [Contrôle de sécurité](https://github.com/MonkeyDBapt/Jarvis-Entreprise/blob/main/src/jarvis/core/security.py)
- [Adaptateur Hermes](https://github.com/MonkeyDBapt/Jarvis-Entreprise/blob/main/src/jarvis/runtime/hermes_adapter.py)
- [Pont Hermes](https://github.com/MonkeyDBapt/Jarvis-Entreprise/blob/main/src/jarvis/runtime/hermes_bridge.py)
- [État actuel et reste à faire](https://github.com/MonkeyDBapt/Jarvis-Entreprise/blob/main/docs/etat-actuel-et-reste-a-faire.md)

### Dodaios
- [Worker Tool Broker](https://github.com/Dodaios/Dodaios/blob/main/dodaios/missions/workers/worker_tool_broker.py)
- [ADR 0025 — Mission-scoped Worker Tool Broker](https://github.com/Dodaios/Dodaios/blob/main/docs/adr/0025-mission-scoped-worker-tool-broker.md)
- [ADR 0031 — Mission-scoped Tool Preauthorization](https://github.com/Dodaios/Dodaios/blob/main/docs/adr/0031-mission-scoped-tool-preauthorization.md)
- [ADR 0023 — Hybrid Native Computer Use](https://github.com/Dodaios/Dodaios/blob/main/docs/adr/0023-hybrid-native-computer-use.md)


## 11. Complément d'inspection Dodaios — révision épinglée

Une inspection plus approfondie a été effectuée sur la révision Dodaios :

`a802239d96cd0e3e74c01aa44526969c0a188140`

Cette référence est utilisée pour éviter de mélanger des comportements issus de révisions différentes. Les liens vers les fichiers ci-dessous pointent vers cette révision.

### 11.1 Broker : garanties techniques observées

Le fichier `dodaios/missions/workers/worker_tool_broker.py` confirme que :

- le worker ne reçoit pas directement l'objet outil ni les credentials du connecteur ;
- l'exécution réelle reste côté superviseur via `ToolExecutor` ;
- le pont CLI passe par un endpoint HTTP loopback authentifié ; le chemin API peut utiliser un callback asynchrone direct ;
- les grants possèdent une durée de vie et peuvent être révoqués ;
- le catalogue exposé au worker est filtré selon les sources autorisées et une denylist ;
- les appels sont tracés avec un identifiant et un statut ;
- la révocation annule les tâches en cours lorsque possible ;
- si un appel actif est interrompu sans certitude sur son effet, son résultat est marqué `outcome_unknown`, plutôt que présenté comme un simple échec ;
- les outils récursifs ou de contrôle/configuration sensibles sont exclus du périmètre worker.

**Point architectural majeur :** le broker n'exécute pas lui-même les outils. Il délègue au gateway et au `ToolExecutor` du superviseur. C'est le principe à retenir pour JARVIS : les agents demandent une capacité ; un composant contrôlé vérifie et exécute.

### 11.2 Préautorisation : ne pas confondre approbation et permission

L'ADR-0031 de Dodaios décrit une préautorisation qui reste encadrée :

- elle est armée par le broker pour la durée de vie du grant ;
- l'ensemble autorisé est l'intersection entre les outils accordés et une allowlist de configuration ;
- la vérification est fail-closed ;
- le gate d'approbation reçoit une décision explicite sur le bus ; il n'est pas contourné ;
- la chaîne d'audit reste présente ;
- les familles d'outils sensibles ne sont pas autorisées par défaut.

Pour JARVIS, cela doit se traduire par deux décisions distinctes :
1. le contrôleur de sécurité détermine si le sujet est autorisé ;
2. le mécanisme d'approbation détermine si cette opération précise a reçu le consentement requis.

Une approbation ne doit jamais créer ou élargir un droit permanent.

### 11.3 Missions : états et récupération après crash

Les fichiers `dodaios/missions/state_machine.py` et `dodaios/missions/recovery.py` montrent que Dodaios possède une machine à états explicite, avec notamment :

- `PENDING`, `RUNNING`, `CRITIQUING`, `LOOPING` ;
- états terminaux `APPROVED`, `FAILED`, `CANCELLED`, `TIMED_OUT` ;
- `WAITING_CAPACITY`, état non terminal permettant de mettre une mission en attente et de la reprendre.

La récupération au démarrage ne se contente pas de marquer toutes les missions actives comme échouées. Le code documente des garde-fous contre les faux positifs lorsque plusieurs instances partagent la base :
- réconcilier l'en-tête avec un événement terminal déjà présent ;
- ignorer une mission dont l'activité est récente ;
- utiliser l'identité du propriétaire du processus lorsqu'elle est connue pour détecter un worker réellement orphelin.

Le document `docs/mission-capacity.md` décrit également les checkpoints, les reprises différées avec backoff, et le refus de basculer silencieusement vers une dépense API payante.

**Leçon pour JARVIS :** la persistance d'une mission doit être accompagnée d'une propriété de mission, de battements de vie, de règles de récupération, d'états légaux et de règles anti-rejeu. Un simple statut SQLite ne suffit pas.

### 11.4 Tests du broker observés

Les tests de cycle de vie consultés couvrent notamment :
- expiration d'un grant ;
- refus d'un appel après expiration ;
- révocation avant l'exécution d'un appel déjà résolu ;
- fermeture d'un grant pendant un appel actif ;
- retrait d'un outil du catalogue en cours de mission ;
- filtrage des outils récursifs.

Ces tests donnent une base de scénarios à adapter. Ils ne prouvent pas que le code Dodaios peut être copié tel quel dans JARVIS.

### 11.5 Priorités ajustées après cette inspection

L'ordre recommandé devient :

1. **Contrats et modèle de sécurité des missions** : identité, ownership, état, transitions, événements, traces, approbations.
2. **Mission Manager persistant et récupération** : machine à états, heartbeat/ownership, checkpoint, annulation, reprise et backoff.
3. **Capability Broker** : grant borné, catalogue filtré, révocation, expiration, résultat `outcome_unknown`, exécution par la frontière JARVIS.
4. **Tests de fiabilité et d'intégrité** : concurrence, multi-instance, crash, action externe interrompue, rejeu et secrets.
5. **Injection des outils personnalisés** dans le pipeline, derrière les mêmes contrats de sécurité.
6. **Computer Use et multimodal**, après stabilisation des couches précédentes.

Cette inspection renforce la priorité des missions persistantes et du broker, mais elle ne justifie toujours pas l'import de code Dodaios avant une analyse de dépendances, de licence et d'adaptation.

### Références Dodaios épinglées

- [Worker Tool Broker](https://github.com/Dodaios/Dodaios/blob/a802239d96cd0e3e74c01aa44526969c0a188140/dodaios/missions/workers/worker_tool_broker.py)
- [Machine à états](https://github.com/Dodaios/Dodaios/blob/a802239d96cd0e3e74c01aa44526969c0a188140/dodaios/missions/state_machine.py)
- [Récupération après crash](https://github.com/Dodaios/Dodaios/blob/a802239d96cd0e3e74c01aa44526969c0a188140/dodaios/missions/recovery.py)
- [Gestionnaire de missions](https://github.com/Dodaios/Dodaios/blob/a802239d96cd0e3e74c01aa44526969c0a188140/dodaios/missions/manager.py)
- [ADR-0031 — Préautorisation liée à une mission](https://github.com/Dodaios/Dodaios/blob/a802239d96cd0e3e74c01aa44526969c0a188140/docs/adr/0031-mission-scoped-tool-preauthorization.md)
- [Capacité et reprise des missions](https://github.com/Dodaios/Dodaios/blob/a802239d96cd0e3e74c01aa44526969c0a188140/docs/mission-capacity.md)


## 12. Audit des demandes de fusion déjà ouvertes dans JARVIS

Une inspection des PR ouvertes le 6 novembre 2026 a révélé des travaux préexistants directement liés à la présente feuille de route. Ils doivent être traités avant toute nouvelle implémentation.

| PR | Branche source | Base | État observé | Portée |
|---|---|---|---|---|
| [#94](https://github.com/MonkeyDBapt/Jarvis-Entreprise/pull/94) | `feat/orchestrator-tool-environment` | `main` | Ouverte, non brouillon, mergeable=true | Expose l'environnement d'outils comme capacités de l'orchestrateur via la frontière de sécurité |
| [#96](https://github.com/MonkeyDBapt/Jarvis-Entreprise/pull/96) | `step-6-tools-runtime-integration` | `step-6-tools-resource-infrastructure` | Ouverte, brouillon | Branche l'environnement d'outils au pipeline et ajoute des API directes d'inventaire/exécution |
| [#91](https://github.com/MonkeyDBapt/Jarvis-Entreprise/pull/91) | `security/require-explicit-tool-allowlists` | `main` | Ouverte, non brouillon, mergeable=true | Rend les allowlists HTTP et GitHub explicitement deny-all par défaut |

### 12.1 PR #94 — point d'intégration sécurité/capacités

La PR #94 est basée directement sur le commit `main` de référence `c5ee6991` et comporte cinq commits en avance, sans commit en retard au moment de la comparaison.

Elle propose :
- un `ToolEnvironment` partagé avec le même `SecurityController` que l'orchestrateur ;
- l'enregistrement des adaptateurs approuvés comme capacités ;
- la vérification de l'absence de doublons et d'adaptateurs manquants ;
- une validation avant mutation des registres ;
- l'encapsulation du payload avec le sujet provenant de l'appel d'orchestration de confiance ;
- aucune affectation d'agent ni permission automatique.

Les tests ajoutés couvrent notamment le refus par défaut, l'utilisation du contrôleur partagé, le refus d'une configuration invalide et l'exécution contrôlée d'un outil.

**Limite déclarée dans la PR :** le pipeline conversationnel principal ne construit pas encore automatiquement l'environnement d'outils.

**Décision :** conserver cette PR comme candidat de référence pour l'intégration outils → capacités, sous réserve de validation CI et de revue du code complet. Ne pas réimplémenter cette partie sur une autre branche.

### 12.2 PR #96 — branche trop divergente pour être reprise directement

La PR #96 contient un branchement de l'environnement d'outils dans `src/jarvis/pipeline.py`, ainsi qu'un accès direct à l'inventaire et à l'exécution des outils par l'orchestrateur.

Cependant, sa base est `step-6-tools-resource-infrastructure`, pas `main`. La comparaison de sa branche source avec `main` indiquait 19 commits en avance et 142 en retard. La comparaison avec la branche de la PR #94 indiquait 19 commits en avance et 147 en retard, avec une divergence d'historique.

Cela crée un risque élevé de réintroduire des versions anciennes ou des changements incompatibles si la branche est fusionnée directement.

**Décision :** ne pas fusionner la PR #96 telle quelle et ne pas la prendre comme nouvelle base. Extraire uniquement, après revue, le besoin fonctionnel de branchement pipeline, puis l'adapter sur une branche basée sur le `main` actuel et sur le contrat de la PR #94.

### 12.3 PR #91 — sécurisation des allowlists

La PR #91 transforme l'absence de liste d'hôtes ou de dépôts autorisés en politique deny-all, ce qui évite de traiter une configuration vide comme une permission générale.

La comparaison indiquait cinq commits en avance et un commit en retard par rapport à `main`. La PR est annoncée mergeable par GitHub, mais elle nécessite de vérifier son statut CI et sa compatibilité avec les changements récents.

**Décision :** conserver la correction de sécurité ; vérifier le diff et la CI après mise à jour de sa base avant toute fusion.

### 12.4 Validation CI observée

La consultation des statuts de commit pour les têtes des PR #91, #94 et #96 n'a renvoyé aucun statut exploitable. Cela ne permet pas de conclure que les tests ont réussi.

Les descriptions des PR #94 et #96 signalent elles-mêmes une validation CI encore à confirmer ou des lancements qui échouaient avant le démarrage des jobs.

**Décision :** aucune de ces PR ne doit être considérée comme validée uniquement parce que GitHub la marque mergeable.

### 12.5 Ordre de traitement corrigé

1. Revoir la PR #94 et confirmer ses tests/contrats.
2. Revoir la PR #91 et la remettre à jour par rapport à `main`, puis confirmer la CI.
3. Décider de l'intégration de #94 et #91 selon la stratégie de branches du projet.
4. Reprendre uniquement le branchement pipeline de #96 sur une branche actuelle, sans reprendre son historique divergent.
5. Une fois l'environnement d'outils intégré, commencer la conception du Mission Manager et du Capability Broker inspirés de Dodaios.

Cet ordre évite de développer la gestion des missions au-dessus d'une couche d'outils encore en cours de stabilisation.


## 13. Diagnostic CI détaillé des PR d'intégration

Les workflows GitHub Actions associés aux commits des PR ont été consultés, et pas seulement leurs badges de statut.

### 13.1 PR #94 — échec reproductible sur la construction de l'environnement

Workflow consulté : run `39773482309`, commit `a1140b304af6024f5246dea08b376871fe9980d5`.

Sur les jobs Python 3.10 à 3.14, le test suite échoue. Le job Python 3.13 indique notamment :

- trois erreurs de construction de l'environnement d'outils ;
- les trois erreurs aboutissent à `ValueError: an explicit HTTPS host allowlist is required` dans `WebIntegration` ;
- cinq tests de parcours conversationnel échouent ensuite car le pipeline retourne `success=False` ;
- 478 tests ont été exécutés sur ce job, avec 5 échecs et 3 erreurs.

Cela confirme que la PR #94 ne peut pas être considérée comme validée dans son état testé.

### 13.2 PR #91 — correction pertinente, validation à obtenir

Le diff de la PR #91 modifie `WebIntegration` pour que la liste vide soit un adaptateur deny-all valide, et modifie `GitHubIntegration` pour que l'absence de liste de dépôts signifie également deny-all.

Cette correction traite directement la cause des trois erreurs observées dans le workflow de la PR #94.

Le run initial de la PR #91 (`39691451447`) ne fournissait pas de détails de jobs exploitables. Une relance des jobs échoués a été demandée le 6 novembre 2026. Son résultat reste à vérifier avant de conclure.

### 13.3 PR #96 — échec CI et divergence de branche

Workflow consulté : run `41920845683`, commit `d61027d24ab57df3704f1ae21e853aebf8bba807`.

Le smoke test Hermes réussit, mais les suites de tests échouent sur Python 3.10, 3.11, 3.12, 3.13 et 3.14. Les journaux montrent les mêmes erreurs de construction Web et des échecs en cascade du pipeline.

Le problème de liste d'hôtes vide est donc présent dans cette branche également. La divergence de 142 commits derrière `main` reste un motif indépendant de ne pas fusionner cette branche telle quelle.

### 13.4 Conséquence opérationnelle

- Ne pas déclarer la PR #94 validée avant une exécution complète après intégration de la correction deny-all.
- Ne pas fusionner #91 sur la seule base de son diff : attendre le résultat de la relance et confirmer que la branche est à jour.
- Ne pas réutiliser la branche #96 comme base d'intégration.
- Après stabilisation de #91 et #94, reprendre uniquement le branchement pipeline nécessaire sur la base actuelle de `main`, puis relancer toute la matrice CI.

Aucun de ces échecs ne démontre à lui seul une régression du commit `main` : ils concernent les têtes de branches des PR examinées.


## 14. Complément JARVIS — persistance disponible pour une future gestion des missions

Inspection ciblée supplémentaire des fichiers :
- `src/jarvis/memory/sqlite_store.py`
- `src/jarvis/memory/operational.py`
- `src/jarvis/communication/events.py`
- `src/jarvis/communication/models.py`
- `src/jarvis/observability/tracing.py`
- `src/jarvis/observability/audit.py`
- `src/jarvis/runtime/config.py`
- `src/jarvis/pipeline.py`

### 14.1 Ce qui est déjà persistant

Le pipeline crée un `SQLiteMemoryStore` dans `data_dir()/memory.sqlite3`. Il stocke les échanges de conversation comme des objets `Memory`, avec une portée de session et des métadonnées structurées.

Cette base est donc une persistance de mémoire/conversation. Elle n'est pas un registre de missions ni un journal transactionnel de leurs effets.

### 14.2 Ce qui reste en mémoire du processus dans les composants inspectés

- `InMemoryEventDelivery` distribue les événements de façon synchrone et conserve les abonnements en mémoire.
- `TraceRecorder` conserve ses spans dans une liste en mémoire.
- `AuditRecorder` conserve ses événements dans une liste en mémoire.
- `CommunicationMessage` et `CommunicationEvent` portent déjà des identifiants de corrélation, de causalité, de session et de tâche, mais ces modèles ne constituent pas eux-mêmes un stockage durable.

Aucun stockage persistant de missions ou de transitions de mission n'a été identifié dans ces fichiers ciblés. Cela ne constitue pas une preuve exhaustive de l'absence d'un tel composant ailleurs dans le dépôt.

### 14.3 Recommandation de stockage

Ne pas détourner la table `memories` pour stocker des missions. Les objets et politiques de mémoire répondent à une autre finalité.

Pour une première version locale, étudier une base dédiée, par exemple `data_dir()/missions.sqlite3`, avec des tables séparées :

| Table proposée | Rôle |
|---|---|
| `missions` | Identité, propriétaire, projet, état, version, dates, échéance et propriétaire d'exécution |
| `mission_steps` | Étapes, dépendances, agent affecté, état, tentatives, contrat de payload et résultat expurgé |
| `mission_events` | Journal append-only des transitions et événements métier |
| `capability_grants` | Métadonnées des grants, portée, expiration, révocation et empreinte du jeton |
| `mission_outbox` | Événements à publier après validation transactionnelle, avec déduplication |

Le choix d'une base dédiée est une proposition à valider après inspection du système de sauvegarde/restauration et des règles de fermeture des connexions SQLite.

### 14.4 Contrats de données à définir avant le code

- `mission_id`, `step_id`, `worker_id`, `agent_id`, `subject_id`, `capability_id` distincts.
- Un `instance_id` aléatoire pour chaque processus JARVIS propriétaire de missions.
- Un numéro de version optimiste sur mission/étape pour refuser les mises à jour concurrentes obsolètes.
- Un heartbeat et un bail d'ownership avec expiration.
- Un identifiant de corrélation et de trace propagé aux événements et appels d'outils.
- Des identifiants d'événements uniques et une publication dédupliquée.
- Les payloads et sorties persistés doivent être bornés, validés et expurgés des secrets.
- Les grants persistés ne contiennent jamais le bearer token brut : seulement son empreinte et ses métadonnées.
- Une étape dont l'effet externe est incertain passe dans un état explicite de réconciliation ; elle n'est pas rejouée automatiquement.

### 14.5 Règle transactionnelle fondamentale

Pour toute opération à effet externe :

1. enregistrer l'intention et l'identifiant d'idempotence avant l'appel ;
2. vérifier le grant et les permissions au moment de l'exécution ;
3. exécuter via le broker et l'adaptateur approuvé ;
4. enregistrer le résultat observé et l'événement de fin ;
5. si le processus s'interrompt après l'effet externe mais avant l'enregistrement du résultat, marquer l'issue comme inconnue et demander une réconciliation.

Une transaction SQLite ne peut pas rendre atomique un appel à un service externe. La conception doit donc traiter explicitement la fenêtre entre l'effet externe et l'écriture du résultat.

### 14.6 Séparation des responsabilités

- **Mission Manager** : cycle de vie et persistance de la mission.
- **AgentCoordinator** : choix de l'agent existant adapté à une étape.
- **Worker Runtime** : exécution isolée d'une étape.
- **Capability Broker** : accès temporaire et limité aux outils du superviseur.
- **SecurityController** : décision finale d'autorisation.
- **Approval Service** : consentement humain pour l'action précise.
- **Trace/Audit** : corrélation et preuve des décisions et résultats.

Le Mission Manager ne doit pas devenir un deuxième orchestrateur décisionnel qui concurrence `JarvisOrchestrator`.

## 15. Correction de test sur la PR #91 et validation en cours

Après la relance du workflow initial de la PR #91, les cinq matrices Python ont révélé une erreur unique : `test_github_rejects_non_repository_paths` instancie `GitHubIntegration()` sans allowlist, puis attend une erreur de validation de chemin. Avec la nouvelle politique deny-all, l'appel est légitimement refusé plus tôt par `PermissionError`.

Le test visait la validation du chemin, pas le refus d'un dépôt non autorisé. Son fixture a donc été corrigé sur la branche de la PR #91 pour fournir explicitement le dépôt `MonkeyDBapt/Jarvis-Entreprise` comme allowlist. Aucun code de production n'a été modifié par cette correction.

- Commit de correction : `433543b68675bcaab6a7bc09ef6d7b569742a4c4`.
- Workflow associé : run `42135742233`, terminé avec succès.
- Résultats : tests Python 3.10, 3.11, 3.12, 3.13 et 3.14 réussis ; compatibilité Windows Python 3.12 réussie ; smoke test Hermes réussi.
- La CI est donc verte sur ce commit corrigé. La PR reste non fusionnée et sa base doit rester synchronisée avec `main`.


## 16. Addendum après fusion de la PR #98

La présente section prévaut sur les constats antérieurs du document qui décrivaient l'état de `main` avant la consolidation du runtime d'outils.

Référence : commit de fusion PR #98 `dfdfdf47de74be402312872a28bea8cd7edd1451`. Le dernier run CI sur la tête de PR, `42218066279`, a réussi pour Python 3.10 à 3.14, Windows/PowerShell et le smoke test Hermes.

### Changements désormais présents dans main

- Le pipeline conversationnel construit l'environnement d'outils et le raccorde à `JarvisOrchestrator`.
- Le même `SecurityController` est partagé par l'environnement d'outils et l'orchestrateur.
- Les adaptateurs sont exposés comme capacités, sans affectation d'agent ni permission automatique.
- Les allowlists Web/GitHub absentes ou vides entraînent un refus par défaut.
- Le lanceur Windows attend la disponibilité de `/health`, réutilise un serveur JARVIS déjà actif et refuse un port occupé par un autre service.
- L'API de catalogue charge les définitions personnalisées activées d'agents et d'outils avant de synchroniser l'inventaire ; les configurations privées ne sont pas sérialisées.

### Limites toujours ouvertes

- Le `SecurityController` fourni au pipeline reste construit en mémoire ; aucune persistance durable des grants/affectations n'est ajoutée par la PR #98.
- L'enregistrement d'une capacité ne donne pas à un agent le droit de l'utiliser : l'affectation et l'autorisation doivent rester explicites.
- Le catalogue reste un index descriptif ; il ne constitue ni un broker ni un moteur d'exécution.
- La gestion utilisateur complète des affectations et permissions dans l'interface reste à terminer.
- Aucun Mission Manager persistant, mécanisme de reprise de mission ou broker à grants limités dans le temps n'est ajouté.
- La CI ne remplace pas la recette sur le PC Windows réel avec fournisseur/modèle configuré.

Les PR #91 et #93 ont été fermées comme remplacées par la consolidation. La PR #94 est fusionnée. La PR #96 n'est pas à fusionner telle quelle car sa base est ancienne et divergente. Le contenu documentaire de la PR #97 est repris ici sur une branche propre ; son historique de branche n'est pas repris.


---

## 17. Addendum de consolidation — 29 novembre 2026

Cette section actualise les constats historiques ci-dessus. En cas de divergence, elle prévaut pour l'état des PR et du dépôt à cette date.

### 17.1 Mission Manager

Le Mission Manager est désormais présent dans `main`, avec une implémentation plus récente que celle de l'ancienne PR #101. L'intégration actuelle comprend :
- initialisation paresseuse par les services runtime et stockage SQLite dédié ;
- injection dans l'orchestrateur ;
- suivi du cycle de vie des missions et étapes pendant l'exécution ;
- routes API locales de consultation, événements, annulation et reprise ;
- contrôles de boucle locale pour les opérations de gestion.

La branche #101 est ancienne et divergente de `main`. Ses fichiers ne doivent pas être fusionnés tels quels. Sa documentation d'origine a été remplacée par une documentation actualisée dans la PR de consolidation.

### 17.2 Runtime d'outils

L'environnement d'outils et sa frontière de sécurité sont déjà intégrés dans `main`. Le pipeline construit l'environnement et l'orchestrateur enregistre les adaptateurs comme capacités, avec le même contrôleur de sécurité et sans permission automatique.

L'ancienne PR #96 contenait néanmoins des fonctions complémentaires absentes de `main` : installation dynamique d'adaptateurs revus, inventaire direct des outils, vérification de leur autorisation et exécution normalisée depuis l'orchestrateur. Ces éléments ont été adaptés à l'architecture actuelle et accompagnés de tests dans la PR de consolidation. La branche historique #96 reste trop divergente pour être fusionnée directement.

Ces ajouts n'autorisent ni l'exécution de code tiers arbitraire, ni l'installation automatique de logiciels, ni le contrôle général du bureau. Les permissions explicites et la frontière d'exécution restent obligatoires.

### 17.3 PR ouvertes comparées

L'inventaire du 29 novembre 2026 identifie les PR ouvertes suivantes :

| PR | État observé | Décision de consolidation |
|---|---|---|
| #114 | Brouillon, base `main` | PR de consolidation : protections API/SQLite, tests, documentation et portage ciblé des fonctions utiles de #96 |
| #101 | Ouverte, branche divergente | Ne pas fusionner : implémentation du Mission Manager déjà présente dans `main`, dans une version plus récente |
| #99 | Ouverte, documentaire | Récupérer les corrections documentaires encore utiles ; ne pas reprendre son ancien document d'état à la place de l'état plus récent |
| #97 | Brouillon, documentaire | Audit comparatif conservé ici ; branche historique non reprise |
| #96 | Brouillon, base ancienne | Ne pas fusionner la branche ; seules les fonctions complémentaires ont été adaptées sur la base actuelle |

### 17.4 Règle de validation

La PR de consolidation doit être validée par la matrice CI complète avant d'être déclarée prête. Les contrôles attendus couvrent Python 3.10 à 3.14, Windows Python 3.12 et le smoke test Hermes. Les tests ajoutés au runtime d'outils doivent notamment confirmer :
- enregistrement dynamique d'un adaptateur avec identifiant correspondant ;
- mise à jour du catalogue et du registre de capacités ;
- refus d'exécution sans permission ;
- exécution autorisée uniquement après grant explicite ;
- absence d'enregistrement partiel lorsqu'un adaptateur est invalide.

Une CI verte ne remplace pas la recette Windows locale, notamment le démarrage du runtime, le fournisseur/modèle réel et l'interface.

### 17.5 Référence de consolidation

La branche `audit/preflight-hardening-2026-11-20` est utilisée comme base de consolidation de la PR #114. Les anciennes branches #96, #97, #99 et #101 ne doivent pas être fusionnées directement dans `main`. Leur contenu utile est soit déjà présent dans `main`, soit repris et actualisé dans la PR de consolidation.

