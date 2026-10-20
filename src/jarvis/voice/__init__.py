"""Optional local voice integrations; no engine or model is bundled or downloaded."""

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
