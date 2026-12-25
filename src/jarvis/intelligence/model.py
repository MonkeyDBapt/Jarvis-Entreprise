"""Declarative model definitions for the JARVIS intelligence domain."""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass, field
from enum import Enum
from typing import Mapping
from urllib.parse import urlsplit

from .configuration import ModelConfiguration


class ModelType(str, Enum):
    """Functional family of an AI model."""

    LLM = "llm"
    REASONING = "reasoning"
    EMBEDDING = "embedding"
    RERANKING = "reranking"
    MULTIMODAL = "multimodal"


class ModelCapability(str, Enum):
    """Capabilities that can be declared independently of a provider runtime."""

    TEXT_GENERATION = "text_generation"
    REASONING = "reasoning"
    TOOL_USE = "tool_use"
    VISION = "vision"
    AUDIO_INPUT = "audio_input"
    AUDIO_OUTPUT = "audio_output"
    EMBEDDINGS = "embeddings"
    RERANKING = "reranking"


# Hermes providers that serve local models, or only point to the Hermes default endpoint.
_NOT_ONLINE_PROVIDERS = frozenset({"auto", "custom", "lmstudio", "ollama"})


def _is_local_url(url: str) -> bool:
    try:
        host = urlsplit(url).hostname or ""
    except ValueError:
        return False
    if host == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_loopback or address.is_private


@dataclass(frozen=True)
class Model:
    """Declarative description of an AI model available to JARVIS.

    This model is intentionally independent from any provider SDK, runtime,
    credentials, orchestration workflow, or routing strategy.
    """

    id: str
    name: str
    provider: str
    model_id: str
    model_type: ModelType = ModelType.LLM
    capabilities: tuple[ModelCapability, ...] = ()
    configuration: ModelConfiguration | Mapping[str, object] = field(default_factory=ModelConfiguration)
    description: str = ""

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("L'identifiant du modèle ne peut pas être vide.")
        if not self.name.strip():
            raise ValueError("Le nom du modèle ne peut pas être vide.")
        if not self.provider.strip():
            raise ValueError("Le fournisseur du modèle ne peut pas être vide.")
        if not self.model_id.strip():
            raise ValueError("L'identifiant fournisseur du modèle ne peut pas être vide.")
        if len(set(self.capabilities)) != len(self.capabilities):
            raise ValueError("Les capacités du modèle ne peuvent pas être dupliquées.")
        if not isinstance(self.configuration, ModelConfiguration):
            values = dict(self.configuration)
            known_fields = {
                "endpoint",
                "context_limit",
                "temperature",
                "output_limit",
                "limits",
                "secret_refs",
                "provider_configuration",
            }
            typed_values = {key: values.pop(key) for key in tuple(values) if key in known_fields}
            typed_values["parameters"] = values
            object.__setattr__(self, "configuration", ModelConfiguration(**typed_values))

    def supports(self, capability: ModelCapability) -> bool:
        """Return whether the model declares the requested capability."""
        return capability in self.capabilities

    @property
    def online(self) -> bool:
        """Return whether using this model is known to send messages outside the local network."""
        settings = self.configuration.provider_configuration
        base_url = settings.get("base_url")
        if isinstance(base_url, str) and base_url.strip():
            return not _is_local_url(base_url.strip())
        provider = settings.get("hermes_provider")
        return (
            isinstance(provider, str)
            and bool(provider.strip())
            and provider.strip().lower() not in _NOT_ONLINE_PROVIDERS
        )


__all__ = ["Model", "ModelCapability", "ModelType"]
