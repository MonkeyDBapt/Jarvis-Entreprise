"""Speak with the installed natural voice. Run by the CI after the one-line installer."""

from __future__ import annotations

import io
import time
import wave
from array import array

from jarvis.voice import LocalVoiceService


def main() -> int:
    service = LocalVoiceService()
    status = service.status()
    assert status["synthesis_available"] and len(status["voices"]) == 10, status
    for voice in ("homme-1", "femme-1"):
        started = time.perf_counter()
        audio = service.synthesize("Bonjour, je suis Jarvis. Il est 14 h 30 et tout est prêt.", voice=voice)
        elapsed = time.perf_counter() - started
        with wave.open(io.BytesIO(audio)) as wav:
            seconds = wav.getnframes() / wav.getframerate()
            samples = array("h", wav.readframes(wav.getnframes()))
        assert 2 < seconds < 15, seconds
        assert max(samples) > 3000, "the voice is silent"
        print(f"{voice}: {seconds:.1f} s of speech in {elapsed:.1f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
