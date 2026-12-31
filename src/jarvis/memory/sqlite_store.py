"""SQLite persistence backend for JARVIS Enterprise."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Union

from jarvis.core.memory import Memory, MemoryType
from jarvis.interfaces.memory_store import MemoryStore
from jarvis.memory.lifecycle import MemoryLifecycleState, is_expired
from jarvis.memory.text_repair import repair_mojibake


class SQLiteMemoryStore(MemoryStore):
    """Persistent local memory store backed by SQLite."""

    _SCHEMA_VERSION = 1

    def __init__(self, path: Union[str, Path] = ".data/memory.sqlite3") -> None:
        self.path = Path(path)
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._create_private_database_file()
        self._connection = sqlite3.connect(str(self.path))
        self._connection.row_factory = sqlite3.Row
        try:
            self._initialize()
        except BaseException:
            self._connection.close()
            raise

    def _create_private_database_file(self) -> None:
        """Create a new database with private POSIX permissions without chmodding existing data."""
        if os.name != "posix" or str(self.path) == ":memory:":
            return
        try:
            descriptor = os.open(
                self.path,
                os.O_CREAT | os.O_EXCL | os.O_RDWR,
                0o600,
            )
        except FileExistsError:
            # Existing databases retain their current permissions; changing them
            # could break an intentional group-shared deployment.
            return
        os.close(descriptor)

    def _initialize(self) -> None:
        current_version = int(self._connection.execute("PRAGMA user_version").fetchone()[0])
        if current_version > self._SCHEMA_VERSION:
            raise RuntimeError(
                f"Memory database schema version {current_version} is newer than "
                f"the supported version {self._SCHEMA_VERSION}."
            )

        self._connection.execute("BEGIN IMMEDIATE")
        try:
            # Version 1 formalizes the existing memories table and scope index.
            # Existing unversioned databases are upgraded in place without
            # changing stored rows or their metadata.
            self._connection.execute(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY,
                    content TEXT NOT NULL,
                    memory_type TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    metadata TEXT NOT NULL
                )
                """
            )
            self._connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_memories_scope ON memories(scope)"
            )
            if current_version < 1:
                self._connection.execute("PRAGMA user_version = 1")
            self._connection.commit()
        except BaseException:
            self._connection.rollback()
            raise

    def save(self, memory: Memory) -> None:
        self._connection.execute(
            """
            INSERT INTO memories (id, content, memory_type, scope, metadata)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                content = excluded.content,
                memory_type = excluded.memory_type,
                scope = excluded.scope,
                metadata = excluded.metadata
            """,
            (
                memory.id,
                memory.content,
                memory.memory_type.value,
                memory.scope,
                json.dumps(memory.metadata, ensure_ascii=False, sort_keys=True),
            ),
        )
        self._connection.commit()

    def get(self, memory_id: str) -> Optional[Memory]:
        row = self._connection.execute(
            "SELECT id, content, memory_type, scope, metadata FROM memories WHERE id = ?",
            (memory_id,),
        ).fetchone()
        if row is None:
            return None
        return Memory(
            id=row["id"],
            content=repair_mojibake(row["content"]),
            memory_type=MemoryType(row["memory_type"]),
            scope=row["scope"],
            metadata=json.loads(row["metadata"]),
        )

    def list_scope(self, scope: str, *, limit: int = 50) -> list[Memory]:
        """Return active memories for a session in chronological order."""
        if not scope or not scope.strip():
            raise ValueError("scope must be a non-empty identifier")
        if limit < 1:
            raise ValueError("limit must be greater than zero")

        rows = self._connection.execute(
            "SELECT id, content, memory_type, scope, metadata FROM memories WHERE scope = ?",
            (scope,),
        ).fetchall()
        now = datetime.now(timezone.utc)
        memories: list[Memory] = []
        for row in rows:
            metadata = json.loads(row["metadata"])
            state = metadata.get("lifecycle_state", MemoryLifecycleState.ACTIVE.value)
            if state != MemoryLifecycleState.ACTIVE.value or is_expired(metadata, now=now):
                continue
            memories.append(
                Memory(
                    id=row["id"],
                    content=repair_mojibake(row["content"]),
                    memory_type=MemoryType(row["memory_type"]),
                    scope=row["scope"],
                    metadata=metadata,
                )
            )
        memories.sort(key=lambda memory: memory.metadata.get("created_at", ""))
        return memories[-limit:]

    def list_by_metadata(self, key: str, value: str) -> list[Memory]:
        """Return all memories matching one metadata field, including inactive entries.

        This optional capability supports complete user-controlled export and
        deletion. Lifecycle filtering is intentionally left to the caller.
        """
        import re

        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            raise ValueError("metadata key must be a simple identifier")
        path = "$." + key
        try:
            rows = self._connection.execute(
                "SELECT id, content, memory_type, scope, metadata FROM memories "
                "WHERE json_extract(metadata, ?) = ?",
                (path, value),
            ).fetchall()
        except sqlite3.OperationalError:
            # JSON1 is available in supported SQLite builds, but retain a safe
            # Python fallback for custom SQLite distributions without the extension.
            rows = self._connection.execute(
                "SELECT id, content, memory_type, scope, metadata FROM memories"
            ).fetchall()

        memories: list[Memory] = []
        for row in rows:
            metadata = json.loads(row["metadata"])
            if metadata.get(key) != value:
                continue
            memories.append(
                Memory(
                    id=row["id"],
                    content=repair_mojibake(row["content"]),
                    memory_type=MemoryType(row["memory_type"]),
                    scope=row["scope"],
                    metadata=metadata,
                )
            )
        memories.sort(key=lambda memory: str(memory.metadata.get("created_at", "")))
        return memories

    def list_session_summaries(self, *, limit: int = 100) -> list[dict[str, object]]:
        """List persisted conversation sessions without exposing user-context memories."""
        if limit < 1:
            raise ValueError("limit must be greater than zero")

        rows = self._connection.execute(
            """
            SELECT scope, content, metadata
            FROM memories
            WHERE metadata LIKE ?
            """,
            ('%"source": "phase-15.5"%',),
        ).fetchall()
        rows = sorted(
            rows,
            key=lambda row: str(json.loads(row["metadata"]).get("created_at", "")),
        )
        now = datetime.now(timezone.utc)
        sessions: dict[str, dict[str, object]] = {}
        for row in rows:
            scope = row["scope"]
            metadata = json.loads(row["metadata"])
            if metadata.get("source") != "phase-15.5" or metadata.get("context_domain") == "user":
                continue
            if metadata.get("scope_version") == 2:
                session_id = metadata.get("session_id")
                if not isinstance(session_id, str) or not session_id.strip():
                    continue
                expected_scope = "operational-session-v2:" + hashlib.sha256(
                    session_id.encode("utf-8")
                ).hexdigest()
                if scope != expected_scope:
                    continue
            else:
                # Legacy sessions used the raw session_id as their scope. Do not
                # interpret a reserved v2 scope as a legacy identifier.
                if not scope or scope.startswith(("user:", "unpersisted:", "operational-session-v2:")):
                    continue
                session_id = scope
            state = metadata.get("lifecycle_state", MemoryLifecycleState.ACTIVE.value)
            if state != MemoryLifecycleState.ACTIVE.value or is_expired(metadata, now=now):
                continue
            created_at = str(metadata.get("created_at", ""))
            entry = sessions.get(session_id)
            if entry is None:
                first_line = repair_mojibake(row["content"]).splitlines()[0] if row["content"] else ""
                title = str(metadata.get("user_message") or first_line.removeprefix("Utilisateur: ")).strip()
                sessions[session_id] = {
                    "session_id": session_id,
                    "title": (title or "Nouvelle conversation")[:100],
                    "updated_at": created_at,
                    "message_count": 1,
                }
            else:
                entry["message_count"] = int(entry["message_count"]) + 1
                if created_at >= str(entry["updated_at"]):
                    entry["updated_at"] = created_at

        ordered = sorted(
            sessions.values(),
            key=lambda item: str(item["updated_at"]),
            reverse=True,
        )
        return ordered[:limit]

    def delete_operational_session(self, session_id: str) -> int:
        """Atomically delete one session's operational records, including legacy records."""
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValueError("session_id must be a non-empty identifier")
        session_id = session_id.strip()
        v2_scope = "operational-session-v2:" + hashlib.sha256(
            session_id.encode("utf-8")
        ).hexdigest()

        self._connection.execute("BEGIN IMMEDIATE")
        try:
            rows = self._connection.execute(
                "SELECT id, scope, metadata FROM memories WHERE scope IN (?, ?)",
                (v2_scope, session_id),
            ).fetchall()
            memory_ids: list[str] = []
            for row in rows:
                metadata = json.loads(row["metadata"])
                if metadata.get("source") != "phase-15.5" or metadata.get("context_domain") == "user":
                    continue
                if row["scope"] == v2_scope:
                    if (
                        metadata.get("scope_version") != 2
                        or metadata.get("session_id") != session_id
                    ):
                        continue
                elif metadata.get("scope_version") is not None:
                    continue
                memory_ids.append(row["id"])

            if not memory_ids:
                self._connection.commit()
                return 0
            cursor = self._connection.executemany(
                "DELETE FROM memories WHERE id = ?",
                [(memory_id,) for memory_id in memory_ids],
            )
            deleted = max(cursor.rowcount, 0)
            self._connection.commit()
            return deleted
        except BaseException:
            self._connection.rollback()
            raise

    def delete_user_context(self, user_id: str, *, project_id: str | None = None) -> int:
        """Atomically delete only canonical user-context records for an owner."""
        if not isinstance(user_id, str) or not user_id.strip():
            raise ValueError("user_id must be a non-empty identifier")
        user_id = user_id.strip()
        if project_id is not None:
            if not isinstance(project_id, str) or not project_id.strip():
                raise ValueError("project_id must be a non-empty identifier or None")
            project_id = project_id.strip()

        self._connection.execute("BEGIN IMMEDIATE")
        try:
            try:
                rows = self._connection.execute(
                    "SELECT id, scope, metadata FROM memories "
                    "WHERE json_extract(metadata, '$.user_id') = ?",
                    (user_id,),
                ).fetchall()
            except sqlite3.OperationalError:
                rows = self._connection.execute(
                    "SELECT id, scope, metadata FROM memories"
                ).fetchall()

            memory_ids: list[str] = []
            for row in rows:
                metadata = json.loads(row["metadata"])
                stored_project_id = metadata.get("project_id")
                if (
                    metadata.get("context_domain") != "user"
                    or metadata.get("user_id") != user_id
                    or (stored_project_id is not None and not isinstance(stored_project_id, str))
                    or row["scope"] != (
                        f"user:{user_id}:project:{stored_project_id}"
                        if stored_project_id
                        else f"user:{user_id}"
                    )
                    or (project_id is not None and stored_project_id != project_id)
                ):
                    continue
                memory_ids.append(row["id"])

            if not memory_ids:
                self._connection.commit()
                return 0
            cursor = self._connection.executemany(
                "DELETE FROM memories WHERE id = ?",
                [(memory_id,) for memory_id in memory_ids],
            )
            deleted = max(cursor.rowcount, 0)
            self._connection.commit()
            return deleted
        except BaseException:
            self._connection.rollback()
            raise

    def delete(self, memory_id: str) -> bool:
        cursor = self._connection.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
        self._connection.commit()
        return cursor.rowcount > 0

    def delete_many(self, memory_ids: list[str]) -> int:
        """Delete a set of records atomically and return the number removed."""
        identifiers = [memory_id for memory_id in memory_ids if isinstance(memory_id, str) and memory_id]
        if not identifiers:
            return 0
        with self._connection:
            cursor = self._connection.executemany(
                "DELETE FROM memories WHERE id = ?",
                [(memory_id,) for memory_id in identifiers],
            )
        return max(cursor.rowcount, 0)

    def count(self) -> int:
        row = self._connection.execute("SELECT COUNT(*) AS count FROM memories").fetchone()
        return int(row["count"])

    def count_expired(self) -> int:
        """Count expired or explicitly expired memories without deleting anything."""
        rows = self._connection.execute("SELECT metadata FROM memories").fetchall()
        now = datetime.now(timezone.utc)
        count = 0
        for row in rows:
            metadata = json.loads(row["metadata"])
            state = metadata.get("lifecycle_state", MemoryLifecycleState.ACTIVE.value)
            if state == MemoryLifecycleState.EXPIRED.value or is_expired(metadata, now=now):
                count += 1
        return count

    def purge_expired(self) -> int:
        rows = self._connection.execute("SELECT id, metadata FROM memories").fetchall()
        ids: list[str] = []
        now = datetime.now(timezone.utc)
        for row in rows:
            metadata = json.loads(row["metadata"])
            state = metadata.get("lifecycle_state", MemoryLifecycleState.ACTIVE.value)
            if state == MemoryLifecycleState.EXPIRED.value or is_expired(metadata, now=now):
                ids.append(row["id"])
        if not ids:
            return 0
        self._connection.executemany("DELETE FROM memories WHERE id = ?", [(memory_id,) for memory_id in ids])
        self._connection.commit()
        return len(ids)

    def close(self) -> None:
        self._connection.close()
