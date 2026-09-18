# Bloc 4 — Capacités

## Objectif

Transformer l'infrastructure de capacités existante en capacités concrètement exploitables, tout en conservant les frontières de sécurité, de permissions et d'exécution déjà validées.

## État initial constaté

Les Phases 4 et 15 avaient déjà validé :

- le modèle et le registre de capacités ;
- l'affectation agent/capacité ;
- `CapabilityExecutor` ;
- le contrôle `SecurityControlledExecutor` ;
- le registre d'outils ;
- l'intégration à `JarvisOrchestrator` ;
- une première capacité réelle : `response`.

La Phase 15.4 avait volontairement limité la capacité concrète à `response`, afin de valider la frontière d'exécution sans introduire prématurément des capacités métier.

## Ce qui manquait réellement

Le manque fonctionnel n'était plus l'infrastructure de base, mais un petit catalogue de capacités concrètes et sûres.

Les capacités à fort rayon d'action — système de fichiers, shell, navigateur, réseau, messagerie et intégrations externes — restent volontairement hors de ce bloc lorsqu'elles nécessitent un sandbox, des secrets, des politiques de ressources ou des connecteurs dédiés. Elles relèvent des blocs outils/intégrations et doivent réutiliser cette même frontière d'exécution.

## Capacités intégrées

| Capacité | Risque | Fonction |
|---|---|---|
| `response` | faible | restituer une réponse produite |
| `calculator` | faible | calcul arithmétique borné sans exécution de code |
| `time_now` | faible | fournir l'heure UTC actuelle |
| `unit_convert` | faible | convertir des longueurs, masses et températures bornées |

## Sécurité

- chaque capacité est déclarative et identifiée par un ID stable ;
- chaque capacité dispose d'un niveau de risque ;
- chaque exécution passe par l'affectation agent/capacité ;
- chaque exécution opérationnelle passe par `SecurityControlledExecutor` ;
- l'autorisation est explicite et fail-closed ;
- le calcul refuse les constructions Python arbitraires ;
- aucune capacité système ou réseau n'est activée implicitement.

## Architecture

```
OperationalAgent
      ↓
CapabilityRegistry
      ↓
CapabilityAssignmentManager
      ↓
SecurityController
      ↓
SecurityControlledExecutor
      ↓
CapabilityExecutor
      ↓
Concrete capability handler
```

## Validation

La suite dédiée couvre :

- catalogue et handlers ;
- calculs valides ;
- rejet de code arbitraire ;
- capacité horaire ;
- refus par défaut ;
- préparation complète de l'agent opérationnel ;
- exécution protégée de capacités concrètes.

La CI existante du dépôt reste la validation de référence de non-régression.

## Limites

Ce bloc ne crée pas encore de capacités à fort impact. Les capacités fichier, shell, navigateur, réseau et services externes devront être ajoutées derrière des garde-fous spécialisés et les intégrations correspondantes.

**Bloc 4 — Capacités : validation fonctionnelle du socle de capacités concrètes.**
