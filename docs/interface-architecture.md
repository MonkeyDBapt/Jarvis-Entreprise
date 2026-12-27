# JARVIS Enterprise — Architecture de l’interface utilisateur complète

**Statut :** architecture proposée pour l’étape 7, branche `feature/interface-complete`.
**Base :** branche `main` du dépôt, commit de référence `dafda69c5216b05dc335fc27579a3070a74e3430`.
**Périmètre :** interface Web principale uniquement. Cette étape ne démarre pas l’étape 8.

## 1. Décisions d’architecture

L’interface est une couche de présentation et de pilotage. Elle ne remplace ni le cœur décisionnel, ni le pipeline, ni l’orchestrateur, ni Hermes.

Principes obligatoires :

- Le backend JARVIS reste la source de vérité.
- Le frontend appelle les contrats HTTP existants ; il ne reproduit aucune règle métier ou de sécurité.
- Les registres spécialisés restent les sources de vérité pour modèles, agents, capacités, outils et services.
- Toute action sensible est autorisée et vérifiée par le backend au moment de l’exécution.
- Une fonctionnalité sans endpoint opérationnel reste explicitement indisponible ou en lecture seule.
- Aucun secret, jeton propriétaire, chemin privé, configuration brute de fournisseur ou sortie interne d’exception n’est transmis au navigateur.
- L’interface reste utilisable sur ordinateur et s’adapte aux petits écrans.
- Les fonctions mémoire et voix déjà présentes sont conservées.

### Technologie frontend retenue

Conserver une interface Web sans dépendance JavaScript runtime supplémentaire, organisée en modules ES natifs (HTML/CSS/JavaScript). Cette décision réutilise la pile actuelle et évite d’imposer Node, un bundler ou un framework au démarrage de JARVIS.

Les ressources statiques doivent être placées dans le package Python, par exemple :

```text
src/jarvis/interfaces/
├── api.py
├── web.py
├── ui.py                 # façade / compatibilité
└── frontend/
    ├── index.html
    ├── css/app.css
    └── js/
        ├── app.js
        ├── api.js
        ├── state.js
        ├── navigation.js
        ├── views/
        │   ├── chat.js
        │   ├── missions.js
        │   ├── organization.js
        │   ├── resources.js
        │   ├── security.js
        │   └── settings.js
        └── components/
            ├── status.js
            ├── dialogs.js
            └── notifications.js
```

Le serveur sert ces fichiers depuis le package installé, jamais depuis un chemin absolu de poste de travail. Le routage statique utilise une liste de chemins autorisés, refuse les traversées de répertoires et définit les bons types MIME. L’ancienne interface reste disponible comme fallback pendant la migration.

## 2. Structure de l’application

### Navigation principale

- **Accueil** — surface par défaut : demande, accords en attente, activité du jour, état du système.
- **Conversation** — historique et sessions.
- **Corps** — réseau cliquable des composants, de leurs connexions et de leur état réel.
- **Missions** — suivi détaillé des missions et de leurs événements.
- **Agents** — pôles, équipes et profils d’agents.
- **Mémoire** — carte et liste des souvenirs, recherche, ajout, export et suppression.
- **Réglages** — trois onglets : vue d’ensemble (modèles, accès de l’assistant, voix, préférences, arrêt d’urgence), Sécurité (demandes d’approbation, droits actifs, audit) et Ressources (capacités, outils, services).

La navigation est une colonne d’icônes. Sur petit écran, elle passe en bas. L’attribut `data-screen` de la page choisit les couleurs de l’écran affiché.

La cloche de la barre supérieure réunit les accords en attente et les résultats des missions et des tâches. L’état « lu » est gardé dans le navigateur.

### Accueil et Corps

- Les deux écrans réutilisent les routes existantes ; `overview.js` rassemble les lectures. Une lecture en échec est affichée comme indisponible, jamais comme une absence.
- Le corps dessine un bouton par élément réel et ses connexions lues dans les données. Le rôle d’un agent et la composition d’une équipe passent par les mêmes routes que l’écran Agents.
- Le décor est peint une seule fois (`js/scene.js` pour l’accueil et la mémoire, `js/network.js` pour le corps) et repeint seulement si la taille ou une donnée change. Seules de petites lumières bougent, à 15 images par seconde au plus. Elles s’arrêtent pendant qu’un modèle répond, quand l’onglet est caché, si le système demande moins d’animations ou si l’utilisateur coupe l’animation. Rien n’est interrogé quand l’onglet est caché.
- Les accords donnés depuis ces écrans sont limités à une utilisation ; la portée complète se règle dans Sécurité.

### Conversation

