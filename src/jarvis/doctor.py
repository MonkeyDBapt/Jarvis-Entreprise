#!/usr/bin/env python3
"""Operational readiness diagnostic for JARVIS Enterprise."""

from __future__ import annotations

import argparse
import importlib
import os
import sys
from pathlib import Path

from jarvis.runtime import HermesAdapter, data_dir
from jarvis.intelligence import load_model_registry, model_config_path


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


def check_hermes(*, live: bool, timeout: float) -> tuple[bool, str]:
    runtime = HermesAdapter()
    readiness = runtime.readiness()
    if not readiness["ready"]:
        return False, f'{readiness["reason"]}. Run: bash scripts/setup_hermes.sh'
    if not live:
        return True, "Hermes runtime installed (provider not probed)"
    try:
        response = runtime.chat(
            "Réponds uniquement par OK.",
            session_id="jarvis-doctor",
            task_id="jarvis-doctor",
            timeout=timeout,
            max_iterations=2,
        )
    except Exception as exc:
        return False, f"live provider probe failed: {type(exc).__name__}: {exc}"
    if not response.strip():
        return False, "live provider probe returned an empty response"
    return True, "live provider probe succeeded"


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
    parser.add_argument("--timeout", type=float, default=30.0, help="Live probe timeout in seconds.")
    args = parser.parse_args(argv)

    checks = (
        ("package", check_package()),
        ("data", check_data_directory()),
        ("models", check_model_registry()),
        ("hermes", check_hermes(live=args.live, timeout=args.timeout)),
    )
    failed = False
    for name, (ok, message) in checks:
        print(f"[{'OK' if ok else 'FAIL'}] {name}: {message}")
        failed = failed or not ok

    if failed:
        print("JARVIS readiness: NOT READY")
        return 1
    print("JARVIS readiness: READY")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
