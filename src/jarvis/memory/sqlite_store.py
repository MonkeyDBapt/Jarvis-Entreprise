"""SQLite persistence backend for JARVIS Enterprise."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Union

from jarvis.core.memory import Memory, MemoryType
from jarvis.interfaces.memory_store import MemoryStore
from jarvis.memory.lifecycle import _EXPIRES_AT_KEY, MemoryLifecycleState, is_expired


class SQLiteMemoryStore(MemoryStore):
    """Persistent local memory store backed by SQLite."""

    def __init__(self, path: Union[str, Path] = ".data/memory.sqlite3") -> None:
        self.path = Path(path)
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(str(self.path))
        self._connection.row_factory = sqlite3.Row
        self._initialize()

    def _initialize(self) -> None:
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
        self._connection.commit()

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
            content=row["content"],
            memory_type=MemoryType(row["memory_type"]),
            scope=row["scope"],
            metadata=json.loads(row["metadata"]),
        )

    def list_scopes(self, *, limit: int = 50) -> list[dict[str, str]]:
        """Return persisted conversation scopes for the session sidebar."""
        if limit < 1:
            raise ValueError("limit must be greater than zero")

        rows = self._connection.execute(
            """
            SELECT scope, MAX(json_extract(metadata, '$.created_at')) AS created_at
            FROM memories
            WHERE scope != '__anonymous__'
              AND json_extract(metadata, '$.source') = 'phase-15.5'
            GROUP BY scope
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [
            {
                "session_id": row["scope"],
                "created_at": str(row["created_at"] or ""),
            }
            for row in rows
        ]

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
                    content=row["content"],
                    memory_type=MemoryType(row["memory_type"]),
                    scope=row["scope"],
                    metadata=metadata,
                )
            )
        memories.sort(
            key=lambda memory: memory.metadata.get("created_at", ""),
        )
        return memories[-limit:]

    def delete(self, memory_id: str) -> bool:
        cursor = self._connection.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
        self._connection.commit()
        return cursor.rowcount > 0

    def count(self) -> int:
        row = self._connection.execute("SELECT COUNT(*) AS count FROM memories").fetchone()
        return int(row["count"])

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
