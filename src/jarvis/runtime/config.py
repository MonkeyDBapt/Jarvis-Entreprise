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
    return int(value) if value else default


__all__ = ["data_dir", "hermes_dir", "uv_executable", "bind_host", "bind_port"]
