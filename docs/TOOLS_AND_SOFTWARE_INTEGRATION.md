# JARVIS Enterprise — Tool runtime and software integration inventory

## Purpose

This layer provides a provider-neutral runtime for tools and software integrations. It is deliberately separate from installing arbitrary desktop applications: an installed application is not automatically an executable JARVIS tool.

## Runtime components

- `Tool`: declarative identity, description, capabilities, configuration and schemas.
- `ToolRegistry`: authoritative in-memory registry of tool definitions.
- `ToolIntegrationBoundary`: adapter execution boundary.
- `ToolEnvironment`: groups the registry, adapters, resource catalog and security controller.
- `ResourceCatalog`: cross-resource discovery metadata.
- `JarvisOrchestrator.list_tools()`: inspect registered tools.
- `JarvisOrchestrator.can_execute_tool(subject_id, tool_id)`: check availability and explicit permission.
- `JarvisOrchestrator.execute_tool(subject_id, tool_id, payload)`: execute and return a normalized `ExecutionResult`.
- `ToolEnvironment.install_tool(tool, adapter)`: register an adapter dynamically and publish its descriptor in the catalog.

The request pipeline now builds the default tool environment and shares the exact same `SecurityController` used by the orchestrator. This avoids a second, disconnected security authority.

## Initial built-in tools

| ID | Function | Default constraints |
|---|---|---|
| `file_read` | Read UTF-8 text inside the configured workspace | Sandboxed root, bounded reads |
| `http_get` | Read HTTPS resources | Empty host allowlist unless configured |
| `github_read` | Read GitHub repository metadata and files | Empty repository allowlist unless configured |
| `system_info` | Read bounded host information | Read-only |

The pipeline reads optional configuration from:
- `JARVIS_WORKSPACE`: filesystem sandbox root; default is the JARVIS data directory's `workspace`.
- `JARVIS_TOOL_ALLOWED_HOSTS`: comma-separated HTTP host allowlist.
- `JARVIS_TOOL_ALLOWED_GITHUB_REPOSITORIES`: comma-separated `owner/repository` allowlist.
- `JARVIS_GITHUB_TOKEN`: optional GitHub token used by the existing GitHub adapter.

No execution permission is granted by environment construction. Permissions must be added explicitly to the shared security controller. A registered tool is therefore not automatically authorized.

## Adapter contract

An integration adapter exposes:
- a stable `tool_id` matching its `Tool.id`;
- an `execute(payload)` method;
- bounded input/output behavior;
- no hidden permission bypass.

Adapters must be implemented and reviewed before registration. A manifest or package name alone is metadata, not executable code.

## Software onboarding lifecycle (target workflow)

1. Identify the application, exact version, publisher and official source.
2. Research licensing, source availability, supported platforms, dependencies, update cadence and security history.
3. Compare alternatives and determine whether an existing adapter/API/protocol already exists.
4. Decide whether JARVIS needs:
   - a native API/SDK adapter;
   - a CLI adapter with a strict command allowlist;
   - a local HTTP/API connector;
   - a browser automation connector;
   - a file-format/import-export adapter;
   - or metadata-only cataloging because safe integration is not possible.
5. Define a versioned integration manifest: identity, provenance, license, capabilities, permissions, risk, dependencies, configuration schema and adapter entry point.
6. Review the adapter and its permissions; never execute downloaded package code automatically.
7. Register it in the tool catalog, initially disabled or unauthorized.
8. Grant only the required permissions to the intended subject, with human approval for consequential actions.
9. Run contract, denial, failure, timeout, compatibility and end-to-end tests.
10. Record the installed version, source, configuration, test evidence and rollback procedure.

## Current implementation boundary

Implemented in this branch:
- shared security boundary between pipeline, orchestrator and tools;
- runtime discovery and normalized tool execution API;
- dynamic in-memory registration of reviewed adapters;
- resource-catalog synchronization for dynamically registered tools;
- deny-by-default behavior retained.

Not yet implemented or proven:
- persistent software/package inventory across restarts;
- a signed/versioned manifest store and dependency resolver;
- automatic application installation or update;
- safe loading/isolation of third-party adapter code;
- a general-purpose model-to-tool function-call protocol in Hermes/MAF;
- automatic end-to-end tool selection from an ordinary natural-language request;
- real desktop application control (Office, browsers, image editors, etc.).

These are separate deliverables. Do not describe an application as integrated merely because its metadata is cataloged or its desktop installer is present.
