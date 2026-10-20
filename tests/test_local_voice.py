from __future__ import annotations

import io
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from jarvis.voice.local_voice import (
    LocalVoiceConfig,
    LocalVoiceExecutionError,
    LocalVoiceInputError,
    LocalVoiceNotConfiguredError,
    LocalVoiceService,
)


def wav_bytes(*, sample_rate: int = 16000, channels: int = 1, sample_width: int = 2) -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(sample_width)
        wav.setframerate(sample_rate)
        wav.writeframes(b"\x00" * (sample_rate * channels * sample_width // 10))
    return output.getvalue()


class LocalVoiceServiceTests(unittest.TestCase):
    def test_status_reports_configuration_without_exposing_paths(self) -> None:
        status = LocalVoiceService(LocalVoiceConfig(
            whisper_executable="/private/path/whisper-cli",
            whisper_model="/private/models/ggml.bin",
            piper_executable="/private/path/piper",
            piper_model="/private/models/voice.onnx",
        )).status()
        self.assertFalse(status["transcription_available"])
        self.assertFalse(status["synthesis_available"])
        self.assertTrue(status["local_only"])
        self.assertFalse(status["automatic_downloads"])
        self.assertNotIn("private", str(status))

    def test_transcription_uses_local_executable_without_shell_and_reads_output_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            executable = root / "whisper-cli"
            model = root / "ggml.bin"
            executable.write_text("test executable", encoding="utf-8")
            model.write_bytes(b"model")
            service = LocalVoiceService(LocalVoiceConfig(
                whisper_executable=str(executable),
                whisper_model=str(model),
            ))

            def run(command, **kwargs):
                audio_path = Path(command[command.index("-f") + 1])
                self.assertTrue(audio_path.is_file())
                self.assertEqual(audio_path.read_bytes(), wav_bytes())
                prefix = Path(command[command.index("-of") + 1])
                Path(str(prefix) + ".txt").write_text("Bonjour depuis Whisper.", encoding="utf-8")
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            with patch("jarvis.voice.local_voice.subprocess.run", side_effect=run) as runner:
                result = service.transcribe(wav_bytes())

        self.assertEqual(result, "Bonjour depuis Whisper.")
        self.assertNotIn("shell", runner.call_args.kwargs)
        self.assertEqual(runner.call_args.kwargs["timeout"], 60)

    def test_transcription_rejects_non_16khz_or_stereo_audio_before_execution(self) -> None:
        service = LocalVoiceService(LocalVoiceConfig(
            whisper_executable="whisper-cli",
            whisper_model="model.bin",
        ))
        with patch("jarvis.voice.local_voice.subprocess.run") as runner:
            with self.assertRaises(LocalVoiceInputError):
                service.transcribe(wav_bytes(sample_rate=44100, channels=2))
        runner.assert_not_called()

    def test_transcription_requires_explicit_local_engine_and_model(self) -> None:
        with self.assertRaises(LocalVoiceNotConfiguredError):
            LocalVoiceService(LocalVoiceConfig()).transcribe(wav_bytes())

    def test_transcription_timeout_is_reported_without_raw_process_output(self) -> None:
        import subprocess

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            executable = root / "whisper-cli"
            model = root / "model.bin"
            executable.write_text("test", encoding="utf-8")
            model.write_bytes(b"model")
            service = LocalVoiceService(LocalVoiceConfig(
                whisper_executable=str(executable),
                whisper_model=str(model),
            ))
            with patch(
                "jarvis.voice.local_voice.subprocess.run",
                side_effect=subprocess.TimeoutExpired(cmd="whisper", timeout=1),
            ):
                with self.assertRaises(TimeoutError):
                    service.transcribe(wav_bytes())

    def test_synthesis_uses_piper_and_returns_valid_wav(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            executable = root / "piper"
            model = root / "voice.onnx"
            executable.write_text("test executable", encoding="utf-8")
            model.write_bytes(b"model")
            service = LocalVoiceService(LocalVoiceConfig(
                piper_executable=str(executable),
                piper_model=str(model),
            ))

            def run(command, **kwargs):
                self.assertEqual(kwargs["input"], "Bonjour.")
                output_path = Path(command[command.index("--output_file") + 1])
                output_path.write_bytes(wav_bytes(sample_rate=22050))
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            with patch("jarvis.voice.local_voice.subprocess.run", side_effect=run) as runner:
                result = service.synthesize(" Bonjour. ")

        self.assertTrue(result.startswith(b"RIFF"))
        self.assertEqual(result[8:12], b"WAVE")
        self.assertNotIn("shell", runner.call_args.kwargs)
        self.assertEqual(runner.call_args.kwargs["timeout"], 30)

    def test_synthesis_rejects_empty_or_oversized_text(self) -> None:
        service = LocalVoiceService(LocalVoiceConfig(
            piper_executable="piper",
            piper_model="voice.onnx",
        ))
        with patch("jarvis.voice.local_voice.subprocess.run") as runner:
            with self.assertRaises(LocalVoiceInputError):
                service.synthesize(" ")
            with self.assertRaises(LocalVoiceInputError):
                service.synthesize("x" * 4001)
        runner.assert_not_called()

    def test_synthesis_fails_cleanly_when_engine_returns_nonzero(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            executable = root / "piper"
            model = root / "voice.onnx"
            executable.write_text("test executable", encoding="utf-8")
            model.write_bytes(b"model")
            service = LocalVoiceService(LocalVoiceConfig(
                piper_executable=str(executable),
                piper_model=str(model),
            ))
            with patch(
                "jarvis.voice.local_voice.subprocess.run",
                return_value=SimpleNamespace(returncode=1, stdout="", stderr="private provider output"),
            ):
                with self.assertRaises(LocalVoiceExecutionError) as error:
                    service.synthesize("Bonjour.")
        self.assertNotIn("private provider output", str(error.exception))


if __name__ == "__main__":
    unittest.main()
