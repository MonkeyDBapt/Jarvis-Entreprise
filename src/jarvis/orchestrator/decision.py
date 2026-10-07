"""Central request-decision layer for JARVIS Enterprise."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from jarvis.intelligence import ModelCapability, ModelType, ModelUsageRequest, ModelUsageStrategy
from .planning import ExecutionPlan
from jarvis.agents import AgentTask


class DecisionMode(str, Enum):
    """Execution mode selected before orchestration."""

    DIRECT = "direct"
    PLAN = "plan"


@dataclass(frozen=True, slots=True)
class TaskRequirements:
    """Normalized resource requirements inferred from one request.

    Requirements are declarative: they describe what the task needs without
    selecting or executing a concrete provider resource.
    """

    capabilities: tuple[ModelCapability, ...] = ()
    preferred_capabilities: tuple[ModelCapability, ...] = ()
    model_type: ModelType | None = None
    model_strategy: ModelUsageStrategy = ModelUsageStrategy.BALANCED
    planning_required: bool = False

    def to_model_usage(self) -> ModelUsageRequest:
        """Translate requirements into the existing model-routing contract."""
        return ModelUsageRequest(
            strategy=self.model_strategy,
            model_type=self.model_type,
            required_capabilities=self.capabilities,
        )


@dataclass(frozen=True, slots=True)
class Decision:
    """Normalized decision produced for one orchestration request."""

    mode: DecisionMode
    objective: str
    reason: str
    requirements: TaskRequirements = TaskRequirements()


class DecisionEngine:
    """Infer task requirements and select direct execution or planning.

    Explicit caller intent wins. Otherwise, task structure and clear multi-step
    language trigger planning; ordinary conversational requests stay direct.
    Resource selection remains declarative and is delegated to the existing
    model/resource routers.
    """

    _PLAN_MARKERS = (
        "étapes", "etapes", "étape", "etape", "puis", "ensuite",
        "d'abord", "dabord", "premièrement", "premierement",
        "deuxièmement", "deuxiemement", "planifie", "planifier",
        "organise", "organiser", "workflow", "processus",
        "steps", "then", "after that", "first", "second", "plan",
    )
    _REASONING_MARKERS = (
        "raisonne", "raisonnement", "en profondeur", "preuve",
        "démonstration", "demonstration", "mathématique", "mathematique",
        "compare précisément", "compare precisement", "analyse approfondie",
        "deep reasoning", "reasoning",
    )
    _TOOL_MARKERS = (
        "outil", "outils", "tool", "tools", "api", "navigateur",
        "internet", "web", "recherche en ligne", "cherche en ligne",
    )

    def decide(
        self,
        message: str,
        *,
        explicit: bool | None = None,
        task: AgentTask | None = None,
        plan: ExecutionPlan | None = None,
    ) -> Decision:
        objective = message.strip()
        if not objective:
            raise ValueError("decision requires a non-empty message")

        normalized = " ".join(objective.lower().split())
        planning_required = False

        if explicit is True:
            mode = DecisionMode.PLAN
            reason = "planning explicitly requested"
            planning_required = True
        elif explicit is False:
            mode = DecisionMode.DIRECT
            reason = "direct execution explicitly requested"
        elif plan is not None:
            mode = DecisionMode.PLAN
            reason = "an execution plan was supplied"
            planning_required = True
        elif task is not None and (
            task.required_capabilities
            or task.preferred_capabilities
            or task.metadata.get("steps")
        ):
            mode = DecisionMode.PLAN
            reason = "task contains structured execution requirements"
            planning_required = True
        elif any(marker in normalized for marker in self._PLAN_MARKERS):
            mode = DecisionMode.PLAN
            reason = "request contains explicit multi-step or planning intent"
            planning_required = True
        else:
            mode = DecisionMode.DIRECT
            reason = "request is suitable for a single direct orchestration pass"

        required = list(task.required_capabilities) if task is not None else []
        preferred = list(task.preferred_capabilities) if task is not None else []

        for marker in self._TOOL_MARKERS:
            if marker in normalized and "tool_use" not in required:
                required.append("tool_use")
                break

        if any(marker in normalized for marker in self._REASONING_MARKERS):
            strategy = ModelUsageStrategy.REASONING
            model_type = ModelType.REASONING
            if "reasoning" not in required:
                required.append("reasoning")
        else:
            strategy = ModelUsageStrategy.BALANCED
            model_type = None

        metadata = task.metadata if task is not None else {}
        metadata_capabilities = metadata.get("model_capabilities")
        if isinstance(metadata_capabilities, (list, tuple)):
            required.extend(str(item) for item in metadata_capabilities if str(item).strip())
        metadata_preferred = metadata.get("preferred_model_capabilities")
        if isinstance(metadata_preferred, (list, tuple)):
            preferred.extend(str(item) for item in metadata_preferred if str(item).strip())

        # ModelCapability is deliberately the normalization boundary. Unknown
        # task capability labels stay outside model routing instead of being
        # guessed as provider-specific capabilities.
        required_model_capabilities = tuple(
            capability for capability in (ModelCapability(value) for value in required)
        )
        preferred_model_capabilities = tuple(
            capability for capability in (ModelCapability(value) for value in preferred)
        )

        metadata_model_type = metadata.get("model_type")
        if metadata_model_type is not None:
            model_type = ModelType(str(metadata_model_type))

        metadata_strategy = metadata.get("model_strategy")
        if metadata_strategy is not None:
            strategy = ModelUsageStrategy(str(metadata_strategy))

        requirements = TaskRequirements(
            capabilities=tuple(dict.fromkeys(required_model_capabilities)),
            preferred_capabilities=tuple(dict.fromkeys(preferred_model_capabilities)),
            model_type=model_type,
            model_strategy=strategy,
            planning_required=planning_required,
        )
        return Decision(mode, objective, reason, requirements)


__all__ = ["Decision", "DecisionEngine", "DecisionMode", "TaskRequirements"]
