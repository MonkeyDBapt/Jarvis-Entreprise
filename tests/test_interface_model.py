"""Tests for the declarative JARVIS interface model."""

from __future__ import annotations

import unittest

from jarvis.interfaces import Interface, InterfaceDirection, InterfaceKind


class InterfaceModelTests(unittest.TestCase):
    def test_interface_defaults_are_stable(self) -> None:
        interface = Interface(id="chat", name="Chat")

        self.assertEqual(interface.kind, InterfaceKind.OTHER)
        self.assertEqual(interface.direction, InterfaceDirection.BIDIRECTIONAL)
        self.assertTrue(interface.enabled)
        self.assertEqual(interface.configuration, {})

    def test_interface_can_describe_a_concrete_endpoint(self) -> None:
        interface = Interface(
            id="api-main",
            name="Main API",
            kind=InterfaceKind.API,
            direction=InterfaceDirection.INBOUND,
            description="Primary JARVIS API entry point",
            configuration={"version": "v1"},
        )

        self.assertEqual(interface.kind, InterfaceKind.API)
        self.assertEqual(interface.direction, InterfaceDirection.INBOUND)
        self.assertEqual(interface.configuration["version"], "v1")

    def test_interface_rejects_empty_id(self) -> None:
        with self.assertRaises(ValueError):
            Interface(id="   ", name="Invalid")

    def test_interface_rejects_empty_name(self) -> None:
        with self.assertRaises(ValueError):
            Interface(id="invalid", name="   ")


if __name__ == "__main__":
    unittest.main()
