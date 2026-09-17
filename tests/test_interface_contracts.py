import unittest

from jarvis.interfaces import InterfaceInput, InterfaceOutput


class InterfaceContractsTests(unittest.TestCase):
    def test_input_defaults_and_metadata(self) -> None:
        value = InterfaceInput(interface_id="cli", payload={"text": "hello"})
        self.assertEqual(value.interface_id, "cli")
        self.assertEqual(value.payload["text"], "hello")
        self.assertTrue(value.request_id)
        self.assertEqual(value.metadata, {})

    def test_output_success(self) -> None:
        value = InterfaceOutput(
            interface_id="api",
            payload={"answer": "ok"},
            request_id="req-1",
        )
        self.assertTrue(value.success)
        self.assertIsNone(value.error)

    def test_output_failure_requires_error(self) -> None:
        with self.assertRaises(ValueError):
            InterfaceOutput(interface_id="api", success=False)

    def test_output_success_rejects_error(self) -> None:
        with self.assertRaises(ValueError):
            InterfaceOutput(interface_id="api", success=True, error="failure")

    def test_empty_interface_id_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            InterfaceInput(interface_id=" ")

    def test_non_mapping_payload_is_rejected(self) -> None:
        with self.assertRaises(TypeError):
            InterfaceOutput(interface_id="api", payload="invalid")  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
