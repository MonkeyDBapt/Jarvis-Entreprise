# Axe 14 — Mise en production opérationnelle

## Objectif
Passer du repository validé au démarrage et à l'utilisation quotidienne de JARVIS dans un environnement réel, sans considérer la CI comme une preuve d'exécution réelle.

## État intégré

### Démarrage et interfaces
- `jarvis` : requête CLI ponctuelle.
- `jarvis-session` : session interactive.
- `jarvis-api` : serveur HTTP local.
- `jarvis-web` : interface navigateur locale.
- `jarvis-doctor` : diagnostic de préparation opérationnelle.
- `JARVIS_HOST` / `JARVIS_PORT` : configuration du bind réseau.
- `JARVIS_DATA_DIR` : emplacement persistant des données JARVIS.
- `JARVIS_HERMES_DIR` : emplacement du runtime Hermes.
- `JARVIS_UV` : exécutable `uv` utilisé pour Hermes.

### Persistance
La mémoire SQLite utilise désormais `JARVIS_DATA_DIR`. Les interfaces ferment les ressources de pipeline qu'elles possèdent, sans fermer les stores injectés par l'appelant.

### Runtime
`HermesAdapter` est indépendant de l'emplacement du checkout : le pont Hermes est désormais empaqueté dans `jarvis.runtime`, tandis que le runtime Hermes reste isolé dans `.runtime/hermes-agent` ou dans `JARVIS_HERMES_DIR`.

### Santé
- `/health` = liveness du serveur HTTP.
- `/ready` = présence locale du runtime Hermes et du pont empaqueté.
- `jarvis-doctor` = diagnostic package + persistance + runtime.
- `jarvis-doctor --live` = sonde réelle du fournisseur/modèle.

La sonde réelle n'est pas exécutée automatiquement au démarrage afin d'éviter un appel LLM implicite.

### Résilience
Les couches d'anomalie, contrôle, retry borné, dégradation et supervision restent en place. Le scheduler d'automatisation persiste ses jobs SQLite et conserve ses contrôles d'exécution.

## Validation effectuée
La CI GitHub Actions valide actuellement l'installation du package, les surfaces de lancement et la suite complète de tests sur Python 3.10 à 3.14.

## Limite bloquante pour la mise en production réelle
Le repository ne peut pas fournir à lui seul :
1. une installation Hermes réellement exécutée dans l'environnement cible ;
2. une configuration Hermes réelle ;
3. un fournisseur/modèle réellement accessible ;
4. les éventuels identifiants OAuth/API du fournisseur.

Ces éléments sont externes au repository et doivent être configurés dans l'environnement d'exécution. Hermes utilise sa configuration locale sous `~/.hermes/`, notamment `config.yaml`, et exige un fournisseur/modèle configuré pour une exécution réelle.

## Procédure de mise en service
Depuis la racine du repository :
1. `python -m pip install -e .`
2. `bash scripts/setup_hermes.sh`
3. configurer Hermes avec `hermes model` ou la procédure d'authentification adaptée au fournisseur ;
4. `jarvis-doctor`
5. `jarvis-doctor --live`
6. `jarvis-web`
7. vérifier `/health` puis `/ready`.

## Conclusion
Axe 14 : **intégration logicielle réalisée et CI validée**.

Le seul verrou restant pour déclarer une production réelle est la dépendance d'environnement : **Hermes doit être installé dans l'environnement cible et un fournisseur/modèle doit être configuré et accessible**. Tant que cette étape externe n'est pas exécutée, le système est prêt à être déployé mais la disponibilité LLM réelle n'est pas démontrée.