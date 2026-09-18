import unittest

from jarvis.agents import create_first_operational_agent
from jarvis.core import AgentRegistry
from jarvis.interfaces.memory_context import MemoryContext, MemoryContextInjector
from jarvis.orchestrator import JarvisOrchestrator, OrchestrationRequest


class StaticContextInjector(MemoryContextInjector):
    def __init__(self, text: str) -> None:
        self.text = text

    def build_context(self, query: str, *, limit: int = 5) -> MemoryContext:
        return MemoryContext(query=query, memories=(), text=self.text)


class FakeRuntime:
    def __init__(self) -> None:
        self.messages: list[str] = []

    def chat(self, message: str, **kwargs) -> str:
        self.messages.append(message)
        return "réponse avec contexte"


class MemoryReasoningIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_retrieved_context_reaches_runtime_prompt(self) -> None:
        runtime = FakeRuntime()
        orchestrator = JarvisOrchestrator(
            runtime=runtime,
            memory_context_injector=StaticContextInjector("[preference] réponses courtes"),
        )
        agent = create_first_operational_agent(orchestrator)
        agent.prepare()

        response = await orchestrator.run(
            OrchestrationRequest(
                message="Comment dois-je répondre ?",
                session_id="session-1",
                user_id="user-1",
                project_id="project-1",
            )
        )

        self.assertEqual(response, "réponse avec contexte")
        self.assertEqual(len(runtime.messages), 1)
        self.assertIn("<jarvis_memory_context>", runtime.messages[0])
        self.assertIn("[preference] réponses courtes", runtime.messages[0])
        self.assertIn("Comment dois-je répondre ?", runtime.messages[0])


if __name__ == "__main__":
    unittest.main()
