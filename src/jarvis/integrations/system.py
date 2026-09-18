"""Read-only host system information integration."""

from __future__ import annotations

import os
import platform


class SystemIntegration:
    """Expose bounded, non-destructive system information."""

    def info(self) -> dict[str, object]:
        return {
            "platform": platform.system(),
            "platform_release": platform.release(),
            "architecture": platform.machine(),
            "python_version": platform.python_version(),
            "cpu_count": os.cpu_count(),
        }
