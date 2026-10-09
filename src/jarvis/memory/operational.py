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
        # Never retrieve conversation history from a shared anonymous scope.
        if session_id is None or not session_id.strip():
            return ""

        results = self.retriever.search(query, limit=limit, scope=session_id.strip())
        lines = [f"[conversation] {result.memory.content}" for result in results]
        return "\n".join(lines)

    def remember_exchange(
        self,
        session_id: str | None,
        user_message: str,
        response: str,
    ) -> Memory:
        scope = session_id.strip() if session_id and session_id.strip() else None
        memory = Memory(
            id=f"conversation-{uuid4().hex}",
            content=f"Utilisateur: {user_message}\nJARVIS: {response}",
            memory_type=MemoryType.SHORT_TERM,
            scope=scope or f"unpersisted:{uuid4().hex}",
            metadata={
                "source": "phase-15.5",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "persisted": scope is not None,
            },
        )
        # Requests without a session cannot safely be associated with later
        # requests, so do not persist them under a shared global scope.
        if scope is not None:
            self.store.save(memory)
        return memory

    def session_history(self, session_id: str | None, *, limit: int = 50) -> list[dict[str, str]]:
        """Return persisted exchanges in display order when the backend supports it."""
        if session_id is None or not session_id.strip():
            return []
        list_scope = getattr(self.store, "list_scope", None)
        if not callable(list_scope):
            return []
        return [
            {"content": memory.content, "created_at": str(memory.metadata.get("created_at", ""))}
            for memory in list_scope(session_id.strip(), limit=limit)
            if memory.metadata.get("source") == "phase-15.5"
        ]

    def close(self) -> None:
        close_store = getattr(self.store, "close", None)
        if callable(close_store):
            close_store()
        close_retriever = getattr(self.retriever, "close", None)
        if callable(close_retriever):
            close_retriever()
