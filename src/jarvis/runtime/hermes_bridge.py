#!/usr/bin/env python3
"""Packaged process boundary between JARVIS and the isolated Hermes runtime."""

from __future__ import annotations

import contextlib
import ipaddress
import json
import os
import re
import sys
import threading
import traceback
from collections.abc import Callable
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener

# JARVIS decides what Hermes may do: an inherited variable must not disable its guards.
os.environ["HERMES_YOLO_MODE"] = "0"

from run_agent import AIAgent  # noqa: E402


# Hermes sends about 12,000 tokens of instructions and tools with every request.
# Below this served context, only the light profile leaves room for an answer.
FULL_PROFILE_MIN_CONTEXT = 32_768
# Tokens kept free in the light profile for Hermes instructions and the answer.
LIGHT_PROFILE_RESERVED_TOKENS = 1_600
CHARACTERS_PER_TOKEN = 3
MODEL_LOAD_TIMEOUT_SECONDS = 240
PROFILES = {"auto", "light", "full"}
# Hermes enables every tool when no list is given, so a list is always given.
DEFAULT_TOOLSETS = ("web",)
SEALED_SAMPLING = {"temperature": 0.2, "presence_penalty": 0}
GRANTABLE_TOOLSETS = ("terminal", "file", "browser", "code_execution")
MAX_REPORTED_TOOL_CALLS = 200
# Time left to Hermes to stop its running tool before the process ends.
STOP_GRACE_SECONDS = 3.0
_TOOL_NAME = re.compile(r"[A-Za-z0-9_.:-]{1,80}")
_MEMORY_BLOCK = re.compile(
    r"(<jarvis_memory_context>\n)(.*?)(\n</jarvis_memory_context>\n\n)", re.DOTALL
)


