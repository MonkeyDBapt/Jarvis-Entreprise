"""First operational agent for the JARVIS Enterprise runtime."""

from __future__ import annotations

from dataclasses import dataclass

from jarvis.capabilities import execute_response
from jarvis.core import (
    Agent,
    Capability,
    CapabilityAssignmentManager,
    CapabilityExecutor,
    CapabilityRegistry,
)
from jarvis.orchestrator import JarvisOrchestrator


@dataclass(slots=True)
class OperationalAgent:
    """Concrete bridge between an organizational agent and executable runtime."""

    definition: Agent
    orchestrator: JarvisOrchestrator

    def prepare(self) -> None:
        """Register the agent and its first executable capability exactly once."""
        if self.orchestrator.registry.get(self.definition.id) if self._registered() else False:
            return
        self.orchestrator.register_agent(self.definition)
        if not self.orchestrator.capability_registry.contains("response"):
            self.orchestrator.capability_registry.register(
                Capability(
                    id="response",
                    name="Response",
                    description="Execute the first concrete JARVIS response capability.",
                )
            )
        try:
            self.orchestrator.capability_assignment.assign(self.definition.id, "response")
        except ValueError:
            # The assignment is already present when the same operational agent is reused.
            if not self.orchestrator.capability_assignment.is_assigned(
                self.definition.id, "response"
            ):
                raise
        self.orchestrator.register_capability_handler("response", execute_response)

    def _registered(self) -> bool:
        try:
            self.orchestrator.registry.get(self.definition.id)
        except (KeyError, LookupError):
            return False
        return True

    def execute_capability(self, payload: str) -> str:
        """Execute the first capability through the full JARVIS control boundary."""
        self.prepare()
        return self.orchestrator.execute_capability(
            subject_id=self.definition.id,
            agent_id=self.definition.id,
            capability_id="response",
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
        capabilities=["response"],
        configuration={"model": model} if model else {},
    )
    return OperationalAgent(definition=definition, orchestrator=orchestrator)


__all__ = ["OperationalAgent", "create_first_operational_agent"]
