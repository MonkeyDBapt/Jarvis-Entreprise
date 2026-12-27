from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from jarvis.interfaces.ui import render, static_asset


class UiJavaScriptSyntaxTests(unittest.TestCase):
    def test_modular_ui_javascript_parses_when_node_is_available(self) -> None:
        node = shutil.which("node")
        if node is None:
            self.skipTest("Node.js is not installed in this test environment.")
        self.assertIn('type="module" src="/static/js/app.js"', render())
        assets = (
            "js/api.js",
            "js/app.js",
            "js/desktop.js",
            "js/markdown.js",
            "js/notifications.js",
            "js/overview.js",
            "js/theme.js",
            "js/ui.js",
            "js/views/body.js",
            "js/views/home.js",
            "js/views/missions.js",
            "js/views/tasks.js",
            "js/views/organization.js",
            "js/views/resources.js",
            "js/views/security.js",
            "js/views/settings.js",
        )
        with tempfile.TemporaryDirectory() as directory:
            for asset in assets:
                with self.subTest(asset=asset):
                    script_path = Path(directory) / asset.replace("/", "-")
                    script_path = script_path.with_suffix(".mjs")
                    script_path.write_bytes(static_asset(asset)[1])
                    completed = subprocess.run(
                        [node, "--check", str(script_path)],
                        capture_output=True,
                        text=True,
                        timeout=60,
                        check=False,
                    )
                    self.assertEqual(
                        completed.returncode,
                        0,
                        "UI module %s must parse successfully:\\n%s" % (asset, completed.stderr),
                    )



if __name__ == "__main__":
    unittest.main()
