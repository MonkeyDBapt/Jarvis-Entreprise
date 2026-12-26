"""Install the natural voice: ``python -m jarvis.voice.install``.

Run by the one-line installer. Nothing is downloaded again once it is in place.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

from .natural_voice import MODEL_FILES, model_dir, model_installed

ENGINE = "sherpa-onnx"
ENGINE_VERSION = "2.0.4"
ARCHIVE_URL = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/"
    "sherpa-onnx-supertonic-3-tts-int8-2026-05-11.tar.bz2"
)
ARCHIVE_SHA256 = "82fa96f91c4ef8abaae3a14a3f4153facf88bed821d1f7331cec2700f432c427"


def engine_installed() -> bool:
    try:
        return importlib.metadata.version(ENGINE) == ENGINE_VERSION
    except importlib.metadata.PackageNotFoundError:
        return False


def install_engine() -> None:
    subprocess.run(
        [
            sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
            "--only-binary", ":all:", f"{ENGINE}=={ENGINE_VERSION}",
        ],
        check=True,
    )


def install_model(url: str = ARCHIVE_URL, sha256: str = ARCHIVE_SHA256) -> None:
    target = model_dir()
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".download-") as directory:
        archive = Path(directory) / "voice.tar.bz2"
        digest = hashlib.sha256()
        with urllib.request.urlopen(url, timeout=60) as response, archive.open("wb") as file:
            while block := response.read(1024 * 1024):
                digest.update(block)
                file.write(block)
        if digest.hexdigest() != sha256:
            raise RuntimeError("le fichier de la voix reçu n'est pas celui attendu")
        unpacked = Path(directory) / "voice"
        unpacked.mkdir()
        wanted = {*MODEL_FILES, "LICENSE"}
        # Only the expected names are written, so the archive cannot reach another folder.
        with tarfile.open(archive, "r:bz2") as content:
            for member in content:
                name = member.name.rsplit("/", 1)[-1]
                if member.isfile() and name in wanted:
                    with content.extractfile(member) as source, (unpacked / name).open("wb") as file:
                        shutil.copyfileobj(source, file)
        missing = [name for name in MODEL_FILES if not (unpacked / name).is_file()]
        if missing:
            raise RuntimeError("il manque des fichiers dans la voix : " + ", ".join(missing))
        if target.exists():
            shutil.rmtree(target)
        unpacked.replace(target)


def main() -> int:
    try:
        if not engine_installed():
            print("Installation du moteur de la voix naturelle...", flush=True)
            install_engine()
        if not model_installed():
            print("Téléchargement de la voix naturelle (129 Mo, une seule fois)...", flush=True)
            install_model()
    except (OSError, RuntimeError, subprocess.CalledProcessError, tarfile.TarError) as exc:
        print(f"La voix naturelle n'a pas pu être installée : {exc}")
        return 1
    print("La voix naturelle est prête.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
