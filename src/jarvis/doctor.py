#!/usr/bin/env python3
"""Operational readiness diagnostic for JARVIS Enterprise."""

from __future__ import annotations

import argparse
import importlib
import os
import subprocess
import sys
from pathlib import Path

from jarvis.runtime import HermesAdapter, HermesChatError, data_dir
from jarvis.intelligence import ModelCapability, load_model_registry, model_config_path


def check_package() -> tuple[bool, str]:
    try:
        importlib.import_module("jarvis")
        importlib.import_module("agent_framework")
    except Exception as exc:
        return False, f"package import failed: {exc}"
    return True, "package imports OK"


def check_data_directory() -> tuple[bool, str]:
    path = data_dir()
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except Exception as exc:
        return False, f"data directory unavailable: {path} ({exc})"
    return True, f"data directory writable: {path}"


def check_hermes(
    *,
    live: bool,
    timeout: float,
    model_selection_id: str | None = None,
) -> tuple[bool, str]:
    runtime = HermesAdapter()
    readiness = runtime.readiness()
    if not readiness["ready"]:
        return False, f'{readiness["reason"]}. Run: bash scripts/setup_hermes.sh'
    if not live:
        return True, "Hermes runtime installed (provider not probed)"

    runtime_kwargs: dict[str, object] = {
        "session_id": "jarvis-doctor",
        "task_id": "jarvis-doctor",
        "timeout": timeout,
        "max_iterations": 2,
    }
    selected_model = None
    provider_configuration: dict[str, object] = {}
    if model_selection_id:
        try:
            registry = load_model_registry()
        except ValueError:
            return False, "local model registry is invalid; run jarvis-models validate and correct the reported configuration"
        try:
            selected_model = registry.get(model_selection_id)
        except KeyError:
            return False, (
                f"selected model '{model_selection_id}' is not declared in the local registry; "
                "run jarvis-models list"
            )
        if not selected_model.supports(ModelCapability.TEXT_GENERATION):
            return False, f"selected model '{model_selection_id}' is not declared for text generation"
        provider_configuration = dict(selected_model.configuration.provider_configuration)
        runtime_kwargs["model"] = selected_model.model_id
        for key in ("hermes_provider", "base_url", "api_mode"):
            value = provider_configuration.get(key)
            if isinstance(value, str) and value.strip():
                runtime_kwargs[{"hermes_provider": "provider", "base_url": "base_url", "api_mode": "api_mode"}[key]] = value

    try:
        response = runtime.chat(
            "Réponds uniquement par OK.",
            **runtime_kwargs,
        )
    except (TimeoutError, subprocess.TimeoutExpired):
        return False, (
            f"live provider probe timed out after {timeout:g}s; check the provider availability "
            "or increase --timeout"
        )
    except HermesChatError as exc:
        return False, f"live provider probe failed: {exc}"
    except Exception as exc:
        # Hermes/provider stderr can contain credentials or private endpoint details.
        # Keep diagnostics actionable without copying raw provider output to the terminal.
        return False, (
            f"live provider probe failed ({type(exc).__name__}); verify the selected provider/model "
            "and inspect local Hermes logs without sharing credentials"
        )
    if not response.strip():
        if selected_model is not None:
            return False, f"live probe for model '{selected_model.id}' returned an empty response"
        return False, "live provider probe returned an empty response"
    if selected_model is not None:
        provider = provider_configuration.get("hermes_provider") or "Hermes global default"
        return True, (
            f"live probe succeeded for registry model '{selected_model.id}' "
            f"(model id '{selected_model.model_id}', provider '{provider}')"
        )
    return True, "live provider probe succeeded for the Hermes default model"


def check_model_registry() -> tuple[bool, str]:
    """Report whether automatic model selection has a valid local registry."""
    path = model_config_path()
    try:
        registry = load_model_registry(path)
    except Exception as exc:
        return False, f"model registry invalid: {exc}"
    if not path.exists():
        return True, f"no model registry at {path}; automatic selection disabled, default runtime model remains available; configure with python -m jarvis.intelligence.config_cli configure"
    if len(registry) == 0:
        return True, f"model registry is empty: {path}"
    return True, f"{len(registry)} model(s) loaded from {path}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jarvis-doctor", description="Check JARVIS operational readiness.")
    parser.add_argument("--live", action="store_true", help="Perform a real provider/model probe.")
    parser.add_argument(
        "--model-selection",
        help="Stable ID from the local model registry to probe; requires --live and sends a real request.",
    )
    parser.add_argument("--timeout", type=float, default=30.0, help="Live probe timeout in seconds.")
    args = parser.parse_args(argv)
    if args.model_selection and not args.live:
        parser.error("--model-selection requires --live because it sends a real provider request")

    checks = (
        ("package", check_package()),
        ("data", check_data_directory()),
        ("models", check_model_registry()),
        (
            "hermes",
            check_hermes(
                live=args.live,
                timeout=args.timeout,
                model_selection_id=args.model_selection,
            ),
        ),
    )
    failed = False
    for name, (ok, message) in checks:
        print(f"[{'OK' if ok else 'FAIL'}] {name}: {message}")
        failed = failed or not ok

    if failed:
        print("JARVIS readiness: NOT READY")
        return 1
    if args.live:
        print("JARVIS readiness: READY (live provider probe passed)")
    else:
        print("JARVIS local readiness: READY (provider not probed; use --live to test a real response)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
