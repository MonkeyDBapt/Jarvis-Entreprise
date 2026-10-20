from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from jarvis.core.memory import Memory, MemoryType
from jarvis.memory.retention_cli import main
from jarvis.memory.lifecycle import expiration_metadata
from jarvis.memory.sqlite_store import SQLiteMemoryStore


class MemoryRetentionCliTests(unittest.TestCase):
    def test_inspect_does_not_delete_and_purge_requires_confirmation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "memory.sqlite3"
            store = SQLiteMemoryStore(database)
            store.save(Memory(
                id="active",
                content="keep this",
                memory_type=MemoryType.LONG_TERM,
                scope="user:user-1",
            ))
            store.save(Memory(
                id="expired",
                content="remove this only after confirmation",
                memory_type=MemoryType.LONG_TERM,
                scope="user:user-1",
                metadata=expiration_metadata(datetime.now(timezone.utc) - timedelta(days=1)),
            ))
            store.close()

            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(main(["--database", str(database), "inspect"]), 0)
            self.assertIn("Entrées expirées : 1", output.getvalue())

            output = io.StringIO()
            errors = io.StringIO()
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                self.assertEqual(main(["--database", str(database), "purge"]), 1)
            self.assertIn("--confirm", errors.getvalue())

            store = SQLiteMemoryStore(database)
            self.assertEqual(store.count(), 2)
            store.close()

            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(main(["--database", str(database), "purge", "--confirm"]), 0)
            self.assertIn("Entrées expirées supprimées : 1", output.getvalue())

            store = SQLiteMemoryStore(database)
            self.assertEqual(store.count(), 1)
            self.assertIsNotNone(store.get("active"))
            self.assertIsNone(store.get("expired"))
            store.close()

    def test_missing_database_is_not_created(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "missing.sqlite3"
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(main(["--database", str(database), "inspect"]), 0)
            self.assertFalse(database.exists())
            self.assertIn("Aucun fichier n'a été créé", output.getvalue())


if __name__ == "__main__":
    unittest.main()
