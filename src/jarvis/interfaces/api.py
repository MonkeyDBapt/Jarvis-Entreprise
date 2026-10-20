"""HTTP API interface adapter for JARVIS Enterprise."""

from __future__ import annotations

import asyncio
import json
import re
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable
from uuid import uuid4

from jarvis.interfaces.contracts import InterfaceInput, InterfaceOutput
from jarvis.interfaces.ui import content_bytes
from jarvis.intelligence import ModelCapability, load_model_registry, model_usage_for_selection
from jarvis.pipeline import ProcessingPipeline
from jarvis.personality import profile_from_preferences
from jarvis.runtime import HermesAdapter, bind_host, bind_port

INTERFACE_ID = "api"


class ApiValidationError(ValueError):
    """Raised when an API request does not satisfy the interface contract."""


_SCOPE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def _optional_scope_id(payload: dict[str, Any], field_name: str) -> str | None:
    value = payload.get(field_name)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ApiValidationError(f"{field_name} must be a string or null")
    value = value.strip()
    if not value:
        return None
    if not _SCOPE_ID_PATTERN.fullmatch(value):
        raise ApiValidationError(
            f"{field_name} must be 1-128 characters using letters, digits, dots, underscores or hyphens"
        )
    return value


def build_input(payload: dict[str, Any]) -> InterfaceInput:
    if not isinstance(payload, dict):
        raise ApiValidationError("request body must be a JSON object")

    message = payload.get("message")
    if not isinstance(message, str) or not message.strip():
        raise ApiValidationError("message must be a non-empty string")

    metadata = payload.get("metadata", {})
    if not isinstance(metadata, dict):
        raise ApiValidationError("metadata must be a JSON object")

    model = payload.get("model", "")
    if not isinstance(model, str):
        raise ApiValidationError("model must be a string")
    model_selection_id = payload.get("model_selection_id")
    if model_selection_id is not None:
        if not isinstance(model_selection_id, str):
            raise ApiValidationError("model_selection_id must be a string or null")
        model_selection_id = model_selection_id.strip() or None
    if model_selection_id and model.strip():
        raise ApiValidationError("model and model_selection_id are mutually exclusive")
    if model_selection_id:
        try:
            model_usage_for_selection(model_selection_id)
        except ValueError as exc:
            raise ApiValidationError(str(exc)) from exc

    user_id = _optional_scope_id(payload, "user_id")
    project_id = _optional_scope_id(payload, "project_id")
    request_payload: dict[str, Any] = {
        "message": message,
        "model": model,
        "task_id": payload.get("task_id"),
    }
    if user_id:
        request_payload["user_id"] = user_id
    if project_id:
        request_payload["project_id"] = project_id
    if model_selection_id:
        request_payload["model_selection_id"] = model_selection_id
    preferences = payload.get("preferences", {})
    if not isinstance(preferences, dict):
        raise ApiValidationError("preferences must be a JSON object")
    try:
        profile_from_preferences(preferences)
    except ValueError as exc:
        raise ApiValidationError(str(exc)) from exc
    if preferences:
        request_payload["preferences"] = dict(preferences)
    # Omission leaves planning under the decision core's control. A caller may
    # explicitly opt in or out, but the browser must not force planning on every turn.
    if "planning" in payload:
        if not isinstance(payload["planning"], bool):
            raise ApiValidationError("planning must be a boolean when provided")
        request_payload["planning"] = payload["planning"]

    return InterfaceInput(
        interface_id=INTERFACE_ID,
        payload=request_payload,
        request_id=str(payload.get("request_id")) if payload.get("request_id") else str(uuid4()),
        correlation_id=payload.get("correlation_id"),
        session_id=payload.get("session_id"),
        user_id=payload.get("user_id"),
        project_id=payload.get("project_id"),
        metadata=metadata,
    )


