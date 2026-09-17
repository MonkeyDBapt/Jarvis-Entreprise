# Phase 12.7 — Sécurité / contrôle

## Objectif

Ajouter une frontière de sécurité dédiée aux interfaces externes afin qu'un transport puisse transmettre un contexte de sécurité fiable et qu'un point d'entrée puisse appliquer une autorisation explicite avant d'exposer une opération JARVIS.

## Architecture

```text
Transport authentifié
        ↓
InterfaceSecurityContext
        ↓
InterfaceSecurityGuard
        ↓
SecurityController (default deny)
        ↓
Interface / API
        ↓
JarvisOrchestrator
```

## Contrôles

- contexte de sécurité typé avec identifiant de sujet ;
- état d'authentification explicite ;
- autorisation explicite par sujet, action et interface ;
- refus par défaut si aucune règle ne correspond ;
- révocation immédiatement prise en compte par le contrôleur ;
- séparation entre identité/authentification du transport et autorisation JARVIS ;
- aucune identité ne doit être considérée comme authentifiée uniquement parce qu'elle est fournie par un payload utilisateur.

## Intégration avec les phases précédentes

La décision d'autorisation réutilise `SecurityController` déjà validé en Phase 8. La frontière d'interface n'implémente pas une seconde politique de permissions et ne contourne pas les contrôles internes existants.

L'activation d'une authentification réseau concrète (JWT, session, mTLS, OAuth, etc.) reste dépendante du transport et n'est pas inventée à cette étape. Le garde accepte uniquement un `InterfaceSecurityContext` fourni par cette couche d'authentification lorsqu'elle existe.

## Validation

`tests/test_interface_security.py` vérifie :

- autorisation explicite ;
- refus sans permission ;
- refus d'un contexte non authentifié ;
- isolation par interface ;
- prise en compte de la révocation.

La CI valide le nouveau code avec la matrice Python existante.

## Périmètre

Cette étape établit la frontière de contrôle des interfaces. Elle ne déploie pas de fournisseur d'identité, ne stocke pas de secrets et ne prétend pas fournir du TLS ou une authentification réseau complète.

**Statut : validée.**
