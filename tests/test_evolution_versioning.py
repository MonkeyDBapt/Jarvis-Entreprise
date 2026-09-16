import unittest

from jarvis.evolution import (
    EvolutionVersion,
    RollbackStatus,
    VersionRegistry,
    VersionStatus,
)


class EvolutionVersioningTests(unittest.TestCase):
    def setUp(self):
        self.registry = VersionRegistry()
        self.registry.register(
            EvolutionVersion(id="v1", revision="r1", state_fingerprint="s1")
        )
        self.registry.register(
            EvolutionVersion(id="v2", parent_id="v1", revision="r2", state_fingerprint="s2")
        )

    def test_versions_are_immutable_and_parent_must_exist(self):
        with self.assertRaises(ValueError):
            self.registry.register(EvolutionVersion(id="v3", parent_id="unknown"))
        with self.assertRaises(ValueError):
            self.registry.register(EvolutionVersion(id="v2"))
        self.assertEqual(self.registry.current.id, "v1")

    def test_unknown_target_does_not_restore(self):
        calls = []
        result = self.registry.rollback(
            "missing",
            rollback_id="rb-unknown",
            control_check=lambda: True,
            validation_check=lambda _: True,
            restore=lambda _: calls.append("restored"),
        )
        self.assertEqual(result.status, RollbackStatus.UNKNOWN_VERSION)
        self.assertFalse(result.applied)
        self.assertEqual(calls, [])

    def test_governance_gate_blocks_rollback(self):
        calls = []
        result = self.registry.rollback(
            "v2",
            rollback_id="rb-blocked",
            control_check=lambda: False,
            validation_check=lambda _: True,
            restore=lambda _: calls.append("restored"),
        )
        self.assertEqual(result.status, RollbackStatus.BLOCKED)
        self.assertFalse(result.applied)
        self.assertEqual(self.registry.current.id, "v1")
        self.assertEqual(calls, [])

    def test_validation_gate_blocks_rollback(self):
        calls = []
        result = self.registry.rollback(
            "v2",
            rollback_id="rb-invalid",
            control_check=lambda: True,
            validation_check=lambda _: False,
            restore=lambda _: calls.append("restored"),
        )
        self.assertEqual(result.status, RollbackStatus.FAILED_VALIDATION)
        self.assertFalse(result.applied)
        self.assertEqual(self.registry.current.id, "v1")
        self.assertEqual(calls, [])

    def test_successful_rollback_restores_target_and_supersedes_previous(self):
        self.registry.rollback(
            "v2",
            rollback_id="rb-forward",
            control_check=lambda: True,
            validation_check=lambda _: True,
            restore=lambda _: None,
        )
        self.assertEqual(self.registry.current.id, "v2")

        calls = []
        result = self.registry.rollback(
            "v1",
            rollback_id="rb-restore",
            control_check=lambda: True,
            validation_check=lambda version: version.state_fingerprint == "s1",
            restore=lambda version: calls.append(version.id),
        )
        self.assertEqual(result.status, RollbackStatus.ROLLED_BACK)
        self.assertTrue(result.applied)
        self.assertEqual(self.registry.current.id, "v1")
        self.assertEqual(calls, ["v1"])
        self.assertEqual(self.registry.get("v2").status, VersionStatus.SUPERSEDED)

    def test_rollback_to_current_version_is_inert(self):
        result = self.registry.rollback(
            "v1",
            rollback_id="rb-current",
            control_check=lambda: True,
            validation_check=lambda _: True,
            restore=lambda _: self.fail("restore must not be called"),
        )
        self.assertEqual(result.status, RollbackStatus.ALREADY_CURRENT)
        self.assertFalse(result.applied)


if __name__ == "__main__":
    unittest.main()
