"""SQLite-backed audit recorder for process-persistent governance events."""

from __future__ import annotations

import json
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any

from .audit import AuditEvent, AuditEventType


_SENSITIVE_KEYS = ("secret", "token", "password", "credential", "authorization", "api_key", "access_key")
_SECRET_ASSIGNMENT = re.compile(
    r"(?i)(\b(?:access[_-]?(?:token|key)|refresh[_-]?token|api[_-]?(?:token|key)|token|credential|secret|password|authorization)\b\s*[:=]\s*)(?:Bearer\s+)?([^\s,;&]+)"
)


def _redact_text(value: str) -> str:
    return _SECRET_ASSIGNMENT.sub(r"\1[REDACTED]", value)


def _redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            str(key): ("[REDACTED]" if any(part in str(key).lower() for part in _SENSITIVE_KEYS) else _redact(item))
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_redact(item) for item in value]
    if isinstance(value, str):
        return _redact_text(value)
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return f"<{type(value).__name__}>"


class SQLiteAuditRecorder:
    """Durable implementation of the AuditRecorder contract.

    Metadata is recursively redacted before persistence; event payloads and
    tool arguments are intentionally not accepted by this recorder contract.
    """

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        with self._connection() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute(
                """CREATE TABLE IF NOT EXISTS audit_events (
                    event_id TEXT PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    action TEXT NOT NULL,
                    component TEXT NOT NULL,
                    actor_id TEXT,
                    agent_id TEXT,
                    task_id TEXT,
                    correlation_id TEXT,
                    trace_id TEXT,
                    outcome TEXT,
                    reason TEXT,
                    metadata_json TEXT NOT NULL
                )"""
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_audit_events_time ON audit_events(timestamp, event_id)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_audit_events_correlation ON audit_events(correlation_id, trace_id)"
            )
        self._secure_file_permissions()

    def _secure_file_permissions(self) -> None:
        """Restrict the audit database and SQLite WAL sidecars on POSIX."""
        if os.name != "posix":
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

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 30000")
        return connection

    @contextmanager
    def _connection(self):
        connection = self._connect()
        try:
            yield connection
        finally:
            try:
                self._secure_file_permissions()
            finally:
                connection.close()

    def record(self, event: AuditEvent) -> AuditEvent:
        if not isinstance(event, AuditEvent):
            raise TypeError("event must be an AuditEvent")
        metadata = json.dumps(
            _redact(dict(event.metadata)), ensure_ascii=False, sort_keys=True
        )
        with self._lock, self._connection() as connection:
            connection.execute(
                """INSERT INTO audit_events
                (event_id, timestamp, event_type, action, component, actor_id,
                 agent_id, task_id, correlation_id, trace_id, outcome, reason, metadata_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    event.event_id,
                    event.timestamp.astimezone(timezone.utc).isoformat(),
                    event.event_type.value,
                    event.action,
                    event.component,
                    event.actor_id,
                    event.agent_id,
                    event.task_id,
                    event.correlation_id,
                    event.trace_id,
                    event.outcome,
                    _redact_text(event.reason) if event.reason is not None else None,
                    metadata,
                ),
            )
        return event

    def events(
        self,
        *,
        event_type: AuditEventType | None = None,
        correlation_id: str | None = None,
        trace_id: str | None = None,
    ) -> tuple[AuditEvent, ...]:
        clauses: list[str] = []
        values: list[str] = []
        if event_type is not None:
            clauses.append("event_type = ?")
            values.append(event_type.value)
        if correlation_id is not None:
            clauses.append("correlation_id = ?")
            values.append(correlation_id)
        if trace_id is not None:
            clauses.append("trace_id = ?")
            values.append(trace_id)
        query = "SELECT * FROM audit_events"
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY timestamp, event_id"
        with self._connection() as connection:
            rows = connection.execute(query, values).fetchall()
        return tuple(
            AuditEvent(
                event_id=row["event_id"],
                timestamp=datetime.fromisoformat(row["timestamp"]),
                event_type=AuditEventType(row["event_type"]),
                action=row["action"],
                component=row["component"],
                actor_id=row["actor_id"],
                agent_id=row["agent_id"],
                task_id=row["task_id"],
                correlation_id=row["correlation_id"],
                trace_id=row["trace_id"],
                outcome=row["outcome"],
                reason=row["reason"],
                metadata=json.loads(row["metadata_json"]),
            )
            for row in rows
        )

    def clear(self) -> None:
        with self._lock, self._connection() as connection:
            connection.execute("DELETE FROM audit_events")


__all__ = ["SQLiteAuditRecorder"]
