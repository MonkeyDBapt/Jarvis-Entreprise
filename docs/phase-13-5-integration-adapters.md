# Phase 13.5 — Intégration / adaptateurs

## Objectif

Provide a stable integration boundary between declarative specialized brick definitions and their executable implementations, without coupling the JARVIS core model to any external brick runtime.

## Architecture

```text
SpecializedBrick
      │
      ▼
SpecializedBrickRegistry
      │
      ▼
SpecializedBrickIntegration
      │
      ▼
SpecializedBrickAdapter
      │
      ▼
External / internal brick implementation
```

`SpecializedBrick` remains declarative. It describes identity, family, source, version, capabilities, requirements and configuration; it does not execute code or grant permissions.

`SpecializedBrickAdapter` is the JARVIS-facing contract for executable integrations. An adapter exposes a stable brick identifier, declares the capabilities it supports and executes a requested capability.

`SpecializedBrickIntegration` binds an adapter to an already registered brick and validates that every capability declared by the brick is supported by its adapter. Execution also rejects capabilities not declared by the brick.

## Boundaries

- The specialized-brick model does not depend on adapter implementations.
- The integration layer does not bypass existing permission, autonomy, security or capability controls.
- External projects remain replaceable behind the adapter contract.
- No specialized brick is implicitly executable merely because it is registered.

## Validation

Automated tests cover:

- runtime conformance to the adapter protocol;
- registration and execution through the integration boundary;
- rejection of unknown bricks;
- rejection of adapters that do not support declared capabilities;
- rejection of undeclared capabilities;
- duplicate adapter protection.

The repository CI remains the authoritative validation mechanism and runs the complete test suite on Python 3.10 through 3.14.

## Status

**13.5 — Integration / adapters: validated.**
