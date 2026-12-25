"""Central request-decision layer for JARVIS Enterprise."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

from jarvis.intelligence import ModelCapability, ModelType, ModelUsageRequest, ModelUsageStrategy

if TYPE_CHECKING:
    from .planning import ExecutionPlan
    from jarvis.agents import AgentTask


class DecisionMode(str, Enum):
    """Execution mode selected before orchestration."""

    DIRECT = "direct"
    PLAN = "plan"


@dataclass(frozen=True, slots=True)
class TaskRequirements:
    """Normalized resource requirements inferred from one request."""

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
    """Infer task requirements and select direct execution or planning."""

    # A plan costs at least one more model call, so a word such as "plan" or
    # "processus" is not enough: the message must order several actions.
    _PLAN_ORDERS = frozenset((
        "planifie", "organise", "decoupe", "decompose", "plan", "organize", "schedule",
    ))
    _SEQUENCE_WORDS = frozenset(("puis", "ensuite", "enfin", "then", "finally"))
    _ACTIONS = frozenset((
        "ajoute", "analyse", "calcule", "cherche", "choisis", "classe", "compare", "construis",
        "convertis", "corrige", "cree", "developpe", "donne", "ecris", "enregistre", "envoie",
        "evalue", "explique", "extrais", "fais", "genere", "identifie", "lis", "liste", "mets",
        "prepare", "propose", "publie", "recherche", "redige", "resume", "synthetise", "teste",
        "traduis", "trie", "trouve", "verifie",
        "ecrive", "choisisse", "construise", "convertisse", "extraye", "lise", "mette", "traduise",
        "add", "analyze", "check", "create", "fix", "list", "prepare", "review", "send",
        "summarize", "test", "translate", "verify", "write",
    ))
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

    @staticmethod
    def _tokens(text: str) -> str:
        return " ".join(re.findall(r"[^\W_]+", text.casefold(), flags=re.UNICODE))

    @classmethod
    def _contains_marker(cls, text: str, markers: tuple[str, ...]) -> bool:
        normalized = f" {cls._tokens(text)} "
        return any(f" {cls._tokens(marker)} " in normalized for marker in markers)

    @classmethod
    def _orders_several_actions(cls, text: str) -> bool:
        """Whether the message asks to plan, or chains actions ("analyse…, puis vérifie…")."""
        if text.rstrip().endswith("?"):
            return False
        plain = "".join(
            character for character in unicodedata.normalize("NFD", text.casefold())
            if not unicodedata.combining(character)
        )
        # "Vérifiez" and "vérifie" are the same order.
        words = [
            word[:-1] if word.endswith("ez") else word
            for word in re.findall(r"[^\W\d_]+", plain)
        ]
        return bool(words) and (
            words[0] in cls._PLAN_ORDERS
            or any(phrase in " ".join(words) for phrase in ("etape par etape", "step by step"))
            or any(
                word in cls._SEQUENCE_WORDS and following in cls._ACTIONS
                for word, following in zip(words, words[1:])
            )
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
        elif self._orders_several_actions(objective):
            mode = DecisionMode.PLAN
            reason = "request orders several actions or a plan"
            planning_required = True
        else:
            mode = DecisionMode.DIRECT
            reason = "request is suitable for a single direct orchestration pass"

        required = [ModelCapability.TEXT_GENERATION.value]
        required.extend(task.required_capabilities if task is not None else ())
        preferred = list(task.preferred_capabilities) if task is not None else []

        if self._contains_marker(objective, self._TOOL_MARKERS):
            required.append(ModelCapability.TOOL_USE.value)

        if self._contains_marker(objective, self._REASONING_MARKERS):
            strategy = ModelUsageStrategy.REASONING
            model_type = ModelType.REASONING
            required.append(ModelCapability.REASONING.value)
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

        known_capabilities = {item.value for item in ModelCapability}
        required_model_capabilities = tuple(
            ModelCapability(str(value)) for value in required if str(value) in known_capabilities
        )
        preferred_model_capabilities = tuple(
            ModelCapability(str(value)) for value in preferred if str(value) in known_capabilities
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
