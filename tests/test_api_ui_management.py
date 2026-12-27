from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from jarvis.interfaces.api import ApiApplication, create_server
from jarvis.missions.manager import MissionStepSpec


class LocalManagementApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self._old_data_dir = os.environ.get("JARVIS_DATA_DIR")
        self._old_workspace = os.environ.get("JARVIS_WORKSPACE")
        os.environ["JARVIS_DATA_DIR"] = self.temp_dir.name
        os.environ["JARVIS_WORKSPACE"] = self.temp_dir.name
        self.application = ApiApplication()
        self.server = create_server(host="127.0.0.1", port=0, application=self.application)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        host, port = self.server.server_address[:2]
        self.base_url = "http://%s:%s" % (host, port)
        self.origin = self.base_url

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        if self._old_data_dir is None:
            os.environ.pop("JARVIS_DATA_DIR", None)
        else:
            os.environ["JARVIS_DATA_DIR"] = self._old_data_dir
        if self._old_workspace is None:
            os.environ.pop("JARVIS_WORKSPACE", None)
        else:
            os.environ["JARVIS_WORKSPACE"] = self._old_workspace
        self.temp_dir.cleanup()

    def request(self, path: str, *, method: str = "GET", body: dict | None = None, origin: str | None = None):
        headers = {"Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if origin is not None:
            headers["Origin"] = origin
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            with urlopen(req, timeout=5) as response:
                payload = response.read()
                return response.status, response.headers, payload
        except HTTPError as exc:
            return exc.code, exc.headers, exc.read()

    def test_frontend_and_allowlisted_assets_are_served(self) -> None:
        status, headers, body = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers.get("Content-Type", ""))
        self.assertIn(b"/static/js/app.js", body)

        status, headers, body = self.request("/static/js/app.js")
        self.assertEqual(status, 200)
        self.assertIn("javascript", headers.get("Content-Type", ""))
        self.assertIn(b"sendMessage", body)

        status, _, _ = self.request("/static/../../pyproject.toml")
        self.assertEqual(status, 404)

        status, _, legacy = self.request("/legacy")
        self.assertEqual(status, 200)
        self.assertIn(b"request-form", legacy)

    def test_services_and_security_views_are_loopback_same_origin_only(self) -> None:
        for path in ("/v1/services", "/v1/security/approvals", "/v1/security/grants", "/v1/security/audit"):
            status, _, body = self.request(path, origin=self.origin)
            self.assertEqual(status, 200, body.decode("utf-8"))
        for path in ("/v1/services", "/v1/system", "/v1/updates"):
            status, _, _ = self.request(path, origin="http://example.invalid")
            self.assertEqual(status, 403)

    def test_models_installed_in_ollama_can_be_added_and_removed(self) -> None:
        registry = os.path.join(self.temp_dir.name, "models.json")
        with patch.dict(os.environ, {"JARVIS_MODELS_CONFIG": registry}), \
                patch("jarvis.interfaces.api.find_ollama_model", side_effect=lambda name, urls: "http://127.0.0.1:11434" if name == "qwen3.5:2b" else None):
            status, _, body = self.request("/v1/models", method="POST", body={"name": "qwen3.5:2b"}, origin=self.origin)
            self.assertEqual(status, 200, body.decode("utf-8"))
            self.assertEqual([model["model_id"] for model in json.loads(body)["models"]], ["qwen3.5:2b"])
            # Adding it twice changes nothing.
            status, _, body = self.request("/v1/models", method="POST", body={"name": "qwen3.5:2b"}, origin=self.origin)
            models = json.loads(body)["models"]
            self.assertEqual(len(models), 1)

            status, _, _ = self.request("/v1/models", method="POST", body={"name": "absent:1b"}, origin=self.origin)
            self.assertEqual(status, 400)
            status, _, _ = self.request("/v1/models", method="POST", body={"name": "qwen3.5:2b"}, origin="http://example.invalid")
            self.assertEqual(status, 403)

            path = "/v1/models/" + models[0]["id"]
            status, _, body = self.request(path, method="DELETE", origin=self.origin)
            self.assertEqual(status, 200, body.decode("utf-8"))
            self.assertEqual(json.loads(body)["models"], [])
            status, _, _ = self.request(path, method="DELETE", origin=self.origin)
            self.assertEqual(status, 404)

    def test_an_invalid_model_registry_is_never_rewritten(self) -> None:
        registry = os.path.join(self.temp_dir.name, "models.json")
        with open(registry, "w", encoding="utf-8") as handle:
            handle.write('{"models": "broken"}')
        with patch.dict(os.environ, {"JARVIS_MODELS_CONFIG": registry}), \
                patch("jarvis.interfaces.api.find_ollama_model", return_value="http://127.0.0.1:11434"):
            status, _, _ = self.request("/v1/models", method="POST", body={"name": "qwen3.5:2b"}, origin=self.origin)
        self.assertEqual(status, 400)
        with open(registry, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), '{"models": "broken"}')

    def test_mission_detail_gives_the_result_of_each_step(self) -> None:
        manager = self.application._runtime_services.mission_manager
        steps = [MissionStepSpec(id=str(index), objective="Étape", prompt="Étape") for index in range(2)]
        mission = manager.create_mission("Objectif", steps, owner_id="local-owner")
        manager.claim_mission(mission.id, "test", lease_seconds=60)
        manager.start_step(mission.id, "0", "test")
        manager.complete_step(mission.id, "0", "test", {"result_excerpt": "Sept étapes trouvées.", "truncated": False})
        status, _, body = self.request("/v1/missions/" + mission.id, origin=self.origin)
        self.assertEqual(status, 200, body.decode("utf-8"))
        described = json.loads(body)["steps"]
        self.assertEqual([step["result"] for step in described], ["Sept étapes trouvées.", None])
        self.assertFalse(described[0]["result_truncated"])
        status, _, body = self.request("/v1/missions", origin=self.origin)
        self.assertNotIn("result", json.loads(body)["missions"][0]["steps"][0])

    def test_system_status_describes_the_computer_without_exposing_paths(self) -> None:
        with patch("jarvis.interfaces.api.ollama_status", return_value={"reachable": False, "models": []}) as ollama:
            status, _, body = self.request("/v1/system", origin=self.origin)
        self.assertEqual(status, 200, body.decode("utf-8"))
        payload = json.loads(body)
        self.assertEqual(set(payload), {"version", "engine", "memory", "ollama"})
        self.assertEqual(set(payload["engine"]), {"ready", "version"})
        ollama.assert_called_once()

    def test_the_update_starts_only_from_the_page_and_when_idle(self) -> None:
        path = "/v1/updates/install"
        with patch("jarvis.interfaces.api.start_update") as start:
            status, _, _ = self.request(path, method="POST", origin="http://example.invalid", body={})
            self.assertEqual(status, 403)
            with patch("jarvis.interfaces.api.ApiApplication.is_busy", return_value=True):
                status, _, _ = self.request(path, method="POST", origin=self.origin, body={})
            self.assertEqual(status, 409)
            start.assert_not_called()
            status, _, body = self.request(path, method="POST", origin=self.origin, body={})
            self.assertEqual(status, 202, body.decode("utf-8"))
            start.assert_called_once()

    def test_owner_grant_and_revocation_do_not_expose_owner_token(self) -> None:
        status, _, body = self.request(
            "/v1/security/grants",
            method="POST",
            origin=self.origin,
            body={
                "subject_type": "agent",
                "subject_id": "custom/reader",
                "action": "read",
                "resource": "tool:custom/example",
                "scope": "global",
                "expires_in_seconds": 3600,
            },
        )
        self.assertEqual(status, 201, body.decode("utf-8"))
        token_path = os.path.join(self.temp_dir.name, "owner-approval.token")
        with open(token_path, encoding="utf-8") as handle:
            owner_token = handle.read().strip()
        self.assertNotIn(owner_token.encode("utf-8"), body)

        status, _, body = self.request("/v1/security/grants", origin=self.origin)
        self.assertEqual(status, 200)
        grants = json.loads(body)["grants"]
        self.assertEqual(len(grants), 1)
        query = urlencode({
            "subject_type": "agent",
            "subject_id": "custom/reader",
            "action": "read",
            "resource": "tool:custom/example",
            "scope": "global",
        })
        status, _, body = self.request("/v1/security/grants?" + query, method="DELETE", origin=self.origin)
        self.assertEqual(status, 200, body.decode("utf-8"))
        status, _, body = self.request("/v1/security/grants", origin=self.origin)
        self.assertEqual(json.loads(body)["grants"], [])

    def test_approval_decision_is_explicit_and_does_not_execute_the_action(self) -> None:
        security = self.application._runtime_services.security_controller
        request = security.request_approval(
            "custom/reader", "read", "tool:custom/example",
            subject_type="agent", requested_by="custom/reader",
            reason="Lecture nécessaire pour la tâche de test.",
        )
        approvals = self.application.get_security_approvals()
        self.assertEqual(approvals[0]["reason"], "Lecture nécessaire pour la tâche de test.")
        status, _, body = self.request(
            "/v1/security/approvals/" + request["request_id"] + "/decision",
            method="POST",
            origin=self.origin,
            body={"approve": True, "grant_mode": "once", "duration_seconds": 900},
        )
        self.assertEqual(status, 200, body.decode("utf-8"))
        result = json.loads(body)["approval"]
        self.assertEqual(result["status"], "approved")
        grants = self.application.get_security_grants()
        self.assertEqual(len(grants), 1)
        self.assertEqual(grants[0]["remaining_uses"], 1)

    def test_custom_tool_manifest_is_validated_and_requires_restart(self) -> None:
        status, _, body = self.request("/v1/tools/manage", origin=self.origin)
        self.assertEqual(status, 200, body.decode("utf-8"))
        self.assertEqual(json.loads(body)["tools"], [])

        status, _, body = self.request(
            "/v1/tools/manage",
            method="PUT",
            origin=self.origin,
            body={"tools": [{
                "id": "custom/system-summary",
                "name": "System summary",
                "description": "Read basic host metadata",
                "adapter": "system_info",
                "capabilities": ["system.info"],
                "enabled": True,
            }]},
        )
        self.assertEqual(status, 200, body.decode("utf-8"))
        self.assertTrue(json.loads(body)["restart_required"])

        status, _, body = self.request("/v1/resources")
        self.assertEqual(status, 200)
        resources = json.loads(body)["resources"]
        self.assertTrue(any(item["id"] == "tool/custom/system-summary" for item in resources))

    def test_custom_tool_manifest_rejects_arbitrary_adapters(self) -> None:
        status, _, body = self.request(
            "/v1/tools/manage",
            method="PUT",
            origin=self.origin,
            body={"tools": [{
                "id": "custom/unsafe",
                "name": "Unsafe",
                "description": "No arbitrary code",
                "adapter": "shell",
                "capabilities": [],
                "enabled": True,
            }]},
        )
        self.assertEqual(status, 400)
        self.assertIn(b"adaptateur", body)

    def test_cross_origin_security_mutation_is_rejected(self) -> None:
        status, _, _ = self.request(
            "/v1/security/grants",
            method="POST",
            origin="http://attacker.invalid",
            body={
                "subject_type": "principal",
                "subject_id": "local-user",
                "action": "read",
                "resource": "tool:example",
                "scope": "global",
            },
        )
        self.assertEqual(status, 403)


if __name__ == "__main__":
    unittest.main()
