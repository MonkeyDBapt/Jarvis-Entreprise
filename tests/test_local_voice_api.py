from __future__ import annotations

import io
import json
import tempfile
import threading
import unittest
import wave
from http.client import HTTPConnection
from unittest.mock import patch

from jarvis.interfaces.api import ApiApplication, create_server


def wav_bytes() -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(22050)
        wav.writeframes(b"\x00" * 2205)
    return output.getvalue()


class LocalVoiceApiTests(unittest.TestCase):
    def test_local_voice_status_is_safe_and_reports_missing_engines(self) -> None:
        with patch.dict("os.environ", {
            "JARVIS_WHISPER_CPP": "",
            "JARVIS_WHISPER_MODEL": "",
            "JARVIS_PIPER_EXECUTABLE": "",
            "JARVIS_PIPER_MODEL": "",
        }):
            status = ApiApplication().local_voice_status()
        self.assertFalse(status["transcription_available"])
        self.assertFalse(status["synthesis_available"])
        self.assertTrue(status["local_only"])
        self.assertFalse(status["automatic_downloads"])
        self.assertNotIn("whisper", json.dumps(status).lower())
        self.assertNotIn("piper", json.dumps(status).lower())

    def test_local_voice_endpoints_are_disabled_on_non_loopback_bind(self) -> None:
        application = ApiApplication(memory_api_host="0.0.0.0")
        self.assertFalse(application.local_voice_allowed())

    def test_http_local_voice_endpoints_transcribe_and_return_wav(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict("os.environ", {
                "JARVIS_DATA_DIR": directory,
                "JARVIS_HOST": "127.0.0.1",
                "JARVIS_WHISPER_CPP": "",
                "JARVIS_WHISPER_MODEL": "",
                "JARVIS_PIPER_EXECUTABLE": "",
                "JARVIS_PIPER_MODEL": "",
            }):
                application = ApiApplication()
                server = create_server("127.0.0.1", 0, application=application)
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    with patch.object(application, "transcribe_local_audio", return_value="Bonjour local.") as transcribe:
                        connection = HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
                        try:
                            connection.request(
                                "POST",
                                "/v1/voice/transcribe",
                                body=wav_bytes(),
                                headers={"Content-Type": "audio/wav"},
                            )
                            response = connection.getresponse()
                            body = json.loads(response.read())
                            self.assertEqual(response.status, 200)
                            self.assertEqual(body, {"text": "Bonjour local.", "local": True})
                            transcribe.assert_called_once()
                        finally:
                            connection.close()

                    with patch.object(application, "synthesize_local_speech", return_value=wav_bytes()) as synthesize:
                        connection = HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
                        try:
                            connection.request(
                                "POST",
                                "/v1/voice/synthesize",
                                body=json.dumps({"text": "Bonjour local."}),
                                headers={"Content-Type": "application/json"},
                            )
                            response = connection.getresponse()
                            audio = response.read()
                            self.assertEqual(response.status, 200)
                            self.assertEqual(response.getheader("Content-Type"), "audio/wav")
                            self.assertEqual(response.getheader("Cache-Control"), "no-store")
                            self.assertEqual(audio, wav_bytes())
                            synthesize.assert_called_once_with("Bonjour local.")
                        finally:
                            connection.close()

                    connection = HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
                    try:
                        connection.request("GET", "/v1/voice/status")
                        response = connection.getresponse()
                        status = json.loads(response.read())
                        self.assertEqual(response.status, 200)
                        self.assertFalse(status["transcription_available"])
                        self.assertFalse(status["synthesis_available"])
                    finally:
                        connection.close()
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=2)

    def test_transcription_rejects_wrong_content_type(self) -> None:
        server = create_server("127.0.0.1", 0, application=ApiApplication())
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        connection = HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        try:
            connection.request(
                "POST",
                "/v1/voice/transcribe",
                body=b"not wav",
                headers={"Content-Type": "application/octet-stream"},
            )
            response = connection.getresponse()
            self.assertEqual(response.status, 415)
            response.read()
        finally:
            connection.close()
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
