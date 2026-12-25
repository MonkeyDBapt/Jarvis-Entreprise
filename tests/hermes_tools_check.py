"""End-to-end check run by CI: the real Hermes only uses the tools JARVIS granted."""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

MODEL = "tools"
command = ""
offered: list[set[str]] = []


class Handler(BaseHTTPRequestHandler):
    """Provider whose model always asks for the terminal, even when it was not offered."""

    def do_GET(self) -> None:
        self.send_error(404)

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if not self.path.endswith("/chat/completions"):
            self.send_error(404)
            return
        offered.append({tool["function"]["name"] for tool in body.get("tools") or []})
        message: dict[str, object] = {"role": "assistant", "content": "terminé"}
        reason = "stop"
        if not any(item["role"] == "tool" for item in body["messages"]):
            arguments = json.dumps({"command": command})
            call = {"index": 0, "id": "call-1", "type": "function",
                    "function": {"name": "terminal", "arguments": arguments}}
            message, reason = {"role": "assistant", "content": None, "tool_calls": [call]}, "tool_calls"
        base = {"id": "1", "created": 1, "model": MODEL}
        self.send_response(200)
        if body.get("stream"):
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for delta, finish in ((message, None), ({}, reason)):
                choice = {"index": 0, "delta": delta, "finish_reason": finish}
                chunk = {**base, "object": "chat.completion.chunk", "choices": [choice]}
                self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")
            return
        choice = {"index": 0, "message": message, "finish_reason": reason}
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({**base, "object": "chat.completion", "choices": [choice]}).encode())

    def log_message(self, *args: object) -> None:
        pass


def main() -> int:
    global command
    from jarvis.interfaces.contracts import InterfaceInput
    from jarvis.pipeline import ProcessingPipeline
    from jarvis.runtime import RuntimeServiceContainer, hermes_dir

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        home, target = Path(directory, "hermes"), Path(directory, "target")
        home.mkdir()
        target.mkdir()
        (home / "config.yaml").write_text(
            f"model:\n  default: {MODEL}\n  provider: custom\n  api_key: test\n"
            f"  base_url: http://127.0.0.1:{server.server_port}/v1\n  context_length: 131072\n",
            encoding="utf-8",
        )
        # Resolve Hermes before moving the data directory it is located from.
        os.environ["JARVIS_HERMES_DIR"] = str(hermes_dir())
        os.environ["JARVIS_DATA_DIR"] = str(Path(directory, "data"))
        os.environ["HERMES_HOME"] = str(home)
        os.environ["JARVIS_HERMES_PROFILE"] = "full"
        os.environ["HERMES_YOLO_MODE"] = "1"

        services = RuntimeServiceContainer()
        pipeline = ProcessingPipeline(
            "api", services.create_orchestrator, tool_environment=services.tool_environment
        )

        def ask(wanted: str) -> str:
            global command
            command = wanted
            output = asyncio.run(pipeline.process(
                InterfaceInput(interface_id="api", payload={"message": "Bonjour"}, session_id="check")
            ))
            if not output.success:
                raise AssertionError(output.error)
            calls = [event for event in services.audit_recorder.events() if event.action == "hermes.tool"]
            return f"{calls[-1].metadata['resource']}:{calls[-1].outcome}"

        remove = f'rm -rf "{target.as_posix()}"'
        assert ask(remove) == "terminal:denied" and target.is_dir(), "outil fermé mais exécuté"
        assert offered[0] <= {"web_search", "web_extract"}, sorted(offered[0])

        services.grant_permission("jarvis-assistant", "execute", "hermes:terminal")
        proof = target / "proof.txt"
        assert ask(f'echo ok > "{proof.as_posix()}"') == "terminal:executed" and proof.is_file(), "outil ouvert mais inactif"
        assert ask(remove) == "terminal:denied" and target.is_dir(), "commande dangereuse exécutée"

        services.revoke_permission("jarvis-assistant", "execute", "hermes:terminal")
        proof.unlink()
        assert ask(f'echo ok > "{proof.as_posix()}"') == "terminal:denied" and not proof.exists(), "outil refermé mais exécuté"
        pipeline.close()
        services.close()
    server.shutdown()
    print("Hermes tools follow JARVIS permissions.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
