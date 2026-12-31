"""SQLite-backed trace recorder for process- and restart-persistent spans."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from threading import RLock
from typing import Any

from .logging import redact_value
from .tracing import TraceContext, TraceRecorder, TraceSpan, TraceStatus


class SQLiteTraceRecorder(TraceRecorder):
    """Persist trace spans in SQLite while preserving the TraceRecorder contract."""

    def __init__(self, path: str | Path) -> None:
        super().__init__()
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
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
        return span

    def spans(self, trace_id: str | None = None) -> tuple[TraceSpan, ...]:
        query = "SELECT * FROM trace_spans"
        values: tuple[str, ...] = ()
        if trace_id is not None:
            query += " WHERE trace_id = ?"
            values = (trace_id,)
        query += " ORDER BY started_at, span_id"
        with self._connection() as connection:
            rows = connection.execute(query, values).fetchall()
        return tuple(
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

    def clear(self) -> None:
        with self._lock, self._connection() as connection:
            connection.execute("DELETE FROM trace_spans")
        super().clear()


__all__ = ["SQLiteTraceRecorder"]
