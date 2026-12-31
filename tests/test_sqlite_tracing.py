from __future__ import annotations

import tempfile
import unittest
from unittest.mock import patch
from datetime import datetime, timedelta, timezone
from pathlib import Path

from jarvis.observability import SQLiteTraceRecorder, TraceContext, TraceSpan, TraceStatus


class SQLiteTraceRecorderTests(unittest.TestCase):
    def test_spans_survive_recorder_recreation_and_filter_by_trace(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "traces.sqlite3"
            first = SQLiteTraceRecorder(path)
            started = datetime.now(timezone.utc)
            span = TraceSpan(
                context=TraceContext.new(trace_id="trace-persistent"),
                operation="orchestrate",
                component="orchestrator",
                started_at=started,
                ended_at=started + timedelta(seconds=1),
                status=TraceStatus.OK,
                attributes={"task_id": "task-1"},
                events=("started", "completed"),
            )
            first.record(span)

            second = SQLiteTraceRecorder(path)
            spans = second.spans("trace-persistent")
            missing = second.spans("missing-trace")

        self.assertEqual(len(spans), 1)
        self.assertEqual(spans[0].context.span_id, span.context.span_id)
        self.assertEqual(spans[0].duration_seconds, 1)
        self.assertEqual(spans[0].attributes["task_id"], "task-1")
        self.assertEqual(spans[0].events, ("started", "completed"))
        self.assertEqual(missing, ())

    def test_sensitive_trace_attributes_are_redacted_before_persistence(self):
        with tempfile.TemporaryDirectory() as directory:
            recorder = SQLiteTraceRecorder(Path(directory) / "traces.sqlite3")
            span = TraceSpan(
                context=TraceContext.new(trace_id="trace-secret"),
                operation="provider.call",
                component="runtime",
                started_at=datetime.now(timezone.utc),
                status=TraceStatus.ERROR,
                attributes={
                    "api_key": "do-not-store",
                    "diagnostic": "Authorization: Bearer do-not-store-either",
                },
            )
            recorder.record(span)
            stored = recorder.spans("trace-secret")[0]

        self.assertEqual(stored.attributes["api_key"], "[REDACTED]")
        self.assertNotIn("do-not-store-either", stored.attributes["diagnostic"])


    def test_expired_spans_are_pruned_using_configured_retention(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "traces.sqlite3"
            initial = SQLiteTraceRecorder(path, retention_days=None)
            now = datetime.now(timezone.utc)
            expired = TraceSpan(
                context=TraceContext.new(trace_id="trace-expired"),
                operation="old.operation",
                component="runtime",
                started_at=now - timedelta(days=40),
                status=TraceStatus.OK,
            )
            retained = TraceSpan(
                context=TraceContext.new(trace_id="trace-retained"),
                operation="recent.operation",
                component="runtime",
                started_at=now - timedelta(days=10),
                status=TraceStatus.OK,
            )
            initial.record(expired)
            initial.record(retained)

            recorder = SQLiteTraceRecorder(path, retention_days=30)

            self.assertEqual(recorder.spans("trace-expired"), ())
            self.assertEqual(len(recorder.spans("trace-retained")), 1)

    def test_retention_rejects_invalid_values(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                SQLiteTraceRecorder(Path(directory) / "traces.sqlite3", retention_days=0)

    def test_trace_storage_failure_falls_back_to_memory(self):
        with tempfile.TemporaryDirectory() as directory:
            recorder = SQLiteTraceRecorder(Path(directory) / "traces.sqlite3")
            span = TraceSpan(
                context=TraceContext.new(trace_id="trace-memory-fallback"),
                operation="fallback.operation",
                component="runtime",
                started_at=datetime.now(timezone.utc),
                status=TraceStatus.ERROR,
            )

            with patch.object(recorder, "_connection", side_effect=OSError("disk unavailable")):
                recorder.record(span)
                stored = recorder.spans("trace-memory-fallback")

        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0].context.span_id, span.context.span_id)

if __name__ == "__main__":
    unittest.main()
