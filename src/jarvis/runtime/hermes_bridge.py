#!/usr/bin/env python3
"""Packaged process boundary between JARVIS and the isolated Hermes runtime."""

from __future__ import annotations

import contextlib
import json
import os
import sys
import threading

from run_agent import AIAgent


def _start_deadline_watchdog() -> None:
    """Exit with the caller's deadline even when only the launcher was killed."""
    try:
        seconds = float(os.environ.get("JARVIS_BRIDGE_DEADLINE_SECONDS", ""))
    except ValueError:
        return
    if not 0 < seconds < threading.TIMEOUT_MAX:
        return
    watchdog = threading.Timer(seconds, os._exit, args=(124,))
    watchdog.daemon = True
    watchdog.start()


def main() -> int:
    _start_deadline_watchdog()
    request = json.load(sys.stdin)
    from hermes_cli.config import load_config_readonly

    config = load_config_readonly()
    action = request.get("action", "chat")
    if action not in {"chat", "list_provider_models"}:
        print("Action Hermes non prise en charge.", file=sys.stderr)
        return 2

    if action == "list_provider_models":
        provider = request.get("provider")
        if (
            not isinstance(provider, str)
            or not provider.strip()
            or len(provider.strip()) > 80
            or any(ord(character) < 33 or ord(character) == 127 for character in provider)
        ):
            print("Identifiant de fournisseur invalide.", file=sys.stderr)
            return 2

        try:
            from hermes_cli.auth import PROVIDER_REGISTRY
            from hermes_cli.models import cached_provider_model_ids, normalize_provider

            requested_provider = provider.strip().lower()
            normalized_provider = (
                "ollama" if requested_provider == "ollama"
                else normalize_provider(requested_provider)
            )
            supported_special = {
                "openrouter", "ollama", "copilot", "kimi-coding", "kimi-coding-cn", "zai"
            }
            if normalized_provider not in PROVIDER_REGISTRY and normalized_provider not in supported_special:
                print("Fournisseur absent du registre Hermes ; aucune découverte effectuée.", file=sys.stderr)
                return 2

            models = cached_provider_model_ids(
                normalized_provider,
                force_refresh=request.get("force_refresh") is True,
            )
        except Exception as exc:
            print(f"Catalogue Hermes indisponible ({type(exc).__name__}).", file=sys.stderr)
            return 1

        if not isinstance(models, list) or len(models) > 500:
            print("Catalogue Hermes invalide ou supérieur à 500 modèles.", file=sys.stderr)
            return 1
        safe_models: list[str] = []
        seen_models: set[str] = set()
        for model_id in models:
            if (
                not isinstance(model_id, str)
                or not model_id.strip()
                or len(model_id.strip()) > 200
                or any(ord(character) < 32 or ord(character) == 127 for character in model_id)
            ):
                continue
            normalized_id = model_id.strip()
            if normalized_id not in seen_models:
                safe_models.append(normalized_id)
                seen_models.add(normalized_id)
        json.dump(
            {"provider": normalized_provider, "models": safe_models},
            sys.stdout,
            ensure_ascii=False,
        )
        return 0

    model_config = config.get("model", {}) or {}
    provider_override = request.get("provider")
    base_url_override = request.get("base_url")
    api_mode_override = request.get("api_mode")
    global_provider = model_config.get("provider")
    provider_changed = bool(provider_override and provider_override != global_provider)

    if api_mode_override:
        api_mode = api_mode_override
    elif provider_changed or base_url_override:
        # A model-specific provider/endpoint must not inherit an incompatible global transport.
        api_mode = None
    else:
        api_mode = model_config.get("api_mode")

    if base_url_override:
        base_url = base_url_override
    elif provider_changed:
        # Let Hermes use the selected provider's own endpoint instead of leaking the global one.
        base_url = None
    else:
        base_url = model_config.get("base_url")

    agent_kwargs = {
        "quiet_mode": True,
        "session_id": request.get("session_id"),
        "max_iterations": request.get("max_iterations", 20),
        "model": request.get("model") or model_config.get("default", ""),
        "provider": provider_override or global_provider,
        "base_url": base_url,
        "api_mode": api_mode,
    }
    agent = AIAgent(**agent_kwargs)
    with contextlib.redirect_stdout(sys.stderr):
        result = agent.run_conversation(
            user_message=request["message"],
            task_id=request.get("task_id"),
        )
    json.dump(
        {"final_response": result.get("final_response", ""), "messages": result.get("messages", [])},
        sys.stdout,
        ensure_ascii=False,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
