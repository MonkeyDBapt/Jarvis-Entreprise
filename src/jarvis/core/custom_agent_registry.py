"""Persistent, safe declarations for model-backed custom JARVIS agents."""
from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path

from .organization import Agent

MAX_FILE_BYTES = 1_048_576
MAX_AGENTS = 100
MAX_CAPABILITIES = 32
_ID_PATTERN = re.compile(r"^custom/[A-Za-z0-9][A-Za-z0-9._/-]{0,120}$")
_CAPABILITY_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")
_SUSPICIOUS_TEXT_PATTERN = re.compile(
    r"(?:[a-z][a-z0-9+.-]*://|(?:api[_-]?key|access[_-]?token|refresh[_-]?token|auth[_-]?token|bearer[_-]?token|client[_-]?secret|private[_-]?key|authorization|credential|password)\s*[:=])",
    re.IGNORECASE,
)
_ALLOWED_ENTRY_KEYS = {"id", "name", "role", "description", "capabilities", "model", "enabled"}


def _has_control_characters(value: str) -> bool:
    return any(\n        ord(character) < 32\n        or ord(character) == 127\n        or 0xD800 <= ord(character) <= 0xDFFF\n        for character in value\n    )


def custom_agent_config_path(path: str | Path | None = None) -> Path:
    """Resolve the custom-agent manifest path without creating it."""
    if path is not None:
        return Path(path).expanduser().resolve()
    configured = os.environ.get("JARVIS_CUSTOM_AGENTS_CONFIG")
    if configured:
        return Path(configured).expanduser().resolve()
    data_root = Path(os.environ.get("JARVIS_DATA_DIR", ".data")).expanduser().resolve()
    return (data_root / "agents.json").resolve()


def load_custom_agent_manifest(path: str | Path | None = None) -> dict[str, object]:
    """Load the validated editable manifest, including disabled profiles."""
    config_path = custom_agent_config_path(path)
    if not config_path.exists():
        return {"version": 1, "agents": []}
    load_custom_agent_definitions(config_path)  # Validate every profile before exposing its fields.
    try:
        document = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("Impossible de lire le registre d'agents personnalisés.") from exc
    if not isinstance(document, dict):
        raise ValueError("Le registre d'agents doit être un objet JSON.")
    return document


def save_custom_agent_manifest(
    document: object,
    path: str | Path | None = None,
) -> dict[str, object]:
    """Validate and atomically save a custom-agent manifest."""
    if not isinstance(document, dict):
        raise ValueError("Le registre d'agents doit être un objet JSON.")
    try:
        serialized = json.dumps(document, ensure_ascii=False, indent=2) + "\n"
    except (TypeError, ValueError, RecursionError, UnicodeError) as exc:
        raise ValueError("Le registre d'agents ne peut pas être sérialisé en JSON.") from exc
    if len(serialized.encode("utf-8")) > MAX_FILE_BYTES:
        raise ValueError(f"Le registre d'agents personnalisés dépasse {MAX_FILE_BYTES} octets.")

    config_path = custom_agent_config_path(path)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            prefix=config_path.name + ".",
            suffix=".tmp",
            dir=config_path.parent,
            delete=False,
        ) as handle:
            temporary_path = Path(handle.name)
            handle.write(serialized)
        load_custom_agent_definitions(temporary_path)
        os.replace(temporary_path, config_path)
        temporary_path = None
    except (OSError, TypeError, ValueError) as exc:
        if isinstance(exc, ValueError):
            raise
        raise ValueError("Impossible d'enregistrer le registre d'agents personnalisés.") from exc
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return load_custom_agent_manifest(config_path)


