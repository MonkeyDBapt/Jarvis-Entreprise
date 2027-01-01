"""Command-line interface adapter for JARVIS Enterprise."""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import Sequence

from jarvis.interfaces.contracts import InterfaceInput, InterfaceOutput
from jarvis.orchestrator import JarvisOrchestrator
from jarvis.runtime import RuntimeServiceContainer
from jarvis.pipeline import ProcessingPipeline

INTERFACE_ID = "cli"
_DEFAULT_ORCHESTRATOR = JarvisOrchestrator


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jarvis",
        description="Valko command-line interface.",
    )
    parser.add_argument("message", help="Message à transmettre à Valko.")
    parser.add_argument("--model", default="", help="Identifiant du modèle à utiliser.")
    parser.add_argument("--agent-id", default=None, help="Identifiant explicite d’agent, par exemple custom/researcher.")
    parser.add_argument("--session-id", default=None, help="Identifiant de session.")
    parser.add_argument("--task-id", default=None, help="Identifiant de tâche.")
    parser.add_argument("--user-id", default=None, help="Identifiant utilisateur pour le contexte mémorisé.")
    parser.add_argument("--project-id", default=None, help="Identifiant de projet pour le contexte mémorisé.")
    return parser


def build_input(args: argparse.Namespace) -> InterfaceInput:
    return InterfaceInput(
        interface_id=INTERFACE_ID,
        payload={
            "message": args.message,
            "model": args.model,
            "agent_id": args.agent_id,
            "task_id": args.task_id,
        },
        session_id=args.session_id,
        user_id=args.user_id,
        project_id=args.project_id,
    )


def build_request(value: InterfaceInput):
    """Compatibility helper retained for the existing CLI contract."""
    return ProcessingPipeline(INTERFACE_ID).build_request(value)


async def run_cli(value: InterfaceInput) -> InterfaceOutput:
    # Preserve the injectable orchestrator seam used by tests and embedders.
    if JarvisOrchestrator is not _DEFAULT_ORCHESTRATOR:
        pipeline = ProcessingPipeline(
            value.interface_id,
            orchestrator_factory=JarvisOrchestrator,
        )
        try:
            return await pipeline.process(value)
        finally:
            pipeline.close()

    services = RuntimeServiceContainer()
    pipeline = ProcessingPipeline(
        value.interface_id,
        orchestrator_factory=services.create_orchestrator,
        tool_environment=services.tool_environment,
        skills=services.skills,
    )
    try:
        return await pipeline.process(value)
    finally:
        pipeline.close()
        services.close()


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    value = build_input(args)
    try:
        output = asyncio.run(run_cli(value))
    except Exception as exc:
        print(f"Valko error: {exc}", flush=True)
        return 1
    if output.success:
        print(output.payload["response"])
        return 0
    print(f"Valko error: {output.error}", flush=True)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
