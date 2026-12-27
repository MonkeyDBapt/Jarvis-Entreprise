from __future__ import annotations

import re
import unittest
from importlib.resources import files

from jarvis.interfaces.ui import content_bytes, legacy_content_bytes, static_asset


class FrontendAssetTests(unittest.TestCase):
    def test_main_document_uses_modular_frontend(self) -> None:
        document = content_bytes().decode("utf-8")
        self.assertIn('<html lang="fr">', document)
        self.assertIn('type="module" src="/static/js/app.js"', document)
        self.assertNotIn("src/jarvis", document)

    def test_every_declared_frontend_asset_is_packaged(self) -> None:
        assets = (
            "css/app.css",
            "fonts/chakra-petch-600.woff2",
            "js/charts.js",
            "js/network.js",
            "img/valko.svg",
            "js/api.js",
            "js/app.js",
            "js/markdown.js",
            "js/notifications.js",
            "js/overview.js",
            "js/scene.js",
            "js/theme.js",
            "js/ui.js",
            "js/views/body.js",
            "js/views/home.js",
            "js/views/memory.js",
            "js/views/missions.js",
            "js/views/tasks.js",
            "js/views/organization.js",
            "js/views/resources.js",
            "js/views/security.js",
            "js/views/settings.js",
            "js/views/skills.js",
            "js/desktop.js",
            "js/plans.js",
        )
        for asset in assets:
            with self.subTest(asset=asset):
                content_type, data = static_asset(asset)
                self.assertTrue(content_type)
                self.assertTrue(data)

    def test_every_module_and_stylesheet_link_is_served(self) -> None:
        # A module missing from the allow-list leaves the whole interface blank.
        root = files("jarvis.interfaces").joinpath("frontend")
        document = content_bytes().decode("utf-8")
        links = {link for link in re.findall(r'(?:src|href)="/static/([^"]+)"', document)}
        links |= set(re.findall(r'url\("/static/([^"]+)"\)', static_asset("css/app.css")[1].decode("utf-8")))
        for folder in ("js", "js/views"):
            links |= {f"{folder}/{item.name}" for item in root.joinpath(*folder.split("/")).iterdir() if item.name.endswith(".js")}
        for link in sorted(links):
            with self.subTest(asset=link):
                self.assertTrue(static_asset(link)[1])

    def test_every_identifier_used_by_the_scripts_exists(self) -> None:
        document = content_bytes().decode("utf-8")
        known = set(re.findall(r'\bid="([^"]+)"', document))
        # Created by the scripts themselves.
        known |= {"pending-message"}
        for folder in ("js", "js/views"):
            for item in files("jarvis.interfaces").joinpath("frontend", *folder.split("/")).iterdir():
                if not item.name.endswith(".js"):
                    continue
                for name in re.findall(r'byId\("([^"]+)"\)', item.read_text(encoding="utf-8")):
                    with self.subTest(script=item.name, identifier=name):
                        self.assertIn(name, known)

    def test_asset_lookup_rejects_unlisted_paths(self) -> None:
        for asset in ("../api.py", "../../pyproject.toml", "js/unknown.js"):
            with self.subTest(asset=asset):
                with self.assertRaises(FileNotFoundError):
                    static_asset(asset)

    def test_legacy_document_remains_available_as_fallback(self) -> None:
        document = legacy_content_bytes().decode("utf-8")
        self.assertIn("<title>Valko</title>", document)
        self.assertIn("request-form", document)


if __name__ == "__main__":
    unittest.main()
