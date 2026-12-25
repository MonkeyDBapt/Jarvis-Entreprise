"""Natural local voice: Supertonic 3 run by sherpa-onnx, on the processor only.

``python -m jarvis.voice.install`` puts the engine and the voice on this computer.
Nothing is downloaded while JARVIS runs, and no text leaves the machine.
"""

from __future__ import annotations

import importlib.util
import io
import os
import sys
import threading
import wave
from array import array
from pathlib import Path

from jarvis.runtime.config import data_dir

from .speech_text import spoken_french

MODEL_FILES = (
    "duration_predictor.int8.onnx",
    "text_encoder.int8.onnx",
    "vector_estimator.int8.onnx",
    "vocoder.int8.onnx",
    "tts.json",
    "unicode_indexer.bin",
    "voice.bin",
)
# Public voice name -> speaker number in voice.bin.
VOICES = {
    "homme-1": 5, "homme-2": 6, "homme-3": 7, "homme-4": 8, "homme-5": 9,
    "femme-1": 0, "femme-2": 1, "femme-3": 2, "femme-4": 3, "femme-5": 4,
}
DEFAULT_VOICE = "homme-1"
LANGUAGES = ("fr", "en")
# Below 5 steps, words start to be distorted.
STEPS = 5
SPEED = 1.1
# The voice holds about 370 MB: give them back to the model once JARVIS is quiet.
IDLE_SECONDS = 120


def model_dir() -> Path:
    return data_dir() / "voices" / "supertonic-3"


def model_installed() -> bool:
    # A missing file would make the native engine end the whole process.
    return all((model_dir() / name).is_file() for name in MODEL_FILES)


def natural_voice_available() -> bool:
    return importlib.util.find_spec("sherpa_onnx") is not None and model_installed()


class NaturalVoice:
    """Loads the voice at the first sentence and frees it after a silence."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._engine = None
        self._timer: threading.Timer | None = None

    def synthesize(self, text: str, *, voice: str = DEFAULT_VOICE, language: str = "fr") -> bytes:
        import sherpa_onnx

        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
            try:
                if self._engine is None:
                    self._engine = self._load(sherpa_onnx)
                options = sherpa_onnx.GenerationConfig()
                options.sid = VOICES[voice]
                options.num_steps = STEPS
                options.speed = SPEED
                options.extra = {"lang": language}
                spoken = spoken_french(text) if language == "fr" else text
                audio = self._engine.generate(spoken, options)
            finally:
                self._timer = threading.Timer(IDLE_SECONDS, self._release)
                self._timer.daemon = True
                self._timer.start()
        if not len(audio.samples):
            raise RuntimeError("the voice returned no sound")
        return _wav(audio.samples, audio.sample_rate)

    def _release(self) -> None:
        with self._lock:
            # A sentence may have started while this timer was waiting for the lock.
            if self._timer is threading.current_thread():
                self._engine = None
                self._timer = None

    @staticmethod
    def _load(sherpa_onnx):
        folder = model_dir()
        config = sherpa_onnx.OfflineTtsConfig(
            model=sherpa_onnx.OfflineTtsModelConfig(
                supertonic=sherpa_onnx.OfflineTtsSupertonicModelConfig(
                    duration_predictor=str(folder / "duration_predictor.int8.onnx"),
                    text_encoder=str(folder / "text_encoder.int8.onnx"),
                    vector_estimator=str(folder / "vector_estimator.int8.onnx"),
                    vocoder=str(folder / "vocoder.int8.onnx"),
                    tts_json=str(folder / "tts.json"),
                    unicode_indexer=str(folder / "unicode_indexer.bin"),
                    voice_style=str(folder / "voice.bin"),
                ),
                num_threads=min(2, os.cpu_count() or 1),
            )
        )
        return sherpa_onnx.OfflineTts(config)


def _wav(samples, sample_rate: int) -> bytes:
    pcm = array("h", (int(max(-1.0, min(1.0, value)) * 32767) for value in samples))
    if sys.byteorder == "big":
        pcm.byteswap()
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm.tobytes())
    return output.getvalue()


# Shared by all requests: loading one copy per request would exhaust a small PC.
natural_voice = NaturalVoice()


__all__ = [
    "DEFAULT_VOICE",
    "LANGUAGES",
    "MODEL_FILES",
    "NaturalVoice",
    "VOICES",
    "model_dir",
    "model_installed",
    "natural_voice",
    "natural_voice_available",
]
