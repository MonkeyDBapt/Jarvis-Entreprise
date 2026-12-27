# Web, e-mails et fichiers

Un petit modèle local ne sait pas choisir et utiliser des outils de façon fiable. Valko reconnaît donc la demande avec des règles (`src/jarvis/skills/intents.py`), réunit lui-même les informations, puis demande au modèle une seule chose : rédiger la réponse. Trier et retrouver des fichiers ne passe par aucun modèle.

## Ce que Valko comprend

| Demande | Exemple |
| --- | --- |
| Recherche web | « cherche sur internet le prix d'un vélo électrique » |
| Actualité | « quelles sont les actualités du jour ? » |
| Page web | « résume https://… » |
| E-mails | « résume mes mails », « cherche le mail de Marie », « trie mes mails » |
| Fichiers | « trouve le fichier facture EDF », « résume le document bail », « mes plus gros fichiers », « trie mes téléchargements » |
| Point du matin | « fais mon point du matin » |
| Rangement | « applique le rangement », « annule le rangement » |

Une demande longue, sur plusieurs lignes, ou adressée à un agent personnalisé part au modèle comme avant.

## Garde-fous

- Rien n'est supprimé, rien n'est envoyé, aucun fichier n'est remplacé.
- Valko ne voit que les dossiers ouverts dans Réglages. Le disque entier, le dossier personnel, les dossiers système et les dossiers cachés sont refusés.
- Un rangement est d'abord proposé. Il ne déplace que les fichiers isolés à la racine du dossier, jamais un sous-dossier, et ignore un fichier modifié depuis la proposition. Il s'annule.
- Les messages de personnes, les codes et les alertes de sécurité restent dans la boîte de réception.
- « Ranger seul » est une permission `execute` de l'assistant sur `valko:files` ou `valko:mail`, visible et révocable dans l'écran Sécurité. « Tout arrêter » la retire.
- Le modèle qui rédige à partir d'une page, d'un mail ou d'un document n'a aucun outil : une consigne cachée dans un texte ne peut rien déclencher.
- Les adresses privées et locales ne sont jamais lues par la recherche web.
- Chaque action figure dans le journal d'audit (`skills.*`), sans le contenu lu.

## E-mails

Connexion IMAP chiffrée. Le secret est enregistré dans `mail-account.json` du dossier de données, chiffré par Windows pour la session de l'utilisateur ; sous Linux et macOS, le fichier est seulement réservé à l'utilisateur.

- Gmail, Yahoo et iCloud demandent un mot de passe d'application, à créer sur leur site.
- Outlook, Hotmail, Live et MSN : Microsoft refuse les mots de passe. Valko affiche un code à taper sur la page de Microsoft (`src/jarvis/skills/microsoft.py`). Il faut l'identifiant public d'une application déclarée chez Microsoft, dans `CLIENT_ID` ou dans la variable `JARVIS_MICROSOFT_CLIENT_ID`. L'accès se retire sur https://account.live.com/consent/Manage.

## Limites

- Une seule boîte mail à la fois.
- Un document scanné, sans texte, n'est pas lisible.
- Un long document est lu par extraits avec un petit modèle, et la réponse le dit.
- La recherche interroge des moteurs gratuits (bibliothèque `ddgs`), qui peuvent refuser des demandes trop rapprochées.

## API locale

`GET /v1/skills`, `POST /v1/skills/folders` (`folders`), `POST /v1/skills/mail` (`address`, `password`, `host`), `DELETE /v1/skills/mail`, `POST /v1/skills/mail/microsoft` (`address`), `POST /v1/skills/mail/microsoft/finish`, `POST /v1/skills/plans/{id}/apply`, `/dismiss`, `/undo`. Accessible seulement depuis le PC lui-même.
