"""JARVIS adapter for the isolated Hermes Agent runtime."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

from .config import hermes_dir as configured_hermes_dir, uv_executable as configured_uv_executable

from .config import hermes_dir as configured_hermes_dir, uv_executable


class HermesAdapter:
    """Invoke Hermes without mixing its dependency environment with JARVIS."""

    def __init__(self, hermes_dir: str | Path | None = None, uv_executable: str = "uv") -> None:
        self.hermes_dir = Path(hermes_dir or configured_hermes_dir()).resolve()
        self.bridge = Path(__file__).with_name("hermes_bridge.py")
        self.uv_executable = uv_executable or configured_uv_executable()

    def is_installed(self) -> bool:
        """Return whether the pinned Hermes runtime is installed locally."""
        return (self.hermes_dir / "run_agent.py").is_file() and self.bridge.is_file()

    def readiness(self) -> dict[str, object]:
        """Return local runtime readiness without contacting the model provider."""
        installed = (self.hermes_dir / "run_agent.py").is_file()
        bridge = self.bridge.is_file()
        ready = installed and bridge
        return {
            "ready": ready,
            "installed": installed,
            "bridge": bridge,
            "hermes_dir": str(self.hermes_dir),
            "reason": "ready" if ready else "Hermes runtime is not installed or the packaged bridge is unavailable",
        }

    def is_installed(self) -> bool:
        """Return whether the Hermes runtime is installed locally."""
        return (self.hermes_dir / "run_agent.py").is_file() and self.bridge.is_file()

    def readiness(self) -> dict[str, object]:
        """Return local runtime readiness without contacting the model provider."""
        installed = (self.hermes_dir / "run_agent.py").is_file()
        bridge = self.bridge.is_file()
        ready = installed and bridge
        return {
            "ready": ready,
            "installed": installed,
            "bridge": bridge,
            "hermes_dir": str(self.hermes_dir),
            "reason": "ready" if ready else "Hermes runtime is not installed or the packaged bridge is unavailable",
        }

    def chat(
        self,
        message: str,
        *,
        model: str = "",
        session_id: str | None = None,
        task_id: str | None = None,
        max_iterations: int = 20,
        timeout: float | None = None,
    ) -> str:
        if not (self.hermes_dir / "run_agent.py").is_file():
            raise RuntimeError(
                f"Hermes n'est pas installé dans {self.hermes_dir}. "
                "Exécutez: bash scripts/setup_hermes.sh"
            )
        if not self.bridge.is_file():
            raise RuntimeError(f"Pont Hermes introuvable: {self.bridge}")

        request: dict[str, Any] = {
            "message": message,
            "model": model,
            "session_id": session_id,
            "task_id": task_id,
            "max_iterations": max_iterations,
        }
        env = os.environ.copy()
        env["PYTHONPATH"] = str(self.hermes_dir) + os.pathsep + env.get("PYTHONPATH", "")

        completed = subprocess.run(
            [
                self.uv_executable,
                "run",
                "--project",
                str(self.hermes_dir),
                "python",
                str(self.bridge),
            ],
            input=json.dumps(request, ensure_ascii=False),
            text=True,
            capture_output=True,
            cwd=self.hermes_dir,
            env=env,
            timeout=timeout,
            check=False,
        )
        if completed.returncode != 0:
            detail = completed.stderr.strip() or completed.stdout.strip() or "Erreur Hermes inconnue"
            raise RuntimeError(f"Hermes a échoué ({completed.returncode}): {detail}")

        try:
            result = json.loads(completed.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError("Réponse Hermes invalide: sortie non JSON") from exc
        return str(result.get("final_response", ""))
