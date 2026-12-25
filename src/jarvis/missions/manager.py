"""Durable, fail-closed mission lifecycle management.

This module persists mission metadata and step state. It deliberately does not
execute agents or tools: orchestration remains owned by JarvisOrchestrator.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from pathlib import Path
from typing import Iterator, Sequence
from uuid import uuid4


MAX_GOAL_LENGTH = 4_000
MAX_OBJECTIVE_LENGTH = 4_000
MAX_PROMPT_LENGTH = 16_000
MAX_METADATA_BYTES = 65_536
MAX_RESULT_BYTES = 65_536
MAX_STEPS = 200


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _timestamp(value: datetime | None = None) -> str:
    return (value or _now()).isoformat()


def _json_object(value: object, *, maximum: int, label: str) -> str:
    try:
        serialized = json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True)
    except (TypeError, ValueError, RecursionError) as exc:
        raise ValueError(f"{label} must be valid JSON data") from exc
    if len(serialized.encode("utf-8")) > maximum:
        raise ValueError(f"{label} exceeds {maximum} bytes")
    return serialized


class MissionStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    WAITING_APPROVAL = "waiting_approval"
    WAITING_RECONCILIATION = "waiting_reconciliation"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMED_OUT = "timed_out"


class StepStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    WAITING_APPROVAL = "waiting_approval"
    NEEDS_RECONCILIATION = "needs_reconciliation"
    NEEDS_REVISION = "needs_revision"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


_TERMINAL_MISSION_STATES = {
    MissionStatus.COMPLETED,
    MissionStatus.FAILED,
    MissionStatus.CANCELLED,
    MissionStatus.TIMED_OUT,
}


@dataclass(frozen=True, slots=True)
class MissionStepSpec:
    id: str
    objective: str
    prompt: str
    depends_on: tuple[str, ...] = ()
    replay_safe: bool = False
    metadata: dict[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id.strip() or len(self.id) > 128:
            raise ValueError("step id must contain 1-128 characters")
        if not isinstance(self.objective, str) or not self.objective.strip() or len(self.objective) > MAX_OBJECTIVE_LENGTH:
            raise ValueError("step objective is invalid")
        if not isinstance(self.prompt, str) or not self.prompt.strip() or len(self.prompt) > MAX_PROMPT_LENGTH:
            raise ValueError("step prompt is invalid")
        if not isinstance(self.replay_safe, bool):
            raise TypeError("replay_safe must be a boolean")
        if any(not isinstance(item, str) or not item.strip() for item in self.depends_on):
            raise ValueError("step dependencies must be non-empty identifiers")
        if len(set(self.depends_on)) != len(self.depends_on):
            raise ValueError("step dependencies must be unique")
        _json_object(self.metadata, maximum=MAX_METADATA_BYTES, label="step metadata")


@dataclass(frozen=True, slots=True)
class MissionStep:
    id: str
    mission_id: str
    ordinal: int
    objective: str
    prompt: str
    depends_on: tuple[str, ...]
    replay_safe: bool
    status: StepStatus
    attempts: int
    result: object | None
    error: str | None
    metadata: dict[str, object]


@dataclass(frozen=True, slots=True)
class Mission:
    id: str
    goal: str
    owner_id: str
    project_id: str | None
    status: MissionStatus
    created_at: str
    updated_at: str
    revision: int
    lease_owner: str | None
    lease_expires_at: str | None
    metadata: dict[str, object]
    steps: tuple[MissionStep, ...]


@dataclass(frozen=True, slots=True)
class MissionEvent:
    sequence: int
    event_id: str
    mission_id: str
    step_id: str | None
    event_type: str
    from_status: str | None
    to_status: str | None
    actor_id: str
    created_at: str
    payload: dict[str, object]


class MissionConflictError(RuntimeError):
    """The requested transition conflicts with the persisted mission state."""


class MissionNotFoundError(KeyError):
    """The requested mission or step does not exist."""


class MissionStore:
    """SQLite store dedicated to mission state, events and execution checkpoints."""

    def __init__(self, path: str | Path = ".data/missions.sqlite3") -> None:
        self.path = Path(path)
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._connection = sqlite3.connect(str(self.path), timeout=10, check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute("PRAGMA busy_timeout = 10000")
        if str(self.path) != ":memory:":
            self._connection.execute("PRAGMA journal_mode = WAL")
        self._initialize()
        try:
            self._secure_file_permissions()
        except OSError:
            self._connection.close()
            raise

    def _secure_file_permissions(self) -> None:
        """Restrict the database and SQLite WAL sidecar files on POSIX."""
        if os.name != "posix" or str(self.path) == ":memory:":
            return
        for candidate in (
            self.path,
            Path(str(self.path) + "-wal"),
            Path(str(self.path) + "-shm"),
        ):
            try:
                os.chmod(candidate, 0o600)
            except FileNotFoundError:
                continue

    def _initialize(self) -> None:
        with self.transaction() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS missions (
                    id TEXT PRIMARY KEY,
                    goal TEXT NOT NULL,
                    owner_id TEXT NOT NULL,
                    project_id TEXT,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    revision INTEGER NOT NULL DEFAULT 1,
                    lease_owner TEXT,
                    lease_expires_at TEXT,
                    metadata_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_missions_owner_updated
                    ON missions(owner_id, updated_at DESC);
                CREATE INDEX IF NOT EXISTS idx_missions_status
                    ON missions(status);
                CREATE TABLE IF NOT EXISTS mission_steps (
                    id TEXT NOT NULL,
                    mission_id TEXT NOT NULL REFERENCES missions(id) ON DELETE CASCADE,
                    ordinal INTEGER NOT NULL,
                    objective TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    depends_on_json TEXT NOT NULL,
                    replay_safe INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    result_json TEXT,
                    error TEXT,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    PRIMARY KEY (mission_id, id),
                    UNIQUE (mission_id, ordinal)
                );
                CREATE TABLE IF NOT EXISTS mission_events (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    mission_id TEXT NOT NULL REFERENCES missions(id) ON DELETE CASCADE,
                    step_id TEXT,
                    event_type TEXT NOT NULL,
                    from_status TEXT,
                    to_status TEXT,
                    actor_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_mission_events_mission
                    ON mission_events(mission_id, sequence);
                """
            )
            step_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(mission_steps)").fetchall()
            }
            if "metadata_json" not in step_columns:
                connection.execute(
                    "ALTER TABLE mission_steps ADD COLUMN metadata_json TEXT NOT NULL DEFAULT '{}'"
                )

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                self._secure_file_permissions()
                yield self._connection
                # SQLite may create or recreate WAL sidecars during writes.
                # Secure them before committing any newly written mission data.
                self._secure_file_permissions()
            except Exception:
                self._connection.rollback()
                self._secure_file_permissions()
                raise
            else:
                self._connection.commit()

    def close(self) -> None:
        with self._lock:
            self._connection.close()


