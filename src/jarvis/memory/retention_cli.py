"""Inspect and explicitly purge expired records in the local SQLite memory database."""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

from jarvis.memory.backup_cli import _validate_database
from jarvis.memory.sqlite_store import SQLiteMemoryStore
from jarvis.runtime import data_dir


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Inspect or explicitly purge expired JARVIS memory records."
    )
    parser.add_argument(
        "--database",
        type=Path,
        default=data_dir() / "memory.sqlite3",
        help="path to the local memory database (default: JARVIS data directory)",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("inspect", help="count expired entries without changing the database")
    purge_parser = subparsers.add_parser("purge", help="delete expired entries after explicit confirmation")
    purge_parser.add_argument(
        "--confirm",
        action="store_true",
        help="confirm irreversible deletion of expired entries",
    )
    args = parser.parse_args(argv)
    database = args.database.expanduser().resolve()

    if not database.exists():
        print(f"Aucune base mémoire existante : {database}. Aucun fichier n'a été créé.")
        return 0

    if args.command == "purge" and not args.confirm:
        print("Purge refusée : ajoute --confirm après avoir vérifié le nombre d'entrées expirées.", file=sys.stderr)
        return 1

    store: SQLiteMemoryStore | None = None
    try:
        _validate_database(database)
        store = SQLiteMemoryStore(database)
        expired = store.count_expired()
        if args.command == "inspect":
            print(f"Entrées expirées : {expired}. Aucune donnée n'a été supprimée.")
            return 0
        removed = store.purge_expired()
        print(f"Entrées expirées supprimées : {removed}. Entrées expirées détectées avant purge : {expired}.")
        return 0
    except (OSError, ValueError, sqlite3.Error) as exc:
        print(f"Opération de rétention impossible : {exc}", file=sys.stderr)
        return 1
    finally:
        if store is not None:
            store.close()


if __name__ == "__main__":
    raise SystemExit(main())
