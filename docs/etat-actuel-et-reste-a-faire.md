# JARVIS Enterprise — état de référence et reste à faire

> **Actualisation de consolidation — 29 novembre 2026.** La PR #114 reste en brouillon et sert de PR unique de recette avant fusion dans `main`. Elle conserve les protections API/SQLite déjà validées par la CI antérieure et ajoute les fonctions complémentaires de runtime d'outils reprises de l'ancienne PR #96 : enregistrement dynamique contrôlé, inventaire, vérification de permission et exécution normalisée, avec tests dédiés. La CI doit être relancée sur le dernier commit de cette consolidation avant de déclarer ces ajouts validés.
>
> Le Mission Manager de l'ancienne PR #101 est déjà présent dans `main`, dans une version plus récente : stockage SQLite dédié, intégration runtime/orchestrateur et API locale. Sa documentation actualisée est ajoutée dans `docs/mission-manager.md`.
>
> Les contenus documentaires utiles des PR #97 et #99 sont repris dans cette branche : audit comparatif, état historique, documentation du catalogue et des outils. Les anciennes branches #96, #97, #99 et #101 ne doivent pas être fusionnées directement.
>
> **Distinction de validation :** les résultats CI historiques ne valident pas les nouveaux commits ajoutés à la PR #114. La validation Windows locale, le fournisseur/modèle réel, Hermes sur le PC cible et l'interface restent à tester séparément.


> **Actualisation vérifiée le 20 novembre 2026 — commit de référence `dca60c1ac54bcfe7c07f3f508d81d976d85165cb`.**
>
> **Correctifs de l'audit :** PR #114, non fusionnée dans `main`. Le run CI `44726686236` sur le commit `064426a` est terminé avec succès : 793 tests Python, compatibilité Windows et smoke test Hermes.

Cette actualisation complète les sections historiques ci-dessous, initialement mises à jour le 6 novembre 2026.
>
> ## État vérifié au 20 novembre 2026
>
> - L'interface modulaire du Bloc 3 a été fusionnée dans `main` via la PR **#109** (`7c525f5`) ; elle comprend les vues conversation, missions, organisation, ressources, sécurité et paramètres, ainsi que les fonctions vocales facultatives et la gestion locale des outils personnalisés.
> - Les corrections récentes de timeout Hermes (`e8dee86`), d'UTF-8 et de saisie multiligne Windows (`e24cdaf`), puis de présentation des capacités fondée sur les preuves du runtime (`dca60c1`) sont présentes dans `main`.
> - La CI du commit de référence a été vérifiée sur GitHub : run **44667029867**, workflow `Validation`, conclusion `success`. Les jobs Python 3.10 à 3.14, Windows Python 3.12 et le smoke test Hermes sont terminés avec succès. Les logs consultés pour Python 3.12 et Windows indiquent chacun 790 tests réussis ; Windows signale un test POSIX de permissions de fichiers ignoré, ce qui est attendu sur cet OS.
> - Les outils intégrés sont enregistrés comme capacités dans l'orchestrateur via le pipeline. Leur présence ne les affecte pas automatiquement à un agent et n'accorde aucune permission. Une exécution exige un chemin de planification/capacité approprié, une affectation explicite et une autorisation valide.
> - Les PR ouvertes **#96** et **#101** ne doivent pas être fusionnées sans réconciliation : leurs branches sont fortement en retard et divergentes par rapport à `main`. La PR #96 cible en outre une ancienne branche de base qui n'est pas `main`. Leur contenu ne constitue pas l'état actuel du produit.
> - La CI ne valide toujours pas le fonctionnement du fournisseur/modèle réel, du navigateur, du microphone, de Piper/Whisper ou des performances sur le PC cible. Ces contrôles restent à exécuter localement.
>
> **Travail d'audit en cours :** une branche isolée `audit/preflight-hardening-2026-11-20` ajoute une limite globale de 1 Mio aux requêtes JSON de l'API avec un test de refus HTTP 413 avant lecture du corps, et protège les bases SQLite de mémoire, permissions et audit ainsi que leurs éventuels fichiers WAL/SHM avec des permissions POSIX 0600, et réapplique cette protection au jeton propriétaire existant. Ces protections échouent explicitement si leur application échoue. Ces correctifs n'est pas encore intégré à `main` ; il doit passer la CI avant toute fusion.
>

