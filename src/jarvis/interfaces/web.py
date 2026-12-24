"""Local web interface launcher for JARVIS Enterprise."""

from __future__ import annotations

import argparse

from jarvis.interfaces.api import create_server
from jarvis.runtime import bind_host, bind_port


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jarvis-web",
        description="Serve the JARVIS Enterprise browser interface.",
    )
    parser.add_argument("--host", default=bind_host(), help="Host to bind.")
    parser.add_argument("--port", type=int, default=bind_port(), help="TCP port to bind.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        server = create_server(args.host, args.port)
    except OSError as exc:
        print(f"JARVIS error: impossible d'écouter sur {args.host}:{args.port} ({exc.strerror or exc}).")
        return 1
    print(f"JARVIS Enterprise UI: http://{args.host}:{server.server_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        return 0
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["build_parser", "main"]
