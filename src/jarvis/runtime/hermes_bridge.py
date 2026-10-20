#!/usr/bin/env python3
"""Packaged process boundary between JARVIS and the isolated Hermes runtime."""

from __future__ import annotations

import contextlib
import json
import sys

from run_agent import AIAgent


def main() -> int:
    request = json.load(sys.stdin)
    from hermes_cli.config import load_config_readonly

    config = load_config_readonly()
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
