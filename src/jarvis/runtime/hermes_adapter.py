"""JARVIS adapter for the isolated Hermes Agent runtime."""

from __future__ import annotations

import json
import math
import os
import subprocess
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from jarvis.core.run_control import current_run

from .bridge_process import run_bridge
from .config import hermes_dir as configured_hermes_dir, uv_executable as configured_uv_executable


DEFAULT_CHAT_TIMEOUT_SECONDS = 300.0
MAX_CONFIGURED_CHAT_TIMEOUT_SECONDS = 3600.0
# On timeout only the ``uv`` launcher is killed. The bridge therefore stops itself
# shortly after the same deadline instead of continuing to consume the provider.
BRIDGE_DEADLINE_GRACE_SECONDS = 2.0


# The bridge only sends a code: provider text may contain keys, endpoints or prompts.
_FAILURE_MESSAGES = {
    "context": (
        "La demande dépasse la mémoire de travail (contexte) du modèle. Raccourcis le message, "
        "démarre une nouvelle conversation ou augmente « Context length » dans les réglages d'Ollama."
    ),
    "credentials": "Le fournisseur du modèle refuse l'accès. Vérifie la clé avec « hermes model ».",
    "external_agent": (
        "Ce modèle passe par un agent externe qui utilise ses propres outils. Autorise le terminal "
        "dans l'écran Sécurité, ou choisis un autre modèle."
    ),
    "model_missing": (
        "Le modèle demandé n'est pas installé. Avec Ollama, « ollama list » affiche les modèles "
        "présents et « ollama pull » en installe un."
    ),
    "not_configured": "Aucun modèle n'est configuré pour Hermes. Lance « hermes model » pour en choisir un.",
    "profile": "JARVIS_HERMES_PROFILE doit valoir auto, light ou full.",
    "quota": "Le fournisseur du modèle a atteint sa limite d'utilisation. Réessaie plus tard ou change de modèle.",
    "timeout": "Le modèle n'a pas répondu à temps. Réessaie avec un message plus court ou un modèle plus léger.",
    "unreachable": "Le serveur du modèle ne répond pas. Avec Ollama, vérifie que l'application est ouverte.",
}


class HermesChatError(RuntimeError):
    """Chat failure whose message is safe to display."""


def _reported_failure(stdout: str) -> str | None:
    """Return the message of a failure code sent by the bridge, if it is a known one."""
    try:
        payload = json.loads(stdout)
    except (json.JSONDecodeError, TypeError):
        return None
    code = payload.get("failure") if isinstance(payload, dict) else None
    return _FAILURE_MESSAGES.get(code) if isinstance(code, str) else None


def _report_tool_calls(stdout: str, report: Callable[[str, bool], None]) -> None:
    """Forward the tools Hermes called: their name and whether they were allowed to run."""
    try:
        payload = json.loads(stdout)
    except (json.JSONDecodeError, TypeError):
        return
    calls = payload.get("tool_calls") if isinstance(payload, dict) else None
    for call in calls if isinstance(calls, list) else ():
        if isinstance(call, dict) and isinstance(call.get("name"), str):
            report(call["name"], call.get("allowed") is True)


def _configured_chat_timeout() -> float:
    """Resolve a bounded default timeout for chat calls that do not supply one."""
    raw = os.environ.get("JARVIS_HERMES_TIMEOUT_SECONDS", str(int(DEFAULT_CHAT_TIMEOUT_SECONDS)))
    try:
        timeout = float(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "JARVIS_HERMES_TIMEOUT_SECONDS doit être un nombre entre 1 et 3600 secondes."
        ) from exc
    if not 1 <= timeout <= MAX_CONFIGURED_CHAT_TIMEOUT_SECONDS:
        raise ValueError(
            "JARVIS_HERMES_TIMEOUT_SECONDS doit être compris entre 1 et 3600 secondes."
        )
    return timeout


