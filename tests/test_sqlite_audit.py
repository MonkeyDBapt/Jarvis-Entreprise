from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from jarvis.observability import AuditEvent, AuditEventType, SQLiteAuditRecorder


class SQLiteAuditRecorderTests(unittest.TestCase):
    def test_events_survive_recorder_recreation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "audit.sqlite3"
            first = SQLiteAuditRecorder(path)
            event = AuditEvent.new(
                AuditEventType.FAILED,
                "model_call",
                "runtime",
                correlation_id="corr-persistent",
                reason="provider failed",
                metadata={"provider": "local"},
            )
            first.record(event)

            second = SQLiteAuditRecorder(path)
            events = second.events(correlation_id="corr-persistent")

        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].event_id, event.event_id)
        self.assertEqual(events[0].reason, "provider failed")
        self.assertEqual(events[0].metadata["provider"], "local")

    def test_free_text_and_nested_metadata_are_redacted_before_persistence(self):
        with tempfile.TemporaryDirectory() as directory:
            recorder = SQLiteAuditRecorder(Path(directory) / "audit.sqlite3")
            event = AuditEvent.new(
                AuditEventType.FAILED,
                "provider_call",
                "runtime",
                reason="request failed: api_key=do-not-store",
                metadata={
                    "nested": [
                        {"authorization": "Bearer do-not-store-either"},
                        {"detail": "password=still-secret"},
                    ]
                },
            )
            recorder.record(event)
            stored = recorder.events()[0]

        self.assertNotIn("do-not-store", stored.reason)
        self.assertEqual(stored.metadata["nested"][0]["authorization"], "[REDACTED]")
        self.assertNotIn("still-secret", stored.metadata["nested"][1]["detail"])


if __name__ == "__main__":
    unittest.main()