- Liste des sessions récentes, création et restauration.
- Fil de conversation accessible, distinction utilisateur / JARVIS / erreur.
- Zone de saisie avec Entrée pour envoyer et Maj+Entrée pour une nouvelle ligne.
- État d’envoi, délai d’attente, réponse vide, erreur réseau et nouvelle tentative explicite.
- Sélecteur de modèle regroupé par fournisseur, avec choix automatique.
- Sélecteur d’agent explicite ; le choix automatique reste le défaut.
- Affichage du fournisseur et du modèle réellement sélectionnés seulement si le backend les retourne.
- Aucun planning forcé par le frontend : le cœur décisionnel conserve le choix lorsque le champ `planning` est absent.

### Missions

- Liste filtrable par statut et planning par jour, avec les tâches planifiées.
- Vue détaillée d’une mission, étapes et leur résultat, dépendances, agent affecté et chronologie des événements.
- Actualisation périodique avec état de fraîcheur visible.
- Annulation uniquement lorsque le backend l’autorise.
- Reprise affichée uniquement si `can_resume=true`, avec confirmation explicite et avertissement sur une éventuelle nouvelle consommation du modèle.
- Les étapes non rejouables restent bloquées pour réconciliation ; le frontend ne contourne jamais cette règle.

### Organisation

- Présentation visuelle des pôles, équipes et agents.
- Création/modification/suppression des profils d’agents personnalisés via le contrat existant.
- Édition de l’organisation via une interface structurée ; l’API actuelle conserve le manifeste comme source de vérité.
- Un rôle, une capacité déclarée ou une appartenance à une équipe ne confère aucune permission.

### Ressources

- Modèles : nom, fournisseur, identifiant, type, capacités et description.
- Agents : profils et disponibilité déclarée.
- Capacités : inventaire descriptif.
- Outils : inventaire, adaptateur déclaré, risque et statut activé/désactivé lorsque ces métadonnées sont exposées.
- Services : état du registre central, dépendances, gestion externe et état de santé.
- Les éléments descriptifs ne sont jamais présentés comme exécutables par leur seule présence dans le catalogue.

### Sécurité

- Demandes en attente avec sujet, action, ressource, portée, motif, type et expiration.
- Droits actifs avec durée, portée et nombre d’utilisations restantes.
- Journal d’audit expurgé.
- Décision d’approbation avec confirmation de l’utilisateur, mode de grant explicite et motif.
- Les approbations d’action restent ponctuelles.
- Le jeton propriétaire reste dans le processus backend et n’est jamais envoyé au navigateur.
- Les endpoints de mutation sont limités au loopback, same-origin et protégés contre les requêtes cross-site.
- Une approbation ne relance jamais automatiquement l’action initiale.

### Paramètres

- Préférences d’interaction (langue, ton, niveau de détail) conservées localement.
- Portée utilisateur/projet mémoire, avec accès explicite aux fonctions mémoire existantes.
- Préférences de modèle et d’agent conservées localement.
- État de la dictée et de la synthèse vocale, avec distinction navigateur / moteur local.
- Les fonctions non configurées sont désactivées et expliquées ; aucun moteur ou modèle n’est téléchargé automatiquement.

## 3. Contrats API existants à réutiliser

| Fonction | Contrat actuellement présent |
|---|---|
| Santé | `GET /health`, `GET /ready` |
| Conversation | `POST /v1/requests`, `POST /v1/requests/{id}/cancel` |
| Sessions | `GET /v1/sessions`, `GET /v1/sessions/{id}/messages` |
| Modèles | `GET /v1/models`, `POST /v1/models` (déclare un modèle déjà installé dans Ollama), `DELETE /v1/models/{id}` (le retire de la liste, sans le désinstaller) ; écritures en boucle locale + same-origin |
| Catalogue | `GET /v1/resources` |
| Outils personnalisés | `GET/PUT /v1/tools/manage` (boucle locale, validation stricte, redémarrage requis) |
| Services | `GET /v1/services` (snapshot santé, sans démarrage implicite) |
| Mises à jour | `GET /v1/updates`, `POST /v1/updates/install` (script officiel, sans paramètre), `GET /v1/updates/status` |
| Système | `GET /v1/system` (version, moteur, mémoire du PC, modèles Ollama ; ne charge aucun modèle) |
| Sécurité | `GET /v1/security/approvals`, `GET /v1/security/grants`, `GET /v1/security/audit`, `POST /v1/security/approvals/{id}/decision`, `POST/DELETE /v1/security/grants` (boucle locale + same-origin) |
| Agents | `GET /v1/agents`, `GET /v1/agents/manage`, `PUT /v1/agents/manage` |
| Organisation | `GET /v1/organization`, `POST /v1/organization` |
| Missions | `GET /v1/missions`, `GET /v1/missions/{id}`, `GET /v1/missions/{id}/events`, `POST /v1/missions/{id}/cancel`, `POST /v1/missions/{id}/resume` |
| Mémoire | `GET/POST/DELETE /v1/memories`, `GET /v1/memories/export` |
| Voix | `GET /v1/voice/status`, `POST /v1/voice/transcribe`, `POST /v1/voice/synthesize` |

