"""SQLite-backed trace recorder for process- and restart-persistent spans."""

from __future__ import annotations

import json
import logging
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import RLock
from typing import Any

from .logging import redact_value
from .tracing import TraceContext, TraceRecorder, TraceSpan, TraceStatus


logger = logging.getLogger(__name__)


class SQLiteTraceRecorder(TraceRecorder):
    """Persist trace spans in SQLite while preserving the TraceRecorder contract."""

    def __init__(self, path: str | Path, *, retention_days: int | None = 90) -> None:
        super().__init__()
        if retention_days is not None and (
            isinstance(retention_days, bool)
            or not isinstance(retention_days, int)
            or retention_days < 1
        ):
            raise ValueError("retention_days must be a positive integer or None")
        self.retention_days = retention_days
        self.path = Path(path).expanduser().resolve()
        self._lock = RLock()
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self._connection() as connection:
                connection.execute("PRAGMA journal_mode = WAL")
                connection.execute(
                    """CREATE TABLE IF NOT EXISTS trace_spans (
                        trace_id TEXT NOT NULL,
                        span_id TEXT PRIMARY KEY,
                        parent_span_id TEXT,
                        operation TEXT NOT NULL,
                        component TEXT NOT NULL,
                        started_at TEXT NOT NULL,
                        ended_at TEXT,
                        status TEXT NOT NULL,
                        attributes_json TEXT NOT NULL,
                        events_json TEXT NOT NULL
                    )"""
                )
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS idx_trace_spans_trace ON trace_spans(trace_id, started_at, span_id)"
                )
            if os.name == "posix":
                os.chmod(self.path, 0o600)
            if self.retention_days is not None:
                self.prune_expired()
        except Exception:
            # Trace storage is optional telemetry; startup remains available.
            logger.exception("Unable to initialize trace storage; using process memory")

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
            connection.close()

    def prune_expired(self, *, now: datetime | None = None) -> int:
        """Delete spans older than the configured retention window."""
        if self.retention_days is None:
            return 0
        reference = now or datetime.now(timezone.utc)
        if reference.tzinfo is None:
            raise ValueError("now must be timezone-aware")
        cutoff = (reference - timedelta(days=self.retention_days)).isoformat()
        with self._lock, self._connection() as connection:
            cursor = connection.execute(
                "DELETE FROM trace_spans WHERE started_at < ?", (cutoff,)
            )
            return max(cursor.rowcount, 0)

    def record(self, span: TraceSpan) -> TraceSpan:
        if not isinstance(span, TraceSpan):
            raise TypeError("span must be a TraceSpan")
        attributes = json.dumps(
            redact_value(dict(span.attributes)),
            ensure_ascii=False,
            sort_keys=True,
            default=str,
        )
        events = json.dumps(list(span.events), ensure_ascii=False)
        try:
            with self._lock, self._connection() as connection:
                connection.execute(
                    """INSERT INTO trace_spans
                    (trace_id, span_id, parent_span_id, operation, component,
                     started_at, ended_at, status, attributes_json, events_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        span.context.trace_id,
                        span.context.span_id,
                        span.context.parent_span_id,
                        span.operation,
                        span.component,
                        span.started_at.isoformat(),
                        span.ended_at.isoformat() if span.ended_at else None,
                        span.status.value,
                        attributes,
                        events,
                    ),
                )
        except Exception:
            # Telemetry is best-effort: keep the span in memory and let the
            # orchestration continue, while making the persistence failure visible.
            logger.exception("Unable to persist trace span; retained in process memory")
            super().record(span)
        return span

    def spans(self, trace_id: str | None = None) -> tuple[TraceSpan, ...]:
        query = "SELECT * FROM trace_spans"
        values: tuple[str, ...] = ()
        if trace_id is not None:
            query += " WHERE trace_id = ?"
            values = (trace_id,)
        query += " ORDER BY started_at, span_id"
        try:
            with self._connection() as connection:
                rows = connection.execute(query, values).fetchall()
            persisted = tuple(
                TraceSpan(
                    context=TraceContext(
                        trace_id=row["trace_id"],
                        span_id=row["span_id"],
                        parent_span_id=row["parent_span_id"],
                    ),
                    operation=row["operation"],
                    component=row["component"],
                    started_at=datetime.fromisoformat(row["started_at"]),
                    ended_at=datetime.fromisoformat(row["ended_at"]) if row["ended_at"] else None,
                    status=TraceStatus(row["status"]),
                    attributes=json.loads(row["attributes_json"]),
                    events=tuple(json.loads(row["events_json"])),
                )
                for row in rows
            )
        except Exception:
            logger.exception("Unable to read persisted trace spans; returning in-memory spans")
            persisted = ()
        local = super().spans(trace_id)
        by_id = {span.context.span_id: span for span in persisted}
        by_id.update({span.context.span_id: span for span in local})
        return tuple(sorted(by_id.values(), key=lambda span: (span.started_at, span.context.span_id)))

    def clear(self) -> None:
        with self._lock, self._connection() as connection:
            connection.execute("DELETE FROM trace_spans")
        super().clear()


__all__ = ["SQLiteTraceRecorder"]
