"""User/project context memory with explicit scope and retention controls."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable
from uuid import uuid4

from jarvis.core.memory import Memory, MemoryType
from jarvis.interfaces.memory_retriever import MemoryRetriever
from jarvis.interfaces.memory_store import MemoryStore


class UserContextCategory(str, Enum):
    PROFILE = "profile"
    PREFERENCE = "preference"
    PROJECT = "project"
    CONVERSATION = "conversation"


@dataclass(frozen=True, slots=True)
class UserContextItem:
    """Explicit user-context data; no automatic extraction is performed."""

    content: str
    category: UserContextCategory
    user_id: str
    project_id: str | None = None
    source: str = "explicit"
    sensitive: bool = False
    memory_id: str | None = None


class UserContextMemory:
    """Manage user context without mixing it with generic operational memory."""

    def __init__(self, store: MemoryStore, retriever: MemoryRetriever) -> None:
        self.store = store
        self.retriever = retriever

    @staticmethod
    def _scope(user_id: str, project_id: str | None = None) -> str:
        if not user_id or not user_id.strip():
            raise ValueError("user_id must be a non-empty identifier")
        return f"user:{user_id}:project:{project_id}" if project_id else f"user:{user_id}"

    def remember(self, item: UserContextItem, *, allow_sensitive: bool = False) -> Memory:
        if not item.content.strip():
            raise ValueError("Le contenu du contexte utilisateur ne peut pas être vide.")
        if item.sensitive and not allow_sensitive:
            raise PermissionError("Le stockage de contexte sensible nécessite une autorisation explicite.")
        memory = Memory(
            id=item.memory_id or f"user-context-{uuid4().hex}",
            content=item.content,
            memory_type=MemoryType.LONG_TERM if item.category is not UserContextCategory.CONVERSATION else MemoryType.CONTEXTUAL,
            scope=self._scope(item.user_id, item.project_id),
            metadata={
                "context_domain": "user",
                "category": item.category.value,
                "user_id": item.user_id,
                "project_id": item.project_id,
                "source": item.source,
                "sensitive": item.sensitive,
            },
        )
        self.store.save(memory)
        return memory

    def forget(self, memory_id: str, *, user_id: str) -> bool:
        memory = self.store.get(memory_id)
        if memory is None:
            return False
        if memory.metadata.get("context_domain") != "user" or memory.metadata.get("user_id") != user_id:
            raise PermissionError("Cette mémoire utilisateur n'appartient pas à l'utilisateur indiqué.")
        return self.store.delete(memory_id)

    def search(
        self,
        query: str,
        *,
        user_id: str,
        project_id: str | None = None,
        limit: int = 5,
        categories: Iterable[UserContextCategory] | None = None,
        allow_sensitive: bool = False,
    ) -> list[Memory]:
        if limit < 1:
            raise ValueError("La limite de contexte utilisateur doit être supérieure à zéro.")
        scopes = [self._scope(user_id, project_id)]
        if project_id is not None:
            scopes.append(self._scope(user_id))
        allowed = {category.value for category in categories} if categories is not None else None
        collected = []
        seen: set[str] = set()
        per_scope_limit = max(limit, 1)
        for scope in scopes:
            for result in self.retriever.search(query, limit=per_scope_limit, scope=scope):
                memory = result.memory
                if memory.id in seen:
                    continue
                if memory.metadata.get("context_domain") != "user":
                    continue
                if memory.metadata.get("sensitive", False) and not allow_sensitive:
                    continue
                if allowed is not None and memory.metadata.get("category") not in allowed:
                    continue
                seen.add(memory.id)
                collected.append(result)
        collected.sort(key=lambda result: (-result.score, result.memory.id))
        return [result.memory for result in collected[:limit]]

    def build_context(
        self,
        query: str,
        *,
        user_id: str,
        project_id: str | None = None,
        limit: int = 5,
        max_characters: int = 4000,
        allow_sensitive: bool = False,
    ) -> str:
        if max_characters < 1:
            raise ValueError("La taille maximale du contexte utilisateur doit être supérieure à zéro.")
        memories = self.search(
            query,
            user_id=user_id,
            project_id=project_id,
            limit=limit,
            allow_sensitive=allow_sensitive,
        )
        lines: list[str] = []
        for memory in memories:
            category = memory.metadata.get("category", "unknown")
            candidate = "\n".join(lines + [f"[{category}] {memory.content}"])
            if len(candidate) > max_characters:
                break
            lines.append(f"[{category}] {memory.content}")
        return "\n".join(lines)


    def close(self) -> None:
        """Release the persistence and retrieval resources owned by this context."""
        close_store = getattr(self.store, "close", None)
        if callable(close_store):
            close_store()
        close_retriever = getattr(self.retriever, "close", None)
        if callable(close_retriever):
            close_retriever()


__all__ = ["UserContextCategory", "UserContextItem", "UserContextMemory"]
