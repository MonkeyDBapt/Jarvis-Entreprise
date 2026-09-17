from __future__ import annotations

import unittest

from jarvis.core import SpecializedBrick, SpecializedBrickIntegration, SpecializedBrickRegistry
from jarvis.interfaces import SpecializedBrickAdapter


class FakeBrickAdapter:
    def __init__(self, brick_id: str, capabilities: set[str]) -> None:
        self._brick_id = brick_id
        self.capabilities = capabilities
        self.calls: list[tuple[str, object]] = []

    @property
    def brick_id(self) -> str:
        return self._brick_id

    def supports(self, capability_id: str) -> bool:
        return capability_id in self.capabilities

    def execute(self, capability_id: str, payload: object = None) -> object:
        self.calls.append((capability_id, payload))
        return {"capability": capability_id, "payload": payload}


class SpecializedBrickIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = SpecializedBrickRegistry()
        self.registry.register(
            SpecializedBrick(
                id="brick.demo",
                name="Demo Brick",
                family="demo",
                capabilities=["demo.execute"],
            )
        )
        self.integration = SpecializedBrickIntegration(self.registry)

    def test_adapter_protocol_is_runtime_checkable(self) -> None:
        adapter = FakeBrickAdapter("brick.demo", {"demo.execute"})
        self.assertIsInstance(adapter, SpecializedBrickAdapter)

    def test_register_and_execute_adapter(self) -> None:
        adapter = FakeBrickAdapter("brick.demo", {"demo.execute"})
        self.integration.register_adapter(adapter)

        result = self.integration.execute("brick.demo", "demo.execute", {"value": 1})

        self.assertEqual(result, {"capability": "demo.execute", "payload": {"value": 1}})
        self.assertEqual(adapter.calls, [("demo.execute", {"value": 1})])
        self.assertTrue(self.integration.has_adapter("brick.demo"))

    def test_unknown_brick_cannot_be_adapted(self) -> None:
        adapter = FakeBrickAdapter("brick.unknown", set())
        with self.assertRaises(KeyError):
            self.integration.register_adapter(adapter)

    def test_adapter_must_support_declared_capabilities(self) -> None:
        adapter = FakeBrickAdapter("brick.demo", set())
        with self.assertRaises(ValueError):
            self.integration.register_adapter(adapter)

    def test_undeclared_capability_cannot_execute(self) -> None:
        adapter = FakeBrickAdapter("brick.demo", {"other.execute"})
        with self.assertRaises(ValueError):
            self.integration.execute("brick.demo", "other.execute")

    def test_duplicate_adapter_is_rejected(self) -> None:
        first = FakeBrickAdapter("brick.demo", {"demo.execute"})
        second = FakeBrickAdapter("brick.demo", {"demo.execute"})
        self.integration.register_adapter(first)
        with self.assertRaises(ValueError):
            self.integration.register_adapter(second)


if __name__ == "__main__":
    unittest.main()
