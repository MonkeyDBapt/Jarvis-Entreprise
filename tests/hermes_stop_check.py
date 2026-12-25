"""End-to-end check run by CI: a real Hermes answer is streamed, and stopping it frees the model."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

MODEL = "slow"
WORDS = 600
MAX_STOP_SECONDS = 8.0
released = threading.Event()


class SlowModel(BaseHTTPRequestHandler):
    """Provider writing one word every 100 ms, which notices when nobody listens anymore."""

    def do_GET(self) -> None:
        self.send_error(404)

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if not self.path.endswith("/chat/completions") or not body.get("stream"):
            self.send_error(404)
            return
        short = "court" in str(body["messages"][-1]["content"])
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        try:
            for index in range(5 if short else WORDS):
                self._chunk({"role": "assistant", "content": f"été{index} "}, None)
                time.sleep(0.1)
            self._chunk({}, "stop")
            self.wfile.write(b"data: [DONE]\n\n")
        except OSError:
            released.set()

    def _chunk(self, delta: dict[str, str], finish: str | None) -> None:
        choice = {"index": 0, "delta": delta, "finish_reason": finish}
        chunk = {"id": "1", "created": 1, "model": MODEL, "object": "chat.completion.chunk", "choices": [choice]}
        self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
        self.wfile.flush()

    def log_message(self, *args: object) -> None:
        pass


def main() -> int:
    from jarvis.interfaces.api import ApiApplication, make_handler
    from jarvis.runtime import hermes_dir

    model = ThreadingHTTPServer(("127.0.0.1", 0), SlowModel)
    threading.Thread(target=model.serve_forever, daemon=True).start()
    opener = build_opener(ProxyHandler({}))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        home = Path(directory, "hermes")
        home.mkdir()
        (home / "config.yaml").write_text(
            f"model:\n  default: {MODEL}\n  provider: custom\n  api_key: test\n"
            f"  base_url: http://127.0.0.1:{model.server_port}/v1\n  context_length: 131072\n",
            encoding="utf-8",
        )
        # Resolve Hermes before moving the data directory it is located from.
        os.environ["JARVIS_HERMES_DIR"] = str(hermes_dir())
        os.environ["JARVIS_DATA_DIR"] = str(Path(directory, "data"))
        os.environ["HERMES_HOME"] = str(home)
        os.environ["JARVIS_HERMES_PROFILE"] = "full"

        application = ApiApplication()
        application.start()
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(application))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        root = f"http://127.0.0.1:{server.server_port}/v1/requests"

        def ask(message: str, request_id: str):
            body = json.dumps({"message": message, "request_id": request_id, "session_id": request_id})
            headers = {"Content-Type": "application/json", "Accept": "application/x-ndjson"}
            return opener.open(Request(root, body.encode(), headers), timeout=240)

        with ask("Message court", "short") as response:
            lines = [json.loads(line) for line in response]
        text = "".join(line["delta"] or "" for line in lines[:-1])
        expected = "été0 été1 été2 été3 été4"
        assert lines[-1]["success"], lines[-1]
        assert len(lines) > 3 and text.strip() == expected, lines
        assert lines[-1]["payload"]["response"].strip() == expected, lines[-1]

        with ask("Bonjour", "long") as response:
            while not json.loads(response.readline())["delta"]:
                pass
            started = time.monotonic()
            opener.open(Request(f"{root}/long/cancel", b""), timeout=10).close()
            last = [json.loads(line) for line in response][-1]
        assert last["cancelled"] and not last["success"], last
        assert released.wait(MAX_STOP_SECONDS), "le modèle travaille encore"
        elapsed = time.monotonic() - started
        assert elapsed < MAX_STOP_SECONDS, elapsed
        try:
            opener.open(Request(f"{root}/long/cancel", b""), timeout=10)
        except HTTPError as error:
            assert error.code == 404, error
        else:
            raise AssertionError("une demande terminée ne peut plus être arrêtée")
        server.shutdown()
        application.close()
    model.shutdown()
    print(f"Hermes answers are streamed and stop in {elapsed:.1f} s.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
