"""Compare the installed version with the published one, and install it, only when asked."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from urllib.request import Request, urlopen

from jarvis import __version__
from jarvis.runtime.config import data_dir


# The changelog of the main branch gives both the published version and what it brings.
CHANGELOG_URL = "https://raw.githubusercontent.com/MonkeyDBapt/Jarvis-Entreprise/main/CHANGELOG.md"
# Updates JARVIS, its Python packages and Hermes in the current folder, then starts it.
WINDOWS_UPDATE = "irm https://raw.githubusercontent.com/MonkeyDBapt/Jarvis-Entreprise/main/scripts/install.ps1 | iex"
DOWNLOAD_URL = "https://github.com/MonkeyDBapt/Jarvis-Entreprise/archive/refs/heads/main.zip"
TIMEOUT_SECONDS = 10
MAX_CHANGELOG_BYTES = 1_000_000
ROOT = Path(__file__).resolve().parents[3]
# start_jarvis.ps1 always opens Valko on this port: another one means another way of starting it.
LAUNCHER_PORT = 8080
FAILURES = {
    "download": "Le téléchargement a échoué. Rien n'a changé : vérifiez la connexion Internet, puis réessayez.",
    "install": "La nouvelle version ne s'est pas installée. Valko a remis la version précédente.",
    "start": "La nouvelle version n'a pas démarré. Valko a remis la version précédente.",
}
INTERRUPTED = "La mise à jour s'est arrêtée avant la fin. Réessayez, ou utilisez la commande ci-dessous."
_VERSION_HEADING = re.compile(r"^## (\d+)\.(\d+)\.(\d+)[ \t]*\r?$", re.MULTILINE)


class UpdateCheckError(RuntimeError):
    """The published version could not be read."""


class UpdateInstallError(RuntimeError):
    """The update could not be started. Nothing was changed."""


def _download_changelog() -> str:
    request = Request(CHANGELOG_URL, headers={"User-Agent": "JARVIS-Enterprise", "Cache-Control": "no-cache"})
    with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        data = response.read(MAX_CHANGELOG_BYTES + 1)
    if len(data) > MAX_CHANGELOG_BYTES:
        raise ValueError("changelog too large")
    return data.decode("utf-8")


def _releases(changelog: str) -> list[tuple[tuple[int, ...], str]]:
    headings = list(_VERSION_HEADING.finditer(changelog))
    ends = [heading.start() for heading in headings[1:]] + [len(changelog)]
    return [
        (tuple(map(int, heading.groups())), changelog[heading.end() : end].strip())
        for heading, end in zip(headings, ends)
    ]


def _install_steps(root: Path) -> list[str]:
    """Commands updating this copy, or nothing when it was not cloned with Git."""
    if not (root / ".git").exists():
        return []
    if os.name == "nt":
        path = str(root).replace("'", "''")
        return [f"cd '{path}'", WINDOWS_UPDATE]
    return [f'cd "{root}"', "git pull", "bash scripts/setup_hermes.sh"]


def check_for_updates(port: int | None = None) -> dict[str, object]:
    """Return the published version, its changes and how to install it. Nothing is installed."""
    try:
        releases = _releases(_download_changelog())
    except (OSError, ValueError) as exc:
        raise UpdateCheckError("GitHub ne répond pas. Vérifiez la connexion Internet, puis réessayez.") from exc
    if not releases:
        raise UpdateCheckError("La liste des versions publiées est illisible.")
    installed = tuple(int(part) for part in __version__.split("."))
    newer = sorted((item for item in releases if item[0] > installed), reverse=True)
    latest = max(version for version, _ in releases)
    return {
        "installed": __version__,
        "latest": ".".join(map(str, latest)),
        "available": bool(newer),
        "changes": [{"version": ".".join(map(str, version)), "notes": notes} for version, notes in newer],
        "steps": _install_steps(ROOT),
        "installable": can_install(ROOT, port),
        "download_url": DOWNLOAD_URL,
    }


_process_lock = threading.Lock()
_process: subprocess.Popen[bytes] | None = None


def can_install(root: Path, port: int | None) -> bool:
    """Only the copy made and started by the official Windows scripts can replace itself."""
    return (
        os.name == "nt"
        and port == LAUNCHER_PORT
        and (root / ".git").exists()
        and (root / "scripts" / "update.ps1").is_file()
        and Path(sys.prefix).resolve() == (root / ".venv").resolve()
    )


def opened_by_app() -> bool:
    """Valko.exe sets this for the server it starts: nothing may then open a console."""
    return os.environ.get("JARVIS_APP") == "1"


def _status_file() -> Path:
    return data_dir() / "update-status.json"


def _on_main_branch(root: Path) -> bool:
    result = subprocess.run(
        ["git", "-C", str(root), "branch", "--show-current"], capture_output=True, text=True, timeout=20, check=False
    )
    return result.returncode == 0 and result.stdout.strip() == "main"


def start_update(port: int | None) -> None:
    """Run the update script: in its own window, or hidden when Valko.exe is open. It stops this server, then starts the new one."""
    global _process
    if not can_install(ROOT, port):
        raise UpdateInstallError("Cette copie de Valko ne peut pas se mettre à jour seule. Utilisez la commande affichée.")
    powershell = shutil.which("powershell.exe")
    if powershell is None or shutil.which("git") is None:
        raise UpdateInstallError("Git ou PowerShell est introuvable. Utilisez la commande affichée.")
    with _process_lock:
        if _process is not None and _process.poll() is None and update_status()["state"] == "running":
            raise UpdateInstallError("Une mise à jour est déjà en cours.")
        try:
            if not _on_main_branch(ROOT):
                raise UpdateInstallError("Ce dossier n'est pas sur la branche main. Rien n'a été modifié.")
            status = _status_file()
            status.parent.mkdir(parents=True, exist_ok=True)
            status.write_text('{"state": "running"}', encoding="utf-8")
            # The module path of PowerShell 7 would keep Windows PowerShell from loading its own modules.
            environment = {key: value for key, value in os.environ.items() if key.upper() != "PSMODULEPATH"}
            command = [
                powershell, "-NoProfile", "-ExecutionPolicy", "Bypass",
                "-File", str(ROOT / "scripts" / "update.ps1"),
                "-ServerPid", str(os.getpid()), "-StatusFile", str(status),
            ]
            if opened_by_app():
                with open(status.with_name("update.log"), "wb") as log:
                    _process = subprocess.Popen(
                        [*command, "-Quiet"],
                        cwd=ROOT,
                        env=environment,
                        stdin=subprocess.DEVNULL,
                        stdout=log,
                        stderr=subprocess.STDOUT,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
            else:
                _process = subprocess.Popen(
                    command,
                    cwd=ROOT,
                    env=environment,
                    creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
                )
        except (OSError, subprocess.SubprocessError) as exc:
            raise UpdateInstallError("La mise à jour n'a pas pu être lancée. Utilisez la commande affichée.") from exc


def update_status() -> dict[str, str]:
    """Return "none", "running" or "failed", with a sentence when it failed."""
    try:
        document = json.loads(_status_file().read_text(encoding="utf-8-sig"))
        state, reason = document.get("state"), document.get("reason")
    except (OSError, ValueError, AttributeError):
        return {"state": "none", "message": ""}
    if state == "failed":
        return {"state": "failed", "message": FAILURES.get(reason, INTERRUPTED)}
    if state != "running":
        return {"state": "none", "message": ""}
    if _process is not None and _process.poll() is not None:
        return {"state": "failed", "message": INTERRUPTED}
    return {"state": "running", "message": ""}


__all__ = ["UpdateCheckError", "UpdateInstallError", "can_install", "check_for_updates", "start_update", "update_status"]
