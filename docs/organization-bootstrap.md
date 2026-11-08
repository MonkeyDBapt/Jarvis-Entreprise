# Organisation persistante — démarrage du runtime

## Statut

La branche `feat/persistent-organization-bootstrap-2026-11-07` ajoute un manifeste local d'organisation et son chargement dans le pipeline de requête.

## Manifeste

Chemin par défaut : `.data/organization.json`.

Variable de surcharge : `JARVIS_ORGANIZATION_CONFIG`.

Structure versionnée :

```json
{
  "version": 1,
  "poles": [
    {
      "id": "finance",
      "name": "Finance",
      "description": "Analyse financière",
      "teams": [
        {
          "id": "analysis",
          "name": "Analyse",
          "description": "Budgets et rapports",
          "agent_ids": ["custom/finance-analyst", "jarvis-assistant"]
        }
      ]
    }
  ]
}
```

Le manifeste ne contient que des identifiants et métadonnées. Les définitions d'agents restent dans leur registre propre. Un agent désactivé, absent ou invalide référencé par une équipe provoque un refus explicite au chargement du pipeline.

## Services runtime partagés

L'API crée un `RuntimeServiceContainer` au démarrage du processus. Il construit une seule fois l'environnement d'outils et son contrôleur de sécurité. Chaque requête reçoit toujours un nouvel orchestrateur et un nouveau workflow MAF, mais ils utilisent le même environnement d'outils et le même contrôleur de sécurité thread-safe. Le serveur ferme le conteneur à son arrêt.

Cela évite de reconstruire les adaptateurs à chaque requête sans partager une instance de workflow mutable entre deux requêtes concurrentes. Le contrôleur conserve les règles pendant la vie du processus ; leur persistance après redémarrage et leur interface de gestion restent à implémenter.

## Démarrage et sélection

À chaque requête, le pipeline :
1. prépare l'agent opérationnel JARVIS ;
2. charge les agents personnalisés activés ;
3. charge le manifeste des pôles et équipes ;
4. reconstruit la hiérarchie organisationnelle en mémoire ;
5. résout les identifiants d'agents et affecte les membres aux équipes ;
6. construit l'environnement d'outils existant derrière le contrôleur de sécurité.

Les agents personnalisés sont enregistrés mais ne sont pas activés pour une requête conversationnelle directe. Lorsqu'une demande passe par le mode planifié, les agents personnalisés enregistrés deviennent candidats à la sélection de l'AgentCoordinator. Cette activation de cycle de vie ne leur affecte aucune capacité exécutable et ne leur accorde aucune permission d'outil.

## Interface

L'interface Web locale expose un éditeur JSON de l'organisation via `/v1/organization`. Les lectures et modifications sont réservées à une API liée à loopback. Les modifications sont validées avant écriture atomique.

## Sécurité

- Une appartenance à un pôle ou une équipe n'est pas une permission.
- Les identifiants d'agents doivent résoudre vers un agent activé dans le registre.
- Les manifestes refusent les champs inconnus, doublons, chemins invalides, URL et motifs de secrets.
- Les outils restent soumis aux affectations et au contrôleur de sécurité existants.
- Les permissions ne sont jamais accordées par le manifeste d'organisation.

## Limites restantes

- Les équipes persistantes sont configurées par manifeste ; le système ne crée pas encore automatiquement une équipe éphémère pour chaque mission.
- Le conteneur runtime ne gère encore que l'environnement d'outils et son contrôleur de sécurité ; les autres services n'ont pas encore de cycle de vie unifié.
- Les agents personnalisés restent des définitions model-backed ; ils ne constituent pas encore des workers isolés.
- Les missions persistantes et le broker de capacités sont développés séparément.
- L'interface actuelle est un éditeur de configuration, pas encore un tableau de bord visuel complet de l'organisation.

## Étape suivante

Ajouter la construction d'équipes de mission à partir des étapes du plan et des agents déjà autorisés, puis connecter le Mission Manager et un broker de capacités aux exécutions. Toute équipe générée reste limitée à la mission et ne peut pas modifier les permissions.