def build_request(value: InterfaceInput):
    """Compatibility helper retained for the historical API contract."""
    from jarvis.orchestrator import OrchestrationRequest

    return OrchestrationRequest(
        message=str(value.payload["message"]),
        model=str(value.payload.get("model", "")),
        session_id=value.session_id,
        task_id=value.payload.get("task_id"),
        correlation_id=value.correlation_id,
        personality_profile=profile_from_preferences(value.payload.get("preferences")),
        user_id=value.payload.get("user_id"),
        project_id=value.payload.get("project_id"),
        model_usage=(
            model_usage_for_selection(value.payload["model_selection_id"])
            if value.payload.get("model_selection_id")
            else None
        ),
    )


class ApiApplication:
    """HTTP application boundary converging on the operational pipeline."""

    def __init__(
        self,
        orchestrator_factory: Callable[[], Any] | None = None,
        *,
        pipeline_factory: Callable[[], ProcessingPipeline] | None = None,
    ) -> None:
        if pipeline_factory is not None and orchestrator_factory is not None:
            raise ValueError("provide pipeline_factory or orchestrator_factory, not both")

        if pipeline_factory is not None:
            self._pipeline_factory = pipeline_factory
        elif orchestrator_factory is not None:
            self._pipeline_factory = lambda: ProcessingPipeline(
                INTERFACE_ID,
                orchestrator_factory=orchestrator_factory,
            )
        else:
            self._pipeline_factory = lambda: ProcessingPipeline(INTERFACE_ID)

    async def get_session_history(self, session_id: str, *, limit: int = 50) -> list[dict[str, str]]:
        if not session_id.strip():
            raise ApiValidationError("session_id must be a non-empty identifier")
        pipeline = self._pipeline_factory()
        try:
            return pipeline.session_history(session_id, limit=limit)
        finally:
            pipeline.close()

    async def get_sessions(self, *, limit: int = 100) -> list[dict[str, object]]:
        pipeline = self._pipeline_factory()
        try:
            return pipeline.list_sessions(limit=limit)
        finally:
            pipeline.close()

    def get_models(self) -> list[dict[str, object]]:
        """Expose configured text-generation models without provider secrets."""
        registry = load_model_registry()
        return [
            {
                "id": model.id,
                "name": model.name,
                "provider": model.provider,
                "model_id": model.model_id,
                "model_type": model.model_type.value,
                "capabilities": [capability.value for capability in model.capabilities],
                "description": model.description,
            }
            for model in registry.list()
            if model.supports(ModelCapability.TEXT_GENERATION)
        ]

    async def handle_request(self, payload: dict[str, Any]) -> InterfaceOutput:
        try:
            value = build_input(payload)
        except (ApiValidationError, TypeError, ValueError) as exc:
            request_id = payload.get("request_id") if isinstance(payload, dict) else None
            return InterfaceOutput(
                interface_id=INTERFACE_ID,
                request_id=request_id,
                payload={},
                success=False,
                error=str(exc),
                metadata={"error_type": "validation"},
            )

        pipeline = None
        try:
            pipeline = self._pipeline_factory()
            output = await pipeline.process(value)
            metadata = dict(output.metadata)
            if not output.success:
                metadata.setdefault("error_type", "execution")
            return InterfaceOutput(
                interface_id=INTERFACE_ID,
                request_id=output.request_id or value.request_id,
                correlation_id=output.correlation_id,
                session_id=output.session_id,
                user_id=output.user_id,
                project_id=output.project_id,
                payload=dict(output.payload),
                success=output.success,
                error=output.error,
                metadata=metadata,
            )
        except Exception as exc:
            request_id = payload.get("request_id") if isinstance(payload, dict) else None
            return InterfaceOutput(
                interface_id=INTERFACE_ID,
                request_id=request_id,
                payload={},
                success=False,
                error=f"JARVIS execution error: {exc}",
                metadata={"error_type": "execution"},
            )
        finally:
            if pipeline is not None:
                pipeline.close()


def _json_bytes(value: dict[str, Any]) -> bytes:
    return json.dumps(value, ensure_ascii=False).encode("utf-8")


