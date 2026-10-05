"""Operational memory bridge for the first live JARVIS pipeline."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from jarvis.core.memory import Memory, MemoryType
from jarvis.interfaces.memory_retriever import MemoryRetriever
from jarvis.interfaces.memory_store import MemoryStore


class OperationalMemory:
    """Persist conversation exchanges and build bounded session context."""

    def __init__(self, store: MemoryStore, retriever: MemoryRetriever) -> None:
        self.store = store
        self.retriever = retriever

    def build_context(self, session_id: str | None, query: str, *, limit: int = 5) -> str:
        if not query or not query.strip():
            raise ValueError("La requête de mémoire ne peut pas être vide.")
        if limit < 1:
            raise ValueError("La limite de mémoire doit être supérieure à zéro.")

        scope = session_id or "__anonymous__"
        results = self.retriever.search(query, limit=limit, scope=scope)
        lines = [f"[conversation] {result.memory.content}" for result in results]
        return "\n".join(lines)

    def remember_exchange(
        self,
        session_id: str | None,
        user_message: str,
        response: str,
    ) -> Memory:
        scope = session_id or "__anonymous__"
        memory = Memory(
            id=f"conversation-{uuid4().hex}",
            content=f"Utilisateur: {user_message}\nJARVIS: {response}",
            memory_type=MemoryType.SHORT_TERM,
            scope=scope,
            metadata={
                "source": "phase-15.5",
                "created_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        self.store.save(memory)
        return memory

    def sessions(self, *, limit: int = 50) -> list[dict[str, str]]:
        """Return persisted conversation sessions when the backend exposes scopes."""
        list_scopes = getattr(self.store, "list_scopes", None)
        if not callable(list_scopes):
            return []
        return list_scopes(limit=limit)

    def session_history(self, session_id: str | None, *, limit: int = 50) -> list[dict[str, str]]:
        """Return persisted exchanges in display order when the backend supports it."""
        scope = session_id or "__anonymous__"
        list_scope = getattr(self.store, "list_scope", None)
        if not callable(list_scope):
            return []
        messages: list[dict[str, str]] = []
        for memory in list_scope(scope, limit=limit):
            if memory.metadata.get("source") != "phase-15.5":
                continue
            content = memory.content
            user_marker = "Utilisateur: "
            assistant_marker = "\nJARVIS: "
            if user_marker in content and assistant_marker in content:
                user_text, assistant_text = content.split(assistant_marker, 1)
                messages.append({
                    "role": "user",
                    "content": user_text.removeprefix(user_marker),
                    "created_at": str(memory.metadata.get("created_at", "")),
                })
                messages.append({
                    "role": "assistant",
                    "content": assistant_text,
                    "created_at": str(memory.metadata.get("created_at", "")),
                })
            else:
                messages.append({
                    "role": "assistant",
                    "content": content,
                    "created_at": str(memory.metadata.get("created_at", "")),
                })
        return messages

    def close(self) -> None:
        close_store = getattr(self.store, "close", None)
        if callable(close_store):
            close_store()
        close_retriever = getattr(self.retriever, "close", None)
        if callable(close_retriever):
            close_retriever()
