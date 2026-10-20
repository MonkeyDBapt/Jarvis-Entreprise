from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from jarvis.interfaces.ui import render


class UiJavaScriptSyntaxTests(unittest.TestCase):
    def test_embedded_ui_javascript_parses_when_node_is_available(self) -> None:
        node = shutil.which("node")
        if node is None:
            self.skipTest("Node.js is not installed in this test environment.")
        scripts = re.findall(r"<script>(.*?)</script>", render(), flags=re.DOTALL)
        self.assertTrue(scripts, "The UI must contain its inline application script.")
        with tempfile.TemporaryDirectory() as directory:
            script_path = Path(directory) / "jarvis-ui.js"
            script_path.write_text("\n".join(scripts), encoding="utf-8")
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
            "Embedded UI JavaScript must parse successfully:\n" + completed.stderr,
        )


if __name__ == "__main__":
    unittest.main()
