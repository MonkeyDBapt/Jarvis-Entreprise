"""Load safe, persistent custom resource metadata for the generic catalog.

This registry is descriptive only: it never defines executable code, permissions,
provider endpoints, credentials, or arbitrary configuration.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path


from .resource import ResourceDescriptor, ResourceKind

MAX_FILE_BYTES = 1_048_576
MAX_RESOURCES = 500
MAX_CAPABILITIES = 32
_ID_PATTERN = re.compile(r"^custom/[A-Za-z0-9][A-Za-z0-9._/-]{0,120}$")
_CAPABILITY_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")
_SUSPICIOUS_TEXT_PATTERN = re.compile(
    r"(?:[a-z][a-z0-9+.-]*://|(?:api[_-]?key|access[_-]?token|refresh[_-]?token|auth[_-]?token|bearer[_-]?token|client[_-]?secret|private[_-]?key|authorization|credential|password)\s*[:=])",
    re.IGNORECASE,
)
_ALLOWED_KINDS = {
    ResourceKind.SERVICE,
    ResourceKind.FILE,
    ResourceKind.MEMORY,
    ResourceKind.INTERNET,
    ResourceKind.ENVIRONMENT,
    ResourceKind.OTHER,
}
_ALLOWED_ENTRY_KEYS = {"id", "kind", "name", "description", "capabilities", "enabled"}


def custom_resource_config_path(path: str | Path | None = None) -> Path:
    """Resolve the optional custom-resource metadata file without creating it."""
    if path is not None:
        return Path(path).expanduser().resolve()
    configured = os.environ.get("JARVIS_CUSTOM_RESOURCES_CONFIG")
    if configured:
        return Path(configured).expanduser().resolve()
    data_root = Path(os.environ.get("JARVIS_DATA_DIR", ".data")).expanduser().resolve()
    return (data_root / "resources.json").resolve()


def load_custom_resource_descriptors(
    path: str | Path | None = None,
) -> list[ResourceDescriptor]:
    """Load metadata-only custom resources; a missing file means an empty registry."""
    config_path = custom_resource_config_path(path)
    if not config_path.exists():
        return []
    try:
        if config_path.stat().st_size > MAX_FILE_BYTES:
            raise ValueError(f"Le registre de ressources personnalisées dépasse {MAX_FILE_BYTES} octets.")
        document = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError(f"Impossible de lire le registre de ressources '{config_path}'.") from exc

    if not isinstance(document, dict):
        raise ValueError("Le registre de ressources doit être un objet JSON.")
    unknown_root_keys = set(document) - {"version", "resources"}
    if unknown_root_keys:
        raise ValueError("Clés inconnues dans le registre de ressources : " + ", ".join(sorted(unknown_root_keys)))
    if type(document.get("version", 1)) is not int or document.get("version", 1) != 1:
        raise ValueError("Version de registre de ressources non prise en charge ; version attendue : 1.")
    entries = document.get("resources")
    if not isinstance(entries, list):
        raise ValueError("La clé 'resources' doit être une liste.")
    if len(entries) > MAX_RESOURCES:
        raise ValueError(f"Le registre ne peut pas contenir plus de {MAX_RESOURCES} ressources.")

    descriptors: list[ResourceDescriptor] = []
    seen_ids: set[str] = set()
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f"La ressource à l'index {index} doit être un objet JSON.")
        unknown_keys = set(entry) - _ALLOWED_ENTRY_KEYS
        if unknown_keys:
            raise ValueError(
                f"Champs non autorisés dans la ressource {index} : " + ", ".join(sorted(unknown_keys))
            )

        resource_id = entry.get("id")
        if not isinstance(resource_id, str) or not _ID_PATTERN.fullmatch(resource_id):
            raise ValueError(f"L'identifiant de la ressource {index} doit commencer par 'custom/' et être sûr.")
        if any(part in {"", ".", ".."} for part in resource_id.removeprefix("custom/").split("/")):
            raise ValueError(f"L'identifiant de la ressource {index} contient un segment de chemin invalide.")
        if resource_id in seen_ids:
            raise ValueError(f"Identifiant de ressource personnalisé dupliqué : {resource_id}.")
        seen_ids.add(resource_id)

        raw_kind = entry.get("kind")
        try:
            kind = ResourceKind(raw_kind)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Type de ressource invalide à l'index {index}.") from exc
        if kind not in _ALLOWED_KINDS:
            raise ValueError(
                f"Le type '{kind.value}' est réservé aux registres spécialisés et ne peut pas être déclaré ici."
            )

        name = entry.get("name")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 120:
            raise ValueError(f"Le nom de la ressource {resource_id} doit contenir de 1 à 120 caractères.")
        description = entry.get("description", "")
        if not isinstance(description, str) or len(description) > 500:
            raise ValueError(f"La description de la ressource {resource_id} dépasse 500 caractères.")
        if _SUSPICIOUS_TEXT_PATTERN.search(name) or _SUSPICIOUS_TEXT_PATTERN.search(description):
            raise ValueError(
                f"Le texte de la ressource {resource_id} semble contenir une URL ou un secret ; "
                "seules des métadonnées descriptives sont autorisées."
            )

        raw_capabilities = entry.get("capabilities", [])
        if not isinstance(raw_capabilities, list) or len(raw_capabilities) > MAX_CAPABILITIES:
            raise ValueError(f"La liste des capacités de {resource_id} est invalide.")
        capabilities: list[str] = []
        for capability in raw_capabilities:
            if not isinstance(capability, str) or not _CAPABILITY_PATTERN.fullmatch(capability):
                raise ValueError(f"Capacité invalide pour la ressource {resource_id}.")
            if capability not in capabilities:
                capabilities.append(capability)

        enabled = entry.get("enabled", True)
        if not isinstance(enabled, bool):
            raise ValueError(f"Le champ 'enabled' de {resource_id} doit être booléen.")

        descriptors.append(
            ResourceDescriptor(
                id=resource_id,
                kind=kind,
                name=name.strip(),
                description=description.strip(),
                capabilities=tuple(capabilities),
                metadata={"catalog_source": "custom_resource_registry"},
                enabled=enabled,
            )
        )
    return descriptors


__all__ = ["custom_resource_config_path", "load_custom_resource_descriptors"]