class BridgeFailure(Exception):
    """Failure described by a code that is safe to show outside this process."""

    def __init__(self, code: str, tool_calls: list[dict[str, Any]] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.tool_calls = tool_calls or []


def _is_local_endpoint(base_url: str | None) -> bool:
    try:
        host = urlsplit(base_url or "").hostname or ""
    except ValueError:
        return False
    if host == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_loopback or address.is_private


def _ollama_call(url: str, body: dict[str, Any] | None, timeout: float) -> dict[str, Any]:
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = Request(url, data=data, headers={"Content-Type": "application/json"})
    # A system proxy must never receive requests meant for a local server.
    with build_opener(ProxyHandler({})).open(request, timeout=timeout) as response:
        payload = json.load(response)
    return payload if isinstance(payload, dict) else {}


def _loaded_context(root: str, model: str) -> int | None:
    names = {model, model if ":" in model else f"{model}:latest"}
    for item in _ollama_call(f"{root}/api/ps", None, 5).get("models") or []:
        if isinstance(item, dict) and names & {item.get("name"), item.get("model")}:
            context = item.get("context_length")
            return context if isinstance(context, int) and context > 0 else None
    return None


def _served_ollama_context(base_url: str, model: str) -> int | None:
    """Return the context Ollama really serves, or None when it cannot be known.

    Ollama ignores ``num_ctx`` on its OpenAI-compatible route, so the size announced
    by the model says nothing about the size in use. Only a loaded model reports it.
    """
    parsed = urlsplit(base_url)
    root = f"{parsed.scheme}://{parsed.netloc}"
    try:
        if not isinstance(_ollama_call(f"{root}/api/tags", None, 5).get("models"), list):
            return None
    except HTTPError:
        return None  # Another local server (LM Studio, llama.cpp, vLLM).
    except ValueError:
        return None
    except OSError as exc:
        raise BridgeFailure("unreachable") from exc
    try:
        context = _loaded_context(root, model)
        if context is None:
            # An empty request only loads the model, with the settings chat will use.
            _ollama_call(f"{root}/api/generate", {"model": model}, MODEL_LOAD_TIMEOUT_SECONDS)
            context = _loaded_context(root, model)
        return context
    except HTTPError as exc:
        if exc.code == 404:
            raise BridgeFailure("model_missing") from exc
        return None
    except (OSError, ValueError):
        return None


def _fit_light_message(message: str, context: int | None) -> str:
    """Shorten recalled memories, never the user's own words, to fit a small context."""
    match = _MEMORY_BLOCK.search(message)
    if match is None or context is None:
        return message
    budget = max(0, context - LIGHT_PROFILE_RESERVED_TOKENS) * CHARACTERS_PER_TOKEN
    excess = len(message) - budget
    if excess <= 0:
        return message
    kept = match.group(2)[: max(0, len(match.group(2)) - excess)]
    block = f"{match.group(1)}{kept}{match.group(3)}" if kept.strip() else ""
    return message[: match.start()] + block + message[match.end() :]


def _failure_code(text: str) -> str:
    """Classify provider text without ever forwarding it."""
    lowered = text.lower()
    for code, markers in (
        ("context", ("context length", "context size", "context window", "runtime context", "context_length")),
        ("not_configured", ("no llm provider configured", "no api key was found")),
        ("credentials", ("http 401", "http 403", "invalid api key", "unauthorized")),
        ("quota", ("http 402", "http 429", "rate limit", "credits exhausted")),
        ("model_missing", ("http 404", "model not found")),
        ("timeout", ("timed out", "timeout")),
        ("unreachable", ("connection error", "connection refused", "connecterror")),
    ):
        if any(marker in lowered for marker in markers):
            return code
    return "unknown"


def _granted_toolsets(request: dict[str, Any]) -> list[str]:
    """Keep only the tool groups JARVIS can grant; anything else stays closed."""
    requested = request.get("toolsets")
    if not isinstance(requested, list):
        return []
    return [name for name in GRANTABLE_TOOLSETS if name in requested]


def _runs_its_own_tools(agent: Any) -> bool:
    """Whether the turn goes to an external agent that ignores the Hermes tool list."""
    return (
        getattr(agent, "api_mode", None) == "codex_app_server"
        or getattr(agent, "provider", None) == "copilot-acp"
        or str(getattr(agent, "base_url", None) or "").startswith("acp:")
    )


def _tool_calls(agent: Any, messages: Any) -> list[dict[str, Any]]:
    """List the tools the model called, without their arguments or results."""
    if not isinstance(messages, list):
        return []
    known = getattr(agent, "valid_tool_names", None) or set()
    blocked: set[str] = set()
    for message in messages:
        if isinstance(message, dict) and message.get("role") == "tool":
            try:
                payload = json.loads(message.get("content") or "")
            except (TypeError, ValueError):
                continue
            if isinstance(payload, dict) and payload.get("status") == "blocked":
                blocked.add(str(message.get("tool_call_id")))
    calls: list[dict[str, Any]] = []
    for message in messages:
        if not isinstance(message, dict) or message.get("role") != "assistant":
            continue
        for call in message.get("tool_calls") or []:
            function = call.get("function") if isinstance(call, dict) else None
            name = function.get("name") if isinstance(function, dict) else None
            if not isinstance(name, str) or not _TOOL_NAME.fullmatch(name):
                name = "unknown"
            calls.append({
                "name": name,
                "allowed": name in known and str(call.get("id")) not in blocked,
            })
    return calls[:MAX_REPORTED_TOOL_CALLS]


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


_running_agent: Any = None


def _start_stop_watchdog() -> None:
    """Stop when JARVIS closes our input, or disappears.

    Closing a pipe works the same on every system and crosses the ``uv`` launcher,
    which a kill does not on Windows.
    """
    pipe = os.dup(sys.stdin.fileno())
    # The programs started by Hermes must neither inherit nor wait on this pipe.
    null = os.open(os.devnull, os.O_RDONLY)
    os.dup2(null, 0)
    os.close(null)

    def watch() -> None:
        try:
            while os.read(pipe, 1024):
                pass
        except OSError:
            pass
        if _running_agent is not None:
            force = threading.Timer(STOP_GRACE_SECONDS, os._exit, args=(130,))
            force.daemon = True
            force.start()
            with contextlib.suppress(Exception):
                _running_agent.interrupt(hard_cancel=True)
            force.join()
        os._exit(130)

    threading.Thread(target=watch, daemon=True).start()


def _delta_writer(output: Any) -> Callable[[str | None], None]:
    """Send each piece of the answer as one JSON line; the final answer comes last."""
    lock = threading.Lock()

    def write(text: str | None) -> None:
        if text is None or isinstance(text, str) and text:
            with lock:
                output.write(json.dumps({"delta": text}) + "\n")
                output.flush()

    return write


def _chat(request: dict[str, Any], agent_kwargs: dict[str, Any]) -> dict[str, Any]:
    global _running_agent
    message = request["message"]
    base_url = agent_kwargs["base_url"]
    if request.get("stream") is True:
        agent_kwargs["stream_delta_callback"] = _delta_writer(sys.stdout)
    profile = os.environ.get("JARVIS_HERMES_PROFILE", "auto").strip().lower() or "auto"
    if profile not in PROFILES:
        raise BridgeFailure("profile")
    granted = _granted_toolsets(request)
    agent_kwargs["enabled_toolsets"] = [] if request.get("sealed") is True else [*DEFAULT_TOOLSETS, *granted]
    # Nobody can answer a Hermes prompt here. Marking the session as unattended makes
    # Hermes refuse dangerous commands instead of approving them by itself. The code
    # execution grant already allows any program, so only that one lifts the refusal.
    os.environ["HERMES_SINGLE_QUERY_SESSION"] = "0" if "code_execution" in granted else "1"
    if request.get("sealed") is True and _is_local_endpoint(base_url):
        # The answer must stick to the sources it was given: small models invent at their
        # default temperature. Online services may refuse these settings.
        agent_kwargs["request_overrides"] = SEALED_SAMPLING
    context = None
    if profile != "full" and agent_kwargs["model"] and _is_local_endpoint(base_url):
        context = _served_ollama_context(base_url, agent_kwargs["model"])
    light = profile == "light" or (
        profile == "auto" and context is not None and context < FULL_PROFILE_MIN_CONTEXT
    )
    if light:
        agent_kwargs |= {
            "enabled_toolsets": [],
            "skip_context_files": True,
            "skip_memory": True,
            # Reasoning can fill a small context before the answer starts.
            "reasoning_config": {"enabled": False},
        }
        message = _fit_light_message(message, context)
    with contextlib.redirect_stdout(sys.stderr):
        agent = AIAgent(**agent_kwargs)
        if _runs_its_own_tools(agent) and "terminal" not in granted:
            raise BridgeFailure("external_agent")
        if light:
            # Describes the Python tools of this PC, useless and slow to collect without tools.
            agent._environment_probe = False
        _running_agent = agent
        result = agent.run_conversation(
            user_message=message,
            task_id=request.get("task_id"),
        )
    tool_calls = _tool_calls(agent, result.get("messages"))
    if result.get("failed") is True:
        # Hermes puts its own error text in final_response: it is not an answer.
        print(result.get("error"), file=sys.stderr)
        raise BridgeFailure(_failure_code(f"{result.get('error')} {result.get('final_response')}"), tool_calls)
    return {
        "final_response": result.get("final_response", ""),
        "messages": result.get("messages", []),
        "tool_calls": tool_calls,
        "light": light,
        # Read on the agent: Hermes may itself have switched to another model.
        "model": str(getattr(agent, "model", None) or agent_kwargs["model"] or ""),
        "online": not _is_local_endpoint(str(getattr(agent, "base_url", None) or base_url or "")),
    }


def main() -> int:
    _start_deadline_watchdog()
    request = json.loads(sys.stdin.readline())
    if request.get("stop_on_eof") is True:
        _start_stop_watchdog()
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
    if base_url_override and _is_local_endpoint(base_url) and base_url != model_config.get("base_url"):
        # Hermes ignores an explicit endpoint without a key, even a local one that needs none.
        agent_kwargs["api_key"] = "no-key-required"
    try:
        response = _chat(request, agent_kwargs)
    except Exception as exc:
        traceback.print_exc(file=sys.stderr)
        code = exc.code if isinstance(exc, BridgeFailure) else _failure_code(str(exc))
        failure: dict[str, Any] = {"failure": code}
        if isinstance(exc, BridgeFailure) and exc.tool_calls:
            failure["tool_calls"] = exc.tool_calls
        json.dump(failure, sys.stdout)
        return 1
    # Escaped JSON is pure ASCII: no Windows code page can alter accents on the way.
    json.dump(response, sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
