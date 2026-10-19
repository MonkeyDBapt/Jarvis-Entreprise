"""Stable interfaces exposed by JARVIS Enterprise."""

from __future__ import annotations

from .contracts import InterfaceInput, InterfaceOutput
from .interface import Interface, InterfaceDirection, InterfaceKind
from .memory_context import MemoryContext, MemoryContextInjector
from .memory_lifecycle import MemoryLifecycle, MemoryLifecycleState
from .memory_retriever import MemoryRetriever, MemorySearchResult
from .memory_store import MemoryStore
from .runtime import AgentRuntime
from .security import InterfaceSecurityContext, InterfaceSecurityGuard
from .brick import SpecializedBrickAdapter

__all__ = [
    "AgentRuntime",
    "API_INTERFACE_ID",
    "ApiApplication",
    "ApiValidationError",
    "CLI_INTERFACE_ID",
    "Interface",
    "InterfaceDirection",
    "InterfaceKind",
    "InterfaceInput",
    "InterfaceOutput",
    "InterfaceSecurityContext",
    "InterfaceSecurityGuard",
    "MemoryContext",
    "MemoryContextInjector",
    "MemoryLifecycle",
    "MemoryLifecycleState",
    "MemoryRetriever",
    "MemorySearchResult",
    "MemoryStore",
    "SpecializedBrickAdapter",
    "build_input",
    "build_parser",
    "build_request",
    "build_web_parser",
    "create_server",
    "main",
    "run_cli",
    "web_main",
]


def __getattr__(name: str):
    """Load execution-facing interfaces lazily to keep package imports acyclic."""
    if name in {"CLI_INTERFACE_ID", "build_input", "build_parser", "build_request", "main", "run_cli"}:
        from .cli import INTERFACE_ID, build_input, build_parser, build_request, main, run_cli

        return {
            "CLI_INTERFACE_ID": INTERFACE_ID,
            "build_input": build_input,
            "build_parser": build_parser,
            "build_request": build_request,
            "main": main,
            "run_cli": run_cli,
        }[name]

    if name in {"API_INTERFACE_ID", "ApiApplication", "ApiValidationError", "create_server"}:
        from .api import INTERFACE_ID, ApiApplication, ApiValidationError, create_server

        return {
            "API_INTERFACE_ID": INTERFACE_ID,
            "ApiApplication": ApiApplication,
            "ApiValidationError": ApiValidationError,
            "create_server": create_server,
        }[name]

    if name in {"build_web_parser", "web_main"}:
        from .web import build_parser, main

        return {"build_web_parser": build_parser, "web_main": main}[name]

    raise AttributeError(name)
