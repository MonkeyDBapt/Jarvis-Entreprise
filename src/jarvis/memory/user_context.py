"""User/project context memory with explicit scope and retention controls."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import re
from typing import Iterable
from uuid import uuid4

from jarvis.core.memory import Memory, MemoryType
from jarvis.interfaces.memory_lifecycle import MemoryLifecycleState
from jarvis.interfaces.memory_retriever import MemoryRetriever
from jarvis.interfaces.memory_store import MemoryStore
from jarvis.memory.lifecycle import is_expired
from jarvis.memory.retention import MemoryRetentionPolicy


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

    def __init__(
        self,
        store: MemoryStore,
        retriever: MemoryRetriever,
        *,
        retention_policy: MemoryRetentionPolicy | None = None,
    ) -> None:
        self.store = store
        self.retriever = retriever
        self.retention_policy = retention_policy or MemoryRetentionPolicy.from_environment()

    def _apply_retention_policy(
        self,
        metadata: dict[str, object],
        category: UserContextCategory,
        *,
        now: datetime,
    ) -> None:
        # Only remove expirations previously created by this policy. A manually
        # assigned expires_at remains authoritative and is never overwritten.
        if "retention_policy_days" in metadata:
            metadata.pop("expires_at", None)
            metadata.pop("retention_policy_days", None)
        if "expires_at" in metadata:
            return
        days = self.retention_policy.days_for(category.value)
        if days is None:
            return
        metadata.update(self.retention_policy.expiration_for(category.value, now=now))
        metadata["retention_policy_days"] = days

    @staticmethod
    def _scope(user_id: str, project_id: str | None = None) -> str:
        pattern = r"[A-Za-z0-9._-]{1,128}"
        if not isinstance(user_id, str) or not re.fullmatch(pattern, user_id):
            raise ValueError("user_id must contain 1-128 letters, digits, dots, underscores or hyphens")
        if project_id is not None and (
            not isinstance(project_id, str) or not re.fullmatch(pattern, project_id)
        ):
            raise ValueError("project_id must contain 1-128 letters, digits, dots, underscores or hyphens")
        return f"user:{user_id}:project:{project_id}" if project_id is not None else f"user:{user_id}"

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _is_active(memory: Memory) -> bool:
        """Only active, unexpired entries may satisfy duplicate detection or retrieval."""
        state = memory.metadata.get("lifecycle_state", MemoryLifecycleState.ACTIVE.value)
        if state != MemoryLifecycleState.ACTIVE.value:
            return False
        return not is_expired(memory.metadata)

    def _find_duplicate(self, item: UserContextItem) -> Memory | None:
        """Find an exact, active duplicate in the same scope."""
        scope = self._scope(item.user_id, item.project_id)
        list_scope = getattr(self.store, "list_scope", None)
        if callable(list_scope):
            candidates = list_scope(scope, limit=10000)
        else:
            candidates = [
                result.memory
                for result in self.retriever.search(item.content, limit=100, scope=scope)
            ]
        for candidate in candidates:
            memory = self.store.get(candidate.id)
            if memory is None or memory.scope != scope or not self._is_active(memory):
                continue
            metadata = memory.metadata
            if (
                metadata.get("context_domain") == "user"
                and metadata.get("user_id") == item.user_id
                and metadata.get("project_id") == item.project_id
                and metadata.get("category") == item.category.value
                and metadata.get("sensitive", False) == item.sensitive
                and memory.content == item.content
            ):
                return memory
        return None

    def remember(self, item: UserContextItem, *, allow_sensitive: bool = False) -> Memory:
        """Create context, deduplicate exact repeats, or update by explicit memory_id."""
        if not item.content.strip():
            raise ValueError("Le contenu du contexte utilisateur ne peut pas être vide.")
        scope = self._scope(item.user_id, item.project_id)
        if item.project_id is not None and not item.project_id.strip():
            raise ValueError("project_id doit être un identifiant non vide ou None.")
        if item.sensitive and not allow_sensitive:
            raise PermissionError("Le stockage de contexte sensible nécessite une autorisation explicite.")

        now_datetime = datetime.now(timezone.utc)
        now = now_datetime.isoformat()
        existing = self.store.get(item.memory_id) if item.memory_id else None
        if existing is not None:
            if (
                existing.metadata.get("context_domain") != "user"
                or existing.metadata.get("user_id") != item.user_id
                or existing.scope != scope
            ):
                raise PermissionError("Cette mémoire utilisateur n'appartient pas à l'espace indiqué.")
            if existing.metadata.get("project_id") != item.project_id:
                raise PermissionError("Une mémoire ne peut pas être déplacée vers un autre projet lors d'une mise à jour.")
            if existing.metadata.get("sensitive", False) and not allow_sensitive:
                raise PermissionError("La modification d'une mémoire sensible nécessite une autorisation explicite.")
            metadata = dict(existing.metadata)
            metadata.update({
                "category": item.category.value,
                "source": item.source,
                "sensitive": item.sensitive,
                "updated_at": now,
                "created_at": metadata.get("created_at", now),
            })
            self._apply_retention_policy(metadata, item.category, now=now_datetime)
            memory = Memory(
                id=existing.id,
                content=item.content,
                memory_type=MemoryType.CONTEXTUAL if item.category is UserContextCategory.CONVERSATION else MemoryType.LONG_TERM,
                scope=scope,
                metadata=metadata,
            )
            self.store.save(memory)
            return memory

        if item.memory_id is None:
            duplicate = self._find_duplicate(item)
            if duplicate is not None:
                return duplicate

        metadata: dict[str, object] = {
            "context_domain": "user",
            "category": item.category.value,
            "user_id": item.user_id,
            "project_id": item.project_id,
            "source": item.source,
            "sensitive": item.sensitive,
            "created_at": now,
            "updated_at": now,
        }
        self._apply_retention_policy(metadata, item.category, now=now_datetime)
        memory = Memory(
            id=item.memory_id or f"user-context-{uuid4().hex}",
            content=item.content,
            memory_type=MemoryType.CONTEXTUAL if item.category is UserContextCategory.CONVERSATION else MemoryType.LONG_TERM,
            scope=scope,
            metadata=metadata,
        )
        self.store.save(memory)
        return memory

    def update(
        self,
        memory_id: str,
        item: UserContextItem,
        *,
        user_id: str,
        allow_sensitive: bool = False,
    ) -> Memory:
        """Update an existing item only when its owner and project scope match."""
        if not memory_id or not memory_id.strip():
            raise ValueError("memory_id doit être un identifiant non vide.")
        existing = self.store.get(memory_id)
        if existing is None:
            raise KeyError(f"Mémoire utilisateur introuvable : {memory_id}")
        if existing.metadata.get("context_domain") != "user" or existing.metadata.get("user_id") != user_id:
            raise PermissionError("Cette mémoire utilisateur n'appartient pas à l'utilisateur indiqué.")
        if item.user_id != user_id or existing.metadata.get("project_id") != item.project_id:
            raise PermissionError("Le propriétaire et le projet doivent rester identiques lors d'une mise à jour.")
        return self.remember(
            UserContextItem(
                content=item.content,
                category=item.category,
                user_id=user_id,
                project_id=item.project_id,
                source=item.source,
                sensitive=item.sensitive,
                memory_id=memory_id,
            ),
            allow_sensitive=allow_sensitive,
        )

    def forget(self, memory_id: str, *, user_id: str) -> bool:
        memory = self.store.get(memory_id)
        if memory is None:
            return False
        project_id = memory.metadata.get("project_id")
        if (
            memory.metadata.get("context_domain") != "user"
            or memory.metadata.get("user_id") != user_id
            or (project_id is not None and not isinstance(project_id, str))
            or memory.scope != self._scope(user_id, project_id)
        ):
            raise PermissionError("Cette mémoire utilisateur n'appartient pas à l'espace indiqué.")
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
        scopes = [(self._scope(user_id, project_id), project_id)]
        if project_id is not None:
            scopes.append((self._scope(user_id), None))
        allowed = {category.value for category in categories} if categories is not None else None
        collected = []
        seen: set[str] = set()
        per_scope_limit = max(limit, 1)
        for scope, expected_project_id in scopes:
            for result in self.retriever.search(query, limit=per_scope_limit, scope=scope):
                memory = self.store.get(result.memory.id)
                if memory is None or memory.id in seen:
                    continue
                if (
                    memory.scope != scope
                    or memory.metadata.get("context_domain") != "user"
                    or memory.metadata.get("user_id") != user_id
                    or memory.metadata.get("project_id") != expected_project_id
                ):
                    continue
                # Enforce lifecycle at this boundary even when a custom retriever
                # does not implement lifecycle filtering itself.
                if not self._is_active(memory):
                    continue
                if memory.metadata.get("sensitive", False) and not allow_sensitive:
                    continue
                if allowed is not None and memory.metadata.get("category") not in allowed:
                    continue
                seen.add(memory.id)
                collected.append(result)
        collected.sort(key=lambda result: (-result.score, result.memory.id))
        return [result.memory for result in collected[:limit]]

    def list_items(
        self,
        *,
        user_id: str,
        project_id: str | None = None,
        limit: int = 100,
        allow_sensitive: bool = False,
    ) -> list[UserContextItem]:
        """List active explicit memories for a user and optional project scope.

        Project-scoped views include project memories and user-wide memories.
        This operation requires a store implementing the optional list_scope
        capability; it never falls back to unbounded retrieval.
        """
        if limit < 1 or limit > 200:
            raise ValueError("La limite de mémoires utilisateur doit être comprise entre 1 et 200.")
        if project_id is not None and not project_id.strip():
            raise ValueError("project_id doit être un identifiant non vide ou None.")
        scopes = [(self._scope(user_id, project_id), project_id)]
        if project_id is not None:
            scopes.append((self._scope(user_id), None))
        list_scope = getattr(self.store, "list_scope", None)
        if not callable(list_scope):
            raise NotImplementedError("Le stockage ne prend pas en charge la liste des mémoires par portée.")

        collected: dict[str, Memory] = {}
        for scope, expected_project_id in scopes:
            for candidate in list_scope(scope, limit=limit):
                memory = self.store.get(candidate.id)
                if memory is None:
                    continue
                metadata = memory.metadata
                if (
                    memory.scope != scope
                    or metadata.get("context_domain") != "user"
                    or metadata.get("user_id") != user_id
                    or metadata.get("project_id") != expected_project_id
                ):
                    continue
                if metadata.get("sensitive", False) and not allow_sensitive:
                    continue
                if not self._is_active(memory):
                    continue
                collected[memory.id] = memory

        ordered = sorted(
            collected.values(),
            key=lambda memory: (
                str(memory.metadata.get("created_at") or ""),
                memory.id,
            ),
            reverse=True,
        )
        items: list[UserContextItem] = []
        for memory in ordered[:limit]:
            try:
                category = UserContextCategory(memory.metadata.get("category"))
            except (TypeError, ValueError):
                continue
            items.append(UserContextItem(
                content=memory.content,
                category=category,
                user_id=user_id,
                project_id=memory.metadata.get("project_id"),
                source=str(memory.metadata.get("source", "explicit")),
                sensitive=bool(memory.metadata.get("sensitive", False)),
                memory_id=memory.id,
            ))
        return items

    def export_items(
        self,
        *,
        user_id: str,
        project_id: str | None = None,
        allow_sensitive: bool = False,
    ) -> list[Memory]:
        """Return all matching user-context memories for an explicit export.

        With no project_id, export every project and the global profile. With
        a project_id, export that project plus global profile entries. Inactive
        and expired entries are included so an export is not silently partial.
        Sensitive entries are excluded unless explicitly authorized.
        """
        self._scope(user_id, project_id)
        user_id = user_id.strip()
        if project_id is not None:
            project_id = project_id.strip()
            if not project_id:
                raise ValueError("project_id doit être un identifiant non vide ou None.")
        list_by_metadata = getattr(self.store, "list_by_metadata", None)
        if not callable(list_by_metadata):
            raise NotImplementedError("Le stockage ne prend pas en charge l'export complet des mémoires.")
        candidates = list_by_metadata("user_id", user_id)
        collected: list[Memory] = []
        for memory in candidates:
            metadata = memory.metadata
            stored_project_id = metadata.get("project_id")
            if (
                metadata.get("context_domain") != "user"
                or metadata.get("user_id") != user_id
                or (stored_project_id is not None and not isinstance(stored_project_id, str))
                or memory.scope != self._scope(user_id, stored_project_id)
            ):
                continue
            if project_id is not None and stored_project_id not in {None, project_id}:
                continue
            if metadata.get("sensitive", False) and not allow_sensitive:
                continue
            collected.append(memory)
        collected.sort(key=lambda memory: (str(memory.metadata.get("created_at", "")), memory.id))
        return collected

    def forget_all(self, *, user_id: str, project_id: str | None = None) -> int:
        """Delete user context for one project or the user's entire profile.

        A project_id deletes only entries belonging to that project. Omitting
        project_id deletes all user-context entries across all projects,
        including global profile memories and inactive/expired entries.
        """
        self._scope(user_id, project_id)
        user_id = user_id.strip()
        if project_id is not None:
            project_id = project_id.strip()
            if not project_id:
                raise ValueError("project_id doit être un identifiant non vide ou None.")
        delete_user_context = getattr(self.store, "delete_user_context", None)
        if callable(delete_user_context):
            return int(delete_user_context(user_id, project_id=project_id))
        list_by_metadata = getattr(self.store, "list_by_metadata", None)
        if not callable(list_by_metadata):
            raise NotImplementedError("Le stockage ne prend pas en charge la suppression complète des mémoires.")
        candidates = list_by_metadata("user_id", user_id)
        memory_ids = [
            memory.id
            for memory in candidates
            if (
                memory.metadata.get("context_domain") == "user"
                and memory.metadata.get("user_id") == user_id
                and (memory.metadata.get("project_id") is None or isinstance(memory.metadata.get("project_id"), str))
                and memory.scope == self._scope(user_id, memory.metadata.get("project_id"))
                and (project_id is None or memory.metadata.get("project_id") == project_id)
            )
        ]
        delete_many = getattr(self.store, "delete_many", None)
        if callable(delete_many):
            return int(delete_many(memory_ids))
        deleted = 0
        for memory_id in memory_ids:
            deleted += int(self.store.delete(memory_id))
        return deleted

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
