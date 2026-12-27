"""Display choices left by the browser for Valko.exe, whose window has its own storage."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from jarvis.runtime.config import data_dir

_NAME = re.compile(r"(?:jarvis|valko)-[a-z-]{1,60}")
MAX_CHOICES = 30


def _path() -> Path:
    return data_dir() / "ui-preferences.json"


def _checked(values: object) -> dict[str, str]:
    if not isinstance(values, dict) or len(values) > MAX_CHOICES:
        raise ValueError("Réglages d'affichage illisibles.")
    for name, value in values.items():
        if not isinstance(name, str) or not _NAME.fullmatch(name) or not isinstance(value, str):
            raise ValueError("Réglages d'affichage illisibles.")
    return values


def load_preferences() -> dict[str, str]:
    try:
        return _checked(json.loads(_path().read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return {}


def save_preferences(values: object) -> None:
    text = json.dumps(_checked(values), ensure_ascii=False)
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


__all__ = ["load_preferences", "save_preferences"]
