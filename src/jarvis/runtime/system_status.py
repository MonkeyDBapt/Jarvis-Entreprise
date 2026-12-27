"""Read-only state of this computer for the home screen: memory, Hermes and Ollama."""

from __future__ import annotations

import ctypes
import json
import os
import re
import threading
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
# Short on purpose: a missing Ollama must not slow the screen down.
OLLAMA_TIMEOUT_SECONDS = 1.5
OLLAMA_CACHE_SECONDS = 10.0
MAX_RESPONSE_BYTES = 1_000_000
MAX_MODELS = 100
_HERMES_VERSION = re.compile(r'^version\s*=\s*"([0-9][0-9A-Za-z.+-]{0,30})"', re.MULTILINE)

_cache_lock = threading.Lock()
_cache: dict[tuple[str, ...], tuple[float, dict[str, object]]] = {}


class _WindowsMemory(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_uint32),
        ("dwMemoryLoad", ctypes.c_uint32),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("ullAvailExtendedVirtual", ctypes.c_uint64),
    ]


def _windows_memory() -> tuple[int, int] | None:
    status = _WindowsMemory()
    status.dwLength = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):  # type: ignore[attr-defined]
        return None
    return status.ullTotalPhys, status.ullAvailPhys


def _linux_memory(path: Path = Path("/proc/meminfo")) -> tuple[int, int] | None:
    values = dict(re.findall(r"^(MemTotal|MemAvailable):\s+(\d+) kB$", path.read_text(encoding="ascii"), re.MULTILINE))
    if len(values) != 2:
        return None
    return int(values["MemTotal"]) * 1024, int(values["MemAvailable"]) * 1024


def memory_usage() -> dict[str, int] | None:
    """Return total and used physical memory in bytes, or None when it cannot be read."""
    try:
        measured = _windows_memory() if os.name == "nt" else _linux_memory()
    except (OSError, ValueError, AttributeError):
        return None
    if measured is None or measured[0] <= 0:
        return None
    total, available = measured
    return {"total": total, "used": max(0, total - available)}


def hermes_version(hermes_dir: Path) -> str | None:
    """Return the version of the installed Hermes, without starting it."""
    try:
        found = _HERMES_VERSION.search((hermes_dir / "pyproject.toml").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return found.group(1) if found else None


def _get(url: str) -> dict[str, Any]:
    # A system proxy must never receive requests meant for a local server.
    with build_opener(ProxyHandler({})).open(url, timeout=OLLAMA_TIMEOUT_SECONDS) as response:
        payload = json.loads(response.read(MAX_RESPONSE_BYTES))
    if not isinstance(payload, dict) or not isinstance(payload.get("models"), list):
        raise ValueError("not an Ollama server")
    return payload


def _number(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def _read_ollama(root: str) -> list[dict[str, object]]:
    loaded = {
        item["name"]: item
        for item in _get(f"{root}/api/ps")["models"]
        if isinstance(item, dict) and isinstance(item.get("name"), str)
    }
    models = []
    for item in _get(f"{root}/api/tags")["models"][:MAX_MODELS]:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str):
            continue
        running = loaded.get(item["name"])
        models.append({
            "name": item["name"],
            "size": _number(item.get("size")),
            "loaded": running is not None,
            "memory": _number(running.get("size")) if running else None,
            "context": _number(running.get("context_length")) if running else None,
        })
    return models


def ollama_roots(base_urls: Iterable[str]) -> tuple[str, ...]:
    """Return the servers to ask: those of the declared local models, or the usual address."""
    roots = []
    for url in base_urls:
        try:
            parsed = urlsplit(url)
            port = f":{parsed.port}" if parsed.port else ""
        except ValueError:
            continue
        if parsed.scheme in {"http", "https"} and parsed.hostname:
            host = f"[{parsed.hostname}]" if ":" in parsed.hostname else parsed.hostname
            roots.append(f"{parsed.scheme}://{host}{port}")
    return tuple(dict.fromkeys(roots)) or (DEFAULT_OLLAMA_URL,)


def ollama_status(base_urls: Iterable[str] = ()) -> dict[str, object]:
    """Return the models Ollama has, and those in memory. Never loads or starts anything."""
    roots = ollama_roots(base_urls)
    # Held during the reading, so several open tabs ask Ollama only once.
    with _cache_lock:
        cached = _cache.get(roots)
        if cached is not None and time.monotonic() - cached[0] < OLLAMA_CACHE_SECONDS:
            return cached[1]
        status: dict[str, object] = {"reachable": False, "models": []}
        for root in roots:
            try:
                status = {"reachable": True, "models": _read_ollama(root)}
                break
            except (OSError, ValueError):
                continue
        _cache.clear()
        _cache[roots] = (time.monotonic(), status)
        return status


def find_ollama_model(name: str, base_urls: Iterable[str] = ()) -> str | None:
    """Return the address of the Ollama server that has this model, or None."""
    for root in ollama_roots(base_urls):
        try:
            if any(model["name"] == name for model in _read_ollama(root)):
                return root
        except (OSError, ValueError):
            continue
    return None


__all__ = ["find_ollama_model", "hermes_version", "memory_usage", "ollama_roots", "ollama_status"]
