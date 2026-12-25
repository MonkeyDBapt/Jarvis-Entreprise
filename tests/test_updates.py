from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError

from jarvis import __version__
from jarvis.runtime import updates

CHANGELOG = "# Journal\n\n## 0.10.0\n\n- Dix\n\n### Détail\n\n- Encore\n\n## 0.9.0\r\n\r\n- Neuf\n\n## 0.8.0\n\n- Huit\n"


class UpdateTests(unittest.TestCase):
    def _check(self, installed: str, changelog: str = CHANGELOG) -> dict[str, object]:
        with (
            patch.object(updates, "__version__", installed),
            patch.object(updates, "_download_changelog", return_value=changelog),
        ):
            return updates.check_for_updates()

    def test_versions_are_compared_as_numbers(self) -> None:
        result = self._check("0.9.0")
        self.assertTrue(result["available"])
        self.assertEqual(result["latest"], "0.10.0")
        self.assertEqual(result["changes"], [{"version": "0.10.0", "notes": "- Dix\n\n### Détail\n\n- Encore"}])

    def test_every_missed_version_is_listed_newest_first(self) -> None:
        self.assertEqual([item["version"] for item in self._check("0.8.0")["changes"]], ["0.10.0", "0.9.0"])

    def test_same_or_newer_copy_is_up_to_date(self) -> None:
        self.assertFalse(self._check("0.10.0")["available"])
        self.assertFalse(self._check("0.11.0")["available"])

    def test_failures_are_readable(self) -> None:
        with patch.object(updates, "urlopen", side_effect=URLError("interne")):
            with self.assertRaisesRegex(updates.UpdateCheckError, "connexion Internet"):
                updates.check_for_updates()
        with self.assertRaisesRegex(updates.UpdateCheckError, "illisible"):
            self._check("0.9.0", "404")

    def test_commands_are_given_only_to_git_copies(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(updates._install_steps(Path(directory)), [])
            Path(directory, ".git").mkdir()
            steps = updates._install_steps(Path(directory))
            self.assertIn(updates.WINDOWS_UPDATE if os.name == "nt" else "git pull", steps)

    def test_the_windows_command_can_be_piped_to_iex(self) -> None:
        script = Path(__file__).resolve().parents[1] / "scripts" / "install.ps1"
        self.assertIn("/main/scripts/install.ps1 | iex", updates.WINDOWS_UPDATE)
        # "irm" keeps a byte order mark, and "iex" then fails on the first line.
        self.assertFalse(script.read_bytes().startswith(b"\xef\xbb\xbf"))

    def test_the_changelog_starts_with_the_current_version(self) -> None:
        text = Path(__file__).resolve().parents[1].joinpath("CHANGELOG.md").read_text(encoding="utf-8")
        self.assertEqual(updates._releases(text)[0][0], tuple(map(int, __version__.split("."))))


if __name__ == "__main__":
    unittest.main()
