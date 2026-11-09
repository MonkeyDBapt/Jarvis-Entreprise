# Capability Broker

## Responsibility

`CapabilityBroker` is the orchestration-facing coordinator for capability discovery, mission resolution, explicit assignment and controlled dispatch. It reuses the existing specialized registries and execution boundary; it does not replace them.

- `CapabilityRegistry` remains the source of truth for capability definitions.
- `CapabilityAssignmentManager` remains the source of truth for agent/capability assignments.
- `CapabilityExecutor` remains responsible for handler registration and assignment validation.
- `SecurityController` and `SecurityControlledExecutor` remain authoritative for permissions and default-deny execution.
- `ResourceCatalog` contributes descriptive discovery metadata and enabled/disabled state; it is not an execution registry.
- `ToolIntegration` remains responsible for adapter-level checks and safe tool execution.

## Runtime placement

Each `JarvisOrchestrator` owns a broker bound to that orchestrator's agent, lifecycle, capability and security objects. This is request/runtime scoped: it does not put mutable per-request agents or workflows in the process-wide `ServiceRegistry`.

The broker is available through:
- `discover_capabilities(...)`
- `resolve_capabilities(...)`
- `assign_capabilities(...)`
- `execute_capability(...)` and `can_execute_capability(...)`, now delegated through the broker.

## Discovery and status

Discovery returns safe metadata only. It never returns handler functions, raw configuration, endpoint details or secrets.

Statuses distinguish:
- `declared`: known capability, but no agent/assignment/authorization context was checked;
- `available`: active agent, explicit assignment, registered handler, enabled resource and explicit permission all pass;
- `not_found`, `incompatible`, `disabled`, `unavailable`, `agent_inactive`, `not_assigned`, `missing_handler`, `authorization_required`, `unauthorized`.

A capability declaration or a catalogue entry alone is never considered proof of operational availability. Optional non-mutating readiness probes can be registered for capabilities whose dependencies need an additional health check. A failed or raising probe is treated as unavailable.

## Mission and team resolution

`resolve` accepts required and preferred capability IDs plus the agent IDs of the mission/team. It chooses only agents that already have the capability assigned, are active, have a registered handler, pass readiness checks and are explicitly authorized for the supplied subject.

The order of `agent_ids` is the deterministic tie-breaker when several team members can execute the same capability. The broker also exposes `resolve_for_team(team_id, pole_id, ...)`, which reads the current `OrganizationManager` membership directly; an omitted `pole_id` is accepted only when the team ID is unique across the organization. Missing required capabilities are returned in `missing_required`; the caller must stop, revise the plan or request a governed assignment. The broker does not silently assign a capability to satisfy a plan.

## Explicit assignment

`assign` can assign one or more capabilities to one or more registered agents. `assign_to_team(team_id, pole_id, ...)` resolves the current membership of an existing organization team and distributes the explicit assignment to those members. Both operations validate their targets before mutation and roll back newly created assignments if a later assignment fails.

Assignment is not authorization. The method never calls `SecurityController.allow`, changes permission registries, activates an agent, starts a service or changes a tool allowlist. Existing assignments are left intact.

## Execution and security

Execution re-evaluates the current state and then delegates to `SecurityControlledExecutor`, which checks authorization again immediately before handler dispatch. The executor still validates agent existence, capability registration, assignment and handler presence. Tool handlers still pass through `ToolIntegration`, including its own enabled check and adapter boundary.

A stale discovery result is not an authorization token. A permission revoked after discovery is rejected at execution time.

## Validation

`tests/test_capability_broker.py` covers:
- descriptive discovery versus operational readiness;
- mission/team resolution and deterministic member selection;
- no implicit assignment during resolution;
- explicit assignment without permission escalation;
- execution and default-deny refusal;
- inactive agents, disabled resources, missing handlers and failed readiness probes;
- incompatible capabilities.

Run the full suite with `python -m unittest discover -s tests`. CI remains the authoritative automated validation. Real availability of external services must be checked by their own adapter probes; a registered adapter alone does not prove a remote service is reachable.
