"""First operational agent for the JARVIS Enterprise runtime."""

from __future__ import annotations

from dataclasses import dataclass

from jarvis.capabilities import BUILTIN_CAPABILITIES, BUILTIN_HANDLERS
from jarvis.core import Agent
from jarvis.orchestrator import JarvisOrchestrator


@dataclass(slots=True)
class OperationalAgent:
    """Concrete bridge between an organizational agent and executable runtime."""

    definition: Agent
    orchestrator: JarvisOrchestrator

    def prepare(self) -> None:
        """Register, activate and prepare the first executable capability."""
        if not self._registered():
            self.orchestrator.register_agent(self.definition)

        if not self.orchestrator.lifecycle.is_active(self.definition.id):
            self.orchestrator.lifecycle.activate(self.definition.id)

        for capability in BUILTIN_CAPABILITIES:
            if not self.orchestrator.capability_registry.contains(capability.id):
                self.orchestrator.capability_registry.register(capability)

            if not self.orchestrator.capability_assignment.has_capability(
                self.definition.id, capability.id
            ):
                self.orchestrator.capability_assignment.assign(
                    self.definition.id, capability.id
                )

            if not self.orchestrator.capability_executor.can_execute(
                self.definition.id, capability.id
            ):
                self.orchestrator.register_capability_handler(
                    capability.id, BUILTIN_HANDLERS[capability.id]
                )

            resource = capability.permission_resource or f"capability:{capability.id}"
            if not self.orchestrator.security_controller.is_allowed(
                self.definition.id, capability.permission_action, resource
            ):
                self.orchestrator.security_controller.allow(
                    self.definition.id, capability.permission_action, resource
                )

    def _registered(self) -> bool:
        try:
            self.orchestrator.registry.get(self.definition.id)
        except KeyError:
            return False
        return True

    def execute_capability(self, payload, capability_id: str = "response"):
        """Execute one prepared capability through the full JARVIS control boundary."""
        self.prepare()
        return self.orchestrator.execute_capability(
            subject_id=self.definition.id,
            agent_id=self.definition.id,
            capability_id=capability_id,
            payload=payload,
        )


def create_first_operational_agent(
    orchestrator: JarvisOrchestrator,
    *,
    model: str = "",
) -> OperationalAgent:
    """Create the first concrete JARVIS agent used by the operational pipeline."""
    definition = Agent(
        id="jarvis-assistant",
        name="JARVIS Assistant",
        role="general assistant",
        description="First operational JARVIS agent connected to the orchestration runtime.",
        configuration={"model": model} if model else {},
    )
    return OperationalAgent(definition=definition, orchestrator=orchestrator)


__all__ = ["OperationalAgent", "create_first_operational_agent"]
