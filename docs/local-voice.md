# Voix locale facultative (Whisper.cpp + Piper)

JARVIS propose une dictée et une lecture vocale entièrement locales **si l'utilisateur installe lui-même les moteurs et modèles**. Aucun binaire ni modèle vocal n'est téléchargé par JARVIS. Les fonctions du navigateur restent disponibles séparément ; la voix locale ne bascule pas silencieusement vers un service externe.

## Prérequis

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
- **Voix : activée** : active ou désactive la lecture des réponses.
- **Voix locale** : sélectionne Piper local pour lire les réponses. Si Piper n'est pas configuré ou échoue, JARVIS affiche une erreur et ne remplace pas la lecture locale par une voix externe.

Le navigateur doit autoriser l'accès au microphone. Les données audio sont envoyées à `/v1/voice/transcribe` sur le serveur JARVIS lié à la boucle locale ; elles ne sont pas envoyées directement à un fournisseur vocal externe par cette fonction.

## API locale

- `GET /v1/voice/status` : indique seulement si les moteurs et modèles sont disponibles, sans exposer les chemins.
- `POST /v1/voice/transcribe` : reçoit `audio/wav`, maximum 12 MiB et 60 secondes, format mono PCM 16 bits à 16 kHz.
- `POST /v1/voice/synthesize` : reçoit un objet JSON avec uniquement `text`, maximum 4 000 caractères ; renvoie `audio/wav`.

Les trois routes sont refusées lorsque l'API n'est pas liée à `127.0.0.1`, `localhost` ou `::1`. Les sous-processus sont lancés sans shell, avec délai maximal et entrées bornées. Les erreurs de moteur n'exposent pas le stderr brut.

## Validation et limites

La CI utilise des moteurs simulés : elle vérifie le format, les limites, les timeouts, les erreurs et les réponses HTTP. Elle ne prouve pas qu'un binaire ou modèle réel est compatible. La validation finale doit être effectuée sur le PC cible avec les chemins et versions réellement installés, en confirmant que la dictée et la lecture fonctionnent sans connexion à un service vocal externe.
