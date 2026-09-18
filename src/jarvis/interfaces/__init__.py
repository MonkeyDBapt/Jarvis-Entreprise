"""Stable interfaces exposed by JARVIS Enterprise."""

from .contracts import InterfaceInput, InterfaceOutput
from .interface import Interface, InterfaceDirection, InterfaceKind
from .memory_context import MemoryContext, MemoryContextInjector
from .memory_lifecycle import MemoryLifecycle, MemoryLifecycleState
from .memory_retriever import MemoryRetriever, MemorySearchResult
from .memory_store import MemoryStore
from .runtime import AgentRuntime
from .security import InterfaceSecurityContext, InterfaceSecurityGuard
from .brick import SpecializedBrickAdapter
from .cli import INTERFACE_ID as CLI_INTERFACE_ID
from .cli import build_input, build_parser, build_request, main, run_cli
from .api import ApiApplication, ApiValidationError, create_server
from .api import INTERFACE_ID as API_INTERFACE_ID
from .web import build_parser as build_web_parser, main as web_main

__all__ = [
    "AgentRuntime",
    "API_INTERFACE_ID",
    "ApiApplication",
    "ApiValidationError",
    "CLI_INTERFACE_ID",
    "Interface",
    "InterfaceDirection",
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
