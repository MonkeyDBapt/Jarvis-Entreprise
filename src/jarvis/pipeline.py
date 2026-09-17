"""Request-processing pipeline for the first operational JARVIS."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from jarvis.core import Agent
from jarvis.interfaces.contracts import InterfaceInput, InterfaceOutput
from jarvis.orchestrator import JarvisOrchestrator, OrchestrationRequest


@dataclass(slots=True)
class ProcessingPipeline:
    """Translate an interface request into one controlled orchestration call."""

    interface_id: str
    orchestrator_factory: Callable[[], JarvisOrchestrator] = JarvisOrchestrator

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

    async def process(self, value: InterfaceInput) -> InterfaceOutput:
        """Run the normalized request through orchestration and normalize errors."""
        if value.interface_id != self.interface_id:
            raise ValueError(
                f"unexpected interface_id: {value.interface_id!r}; "
                f"expected {self.interface_id!r}"
            )

        try:
            request = self.build_request(value)
            orchestrator = self.orchestrator_factory()
            orchestrator.register_agent(self._default_agent(request.model))
            response = await orchestrator.run(request)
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


__all__ = ["ProcessingPipeline"]