class HermesAdapter:
    """Invoke Hermes without mixing its dependency environment with JARVIS."""

    # Tells the orchestrator that ``chat`` accepts ``toolsets`` and ``on_tool_call``.
    controls_tools = True

    def __init__(self, hermes_dir: str | Path | None = None, uv_executable: str | None = None) -> None:
        self.hermes_dir = Path(hermes_dir or configured_hermes_dir()).resolve()
        self.bridge = Path(__file__).with_name("hermes_bridge.py")
        self.uv_executable = uv_executable or configured_uv_executable()
        # In automatic mode, the bridge finds out by asking Ollama: known after one answer.
        profile = os.environ.get("JARVIS_HERMES_PROFILE", "").strip().lower()
        self.light_profile: bool | None = {"light": True, "full": False}.get(profile)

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
            "reason": "ready"
            if ready
            else "Hermes runtime is not installed or the packaged bridge is unavailable",
        }

    def list_provider_models(
        self,
        provider: str,
        *,
        force_refresh: bool = False,
        timeout: float = 20.0,
    ) -> tuple[str, list[str]]:
        """Return a sanitized provider model catalog from the pinned Hermes runtime."""
        if not isinstance(provider, str) or not provider.strip() or len(provider.strip()) > 80:
            raise ValueError("Identifiant de fournisseur invalide.")
        if not 0 < timeout <= 60:
            raise ValueError("Le timeout de découverte doit être compris entre 0 et 60 secondes.")
        if not (self.hermes_dir / "run_agent.py").is_file() or not self.bridge.is_file():
            raise RuntimeError("Hermes n'est pas installé ou le pont local est indisponible.")

        request = {
            "action": "list_provider_models",
            "provider": provider.strip(),
            "force_refresh": force_refresh is True,
        }
        env = os.environ.copy()
        env["PYTHONPATH"] = str(self.hermes_dir) + os.pathsep + env.get("PYTHONPATH", "")
        # The bridge exchanges JSON over pipes; force UTF-8 independently of the
        # Windows active code page so accented text and multiline prompts survive.
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["JARVIS_BRIDGE_DEADLINE_SECONDS"] = str(timeout + BRIDGE_DEADLINE_GRACE_SECONDS)
        try:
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
                encoding="utf-8",
                errors="strict",
                capture_output=True,
                cwd=self.hermes_dir,
                env=env,
                timeout=timeout,
                check=False,
            )
        except FileNotFoundError as exc:
            raise RuntimeError(
                f"L'exécutable uv est introuvable ({self.uv_executable}). Installez uv "
                "ou définissez JARVIS_UV avec son chemin complet."
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise TimeoutError("La découverte du catalogue Hermes a dépassé le délai imparti.") from exc
        if completed.returncode != 0:
            # Hermes stderr may contain endpoint details; never relay it through the CLI.
            raise RuntimeError(
                f"La découverte du catalogue Hermes a échoué (code {completed.returncode})."
            )
        try:
            payload = json.loads(completed.stdout)
        except (json.JSONDecodeError, TypeError) as exc:
            raise RuntimeError("Hermes a renvoyé une réponse de catalogue invalide.") from exc
        if not isinstance(payload, dict):
            raise RuntimeError("Hermes a renvoyé une réponse de catalogue invalide.")
        resolved_provider = payload.get("provider")
        models = payload.get("models")
        if (
            not isinstance(resolved_provider, str)
            or not resolved_provider
            or not isinstance(models, list)
            or len(models) > 500
            or any(
                not isinstance(model_id, str)
                or not model_id.strip()
                or len(model_id.strip()) > 200
                or any(ord(character) < 32 or ord(character) == 127 for character in model_id)
                for model_id in models
            )
        ):
            raise RuntimeError("Hermes a renvoyé un catalogue invalide.")
        return resolved_provider, list(dict.fromkeys(model_id.strip() for model_id in models))

    def chat(
        self,
        message: str,
        *,
        model: str = "",
        session_id: str | None = None,
        task_id: str | None = None,
        max_iterations: int = 20,
        timeout: float | None = None,
        provider: str | None = None,
        base_url: str | None = None,
        api_mode: str | None = None,
        toolsets: Iterable[str] = (),
        sealed: bool = False,
        on_tool_call: Callable[[str, bool], None] | None = None,
    ) -> str:
        """Run one turn. Without ``toolsets``, Hermes can only search the web. ``sealed`` opens no tool at all."""
        if not (self.hermes_dir / "run_agent.py").is_file():
            raise RuntimeError(
                f"Hermes n'est pas installé dans {self.hermes_dir}. "
                "Exécutez: bash scripts/setup_hermes.sh"
            )
        if not self.bridge.is_file():
            raise RuntimeError(f"Pont Hermes introuvable: {self.bridge}")

        effective_timeout = timeout if timeout is not None else _configured_chat_timeout()
        if (
            isinstance(effective_timeout, bool)
            or not isinstance(effective_timeout, (int, float))
            or not math.isfinite(effective_timeout)
            or effective_timeout <= 0
            or effective_timeout > MAX_CONFIGURED_CHAT_TIMEOUT_SECONDS
        ):
            raise ValueError("Le timeout Hermes doit être un nombre positif, fini et inférieur ou égal à 3600 secondes.")

        request: dict[str, Any] = {
            "message": message,
            "model": model,
            "session_id": session_id,
            "task_id": task_id,
            "max_iterations": max_iterations,
            "toolsets": list(toolsets),
            "sealed": sealed,
        }
        if provider is not None:
            request["provider"] = provider
        if base_url is not None:
            request["base_url"] = base_url
        if api_mode is not None:
            request["api_mode"] = api_mode
        env = os.environ.copy()
        env["PYTHONPATH"] = str(self.hermes_dir) + os.pathsep + env.get("PYTHONPATH", "")
        # The bridge exchanges JSON over pipes; force UTF-8 independently of the
        # Windows active code page so accented text and multiline prompts survive.
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["JARVIS_BRIDGE_DEADLINE_SECONDS"] = str(effective_timeout + BRIDGE_DEADLINE_GRACE_SECONDS)

        command = [
            self.uv_executable,
            "run",
            "--project",
            str(self.hermes_dir),
            "python",
            str(self.bridge),
        ]
        control = current_run()
        try:
            if control is not None:
                request |= {"stop_on_eof": True, "stream": control.streams}
                control.emit(None)
                completed = run_bridge(
                    command,
                    json.dumps(request),
                    cwd=self.hermes_dir,
                    env=env,
                    timeout=effective_timeout,
                    control=control,
                )
            else:
                completed = subprocess.run(
                    command,
                    input=json.dumps(request),
                    text=True,
                    encoding="utf-8",
                    errors="strict",
                    capture_output=True,
                    cwd=self.hermes_dir,
                    env=env,
                    timeout=effective_timeout,
                    check=False,
                )
        except FileNotFoundError as exc:
            raise RuntimeError(
                f"L'exécutable uv est introuvable ({self.uv_executable}). Installez uv "
                "ou définissez JARVIS_UV avec son chemin complet."
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise TimeoutError(
                f"Le runtime Hermes n'a pas répondu après {effective_timeout:g} secondes. "
                "Vérifiez la disponibilité du fournisseur, du modèle et les journaux Hermes locaux."
            ) from exc
        if on_tool_call is not None:
            _report_tool_calls(completed.stdout, on_tool_call)
        if completed.returncode != 0:
            # Provider stderr/stdout can contain API keys, private endpoints, or prompt data.
            # Do not forward raw runtime output through the chat/API error channel.
            reported = _reported_failure(completed.stdout)
            if reported is not None:
                raise HermesChatError(reported)
            raise RuntimeError(
                f"Hermes a échoué ({completed.returncode}). "
                "Consulte les journaux locaux Hermes et masque les secrets avant tout partage."
            )

        try:
            result = json.loads(completed.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError("Réponse Hermes invalide: sortie non JSON") from exc
        if not isinstance(result, dict):
            raise RuntimeError("Réponse Hermes invalide: objet JSON attendu")
        self.light_profile = result.get("light") is True
        if control is not None and isinstance(result.get("model"), str) and result["model"]:
            control.answered_by = {"name": result["model"], "online": result.get("online") is True}
        response = result.get("final_response")
        return "" if response is None else str(response)
