"""Interactive user-session boundary for the JARVIS CLI."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from uuid import uuid4

from jarvis.interfaces.cli import run_cli
from jarvis.interfaces.contracts import InterfaceInput, InterfaceOutput

INTERFACE_ID = "cli-session"
EXIT_COMMANDS = frozenset({"/exit", "/quit", "exit", "quit"})


class UserSession:
    """Owns one stable user session and creates one request per user message."""

    def __init__(self, *, session_id: str | None = None, user_id: str | None = None, project_id: str | None = None) -> None:
        self.session_id = session_id or str(uuid4())
        self.user_id = user_id
        self.project_id = project_id
        self.request_count = 0

    def build_input(
        self,
        message: str,
        *,
        model: str = "",
        task_id: str | None = None,
    ) -> InterfaceInput:
        self.request_count += 1
        return InterfaceInput(
            interface_id=INTERFACE_ID,
            payload={
                "message": message,
                "model": model,
                "task_id": task_id,
            },
            session_id=self.session_id,
            user_id=self.user_id,
            project_id=self.project_id,
        )

    async def send(
        self,
        message: str,
        *,
        model: str = "",
        task_id: str | None = None,
        runner: Callable[[InterfaceInput], Awaitable[InterfaceOutput]] | None = None,
    ) -> InterfaceOutput:
        value = self.build_input(message, model=model, task_id=task_id)
        execute = runner or run_cli
        return await execute(value)

    def should_exit(self, message: str) -> bool:
        return message.strip().lower() in EXIT_COMMANDS


def run_session(
    argv: Sequence[str] | None = None,
    *,
    input_fn=input,
    output_fn=print,
) -> int:
    """Run a minimal interactive CLI session while preserving one session id."""
    del argv  # Reserved for future interface options.
    session = UserSession()
    output_fn(f"JARVIS session: {session.session_id}")
    output_fn("Tapez /exit pour quitter.")

    while True:
        try:
            message = input_fn("Vous > ")
        except (EOFError, KeyboardInterrupt):
            output_fn("")
            return 0

        if session.should_exit(message):
            return 0
        if not message.strip():
            continue

        result = asyncio.run(session.send(message))
        if result.success:
            output_fn(f"JARVIS > {result.payload['response']}")
        else:
            output_fn(f"JARVIS error: {result.error}")


__all__ = ["EXIT_COMMANDS", "INTERFACE_ID", "UserSession", "run_session"]
