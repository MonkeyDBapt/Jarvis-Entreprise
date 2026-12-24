"""Operational memory bridge for the first live JARVIS pipeline."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from jarvis.core.memory import Memory, MemoryType
from jarvis.interfaces.memory_retriever import MemoryRetriever
from jarvis.interfaces.memory_store import MemoryStore


# Follow-up questions rarely repeat the words of the previous turn ("et pourquoi ?"),
# so the latest exchanges are always supplied in addition to lexical matches.
RECENT_EXCHANGES = 3
MAX_EXCHANGE_CHARACTERS = 4000


def _bounded(content: str) -> str:
    if len(content) <= MAX_EXCHANGE_CHARACTERS:
        return content
    return content[:MAX_EXCHANGE_CHARACTERS].rstrip() + " […]"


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
        if session_id is None or not session_id.strip():
            return ""
        scope = session_id.strip()
        list_scope = getattr(self.store, "list_scope", None)
        recent = list_scope(scope, limit=min(RECENT_EXCHANGES, limit)) if callable(list_scope) else []
        recent_ids = {memory.id for memory in recent}
        relevant = [
            result.memory
            for result in self.retriever.search(query, limit=limit, scope=scope)
            if result.memory.id not in recent_ids
        ][: limit - len(recent)]
        relevant.sort(key=lambda memory: str(memory.metadata.get("created_at", "")))
        # Chronological order keeps the latest exchange next to the new request.
        return "\n".join(
            f"[conversation] {_bounded(memory.content)}" for memory in (*relevant, *recent)
        )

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
                # Keep structured fields so arbitrary user text containing the
                # legacy delimiter cannot corrupt history restoration.
                "user_message": user_message,
                "assistant_response": response,
            },
        )
        if scope is not None:
            self.store.save(memory)
        return memory

    @staticmethod
    def _history_item(memory: Memory) -> dict[str, str]:
        """Expose normalized fields while retaining the historical content field."""
        metadata = memory.metadata
        if "user_message" in metadata and "assistant_response" in metadata:
            return {
                "content": memory.content,
                "user": str(metadata["user_message"]),
                "assistant": str(metadata["assistant_response"]),
                "created_at": str(metadata.get("created_at", "")),
            }
        # Compatibility with exchanges persisted before structured fields existed.
        user_message, separator, response = memory.content.partition("\nJARVIS: ")
        if separator:
            user_message = user_message.removeprefix("Utilisateur: ")
            return {
                "content": memory.content,
                "user": user_message,
                "assistant": response,
                "created_at": str(metadata.get("created_at", "")),
            }
        return {
            "content": memory.content,
            "user": memory.content,
            "assistant": "",
            "created_at": str(metadata.get("created_at", "")),
        }

    def session_history(self, session_id: str | None, *, limit: int = 50) -> list[dict[str, str]]:
        """Return persisted exchanges in display order when the backend supports it."""
        if session_id is None or not session_id.strip():
            return []
        list_scope = getattr(self.store, "list_scope", None)
        if not callable(list_scope):
            return []
        return [
            self._history_item(memory)
            for memory in list_scope(session_id.strip(), limit=limit)
            if memory.metadata.get("source") == "phase-15.5"
        ]

    def list_sessions(self, *, limit: int = 100) -> list[dict[str, object]]:
        """List known persisted sessions when supported by the configured store."""
        if limit < 1:
            raise ValueError("limit must be greater than zero")
        list_summaries = getattr(self.store, "list_session_summaries", None)
        if not callable(list_summaries):
            return []
        return list_summaries(limit=limit)

    def close(self) -> None:
        close_store = getattr(self.store, "close", None)
        if callable(close_store):
            close_store()
        close_retriever = getattr(self.retriever, "close", None)
        if callable(close_retriever):
            close_retriever()
