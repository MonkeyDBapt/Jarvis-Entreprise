# Axe 8 — Raisonnement et planification avancés

## État

Implémentation intégrée sur `main`.

### Capacités

- analyse d'objectif via planner basé runtime/modèle ;
- décomposition structurée en étapes ;
- dépendances explicites entre étapes ;
- validation du graphe et détection des cycles ;
- résolution contrôlée des ressources/agents pour chaque étape ;
- conservation des résultats des étapes précédentes dans le contexte des étapes suivantes ;
- vérification intermédiaire déterministe après chaque étape ;
- révision de plan pilotée par le modèle après échec de vérification ;
- nombre de révisions borné par `max_plan_revisions` ;
- respect des contrôles d'autorisation, autonomie et cycle de vie avant exécution ;
- mode planning explicitement activé (`planning=True`) afin de préserver le comportement historique des requêtes simples.

## Limites restantes

Le raisonnement profond reste fourni par le runtime/modèle : JARVIS structure, contraint, orchestre et vérifie le processus mais ne possède pas un moteur de raisonnement symbolique indépendant du modèle.

La validation CI du dernier commit doit encore être observée ; l'API GitHub disponible ici ne retourne pas de workflow push associé à ce commit au moment du contrôle. Aucun succès CI n'est donc déclaré artificiellement.

## Tests ajoutés

`tests/test_advanced_planning.py` couvre :

1. ordre topologique multi-étapes ;
2. dépendance inconnue ;
3. cycle de dépendances ;
4. résolution de ressource ;
5. échec de vérification intermédiaire ;
6. révision de plan après échec.

## Architecture

```
Objectif
  ↓
Planner
  ↓
ExecutionPlan
  ├── étapes
  └── dépendances
  ↓
ResourceResolver
  ↓
MAF / runtime
  ↓
résultat intermédiaire
  ↓
Verifier
  ├── OK → étape suivante
  └── échec → revision bornée → nouveau plan
  ↓
résultat final
```
