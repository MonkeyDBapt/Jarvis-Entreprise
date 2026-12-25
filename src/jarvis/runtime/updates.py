"""Compare the installed version with the one published on GitHub, only when asked."""

from __future__ import annotations

import os
import re
from pathlib import Path
from urllib.request import Request, urlopen

from jarvis import __version__


# The changelog of the main branch gives both the published version and what it brings.
CHANGELOG_URL = "https://raw.githubusercontent.com/MonkeyDBapt/Jarvis-Entreprise/main/CHANGELOG.md"
# Updates JARVIS, its Python packages and Hermes in the current folder, then starts it.
WINDOWS_UPDATE = "irm https://raw.githubusercontent.com/MonkeyDBapt/Jarvis-Entreprise/main/scripts/install.ps1 | iex"
DOWNLOAD_URL = "https://github.com/MonkeyDBapt/Jarvis-Entreprise/archive/refs/heads/main.zip"
TIMEOUT_SECONDS = 10
MAX_CHANGELOG_BYTES = 1_000_000
_VERSION_HEADING = re.compile(r"^## (\d+)\.(\d+)\.(\d+)[ \t]*\r?$", re.MULTILINE)


class UpdateCheckError(RuntimeError):
    """The published version could not be read."""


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


def check_for_updates() -> dict[str, object]:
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
        "steps": _install_steps(Path(__file__).resolve().parents[3]),
        "download_url": DOWNLOAD_URL,
    }


__all__ = ["UpdateCheckError", "check_for_updates"]