class MissionManager:
    """Own mission state transitions; never executes tools or grants permissions."""

    def __init__(self, store: MissionStore) -> None:
        self.store = store

    @staticmethod
    def _require_lease(mission: sqlite3.Row, instance_id: str) -> None:
        expiry = datetime.fromisoformat(mission["lease_expires_at"]) if mission["lease_expires_at"] else None
        if (
            mission["status"] != MissionStatus.RUNNING.value
            or mission["lease_owner"] != instance_id
            or expiry is None
            or expiry <= _now()
        ):
            raise MissionConflictError("operation requires the current unexpired mission lease")

    @staticmethod
    def _validate_plan(steps: Sequence[MissionStepSpec]) -> tuple[MissionStepSpec, ...]:
        normalized = tuple(steps)
        if not normalized or len(normalized) > MAX_STEPS:
            raise ValueError(f"a mission must contain between 1 and {MAX_STEPS} steps")
        ids = [step.id for step in normalized]
        if len(ids) != len(set(ids)):
            raise ValueError("mission step ids must be unique")
        known = set(ids)
        for step in normalized:
            missing = set(step.depends_on) - known
            if missing:
                raise ValueError(f"step {step.id!r} has unknown dependencies")
            if step.id in step.depends_on:
                raise ValueError(f"step {step.id!r} cannot depend on itself")
        remaining = set(ids)
        completed: set[str] = set()
        while remaining:
            ready = [step.id for step in normalized if step.id in remaining and set(step.depends_on) <= completed]
            if not ready:
                raise ValueError("mission step dependencies contain a cycle")
            completed.update(ready)
            remaining.difference_update(ready)
        return normalized

    @staticmethod
    def _event(
        connection: sqlite3.Connection,
        mission_id: str,
        event_type: str,
        actor_id: str,
        *,
        step_id: str | None = None,
        from_status: str | None = None,
        to_status: str | None = None,
        payload: object | None = None,
    ) -> None:
        connection.execute(
            """INSERT INTO mission_events
               (event_id, mission_id, step_id, event_type, from_status, to_status,
                actor_id, created_at, payload_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                str(uuid4()), mission_id, step_id, event_type, from_status, to_status,
                actor_id, _timestamp(), _json_object(payload or {}, maximum=MAX_METADATA_BYTES, label="event payload"),
            ),
        )

    def create_mission(
        self,
        goal: str,
        steps: Sequence[MissionStepSpec],
        *,
        owner_id: str,
        project_id: str | None = None,
        metadata: dict[str, object] | None = None,
        mission_id: str | None = None,
    ) -> Mission:
        if not isinstance(goal, str) or not goal.strip() or len(goal) > MAX_GOAL_LENGTH:
            raise ValueError("mission goal is invalid")
        if not isinstance(owner_id, str) or not owner_id.strip() or len(owner_id) > 128:
            raise ValueError("owner_id must contain 1-128 characters")
        if project_id is not None and (not isinstance(project_id, str) or not project_id.strip() or len(project_id) > 128):
            raise ValueError("project_id must be None or contain 1-128 characters")
        plan = self._validate_plan(steps)
        metadata_json = _json_object(metadata or {}, maximum=MAX_METADATA_BYTES, label="mission metadata")
        identifier = mission_id or str(uuid4())
        now = _timestamp()
        with self.store.transaction() as connection:
            connection.execute(
                """INSERT INTO missions
                   (id, goal, owner_id, project_id, status, created_at, updated_at,
                    revision, metadata_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)""",
                (identifier, goal.strip(), owner_id.strip(), project_id, MissionStatus.PENDING.value, now, now, metadata_json),
            )
            for ordinal, step in enumerate(plan):
                connection.execute(
                    """INSERT INTO mission_steps
                       (id, mission_id, ordinal, objective, prompt, depends_on_json,
                        replay_safe, status, metadata_json)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (step.id, identifier, ordinal, step.objective.strip(), step.prompt.strip(),
                     json.dumps(step.depends_on), int(step.replay_safe), StepStatus.PENDING.value,
                     _json_object(step.metadata, maximum=MAX_METADATA_BYTES, label="step metadata")),
                )
            self._event(connection, identifier, "mission.created", owner_id, to_status=MissionStatus.PENDING.value)
        return self.get_mission(identifier)

    def _load_mission(self, connection: sqlite3.Connection, mission_id: str) -> Mission:
        row = connection.execute("SELECT * FROM missions WHERE id = ?", (mission_id,)).fetchone()
        if row is None:
            raise MissionNotFoundError(mission_id)
        step_rows = connection.execute(
            "SELECT * FROM mission_steps WHERE mission_id = ? ORDER BY ordinal", (mission_id,)
        ).fetchall()
        steps = tuple(
            MissionStep(
                id=item["id"], mission_id=item["mission_id"], ordinal=item["ordinal"],
                objective=item["objective"], prompt=item["prompt"],
                depends_on=tuple(json.loads(item["depends_on_json"])),
                replay_safe=bool(item["replay_safe"]), status=StepStatus(item["status"]),
                attempts=item["attempts"],
                result=json.loads(item["result_json"]) if item["result_json"] is not None else None,
                error=item["error"],
                metadata=json.loads(item["metadata_json"]),
            )
            for item in step_rows
        )
        return Mission(
            id=row["id"], goal=row["goal"], owner_id=row["owner_id"], project_id=row["project_id"],
            status=MissionStatus(row["status"]), created_at=row["created_at"], updated_at=row["updated_at"],
            revision=row["revision"], lease_owner=row["lease_owner"], lease_expires_at=row["lease_expires_at"],
            metadata=json.loads(row["metadata_json"]), steps=steps,
        )

    def get_mission(self, mission_id: str) -> Mission:
        with self.store._lock:
            return self._load_mission(self.store._connection, mission_id)

    def update_metadata(
        self,
        mission_id: str,
        instance_id: str,
        metadata: dict[str, object],
    ) -> Mission:
        """Replace mission metadata while holding the current execution lease."""
        if not isinstance(metadata, dict):
            raise TypeError("mission metadata must be a dictionary")
        metadata_json = _json_object(
            metadata,
            maximum=MAX_METADATA_BYTES,
            label="mission metadata",
        )
        with self.store.transaction() as connection:
            mission = connection.execute(
                "SELECT * FROM missions WHERE id = ?", (mission_id,)
            ).fetchone()
            if mission is None:
                raise MissionNotFoundError(mission_id)
            self._require_lease(mission, instance_id)
            connection.execute(
                """UPDATE missions
                   SET metadata_json = ?, updated_at = ?, revision = revision + 1
                   WHERE id = ?""",
                (metadata_json, _timestamp(), mission_id),
            )
            self._event(
                connection,
                mission_id,
                "mission.metadata_updated",
                instance_id,
            )
        return self.get_mission(mission_id)

    def list_missions(
        self,
        *,
        owner_id: str | None = None,
        project_id: str | None = None,
        status: MissionStatus | None = None,
        limit: int = 50,
    ) -> list[Mission]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        clauses: list[str] = []
        values: list[object] = []
        if owner_id is not None:
            clauses.append("owner_id = ?")
            values.append(owner_id)
        if project_id is not None:
            clauses.append("project_id = ?")
            values.append(project_id)
        if status is not None:
            clauses.append("status = ?")
            values.append(status.value)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with self.store._lock:
            rows = self.store._connection.execute(
                "SELECT id FROM missions" + where + " ORDER BY updated_at DESC LIMIT ?",
                (*values, limit),
            ).fetchall()
            return [self._load_mission(self.store._connection, row["id"]) for row in rows]

    def list_events(self, mission_id: str, *, after_sequence: int = 0, limit: int = 500) -> list[MissionEvent]:
        if after_sequence < 0 or not 1 <= limit <= 2_000:
            raise ValueError("invalid event pagination")
        with self.store._lock:
            if self.store._connection.execute("SELECT 1 FROM missions WHERE id = ?", (mission_id,)).fetchone() is None:
                raise MissionNotFoundError(mission_id)
            rows = self.store._connection.execute(
                """SELECT * FROM mission_events WHERE mission_id = ? AND sequence > ?
                   ORDER BY sequence LIMIT ?""", (mission_id, after_sequence, limit)
            ).fetchall()
        return [
            MissionEvent(
                sequence=row["sequence"], event_id=row["event_id"], mission_id=row["mission_id"],
                step_id=row["step_id"], event_type=row["event_type"], from_status=row["from_status"],
                to_status=row["to_status"], actor_id=row["actor_id"], created_at=row["created_at"],
                payload=json.loads(row["payload_json"]),
            )
            for row in rows
        ]

    def claim_mission(self, mission_id: str, instance_id: str, *, lease_seconds: int = 30) -> Mission:
        if not isinstance(instance_id, str) or not instance_id.strip() or len(instance_id) > 128:
            raise ValueError("instance_id must contain 1-128 characters")
        if not 5 <= lease_seconds <= 300:
            raise ValueError("lease_seconds must be between 5 and 300")
        now = _now()
        expiry = now + timedelta(seconds=lease_seconds)
        with self.store.transaction() as connection:
            row = connection.execute("SELECT * FROM missions WHERE id = ?", (mission_id,)).fetchone()
            if row is None:
                raise MissionNotFoundError(mission_id)
            status = MissionStatus(row["status"])
            current_owner = row["lease_owner"]
            lease_expiry = datetime.fromisoformat(row["lease_expires_at"]) if row["lease_expires_at"] else None
            if status is MissionStatus.PENDING:
                next_status = MissionStatus.RUNNING
            elif status is MissionStatus.RUNNING and (lease_expiry is None or lease_expiry <= now):
                raise MissionConflictError("expired mission lease requires reconciliation before it can be claimed")
            elif status is MissionStatus.RUNNING and current_owner == instance_id:
                next_status = MissionStatus.RUNNING
            else:
                raise MissionConflictError(f"mission cannot be claimed from state {status.value!r}")
            if current_owner and current_owner != instance_id and lease_expiry and lease_expiry > now:
                raise MissionConflictError("mission is leased by another runtime instance")
            connection.execute(
                """UPDATE missions SET status = ?, lease_owner = ?, lease_expires_at = ?,
                   updated_at = ?, revision = revision + 1 WHERE id = ?""",
                (next_status.value, instance_id, expiry.isoformat(), _timestamp(now), mission_id),
            )
            self._event(connection, mission_id, "mission.claimed", instance_id, from_status=status.value, to_status=next_status.value)
        return self.get_mission(mission_id)

    def heartbeat(self, mission_id: str, instance_id: str, *, lease_seconds: int = 30) -> Mission:
        if not 5 <= lease_seconds <= 300:
            raise ValueError("lease_seconds must be between 5 and 300")
        now = _now()
        with self.store.transaction() as connection:
            row = connection.execute("SELECT * FROM missions WHERE id = ?", (mission_id,)).fetchone()
            if row is None:
                raise MissionNotFoundError(mission_id)
            expiry = datetime.fromisoformat(row["lease_expires_at"]) if row["lease_expires_at"] else None
            if row["status"] != MissionStatus.RUNNING.value or row["lease_owner"] != instance_id or expiry is None or expiry <= now:
                raise MissionConflictError("only the current unexpired lease owner can renew a running mission")
            connection.execute(
                "UPDATE missions SET lease_expires_at = ?, updated_at = ?, revision = revision + 1 WHERE id = ?",
                ((now + timedelta(seconds=lease_seconds)).isoformat(), _timestamp(now), mission_id),
            )
            self._event(connection, mission_id, "mission.heartbeat", instance_id)
        return self.get_mission(mission_id)

    def start_step(self, mission_id: str, step_id: str, instance_id: str) -> Mission:
        with self.store.transaction() as connection:
            mission = connection.execute("SELECT * FROM missions WHERE id = ?", (mission_id,)).fetchone()
            if mission is None:
                raise MissionNotFoundError(mission_id)
            self._require_lease(mission, instance_id)
            step = connection.execute(
                "SELECT * FROM mission_steps WHERE mission_id = ? AND id = ?", (mission_id, step_id)
            ).fetchone()
            if step is None:
                raise MissionNotFoundError(f"{mission_id}/{step_id}")
            if step["status"] != StepStatus.PENDING.value:
                raise MissionConflictError("only pending steps can be started")
            dependencies = tuple(json.loads(step["depends_on_json"]))
            if dependencies:
                placeholders = ",".join("?" for _ in dependencies)
                completed = {
                    row["id"] for row in connection.execute(
                        f"SELECT id FROM mission_steps WHERE mission_id = ? AND id IN ({placeholders}) AND status = ?",
                        (mission_id, *dependencies, StepStatus.COMPLETED.value),
                    ).fetchall()
                }
                if completed != set(dependencies):
                    raise MissionConflictError("step dependencies are not all completed")
            connection.execute(
                """UPDATE mission_steps SET status = ?, attempts = attempts + 1,
                   error = NULL WHERE mission_id = ? AND id = ?""",
                (StepStatus.RUNNING.value, mission_id, step_id),
            )
            connection.execute(
                "UPDATE missions SET updated_at = ?, revision = revision + 1 WHERE id = ?",
                (_timestamp(), mission_id),
            )
            self._event(connection, mission_id, "step.started", instance_id, step_id=step_id, to_status=StepStatus.RUNNING.value)
        return self.get_mission(mission_id)

    def complete_step(self, mission_id: str, step_id: str, instance_id: str, result: object) -> Mission:
        result_json = _json_object(result, maximum=MAX_RESULT_BYTES, label="step result")
        with self.store.transaction() as connection:
            mission = connection.execute("SELECT * FROM missions WHERE id = ?", (mission_id,)).fetchone()
            if mission is None:
                raise MissionNotFoundError(mission_id)
            self._require_lease(mission, instance_id)
            step = connection.execute(
                "SELECT status FROM mission_steps WHERE mission_id = ? AND id = ?", (mission_id, step_id)
            ).fetchone()
            if step is None:
                raise MissionNotFoundError(f"{mission_id}/{step_id}")
            if step["status"] != StepStatus.RUNNING.value:
                raise MissionConflictError("only running steps can be completed")
            connection.execute(
                """UPDATE mission_steps SET status = ?, result_json = ?, error = NULL
                   WHERE mission_id = ? AND id = ?""",
                (StepStatus.COMPLETED.value, result_json, mission_id, step_id),
            )
            remaining = connection.execute(
                "SELECT COUNT(*) AS count FROM mission_steps WHERE mission_id = ? AND status NOT IN (?, ?)",
                (mission_id, StepStatus.COMPLETED.value, StepStatus.CANCELLED.value),
            ).fetchone()["count"]
            next_status = MissionStatus.COMPLETED if remaining == 0 else MissionStatus.RUNNING
            connection.execute(
                """UPDATE missions SET status = ?, updated_at = ?, revision = revision + 1,
                   lease_owner = CASE WHEN ? THEN NULL ELSE lease_owner END,
                   lease_expires_at = CASE WHEN ? THEN NULL ELSE lease_expires_at END
                   WHERE id = ?""",
                (next_status.value, _timestamp(), int(remaining == 0), int(remaining == 0), mission_id),
            )
            self._event(connection, mission_id, "step.completed", instance_id, step_id=step_id, from_status=StepStatus.RUNNING.value, to_status=StepStatus.COMPLETED.value)
            if remaining == 0:
                self._event(connection, mission_id, "mission.completed", instance_id, from_status=MissionStatus.RUNNING.value, to_status=MissionStatus.COMPLETED.value)
        return self.get_mission(mission_id)

    def fail_step(self, mission_id: str, step_id: str, instance_id: str, error: str) -> Mission:
        if not isinstance(error, str) or not error.strip() or len(error) > 2_000:
            raise ValueError("error must contain 1-2000 characters")
        with self.store.transaction() as connection:
            mission = connection.execute("SELECT * FROM missions WHERE id = ?", (mission_id,)).fetchone()
            if mission is None:
                raise MissionNotFoundError(mission_id)
            self._require_lease(mission, instance_id)
            step = connection.execute(
                "SELECT status FROM mission_steps WHERE mission_id = ? AND id = ?", (mission_id, step_id)
            ).fetchone()
            if step is None:
                raise MissionNotFoundError(f"{mission_id}/{step_id}")
            if step["status"] != StepStatus.RUNNING.value:
                raise MissionConflictError("only running steps can fail")

            running_others = connection.execute(
                "SELECT id FROM mission_steps WHERE mission_id = ? AND status = ? AND id != ?",
                (mission_id, StepStatus.RUNNING.value, step_id),
            ).fetchall()
            connection.execute(
                "UPDATE mission_steps SET status = ?, error = ? WHERE mission_id = ? AND id = ?",
                (StepStatus.FAILED.value, error, mission_id, step_id),
            )
            connection.execute(
                """UPDATE mission_steps SET status = ?, error = ?
                   WHERE mission_id = ? AND status IN (?, ?)""",
                (
                    StepStatus.CANCELLED.value, "Cancelled because another mission step failed.",
                    mission_id, StepStatus.PENDING.value, StepStatus.NEEDS_REVISION.value,
                ),
            )
            if running_others:
                connection.execute(
                    """UPDATE mission_steps SET status = ?, error = ?
                       WHERE mission_id = ? AND status = ?""",
                    (
                        StepStatus.NEEDS_RECONCILIATION.value,
                        "Another mission step failed while this external action was running; outcome is unknown.",
                        mission_id, StepStatus.RUNNING.value,
                    ),
                )
                next_status = MissionStatus.WAITING_RECONCILIATION
            else:
                next_status = MissionStatus.FAILED
            connection.execute(
                """UPDATE missions SET status = ?, lease_owner = NULL, lease_expires_at = NULL,
                   updated_at = ?, revision = revision + 1 WHERE id = ?""",
                (next_status.value, _timestamp(), mission_id),
            )
            self._event(
                connection, mission_id, "step.failed", instance_id,
                step_id=step_id, from_status=StepStatus.RUNNING.value,
                to_status=StepStatus.FAILED.value, payload={"error": error},
            )
            for other in running_others:
                self._event(
                    connection, mission_id, "step.outcome_unknown", instance_id,
                    step_id=other["id"], from_status=StepStatus.RUNNING.value,
                    to_status=StepStatus.NEEDS_RECONCILIATION.value,
                    payload={"reason": "Another mission step failed while this external action was running."},
                )
            event_type = "mission.failed_requires_reconciliation" if running_others else "mission.failed"
            self._event(
                connection, mission_id, event_type, instance_id,
                from_status=MissionStatus.RUNNING.value, to_status=next_status.value,
                payload={"error": error},
            )
        return self.get_mission(mission_id)

    def mark_outcome_unknown(self, mission_id: str, step_id: str, instance_id: str, reason: str) -> Mission:
        """Quarantine every in-flight step when a mission lease is relinquished."""
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 2_000:
            raise ValueError("reason must contain 1-2000 characters")
        with self.store.transaction() as connection:
            mission = connection.execute("SELECT * FROM missions WHERE id = ?", (mission_id,)).fetchone()
            if mission is None:
                raise MissionNotFoundError(mission_id)
            self._require_lease(mission, instance_id)
            step = connection.execute(
                "SELECT status FROM mission_steps WHERE mission_id = ? AND id = ?", (mission_id, step_id)
            ).fetchone()
            if step is None:
                raise MissionNotFoundError(f"{mission_id}/{step_id}")
            if step["status"] != StepStatus.RUNNING.value:
                raise MissionConflictError("only running steps can require reconciliation")

            running_steps = connection.execute(
                "SELECT id FROM mission_steps WHERE mission_id = ? AND status = ?",
                (mission_id, StepStatus.RUNNING.value),
            ).fetchall()
            for running_step in running_steps:
                step_reason = (
                    reason if running_step["id"] == step_id
                    else "Mission lease was relinquished while this parallel step was running; external outcome is unknown."
                )
                connection.execute(
                    "UPDATE mission_steps SET status = ?, error = ? WHERE mission_id = ? AND id = ?",
                    (StepStatus.NEEDS_RECONCILIATION.value, step_reason, mission_id, running_step["id"]),
                )
                self._event(
                    connection, mission_id, "step.outcome_unknown", instance_id,
                    step_id=running_step["id"],
                    from_status=StepStatus.RUNNING.value,
                    to_status=StepStatus.NEEDS_RECONCILIATION.value,
                    payload={"reason": step_reason},
                )
            connection.execute(
                """UPDATE missions SET status = ?, lease_owner = NULL, lease_expires_at = NULL,
                   updated_at = ?, revision = revision + 1 WHERE id = ?""",
                (MissionStatus.WAITING_RECONCILIATION.value, _timestamp(), mission_id),
            )
            self._event(
                connection, mission_id, "mission.waiting_reconciliation", instance_id,
                from_status=MissionStatus.RUNNING.value,
                to_status=MissionStatus.WAITING_RECONCILIATION.value,
                payload={"uncertain_steps": [item["id"] for item in running_steps]},
            )
        return self.get_mission(mission_id)

    def reconcile_step(
        self,
        mission_id: str,
        step_id: str,
        *,
        outcome: str,
        actor_id: str,
        result: object | None = None,
        explanation: str = "",
    ) -> Mission:
        """Record an explicit operator decision for an uncertain external effect."""
        if outcome not in {"completed", "failed"}:
            raise ValueError("outcome must be 'completed' or 'failed'; uncertain steps cannot be replayed here")
        result_json = _json_object(result, maximum=MAX_RESULT_BYTES, label="step result") if outcome == "completed" else None
        if not isinstance(actor_id, str) or not actor_id.strip() or len(actor_id) > 128:
            raise ValueError("actor_id must contain 1-128 characters")
        if not isinstance(explanation, str) or len(explanation) > 2_000:
            raise ValueError("explanation must be a string of at most 2000 characters")
        with self.store.transaction() as connection:
            mission = connection.execute("SELECT * FROM missions WHERE id = ?", (mission_id,)).fetchone()
            if mission is None:
                raise MissionNotFoundError(mission_id)
            if mission["status"] != MissionStatus.WAITING_RECONCILIATION.value:
                raise MissionConflictError("mission is not waiting for reconciliation")
            step = connection.execute(
                "SELECT status FROM mission_steps WHERE mission_id = ? AND id = ?", (mission_id, step_id)
            ).fetchone()
            if step is None:
                raise MissionNotFoundError(f"{mission_id}/{step_id}")
            if step["status"] != StepStatus.NEEDS_RECONCILIATION.value:
                raise MissionConflictError("step does not require reconciliation")
            step_status = StepStatus.COMPLETED if outcome == "completed" else StepStatus.FAILED
            connection.execute(
                """UPDATE mission_steps SET status = ?, result_json = ?, error = ?
                   WHERE mission_id = ? AND id = ?""",
                (step_status.value, result_json, explanation or None, mission_id, step_id),
            )
            if outcome == "failed":
                connection.execute(
                    """UPDATE mission_steps SET status = ? WHERE mission_id = ? AND status = ?""",
                    (StepStatus.CANCELLED.value, mission_id, StepStatus.PENDING.value),
                )

            uncertain_count = connection.execute(
                "SELECT COUNT(*) AS count FROM mission_steps WHERE mission_id = ? AND status = ?",
                (mission_id, StepStatus.NEEDS_RECONCILIATION.value),
            ).fetchone()["count"]
            failed_count = connection.execute(
                "SELECT COUNT(*) AS count FROM mission_steps WHERE mission_id = ? AND status = ?",
                (mission_id, StepStatus.FAILED.value),
            ).fetchone()["count"]

            if uncertain_count:
                mission_status = MissionStatus.WAITING_RECONCILIATION
            elif failed_count:
                mission_status = MissionStatus.FAILED
            else:
                remaining = connection.execute(
                    "SELECT COUNT(*) AS count FROM mission_steps WHERE mission_id = ? AND status NOT IN (?, ?)",
                    (mission_id, StepStatus.COMPLETED.value, StepStatus.CANCELLED.value),
                ).fetchone()["count"]
                mission_status = MissionStatus.PENDING if remaining else MissionStatus.COMPLETED

            connection.execute(
                """UPDATE missions SET status = ?, lease_owner = NULL, lease_expires_at = NULL,
                   updated_at = ?, revision = revision + 1 WHERE id = ?""",
                (mission_status.value, _timestamp(), mission_id),
            )
            self._event(
                connection, mission_id, "step.reconciled", actor_id,
                step_id=step_id,
                from_status=StepStatus.NEEDS_RECONCILIATION.value,
                to_status=step_status.value,
                payload={"outcome": outcome, "explanation": explanation},
            )
            if uncertain_count:
                self._event(
                    connection, mission_id, "mission.reconciliation_pending", actor_id,
                    from_status=MissionStatus.WAITING_RECONCILIATION.value,
                    to_status=MissionStatus.WAITING_RECONCILIATION.value,
                    payload={"remaining_uncertain_steps": uncertain_count},
                )
            elif mission_status is MissionStatus.FAILED:
                self._event(
                    connection, mission_id, "mission.failed", actor_id,
                    from_status=MissionStatus.WAITING_RECONCILIATION.value,
                    to_status=MissionStatus.FAILED.value,
                )
            elif mission_status is MissionStatus.COMPLETED:
                self._event(
                    connection, mission_id, "mission.completed", actor_id,
                    from_status=MissionStatus.WAITING_RECONCILIATION.value,
                    to_status=MissionStatus.COMPLETED.value,
                )
            else:
                self._event(
                    connection, mission_id, "mission.ready_to_resume", actor_id,
                    from_status=MissionStatus.WAITING_RECONCILIATION.value,
                    to_status=MissionStatus.PENDING.value,
                )
        return self.get_mission(mission_id)

    def mark_step_needs_revision(
        self, mission_id: str, step_id: str, instance_id: str, reason: str
    ) -> Mission:
        """Pause a failed verification step so the planner can replace it safely."""
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 2_000:
            raise ValueError("reason must contain 1-2000 characters")
        with self.store.transaction() as connection:
            mission = connection.execute("SELECT * FROM missions WHERE id = ?", (mission_id,)).fetchone()
            if mission is None:
                raise MissionNotFoundError(mission_id)
            self._require_lease(mission, instance_id)
            step = connection.execute(
                "SELECT status FROM mission_steps WHERE mission_id = ? AND id = ?", (mission_id, step_id)
            ).fetchone()
            if step is None:
                raise MissionNotFoundError(f"{mission_id}/{step_id}")
            if step["status"] != StepStatus.RUNNING.value:
                raise MissionConflictError("only running steps can be revised")
            connection.execute(
                "UPDATE mission_steps SET status = ?, error = ? WHERE mission_id = ? AND id = ?",
                (StepStatus.NEEDS_REVISION.value, reason, mission_id, step_id),
            )
            connection.execute(
                "UPDATE missions SET updated_at = ?, revision = revision + 1 WHERE id = ?",
                (_timestamp(), mission_id),
            )
            self._event(
                connection, mission_id, "step.needs_revision", instance_id,
                step_id=step_id, from_status=StepStatus.RUNNING.value,
                to_status=StepStatus.NEEDS_REVISION.value, payload={"reason": reason},
            )
        return self.get_mission(mission_id)

    def replace_pending_steps(
        self,
        mission_id: str,
        instance_id: str,
        steps: Sequence[MissionStepSpec],
    ) -> Mission:
        """Atomically replace pending plan work while preserving completed steps."""
        plan = tuple(steps)
        if not plan or len(plan) > MAX_STEPS:
            raise ValueError(f"a revised plan must contain between 1 and {MAX_STEPS} steps")
        ids = [step.id for step in plan]
        if len(ids) != len(set(ids)):
            raise ValueError("revised plan step ids must be unique")

        with self.store.transaction() as connection:
            mission = connection.execute("SELECT * FROM missions WHERE id = ?", (mission_id,)).fetchone()
            if mission is None:
                raise MissionNotFoundError(mission_id)
            self._require_lease(mission, instance_id)
            existing_rows = connection.execute(
                "SELECT * FROM mission_steps WHERE mission_id = ?", (mission_id,)
            ).fetchall()
            existing = {row["id"]: row for row in existing_rows}
            completed_ids = {
                row["id"] for row in existing_rows if row["status"] == StepStatus.COMPLETED.value
            }
            new_ids = set(ids)
            known_ids = new_ids | completed_ids
            for step in plan:
                if set(step.depends_on) - known_ids:
                    raise ValueError(f"revised step {step.id!r} has unknown dependencies")
                if step.id in step.depends_on:
                    raise ValueError(f"step {step.id!r} cannot depend on itself")
            remaining = set(ids)
            resolved = set(completed_ids)
            while remaining:
                ready = [
                    step.id for step in plan
                    if step.id in remaining and set(step.depends_on) <= resolved
                ]
                if not ready:
                    raise ValueError("revised plan dependencies contain a cycle")
                resolved.update(ready)
                remaining.difference_update(ready)

            for row in existing_rows:
                if row["id"] not in new_ids and row["status"] in {
                    StepStatus.PENDING.value, StepStatus.NEEDS_REVISION.value
                }:
                    connection.execute(
                        "UPDATE mission_steps SET status = ?, error = ? WHERE mission_id = ? AND id = ?",
                        (StepStatus.CANCELLED.value, "Removed by a verified plan revision.", mission_id, row["id"]),
                    )
                    self._event(
                        connection, mission_id, "step.removed_by_revision", instance_id,
                        step_id=row["id"], from_status=row["status"], to_status=StepStatus.CANCELLED.value,
                    )

            next_ordinal = max((row["ordinal"] for row in existing_rows), default=-1) + 1
            for step in plan:
                row = existing.get(step.id)
                if row is not None and row["status"] == StepStatus.COMPLETED.value:
                    continue
                if row is not None and row["status"] in {
                    StepStatus.RUNNING.value, StepStatus.NEEDS_RECONCILIATION.value,
                    StepStatus.FAILED.value,
                }:
                    raise MissionConflictError(
                        f"revised plan cannot overwrite step {step.id!r} in state {row['status']!r}"
                    )
                metadata_json = _json_object(
                    step.metadata, maximum=MAX_METADATA_BYTES, label="step metadata"
                )
                if row is None:
                    connection.execute(
                        """INSERT INTO mission_steps
                           (id, mission_id, ordinal, objective, prompt, depends_on_json,
                            replay_safe, status, metadata_json)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (
                            step.id, mission_id, next_ordinal, step.objective.strip(),
                            step.prompt.strip(), json.dumps(step.depends_on),
                            int(step.replay_safe), StepStatus.PENDING.value, metadata_json,
                        ),
                    )
                    next_ordinal += 1
                else:
                    connection.execute(
                        """UPDATE mission_steps SET objective = ?, prompt = ?, depends_on_json = ?,
                           replay_safe = ?, status = ?, result_json = NULL, error = NULL,
                           metadata_json = ? WHERE mission_id = ? AND id = ?""",
                        (
                            step.objective.strip(), step.prompt.strip(), json.dumps(step.depends_on),
                            int(step.replay_safe), StepStatus.PENDING.value, metadata_json,
                            mission_id, step.id,
                        ),
                    )
            connection.execute(
                "UPDATE missions SET updated_at = ?, revision = revision + 1 WHERE id = ?",
                (_timestamp(), mission_id),
            )
            self._event(
                connection, mission_id, "mission.plan_revised", instance_id,
                from_status=MissionStatus.RUNNING.value, to_status=MissionStatus.RUNNING.value,
                payload={"step_ids": ids},
            )
        return self.get_mission(mission_id)

    def fail_mission(self, mission_id: str, *, actor_id: str, reason: str) -> Mission:
        """Fail a mission without assuming that in-flight external actions stopped."""
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 2_000:
            raise ValueError("reason must contain 1-2000 characters")
        with self.store.transaction() as connection:
            mission = connection.execute("SELECT * FROM missions WHERE id = ?", (mission_id,)).fetchone()
            if mission is None:
                raise MissionNotFoundError(mission_id)
            status = MissionStatus(mission["status"])
            if status in _TERMINAL_MISSION_STATES:
                raise MissionConflictError(f"terminal mission cannot fail from {status.value!r}")
            running = connection.execute(
                "SELECT id FROM mission_steps WHERE mission_id = ? AND status = ?",
                (mission_id, StepStatus.RUNNING.value),
            ).fetchall()
            connection.execute(
                """UPDATE mission_steps SET status = ?, error = ?
                   WHERE mission_id = ? AND status IN (?, ?)""",
                (
                    StepStatus.CANCELLED.value, reason, mission_id,
                    StepStatus.PENDING.value, StepStatus.NEEDS_REVISION.value,
                ),
            )
            if running:
                connection.execute(
                    """UPDATE mission_steps SET status = ?, error = ?
                       WHERE mission_id = ? AND status = ?""",
                    (
                        StepStatus.NEEDS_RECONCILIATION.value, reason,
                        mission_id, StepStatus.RUNNING.value,
                    ),
                )
                next_status = MissionStatus.WAITING_RECONCILIATION
            else:
                next_status = MissionStatus.FAILED
            connection.execute(
                """UPDATE missions SET status = ?, lease_owner = NULL, lease_expires_at = NULL,
                   updated_at = ?, revision = revision + 1 WHERE id = ?""",
                (next_status.value, _timestamp(), mission_id),
            )
            self._event(
                connection, mission_id, "mission.failed" if not running else "mission.failed_requires_reconciliation",
                actor_id, from_status=status.value, to_status=next_status.value,
                payload={"reason": reason},
            )
        return self.get_mission(mission_id)

    def cancel_running_mission(self, mission_id: str, instance_id: str, *, actor_id: str) -> Mission:
        """Record the stop of a mission whose execution has already ended.

        Only the lease owner can call this. A capability step whose result was not
        recorded may have acted: it still requires reconciliation.
        """
        reason = "Arrêtée à la demande de l'utilisateur."
        with self.store.transaction() as connection:
            mission = connection.execute("SELECT * FROM missions WHERE id = ?", (mission_id,)).fetchone()
            if mission is None:
                raise MissionNotFoundError(mission_id)
            self._require_lease(mission, instance_id)
            uncertain = [
                row["id"]
                for row in connection.execute(
                    "SELECT id, metadata_json FROM mission_steps WHERE mission_id = ? AND status = ?",
                    (mission_id, StepStatus.RUNNING.value),
                ).fetchall()
                if json.loads(row["metadata_json"]).get("capability_id") is not None
            ]
            connection.executemany(
                "UPDATE mission_steps SET status = ?, error = ? WHERE mission_id = ? AND id = ?",
                [(StepStatus.NEEDS_RECONCILIATION.value, reason, mission_id, step_id) for step_id in uncertain],
            )
            connection.execute(
                """UPDATE mission_steps SET status = ?, error = ?
                   WHERE mission_id = ? AND status IN (?, ?, ?)""",
                (
                    StepStatus.CANCELLED.value, reason, mission_id,
                    StepStatus.RUNNING.value, StepStatus.PENDING.value, StepStatus.NEEDS_REVISION.value,
                ),
            )
            status = MissionStatus.WAITING_RECONCILIATION if uncertain else MissionStatus.CANCELLED
            connection.execute(
                """UPDATE missions SET status = ?, lease_owner = NULL, lease_expires_at = NULL,
                   updated_at = ?, revision = revision + 1 WHERE id = ?""",
                (status.value, _timestamp(), mission_id),
            )
            self._event(
                connection, mission_id,
                "mission.waiting_reconciliation" if uncertain else "mission.cancelled", actor_id,
                from_status=mission["status"], to_status=status.value, payload={"reason": reason},
            )
        return self.get_mission(mission_id)

    def cancel_mission(self, mission_id: str, *, actor_id: str) -> Mission:
        """Cancel pending work. An active mission is stopped by the request executing it."""
        with self.store.transaction() as connection:
            mission = connection.execute("SELECT * FROM missions WHERE id = ?", (mission_id,)).fetchone()
            if mission is None:
                raise MissionNotFoundError(mission_id)
            status = MissionStatus(mission["status"])
            if status is not MissionStatus.PENDING:
                raise MissionConflictError(
                    "only pending missions can be cancelled; this one is not running in this process"
                )
            connection.execute(
                "UPDATE mission_steps SET status = ? WHERE mission_id = ? AND status = ?",
                (StepStatus.CANCELLED.value, mission_id, StepStatus.PENDING.value),
            )
            connection.execute(
                """UPDATE missions SET status = ?, updated_at = ?, revision = revision + 1
                   WHERE id = ?""",
                (MissionStatus.CANCELLED.value, _timestamp(), mission_id),
            )
            self._event(
                connection, mission_id, "mission.cancelled", actor_id,
                from_status=status.value, to_status=MissionStatus.CANCELLED.value,
            )
        return self.get_mission(mission_id)

    def release_safe_lease(
        self, mission_id: str, instance_id: str, *, reason: str
    ) -> Mission:
        """Return safe in-flight work to pending when an explicit resume attempt stops.

        This is fail-closed: every running step must be replay_safe and must not
        describe a capability-backed operation. Uncertain work is never released.
        """
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 2_000:
            raise ValueError("reason must contain 1-2000 characters")
        with self.store.transaction() as connection:
            mission = connection.execute(
                "SELECT * FROM missions WHERE id = ?", (mission_id,)
            ).fetchone()
            if mission is None:
                raise MissionNotFoundError(mission_id)
            self._require_lease(mission, instance_id)
            running_steps = connection.execute(
                """SELECT id, replay_safe, metadata_json FROM mission_steps
                   WHERE mission_id = ? AND status = ?""",
                (mission_id, StepStatus.RUNNING.value),
            ).fetchall()
            unsafe = [
                step["id"]
                for step in running_steps
                if not bool(step["replay_safe"])
                or json.loads(step["metadata_json"]).get("capability_id") is not None
            ]
            if unsafe:
                raise MissionConflictError(
                    "cannot release a lease while uncertain or capability-backed steps are running"
                )
            safe_ids = [step["id"] for step in running_steps]
            for step_id in safe_ids:
                connection.execute(
                    """UPDATE mission_steps SET status = ?, error = ?
                       WHERE mission_id = ? AND id = ? AND status = ?""",
                    (
                        StepStatus.PENDING.value,
                        reason,
                        mission_id,
                        step_id,
                        StepStatus.RUNNING.value,
                    ),
                )
                self._event(
                    connection,
                    mission_id,
                    "step.requeued_after_resume_error",
                    instance_id,
                    step_id=step_id,
                    from_status=StepStatus.RUNNING.value,
                    to_status=StepStatus.PENDING.value,
                    payload={"reason": reason},
                )
            connection.execute(
                """UPDATE missions SET status = ?, lease_owner = NULL,
                   lease_expires_at = NULL, updated_at = ?, revision = revision + 1
                   WHERE id = ?""",
                (MissionStatus.PENDING.value, _timestamp(), mission_id),
            )
            self._event(
                connection,
                mission_id,
                "mission.resume_attempt_released",
                instance_id,
                from_status=MissionStatus.RUNNING.value,
                to_status=MissionStatus.PENDING.value,
                payload={"requeued_steps": safe_ids, "reason": reason},
            )
        return self.get_mission(mission_id)

    def recover_expired_leases(self) -> list[str]:
        """Recover expired mission leases using each step's explicit replay policy.

        Only steps explicitly marked replay_safe are returned to pending. Any
        in-flight step without that explicit guarantee is quarantined for
        reconciliation because its external effect may already have happened.
        This method changes durable state only; it never executes or replays work.
        """
        now = _now()
        recovered: list[str] = []
        with self.store.transaction() as connection:
            rows = connection.execute(
                """SELECT * FROM missions
                   WHERE status = ? AND (lease_expires_at IS NULL OR lease_expires_at <= ?)""",
                (MissionStatus.RUNNING.value, _timestamp(now)),
            ).fetchall()
            for mission in rows:
                running_steps = connection.execute(
                    """SELECT id, replay_safe FROM mission_steps
                       WHERE mission_id = ? AND status = ?""",
                    (mission["id"], StepStatus.RUNNING.value),
                ).fetchall()
                safe_ids = [step["id"] for step in running_steps if bool(step["replay_safe"])]
                uncertain_ids = [step["id"] for step in running_steps if not bool(step["replay_safe"])]
                for step_id in safe_ids:
                    connection.execute(
                        """UPDATE mission_steps SET status = ?, error = ?
                           WHERE mission_id = ? AND id = ? AND status = ?""",
                        (
                            StepStatus.PENDING.value,
                            "Lease expired; explicitly replay-safe step returned to pending.",
                            mission["id"],
                            step_id,
                            StepStatus.RUNNING.value,
                        ),
                    )
                    self._event(
                        connection,
                        mission["id"],
                        "step.recovered_replay_safe",
                        "mission-recovery",
                        step_id=step_id,
                        from_status=StepStatus.RUNNING.value,
                        to_status=StepStatus.PENDING.value,
                    )
                for step_id in uncertain_ids:
                    connection.execute(
                        """UPDATE mission_steps SET status = ?, error = ?
                           WHERE mission_id = ? AND id = ? AND status = ?""",
                        (
                            StepStatus.NEEDS_RECONCILIATION.value,
                            "Runtime lease expired while this step was running; external outcome is unknown.",
                            mission["id"],
                            step_id,
                            StepStatus.RUNNING.value,
                        ),
                    )
                    self._event(
                        connection,
                        mission["id"],
                        "step.outcome_unknown",
                        "mission-recovery",
                        step_id=step_id,
                        from_status=StepStatus.RUNNING.value,
                        to_status=StepStatus.NEEDS_RECONCILIATION.value,
                        payload={"reason": "Expired lease and replay_safe is false."},
                    )
                if uncertain_ids:
                    next_status = MissionStatus.WAITING_RECONCILIATION
                    event_type = "mission.recovery_requires_reconciliation"
                else:
                    next_status = MissionStatus.PENDING
                    event_type = "mission.recovered_pending"
                connection.execute(
                    """UPDATE missions SET status = ?, lease_owner = NULL, lease_expires_at = NULL,
                       updated_at = ?, revision = revision + 1 WHERE id = ?""",
                    (next_status.value, _timestamp(now), mission["id"]),
                )
                self._event(
                    connection,
                    mission["id"],
                    event_type,
                    "mission-recovery",
                    from_status=MissionStatus.RUNNING.value,
                    to_status=next_status.value,
                    payload={"replay_safe_steps": safe_ids, "uncertain_steps": uncertain_ids},
                )
                recovered.append(mission["id"])
        return recovered

    def close(self) -> None:
        self.store.close()


__all__ = [
    "Mission", "MissionConflictError", "MissionEvent", "MissionManager",
    "MissionNotFoundError", "MissionStatus", "MissionStep", "MissionStepSpec",
    "MissionStore", "StepStatus",
]
