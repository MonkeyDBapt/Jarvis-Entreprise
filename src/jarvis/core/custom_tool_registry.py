"""Persistent, safe declarations for custom tools backed by approved adapters.

This registry does not load Python, shell commands, URLs, credentials, or arbitrary
configuration. A custom tool can only alias one of the built-in, sandboxed adapters.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path

from .tool import Tool

MAX_FILE_BYTES = 1_048_576
MAX_TOOLS = 100
MAX_CAPABILITIES = 32
_ID_PATTERN = re.compile(r"^custom/[A-Za-z0-9][A-Za-z0-9._/-]{0,120}$")
_CAPABILITY_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")
_SUSPICIOUS_TEXT_PATTERN = re.compile(
    r"(?:[a-z][a-z0-9+.-]*://|(?:api[_-]?key|access[_-]?token|refresh[_-]?token|auth[_-]?token|bearer[_-]?token|client[_-]?secret|private[_-]?key|authorization|credential|password)\s*[:=])",
    re.IGNORECASE,
)
_ADAPTER_RISK = {
    "file_read": "medium",
    "http_get": "medium",
    "github_read": "medium",
    "system_info": "low",
}
_ALLOWED_ENTRY_KEYS = {"id", "name", "description", "adapter", "capabilities", "enabled"}


def custom_tool_config_path(path: str | Path | None = None) -> Path:
    """Resolve the custom tool manifest path without creating it."""
    if path is not None:
        return Path(path).expanduser().resolve()
    configured = os.environ.get("JARVIS_CUSTOM_TOOLS_CONFIG")
    if configured:
        return Path(configured).expanduser().resolve()
    data_root = Path(os.environ.get("JARVIS_DATA_DIR", ".data")).expanduser().resolve()
    return (data_root / "tools.json").resolve()


def load_custom_tool_manifest(path: str | Path | None = None) -> dict[str, object]:
    """Load the validated editable manifest, including disabled custom tools."""
    config_path = custom_tool_config_path(path)
    if not config_path.exists():
        return {"version": 1, "tools": []}
    load_custom_tool_definitions(config_path)
    try:
        document = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("Impossible de lire le registre d'outils personnalisés.") from exc
    if not isinstance(document, dict):
        raise ValueError("Le registre d'outils doit être un objet JSON.")
    return document


def save_custom_tool_manifest(
    document: object,
    path: str | Path | None = None,
) -> dict[str, object]:
    """Validate and atomically save a custom-tool manifest."""
    if not isinstance(document, dict):
        raise ValueError("Le registre d'outils doit être un objet JSON.")
    try:
        serialized = json.dumps(document, ensure_ascii=False, indent=2) + "\\n"
    except (TypeError, ValueError, RecursionError, UnicodeError) as exc:
        raise ValueError("Le registre d'outils ne peut pas être sérialisé en JSON.") from exc
    if len(serialized.encode("utf-8")) > MAX_FILE_BYTES:
        raise ValueError(f"Le registre d'outils personnalisés dépasse {MAX_FILE_BYTES} octets.")

    config_path = custom_tool_config_path(path)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\\n",
            prefix=config_path.name + ".", suffix=".tmp",
            dir=config_path.parent, delete=False,
        ) as handle:
            temporary_path = Path(handle.name)
            handle.write(serialized)
        load_custom_tool_definitions(temporary_path)
        os.replace(temporary_path, config_path)
        temporary_path = None
    except (OSError, TypeError, ValueError) as exc:
        if isinstance(exc, ValueError):
            raise
        raise ValueError("Impossible d'enregistrer le registre d'outils personnalisés.") from exc
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return load_custom_tool_manifest(config_path)


def load_custom_tool_definitions(path: str | Path | None = None) -> list[Tool]:
    """Load validated tool declarations; a missing file means no custom tools."""
    config_path = custom_tool_config_path(path)
    if not config_path.exists():
        return []
    try:
        if config_path.stat().st_size > MAX_FILE_BYTES:
            raise ValueError(f"Le registre d'outils personnalisés dépasse {MAX_FILE_BYTES} octets.")
        document = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError(f"Impossible de lire le registre d'outils personnalisés '{config_path}'.") from exc

    if not isinstance(document, dict):
        raise ValueError("Le registre d'outils doit être un objet JSON.")
    unknown_root_keys = set(document) - {"version", "tools"}
    if unknown_root_keys:
        raise ValueError("Clés inconnues dans le registre d'outils : " + ", ".join(sorted(unknown_root_keys)))
    if type(document.get("version", 1)) is not int or document.get("version", 1) != 1:
        raise ValueError("Version de registre d'outils non prise en charge ; version attendue : 1.")
    entries = document.get("tools")
    if not isinstance(entries, list):
        raise ValueError("La clé 'tools' doit être une liste.")
    if len(entries) > MAX_TOOLS:
        raise ValueError(f"Le registre ne peut pas contenir plus de {MAX_TOOLS} outils personnalisés.")

    tools: list[Tool] = []
    seen_ids: set[str] = set()
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f"L'outil à l'index {index} doit être un objet JSON.")
        unknown_keys = set(entry) - _ALLOWED_ENTRY_KEYS
        if unknown_keys:
            raise ValueError(
                f"Champs non autorisés dans l'outil {index} : " + ", ".join(sorted(unknown_keys))
            )

        tool_id = entry.get("id")
        if not isinstance(tool_id, str) or not _ID_PATTERN.fullmatch(tool_id):
            raise ValueError(f"L'identifiant de l'outil {index} doit commencer par 'custom/' et être sûr.")
        if any(part in {"", ".", ".."} for part in tool_id.removeprefix("custom/").split("/")):
            raise ValueError(f"L'identifiant de l'outil {index} contient un segment invalide.")
        if tool_id in seen_ids:
            raise ValueError(f"Identifiant d'outil personnalisé dupliqué : {tool_id}.")
        seen_ids.add(tool_id)

        name = entry.get("name")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 120:
            raise ValueError(f"Le nom de {tool_id} doit contenir de 1 à 120 caractères.")
        description = entry.get("description", "")
        if not isinstance(description, str) or len(description) > 500:
            raise ValueError(f"La description de {tool_id} dépasse 500 caractères.")
        if _SUSPICIOUS_TEXT_PATTERN.search(name) or _SUSPICIOUS_TEXT_PATTERN.search(description):
            raise ValueError(f"Le texte de {tool_id} contient une URL ou un motif de secret interdit.")

        adapter = entry.get("adapter")
        if not isinstance(adapter, str) or adapter not in _ADAPTER_RISK:
            raise ValueError(
                f"L'adaptateur de {tool_id} doit être l'un de : {', '.join(sorted(_ADAPTER_RISK))}."
            )

        raw_capabilities = entry.get("capabilities", [])
        if not isinstance(raw_capabilities, list) or len(raw_capabilities) > MAX_CAPABILITIES:
            raise ValueError(f"La liste des capacités de {tool_id} est invalide.")
        capabilities: list[str] = []
        for capability in raw_capabilities:
            if not isinstance(capability, str) or not _CAPABILITY_PATTERN.fullmatch(capability):
                raise ValueError(f"Capacité invalide pour {tool_id}.")
            if capability not in capabilities:
                capabilities.append(capability)

        enabled = entry.get("enabled", True)
        if not isinstance(enabled, bool):
            raise ValueError(f"Le champ 'enabled' de {tool_id} doit être booléen.")

        tools.append(Tool(
            id=tool_id,
            name=name.strip(),
            description=description.strip(),
            configuration={
                "adapter_type": adapter,
                "permission_action": "read",
                "permission_resource": f"tool:{tool_id}",
                "risk_level": _ADAPTER_RISK[adapter],
            },
            capabilities=tuple(capabilities),
            enabled=enabled,
        ))
    return tools


__all__ = ["custom_tool_config_path", "load_custom_tool_definitions", "load_custom_tool_manifest", "save_custom_tool_manifest"]
