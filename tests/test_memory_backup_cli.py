from __future__ import annotations

import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path

from jarvis.core.memory import Memory, MemoryType
from jarvis.memory.backup_cli import create_backup, restore_backup
from jarvis.memory.sqlite_store import SQLiteMemoryStore


class MemoryBackupCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)
        self.database = self.root / "memory.sqlite3"
        self.store = SQLiteMemoryStore(self.database)

    def tearDown(self) -> None:
        self.store.close()
        self.tempdir.cleanup()

    def _save(self, memory_id: str, content: str) -> None:
        self.store.save(Memory(
            id=memory_id,
            content=content,
            memory_type=MemoryType.LONG_TERM,
            scope="user:test",
            metadata={"context_domain": "user", "user_id": "test", "created_at": "2026-01-01T00:00:00Z"},
        ))

    def test_backup_is_integrity_checked_and_does_not_change_source(self) -> None:
        self._save("memory-before", "before backup")
        backup = self.root / "backups" / "snapshot.sqlite3"

        result = create_backup(self.database, backup)

        self.assertEqual(result, backup.resolve())
        self.assertTrue(backup.is_file())
        self.assertEqual(self.store.get("memory-before").content, "before backup")
        with closing(sqlite3.connect(str(backup))) as connection:
            self.assertEqual(connection.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(connection.execute("SELECT content FROM memories").fetchone()[0], "before backup")

    def test_restore_preserves_pre_restore_snapshot_and_restores_backup(self) -> None:
        self._save("memory-before", "before restore")
        backup = create_backup(self.database, self.root / "snapshot.sqlite3")
        self._save("memory-after", "after backup")
        # A live JARVIS process must be stopped before restoring; close the test handle too.
        self.store.close()

        pre_restore = restore_backup(backup, self.database, confirm=True)
        self.store = SQLiteMemoryStore(self.database)

        self.assertIsNotNone(pre_restore)
        assert pre_restore is not None
        self.assertTrue(pre_restore.is_file())
        self.assertIsNotNone(self.store.get("memory-before"))
        self.assertIsNone(self.store.get("memory-after"))
        with closing(sqlite3.connect(str(pre_restore))) as connection:
            contents = {row[0] for row in connection.execute("SELECT content FROM memories")}
        self.assertEqual(contents, {"before restore", "after backup"})

    def test_restore_requires_explicit_confirmation(self) -> None:
        self._save("memory-before", "before restore")
        backup = create_backup(self.database, self.root / "snapshot.sqlite3")
        with self.assertRaises(PermissionError):
            restore_backup(backup, self.database, confirm=False)
        self.assertIsNotNone(self.store.get("memory-before"))

    def test_backup_refuses_overwrite_without_explicit_option(self) -> None:
        self._save("memory-before", "before backup")
        backup = create_backup(self.database, self.root / "snapshot.sqlite3")
        self._save("memory-after", "after backup")
        with self.assertRaises(FileExistsError):
            create_backup(self.database, backup)
        with closing(sqlite3.connect(str(backup))) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM memories").fetchone()[0], 1)

    def test_valid_backup_can_repair_a_corrupt_current_database(self) -> None:
        self._save("memory-before", "known good data")
        backup = create_backup(self.database, self.root / "snapshot.sqlite3")
        corrupt_target = self.root / "corrupt-current.sqlite3"
        corrupt_target.write_text("not a sqlite database", encoding="utf-8")

        pre_restore = restore_backup(backup, corrupt_target, confirm=True)

        self.assertIsNotNone(pre_restore)
        assert pre_restore is not None
        self.assertEqual(pre_restore.read_text(encoding="utf-8"), "not a sqlite database")
        restored_store = SQLiteMemoryStore(corrupt_target)
        try:
            self.assertEqual(restored_store.get("memory-before").content, "known good data")
        finally:
            restored_store.close()

    def test_invalid_database_is_not_restored(self) -> None:
        invalid = self.root / "invalid.sqlite3"
        invalid.write_text("not a sqlite database", encoding="utf-8")
        with self.assertRaises((ValueError, sqlite3.Error)):
            restore_backup(invalid, self.database, confirm=True)
        self.assertEqual(self.store.count(), 0)


if __name__ == "__main__":
    unittest.main()
