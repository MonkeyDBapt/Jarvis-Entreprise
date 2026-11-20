# Permissions persistantes et approbations humaines

## Portée

Cette couche complète les contrôles existants sans remplacer le Capability Broker, les affectations de capacités, l'autonomie ni les frontières d'exécution des outils.

La source d'autorisation opérationnelle est le `SecurityController`, partagé par le runtime. Le `PermissionRegistry` reste un catalogue de définitions ; une définition, une affectation de capacité ou une appartenance à une équipe ne confère aucun droit.

## Stockage local

Le runtime utilise le répertoire défini par `JARVIS_DATA_DIR` (par défaut `.data/`) :

- `permissions.sqlite3` : droits, demandes d'approbation et approbations d'action ponctuelles ;
- `audit.sqlite3` : événements d'audit persistants ;
- `owner-approval.token` : preuve locale de l'autorité propriétaire.

Les bases SQLite utilisent des transactions, un délai d'attente de verrouillage et le mode WAL. Le schéma de permissions est versionné et migré. Les fichiers `.data/` sont ignorés par Git. Les bases de permissions, d'audit et de missions ainsi que leurs fichiers WAL/SHM sont restreints à `0600` sous POSIX ; la base de mémoire applique également cette restriction. Le jeton propriétaire est créé avec un mode restrictif et sa permission est réappliquée lorsqu'il est relu. Sous Windows, la protection dépend des ACL héritées du compte qui exécute JARVIS.

Les bases ne sont pas chiffrées par l'application : leur confidentialité repose sur les permissions du système d'exploitation et la protection du compte local.

## Modèle d'autorisation

Chaque droit correspond à une correspondance exacte :

`subject_type + subject_id + action + resource + scope`

Types acceptés : `principal`, `agent`, `team`, `tool`, `service`, `user`.

Aucun joker, héritage ou élévation implicite n'est appliqué. En particulier :

- appartenir à une équipe ne donne aucun droit ;
- affecter une capacité à un agent ou à une équipe ne donne aucun droit ;
- enregistrer un outil ou un service ne donne aucun droit ;
- une permission d'équipe doit être demandée avec le sujet de type `team` ; elle ne se propage pas automatiquement aux agents membres.

Le refus par défaut est conservé. Les contrôles du Capability Broker et de l'exécuteur sont réévalués au moment de l'exécution.

Exception technique strictement limitée : la capacité intégrée `response`, qui ne fait que restituer une réponse déjà produite et ne déclenche aucun effet externe, est déclarée `requires_permission=False`. Toutes les autres capacités, y compris les autres capacités intégrées et tous les outils personnalisés, exigent une permission explicite. Cette exception ne peut pas être définie depuis un manifeste d'agent ou d'outil.

## Durée et révocation

Un droit peut être :

- permanent : jusqu'à sa révocation ;
- temporaire : durée explicite, limitée à un an maximum ;
- ponctuel : une seule utilisation, valable au plus quinze minutes.

La révocation désactive immédiatement tous les droits actifs correspondant exactement au sujet, à l'action, à la ressource et au périmètre. L'historique reste consultable.

Pour les outils, le contrôle externe et le contrôle final de l'intégration partagent le même contexte d'autorisation. Un droit ponctuel est consommé une seule fois, à la frontière finale de l'outil.

## Approbations humaines

Une tentative refusée sur une frontière persistante crée une demande en attente (24 heures par défaut, jusqu'à 7 jours). Cette demande ne constitue pas un droit et n'autorise aucune exécution.

Deux types sont distingués :

- `permission` : l'approbation crée un droit ponctuel, temporaire ou permanent ;
- `action` : l'approbation ponctuelle autorise une seule reprise d'une opération déjà autorisée mais soumise à une supervision humaine. Elle ne crée pas de permission.

L'approbation est liée à la combinaison exacte sujet/action/ressource/périmètre. Une approbation d'action ne peut être que ponctuelle. Une demande approuvée ne relance jamais automatiquement l'opération : l'appelant doit la soumettre à nouveau. Les agents peuvent demander une approbation, mais ne peuvent pas la décider ; la décision requiert la preuve locale du propriétaire et une confirmation interactive. Les mutations persistantes `allow` et `revoke` exigent elles aussi cette preuve propriétaire. Le runtime ne conserve que l'empreinte du jeton dans le contrôleur et ne publie pas le jeton dans l'orchestrateur. L'agent opérationnel prépare et affecte les capacités, mais ne crée aucun droit.

## Commandes locales

Après installation du paquet :

```bash
jarvis-permissions pending
jarvis-permissions grants
jarvis-permissions audit --limit 50
jarvis-permissions approve <request_id> --mode once
jarvis-permissions approve <request_id> --mode temporary --duration-seconds 3600
jarvis-permissions approve <request_id> --mode permanent
jarvis-permissions deny <request_id>
jarvis-permissions grant <subject_id> <action> <resource> --subject-type agent --scope global
jarvis-permissions revoke <subject_id> <action> <resource> --subject-type agent --scope global
```

Chaque décision de création, d'approbation ou de révocation exige une confirmation interactive. Pour les demandes de type `action`, seul le mode `once` est accepté.

## Audit

Les événements de sécurité, de décision, de révocation et d'approbation sont conservés dans SQLite. Les métadonnées sont récursivement expurgées pour les clés qui évoquent notamment des secrets, jetons, mots de passe, identifiants d'API ou autorisations. Les payloads d'outils ne sont pas ajoutés à l'audit de sécurité. La commande `jarvis-permissions audit` permet de consulter les derniers événements sans afficher les métadonnées sensibles.

L'audit est consultable par les composants qui utilisent le contrat `AuditRecorder`, y compris après redémarrage.

## Intégration runtime

`RuntimeServiceContainer` construit une seule instance persistante de `SecurityController` et la partage entre les orchestrateurs créés pour les requêtes successives. Le même contrôleur est injecté dans l'environnement d'outils. Le CLI conversationnel et le CLI simple utilisent ce conteneur ; les appels directs de composants construits sans stockage restent explicitement éphémères et ne constituent pas le runtime opérationnel persistant.

L'`AuthorizationEvaluator` par défaut de l'orchestrateur lit désormais le `SecurityController` partagé. Le registre historique d'affectations de permissions reste disponible pour les usages isolés et la compatibilité, mais n'est pas la source de droits du runtime opérationnel.

## Validation attendue

La CI doit confirmer :

- persistance après recréation du contrôleur et redémarrage du runtime ;
- correspondance exacte par type de sujet et périmètre ;
- expiration et révocation ;
- consommation atomique des droits ponctuels ;
- demandes d'approbation en attente sans exécution ;
- refus d'un jeton propriétaire invalide ;
- approbations permission et action distinctes ;
- absence d'élévation par appartenance d'équipe ou affectation de capacité ;
- partage du contrôle entre broker, exécuteur et intégration outil ;
- persistance et expurgation de l'audit ;
- compatibilité Python 3.10 à 3.14 et Windows.

**Validation CI vérifiée le 20 novembre 2026 :** le commit `dca60c1ac54bcfe7c07f3f508d81d976d85165cb` a passé le workflow `Validation` (run `44667029867`) sur Python 3.10 à 3.14, Windows Python 3.12 et le smoke test Hermes. La suite inclut les tests de persistance, d'expiration/révocation, d'approbation, de contrôle propriétaire, de permissions et d'intégration API. Cette CI ne vérifie pas les ACL réelles du compte Windows de l'utilisateur ni la protection physique de ses fichiers sur le PC cible.
