# Bloc 3 — Interface utilisateur

## Objectif

Fournir une interface utilisateur réellement exploitable par l'utilisateur tout en conservant les contrats et frontières construits dans les phases précédentes.

## État de départ

La Phase 12 avait déjà introduit une interface navigateur minimale, mais l'API utilisée par cette interface appelait directement JarvisOrchestrator. Après la Phase 15, le parcours opérationnel de référence est devenu :

```text
Interface
  ↓
Session
  ↓
ProcessingPipeline
  ↓
OperationalMemory
  ↓
JarvisOrchestrator
  ↓
Operational Agent
  ↓
Capability
  ↓
Execution
  ↓
Memory
  ↓
InterfaceOutput
```

Le Bloc 3 corrige donc cette divergence : l'interface navigateur doit utiliser le même pipeline opérationnel que le parcours validé de la Phase 15.

## Architecture retenue

```text
Navigateur
    ↓
Browser UI
    ↓
HTTP API adapter
    ↓
InterfaceInput / InterfaceOutput
    ↓
ProcessingPipeline
    ↓
OperationalMemory
    ↓
JarvisOrchestrator
    ↓
jarvis-assistant
    ↓
CapabilityRegistry / Executor
    ↓
Runtime / intelligence
    ↓
InterfaceOutput
    ↓
Navigateur
```

La présentation reste indépendante de MAF, Hermes et des composants internes.

## Fonctionnalités utilisateur

- conversation navigateur ;
- session persistante via localStorage ;
- création d'une nouvelle session ;
- affichage distinct des messages utilisateur et JARVIS ;
- état de traitement ;
- erreurs contrôlées ;
- envoi avec Entrée ;
- nouvelle ligne avec Maj+Entrée ;
- interface responsive ;
- aucun framework ou CDN frontend externe.

## Lancement

Après installation du package :

```bash
jarvis-web
```

Par défaut, le serveur écoute uniquement sur :

```text
http://127.0.0.1:8080
```

Des paramètres --host et --port permettent de modifier le bind.

Le bind par défaut reste local afin de ne pas transformer accidentellement l'interface en service réseau exposé.

## Validation

Le Bloc 3 doit vérifier au minimum :

- rendu HTML ;
- endpoint /health ;
- contrat POST /v1/requests ;
- propagation de session et requête ;
- utilisation effective de ProcessingPipeline ;
- conservation de la mémoire dans une même session ;
- isolation des sessions ;
- erreurs d'entrée contrôlées ;
- absence de dépendance frontend externe ;
- compatibilité avec Python 3.10 à 3.14 via la CI existante.

## Limites

L'interface actuelle est une interface locale de première génération. L'authentification distante, TLS, rate limiting, streaming temps réel, gestion riche de l'historique, voix et clients mobile/desktop restent des extensions ultérieures et ne sont pas introduites dans ce bloc sans nécessité.
