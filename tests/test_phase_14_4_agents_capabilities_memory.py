from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path

from jarvis.core import Agent, Capability, Memory, MemoryType, SecurityController
from jarvis.memory import RetrieverMemoryContextInjector, SQLiteMemoryRetriever, SQLiteMemoryStore
from jarvis.orchestrator import JarvisOrchestrator, OrchestrationRequest


class FakeHermes:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def chat(self, message: str, **kwargs: object) -> str:
        self.calls.append({"message": message, **kwargs})
        return f"Hermes: {message}"


class Phase144AgentsCapabilitiesMemoryTests(unittest.TestCase):
    def test_agent_capability_result_is_stored_and_reinjected_as_memory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            db_path = Path(directory) / "memory.sqlite3"
            store = SQLiteMemoryStore(db_path)
            retriever = SQLiteMemoryRetriever(db_path)
            injector = RetrieverMemoryContextInjector(retriever)
            hermes = FakeHermes()
            security = SecurityController()
            orchestrator = JarvisOrchestrator(
                hermes,  # type: ignore[arg-type]
                security_controller=security,
                memory_context_injector=injector,
            )

            try:
                agent = Agent(
                    id="agent-1",
                    name="Memory Agent",
                    role="knowledge",
                    capabilities=["record_result"],
                )
                orchestrator.register_agent(agent)
                orchestrator.lifecycle.activate(agent.id)
                orchestrator.capability_registry.register(
                    Capability(id="record_result", name="Record result")
                )
                orchestrator.capability_assignment.assign(agent.id, "record_result")
                orchestrator.register_capability_handler(
                    "record_result", lambda payload: {"recorded": payload}
                )
                security.allow("subject-1", "execute", "capability:record_result")

                result = orchestrator.execute_capability(
                    "subject-1",
                    agent.id,
                    "record_result",
                    {"project": "JARVIS", "status": "phase-14.4"},
                )
                self.assertEqual(
                    result,
                    {"recorded": {"project": "JARVIS", "status": "phase-14.4"}},
                )

                store.save(
                    Memory(
                        id="memory-14-4",
                        content="JARVIS phase-14.4 capability result recorded successfully.",
                        memory_type=MemoryType.LONG_TERM,
                        scope="phase-14.4",
                        metadata={"source": "capability-execution"},
                    )
                )

                asyncio.run(
                    orchestrator.run(
                        OrchestrationRequest(
                            message="Quel résultat de capacité a été enregistré pour JARVIS ?",
                            agent_id=agent.id,
                            memory_limit=3,
                        )
                    )
                )

                sent_message = str(hermes.calls[-1]["message"])
                self.assertIn("<jarvis_memory_context>", sent_message)
                self.assertIn("capability result recorded successfully", sent_message)
                self.assertTrue(sent_message.endswith("Quel résultat de capacité a été enregistré pour JARVIS ?"))
            finally:
                retriever.close()
                store.close()


if __name__ == "__main__":
    unittest.main()
