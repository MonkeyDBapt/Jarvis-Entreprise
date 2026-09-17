"""Request-processing pipeline for the first operational JARVIS."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from jarvis.agents import create_first_operational_agent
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

    async def process(self, value: InterfaceInput) -> InterfaceOutput:
        """Run the request through the operational agent, memory, capability and persistence."""
        if value.interface_id != self.interface_id:
            raise ValueError(
                f"unexpected interface_id: {value.interface_id!r}; "
                f"expected {self.interface_id!r}"
            )

        try:
            request = self.build_request(value)
            orchestrator = self.orchestrator_factory()

            assert self.memory is not None
            memory_context = self.memory.build_context(
                request.session_id,
                request.message,
                limit=request.memory_limit,
            )
            if memory_context and isinstance(orchestrator, JarvisOrchestrator):
                orchestrator.memory_context_injector = _StaticMemoryContextInjector(memory_context)

            if isinstance(orchestrator, JarvisOrchestrator):
                operational_agent = create_first_operational_agent(
                    orchestrator,
                    model=request.model,
                )
                operational_agent.prepare()
                response = await orchestrator.run(request)
                response = operational_agent.execute_capability(response)
            else:
                # Test/dummy orchestrators keep the historical pipeline seam intact.
                if memory_context:
                    request = OrchestrationRequest(
                        message=f"{memory_context}\n{request.message}",
                        model=request.model,
                        session_id=request.session_id,
                        task_id=request.task_id,
                        max_iterations=request.max_iterations,
                        timeout=request.timeout,
                        memory_limit=request.memory_limit,
                    )
                response = await orchestrator.run(request)

            self.memory.remember_exchange(request.session_id, value.payload["message"], response)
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
