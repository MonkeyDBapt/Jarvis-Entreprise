from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from jarvis.missions import MissionConflictError, MissionManager, MissionStepSpec, MissionStore


class MissionMetadataUpdateTests(unittest.TestCase):
    def test_metadata_update_requires_current_lease_and_is_persisted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            manager = MissionManager(MissionStore(Path(directory) / "missions.sqlite3"))
            try:
                mission = manager.create_mission(
                    "Mission metadata test",
                    (MissionStepSpec("step", "Do work", "Do work"),),
                    owner_id="local-user",
                )
                with self.assertRaises(MissionConflictError):
                    manager.update_metadata(mission.id, "runtime-a", {"agent_team": {"members": []}})

                manager.claim_mission(mission.id, "runtime-a")
                updated = manager.update_metadata(
                    mission.id,
                    "runtime-a",
                    {"agent_team": {"members": [{"agent_id": "agent-a"}]}},
                )
                self.assertEqual(
                    updated.metadata["agent_team"]["members"][0]["agent_id"],
                    "agent-a",
                )
                self.assertEqual(
                    manager.list_events(mission.id)[-1].event_type,
                    "mission.metadata_updated",
                )
            finally:
                manager.close()

    def test_metadata_update_rejects_oversized_payload_without_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            manager = MissionManager(MissionStore(Path(directory) / "missions.sqlite3"))
            try:
                mission = manager.create_mission(
                    "Mission metadata size test",
                    (MissionStepSpec("step", "Do work", "Do work"),),
                    owner_id="local-user",
                )
                manager.claim_mission(mission.id, "runtime-a")
                with self.assertRaisesRegex(ValueError, "exceeds"):
                    manager.update_metadata(
                        mission.id,
                        "runtime-a",
                        {"payload": "x" * 70_000},
                    )
                self.assertEqual(manager.get_mission(mission.id).metadata, {})
            finally:
                manager.close()


if __name__ == "__main__":
    unittest.main()