def _output_dict(output: InterfaceOutput) -> dict[str, Any]:
    return {
        "interface_id": output.interface_id,
        "request_id": output.request_id,
        "correlation_id": output.correlation_id,
        "session_id": output.session_id,
        "user_id": output.user_id,
        "project_id": output.project_id,
        "success": output.success,
        "payload": dict(output.payload),
        "error": output.error,
    }


def make_handler(application: ApiApplication):
    """Create an HTTP handler bound to one API application instance."""

    class ApiHandler(BaseHTTPRequestHandler):
        server_version = "JARVIS-Enterprise-API/1.0"

        def _send_json(self, status: HTTPStatus, body: dict[str, Any]) -> None:
            data = _json_bytes(body)
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/":
                data = content_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            if self.path == "/health":
                self._send_json(HTTPStatus.OK, {"status": "ok", "interface": INTERFACE_ID})
                return
            if self.path == "/ready":
                readiness = HermesAdapter().readiness()
                status = HTTPStatus.OK if readiness["ready"] else HTTPStatus.SERVICE_UNAVAILABLE
                self._send_json(status, {
                    "status": "ready" if readiness["ready"] else "not_ready",
                    "interface": INTERFACE_ID,
                    "runtime": readiness,
                })
                return
            if self.path == "/v1/models":
                try:
                    models = application.get_models()
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": f"JARVIS model registry error: {exc}"},
                    )
                    return
                self._send_json(HTTPStatus.OK, {"models": models})
                return
            if self.path == "/v1/sessions":
                try:
                    sessions = asyncio.run(application.get_sessions())
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": f"JARVIS session listing error: {exc}"},
                    )
                    return
                self._send_json(HTTPStatus.OK, {"sessions": sessions})
                return

            prefix = "/v1/sessions/"
            suffix = "/messages"
            if self.path.startswith(prefix) and self.path.endswith(suffix):
                session_id = self.path[len(prefix):-len(suffix)].strip("/")
                if not session_id:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "session_id must be a non-empty identifier"})
                    return
                try:
                    messages = asyncio.run(application.get_session_history(session_id))
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": f"JARVIS session history error: {exc}"},
                    )
                    return
                self._send_json(HTTPStatus.OK, {"session_id": session_id, "messages": messages})
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/v1/requests":
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
                return

            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0:
                    raise ValueError("request body is empty")
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
            except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": f"invalid JSON request: {exc}"},
                )
                return

            output = asyncio.run(application.handle_request(payload))
            if output.success:
                status = HTTPStatus.OK
            elif output.metadata.get("error_type") == "validation":
                status = HTTPStatus.BAD_REQUEST
            else:
                status = HTTPStatus.INTERNAL_SERVER_ERROR
            self._send_json(status, _output_dict(output))

        def log_message(self, format: str, *args: Any) -> None:
            return

    return ApiHandler


def create_server(
    host: str | None = None,
    port: int | None = None,
    *,
    application: ApiApplication | None = None,
) -> ThreadingHTTPServer:
    """Create a local HTTP server for the JARVIS browser/API interface."""
    app = application or ApiApplication()
    resolved_host = bind_host() if host is None else host
    resolved_port = bind_port() if port is None else port
    return ThreadingHTTPServer((resolved_host, resolved_port), make_handler(app))


def main(argv: list[str] | None = None) -> int:
    """Run the local JARVIS HTTP API server."""
    import argparse

    parser = argparse.ArgumentParser(prog="jarvis-api", description="JARVIS Enterprise HTTP API.")
    parser.add_argument("--host", default=bind_host(), help="Bind address (default: 127.0.0.1).")
    parser.add_argument("--port", type=int, default=bind_port(), help="TCP port (default: 8080).")
    args = parser.parse_args(argv)

    server = create_server(args.host, args.port)
    print(f"JARVIS API listening on http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        return 0
    finally:
        server.server_close()
    return 0


__all__ = [
    "ApiApplication",
    "ApiValidationError",
    "INTERFACE_ID",
    "build_input",
    "build_request",
    "create_server",
    "make_handler",
    "main",
]
