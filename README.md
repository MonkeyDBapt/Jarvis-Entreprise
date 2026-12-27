## Blocs fonctionnels 3 et 8

### Bloc 3 — Interface utilisateur
L'interface navigateur locale est intégrée au pipeline opérationnel. Elle fournit une conversation persistante par session, la création de session, l'affichage des échanges, la gestion contrôlée des erreurs et le lancement jarvis-web. La barre latérale des conversations, leur restauration, l'état du runtime et la lecture vocale facultative sont exposés par l'interface. Le bind par défaut reste local sur 127.0.0.1.

### Bloc 8 — Orchestration / Raisonnement / Planification
Le cycle contrôlé est intégré : analyse de l'objectif, planification, décomposition, résolution de ressources, exécution MAF et vérification de chaque étape. La planification peut être explicitement activée ou désactivée par une requête ; lorsqu'elle est omise, le cœur décisionnel choisit le mode adapté. L'interface navigateur ne force pas la planification à chaque message. Les permissions, l'autonomie et les contrôles restent autoritaires sur les étapes planifiées. Le catalogue générique peut agréger explicitement les registres de modèles, agents, capacités, outils et briques avec des identifiants namespacés, sans copier les configurations sensibles : [synchronisation du catalogue](docs/resource-catalog.md).
## Bloc 13 — Évolution contrôlée

L'évolution contrôlée réutilise les mécanismes de la Phase 11 et ajoute une approbation explicite pour les évolutions nécessitant une revue. Les changements restent soumis aux contrôles de gouvernance, aux validations et au versionnement/rollback explicite. Voir docs/bloc-13-evolution-controlee.md.

# Valko

<img src="src/jarvis/interfaces/frontend/img/valko.svg" alt="" width="72">

Valko est le nouveau nom de JARVIS Enterprise. Le dépôt, le paquet Python, les commandes `jarvis-*` et les variables `JARVIS_*` gardent leur nom.

## Bloc 9 — Autonomie adaptative

L'autonomie adaptative résout le niveau d'autonomie à partir de la permission explicite, de la compétence démontrée, du contexte, du risque et du plafond de gouvernance. Elle ne peut jamais accorder une permission ni contourner une validation humaine. Voir docs/bloc-9-autonomie-adaptative.md.


## Bloc 7 — Mémoire utilisateur / Contexte

La mémoire utilisateur est séparée de la mémoire opérationnelle et structurée par utilisateur, projet et catégorie (`profile`, `preference`, `project`, `conversation`). Les entrées sont explicites, contrôlables et limitées en contexte ; les contenus sensibles nécessitent une autorisation explicite. Voir docs/bloc-7-memoire-utilisateur-contexte.md. Les commandes locales de sauvegarde et restauration SQLite sont documentées dans [memory-backup-restore.md](docs/memory-backup-restore.md). Le panneau Web propose aussi l'export JSON des souvenirs non sensibles et la suppression confirmée d'un projet ou de tout le profil : [gouvernance de la mémoire](docs/memory-governance.md).


## Bloc 6 — Agents / Organisation

L'infrastructure d'agents est maintenant organisée autour d'une résolution d'objectifs : AgentTask décrit les besoins, AgentCoordinator sélectionne un agent actif adapté à partir des capacités requises/préférées et du contexte organisationnel, puis JarvisOrchestrator exécute la demande. Aucun agent spécialisé n'est créé artificiellement. Voir docs/bloc-6-agents-organisation.md. Pour les missions planifiées, AgentTeamGenerator consolide les affectations par étape en une équipe temporaire, déduplique les membres et persiste les responsabilités via le Mission Manager, sans modifier les équipes permanentes ni accorder de permissions. Voir docs/dynamic-agent-teams.md.

## Bloc 5 — Outils / Intégrations

