from __future__ import annotations

import hashlib
import io
import os
import tarfile
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from jarvis.voice import LocalVoiceConfig, LocalVoiceExecutionError, LocalVoiceInputError, LocalVoiceService
from jarvis.voice import install, natural_voice
from jarvis.voice.natural_voice import DEFAULT_VOICE, MODEL_FILES, NaturalVoice, VOICES
from jarvis.voice.speech_text import spoken_french


class FakeEngine:
    loaded = 0

    def __init__(self, config) -> None:
        type(self).loaded += 1

    def generate(self, text, options):
        self.text, self.options = text, options
        return SimpleNamespace(samples=[0.0, 0.5, -2.0], sample_rate=44100)


def fake_sherpa() -> SimpleNamespace:
    make = lambda **values: SimpleNamespace(**values)  # noqa: E731
    return SimpleNamespace(
        OfflineTts=FakeEngine,
        OfflineTtsConfig=make,
        OfflineTtsModelConfig=make,
        OfflineTtsSupertonicModelConfig=make,
        GenerationConfig=make,
    )


class SpokenFrenchTests(unittest.TestCase):
    def test_figures_and_symbols_are_said_in_words(self) -> None:
        for written, spoken in {
            "à 14 h 30 ou 9h": "à 14 heures 30 ou 9 heures",
            "25,50 € puis 1 €": "25 euros 50 puis 1 euro",
            "1\u202f250 € en 2026": "mille 250 euros en 2026",
            "3 000 000 d'euros": "3 millions d'euros",
            "le 01/12/2026": "le premier décembre 2026",
            "-5 °C et 30 %": "moins 5 degrés et 30 pour cent",
            "version 1.1, 4,7 Go": "version 1 point 1, 4 virgule 7 gigaoctets",
            "Bonjour Jarvis.": "Bonjour Jarvis.",
        }.items():
            with self.subTest(written):
                self.assertEqual(spoken_french(written), spoken)


class NaturalVoiceTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        environment = patch.dict(os.environ, {"JARVIS_DATA_DIR": directory.name})
        environment.start()
        self.addCleanup(environment.stop)

    def test_voice_is_loaded_once_then_freed_after_a_silence(self) -> None:
        FakeEngine.loaded = 0
        voice = NaturalVoice()
        with patch.dict("sys.modules", {"sherpa_onnx": fake_sherpa()}), \
                patch.object(natural_voice, "IDLE_SECONDS", 0.2):
            audio = voice.synthesize("Il est 9 h.", voice="femme-1")
            self.assertEqual(voice._engine.text, "Il est 9 heures.")
            self.assertEqual(voice._engine.options.sid, VOICES["femme-1"])
            voice.synthesize("At 9 h.", language="en")
            self.assertEqual(voice._engine.text, "At 9 h.")
            self.assertEqual(FakeEngine.loaded, 1)
            voice._timer.join(5)
        self.assertIsNone(voice._engine)
        with wave.open(io.BytesIO(audio)) as wav:
            self.assertEqual((wav.getframerate(), wav.getnframes()), (44100, 3))

    def test_a_voice_set_up_by_the_user_comes_first(self) -> None:
        with patch("jarvis.voice.local_voice.natural_voice_available", return_value=True):
            self.assertEqual(LocalVoiceService(LocalVoiceConfig()).status()["voices"], list(VOICES))
            custom = LocalVoiceService(LocalVoiceConfig(piper_executable="piper", piper_model="voice.onnx"))
            self.assertEqual(custom.status()["voices"], [])

    def test_service_uses_the_natural_voice_and_hides_its_errors(self) -> None:
        service = LocalVoiceService(LocalVoiceConfig())
        with patch("jarvis.voice.local_voice.natural_voice_available", return_value=True), \
                patch("jarvis.voice.local_voice.natural_voice.synthesize", side_effect=RuntimeError("C:\\secret")) as run:
            with self.assertRaises(LocalVoiceExecutionError) as error:
                service.synthesize("Bonjour.")
            run.assert_called_once_with("Bonjour.", voice=DEFAULT_VOICE, language="fr")
            with self.assertRaises(LocalVoiceInputError):
                service.synthesize("Bonjour.", voice="../x")
        self.assertNotIn("secret", str(error.exception))

    def _archive(self, names) -> tuple[str, str]:
        path = self.root / "voice.tar.bz2"
        with tarfile.open(path, "w:bz2") as archive:
            for name in names:
                member = tarfile.TarInfo(name)
                member.size = 4
                archive.addfile(member, io.BytesIO(b"data"))
        return path.as_uri(), hashlib.sha256(path.read_bytes()).hexdigest()

    def test_install_keeps_only_the_expected_files(self) -> None:
        url, digest = self._archive([f"pack/{name}" for name in MODEL_FILES] + ["../../escaped.txt", "pack/other.py"])
        install.install_model(url, digest)
        self.assertEqual({path.name for path in natural_voice.model_dir().iterdir()}, set(MODEL_FILES))
        self.assertTrue(natural_voice.model_installed())
        self.assertEqual([path.name for path in natural_voice.model_dir().parent.iterdir()], ["supertonic-3"])

    def test_install_refuses_a_changed_or_incomplete_file(self) -> None:
        url, digest = self._archive([f"pack/{name}" for name in MODEL_FILES[1:]])
        for expected in ("0" * 64, digest):
            with self.assertRaises(RuntimeError):
                install.install_model(url, expected)
        self.assertFalse(natural_voice.model_dir().exists())

    def test_failed_install_is_reported_without_a_trace(self) -> None:
        with patch.object(install, "engine_installed", return_value=True), \
                patch.object(install, "install_model", side_effect=OSError("hors ligne")), \
                patch("builtins.print") as output:
            self.assertEqual(install.main(), 1)
        self.assertIn("hors ligne", output.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
