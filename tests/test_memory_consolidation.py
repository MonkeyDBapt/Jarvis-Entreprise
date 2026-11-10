from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from jarvis.interfaces.ui import render, static_asset
from jarvis.memory import (
    OperationalMemory,
    SQLiteMemoryRetriever,
    SQLiteMemoryStore,
    UserContextMemory,
)


class MemoryConsolidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.path = Path(self.tempdir.name) / "memory.sqlite3"
        self.store = SQLiteMemoryStore(self.path)
        self.retriever = SQLiteMemoryRetriever(self.path)
        self.memory = OperationalMemory(self.store, self.retriever)

    def tearDown(self) -> None:
        try:
            self.retriever.close()
        except sqlite3.ProgrammingError:
            pass
        try:
            self.store.close()
        except sqlite3.ProgrammingError:
            pass
        self.tempdir.cleanup()

    def test_exchange_without_session_is_not_persisted(self) -> None:
        self.memory.remember_exchange(None, "message privé", "réponse")
        self.assertEqual(self.store.count(), 0)
        self.assertEqual(self.memory.build_context(None, "message"), "")
        self.assertEqual(self.memory.session_history(None), [])

    def test_sessions_are_isolated(self) -> None:
        self.memory.remember_exchange("session-a", "mot secret alpha", "réponse alpha")
        self.memory.remember_exchange("session-b", "mot secret beta", "réponse beta")
        context_a = self.memory.build_context("session-a", "alpha")
        context_b = self.memory.build_context("session-b", "beta")
        self.assertIn("alpha", context_a)
        self.assertNotIn("beta", context_a)
        self.assertIn("beta", context_b)
        self.assertNotIn("alpha", context_b)

    def test_user_context_close_releases_sqlite_connections(self) -> None:
        context_store = SQLiteMemoryStore(self.path)
        context_retriever = SQLiteMemoryRetriever(self.path)
        context = UserContextMemory(context_store, context_retriever)
        context.close()
        with self.assertRaises(sqlite3.ProgrammingError):
            context_store.count()
        with self.assertRaises(sqlite3.ProgrammingError):
            context_retriever.search("anything")

    def test_session_restore_splits_actual_newline_separator(self) -> None:
        html = render()
        app_js = static_asset("js/app.js")[1].decode("utf-8")
        self.assertIn('type="module" src="/static/js/app.js"', html)
        self.assertIn('.split("\\nJARVIS: ")', app_js)



if __name__ == "__main__":
    unittest.main()
