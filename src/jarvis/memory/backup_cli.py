"""Safe backup and restore helpers for JARVIS' local SQLite memory database."""

from __future__ import annotations

import argparse
from contextlib import closing
import os
import sqlite3
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from jarvis.runtime import data_dir


def _timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def _validate_database(path: Path) -> None:
    if not path.is_file():
        raise FileNotFoundError(f"Base SQLite introuvable : {path}")
    with closing(sqlite3.connect(str(path))) as connection:
        result = connection.execute("PRAGMA integrity_check").fetchone()
        if result is None or result[0] != "ok":
            raise ValueError(f"Intégrité SQLite invalide pour {path}: {result!r}")
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        if "memories" not in tables:
            raise ValueError(f"Le fichier ne contient pas la table JARVIS 'memories' : {path}")


def create_backup(source_path: Path, destination_path: Path, *, overwrite: bool = False) -> Path:
    """Create an integrity-checked SQLite snapshot and atomically publish it."""
    source_path = source_path.expanduser().resolve()
    destination_path = destination_path.expanduser().resolve()
    if source_path == destination_path:
        raise ValueError("Le fichier source et la sauvegarde doivent être différents.")
    if not source_path.is_file():
        raise FileNotFoundError(f"Base SQLite introuvable : {source_path}")
    if destination_path.exists() and not overwrite:
        raise FileExistsError(f"La sauvegarde existe déjà : {destination_path}")

    destination_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=f".{destination_path.name}.",
            suffix=".tmp",
            dir=destination_path.parent,
            delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
        with closing(sqlite3.connect(str(source_path))) as source, closing(
            sqlite3.connect(str(temporary_path))
        ) as target:
            source.backup(target)
            result = target.execute("PRAGMA integrity_check").fetchone()
            if result is None or result[0] != "ok":
                raise ValueError(f"La sauvegarde SQLite n'est pas intègre : {result!r}")
            tables = {
                row[0]
                for row in target.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                ).fetchall()
            }
            if "memories" not in tables:
                raise ValueError("La base source ne contient pas la table JARVIS 'memories'.")
        if destination_path.exists() and not overwrite:
            raise FileExistsError(f"La sauvegarde existe déjà : {destination_path}")
        os.replace(temporary_path, destination_path)
        temporary_path = None
        try:
            destination_path.chmod(0o600)
        except OSError:
            # Windows ACLs are managed by the OS; chmod is best-effort there.
            pass
        _validate_database(destination_path)
        return destination_path
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass


def restore_backup(
    backup_path: Path,
    database_path: Path,
    *,
    confirm: bool = False,
) -> Path | None:
    """Restore an integrity-checked backup after preserving the current database.

    Returns the pre-restore backup path when a current database existed.
    """
    if not confirm:
        raise PermissionError("La restauration exige --confirm.")
    backup_path = backup_path.expanduser().resolve()
    database_path = database_path.expanduser().resolve()
    if backup_path == database_path:
        raise ValueError("Le fichier de sauvegarde et la base cible doivent être différents.")
    _validate_database(backup_path)

    pre_restore_backup: Path | None = None
    if database_path.exists():
        pre_restore_backup = (
            database_path.parent
            / "backups"
            / f"pre-restore-{_timestamp()}.sqlite3"
        )
        try:
            create_backup(database_path, pre_restore_backup)
        except (ValueError, sqlite3.Error) as exc:
            message = str(exc).casefold()
            if isinstance(exc, sqlite3.Error) and not any(
                marker in message
                for marker in ("not a database", "malformed", "integrity_check")
            ):
                raise
            # Keep a raw recovery copy when the current database is corrupt.
            # The valid requested backup can still be restored afterwards.
            pre_restore_backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(database_path, pre_restore_backup)
            for suffix in ("-wal", "-shm"):
                sidecar = Path(str(database_path) + suffix)
                if sidecar.is_file():
                    shutil.copy2(sidecar, Path(str(pre_restore_backup) + suffix))
            print(
                f"AVERTISSEMENT : la base actuelle n'a pas passé le contrôle SQLite "
                f"({exc}). Une copie brute de récupération a été conservée : {pre_restore_backup}",
                file=sys.stderr,
            )

    create_backup(backup_path, database_path, overwrite=True)
    return pre_restore_backup


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sauvegarder ou restaurer la base SQLite locale de JARVIS.")
    parser.add_argument(
        "--database",
        type=Path,
        default=data_dir() / "memory.sqlite3",
        help="chemin de la base active (défaut : dossier de données JARVIS)",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    backup_parser = subparsers.add_parser("backup", help="créer une sauvegarde vérifiée")
    backup_parser.add_argument("--output", type=Path, help="chemin de sauvegarde ; défaut : .data/backups/")
    backup_parser.add_argument("--overwrite", action="store_true", help="remplacer une sauvegarde existante")
    restore_parser = subparsers.add_parser("restore", help="restaurer une sauvegarde vérifiée")
    restore_parser.add_argument("--input", type=Path, required=True, help="fichier de sauvegarde")
    restore_parser.add_argument("--confirm", action="store_true", help="confirmer la restauration destructive")
    args = parser.parse_args(argv)

    try:
        if args.command == "backup":
            output = args.output or (
                data_dir() / "backups" / f"memory-{_timestamp()}.sqlite3"
            )
            result = create_backup(args.database, output, overwrite=args.overwrite)
            print(f"Sauvegarde vérifiée : {result}")
            print("Cette sauvegarde contient toute la base, y compris les sessions et les mémoires sensibles éventuelles.")
            return 0

        print(
            "AVERTISSEMENT : arrête JARVIS avant de restaurer sa base SQLite.",
            file=sys.stderr,
        )
        pre_restore = restore_backup(args.input, args.database, confirm=args.confirm)
        if pre_restore is not None:
            print(f"Base actuelle sauvegardée avant restauration : {pre_restore}")
        print(f"Restauration vérifiée : {args.database}")
        print("Redémarre JARVIS uniquement après avoir vérifié que la restauration a réussi.")
        return 0
    except (OSError, ValueError, sqlite3.Error, PermissionError) as exc:
        print(f"Opération de sauvegarde/restauration impossible : {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
