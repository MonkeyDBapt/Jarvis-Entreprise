from __future__ import annotations

import unittest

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
            "img/valko.svg",
            "js/api.js",
            "js/app.js",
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
        for asset in assets:
            with self.subTest(asset=asset):
                content_type, data = static_asset(asset)
                self.assertTrue(content_type)
                self.assertTrue(data)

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
