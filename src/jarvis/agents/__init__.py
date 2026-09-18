"""JARVIS Enterprise operational agents."""

from .coordinator import AgentAssignmentPlan, AgentCoordinator, AgentTask

__all__ = [
    "AgentAssignmentPlan",
    "AgentCoordinator",
    "AgentTask",
    "OperationalAgent",
    "create_first_operational_agent",
]


def __getattr__(name: str):
    """Load the runtime bridge lazily to keep orchestration imports acyclic."""
    if name in {"OperationalAgent", "create_first_operational_agent"}:
        from .operational import OperationalAgent, create_first_operational_agent

        return {
            "OperationalAgent": OperationalAgent,
            "create_first_operational_agent": create_first_operational_agent,
        }[name]
    raise AttributeError(name)
