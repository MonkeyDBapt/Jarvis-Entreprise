from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from jarvis.core.memory import Memory, MemoryType
from jarvis.memory.sqlite_retriever import SQLiteMemoryRetriever
from jarvis.memory.sqlite_store import SQLiteMemoryStore
from jarvis.memory.text_repair import repair_mojibake

CORRECT = "Le système est prêt à l'été : « contrôle » – cœur, 10 €, ÀÉÊÎÔÛÇ, 🙂 où ça ?"


def broken(text: str) -> str:
    return "".join(
        bytes([value]).decode("cp1252", errors="ignore") or chr(value) for value in text.encode("utf-8")
    )


class TextRepairTests(unittest.TestCase):
    def test_broken_text_is_restored(self) -> None:
        self.assertIn("systÃ¨me", broken(CORRECT))
        self.assertEqual(repair_mojibake(broken(CORRECT)), CORRECT)

    def test_correct_text_is_unchanged(self) -> None:
        for text in (CORRECT, "Âge, pâte, château, NÃO, São, Åse, ÂGÉ, Ã la fin", "plain"):
            self.assertEqual(repair_mojibake(text), text)

    def test_only_broken_parts_of_a_mixed_text_change(self) -> None:
        self.assertEqual(repair_mojibake("été puis systÃ¨me"), "été puis système")

    def test_saved_conversations_and_recalled_memories_are_repaired(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "memory.db")
            store, retriever = SQLiteMemoryStore(path), SQLiteMemoryRetriever(path)
            try:
                store.save(Memory("1", broken("Le système est prêt"), MemoryType.SHORT_TERM, scope="s"))
                self.assertEqual(store.list_scope("s")[0].content, "Le système est prêt")
                self.assertEqual(retriever.search("système")[0].memory.content, "Le système est prêt")
            finally:
                retriever.close()
                store.close()


if __name__ == "__main__":
    unittest.main()