La première couche d'intégrations environnementales est maintenant en place : fichiers sandboxés, informations système en lecture seule, accès GitHub en lecture seule et web GET borné. Les exécutions d'outils passent par une frontière d'intégration protégée par les permissions explicites. Voir docs/bloc-5-outils-integrations.md. Les définitions persistantes d'outils personnalisés peuvent réutiliser ces adaptateurs sans charger de code arbitraire ; voir [docs/custom-tools.md](docs/custom-tools.md). Les profils d'agents personnalisés peuvent être déclarés dans `.data/agents.json` et sélectionnés explicitement via CLI, API ou interface Web ; voir [docs/custom-agents.md](docs/custom-agents.md).

## Bloc 4 — Capacités

Le socle de capacités est maintenant enrichi de trois capacités concrètes à faible risque : response, calculator, time_now et unit_convert. Elles sont enregistrées, affectées à l'agent opérationnel et exécutées derrière le contrôle de sécurité et de permissions. Les capacités à fort impact restent volontairement derrière des garde-fous et intégrations spécialisées. Le `CapabilityBroker` centralise leur découverte, la résolution des besoins de mission et la distribution explicite aux agents, sans accorder de permissions : [docs/capability-broker.md](docs/capability-broker.md).

## Phase 15 — Premier JARVIS opérationnel

| Étape | Domaine | Statut |
|---|---|---|
| 15.1 | Point d'entrée JARVIS | Validée |
| 15.2 | Session utilisateur | Validée |
| 15.3 | Pipeline de traitement | Validée |
| 15.4 | Première capacité réellement exécutée | Validée |
| 15.5 | Mémoire opérationnelle | Validée |
| 15.6 | Premier agent opérationnel | Validée |
| 15.7 | Scénarios utilisateur | Validée |
| 15.8 | Validation / consolidation | Validée / consolidée |

La 15.6 introduit jarvis-assistant comme premier agent opérationnel explicite. Le parcours courant ajoute maintenant la résolution par AgentCoordinator avant l'exécution des capacités.

## Validation and CI

The repository validates package installation and the complete unittest suite through GitHub Actions on Python 3.10, 3.11, 3.12, 3.13 and 3.14.

## Current status

Bloc 13 — Évolution contrôlée : implémenté et validé par la CI multi-version ; les évolutions nécessitant une revue restent soumises à approbation explicite, gouvernance et rollback contrôlé.

Bloc 7 — Mémoire utilisateur / Contexte : implémentation consolidée et couverte par la CI.

Bloc 6 — Agents / Organisation : implémentation consolidée et couverte par la CI.

Phase 15 — Premier JARVIS opérationnel : clôturée / consolidée.

Phase 14 — Tests système : clôturée / consolidée.

## Validation finale — Bloc 14

Le repository est installable et la suite de tests est validée par GitHub Actions sur Python 3.10 à 3.14. Les surfaces de lancement `jarvis`, `jarvis-session` et `jarvis-api` sont également contrôlées par la CI.

Le runtime réel reste conditionné à l’installation de Hermes et à la configuration d’un fournisseur/modèle accessible dans l’environnement d’exécution. Le repository ne fournit pas de clé API ni de fournisseur externe par défaut ; cette dépendance opérationnelle ne doit pas être masquée par les tests unitaires.

## Lancement local sous Windows

Le parcours d'installation et de configuration facultative des modèles est documenté dans [Installation guidée sous Windows](docs/installation-windows.md).

Pour installer Valko, ou mettre à jour Valko et Hermes, en une commande PowerShell :

```powershell
irm https://raw.githubusercontent.com/MonkeyDBapt/Jarvis-Entreprise/main/scripts/install.ps1 | iex
```

Pour le faire à la main, après avoir cloné le dépôt et installé Python 3.10–3.14, ouvre PowerShell à la racine du dépôt :

```powershell
.\scripts\start_jarvis.ps1
```

Le script crée `.venv` et installe le paquet si l'environnement n'existe pas, vérifie l'état du runtime puis lance l'interface sur `http://127.0.0.1:8080`.

Si Hermes n'est pas installé, et si Git, `uv` et Git Bash sont disponibles :

```powershell
.\scripts\start_jarvis.ps1 -InstallHermes
```

