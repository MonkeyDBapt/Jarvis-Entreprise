from __future__ import annotations

import json
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

from jarvis.interfaces.api import ApiApplication, create_server


def _model_document(model_id: str) -> dict[str, object]:
    return {
        "version": 1,
        "models": [{
            "id": model_id,
            "name": "Local model",
            "provider": "custom",
            "model_id": "qwen-local",
            "capabilities": ["text_generation"],
            "configuration": {
                "provider_configuration": {
                    "hermes_provider": "custom",
                    "base_url": "http://127.0.0.1:1234/v1",
                    "api_mode": "chat_completions",
                },
                "secret_refs": {"api_key": "env:LOCAL_PROVIDER_SECRET"},
            },
        }],
    }


class ResourceCatalogApiTests(unittest.TestCase):
    def test_catalog_is_fresh_deterministic_and_excludes_private_configuration(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            path.write_text(json.dumps(_model_document("model-one")), encoding="utf-8")
            with patch.dict("os.environ", {"JARVIS_MODELS_CONFIG": str(path), "JARVIS_HOST": "127.0.0.1"}):
                application = ApiApplication()
                first = application.get_resources()
                second = application.get_resources()

                self.assertEqual([item["id"] for item in first], [item["id"] for item in second])
                self.assertEqual([item["id"] for item in first], sorted(item["id"] for item in first))
                ids = {item["id"] for item in first}
                self.assertIn("model/model-one", ids)
                self.assertIn("agent/jarvis-assistant", ids)
                self.assertTrue(any(item["kind"] == "capability" for item in first))
                self.assertTrue(any(item["kind"] == "tool" for item in first))

                serialized = json.dumps(first)
                self.assertNotIn("127.0.0.1:1234", serialized)
                self.assertNotIn("LOCAL_PROVIDER_SECRET", serialized)
                self.assertNotIn("secret_refs", serialized)

                path.write_text(json.dumps(_model_document("model-two")), encoding="utf-8")
                refreshed = application.get_resources()
                refreshed_ids = {item["id"] for item in refreshed}
                self.assertIn("model/model-two", refreshed_ids)
                self.assertNotIn("model/model-one", refreshed_ids)

    def test_api_includes_persistent_custom_metadata_without_exposing_configuration(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            resources_path = root / "resources.json"
            resources_path.write_text(json.dumps({
                "version": 1,
                "resources": [{
                    "id": "custom/calendar",
                    "kind": "service",
                    "name": "Local calendar",
                    "description": "Calendar capability metadata",
                    "capabilities": ["calendar.read"],
                    "enabled": True,
                }],
            }), encoding="utf-8")
            with patch.dict("os.environ", {
                "JARVIS_CUSTOM_RESOURCES_CONFIG": str(resources_path),
                "JARVIS_MODELS_CONFIG": str(root / "missing-models.json"),
                "JARVIS_HOST": "127.0.0.1",
            }):
                resources = ApiApplication().get_resources()

        custom = next(item for item in resources if item["id"] == "custom/calendar")
        self.assertEqual(custom["kind"], "service")
        self.assertEqual(custom["capabilities"], ["calendar.read"])
        self.assertEqual(custom["metadata"], {"catalog_source": "custom_resource_registry"})
        self.assertNotIn("endpoint", custom)
        self.assertNotIn("configuration", custom)

    def test_read_only_http_endpoint_returns_safe_resource_inventory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            path.write_text(json.dumps(_model_document("http-model")), encoding="utf-8")
            with patch.dict("os.environ", {"JARVIS_MODELS_CONFIG": str(path), "JARVIS_HOST": "127.0.0.1"}):
                server = create_server("127.0.0.1", 0, application=ApiApplication())
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                connection = HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
                try:
                    connection.request("GET", "/v1/resources")
                    response = connection.getresponse()
                    body = json.loads(response.read())
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.getheader("Cache-Control"), "no-store")
                    self.assertEqual(body["count"], len(body["resources"]))
                    self.assertIn("model/http-model", {item["id"] for item in body["resources"]})
                finally:
                    connection.close()
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
