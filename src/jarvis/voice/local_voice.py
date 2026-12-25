"""Offline speech: the natural voice, or Whisper.cpp and Piper executables set by the user.

Whisper.cpp and Piper paths come from environment variables; subprocesses are invoked
without a shell. JARVIS downloads nothing while it runs.
"""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import tempfile
import wave
from dataclasses import dataclass
from pathlib import Path

from .natural_voice import (
    DEFAULT_VOICE,
    LANGUAGES,
    VOICES,
    natural_voice,
    natural_voice_available,
)


MAX_AUDIO_BYTES = 12 * 1024 * 1024
MAX_AUDIO_SECONDS = 60
MAX_TEXT_CHARACTERS = 4000
MAX_SYNTHESIS_BYTES = 24 * 1024 * 1024


class LocalVoiceError(RuntimeError):
    """Base class for safe local-voice errors."""


class LocalVoiceNotConfiguredError(LocalVoiceError):
    """Raised when a local engine or model has not been configured."""


class LocalVoiceInputError(ValueError):
    """Raised when audio or text does not satisfy the local voice contract."""


class LocalVoiceExecutionError(LocalVoiceError):
    """Raised when a configured local engine fails."""


@dataclass(frozen=True, slots=True)
class LocalVoiceConfig:
    whisper_executable: str | None = None
    whisper_model: str | None = None
    piper_executable: str | None = None
    piper_model: str | None = None
    whisper_timeout_seconds: int = 60
    piper_timeout_seconds: int = 30

    @classmethod
    def from_environment(cls) -> "LocalVoiceConfig":
        def read_timeout(name: str, default: int, maximum: int) -> int:
            raw = os.environ.get(name, str(default)).strip()
            try:
                value = int(raw)
            except ValueError as exc:
                raise LocalVoiceNotConfiguredError(f"{name} must be an integer number of seconds.") from exc
            if not 1 <= value <= maximum:
                raise LocalVoiceNotConfiguredError(f"{name} must be between 1 and {maximum} seconds.")
            return value

        return cls(
            whisper_executable=os.environ.get("JARVIS_WHISPER_CPP", "").strip() or None,
            whisper_model=os.environ.get("JARVIS_WHISPER_MODEL", "").strip() or None,
            piper_executable=os.environ.get("JARVIS_PIPER_EXECUTABLE", "").strip() or None,
            piper_model=os.environ.get("JARVIS_PIPER_MODEL", "").strip() or None,
            whisper_timeout_seconds=read_timeout("JARVIS_WHISPER_TIMEOUT_SECONDS", 60, 300),
            piper_timeout_seconds=read_timeout("JARVIS_PIPER_TIMEOUT_SECONDS", 30, 120),
        )


def _resolve_executable(value: str | None, env_name: str) -> str:
    if not value:
        raise LocalVoiceNotConfiguredError(
            f"Local speech engine is not configured; set {env_name} to an installed executable."
        )
    candidate = Path(value).expanduser()
    if candidate.is_file():
        return str(candidate.resolve())
    resolved = shutil.which(value)
    if resolved:
        return str(Path(resolved).resolve())
    raise LocalVoiceNotConfiguredError(
        f"The executable configured in {env_name} was not found; install it locally or correct the path."
    )


def _resolve_model(value: str | None, env_name: str) -> str:
    if not value:
        raise LocalVoiceNotConfiguredError(
            f"Local speech model is not configured; set {env_name} to an existing model file."
        )
    candidate = Path(value).expanduser()
    if not candidate.is_file():
        raise LocalVoiceNotConfiguredError(
            f"The model configured in {env_name} was not found; no model was downloaded."
        )
    return str(candidate.resolve())


def _validate_wav(data: bytes, *, expected_input: bool) -> None:
    if not data or len(data) > (MAX_AUDIO_BYTES if expected_input else MAX_SYNTHESIS_BYTES):
        raise LocalVoiceInputError("Audio size is empty or exceeds the allowed limit.")
    if not data.startswith(b"RIFF") or data[8:12] != b"WAVE":
        raise LocalVoiceInputError("Audio must be a valid WAV file.")
    try:
        with wave.open(io.BytesIO(data), "rb") as wav:
            if wav.getnframes() <= 0 or wav.getnchannels() not in (1, 2):
                raise LocalVoiceInputError("WAV audio must contain non-empty mono or stereo PCM data.")
            if expected_input and (
                wav.getnchannels() != 1
                or wav.getsampwidth() != 2
                or wav.getframerate() != 16000
            ):
                raise LocalVoiceInputError("Input WAV must be mono, 16-bit PCM at 16000 Hz.")
            if expected_input and wav.getnframes() / wav.getframerate() > MAX_AUDIO_SECONDS:
                raise LocalVoiceInputError(f"Input audio must not exceed {MAX_AUDIO_SECONDS} seconds.")
    except (wave.Error, EOFError) as exc:
        raise LocalVoiceInputError("Audio must be a valid PCM WAV file.") from exc


