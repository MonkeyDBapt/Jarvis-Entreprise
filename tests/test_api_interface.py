import asyncio
import json
import tempfile
import threading
import unittest
from pathlib import Path
from http.client import HTTPConnection
from unittest.mock import patch

from jarvis.interfaces.api import ApiApplication, ApiValidationError, build_input, build_request, create_server
from jarvis.missions import MissionStepSpec
from jarvis.interfaces.ui import INTERFACE_ID as UI_INTERFACE_ID, render


class FakeOrchestrator:
    def __init__(self):
        self.requests = []

    async def run(self, request):
        self.requests.append(request)
        return f"echo: {request.message}"


class ApiInterfaceTests(unittest.TestCase):
    def test_build_input_and_request_preserve_contract_fields(self):
        value = build_input({
            "message": "Bonjour",
            "model": "test-model",
            "session_id": "session-1",
            "task_id": "task-1",
            "request_id": "request-1",
            "correlation_id": "corr-1",
        })
        request = build_request(value)
        self.assertEqual(value.interface_id, "api")
        self.assertEqual(value.request_id, "request-1")
        self.assertEqual(request.message, "Bonjour")
        self.assertEqual(request.model, "test-model")
        self.assertEqual(request.session_id, "session-1")
        self.assertEqual(request.task_id, "task-1")
        self.assertEqual(request.correlation_id, "corr-1")

    def test_build_input_accepts_explicit_custom_agent_id(self):
        value = build_input({"message": "Analyse", "agent_id": "custom/researcher"})
        request = build_request(value)
        self.assertEqual(value.payload["agent_id"], "custom/researcher")
        self.assertEqual(request.agent_id, "custom/researcher")
        for invalid in ("custom/../escape", "custom//bad", "custom/ bad", "", 42):
            with self.subTest(invalid=invalid), self.assertRaises(ApiValidationError):
                build_input({"message": "Analyse", "agent_id": invalid})

    def test_build_input_validates_and_preserves_safe_preferences(self):
        value = build_input({
            "message": "Explain this",
            "preferences": {"language": "en", "tone": "pedagogical", "detail": "detailed"},
        })
        request = build_request(value)
        self.assertEqual(request.personality_profile.language, "English")
        self.assertEqual(request.personality_profile.detail_level, "détaillé")
        with self.assertRaises(ApiValidationError):
            build_input({"message": "Hello", "preferences": {"tone": "arbitrary prompt"}})
        with self.assertRaises(ApiValidationError):
            build_input({"message": "Hello", "preferences": {"system_prompt": "unsafe"}})

    def test_memory_management_is_scoped_and_rejects_sensitive_content(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict("os.environ", {"JARVIS_DATA_DIR": directory, "JARVIS_HOST": "127.0.0.1"}):
                application = ApiApplication()
                record = application.remember_user_memory({
                    "user_id": "local-user",
                    "project_id": "project-1",
                    "content": "Prefer concise structured answers.",
                    "category": "preference",
                })
                self.assertTrue(record["id"])
                listed = application.list_user_memories("local-user", "project-1")
                self.assertEqual([item["id"] for item in listed], [record["id"]])
                self.assertEqual(application.list_user_memories("local-user", "project-2"), [])
                with self.assertRaises(PermissionError):
                    application.forget_user_memory(str(record["id"]), "other-user", "project-1")
                with self.assertRaises(PermissionError):
                    application.remember_user_memory({
                        "user_id": "local-user",
                        "content": "secret",
                        "sensitive": True,
                    })
                self.assertTrue(application.forget_user_memory(str(record["id"]), "local-user", "project-1"))
                self.assertEqual(application.list_user_memories("local-user", "project-1"), [])

    def test_mission_http_endpoints_are_loopback_scoped_and_readable(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict("os.environ", {"JARVIS_DATA_DIR": directory, "JARVIS_HOST": "127.0.0.1"}):
                application = ApiApplication()
                mission = application._runtime_services.mission_manager.create_mission(
                    "Test API mission",
                    (MissionStepSpec("step-1", "Check API", "Check the mission API"),),
                    owner_id="local-user",
                )
                resumable = application._runtime_services.mission_manager.create_mission(
                    "Resumable API mission",
                    (
                        MissionStepSpec(
                            "step-1",
                            "Check resumability",
                            "Check the safe resume contract",
                            replay_safe=True,
                            metadata={"agent_id": "agent-1"},
                        ),
                    ),
                    owner_id="local-user",
                )
                server = create_server(host="127.0.0.1", port=0, application=application)
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                connection = HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
                try:
                    connection.request("GET", "/v1/missions")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    listed_ids = [item["id"] for item in json.loads(response.read())["missions"]]
                    self.assertIn(mission.id, listed_ids)
                    self.assertIn(resumable.id, listed_ids)

                    connection.request("GET", f"/v1/missions/{mission.id}")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.loads(response.read())["status"], "pending")

                    connection.request("GET", f"/v1/missions/{resumable.id}")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertTrue(json.loads(response.read())["can_resume"])

                    connection.request("GET", f"/v1/missions/{mission.id}/events")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.loads(response.read())["events"][0]["event_type"], "mission.created")

                    # A DNS-rebinding Host and a cross-origin form POST must not
                    # expose or mutate local mission data.
                    connection.request("GET", "/v1/missions", headers={"Host": "attacker.example"})
                    response = connection.getresponse()
                    self.assertEqual(response.status, 403)
                    response.read()

                    protected = application._runtime_services.mission_manager.create_mission(
                        "Protected mission",
                        (MissionStepSpec("step-1", "Check protection", "Check the guard"),),
                        owner_id="local-user",
                    )
                    connection.request(
                        "POST",
                        f"/v1/missions/{protected.id}/cancel",
                        headers={"Origin": "http://attacker.example"},
                    )
                    response = connection.getresponse()
                    self.assertEqual(response.status, 403)
                    response.read()
                    self.assertEqual(
                        application._runtime_services.mission_manager.get_mission(protected.id).status.value,
                        "pending",
                    )

                    connection.request(
                        "POST",
                        f"/v1/missions/{mission.id}/cancel",
                        headers={"Origin": f"http://127.0.0.1:{server.server_address[1]}"},
                    )
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.loads(response.read())["status"], "cancelled")
                finally:
                    connection.close()
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=2)

    def test_mission_resume_endpoint_requires_same_origin_and_delegates_explicit_resume(self):
        class StubOrchestrator:
            def __init__(self):
                self.resumed = []

            async def resume_mission(self, mission_id):
                self.resumed.append(mission_id)
                return {"resumed": True}

        with tempfile.TemporaryDirectory() as directory:
            with patch.dict("os.environ", {"JARVIS_DATA_DIR": directory, "JARVIS_HOST": "127.0.0.1"}):
                application = ApiApplication()
                mission = application._runtime_services.mission_manager.create_mission(
                    "Resume API mission",
                    (
                        MissionStepSpec(
                            "step-1",
                            "Produce a safe result",
                            "Produce a safe result",
                            replay_safe=True,
                            metadata={"agent_id": "agent-1"},
                        ),
                    ),
                    owner_id="local-user",
                )
                server = create_server(host="127.0.0.1", port=0, application=application)
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                connection = HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
                orchestrator = StubOrchestrator()
                try:
                    with patch.object(
                        application._runtime_services,
                        "create_orchestrator",
                        return_value=orchestrator,
                    ):
                        connection.request(
                            "POST",
                            f"/v1/missions/{mission.id}/resume",
                            headers={"Origin": "http://attacker.example"},
                        )
                        response = connection.getresponse()
                        self.assertEqual(response.status, 403)
                        response.read()
                        self.assertEqual(orchestrator.resumed, [])

                        origin = f"http://127.0.0.1:{server.server_address[1]}"
                        connection.request(
                            "POST",
                            f"/v1/missions/{mission.id}/resume",
                            headers={"Origin": origin},
                        )
                        response = connection.getresponse()
                        self.assertEqual(response.status, 200)
                        payload = json.loads(response.read())
                        self.assertEqual(payload["result"], {"resumed": True})
                        self.assertEqual(payload["mission"]["id"], mission.id)
                        self.assertEqual(orchestrator.resumed, [mission.id])
                finally:
                    connection.close()
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=2)

    def test_mission_management_is_disabled_for_non_loopback_bind_host(self):
        with patch.dict("os.environ", {"JARVIS_HOST": "0.0.0.0"}):
            application = ApiApplication()
            self.assertFalse(application.mission_management_allowed())
            with self.assertRaises(PermissionError):
                application.list_missions()

    def test_organization_manifest_is_loopback_only_and_persistent(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict("os.environ", {"JARVIS_DATA_DIR": directory, "JARVIS_HOST": "127.0.0.1"}):
                application = ApiApplication()
                self.assertEqual(application.get_organization_manifest(), {"version": 1, "poles": []})
                saved = application.save_organization([{
                    "id": "finance",
                    "name": "Finance",
                    "teams": [{"id": "analysis", "name": "Analysis", "agent_ids": ["custom/analyst"]}],
                }])
                self.assertEqual(saved["poles"][0]["teams"][0]["agent_ids"], ["custom/analyst"])
                self.assertEqual(application.get_organization_manifest(), saved)

        with patch.dict("os.environ", {"JARVIS_HOST": "0.0.0.0"}):
            application = ApiApplication()
            self.assertFalse(application.organization_management_allowed())
            with self.assertRaises(PermissionError):
                application.get_organization_manifest()
            with self.assertRaises(PermissionError):
                application.save_organization([])

    def test_organization_http_endpoint_loads_and_saves_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict("os.environ", {"JARVIS_DATA_DIR": directory, "JARVIS_HOST": "127.0.0.1"}):
                server = create_server(host="127.0.0.1", port=0, application=ApiApplication())
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                connection = HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
                try:
                    connection.request("GET", "/v1/organization")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.loads(response.read())["poles"], [])

                    body = json.dumps({"poles": [{
                        "id": "operations",
                        "name": "Operations",
                        "teams": [{"id": "general", "name": "General", "agent_ids": ["jarvis-assistant"]}],
                    }]})
                    connection.request("POST", "/v1/organization", body=body, headers={"Content-Type": "application/json"})
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.loads(response.read())["poles"][0]["id"], "operations")

                    connection.request("GET", "/v1/organization")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.loads(response.read())["poles"][0]["teams"][0]["id"], "general")

                    connection.request(
                        "POST",
                        "/v1/organization",
                        body=json.dumps({"poles": [{"id": "../unsafe", "name": "Unsafe"}]}),
                        headers={"Content-Type": "application/json"},
                    )
                    response = connection.getresponse()
                    self.assertEqual(response.status, 400)
                    response.read()
                finally:
                    connection.close()
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=2)

    def test_memory_management_is_disabled_for_non_loopback_bind_host(self):
        with patch.dict("os.environ", {"JARVIS_HOST": "0.0.0.0"}):
            application = ApiApplication()
            self.assertFalse(application.memory_management_allowed())
            with self.assertRaises(PermissionError):
                application.list_user_memories("local-user")
            with self.assertRaises(PermissionError):
                application.export_user_memories("local-user")
            with self.assertRaises(PermissionError):
                application.forget_all_user_memories("local-user")

    def test_memory_http_endpoints_save_list_and_forget(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict("os.environ", {"JARVIS_DATA_DIR": directory, "JARVIS_HOST": "127.0.0.1"}):
                server = create_server(host="127.0.0.1", port=0, application=ApiApplication())
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                connection = HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
                try:
                    body = json.dumps({
                        "user_id": "local-user",
                        "project_id": "project-1",
                        "content": "Keep project notes explicit.",
                        "category": "project",
                    })
                    connection.request("POST", "/v1/memories", body=body, headers={"Content-Type": "application/json"})
                    response = connection.getresponse()
                    self.assertEqual(response.status, 201)
                    saved = json.loads(response.read())["memory"]
                    memory_id = saved["id"]

                    connection.request("GET", "/v1/memories?user_id=local-user&project_id=project-1")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.loads(response.read())["memories"][0]["id"], memory_id)

                    connection.request("DELETE", f"/v1/memories/{memory_id}?user_id=local-user&project_id=project-1")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertTrue(json.loads(response.read())["deleted"])

                    connection.request("GET", "/v1/memories?user_id=local-user&project_id=project-1")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.loads(response.read())["memories"], [])

                    for payload in (
                        {"user_id": "local-user", "content": "Global profile", "category": "profile"},
                        {"user_id": "local-user", "project_id": "project-2", "content": "Other project", "category": "project"},
                    ):
                        connection.request(
                            "POST",
                            "/v1/memories",
                            body=json.dumps(payload),
                            headers={"Content-Type": "application/json"},
                        )
                        response = connection.getresponse()
                        self.assertEqual(response.status, 201)
                        response.read()

                    connection.request("GET", "/v1/memories/export?user_id=local-user")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.getheader("Cache-Control"), "no-store")
                    exported = json.loads(response.read())
                    self.assertFalse(exported["sensitive_included"])
                    self.assertEqual({item["content"] for item in exported["memories"]}, {"Global profile", "Other project"})

                    connection.request("DELETE", "/v1/memories?user_id=local-user&project_id=project-2")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 400)
                    response.read()

                    connection.request("DELETE", "/v1/memories?user_id=local-user&confirm=true")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 400)
                    response.read()

                    connection.request(
                        "DELETE",
                        "/v1/memories?user_id=local-user&project_id=project-2&confirm=true&scope=project",
                    )
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.loads(response.read())["deleted_count"], 1)

                    connection.request("DELETE", "/v1/memories?user_id=local-user&confirm=true&scope=profile")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.loads(response.read())["deleted_count"], 1)

                    connection.request("GET", "/v1/memories/export?user_id=local-user")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.loads(response.read())["memories"], [])
                finally:
                    connection.close()
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=2)

    def test_user_and_project_scope_ids_are_validated_and_forwarded(self):
        value = build_input({
            "message": "Hello",
            "user_id": " local-user ",
            "project_id": " project-1 ",
        })
        request = build_request(value)
        self.assertEqual(request.user_id, "local-user")
        self.assertEqual(request.project_id, "project-1")
        with self.assertRaises(ApiValidationError):
            build_input({"message": "Hello", "user_id": "invalid user"})
        with self.assertRaises(ApiValidationError):
            build_input({"message": "Hello", "project_id": "bad/project"})

    def test_model_registry_endpoint_and_explicit_selection(self):
        document = {
            "version": 1,
            "models": [
                {
                    "id": "general",
                    "name": "General",
                    "provider": "local",
                    "model_id": "provider-general-v1",
                    "capabilities": ["text_generation"],
                },
                {
                    "id": "embedding",
                    "name": "Embedding",
                    "provider": "local",
                    "model_id": "provider-embedding-v1",
                    "model_type": "embedding",
                    "capabilities": ["embeddings"],
                },
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "models.json"
            config.write_text(json.dumps(document), encoding="utf-8")
            with patch.dict("os.environ", {"JARVIS_MODELS_CONFIG": str(config)}):
                application = ApiApplication()
                models = application.get_models()
                value = build_input({"message": "Hello", "model_selection_id": "general"})
                request = build_request(value)
                self.assertEqual([item["id"] for item in models], ["general"])
                self.assertEqual(request.model_usage.model_id, "general")
                self.assertEqual(request.model_usage.required_capabilities[0].value, "text_generation")
                with self.assertRaises(ApiValidationError):
                    build_input({"message": "Hello", "model_selection_id": "missing"})
                with self.assertRaises(ApiValidationError):
                    build_input({"message": "Hello", "model": "explicit", "model_selection_id": "general"})

    def test_custom_agent_catalog_exposes_only_safe_enabled_profiles(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "agents.json"
            manifest.write_text(json.dumps({
                "version": 1,
                "agents": [
                    {
                        "id": "custom/researcher",
                        "name": "Researcher",
                        "role": "research assistant",
                        "description": "Summarize sources.",
                        "capabilities": ["research.summarize"],
                        "model": "private-model-id",
                    },
                    {"id": "custom/disabled", "name": "Disabled", "enabled": False},
                ],
            }), encoding="utf-8")
            with patch.dict("os.environ", {"JARVIS_CUSTOM_AGENTS_CONFIG": str(manifest)}):
                agents = ApiApplication().get_custom_agents()

        self.assertEqual(len(agents), 1)
        self.assertEqual(agents[0]["id"], "custom/researcher")
        self.assertEqual(agents[0]["role"], "research assistant")
        self.assertNotIn("model", agents[0])
        self.assertNotIn("configuration", agents[0])

    def test_custom_agent_profile_management_round_trip_preserves_disabled_profiles(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "agents.json"
            with patch.dict("os.environ", {"JARVIS_CUSTOM_AGENTS_CONFIG": str(manifest)}):
                application = ApiApplication(memory_api_host="127.0.0.1")
                profiles = [
                    {
                        "id": "custom/researcher",
                        "name": "Researcher",
                        "role": "research assistant",
                        "description": "Summarize sources.",
                        "capabilities": ["research.summarize"],
                        "model": "qwen3:4b",
                        "enabled": True,
                    },
                    {"id": "custom/disabled", "name": "Disabled", "enabled": False},
                ]
                saved = application.save_custom_agent_profiles(profiles)
                editable = application.get_custom_agent_profiles()
                enabled = application.get_custom_agents()

        self.assertEqual(saved, profiles)
        self.assertEqual(editable, profiles)
        self.assertEqual([item["id"] for item in enabled], ["custom/researcher"])
        self.assertNotIn("model", enabled[0])

    def test_custom_agent_profile_management_rejects_invalid_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "agents.json"
            with patch.dict("os.environ", {"JARVIS_CUSTOM_AGENTS_CONFIG": str(manifest)}):
                application = ApiApplication(memory_api_host="127.0.0.1")
                with self.assertRaises(ValueError):
                    application.save_custom_agent_profiles([
                        {"id": "custom/unsafe", "name": "Unsafe", "command": "whoami"}
                    ])
                self.assertFalse(manifest.exists())

    def test_custom_agent_catalog_is_disabled_for_non_loopback_bind_host(self):
        application = ApiApplication(memory_api_host="0.0.0.0")
        self.assertFalse(application.custom_agents_allowed())
        self.assertTrue(ApiApplication(memory_api_host="127.0.0.1").custom_agents_allowed())

    def test_application_maps_successful_orchestration_to_output(self):
        fake = FakeOrchestrator()
        application = ApiApplication(lambda: fake)
        output = asyncio.run(application.handle_request({"message": "Bonjour", "request_id": "r1"}))
        self.assertTrue(output.success)
        self.assertEqual(output.request_id, "r1")
        self.assertEqual(output.payload["response"], "echo: Bonjour")
        self.assertEqual(fake.requests[0].message, "Bonjour")

    def test_non_loopback_api_rejects_persistent_session_and_user_context(self):
        fake = FakeOrchestrator()
        application = ApiApplication(lambda: fake, memory_api_host="0.0.0.0")
        self.assertFalse(application.session_management_allowed())
        with self.assertRaises(PermissionError):
            asyncio.run(application.get_sessions())
        with self.assertRaises(PermissionError):
            asyncio.run(application.get_session_history("known-session"))
        with self.assertRaises(PermissionError):
            asyncio.run(application.delete_session("known-session"))

        class FakePipeline:
            def delete_session(self, session_id):
                return 3

            def close(self):
                return None

        local_application = ApiApplication(
            pipeline_factory=FakePipeline,
            memory_api_host="127.0.0.1",
        )
        self.assertEqual(asyncio.run(local_application.delete_session("known-session")), 3)

        for context in (
            {"session_id": "known-session"},
            {"user_id": "alice"},
            {"project_id": "project-1"},
        ):
            output = asyncio.run(application.handle_request({"message": "Hello", **context}))
            self.assertFalse(output.success)
            self.assertEqual(output.metadata["error_type"], "authorization")
        self.assertEqual(fake.requests, [])

        stateless = asyncio.run(application.handle_request({"message": "Stateless request"}))
        self.assertTrue(stateless.success)
        self.assertIsNone(fake.requests[0].session_id)
        self.assertIsNone(fake.requests[0].user_id)
        self.assertIsNone(fake.requests[0].project_id)

    def test_non_loopback_http_api_does_not_expose_session_memory(self):
        fake = FakeOrchestrator()
        application = ApiApplication(lambda: fake, memory_api_host="0.0.0.0")
        server = create_server("0.0.0.0", 0, application=application)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        try:
            for method, path, body, headers in (
                ("GET", "/v1/sessions", None, {}),
                ("GET", "/v1/sessions/known-session/messages", None, {}),
                ("DELETE", "/v1/sessions/known-session", None, {}),
                (
                    "POST",
                    "/v1/requests",
                    json.dumps({"message": "Read prior context", "session_id": "known-session"}),
                    {"Content-Type": "application/json"},
                ),
            ):
                connection.request(method, path, body=body, headers=headers)
                response = connection.getresponse()
                self.assertEqual(response.status, 403, f"{method} {path}")
                response.read()
            self.assertEqual(fake.requests, [])
        finally:
            connection.close()
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_application_rejects_missing_message(self):
        application = ApiApplication(lambda: FakeOrchestrator())
        output = asyncio.run(application.handle_request({"request_id": "r2"}))
        self.assertFalse(output.success)
        self.assertEqual(output.request_id, "r2")
        self.assertIn("message", output.error)

    def test_http_health_request_and_user_interface_endpoints(self):
        fake = FakeOrchestrator()
        server = create_server("127.0.0.1", 0, application=ApiApplication(lambda: fake))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            connection = HTTPConnection("127.0.0.1", server.server_port, timeout=3)

            connection.request("GET", "/")
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            self.assertEqual(response.getheader("Content-Type"), "text/html; charset=utf-8")
            html = response.read().decode("utf-8")
            self.assertIn("<title>Valko</title>", html)
            self.assertIn('type="module" src="/static/js/app.js"', html)
            self.assertIn('data-panel="chat"', html)
            self.assertEqual(html, render())

            connection.request("GET", "/legacy")
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            legacy_html = response.read().decode("utf-8")
            self.assertIn("<title>Valko</title>", legacy_html)
            self.assertIn("/v1/requests", legacy_html)
            self.assertIn("Phase 12.5", legacy_html)
            self.assertIn("Personnalisation", legacy_html)
            self.assertIn("preference-language", legacy_html)
            self.assertIn("preferences: getPreferences()", legacy_html)
            self.assertIn("dictation-toggle", legacy_html)
            self.assertIn("preference-model", legacy_html)
            self.assertIn("preference-agent", legacy_html)
            self.assertIn("agent_id: agentSelect.value", legacy_html)
            self.assertIn("agent-profile-save", legacy_html)
            self.assertIn("/v1/agents/manage", legacy_html)
            self.assertIn("preference-user-id", legacy_html)
            self.assertIn("preference-project-id", legacy_html)
            self.assertIn("memory-content", legacy_html)
            self.assertIn("memory-category", legacy_html)
            self.assertIn("/v1/memories", legacy_html)
            self.assertIn("Oublier", legacy_html)
            self.assertIn("memory-export", legacy_html)
            self.assertIn("memory-delete-project", legacy_html)
            self.assertIn("memory-delete-all", legacy_html)
            self.assertIn("user_id: memoryScope.user_id", legacy_html)
            self.assertIn("/v1/models", legacy_html)
            self.assertIn("model_selection_id", legacy_html)
            self.assertIn('id="mission-refresh"', legacy_html)
            self.assertIn('id="mission-status"', legacy_html)
            self.assertIn('id="mission-list"', legacy_html)
            self.assertIn("SpeechRecognition", legacy_html)
            self.assertIn("peut utiliser un service externe", legacy_html)
            self.assertEqual(UI_INTERFACE_ID, "ui")

            connection.request("GET", "/health")
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            health = json.loads(response.read())
            self.assertEqual(health["status"], "ok")

            connection.request("GET", "/ready")
            response = connection.getresponse()
            self.assertIn(response.status, (200, 503))
            readiness = json.loads(response.read())
            self.assertIn(readiness["status"], ("ready", "not_ready"))
            self.assertIn("runtime", readiness)

            connection.request("GET", "/v1/models")
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            self.assertEqual(json.loads(response.read()), {"models": []})

            connection.request("GET", "/v1/agents")
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            agent_catalog = json.loads(response.read())
            self.assertIsInstance(agent_catalog.get("agents"), list)

            body = json.dumps({"message": "Bonjour", "request_id": "r3"})
            connection.request("POST", "/v1/requests", body=body, headers={"Content-Type": "application/json"})
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            result = json.loads(response.read())
            self.assertEqual(result["request_id"], "r3")
            self.assertEqual(result["payload"]["response"], "echo: Bonjour")
            connection.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_http_custom_agent_management_is_loopback_only_and_rejects_cross_origin(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "agents.json"
            with patch.dict("os.environ", {"JARVIS_CUSTOM_AGENTS_CONFIG": str(manifest)}):
                server = create_server("127.0.0.1", 0, application=ApiApplication(lambda: FakeOrchestrator()))
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    connection = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                    connection.request("GET", "/v1/agents/manage")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.loads(response.read()), {"agents": []})

                    payload = {"agents": [{"id": "custom/researcher", "name": "Researcher"}]}
                    body = json.dumps(payload)
                    connection.request(
                        "PUT", "/v1/agents/manage", body=body,
                        headers={"Content-Type": "application/json", "Origin": f"http://evil.example"},
                    )
                    response = connection.getresponse()
                    self.assertEqual(response.status, 403)
                    response.read()
                    self.assertFalse(manifest.exists())

                    connection.request(
                        "PUT", "/v1/agents/manage", body=body,
                        headers={"Content-Type": "application/json"},
                    )
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.loads(response.read())["agents"], payload["agents"])

                    connection.request("GET", "/v1/agents")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.loads(response.read())["agents"][0]["id"], "custom/researcher")
                    connection.close()
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)

        # A non-loopback binding cannot read or mutate the editable manifest.
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict("os.environ", {"JARVIS_CUSTOM_AGENTS_CONFIG": str(Path(directory) / "agents.json")}):
                app = ApiApplication(memory_api_host="0.0.0.0")
                self.assertFalse(app.custom_agents_allowed())

    def test_http_rejects_invalid_json(self):
        server = create_server("127.0.0.1", 0, application=ApiApplication(lambda: FakeOrchestrator()))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            connection = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
            connection.request("POST", "/v1/requests", body="{invalid", headers={"Content-Type": "application/json"})
            response = connection.getresponse()
            self.assertEqual(response.status, 400)
            self.assertIn("invalid JSON", response.read().decode())
            connection.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
