"""Runtime configuration for JARVIS Enterprise.

Configuration is environment-driven so an installed package does not depend on
its source checkout layout.
"""

from __future__ import annotations

import os
from pathlib import Path


def data_dir() -> Path:
    return Path(os.environ.get("JARVIS_DATA_DIR", ".data")).expanduser().resolve()


def hermes_dir() -> Path:
    configured = os.environ.get("JARVIS_HERMES_DIR")
    return Path(configured).expanduser().resolve() if configured else data_dir().parent / ".runtime" / "hermes-agent"


def uv_executable() -> str:
    return os.environ.get("JARVIS_UV", "uv")


def bind_host(default: str = "127.0.0.1") -> str:
    return os.environ.get("JARVIS_HOST", default)


def bind_port(default: int = 8080) -> int:
    value = os.environ.get("JARVIS_PORT")
    if not value:
        return default
    try:
        port = int(value)
    except ValueError:
        port = -1
    if not 0 <= port <= 65535:
        raise SystemExit("JARVIS_PORT doit être un nombre entier entre 0 et 65535.")
    return port


def trusted_origins() -> frozenset[str]:
    """Return the exact extra browser origins allowed by the owner.

    Needed only when JARVIS is published through a reverse proxy or a forwarded
    port, for example ``JARVIS_TRUSTED_ORIGINS=https://jarvis.example.com``.
    """
    raw = os.environ.get("JARVIS_TRUSTED_ORIGINS", "")
    return frozenset(item.strip().rstrip("/").lower() for item in raw.split(",") if item.strip())


__all__ = ["data_dir", "hermes_dir", "uv_executable", "bind_host", "bind_port", "trusted_origins"]
