from __future__ import annotations

import os
import stat
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from jarvis.missions import (
    MissionConflictError,
    MissionManager,
    MissionStatus,
    MissionStepSpec,
    MissionStore,
    StepStatus,
)


class MissionManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.path = Path(self.temporary.name) / "missions.sqlite3"
        self.store = MissionStore(self.path)
        self.manager = MissionManager(self.store)

    def tearDown(self) -> None:
        self.manager.close()
        self.temporary.cleanup()

    def create(self, *, steps=None):
        return self.manager.create_mission(
            "Prepare a verified report",
            steps or (
                MissionStepSpec("research", "Collect facts", "Collect verified facts"),
                MissionStepSpec("report", "Write report", "Write the report", ("research",)),
            ),
            owner_id="local-user",
            project_id="jarvis",
        )

    def test_create_persists_mission_steps_and_append_only_events(self) -> None:
        mission = self.create()
        self.assertEqual(mission.status, MissionStatus.PENDING)
        self.assertEqual([step.id for step in mission.steps], ["research", "report"])
        self.assertEqual(mission.steps[1].depends_on, ("research",))
        self.assertEqual([event.event_type for event in self.manager.list_events(mission.id)], ["mission.created"])

        self.manager.close()
        self.store = MissionStore(self.path)
        self.manager = MissionManager(self.store)
        restored = self.manager.get_mission(mission.id)
        self.assertEqual(restored.goal, mission.goal)
        self.assertEqual(restored.steps[0].status, StepStatus.PENDING)

    def test_rejects_unknown_and_cyclic_dependencies(self) -> None:
        with self.assertRaises(ValueError):
            self.create(steps=(MissionStepSpec("a", "A", "A", ("missing",)),))
        with self.assertRaises(ValueError):
            self.create(steps=(
                MissionStepSpec("a", "A", "A", ("b",)),
                MissionStepSpec("b", "B", "B", ("a",)),
            ))

    def test_claim_is_exclusive_and_step_requires_owner(self) -> None:
        mission = self.create()
        self.manager.claim_mission(mission.id, "runtime-a")
        with self.assertRaises(MissionConflictError):
            self.manager.claim_mission(mission.id, "runtime-b")
        with self.assertRaises(MissionConflictError):
            self.manager.start_step(mission.id, "research", "runtime-b")
        started = self.manager.start_step(mission.id, "research", "runtime-a")
        self.assertEqual(started.steps[0].status, StepStatus.RUNNING)
        self.assertEqual(started.steps[0].attempts, 1)

    def test_dependencies_block_until_predecessor_is_completed(self) -> None:
        mission = self.create()
        self.manager.claim_mission(mission.id, "runtime-a")
        with self.assertRaises(MissionConflictError):
            self.manager.start_step(mission.id, "report", "runtime-a")
        self.manager.start_step(mission.id, "research", "runtime-a")
        self.manager.complete_step(mission.id, "research", "runtime-a", {"verified": True})
        result = self.manager.start_step(mission.id, "report", "runtime-a")
        self.assertEqual(result.steps[1].status, StepStatus.RUNNING)

    def test_completion_finishes_mission_and_records_event(self) -> None:
        mission = self.create(steps=(MissionStepSpec("only", "Only step", "Do it"),))
        self.manager.claim_mission(mission.id, "runtime-a")
        self.manager.start_step(mission.id, "only", "runtime-a")
        completed = self.manager.complete_step(mission.id, "only", "runtime-a", {"ok": True})
        self.assertEqual(completed.status, MissionStatus.COMPLETED)
        self.assertIsNone(completed.lease_owner)
        self.assertEqual(completed.steps[0].result, {"ok": True})
        self.assertEqual(self.manager.list_events(mission.id)[-1].event_type, "mission.completed")

    def test_heartbeat_renews_current_lease_and_records_event(self) -> None:
        mission = self.create(steps=(MissionStepSpec("only", "Only step", "Do it"),))
        claimed = self.manager.claim_mission(mission.id, "runtime-a", lease_seconds=5)
        renewed = self.manager.heartbeat(mission.id, "runtime-a", lease_seconds=60)
        self.assertGreater(
            datetime.fromisoformat(renewed.lease_expires_at),
            datetime.fromisoformat(claimed.lease_expires_at),
        )
        self.assertEqual(self.manager.list_events(mission.id)[-1].event_type, "mission.heartbeat")

    def test_expired_lease_owner_cannot_heartbeat(self) -> None:
        mission = self.create(steps=(MissionStepSpec("only", "Only step", "Do it"),))
        self.manager.claim_mission(mission.id, "runtime-a")
        expired = (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat()
        with self.store.transaction() as connection:
            connection.execute(
                "UPDATE missions SET lease_expires_at = ? WHERE id = ?", (expired, mission.id)
            )
        with self.assertRaises(MissionConflictError):
            self.manager.heartbeat(mission.id, "runtime-a")

    def test_expired_lease_without_running_step_returns_to_pending(self) -> None:
        mission = self.create()
        self.manager.claim_mission(mission.id, "runtime-a")
        expired = (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat()
        with self.store.transaction() as connection:
            connection.execute(
                "UPDATE missions SET lease_expires_at = ? WHERE id = ?", (expired, mission.id)
            )
        self.assertEqual(self.manager.recover_expired_leases(), [mission.id])
        recovered = self.manager.get_mission(mission.id)
        self.assertEqual(recovered.status, MissionStatus.PENDING)
        self.assertIsNone(recovered.lease_owner)
        self.manager.claim_mission(mission.id, "runtime-b")

    def test_expired_lease_with_running_step_requires_reconciliation(self) -> None:
        mission = self.create()
        self.manager.claim_mission(mission.id, "runtime-a")
        self.manager.start_step(mission.id, "research", "runtime-a")
        expired = (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat()
        with self.store.transaction() as connection:
            connection.execute(
                "UPDATE missions SET lease_expires_at = ? WHERE id = ?", (expired, mission.id)
            )
        self.assertEqual(self.manager.recover_expired_leases(), [mission.id])
        recovered = self.manager.get_mission(mission.id)
        self.assertEqual(recovered.status, MissionStatus.WAITING_RECONCILIATION)
        self.assertEqual(recovered.steps[0].status, StepStatus.NEEDS_RECONCILIATION)
        with self.assertRaises(MissionConflictError):
            self.manager.claim_mission(mission.id, "runtime-b")

    def test_expired_lease_requeues_only_explicitly_replay_safe_steps(self) -> None:
        mission = self.create(steps=(
            MissionStepSpec("safe", "Read-only analysis", "Analyze persisted input", replay_safe=True),
            MissionStepSpec("unsafe", "External action", "Send a message", replay_safe=False),
        ))
        self.manager.claim_mission(mission.id, "runtime-a")
        self.manager.start_step(mission.id, "safe", "runtime-a")
        self.manager.start_step(mission.id, "unsafe", "runtime-a")
        expired = (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat()
        with self.store.transaction() as connection:
            connection.execute(
                "UPDATE missions SET lease_expires_at = ? WHERE id = ?", (expired, mission.id)
            )

        self.assertEqual(self.manager.recover_expired_leases(), [mission.id])
        recovered = self.manager.get_mission(mission.id)
        self.assertEqual(recovered.status, MissionStatus.WAITING_RECONCILIATION)
        self.assertEqual(recovered.steps[0].status, StepStatus.PENDING)
        self.assertEqual(recovered.steps[0].attempts, 1)
        self.assertEqual(recovered.steps[1].status, StepStatus.NEEDS_RECONCILIATION)
        event_types = [event.event_type for event in self.manager.list_events(mission.id)]
        self.assertIn("step.recovered_replay_safe", event_types)
        self.assertIn("step.outcome_unknown", event_types)

    def test_process_restart_recovers_safe_step_without_replaying_completed_work(self) -> None:
        mission = self.create(steps=(
            MissionStepSpec("completed", "Completed work", "Already completed"),
            MissionStepSpec("safe", "Read-only analysis", "Analyze again", ("completed",), replay_safe=True),
        ))
        self.manager.claim_mission(mission.id, "runtime-a")
        self.manager.start_step(mission.id, "completed", "runtime-a")
        self.manager.complete_step(mission.id, "completed", "runtime-a", {"verified": True})
        self.manager.start_step(mission.id, "safe", "runtime-a")
        expired = (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat()
        with self.store.transaction() as connection:
            connection.execute(
                "UPDATE missions SET lease_expires_at = ? WHERE id = ?", (expired, mission.id)
            )

        self.manager.close()
        self.store = MissionStore(self.path)
        self.manager = MissionManager(self.store)
        self.assertEqual(self.manager.recover_expired_leases(), [mission.id])
        restored = self.manager.get_mission(mission.id)
        self.assertEqual(restored.steps[0].status, StepStatus.COMPLETED)
        self.assertEqual(restored.steps[0].result, {"verified": True})
        self.assertEqual(restored.steps[1].status, StepStatus.PENDING)
        self.assertEqual(restored.steps[1].attempts, 1)
        self.assertEqual(restored.status, MissionStatus.PENDING)

    def test_reconciliation_completed_resumes_remaining_steps_without_replay(self) -> None:
        mission = self.create()
        self.manager.claim_mission(mission.id, "runtime-a")
        self.manager.start_step(mission.id, "research", "runtime-a")
        self.manager.mark_outcome_unknown(mission.id, "research", "runtime-a", "process stopped")
        reconciled = self.manager.reconcile_step(
            mission.id, "research", outcome="completed", actor_id="operator",
            result={"confirmed": True}, explanation="External result verified",
        )
        self.assertEqual(reconciled.status, MissionStatus.PENDING)
        self.assertEqual(reconciled.steps[0].status, StepStatus.COMPLETED)
        self.manager.claim_mission(mission.id, "runtime-b")
        self.manager.start_step(mission.id, "report", "runtime-b")

    def test_fail_step_cancels_pending_work(self) -> None:
        mission = self.create()
        self.manager.claim_mission(mission.id, "runtime-a")
        self.manager.start_step(mission.id, "research", "runtime-a")
        failed = self.manager.fail_step(mission.id, "research", "runtime-a", "execution failed")
        self.assertEqual(failed.status, MissionStatus.FAILED)
        self.assertEqual(failed.steps[0].status, StepStatus.FAILED)
        self.assertEqual(failed.steps[1].status, StepStatus.CANCELLED)

    def test_fail_step_quarantines_other_running_steps(self) -> None:
        mission = self.create(steps=(
            MissionStepSpec("first", "First action", "Perform first action"),
            MissionStepSpec("second", "Second action", "Perform second action"),
        ))
        self.manager.claim_mission(mission.id, "runtime-a")
        self.manager.start_step(mission.id, "first", "runtime-a")
        self.manager.start_step(mission.id, "second", "runtime-a")
        partial = self.manager.fail_step(mission.id, "first", "runtime-a", "first failed")
        self.assertEqual(partial.status, MissionStatus.WAITING_RECONCILIATION)
        self.assertEqual(partial.steps[0].status, StepStatus.FAILED)
        self.assertEqual(partial.steps[1].status, StepStatus.NEEDS_RECONCILIATION)
        final = self.manager.reconcile_step(
            mission.id, "second", outcome="completed", actor_id="operator",
            result={"confirmed": True},
        )
        self.assertEqual(final.status, MissionStatus.FAILED)

    def test_unknown_outcome_quarantines_every_running_step(self) -> None:
        mission = self.create(steps=(
            MissionStepSpec("first", "First action", "Perform first action"),
            MissionStepSpec("second", "Second action", "Perform second action"),
        ))
        self.manager.claim_mission(mission.id, "runtime-a")
        self.manager.start_step(mission.id, "first", "runtime-a")
        self.manager.start_step(mission.id, "second", "runtime-a")
        waiting = self.manager.mark_outcome_unknown(
            mission.id, "first", "runtime-a", "first outcome unknown"
        )
        self.assertEqual(waiting.status, MissionStatus.WAITING_RECONCILIATION)
        self.assertTrue(all(
            step.status is StepStatus.NEEDS_RECONCILIATION for step in waiting.steps
        ))
        self.manager.reconcile_step(
            mission.id, "first", outcome="completed", actor_id="operator",
            result={"confirmed": True},
        )
        completed = self.manager.reconcile_step(
            mission.id, "second", outcome="completed", actor_id="operator",
            result={"confirmed": True},
        )
        self.assertEqual(completed.status, MissionStatus.COMPLETED)

    def test_multiple_uncertain_steps_require_individual_reconciliation(self) -> None:
        mission = self.create(steps=(
            MissionStepSpec("first", "First action", "Perform first action"),
            MissionStepSpec("second", "Second action", "Perform second action"),
        ))
        self.manager.claim_mission(mission.id, "runtime-a")
        self.manager.start_step(mission.id, "first", "runtime-a")
        self.manager.start_step(mission.id, "second", "runtime-a")
        expired = (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat()
        with self.store.transaction() as connection:
            connection.execute(
                "UPDATE missions SET lease_expires_at = ? WHERE id = ?", (expired, mission.id)
            )

        self.assertEqual(self.manager.recover_expired_leases(), [mission.id])
        recovered = self.manager.get_mission(mission.id)
        self.assertEqual(
            [step.status for step in recovered.steps],
            [StepStatus.NEEDS_RECONCILIATION, StepStatus.NEEDS_RECONCILIATION],
        )

        partially_reconciled = self.manager.reconcile_step(
            mission.id, "first", outcome="completed", actor_id="operator",
            result={"confirmed": True},
        )
        self.assertEqual(partially_reconciled.status, MissionStatus.WAITING_RECONCILIATION)
        self.assertEqual(partially_reconciled.steps[1].status, StepStatus.NEEDS_RECONCILIATION)

        completed = self.manager.reconcile_step(
            mission.id, "second", outcome="completed", actor_id="operator",
            result={"confirmed": True},
        )
        self.assertEqual(completed.status, MissionStatus.COMPLETED)
        self.assertTrue(all(step.status is StepStatus.COMPLETED for step in completed.steps))

    def test_reconciled_failure_waits_for_other_uncertain_steps(self) -> None:
        mission = self.create(steps=(
            MissionStepSpec("first", "First action", "Perform first action"),
            MissionStepSpec("second", "Second action", "Perform second action"),
        ))
        self.manager.claim_mission(mission.id, "runtime-a")
        self.manager.start_step(mission.id, "first", "runtime-a")
        self.manager.start_step(mission.id, "second", "runtime-a")
        expired = (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat()
        with self.store.transaction() as connection:
            connection.execute(
                "UPDATE missions SET lease_expires_at = ? WHERE id = ?", (expired, mission.id)
            )
        self.manager.recover_expired_leases()

        partial = self.manager.reconcile_step(
            mission.id, "first", outcome="failed", actor_id="operator",
            explanation="The first external action failed",
        )
        self.assertEqual(partial.status, MissionStatus.WAITING_RECONCILIATION)
        self.assertEqual(partial.steps[1].status, StepStatus.NEEDS_RECONCILIATION)

        final = self.manager.reconcile_step(
            mission.id, "second", outcome="completed", actor_id="operator",
            result={"confirmed": True},
        )
        self.assertEqual(final.status, MissionStatus.FAILED)
        self.assertEqual(final.steps[0].status, StepStatus.FAILED)
        self.assertEqual(final.steps[1].status, StepStatus.COMPLETED)

    def test_uncertain_outcome_cannot_be_replayed_by_reconciliation(self) -> None:
        mission = self.create(steps=(MissionStepSpec("unsafe", "External action", "Send payment"),))
        self.manager.claim_mission(mission.id, "runtime-a")
        self.manager.start_step(mission.id, "unsafe", "runtime-a")
        self.manager.mark_outcome_unknown(mission.id, "unsafe", "runtime-a", "connection lost")
        with self.assertRaises(ValueError):
            self.manager.reconcile_step(
                mission.id, "unsafe", outcome="retry", actor_id="operator"
            )

    def test_reconciliation_failure_ends_mission_and_cancels_pending_steps(self) -> None:
        mission = self.create()
        self.manager.claim_mission(mission.id, "runtime-a")
        self.manager.start_step(mission.id, "research", "runtime-a")
        self.manager.mark_outcome_unknown(mission.id, "research", "runtime-a", "unknown")
        failed = self.manager.reconcile_step(
            mission.id, "research", outcome="failed", actor_id="operator",
            explanation="The external action did not complete",
        )
        self.assertEqual(failed.status, MissionStatus.FAILED)
        self.assertEqual(failed.steps[1].status, StepStatus.CANCELLED)

    def test_running_mission_cannot_be_cancelled_without_cooperative_stop(self) -> None:
        mission = self.create()
        self.manager.claim_mission(mission.id, "runtime-a")
        self.manager.start_step(mission.id, "research", "runtime-a")
        with self.assertRaises(MissionConflictError):
            self.manager.cancel_mission(mission.id, actor_id="operator")
        current = self.manager.get_mission(mission.id)
        self.assertEqual(current.status, MissionStatus.RUNNING)
        self.assertEqual(current.steps[0].status, StepStatus.RUNNING)

    def test_pending_mission_can_be_cancelled(self) -> None:
        mission = self.create()
        cancelled = self.manager.cancel_mission(mission.id, actor_id="operator")
        self.assertEqual(cancelled.status, MissionStatus.CANCELLED)
        self.assertTrue(all(step.status is StepStatus.CANCELLED for step in cancelled.steps))

    @unittest.skipUnless(os.name == "posix", "POSIX file permissions are not available")
    def test_database_and_wal_sidecars_are_private(self) -> None:
        mission = self.create(steps=(MissionStepSpec("only", "Only step", "Do it"),))
        self.manager.claim_mission(mission.id, "runtime-a")
        self.manager.start_step(mission.id, "only", "runtime-a")

        for path in (
            self.path,
            Path(str(self.path) + "-wal"),
            Path(str(self.path) + "-shm"),
        ):
            self.assertTrue(path.exists(), f"Expected SQLite file {path.name} to exist")
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600, path.name)

    def test_result_size_is_bounded(self) -> None:
        mission = self.create(steps=(MissionStepSpec("only", "Only step", "Do it"),))
        self.manager.claim_mission(mission.id, "runtime-a")
        self.manager.start_step(mission.id, "only", "runtime-a")
        with self.assertRaises(ValueError):
            self.manager.complete_step(mission.id, "only", "runtime-a", {"data": "x" * 70_000})
        self.assertEqual(self.manager.get_mission(mission.id).steps[0].status, StepStatus.RUNNING)

    def test_expired_owner_cannot_complete_step(self) -> None:
        mission = self.create(steps=(MissionStepSpec("only", "Only step", "Do it"),))
        self.manager.claim_mission(mission.id, "runtime-a")
        self.manager.start_step(mission.id, "only", "runtime-a")
        expired = (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat()
        with self.store.transaction() as connection:
            connection.execute(
                "UPDATE missions SET lease_expires_at = ? WHERE id = ?", (expired, mission.id)
            )
        with self.assertRaises(MissionConflictError):
            self.manager.complete_step(mission.id, "only", "runtime-a", {"ok": True})


if __name__ == "__main__":
    unittest.main()
