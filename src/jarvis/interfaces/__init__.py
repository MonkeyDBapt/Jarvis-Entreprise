"""Stable interfaces exposed by JARVIS Enterprise."""

from .cli import INTERFACE_ID as CLI_INTERFACE_ID
from .cli import build_input, build_parser, build_request, main, run_cli
from .contracts import InterfaceInput, InterfaceOutput
from .interface import Interface, InterfaceDirection, InterfaceKind
from .memory_context import MemoryContext, MemoryContextInjector
from .memory_lifecycle import MemoryLifecycle, MemoryLifecycleState
from .memory_retriever import MemoryRetriever, MemorySearchResult
from .memory_store import MemoryStore
from .runtime import AgentRuntime

__all__ = [
    "AgentRuntime",
    "CLI_INTERFACE_ID",
    "Interface",
    "InterfaceDirection",
    "InterfaceInput",
    "InterfaceKind",
    "InterfaceOutput",
    "MemoryContext",
    "MemoryContextInjector",
    "MemoryLifecycle",
    "MemoryLifecycleState",
    "MemoryRetriever",
    "MemorySearchResult",
    "MemoryStore",
    "build_input",
    "build_parser",
    "build_request",
    "main",
    "run_cli",
]
