"""Interactive user-session boundary for the JARVIS CLI."""

from __future__ import annotations

import argparse
import asyncio
import sys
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


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jarvis-session", description="Conversation interactive avec JARVIS Enterprise."
    )
    parser.add_argument("--session-id", default=None, help="Reprendre une session existante.")
    parser.add_argument("--model", default="", help="Identifiant du modèle à utiliser.")
    parser.add_argument("--user-id", default=None, help="Identifiant utilisateur pour le contexte mémorisé.")
    parser.add_argument("--project-id", default=None, help="Identifiant de projet pour le contexte mémorisé.")
    return parser


def run_session(
    argv: Sequence[str] | None = None,
    *,
    input_fn=input,
    output_fn=print,
) -> int:
    """Run a minimal interactive CLI session while preserving one session id."""
    options = _build_parser().parse_args([] if argv is None else list(argv))
    session = UserSession(
        session_id=options.session_id, user_id=options.user_id, project_id=options.project_id
    )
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

        try:
            result = asyncio.run(session.send(message, model=options.model))
        except KeyboardInterrupt:
            output_fn("Requête interrompue.")
            continue
        except Exception as exc:
            # One failed request must not end the whole conversation.
            output_fn(f"JARVIS error: {exc}")
            continue
        if result.success:
            output_fn(f"JARVIS > {result.payload['response']}")
        else:
            output_fn(f"JARVIS error: {result.error}")


def main() -> int:
    """Console entry point reading the process arguments."""
    return run_session(sys.argv[1:])


__all__ = ["EXIT_COMMANDS", "INTERFACE_ID", "UserSession", "main", "run_session"]
