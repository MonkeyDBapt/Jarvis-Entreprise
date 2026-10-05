"""HTTP API interface adapter for JARVIS Enterprise."""

from __future__ import annotations

import asyncio
import json
import mimetypes
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import unquote, urlsplit
from uuid import uuid4

from jarvis.interfaces.contracts import InterfaceInput, InterfaceOutput
from jarvis.interfaces.ui import content_bytes
from jarvis.pipeline import ProcessingPipeline
from jarvis.runtime import HermesAdapter, bind_host, bind_port

INTERFACE_ID = "api"

PROJECT_ROOT = Path(__file__).resolve().parents[3]
FRONTEND_ROOT = PROJECT_ROOT / "frontend"


class ApiValidationError(ValueError):
    """Raised when an API request does not satisfy the interface contract."""


def build_input(payload: dict[str, Any]) -> InterfaceInput:
    if not isinstance(payload, dict):
        raise ApiValidationError("request body must be a JSON object")

    message = payload.get("message")
    if not isinstance(message, str) or not message.strip():
        raise ApiValidationError("message must be a non-empty string")

    metadata = payload.get("metadata", {})
    if not isinstance(metadata, dict):
        raise ApiValidationError("metadata must be a JSON object")

    return InterfaceInput(
        interface_id=INTERFACE_ID,
        payload={
            "message": message,
            "model": payload.get("model", ""),
            "task_id": payload.get("task_id"),
            "planning": payload.get("planning", False),
        },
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

    async def get_session_history(
        self,
        session_id: str,
        *,
        limit: int = 50,
    ) -> list[dict[str, str]]:
        if not session_id.strip():
            raise ApiValidationError("session_id must be a non-empty identifier")

        pipeline = self._pipeline_factory()
        try:
            return pipeline.session_history(session_id, limit=limit)
        finally:
            pipeline.close()

    async def list_sessions(self, *, limit: int = 50) -> list[dict[str, str]]:
        pipeline = self._pipeline_factory()
        try:
            return pipeline.sessions(limit=limit)
        finally:
            pipeline.close()

    async def handle_request(
        self,
        payload: dict[str, Any],
    ) -> InterfaceOutput:
        pipeline = None

        try:
            value = build_input(payload)
            pipeline = self._pipeline_factory()
            output = await pipeline.process(value)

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
                metadata=output.metadata,
            )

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

        except Exception as exc:
            request_id = payload.get("request_id") if isinstance(payload, dict) else None

            return InterfaceOutput(
                interface_id=INTERFACE_ID,
                request_id=request_id,
                payload={},
                success=False,
                error=f"JARVIS execution error: {exc}",
                metadata={
                    "error_type": "runtime",
                    "exception_type": type(exc).__name__,
                },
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


def _frontend_file(relative_path: str) -> tuple[bytes, str] | None:
    """Read a frontend file safely and return its bytes and MIME type."""
    decoded_path = unquote(relative_path)
    candidate = (FRONTEND_ROOT / decoded_path).resolve()

    try:
        candidate.relative_to(FRONTEND_ROOT.resolve())
    except ValueError:
        return None

    if not candidate.is_file():
        return None

    content_type, _ = mimetypes.guess_type(candidate.name)

    if content_type is None:
        content_type = "application/octet-stream"

    if content_type.startswith("text/"):
        content_type += "; charset=utf-8"

    return candidate.read_bytes(), content_type


def make_handler(application: ApiApplication):
    """Create an HTTP handler bound to one API application instance."""

    class ApiHandler(BaseHTTPRequestHandler):
        server_version = "JARVIS-Enterprise-API/1.0"

        def _send_json(
            self,
            status: HTTPStatus,
            body: dict[str, Any],
        ) -> None:
            data = _json_bytes(body)

            self.send_response(status)
            self.send_header(
                "Content-Type",
                "application/json; charset=utf-8",
            )
            self.send_header(
                "Content-Length",
                str(len(data)),
            )
            self.end_headers()

            self.wfile.write(data)

        def do_GET(self) -> None:  # noqa: N802
            path = urlsplit(self.path).path

            if path == "/":
                index_path = FRONTEND_ROOT / "index.html"

                if index_path.is_file():
                    data = index_path.read_bytes()

                    self.send_response(HTTPStatus.OK)
                    self.send_header(
                        "Content-Type",
                        "text/html; charset=utf-8",
                    )
                    self.send_header(
                        "Content-Length",
                        str(len(data)),
                    )
                    self.end_headers()

                    self.wfile.write(data)
                    return

                data = content_bytes()

                self.send_response(HTTPStatus.OK)
                self.send_header(
                    "Content-Type",
                    "text/html; charset=utf-8",
                )
                self.send_header(
                    "Content-Length",
                    str(len(data)),
                )
                self.end_headers()

                self.wfile.write(data)
                return

            if path.startswith("/static/"):
                relative_path = path[len("/static/"):].lstrip("/")
                file_data = _frontend_file(relative_path)

                if file_data is None:
                    self._send_json(
                        HTTPStatus.NOT_FOUND,
                        {"error": "static file not found"},
                    )
                    return

                data, content_type = file_data

                self.send_response(HTTPStatus.OK)
                self.send_header(
                    "Content-Type",
                    content_type,
                )
                self.send_header(
                    "Content-Length",
                    str(len(data)),
                )
                self.end_headers()

                self.wfile.write(data)
                return

            if path == "/health":
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "status": "ok",
                        "interface": INTERFACE_ID,
                    },
                )
                return

            if path == "/ready":
                readiness = HermesAdapter().readiness()

                status = (
                    HTTPStatus.OK
                    if readiness["ready"]
                    else HTTPStatus.SERVICE_UNAVAILABLE
                )

                self._send_json(
                    status,
                    {
                        "status": (
                            "ready"
                            if readiness["ready"]
                            else "not_ready"
                        ),
                        "interface": INTERFACE_ID,
                        "runtime": readiness,
                    },
                )
                return

            if path == "/v1/sessions":
                try:
                    sessions = asyncio.run(application.list_sessions())
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": f"JARVIS session listing error: {exc}"},
                    )
                    return

                self._send_json(
                    HTTPStatus.OK,
                    {"sessions": sessions},
                )
                return

            prefix = "/v1/sessions/"
            suffix = "/messages"

            if path.startswith(prefix) and path.endswith(suffix):
                session_id = path[len(prefix):-len(suffix)].strip("/")

                if not session_id:
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {
                            "error": (
                                "session_id must be a "
                                "non-empty identifier"
                            )
                        },
                    )
                    return

                try:
                    messages = asyncio.run(
                        application.get_session_history(session_id)
                    )
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {
                            "error": (
                                "JARVIS session history error: "
                                f"{exc}"
                            )
                        },
                    )
                    return

                self._send_json(
                    HTTPStatus.OK,
                    {
                        "session_id": session_id,
                        "messages": messages,
                    },
                )
                return

            self._send_json(
                HTTPStatus.NOT_FOUND,
                {"error": "not found"},
            )

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/v1/requests":
                self._send_json(
                    HTTPStatus.NOT_FOUND,
                    {"error": "not found"},
                )
                return

            try:
                length = int(
                    self.headers.get("Content-Length", "0")
                )

                if length <= 0:
                    raise ValueError("request body is empty")

                payload = json.loads(
                    self.rfile.read(length).decode("utf-8")
                )

            except (
                ValueError,
                UnicodeDecodeError,
                json.JSONDecodeError,
            ) as exc:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {
                        "error": f"invalid JSON request: {exc}",
                    },
                )
                return

            output = asyncio.run(
                application.handle_request(payload)
            )

            if output.success:
                status = HTTPStatus.OK
            elif output.metadata.get("error_type") == "validation":
                status = HTTPStatus.BAD_REQUEST
            else:
                status = HTTPStatus.INTERNAL_SERVER_ERROR

            self._send_json(
                status,
                _output_dict(output),
            )

        def log_message(
            self,
            format: str,
            *args: Any,
        ) -> None:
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

    resolved_host = (
        bind_host()
        if host is None
        else host
    )

    resolved_port = (
        bind_port()
        if port is None
        else port
    )

    return ThreadingHTTPServer(
        (resolved_host, resolved_port),
        make_handler(app),
    )


def main(argv: list[str] | None = None) -> int:
    """Run the local JARVIS HTTP API server."""
    import argparse

    parser = argparse.ArgumentParser(
        prog="jarvis-api",
        description="JARVIS Enterprise HTTP API.",
    )

    parser.add_argument(
        "--host",
        default=bind_host(),
        help="Bind address (default: 127.0.0.1).",
    )

    parser.add_argument(
        "--port",
        type=int,
        default=bind_port(),
        help="TCP port (default: 8080).",
    )

    args = parser.parse_args(argv)

    server = create_server(
        args.host,
        args.port,
    )

    print(
        f"JARVIS API listening on "
        f"http://{args.host}:{args.port}"
    )

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        return 0
    finally:
        server.server_close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())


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
