"""Safe tool integrations for JARVIS Enterprise."""

from .integration import ToolIntegration, ToolIntegrationError, ToolAdapter
from .builtin import (
    BUILTIN_TOOLS,
    FileReadAdapter,
    GitHubReadAdapter,
    HttpGetAdapter,
    build_builtin_tool_integration,
    make_tool_capability_handler,
)

__all__ = [
    "BUILTIN_TOOLS",
    "FileReadAdapter",
    "GitHubReadAdapter",
    "HttpGetAdapter",
    "ToolAdapter",
    "ToolIntegration",
    "ToolIntegrationError",
    "build_builtin_tool_integration",
    "make_tool_capability_handler",
]