**Mise à jour : 6 novembre 2026**  
**Référence technique :** branche `main` du dépôt `MonkeyDBapt/Jarvis-Entreprise`, complétée par la branche de consolidation [PR #98](https://github.com/MonkeyDBapt/Jarvis-Entreprise/pull/98) et ses validations CI.

Ce document distingue les fonctions présentes dans le dépôt des fonctions réellement validées sur le PC cible. Une CI verte ne prouve pas qu'un fournisseur, un modèle local, un microphone ou un navigateur particulier fonctionne sur la machine de l'utilisateur.

## 1. Socle présent dans le dépôt

- Runtime Python, pont Hermes, points d'entrée CLI/API/Web et diagnostic `jarvis-doctor`.
- Le diagnostic distingue désormais l'état local du runtime d'une validation réelle du fournisseur ; les erreurs Hermes de chat n'exposent plus stdout/stderr bruts, et les appels de chat ont un délai maximal configurable (300 secondes par défaut via `JARVIS_HERMES_TIMEOUT_SECONDS`).
- Interface Web avec sessions et historique persistants, création/restauration de session et affichage des erreurs.
- Cœur décisionnel, planification contrôlée, résolution d'agents et exécution MAF.
- Mémoire opérationnelle et mémoire de contexte utilisateur séparées, avec portée et contrôles explicites.
- Contrôles de permissions, autonomie bornée, journalisation, vérification et fallback borné.
- Préférences d'interaction : langue (français/anglais), ton et niveau de détail. Les valeurs sont autorisées par liste, conservées dans le navigateur et ne peuvent pas modifier les permissions.
- Mémoire explicite : l'interface permet de consulter, enregistrer et oublier des souvenirs non sensibles dans la portée utilisateur/projet courante. La rétention par catégorie est configurable et désactivée par défaut ; l'expiration exclut le souvenir du contexte, puis une purge physique exige une commande explicite avec confirmation. Les identifiants sont locaux au navigateur ; l'API de gestion mémoire est désactivée si le serveur n'est pas lié à une adresse loopback. Aucun souvenir n'est enregistré automatiquement depuis les conversations.
- Lecture vocale facultative par la synthèse du navigateur.
- Dictée vocale facultative par l'API de reconnaissance du navigateur ; le texte reconnu reste modifiable avant envoi.
- Dictée locale facultative via Whisper.cpp et lecture locale via Piper, uniquement avec les moteurs/modèles préinstallés et configurés ; aucun téléchargement automatique.
- Voix locale optionnelle via Whisper.cpp/Piper, si les exécutables et modèles sont déjà installés et configurés par l'utilisateur. Aucun téléchargement automatique ; tests CI simulés uniquement.
- Registre de modèles local optionnel, sélecteur Web et routage automatique par capacités. Les modèles peuvent déclarer des overrides Hermes (`hermes_provider`, `base_url`, `api_mode`) sans exposer de secrets.
- Découverte explicite via `discover-ollama`, `discover-openai-compatible` et `discover-hermes-provider`. Les catalogues distants sont consultés uniquement sur demande ; chaque modèle est confirmé avant import et aucun modèle n'est téléchargé.
- Exemple de configuration de modèles sans secret et vérification du registre par `jarvis-doctor`.

## 2. Conditions et limites connues

| Domaine | État réel | Conséquence |
|---|---|---|
| Fournisseur / modèle | Hermes peut être installé sans qu'un fournisseur ou un modèle utilisable soit configuré. Le diagnostic local l'indique sans prétendre que le fournisseur répond. | Une réponse réelle doit être testée avec `jarvis-doctor --live`, puis avec chaque modèle réellement utilisé. |
| Sélection automatique | Elle fonctionne uniquement si le registre local contient des modèles correctement déclarés. | Sans registre, JARVIS conserve le modèle par défaut d'Hermes. |
| Découverte des modèles | `discover-ollama` importe les modèles locaux ; `discover-openai-compatible` interroge un endpoint `/models` choisi ; `discover-hermes-provider` importe les catalogues accessibles par la version Hermes installée. Les modèles sont confirmés individuellement et aucun secret n'est persisté. | Pas de synchronisation automatique au démarrage ; les fournisseurs sans catalogue accessible dans Hermes ou sans API compatible restent manuels ; les capacités avancées doivent être confirmées. |
| Dictée vocale | La dictée du navigateur reste facultative. Une voie locale via Whisper.cpp est également intégrée et n'est activée que si le moteur et le modèle sont configurés. | Le navigateur peut envoyer l'audio à un service externe si la dictée navigateur est choisie ; la voie locale utilise l'API loopback et un modèle local installé par l'utilisateur. |
| Lecture vocale | La synthèse navigateur reste disponible ; une voie Piper locale peut être sélectionnée explicitement si le moteur et la voix sont configurés. | Les tests CI simulent les moteurs ; la compatibilité de la voix installée doit être validée sur le PC cible. La voie locale ne retombe pas silencieusement sur un service externe. |
| Fichiers / images / audio | La dictée locale en direct et la lecture vocale locale sont intégrées en option. L'import de fichiers audio existants, l'analyse d'images et la conversation audio bidirectionnelle ne sont pas intégrés comme fonctions complètes. | Les entrées multimodales générales restent à concevoir/intégrer et tester. |
| Mémoire utilisateur | L'interface permet la gestion explicite du profil ; la rétention par catégorie est opt-in ; l'inspection et la purge des entrées expirées sont séparées, avec confirmation obligatoire pour la suppression. Le CLI de sauvegarde/restauration SQLite vérifie l'intégrité et conserve une sauvegarde avant restauration. | La CI couvre les politiques et commandes sur des bases temporaires. Le test de rétention sur la base réelle reste à faire. L'export JSON exclut les entrées sensibles ; la sauvegarde SQLite inclut toute la base, y compris les données sensibles éventuelles. La restauration exige l'arrêt de JARVIS. |
| Inventaire unifié | `synchronize_resource_catalog` synchronise les registres spécialisés sans exposer de configuration sensible ; `GET /v1/resources` expose un snapshot trié en lecture seule, reconstruit à chaque requête. | L'API inclut le registre de modèles, les ressources intégrées, les agents personnalisés activés, les outils personnalisés déclarés et les métadonnées personnalisées déclarées dans `.data/resources.json` (branche de finalisation #98). Un manifeste séparé `.data/tools.json` permet à la fabrique `build_tool_environment` de charger des outils personnalisés persistants qui aliasent uniquement des adaptateurs intégrés approuvés, avec permissions propres et sans code arbitraire. Sur la branche de finalisation #98, le pipeline conversationnel construit cet environnement, le raccorde à l'orchestrateur avec le même contrôleur de sécurité et enregistre les outils comme capacités ; aucune affectation d'agent ni permission n'est accordée automatiquement. Le catalogue API reste un inventaire descriptif et ne déclenche aucune exécution. Les profils d'agents personnalisés sont persistants, sélectionnables via CLI/API/Web et gérables depuis l'interface. Les outils personnalisés sont des alias sûrs vers les adaptateurs approuvés. Sur la branche de finalisation #98, ils sont enregistrés comme capacités par le pipeline, sans affectation ni permission automatique ; leur gestion complète via l'interface reste à terminer. |
| Équipes d'agents | Les étapes indépendantes d'un plan peuvent être exécutées en parallèle sur demande explicite, avec une limite de 2 à 4 exécutions, dépendances et vérification par étape. | Désactivé par défaut ; la CI de la PR #71 est passée sur Python 3.10–3.14, Windows et le smoke test Hermes. Les effets externes parallèles restent à valider sur le PC cible. |
| Installation | Le script PowerShell sélectionne un Python 3.10–3.14 disponible et refuse un `.venv` incompatible sans le supprimer ; la CI Windows vérifie aussi la syntaxe du script. | Le parcours complet n'a pas été exécuté sur le PC Windows cible ; la configuration d'un fournisseur reste dépendante de la machine. |

## 3. Configuration du registre de modèles

Le moyen recommandé évite d'éditer le JSON à la main. Depuis PowerShell, à la racine du dépôt :

```powershell
.\.venv\Scripts\python.exe -m jarvis.intelligence.config_cli configure
.\.venv\Scripts\python.exe -m jarvis.intelligence.config_cli list
.\.venv\Scripts\python.exe -m jarvis.doctor
```

Le questionnaire demande l'identifiant exact d'un modèle appelable par Hermes, son type, ses capacités et, si nécessaire, des overrides de fournisseur/endpoint/transport. Il n'enregistre aucun secret. Si Ollama est déjà démarré et contient des modèles installés, `python -m jarvis.intelligence.config_cli discover-ollama` les importe sans téléchargement et n'attribue que `text_generation`. Pour un catalogue compatible OpenAI, `discover-openai-compatible --url <base-url> --provider <label>` interroge l'endpoint choisi ; chaque modèle doit être confirmé et une clé éventuelle est lue depuis une variable d'environnement, jamais écrite dans le registre. Pour un catalogue natif Hermes, utilise `discover-hermes-provider --provider <identifiant-Hermes>` ; une requête réseau peut être nécessaire selon le cache. Déclare uniquement les capacités réellement prises en charge : reasoning, tool_use, etc. Ne les invente pas pour forcer une sélection.

Le registre est enregistré dans **.data/models.json**, ou à l'emplacement défini par **JARVIS_MODELS_CONFIG**. Vérifie ensuite le fournisseur réel avec :

```powershell
.\.venv\Scripts\python.exe -m jarvis.doctor --live
```

Ce test envoie une vraie requête au modèle par défaut configuré dans Hermes ; il peut nécessiter un fournisseur actif et consommer des ressources ou du quota. Il ne remplace pas un test de chaque modèle listé.

Ouvre ensuite http://127.0.0.1:8080. Le réglage « Automatique (JARVIS) » utilise le routage lorsque le registre est chargé ; un modèle déclaré peut aussi être choisi explicitement.

Guide détaillé : [Configuration locale du registre de modèles](model-registry.md).

## 4. Interventions humaines encore nécessaires

Ces actions ne peuvent pas être validées à distance depuis le dépôt GitHub :

1. **PC cible :** démarrer JARVIS avec `scripts/start_jarvis.ps1` et confirmer que l'interface s'ouvre et que les sessions persistent.
2. **Fournisseur réel :** exécuter `jarvis-doctor --live` depuis l'environnement du projet ; corriger la configuration Hermes si le test échoue.
3. **Modèle local :** confirmer les caractéristiques exactes du PC (RAM, CPU/GPU disponible, espace disque) avant de choisir un modèle local. Ne pas installer de modèle volumineux à l'aveugle.
4. **Navigateur et mémoire :** vérifier les réglages, la persistance, la lecture vocale, la dictée et le panneau mémoire. Tester l'enregistrement explicite, la consultation, l'oubli et l'isolation utilisateur/projet après redémarrage. N'activer la dictée que si les conditions de confidentialité du navigateur conviennent.
5. **Mémoire :** tester export JSON, suppression d'un projet et suppression complète du profil sur la base locale ; confirmer qu'aucun autre utilisateur, projet ou historique de session n'est supprimé. Tester ensuite une sauvegarde et une restauration sur une copie, JARVIS arrêté.
6. **Coûts et confidentialité :** confirmer que le fournisseur sélectionné est local ou distant selon le choix de l'utilisateur et qu'aucune clé n'est ajoutée au dépôt.

## 5. Priorités techniques restantes

| Priorité | Travail | Critère de clôture |
|---|---|---|
| P0 | Validation réelle sur le PC cible | Installation, redémarrage, modèle réel, sessions et interface validés ; compte rendu conservé. |
| P1 | Découverte des modèles | La découverte explicite Ollama, des endpoints compatibles OpenAI et des catalogues de fournisseurs Hermes est implémentée et couverte par la CI ; restent les fournisseurs sans catalogue Hermes/API compatible. Aucune découverte automatique au démarrage ni aucun téléchargement. |
| P1 | Gouvernance de la mémoire | Export JSON, suppression complète, sauvegarde/restauration, rétention configurable opt-in et purge expirée avec confirmation sont implémentés ; reste la validation sur la base réelle du PC cible. |
| P1 | Voix entièrement locale | Les endpoints locaux Whisper.cpp/Piper, les contrôles d'interface et les tests simulés sont intégrés. Reste à valider les vrais exécutables/modèles sur le PC cible et à confirmer le comportement hors ligne. |
| P2 | Catalogue générique des ressources | Synchronisation namespacée et sans secrets ainsi qu'un endpoint de découverte en lecture seule sont implémentés. Un registre persistant de métadonnées `custom/*` est disponible pour la découverte. Un manifeste d'outils persistant peut activer des alias vers des adaptateurs intégrés approuvés, avec permissions par outil et refus par défaut. Un manifeste d'agents personnalisés permet désormais de déclarer des profils bornés, sélectionnés explicitement et exécutés par Hermes ; la création/édition/désactivation/suppression depuis l'interface est maintenant intégrée derrière une API loopback avec validation stricte et écriture atomique. Restent l'association gouvernée de capacités/outils et les nouveaux adaptateurs sûrs. |
| P2 | Entrées multimodales | Import sécurisé de fichiers, images et audio avec limites, validation, permissions et tests. |
| P2 | Équipes d'agents | Répartition de tâches, dépendances, parallélisme contrôlé, consolidation des résultats, limites de ressources et gestion des échecs testés. |
| P2 | Parcours d'installation guidé | Le lanceur Windows expose désormais des options explicites pour configurer un modèle, découvrir les modèles Ollama déjà installés et lancer une validation fournisseur réelle. La PR #72 a passé la CI complète avant fusion ; la validation du commit post-fusion sur `main` doit être suivie séparément. Le test sur le PC cible reste requis. |
| P3 | Distribution générique | Installation propre sur une machine neuve, configuration minimale, mise à jour et retour arrière documentés et testés. |

## 6. Règles de maintien

- Ne pas refaire les audits déjà clos sans anomalie concrète.
- Ne pas confondre « présent dans le code », « CI réussie » et « testé sur le PC cible ».
- Ne jamais stocker des credentials dans Git.
- Garder le modèle local et les services externes optionnels ; aucune dépendance distante ne doit être présentée comme locale.
- Toute nouvelle fonction doit avoir des tests, une documentation à jour et un statut de validation explicite.

## 7. Phases proposées après la Phase 15

Ces phases complètent le socle existant ; elles ne remplacent pas les phases déjà consolidées. Leur clôture doit distinguer l'implémentation, la CI et la validation sur la machine cible.

| Phase proposée | Objectif | Critère de clôture |
|---|---|---|
| 16 — Stabilisation du runtime et du premier démarrage | Consolider les diagnostics, les erreurs sûres, les délais bornés et le parcours de démarrage Windows. | CI verte, erreurs compréhensibles sans secrets, démarrage et fournisseur réel vérifiés sur le PC cible. |
| 17 — Exécution générique des ressources | Relier les outils et capacités au pipeline conversationnel et au planificateur, sans contourner les permissions ni rendre les métadonnées exécutables par défaut. | Un outil n'est exécutable que s'il est déclaré, disponible, autorisé et compatible avec la tâche ; tests de refus, d'échec et de désactivation. |
| 18 — Entrées multimodales | Ajouter progressivement l'import sécurisé de fichiers, l'analyse d'images et le traitement de fichiers audio, avec sélection selon les capacités des modèles. | Limites de taille/type, permissions, stockage temporaire, confidentialité fournisseur et tests d'erreur couverts ; aucun envoi externe silencieux. |
| 19 — Résilience et évaluation réelle | Évaluer les modèles, délais, pannes, fallback, annulation et qualité des réponses sur des scénarios reproductibles. | Scénarios automatisés et tests réels documentés ; aucun résultat de modèle simulé présenté comme une validation réelle. |
| 20 — Distribution, mise à jour et retour arrière | Préparer une installation propre, des mises à jour contrôlées, une sauvegarde et une procédure de rollback. | Installation sur environnement propre, mise à jour et restauration testées et documentées. |
| 21 — Recette finale sur le PC cible | Vérifier le chat, les sessions, la mémoire, le modèle, la voix, les performances et le fonctionnement local/hors ligne selon les choix retenus. | Rapport d'acceptation conservé ; chaque limite restante est explicitement classée comme bloquante ou facultative. |

