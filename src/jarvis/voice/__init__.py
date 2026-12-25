"""Local voice integrations; ``jarvis.voice.install`` adds the natural voice."""

from .local_voice import (
    LocalVoiceConfig,
    LocalVoiceError,
    LocalVoiceExecutionError,
    LocalVoiceInputError,
    LocalVoiceNotConfiguredError,
    LocalVoiceService,
)

__all__ = [
    "LocalVoiceConfig",
    "LocalVoiceError",
    "LocalVoiceExecutionError",
    "LocalVoiceInputError",
    "LocalVoiceNotConfiguredError",
    "LocalVoiceService",
]
