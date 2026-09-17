"""Request-processing pipeline for the first operational JARVIS."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from jarvis.capabilities import execute_response
from jarvis.core import (
    Agent,
    AgentRegistry,
    Capability,
    CapabilityAssignmentManager,
    CapabilityExecutor,
    CapabilityRegistry,
)
from jarvis.interfaces.contracts import InterfaceInput, InterfaceOutput
from jarvis.memory import OperationalMemory, SQLiteMemoryRetriever, SQLiteMemoryStore
from jarvis.orchestrator import JarvisOrchestrator, OrchestrationRequest


@dataclass(slots=True)
class ProcessingPipeline:
    """Translate an interface request into one controlled orchestration call."""

    interface_id: str
    orchestrator_factory: Callable[[], JarvisOrchestrator] = JarvisOrchestrator
    memory: OperationalMemory | None = None

    def __post_init__(self) -> None:
        if self.memory is None:
            memory_path = Path(".data") / "memory.sqlite3"
            store = SQLiteMemoryStore(memory_path)
            retriever = SQLiteMemoryRetriever(memory_path)
            self.memory = OperationalMemory(store, retriever)

    def build_request(self, value: InterfaceInput) -> OrchestrationRequest:
        message = value.payload.get("message")
        if not isinstance(message, str) or not message.strip():
            raise ValueError("message must be a non-empty string")

        model = value.payload.get("model", "")
        if not isinstance(model, str):
            raise TypeError("model must be a string")

        task_id = value.payload.get("task_id")
        if task_id is not None and not isinstance(task_id, str):
            raise TypeError("task_id must be a string or None")

        return OrchestrationRequest(
            message=message,
            model=model,
            session_id=value.session_id,
            task_id=task_id,
        )

    @staticmethod
    def _default_agent(model: str) -> Agent:
        return Agent(
            id="cli-agent",
            name="CLI Agent",
            role="command-line interaction",
            description="Default agent used by the JARVIS interface pipeline.",
            configuration={"model": model} if model else {},
        )

    @staticmethod
    def _capability_executor(agent: Agent) -> CapabilityExecutor:
        agent_registry = AgentRegistry()
        capability_registry = CapabilityRegistry()
        assignment = CapabilityAssignmentManager(agent_registry, capability_registry)
        executor = CapabilityExecutor(agent_registry, capability_registry, assignment)

        agent_registry.register(agent)
        capability_registry.register(
            Capability(
                id="response",
                name="Response",
                description="Execute the first concrete JARVIS response capability.",
            )
        )
        assignment.assign(agent.id, "response")
        executor.register_handler("response", execute_response)
        return executor

    async def process(self, value: InterfaceInput) -> InterfaceOutput:
        """Run the request through memory, orchestration, capability execution, and persistence."""
        if value.interface_id != self.interface_id:
            raise ValueError(
                f"unexpected interface_id: {value.interface_id!r}; "
                f"expected {self.interface_id!r}"
            )

        try:
            request = self.build_request(value)
            orchestrator = self.orchestrator_factory()
            agent = self._default_agent(request.model)
            orchestrator.register_agent(agent)

            assert self.memory is not None
            memory_context = self.memory.build_context(
                request.session_id,
                request.message,
                limit=request.memory_limit,
            )
            if memory_context:
                orchestrator.memory_context_injector = _StaticMemoryContextInjector(memory_context)

            response = await orchestrator.run(request)

            capability_executor = self._capability_executor(agent)
            response = capability_executor.execute(agent.id, "response", response)
            self.memory.remember_exchange(request.session_id, request.message, response)
        except Exception as exc:
            return InterfaceOutput(
                interface_id=value.interface_id,
                payload={},
                request_id=value.request_id,
                correlation_id=value.correlation_id,
                session_id=value.session_id,
                success=False,
                error=str(exc),
            )

        return InterfaceOutput(
            interface_id=value.interface_id,
            payload={"response": response},
            request_id=value.request_id,
            correlation_id=value.correlation_id,
            session_id=value.session_id,
        )


class _StaticMemoryContextInjector:
    """Minimal adapter that exposes already-resolved operational context."""

    def __init__(self, text: str) -> None:
        self.text = text

    def build_context(self, query: str, *, limit: int = 5):
        from jarvis.interfaces.memory_context import MemoryContext

        return MemoryContext(query=query, memories=(), text=self.text)


__all__ = ["ProcessingPipeline"]
