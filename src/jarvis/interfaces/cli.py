"""Command-line interface adapter for JARVIS Enterprise."""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import Sequence

from jarvis.core import Agent
from jarvis.interfaces.contracts import InterfaceInput, InterfaceOutput
from jarvis.orchestrator import JarvisOrchestrator, OrchestrationRequest

INTERFACE_ID = "cli"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jarvis",
        description="JARVIS Enterprise command-line interface.",
    )
    parser.add_argument("message", help="Message à transmettre à JARVIS.")
    parser.add_argument("--model", default="", help="Identifiant du modèle à utiliser.")
    parser.add_argument("--session-id", default=None, help="Identifiant de session.")
    parser.add_argument("--task-id", default=None, help="Identifiant de tâche.")
    return parser


def build_input(args: argparse.Namespace) -> InterfaceInput:
    return InterfaceInput(
        interface_id=INTERFACE_ID,
        payload={
            "message": args.message,
            "model": args.model,
            "session_id": args.session_id,
            "task_id": args.task_id,
        },
    )


def build_request(value: InterfaceInput) -> OrchestrationRequest:
    return OrchestrationRequest(
        message=str(value.payload["message"]),
        model=str(value.payload.get("model", "")),
        session_id=value.payload.get("session_id"),
        task_id=value.payload.get("task_id"),
    )


def _default_agent(model: str) -> Agent:
    return Agent(
        id="cli-agent",
        name="CLI Agent",
        role="command-line interaction",
        description="Default agent used by the JARVIS CLI interface.",
        configuration={"model": model} if model else {},
    )


async def run_cli(value: InterfaceInput) -> InterfaceOutput:
    request = build_request(value)
    orchestrator = JarvisOrchestrator()
    orchestrator.register_agent(_default_agent(request.model))
    try:
        response = await orchestrator.run(request)
    except Exception as exc:
        return InterfaceOutput(
            interface_id=INTERFACE_ID,
            payload={},
            request_id=value.request_id,
            session_id=value.session_id,
            success=False,
            error=str(exc),
        )
    return InterfaceOutput(
        interface_id=INTERFACE_ID,
        payload={"response": response},
        request_id=value.request_id,
        session_id=value.session_id,
    )


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    value = build_input(args)
    output = asyncio.run(run_cli(value))
    if output.success:
        print(output.payload["response"])
        return 0
    print(f"JARVIS error: {output.error}", flush=True)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
