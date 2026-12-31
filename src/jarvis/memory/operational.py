"""Operational memory bridge for the first live JARVIS pipeline."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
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
    """Persist conversation exchanges and build bounded session context.

    Version 2 scopes are derived from the session identifier, so they cannot
    collide with user/project scopes. Legacy raw scopes remain readable, but
    only records carrying the operational-memory marker are accepted.
    """

    _SCOPE_PREFIX = "operational-session-v2:"

    def __init__(self, store: MemoryStore, retriever: MemoryRetriever) -> None:
        self.store = store
        self.retriever = retriever

    @classmethod
    def _scope(cls, session_id: str) -> str:
        digest = hashlib.sha256(session_id.encode("utf-8")).hexdigest()
        return f"{cls._SCOPE_PREFIX}{digest}"

    def _resolve_session_memory(
        self, candidate: Memory, session_id: str, *, legacy: bool
    ) -> Memory | None:
        """Resolve retrieval results against persisted ownership and scope data."""
        memory = self.store.get(candidate.id)
        if memory is None:
            return None
        metadata = memory.metadata
        if metadata.get("source") != "phase-15.5" or metadata.get("context_domain") == "user":
            return None
        if legacy:
            if memory.scope != session_id or metadata.get("scope_version") is not None:
                return None
        elif (
            memory.scope != self._scope(session_id)
            or metadata.get("scope_version") != 2
            or metadata.get("session_id") != session_id
        ):
            return None
        return memory

    def _session_scopes(self, session_id: str) -> tuple[tuple[str, bool], ...]:
        """Return the namespaced scope and the backward-compatible legacy scope."""
        return ((self._scope(session_id), False), (session_id, True))

    def build_context(self, session_id: str | None, query: str, *, limit: int = 5) -> str:
        if not query or not query.strip():
            raise ValueError("La requête de mémoire ne peut pas être vide.")
        if limit < 1:
            raise ValueError("La limite de mémoire doit être supérieure à zéro.")
        if session_id is None or not session_id.strip():
            return ""
        session_id = session_id.strip()
        list_scope = getattr(self.store, "list_scope", None)
        recent_by_id: dict[str, Memory] = {}
        if callable(list_scope):
            for scope, legacy in self._session_scopes(session_id):
                for candidate in list_scope(scope, limit=limit):
                    memory = self._resolve_session_memory(candidate, session_id, legacy=legacy)
                    if memory is not None:
                        recent_by_id[memory.id] = memory
        recent = sorted(
            recent_by_id.values(),
            key=lambda memory: (str(memory.metadata.get("created_at", "")), memory.id),
        )[-min(RECENT_EXCHANGES, limit):]
        recent_ids = {memory.id for memory in recent}

        relevant_by_id: dict[str, Memory] = {}
        for scope, legacy in self._session_scopes(session_id):
            for result in self.retriever.search(query, limit=limit, scope=scope):
                memory = self._resolve_session_memory(result.memory, session_id, legacy=legacy)
                if memory is not None and memory.id not in recent_ids:
                    relevant_by_id[memory.id] = memory
        relevant = sorted(
            relevant_by_id.values(),
            key=lambda memory: (str(memory.metadata.get("created_at", "")), memory.id),
        )[: max(0, limit - len(recent))]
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
        normalized_session_id = session_id.strip() if session_id and session_id.strip() else None
        memory = Memory(
            id=f"conversation-{uuid4().hex}",
            content=f"Utilisateur: {user_message}\nJARVIS: {response}",
            memory_type=MemoryType.SHORT_TERM,
            scope=self._scope(normalized_session_id) if normalized_session_id else f"unpersisted:{uuid4().hex}",
            metadata={
                "source": "phase-15.5",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "persisted": normalized_session_id is not None,
                "scope_version": 2 if normalized_session_id is not None else None,
                "session_id": normalized_session_id,
                # Keep structured fields so arbitrary user text containing the
                # legacy delimiter cannot corrupt history restoration.
                "user_message": user_message,
                "assistant_response": response,
            },
        )
        if normalized_session_id is not None:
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
        session_id = session_id.strip()
        memories: dict[str, Memory] = {}
        for scope, legacy in self._session_scopes(session_id):
            for candidate in list_scope(scope, limit=limit):
                memory = self._resolve_session_memory(candidate, session_id, legacy=legacy)
                if memory is not None:
                    memories[memory.id] = memory
        ordered = sorted(
            memories.values(),
            key=lambda memory: (str(memory.metadata.get("created_at", "")), memory.id),
        )
        return [self._history_item(memory) for memory in ordered[-limit:]]

    def delete_session(self, session_id: str) -> int:
        """Delete operational history for one session without touching user context."""
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValueError("session_id must be a non-empty identifier")
        session_id = session_id.strip()
        delete_session = getattr(self.store, "delete_operational_session", None)
        if callable(delete_session):
            return int(delete_session(session_id))

        list_scope = getattr(self.store, "list_scope", None)
        if not callable(list_scope):
            raise NotImplementedError("Le stockage ne prend pas en charge la suppression des sessions.")
        memory_ids: list[str] = []
        for scope, legacy in self._session_scopes(session_id):
            for candidate in list_scope(scope, limit=100000):
                memory = self._resolve_session_memory(candidate, session_id, legacy=legacy)
                if memory is not None:
                    memory_ids.append(memory.id)
        delete_many = getattr(self.store, "delete_many", None)
        if callable(delete_many):
            return int(delete_many(memory_ids))
        return sum(int(self.store.delete(memory_id)) for memory_id in memory_ids)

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
