"""Add an installed Ollama model to the declared models, or take one out of the list.

Nothing is downloaded, and nothing is deleted from Ollama: only the list Valko chooses from changes.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from .config_cli import _slug, _write_config
from .config_loader import load_model_registry, model_config_path
from .model import ModelCapability, ModelType

_lock = threading.Lock()


def _read(path: Path) -> dict[str, Any]:
    # Validates the whole file first: an invalid registry is never rewritten.
    load_model_registry(path)
    if not path.exists():
        return {"version": 1, "models": []}
    return json.loads(path.read_text(encoding="utf-8"))


def declare_ollama_model(name: str, root: str, path: str | Path | None = None) -> str:
    """Declare one model already installed in the Ollama server at ``root`` and return its id."""
    target = model_config_path(path)
    with _lock:
        document = _read(target)
        entries = document["models"]
        for entry in entries:
            if entry["provider"] == "ollama" and entry["model_id"] == name:
                return entry["id"]
        taken = {entry["id"] for entry in entries}
        base = stable_id = "ollama-" + _slug(name)
        suffix = 2
        while stable_id in taken:
            stable_id = f"{base}-{suffix}"
            suffix += 1
        entries.append({
            "id": stable_id,
            "name": name,
            "provider": "ollama",
            "model_id": name,
            "model_type": ModelType.LLM.value,
            "capabilities": [ModelCapability.TEXT_GENERATION.value],
            "configuration": {
                "provider_configuration": {
                    "hermes_provider": "custom",
                    "base_url": root + "/v1",
                    "api_mode": "chat_completions",
                }
            },
        })
        _write_config(target, document)
    return stable_id


def withdraw_model(model_id: str, path: str | Path | None = None) -> None:
    """Remove one declared model from the list. Raises KeyError when it is not declared."""
    target = model_config_path(path)
    with _lock:
        document = _read(target)
        kept = [entry for entry in document["models"] if entry["id"] != model_id]
        if len(kept) == len(document["models"]):
            raise KeyError(model_id)
        document["models"] = kept
        _write_config(target, document)


__all__ = ["declare_ollama_model", "withdraw_model"]
