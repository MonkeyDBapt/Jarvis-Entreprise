from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "start_jarvis.ps1"


class GuidedWindowsModelSetupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.source = SCRIPT.read_text(encoding="utf-8-sig")

    def test_powershell_scripts_are_readable_by_windows_powershell_5(self) -> None:
        """Without a BOM, PowerShell 5.1 reads UTF-8 as ANSI and breaks strings."""
        for script in ROOT.glob("scripts/**/*.ps1"):
            if script.name == "install.ps1":
                continue  # Read from the web by "irm | iex": see test_updates.
            with self.subTest(script=script.name):
                raw = script.read_bytes()
                self.assertTrue(raw.isascii() or raw.startswith(b"\xef\xbb\xbf"))

    def test_setup_actions_are_opt_in_switches(self) -> None:
        self.assertIn("[switch]$ConfigureModel", self.source)
        self.assertIn("[switch]$DiscoverOllama", self.source)
        self.assertIn("[switch]$ValidateProviderLive", self.source)

    def test_guided_configuration_validates_registry_and_stores_no_secrets(self) -> None:
        configure = self.source.index("if ($ConfigureModel)")
        command = self.source.index("jarvis.intelligence.config_cli configure", configure)
        validate = self.source.index("jarvis.intelligence.config_cli validate", command)
        self.assertLess(configure, command)
        self.assertLess(command, validate)
        self.assertIn("aucune clé API ne sera enregistrée", self.source)

    def test_ollama_discovery_is_explicit_and_does_not_download_models(self) -> None:
        discovery = self.source.index("if ($DiscoverOllama)")
        command = self.source.index("jarvis.intelligence.config_cli discover-ollama", discovery)
        self.assertLess(discovery, command)
        self.assertIn("aucun téléchargement de modèle", self.source)
        self.assertIn("La découverte Ollama a échoué", self.source)

    def test_live_provider_validation_is_separately_opt_in(self) -> None:
        live = self.source.index("if ($ValidateProviderLive)")
        command = self.source.index("jarvis.doctor --live", live)
        self.assertLess(live, command)
        self.assertIn("consommer du quota", self.source)

    def test_non_mutating_python_preflight_returns_before_setup_actions(self) -> None:
        preflight = self.source.index("if ($CheckPythonOnly)")
        setup_action = self.source.index("if ($ConfigureModel)")
        self.assertLess(preflight, setup_action)
        self.assertIn("return", self.source[preflight:setup_action])


if __name__ == "__main__":
    unittest.main()