class LocalVoiceService:
    """Run optional local STT/TTS engines with strict input limits and no shell invocation."""

    def __init__(self, config: LocalVoiceConfig | None = None) -> None:
        self.config = config or LocalVoiceConfig.from_environment()

    def status(self) -> dict[str, object]:
        """Return availability flags without exposing filesystem paths."""
        custom = self._configured(self.config.piper_executable, self.config.piper_model)
        natural = not self._custom_synthesis() and natural_voice_available()
        return {
            "transcription_available": self._configured(
                self.config.whisper_executable, self.config.whisper_model
            ),
            "synthesis_available": custom or natural,
            "voices": list(VOICES) if natural else [],
            "default_voice": DEFAULT_VOICE,
            "local_only": True,
            "automatic_downloads": False,
        }

    def _custom_synthesis(self) -> bool:
        """A voice the user has set up comes before the one JARVIS installs."""
        return bool(self.config.piper_executable or self.config.piper_model)

    @staticmethod
    def _configured(executable: str | None, model: str | None) -> bool:
        if not executable or not model or not Path(model).expanduser().is_file():
            return False
        candidate = Path(executable).expanduser()
        return candidate.is_file() or shutil.which(executable) is not None

    def transcribe(self, audio: bytes) -> str:
        _validate_wav(audio, expected_input=True)
        executable = _resolve_executable(self.config.whisper_executable, "JARVIS_WHISPER_CPP")
        model = _resolve_model(self.config.whisper_model, "JARVIS_WHISPER_MODEL")
        try:
            with tempfile.TemporaryDirectory(prefix="jarvis-stt-") as directory:
                root = Path(directory)
                audio_path = root / "input.wav"
                output_prefix = root / "transcript"
                output_path = root / "transcript.txt"
                audio_path.write_bytes(audio)
                completed = subprocess.run(
                    [
                        executable, "-m", model, "-f", str(audio_path),
                        "-nt", "-np", "-otxt", "-of", str(output_prefix),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=self.config.whisper_timeout_seconds,
                    check=False,
                )
                if completed.returncode != 0 or not output_path.is_file():
                    raise LocalVoiceExecutionError(
                        "Local transcription failed. Check the installed Whisper.cpp version and model locally."
                    )
                text = output_path.read_text(encoding="utf-8", errors="replace").strip()
                if not text:
                    raise LocalVoiceExecutionError("Local transcription returned no text.")
                return text[:MAX_TEXT_CHARACTERS]
        except subprocess.TimeoutExpired as exc:
            raise TimeoutError("Local transcription timed out; reduce the audio length or adjust the timeout.") from exc
        except OSError as exc:
            raise LocalVoiceExecutionError("Local transcription could not access its configured files.") from exc

    def synthesize(self, text: str, *, voice: str = DEFAULT_VOICE, language: str = "fr") -> bytes:
        if not isinstance(text, str) or not text.strip():
            raise LocalVoiceInputError("Text must be a non-empty string.")
        normalized = text.strip()
        if len(normalized) > MAX_TEXT_CHARACTERS or "\x00" in normalized:
            raise LocalVoiceInputError(f"Text must not exceed {MAX_TEXT_CHARACTERS} characters.")
        if voice not in VOICES or language not in LANGUAGES:
            raise LocalVoiceInputError("Unknown voice or language.")
        if not self._custom_synthesis() and natural_voice_available():
            try:
                audio = natural_voice.synthesize(normalized, voice=voice, language=language)
            except Exception as exc:
                raise LocalVoiceExecutionError("The natural voice failed.") from exc
            _validate_wav(audio, expected_input=False)
            return audio
        executable = _resolve_executable(self.config.piper_executable, "JARVIS_PIPER_EXECUTABLE")
        model = _resolve_model(self.config.piper_model, "JARVIS_PIPER_MODEL")
        try:
            with tempfile.TemporaryDirectory(prefix="jarvis-tts-") as directory:
                output_path = Path(directory) / "speech.wav"
                completed = subprocess.run(
                    [executable, "--model", model, "--output_file", str(output_path)],
                    input=normalized,
                    capture_output=True,
                    text=True,
                    timeout=self.config.piper_timeout_seconds,
                    check=False,
                )
                if completed.returncode != 0 or not output_path.is_file():
                    raise LocalVoiceExecutionError(
                        "Local synthesis failed. Check the installed Piper version and voice model locally."
                    )
                audio = output_path.read_bytes()
                _validate_wav(audio, expected_input=False)
                return audio
        except subprocess.TimeoutExpired as exc:
            raise TimeoutError("Local speech synthesis timed out; shorten the text or adjust the timeout.") from exc
        except OSError as exc:
            raise LocalVoiceExecutionError("Local synthesis could not access its configured files.") from exc


__all__ = [
    "LocalVoiceConfig",
    "LocalVoiceError",
    "LocalVoiceExecutionError",
    "LocalVoiceInputError",
    "LocalVoiceNotConfiguredError",
    "LocalVoiceService",
]
