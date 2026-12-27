from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis.interfaces.ui_preferences import load_preferences, save_preferences


class UiPreferencesTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        patcher = patch.dict(os.environ, {"JARVIS_DATA_DIR": folder.name})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_choices_of_the_browser_are_found_again(self) -> None:
        self.assertEqual(load_preferences(), {})
        save_preferences({"jarvis-theme": "light", "jarvis-voice": "homme-2"})
        self.assertEqual(load_preferences(), {"jarvis-theme": "light", "jarvis-voice": "homme-2"})

    def test_anything_else_is_refused_and_keeps_the_previous_choices(self) -> None:
        save_preferences({"jarvis-theme": "light"})
        for values in (None, [], {"other": "x"}, {"jarvis-theme": 1}, {f"valko-{'a' * n}": "" for n in range(1, 40)}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                save_preferences(values)
        self.assertEqual(load_preferences(), {"jarvis-theme": "light"})

    def test_an_unreadable_file_is_ignored(self) -> None:
        (self.folder / "ui-preferences.json").write_text("{", encoding="utf-8")
        self.assertEqual(load_preferences(), {})


if __name__ == "__main__":
    unittest.main()
