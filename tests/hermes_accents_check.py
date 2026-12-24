"""End-to-end check run by CI: accents through JARVIS, the real Hermes and a local server."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from jarvis.runtime import HermesAdapter

MODEL = "accents:latest"
QUESTION = "Où en est le système, à l'été ? « Prêt » – cœur €"
ANSWER = "Système prêt à répondre : contrôle exécuté, cœur vérifié – 10 € 🙂"
received: list[str] = []


class Handler(BaseHTTPRequestHandler):
    """Ollama look-alike that streams raw UTF-8, as Ollama does."""

    def _send(self, payload: object) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(payload, ensure_ascii=False).encode("utf-8"))

    def do_GET(self) -> None:
        self._send({"models": [{"name": MODEL, "context_length": 4096}]})

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path != "/v1/chat/completions":
            self._send({"model_info": {"general.architecture": "x", "x.context_length": 131072}})
            return
        received.append(json.dumps(body["messages"], ensure_ascii=False))
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for delta, reason in (({"role": "assistant", "content": ANSWER}, None), ({}, "stop")):
            chunk = {
                "id": "1", "object": "chat.completion.chunk", "created": 1, "model": MODEL,
                "choices": [{"index": 0, "delta": delta, "finish_reason": reason}],
            }
            self.wfile.write(f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n".encode("utf-8"))
        self.wfile.write(b"data: [DONE]\n\n")

    def log_message(self, *args: object) -> None:
        pass


def main() -> int:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    answer = HermesAdapter().chat(
        QUESTION,
        model=MODEL,
        provider="custom",
        base_url=f"http://127.0.0.1:{server.server_port}/v1",
        api_mode="chat_completions",
    )
    server.shutdown()
    if answer != ANSWER or not any(QUESTION in messages for messages in received):
        print(ascii({"answer": answer, "received": received}))
        return 1
    print("Accents preserved in both directions.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
