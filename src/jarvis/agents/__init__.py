"""JARVIS Enterprise operational agents."""

from .coordinator import AgentAssignmentPlan, AgentCoordinator, AgentTask
from .team import (
    AgentResponsibility,
    AgentTeamAssignment,
    AgentTeamConflictError,
    AgentTeamGenerator,
    AgentTeamMember,
    AgentTeamPlan,
)

__all__ = [
    "AgentAssignmentPlan",
    "AgentCoordinator",
    "AgentTask",
    "AgentResponsibility",
    "AgentTeamAssignment",
    "AgentTeamConflictError",
    "AgentTeamGenerator",
    "AgentTeamMember",
    "AgentTeamPlan",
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