Les routes de gestion locale déjà protégées par loopback et contrôle d’origine doivent conserver leurs gardes actuelles.

## 4. Écarts API à traiter dans l’étape 7

| Domaine | Écart constaté | Travail requis |
|---|---|---|
| Services | Endpoint ajouté dans cette branche | Consultation d’état uniquement ; aucun démarrage/arrêt depuis l’UI |
| Permissions | Endpoints locaux ajoutés dans cette branche | Consultation, approbation/refus, grant/révocation ; jeton propriétaire conservé dans le processus backend |
| Outils personnalisés | Gestion HTTP/UI ajoutée dans cette branche | Manifeste validé et écrit atomiquement ; redémarrage requis avant exécution |

| Capacités | Catalogue descriptif accessible | Inventaire en lecture seule ; aucune fausse promesse d’affectation ou d’exécution dynamique |

| Fournisseurs | Le registre expose les modèles et leur fournisseur | Sélection groupée par fournisseur ; les credentials et l’ajout de nouveaux fournisseurs restent hors UI tant qu’un contrat dédié n’existe pas |

| Missions | Liste, détail et événements existent, UI actuelle sommaire | Construire la vue détaillée en réutilisant les routes existantes |

Aucun endpoint ne doit exposer `owner-approval.token`, les credentials Hermes, les URL privées de fournisseurs ou les fichiers SQLite bruts.

## 5. Inspirations Dodaios retenues

L’étude de Dodaios sert uniquement de référence UX :

- navigation latérale structurée ;
- vues spécialisées chargées indépendamment ;
- historique de conversation accessible ;
- sélection de modèles avec recherche et filtres ;
- vue des missions organisée en panneaux ;
- chronologie d’événements et états visibles ;
- cartes d’approbation liées à une action explicite.

Aucun composant métier, store, dépendance ou contrat API Dodaios n’est importé dans JARVIS Enterprise.

## 6. Validation de l’étape

La clôture exige :

1. Tests unitaires du client API et des états UI.
2. Tests des routes statiques et des types MIME.
3. Tests API des sessions, modèles, missions, agents, organisation, ressources et sécurité.
4. Tests d’autorisation : loopback, same-origin, cross-origin, refus par défaut, approbation ponctuelle, approbation permanente/temporaires selon politique, jeton propriétaire invalide.
5. Tests de non-régression de la conversation et du runtime.
6. Vérification que les erreurs UI n’affichent ni secret ni sortie brute.
7. Build/package Python vérifié avec les ressources frontend incluses.
8. CI du commit final vérifiée.
9. Validation réelle sur le PC cible : lancement, navigateur, sessions après redémarrage, modèle configuré et fonctions locales disponibles.

Un test CI ne sera pas présenté comme une validation réelle du PC cible.

## 7. Hors périmètre

- Étape 8.
- Refonte du cœur décisionnel ou du runtime Hermes.
- Nouveau système de permissions parallèle.
- Création automatique de nouveaux agents.
- Exécution arbitraire de code depuis l’interface.
- Connexion de fournisseurs ou téléchargement de modèles sans action explicite.
- Fonctionnalités vocales temps réel non prises en charge par les contrats actuels.


## 8. État d’implémentation sur `feature/interface-complete`

Les premiers éléments de cette architecture sont maintenant intégrés dans la branche de travail :

- nouvelle application Web modulaire servie depuis les ressources du package Python ;
- conservation de l’ancienne interface sous `/legacy` pendant la migration ;
- navigation et vues conversation, missions, organisation, ressources, sécurité et paramètres ;
- client API centralisé ;
- sessions, sélection modèle/fournisseur, sélection agent et conversation ;
- vue mission avec détails, étapes, événements, annulation et reprise conditionnelle ;
- éditeur visuel de pôles/équipes et gestion des profils d’agents ;
- inventaire des ressources et état des services ;
- édition sécurisée des alias d’outils personnalisés, avec avertissement de redémarrage ;
- consultation des approbations, permissions actives et événements d’audit ;
- dictée navigateur et dictée locale conditionnelle, synthèse locale conditionnelle et lecture navigateur ;
- ressources statiques incluses dans le package Python ;
- premiers tests de ressources statiques, API locale, permissions et manifeste d’outils.

**Non validé à ce stade :** exécution de la suite CI sur le commit final, test navigateur sur le PC cible, tests de non-régression complets et audit de sécurité final. La branche ne doit pas être fusionnée avant ces validations.
