# Générateur dynamique d'équipes d'agents

## Objectif

Composer, pour chaque mission planifiée, une équipe temporaire à partir des agents déjà enregistrés, actifs et compatibles avec les étapes du plan.

Le générateur ne crée aucun agent et ne modifie pas l'organisation permanente. Il formalise les affectations que le ResourceResolver a déjà déterminées.

## Répartition des responsabilités

```text
Demande
  │
  ▼
DecisionEngine
  │
  ▼
RuntimePlanner
  │
  ▼
ExecutionPlan (étapes, rôles, compétences, dépendances)
  │
  ▼
ResourceResolver ── AgentCoordinator
  │                  └── AgentRegistry / AgentLifecycle / organisation
  ▼
AgentTeamGenerator
  │
  ├── dédoublonne les membres
  ├── consolide rôles et responsabilités par agent
  ├── valide les compétences et la disponibilité
  ├── refuse les rôles explicitement attribués à plusieurs agents
  └── prépare les vagues sans exécuter deux étapes du même agent en parallèle
  │
  ▼
MissionManager (persistance du plan et des affectations)
  │
  ▼
JarvisOrchestrator ── MAF ── AgentRuntime / Hermes
```

Le générateur n'est pas un orchestrateur. Il ne planifie pas les étapes, ne lance pas de runtime, ne distribue pas de messages et n'exécute aucune capacité. Le JarvisOrchestrator conserve la responsabilité du déroulement et MAF reste le moteur d'exécution.

## Composition

Chaque étape conserve :
- son identifiant et son objectif ;
- ses compétences obligatoires et préférées ;
- son rôle éventuel ;
- ses dépendances ;
- l'agent résolu par le ResourceResolver ;
- la capacité éventuelle à exécuter.

Les membres de l'équipe sont dédupliqués par identifiant d'agent. Un même agent peut prendre en charge plusieurs étapes séquentielles ; ses rôles, étapes et responsabilités sont regroupés dans un seul membre.

Une responsabilité de rôle explicitement demandée (PlanStep.role) doit avoir un seul propriétaire dans une mission. Si deux agents distincts reçoivent le même rôle explicite, la composition est refusée avec AgentTeamConflictError. Les rôles descriptifs par défaut des agents ne sont pas considérés comme des affectations exclusives.

## Disponibilité et compétences

Un membre doit :
- exister dans AgentRegistry ;
- être actif dans AgentLifecycleManager ;
- déclarer toutes les compétences obligatoires de ses étapes ;
- déclarer la capacité exécutée lorsqu'une étape cible explicitement une capacité.

Si un agent est absent, inactif ou insuffisamment compétent, la composition échoue avant le démarrage de la mission. Aucun agent de remplacement n'est inventé et aucune capacité n'est ajoutée automatiquement.

Le contrôle du générateur porte sur les compétences déclarées par les agents. Une capacité exécutable (capability_id) reste distincte : son affectation et son autorisation ne sont pas décidées par le générateur, mais vérifiées au moment de l'exécution par la frontière de sécurité existante. Une mission ne peut donc pas obtenir un droit par simple présence d'un agent dans son équipe.

## Dépendances et concurrence

L'ordre et les dépendances restent ceux de ExecutionPlan. Le générateur ne les modifie pas.

Le parallélisme demeure opt-in et borné par la politique existante (2 à 4 étapes simultanées). La composition déduplique les membres, mais ne change pas la politique d'exécution parallèle déjà validée : un même agent peut recevoir plusieurs étapes indépendantes dans une vague lorsque le plan et la limite l'autorisent. Les dépendances continuent de bloquer les étapes non prêtes.

## Mission Manager

Lorsque le Mission Manager est configuré :
- la composition est enregistrée dans les métadonnées de mission ;
- chaque étape persistée conserve son agent, son rôle, ses compétences et sa capacité éventuelle ;
- une révision du plan provoque une nouvelle composition et met à jour les métadonnées sous le bail courant ;
- le journal d'événements et les transitions de mission restent gérés par le Mission Manager.

Sans Mission Manager, la composition est quand même produite et appliquée pendant l'exécution courante, mais elle n'est pas conservée durablement.

## Sécurité et limites

- L'appartenance à une équipe temporaire ne confère aucune permission.
- Le générateur ne crée, n'active et ne réaffecte aucun agent.
- Il ne modifie pas les équipes permanentes ou le manifeste d'organisation.
- L'exécution d'une capacité reste soumise à l'affectation et au contrôleur de sécurité existants.
- Le générateur ne modifie pas la politique de concurrence déjà validée ; le parallélisme reste opt-in, borné et soumis aux dépendances du plan.
- Un rôle explicite ne peut avoir qu'un seul propriétaire par mission ; une collaboration multi-agent sur un même rôle devra être modélisée explicitement dans une évolution ultérieure.

## Tests

La couverture vérifie :
- mission simple avec un agent ;
- mission complexe avec plusieurs agents ;
- conservation des dépendances ;
- dédoublonnage d'un agent affecté à plusieurs étapes ;
- refus d'un agent indisponible ;
- refus d'une compétence absente ;
- détection de responsabilités conflictuelles ;
- sérialisation des étapes d'un même agent dans les vagues parallèles ;
- persistance de la composition dans le Mission Manager.