def load_custom_agent_definitions(path: str | Path | None = None) -> list[Agent]:
    """Load validated custom-agent definitions; disabled agents are not returned."""
    config_path = custom_agent_config_path(path)
    if not config_path.exists():
        return []
    try:
        if config_path.stat().st_size > MAX_FILE_BYTES:
            raise ValueError(f"Le registre d'agents personnalisés dépasse {MAX_FILE_BYTES} octets.")
        document = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError(f"Impossible de lire le registre d'agents personnalisés '{config_path}'.") from exc

    if not isinstance(document, dict):
        raise ValueError("Le registre d'agents doit être un objet JSON.")
    unknown_root_keys = set(document) - {"version", "agents"}
    if unknown_root_keys:
        raise ValueError("Clés inconnues dans le registre d'agents : " + ", ".join(sorted(unknown_root_keys)))
    if type(document.get("version", 1)) is not int or document.get("version", 1) != 1:
        raise ValueError("Version de registre d'agents non prise en charge ; version attendue : 1.")
    entries = document.get("agents")
    if not isinstance(entries, list):
        raise ValueError("La clé 'agents' doit être une liste.")
    if len(entries) > MAX_AGENTS:
        raise ValueError(f"Le registre ne peut pas contenir plus de {MAX_AGENTS} agents personnalisés.")

    agents: list[Agent] = []
    seen_ids: set[str] = set()
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f"L'agent à l'index {index} doit être un objet JSON.")
        unknown_keys = set(entry) - _ALLOWED_ENTRY_KEYS
        if unknown_keys:
            raise ValueError(
                f"Champs non autorisés dans l'agent {index} : " + ", ".join(sorted(unknown_keys))
            )

        agent_id = entry.get("id")
        if not isinstance(agent_id, str) or not _ID_PATTERN.fullmatch(agent_id):
            raise ValueError(f"L'identifiant de l'agent {index} doit commencer par 'custom/' et être sûr.")
        if any(part in {"", ".", ".."} for part in agent_id.removeprefix("custom/").split("/")):
            raise ValueError(f"L'identifiant de l'agent {index} contient un segment invalide.")
        if agent_id in seen_ids:
            raise ValueError(f"Identifiant d'agent personnalisé dupliqué : {agent_id}.")
        seen_ids.add(agent_id)

        name = entry.get("name")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 120:
            raise ValueError(f"Le nom de {agent_id} doit contenir de 1 à 120 caractères.")
        role = entry.get("role", "general assistant")
        if not isinstance(role, str) or not role.strip() or len(role.strip()) > 120:
            raise ValueError(f"Le rôle de {agent_id} doit contenir de 1 à 120 caractères.")
        description = entry.get("description", "")
        if not isinstance(description, str) or len(description) > 500:
            raise ValueError(f"La description de {agent_id} dépasse 500 caractères.")
        if any(
            _has_control_characters(value) or _SUSPICIOUS_TEXT_PATTERN.search(value)
            for value in (name, role, description)
        ):
            raise ValueError(
                f"Le texte de {agent_id} contient des caractères de contrôle, une URL "
                "ou un motif de secret interdit."
            )

        raw_capabilities = entry.get("capabilities", [])
        if not isinstance(raw_capabilities, list) or len(raw_capabilities) > MAX_CAPABILITIES:
            raise ValueError(f"La liste des capacités de {agent_id} est invalide.")
        capabilities: list[str] = []
        for capability in raw_capabilities:
            if not isinstance(capability, str) or not _CAPABILITY_PATTERN.fullmatch(capability):
                raise ValueError(f"Capacité invalide pour {agent_id}.")
            if capability not in capabilities:
                capabilities.append(capability)

        model = entry.get("model", "")
        if not isinstance(model, str) or len(model.strip()) > 200:
            raise ValueError(f"Le modèle de {agent_id} doit être une chaîne de 200 caractères maximum.")
        if _has_control_characters(model) or (model and _SUSPICIOUS_TEXT_PATTERN.search(model)):
            raise ValueError(
                f"Le modèle de {agent_id} contient des caractères de contrôle, une URL "
                "ou un motif de secret interdit."
            )
        enabled = entry.get("enabled", True)
        if not isinstance(enabled, bool):
            raise ValueError(f"Le champ 'enabled' de {agent_id} doit être booléen.")

        if not enabled:
            continue
        configuration = {"model": model.strip()} if model.strip() else {}
        agents.append(Agent(
            id=agent_id,
            name=name.strip(),
            role=role.strip(),
            description=description.strip(),
            capabilities=capabilities,
            configuration=configuration,
        ))
    return agents


__all__ = ["custom_agent_config_path", "load_custom_agent_definitions", "load_custom_agent_manifest", "save_custom_agent_manifest"]
