"""Load a local, secret-free model registry configuration."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from jarvis.runtime.config import data_dir

from .model import Model, ModelCapability, ModelType
from .registry import ModelRegistry
from .strategy import ModelUsageRequest


_SECRET_FIELD_NAMES = {
    "api_key", "apikey", "access_token", "refresh_token", "auth_token",
    "password", "passwd", "authorization", "client_secret", "private_key",
    "credential", "credentials", "bearer_token",
}
_SECRET_FIELD_NORMALIZER = re.compile(r"[^a-z0-9]+")


def _reject_inline_secrets(value: object, *, location: str = "configuration") -> None:
    """Reject obvious inline credentials while permitting named secret references."""
    if isinstance(value, dict):
        for key, nested in value.items():
            raw_key = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", str(key))
            normalized = _SECRET_FIELD_NORMALIZER.sub("_", raw_key.casefold()).strip("_")
            if normalized in _SECRET_FIELD_NAMES:
                raise ValueError(
                    f"Le champ '{location}.{key}' ressemble à un secret intégré. "
                    "Utilisez 'secret_refs' pour référencer un secret géré hors du registre."
                )
            # Secret references must be explicit external references, never raw values.
            if normalized == "secret_refs":
                if not isinstance(nested, dict):
                    raise ValueError(f"'{location}.{key}' doit être un objet de références externes.")
                for secret_name, reference in nested.items():
                    if not isinstance(reference, str) or not reference.strip():
                        raise ValueError(
                            f"La référence '{location}.{key}.{secret_name}' doit être un texte non vide."
                        )
                    scheme, separator, target = reference.strip().partition(":")
                    normalized_scheme = scheme.casefold()
                    valid = (
                        (normalized_scheme == "env" and bool(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", target)))
                        or (normalized_scheme == "keyring" and bool(target.strip()))
                        or (normalized_scheme == "secret" and separator == ":" and target.startswith("//") and bool(target[2:].strip("/")))
                    )
                    if not valid:
                        raise ValueError(
                            f"La référence '{location}.{key}.{secret_name}' doit utiliser "
                            "env:NOM_VARIABLE, keyring:service/compte ou secret://coffre/nom."
                        )
                continue
            _reject_inline_secrets(nested, location=f"{location}.{key}")
    elif isinstance(value, (list, tuple)):
        for index, nested in enumerate(value):
            _reject_inline_secrets(nested, location=f"{location}[{index}]")


def model_config_path(path: str | Path | None = None) -> Path:
    """Return the configured model registry path without creating files."""
    if path is not None:
        return Path(path).expanduser().resolve()
    configured = os.environ.get("JARVIS_MODELS_CONFIG")
    if configured:
        return Path(configured).expanduser().resolve()
    return (data_dir() / "models.json").resolve()


def load_model_registry(path: str | Path | None = None) -> ModelRegistry:
    """Load declared models; a missing file means automatic routing is disabled."""
    config_path = model_config_path(path)
    registry = ModelRegistry()
    if not config_path.exists():
        return registry

    try:
        document = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Impossible de lire le registre de modèles '{config_path}': {exc}") from exc

    if not isinstance(document, dict):
        raise ValueError("Le fichier de modèles doit contenir un objet JSON avec une clé 'models'.")
    unknown_root_keys = set(document) - {"version", "models"}
    if unknown_root_keys:
        raise ValueError("Clés inconnues dans le registre de modèles : " + ", ".join(sorted(unknown_root_keys)))
    if document.get("version", 1) != 1:
        raise ValueError("Version de registre de modèles non prise en charge ; version attendue : 1.")
    entries = document.get("models")
    if not isinstance(entries, list):
        raise ValueError("La clé 'models' doit être une liste.")

    allowed_model_keys = {
        "id", "name", "provider", "model_id", "model_type",
        "capabilities", "description", "configuration",
    }
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f"Le modèle à l'index {index} doit être un objet JSON.")
        unknown_keys = set(entry) - allowed_model_keys
        if unknown_keys:
            raise ValueError(
                f"Clés inconnues pour le modèle à l'index {index} : " + ", ".join(sorted(unknown_keys))
            )
        for required in ("id", "name", "provider", "model_id"):
            if not isinstance(entry.get(required), str) or not entry[required].strip():
                raise ValueError(f"Le modèle à l'index {index} doit définir '{required}' comme texte non vide.")
        if entry["model_id"].startswith(("REMPLACER_", "REPLACE_WITH_")):
            raise ValueError(
                f"Le modèle '{entry['id']}' utilise encore un identifiant d'exemple ; "
                "remplacez-le par l'identifiant réel configuré dans Hermes."
            )

        raw_capabilities = entry.get("capabilities", [])
        if not isinstance(raw_capabilities, list) or any(not isinstance(value, str) for value in raw_capabilities):
            raise ValueError(f"Les capacités du modèle à l'index {index} doivent être une liste de textes.")
        configuration: Any = entry.get("configuration", {})
        if not isinstance(configuration, dict):
            raise ValueError(f"La configuration du modèle à l'index {index} doit être un objet JSON.")
        _reject_inline_secrets(configuration)

        try:
            model = Model(
                id=entry["id"],
                name=entry["name"],
                provider=entry["provider"],
                model_id=entry["model_id"],
                model_type=ModelType(entry.get("model_type", ModelType.LLM.value)),
                capabilities=tuple(ModelCapability(value) for value in raw_capabilities),
                configuration=configuration,
                description=str(entry.get("description", "")),
            )
            registry.register(model)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Configuration invalide pour le modèle '{entry.get('id', index)}': {exc}") from exc

    return registry


def model_usage_for_selection(model_id: str, path: str | Path | None = None) -> ModelUsageRequest:
    """Resolve a user-selected registry ID into a constrained model request."""
    if not isinstance(model_id, str) or not model_id.strip():
        raise ValueError("model_selection_id doit être un identifiant non vide.")
    registry = load_model_registry(path)
    try:
        model = registry.get(model_id)
    except KeyError as exc:
        raise ValueError(f"Le modèle '{model_id}' n'est pas déclaré dans le registre local.") from exc
    if not model.supports(ModelCapability.TEXT_GENERATION):
        raise ValueError(f"Le modèle '{model_id}' n'est pas déclaré pour la génération de texte.")
    return ModelUsageRequest(
        model_id=model.id,
        model_type=model.model_type,
        required_capabilities=(ModelCapability.TEXT_GENERATION,),
    )


__all__ = ["load_model_registry", "model_config_path", "model_usage_for_selection"]
