import tempfile
import unittest
from pathlib import Path

from jarvis.memory import SQLiteMemoryRetriever, SQLiteMemoryStore, UserContextCategory, UserContextItem, UserContextMemory


class UserContextMemoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        path = Path(self.tempdir.name) / "memory.sqlite3"
        self.store = SQLiteMemoryStore(path)
        self.retriever = SQLiteMemoryRetriever(path)
        self.memory = UserContextMemory(self.store, self.retriever)

    def tearDown(self) -> None:
        self.retriever.close()
        self.store.close()
        self.tempdir.cleanup()

    def test_context_is_scoped_to_user_and_project(self) -> None:
        self.memory.remember(UserContextItem("Python", UserContextCategory.PREFERENCE, "user-1", project_id="p1"))
        self.memory.remember(UserContextItem("Réponses courtes", UserContextCategory.PREFERENCE, "user-1"))
        self.memory.remember(UserContextItem("Minecraft", UserContextCategory.PROJECT, "user-2", project_id="p1"))
        self.assertEqual([m.content for m in self.memory.search("Python", user_id="user-1", project_id="p1")], ["Python"])
        self.assertEqual(self.memory.search("Python", user_id="user-2", project_id="p1"), [])
        self.assertEqual(self.memory.search("Python", user_id="user-1", project_id="p2"), [])
        self.assertEqual([m.content for m in self.memory.search("Réponses", user_id="user-1", project_id="p2")], ["Réponses courtes"])

    def test_categories_and_context_are_explicit(self) -> None:
        self.memory.remember(UserContextItem("Préfère les réponses courtes", UserContextCategory.PREFERENCE, "user-1"))
        self.memory.remember(UserContextItem("Projet JARVIS", UserContextCategory.PROJECT, "user-1"))
        results = self.memory.search("Projet", user_id="user-1", categories=[UserContextCategory.PROJECT])
        self.assertEqual([m.metadata["category"] for m in results], ["project"])

    def test_sensitive_context_requires_explicit_permission(self) -> None:
        item = UserContextItem("donnée sensible", UserContextCategory.PROFILE, "user-1", sensitive=True)
        with self.assertRaises(PermissionError):
            self.memory.remember(item)
        self.memory.remember(item, allow_sensitive=True)

    def test_sensitive_context_is_not_retrieved_without_explicit_permission(self) -> None:
        item = UserContextItem("secret context", UserContextCategory.PROFILE, "user-1", sensitive=True)
        self.memory.remember(item, allow_sensitive=True)
        self.assertEqual(self.memory.search("secret", user_id="user-1"), [])
        self.assertEqual([m.content for m in self.memory.search("secret", user_id="user-1", allow_sensitive=True)], ["secret context"])
        self.assertEqual(self.memory.build_context("secret", user_id="user-1"), "")
        self.assertEqual(self.memory.build_context("secret", user_id="user-1", allow_sensitive=True), "[profile] secret context")

    def test_user_can_forget_only_own_context(self) -> None:
        memory = self.memory.remember(UserContextItem("préférence", UserContextCategory.PREFERENCE, "user-1"))
        with self.assertRaises(PermissionError):
            self.memory.forget(memory.id, user_id="user-2")
        self.assertTrue(self.memory.forget(memory.id, user_id="user-1"))
        self.assertIsNone(self.store.get(memory.id))

    def test_context_is_bounded(self) -> None:
        self.memory.remember(UserContextItem("A" * 100, UserContextCategory.PROFILE, "user-1"))
        self.assertLessEqual(len(self.memory.build_context("A", user_id="user-1", max_characters=20)), 20)


if __name__ == "__main__":
    unittest.main()