Cette option télécharge le runtime Hermes épinglé par `scripts/setup_hermes.sh`. Le script ne configure pas de fournisseur de modèle ni de clé API à la place de l'utilisateur. Pour tester le fournisseur réellement configuré, exécuter ensuite `jarvis-doctor --live` depuis l'environnement Python du projet.

Le serveur reste dans la fenêtre PowerShell ; `Ctrl+C` l'arrête. Le lancement local se lie par défaut à `127.0.0.1`, pas à toutes les interfaces réseau.


Si JARVIS est publié derrière un proxy inverse ou un port redirigé (Codespaces, par exemple), déclarer l'adresse exacte utilisée dans le navigateur : `JARVIS_TRUSTED_ORIGINS=https://jarvis.example.com`. Sans cela, l'API refuse les requêtes dont l'origine n'est pas locale. L'historique des versions est dans [CHANGELOG.md](CHANGELOG.md).

## État actuel et prochaines étapes

Le suivi des fonctions présentes, des limites connues et des actions restantes est centralisé dans [docs/etat-actuel-et-reste-a-faire.md](docs/etat-actuel-et-reste-a-faire.md). Ce document distingue la validation CI des tests réels sur le PC cible.

## Configuration du registre de modèles

Le registre optionnel est chargé depuis **.data/models.json** ou depuis le chemin défini par **JARVIS_MODELS_CONFIG**. Le questionnaire guidé évite d'éditer le JSON à la main :

```powershell
.\.venv\Scripts\python.exe -m jarvis.intelligence.config_cli configure
.\.venv\Scripts\python.exe -m jarvis.intelligence.config_cli list
.\.venv\Scripts\python.exe -m jarvis.doctor
```

Il permet au cœur décisionnel de sélectionner parmi les modèles déclarés et à l'interface Web d'afficher un sélecteur. Pour importer les modèles déjà installés dans un serveur Ollama sans les télécharger, exécuter `python -m jarvis.intelligence.config_cli discover-ollama`. Sans registre, JARVIS conserve le modèle par défaut configuré dans Hermes.

Exemple sans secrets : **config/models.example.json**. Guide et schéma : [docs/model-registry.md](docs/model-registry.md). Les paramètres par modèle sont détaillés dans [docs/provider-aware-model-routing.md](docs/provider-aware-model-routing.md). La voix naturelle, installée par la commande unique, et la dictée locale facultative sont décrites dans [docs/local-voice.md](docs/local-voice.md). Les identifiants doivent correspondre à un fournisseur déjà configuré dans Hermes ; le registre ne configure aucune clé API.


## Prévalidation Python sous Windows

Le script choisit une version Python installée comprise entre 3.10 et 3.14, en privilégiant le lanceur `py` lorsqu'il est disponible. Il refuse de réutiliser un environnement `.venv` incompatible et ne le supprime jamais automatiquement. Le contrôle sans installation peut être exécuté avec `.\scripts\start_jarvis.ps1 -CheckPythonOnly` ; il ne crée ni environnement virtuel ni modèle.

## Registre centralisé des services

Le runtime dispose d'un registre central pour découvrir les services existants, suivre leur disponibilité et contrôler explicitement leur cycle de vie. L'enregistrement ne démarre rien ; les dépendances doivent déjà être disponibles et les services externes comme Hermes restent gérés par leur propre runtime. Voir [docs/service-registry.md](docs/service-registry.md).


## Permissions persistantes et approbations humaines

Le runtime opérationnel partage un contrôleur de sécurité persistant (SQLite), avec refus par défaut, droits exacts par type de sujet et périmètre, droits temporaires ou permanents, révocation, approbations ponctuelles et audit durable.

La gestion propriétaire locale est disponible avec `jarvis-permissions pending`, `jarvis-permissions grants`, `jarvis-permissions audit`, `jarvis-permissions approve`, `jarvis-permissions deny`, `jarvis-permissions grant` et `jarvis-permissions revoke`.

Documentation : [permissions persistantes et approbations](docs/permissions-approvals.md).

Recherche web, e-mails et fichiers, y compris avec un petit modèle local : [docs/autonomie-web-mails-fichiers.md](docs/autonomie-web-mails-fichiers.md).
