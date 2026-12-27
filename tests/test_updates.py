from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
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

    def _official_copy(self, directory: str) -> Path:
        root = Path(directory).resolve()
        (root / ".git").mkdir()
        (root / "scripts").mkdir()
        (root / "scripts" / "update.ps1").touch()
        return root

    def test_only_the_official_windows_copy_can_replace_itself(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._official_copy(directory)
            # Creating a Path needs the real "os.name": only the module under test sees Windows.
            with patch.object(updates, "os", SimpleNamespace(name="nt")), patch.object(updates.sys, "prefix", str(root / ".venv")):
                self.assertTrue(updates.can_install(root, 8080))
                self.assertFalse(updates.can_install(root, 9000))
                with patch.object(updates.sys, "prefix", str(root / "other")):
                    self.assertFalse(updates.can_install(root, 8080))
                (root / ".git").rmdir()
                self.assertFalse(updates.can_install(root, 8080))

    def test_the_update_runs_only_the_script_of_this_copy(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._official_copy(directory)
            with (
                patch.dict(os.environ, {"JARVIS_DATA_DIR": directory}),
                patch.object(updates, "ROOT", root),
                patch.object(updates, "_process", None),
                patch.object(updates, "can_install", return_value=True),
                patch.object(updates.shutil, "which", side_effect=lambda name: name),
                patch.object(updates, "_on_main_branch", return_value=True) as on_main,
                patch.object(updates.subprocess, "Popen") as popen,
            ):
                popen.return_value.poll.return_value = None
                updates.start_update(8080)
                command = popen.call_args.args[0]
                self.assertEqual(command[command.index("-File") + 1], str(root / "scripts" / "update.ps1"))
                self.assertEqual(updates.update_status()["state"], "running")
                with self.assertRaisesRegex(updates.UpdateInstallError, "déjà en cours"):
                    updates.start_update(8080)
                popen.return_value.poll.return_value = 1
                self.assertEqual(updates.update_status(), {"state": "failed", "message": updates.INTERRUPTED})
                on_main.return_value = False
                with self.assertRaisesRegex(updates.UpdateInstallError, "branche main"):
                    updates.start_update(8080)
                popen.assert_called_once()

    def test_no_console_opens_when_the_window_of_valko_is_used(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._official_copy(directory)
            with (
                patch.dict(os.environ, {"JARVIS_DATA_DIR": directory, "JARVIS_APP": "1"}),
                patch.object(updates, "ROOT", root),
                patch.object(updates, "_process", None),
                patch.object(updates, "can_install", return_value=True),
                patch.object(updates.shutil, "which", side_effect=lambda name: name),
                patch.object(updates, "_on_main_branch", return_value=True),
                patch.object(updates.subprocess, "Popen") as popen,
            ):
                updates.start_update(8080)
            self.assertIn("-Quiet", popen.call_args.args[0])
            self.assertEqual(popen.call_args.kwargs["creationflags"], getattr(updates.subprocess, "CREATE_NO_WINDOW", 0))
            self.assertTrue(Path(directory, "update.log").exists())

    def test_a_failure_written_by_the_script_is_explained(self) -> None:
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"JARVIS_DATA_DIR": directory}):
            self.assertEqual(updates.update_status()["state"], "none")
            Path(directory, "update-status.json").write_text('{"state": "failed", "reason": "start"}', encoding="utf-8")
            self.assertEqual(updates.update_status(), {"state": "failed", "message": updates.FAILURES["start"]})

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
