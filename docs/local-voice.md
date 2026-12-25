# Voix locale

## Voix naturelle (installée par défaut)

La commande d'installation ajoute une voix française naturelle qui tourne sur le processeur du PC, sans carte graphique, sans abonnement et sans envoyer de texte sur Internet. Pour l'installer ou la réparer à la main, depuis le dossier de JARVIS :

```powershell
.\.venv\Scripts\python.exe -m jarvis.voice.install
```

- **Moteur** : [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) 2.0.4, licence Apache 2.0, installé dans `.venv`.
- **Voix** : [Supertonic 3](https://github.com/supertone-inc/supertonic) de Supertone. Le code est sous licence MIT et le modèle sous licence OpenRAIL-M : usage gratuit, avec des usages interdits listés dans la licence du modèle. L'archive (129 Mo) vient de la publication `tts-models` de sherpa-onnx, son empreinte SHA-256 est vérifiée, et elle est rangée dans `.data/voices/supertonic-3` (139 Mo).
- **Mémoire** : environ 370 Mo pendant la lecture, rendus après deux minutes de silence.
- **Choix** : dix voix dans Paramètres, Voix. Le réglage est gardé dans le navigateur.

Si l'installation échoue, JARVIS garde la voix du navigateur. Si la voix installée échoue pendant une lecture, JARVIS affiche l'erreur et ne passe pas à une autre voix : certaines voix de navigateur envoient le texte à un service en ligne.

Pour la retirer, supprime le dossier `.data/voices`.

## Dictée Whisper.cpp et voix Piper (facultatives)

La dictée locale demande un moteur et un modèle installés par l'utilisateur ; JARVIS ne les télécharge pas. Une voix Piper configurée de la même façon passe avant la voix naturelle.

### Prérequis

- Un exécutable Whisper.cpp compatible avec `whisper-cli` et un modèle GGML local.
- L'exécutable CLI Piper et un modèle vocal ONNX local, avec son fichier de configuration de voix si requis par la distribution installée.
- Un navigateur qui autorise le microphone et Web Audio sur `http://127.0.0.1`.

Les options CLI évoluent entre versions : utilise une distribution de Whisper.cpp et Piper compatible avec les options utilisées ci-dessous. JARVIS ne télécharge ni ne met à jour ces composants.

## Configuration Windows

Dans le même PowerShell que celui utilisé pour démarrer JARVIS, configure les chemins locaux :

```powershell
$env:JARVIS_WHISPER_CPP = "C:\tools\whisper.cpp\whisper-cli.exe"
$env:JARVIS_WHISPER_MODEL = "D:\models\ggml-base.bin"
$env:JARVIS_PIPER_EXECUTABLE = "C:\tools\piper\piper.exe"
$env:JARVIS_PIPER_MODEL = "D:\models\fr_FR-voice.onnx"
$env:JARVIS_WHISPER_TIMEOUT_SECONDS = "60"
$env:JARVIS_PIPER_TIMEOUT_SECONDS = "30"
.\scripts\start_jarvis.ps1
```

Adapte les chemins à tes fichiers réellement installés. Ces exemples ne correspondent pas à des téléchargements inclus dans le dépôt. Les durées autorisées sont de 1 à 300 secondes pour Whisper.cpp et de 1 à 120 secondes pour Piper.

## Utilisation dans l'interface

- **Dictée locale** : appuie une fois pour démarrer l'enregistrement, puis de nouveau pour arrêter. L'enregistrement s'arrête automatiquement après 60 secondes. Le navigateur convertit l'audio en WAV mono PCM 16 bits à 16 kHz et l'envoie à l'API locale ; le texte transcrit est ajouté au champ de message, sans envoi automatique.
- **Lire les réponses à voix haute** : active ou désactive la lecture des réponses, avec la voix installée sur le PC ou, à défaut, celle du navigateur.
- **Voix de JARVIS** et **Écouter cette voix** : choisissent et essaient une des dix voix naturelles.

Le navigateur doit autoriser l'accès au microphone. Les données audio sont envoyées à `/v1/voice/transcribe` sur le serveur JARVIS lié à la boucle locale ; elles ne sont pas envoyées directement à un fournisseur vocal externe par cette fonction.

## API locale

- `GET /v1/voice/status` : indique seulement si les moteurs et modèles sont disponibles, sans exposer les chemins.
- `POST /v1/voice/transcribe` : reçoit `audio/wav`, maximum 12 MiB et 60 secondes, format mono PCM 16 bits à 16 kHz.
- `POST /v1/voice/synthesize` : reçoit un objet JSON avec `text`, maximum 4 000 caractères, et si besoin `voice` (`homme-1` à `femme-5`) et `language` (`fr` ou `en`) ; renvoie `audio/wav`.

Les trois routes sont refusées lorsque l'API n'est pas liée à `127.0.0.1`, `localhost` ou `::1`. Les sous-processus sont lancés sans shell, avec délai maximal et entrées bornées. Les erreurs de moteur n'exposent pas le stderr brut.

## Validation et limites

La CI installe et fait parler la vraie voix naturelle sous Windows. Pour Whisper.cpp et Piper, elle utilise des moteurs simulés : elle vérifie le format, les limites, les timeouts, les erreurs et les réponses HTTP. Elle ne prouve pas qu'un binaire ou modèle réel est compatible. La validation finale doit être effectuée sur le PC cible avec les chemins et versions réellement installés, en confirmant que la dictée et la lecture fonctionnent sans connexion à un service vocal externe.
