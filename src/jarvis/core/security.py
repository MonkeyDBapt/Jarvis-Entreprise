"""Persistent security and approval boundary for JARVIS Enterprise."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import threading
from typing import Any

from .security_store import SecurityStore


@dataclass(frozen=True)
class SecurityRule:
    """Exact authorization grant; scope and subject type are never wildcarded."""

    subject_id: str
    action: str
    resource: str
    subject_type: str = "principal"
    scope: str = "global"


class ApprovalRequiredError(PermissionError):
    """Execution was denied and a durable human approval request was created."""

    def __init__(self, request_id: str) -> None:
        self.request_id = request_id
        super().__init__(
            f"Approbation humaine requise. Demande : {request_id}. "
            "Aucune exécution n'a été effectuée."
        )


class SecurityController:
    """Single authorization authority with optional durable SQLite persistence.

    In-memory mode is retained for isolated tests and explicitly ephemeral use.
    Operational runtimes should inject a shared SecurityStore and owner token.
    """

    def __init__(
        self,
        rules: set[SecurityRule] | None = None,
        *,
        store: SecurityStore | None = None,
        audit_recorder: Any = None,
        approval_token: str | None = None,
    ) -> None:
        self._rules = set(rules or ())
        self._lock = threading.RLock()
        self._store = store
        self.audit_recorder = audit_recorder
        self._approval_token_hash = (
            hashlib.sha256(approval_token.encode("utf-8")).digest()
            if isinstance(approval_token, str) and approval_token
            else None
        )

    @property
    def persistent(self) -> bool:
        return self._store is not None

    @property
    def rules(self) -> set[SecurityRule]:
        """Return an immutable-by-convention snapshot of active exact grants."""
        if self._store is None:
            with self._lock:
                return set(self._rules)
        return {
            SecurityRule(
                item["subject_id"], item["action"], item["resource"],
                item["subject_type"], item["scope"],
            )
            for item in self._store.list_grants()
        }

    def _audit(self, event_type: str, action: str, *, subject_id: str,
               subject_type: str, resource: str, scope: str,
               outcome: str, actor_id: str | None = None,
               reason: str | None = None) -> None:
        if self.audit_recorder is None:
            return
        try:
            from jarvis.observability import AuditEvent, AuditEventType
            self.audit_recorder.record(
                AuditEvent.new(
                    AuditEventType(event_type),
                    action,
                    "security",
                    actor_id=actor_id or subject_id,
                    outcome=outcome,
                    reason=reason,
                    metadata={
                        "subject_type": subject_type,
                        "resource": resource,
                        "scope": scope,
                    },
                )
            )
        except Exception:
            # Security authorization/configuration audit is mandatory: if it cannot
            # be persisted, the caller must not continue as though it succeeded.
            raise

    def allow(
        self, subject_id: str, action: str, resource: str, *,
        subject_type: str = "principal", scope: str = "global",
        expires_at: str | None = None, expires_in_seconds: int | None = None,
        created_by: str = "local-owner", remaining_uses: int | None = None,
        owner_token: str | None = None,
    ) -> None:
        """Create one explicit permanent or time-bounded grant."""
        if expires_at is not None and expires_in_seconds is not None:
            raise ValueError("provide expires_at or expires_in_seconds, not both")
        if expires_in_seconds is not None:
            if not isinstance(expires_in_seconds, int) or not 1 <= expires_in_seconds <= 31536000:
                raise ValueError("expires_in_seconds must be between 1 and 31536000")
            expires_at = (
                datetime.now(timezone.utc) + timedelta(seconds=expires_in_seconds)
            ).isoformat(timespec="microseconds")
        rule = SecurityRule(subject_id, action, resource, subject_type, scope)
        if self._store is not None:
            self._verify_owner_token(owner_token)
        with self._lock:
            if self._store is None:
                self._rules.add(rule)
            else:
                self._store.grant(
                    subject_type=subject_type, subject_id=subject_id, action=action,
                    resource=resource, scope=scope, created_by=created_by,
                    expires_at=expires_at, remaining_uses=remaining_uses,
                )
        self._audit(
            "configured", "permission.grant", subject_id=subject_id,
            subject_type=subject_type, resource=resource, scope=scope,
            outcome="allowed", actor_id=created_by,
        )

    def revoke(
        self, subject_id: str, action: str, resource: str, *,
        subject_type: str = "principal", scope: str = "global",
        owner_token: str | None = None,
    ) -> None:
        """Revoke every matching active grant; subsequent checks fail immediately."""
        if self._store is not None:
            self._verify_owner_token(owner_token)
        rule = SecurityRule(subject_id, action, resource, subject_type, scope)
        with self._lock:
            if self._store is None:
                self._rules.discard(rule)
            else:
                self._store.revoke(
                    subject_type=subject_type, subject_id=subject_id, action=action,
                    resource=resource, scope=scope,
                )
        self._audit(
            "configured", "permission.revoke", subject_id=subject_id,
            subject_type=subject_type, resource=resource, scope=scope,
            outcome="revoked", actor_id="local-owner",
        )

    def is_allowed(
        self, subject_id: str, action: str, resource: str, *,
        subject_type: str = "principal", scope: str = "global",
    ) -> bool:
        """Check exact permission without consuming one-time approval grants."""
        if self._store is not None:
            return self._store.is_allowed(
                subject_type=subject_type, subject_id=subject_id, action=action,
                resource=resource, scope=scope,
            )
        rule = SecurityRule(subject_id, action, resource, subject_type, scope)
        with self._lock:
            return rule in self._rules

    def authorize(
        self, subject_id: str, action: str, resource: str, *,
        subject_type: str = "principal", scope: str = "global",
        consume: bool = True,
    ) -> None:
        """Authorize now; optionally consume a one-time grant at the final boundary."""
        if self._store is None or not consume:
            allowed = self.is_allowed(
                subject_id, action, resource, subject_type=subject_type, scope=scope
            )
        else:
            allowed = self._store.consume_authorization(
                subject_type=subject_type, subject_id=subject_id, action=action,
                resource=resource, scope=scope,
            ) is not None
        self._audit(
            "authorized" if allowed else "denied", "permission.check",
            subject_id=subject_id, subject_type=subject_type, resource=resource,
            scope=scope, outcome="allowed" if allowed else "denied",
            reason=None if allowed else "no_matching_active_grant",
        )
        if not allowed:
            raise PermissionError(
                f"Accès refusé : '{subject_id}' n'est pas autorisé à '{action}' "
                f"sur '{resource}' dans le périmètre '{scope}'."
            )

    def request_approval(
        self, subject_id: str, action: str, resource: str, *,
        subject_type: str = "principal", scope: str = "global",
        requested_by: str | None = None, reason: str | None = None,
        expires_in_seconds: int = 86400, kind: str = "permission",
    ) -> dict[str, Any]:
        """Create or reuse a pending request; requesting never grants access."""
        if self._store is None:
            raise RuntimeError("Human approval requires a persistent SecurityStore.")
        request = self._store.request_approval(
            subject_type=subject_type, subject_id=subject_id, action=action,
            resource=resource, scope=scope, requested_by=requested_by or subject_id,
            reason=reason, expires_in_seconds=expires_in_seconds, kind=kind,
        )
        self._audit(
            "requested", "permission.approval_request", subject_id=subject_id,
            subject_type=subject_type, resource=resource, scope=scope,
            outcome="pending", actor_id=requested_by or subject_id,
        )
        return request


    def consume_action_approval(
        self, subject_id: str, action: str, resource: str, *,
        subject_type: str = "principal", scope: str = "global",
    ) -> bool:
        """Consume a one-time owner approval for an already-authorized supervised action."""
        if self._store is None:
            return False
        return self._store.consume_action_approval(
            subject_type=subject_type, subject_id=subject_id, action=action,
            resource=resource, scope=scope,
        )

    def list_approval_requests(self, *, status: str | None = None):
        if self._store is None:
            raise RuntimeError("Approval requests require a persistent SecurityStore.")
        return self._store.list_approval_requests(status=status)

    def list_grants(self, *, include_revoked: bool = False, subject_id: str | None = None):
        if self._store is None:
            return tuple(
                {"subject_type": rule.subject_type, "subject_id": rule.subject_id,
                 "action": rule.action, "resource": rule.resource, "scope": rule.scope}
                for rule in sorted(self.rules, key=lambda item: (
                    item.subject_type, item.subject_id, item.action, item.resource, item.scope
                ))
            )
        return self._store.list_grants(
            include_revoked=include_revoked, subject_id=subject_id
        )

    def _verify_owner_token(self, token: str) -> None:
        if self._approval_token_hash is None or not isinstance(token, str):
            raise PermissionError("Validation refusée : autorité propriétaire non configurée.")
        supplied = hashlib.sha256(token.encode("utf-8")).digest()
        if not hmac.compare_digest(supplied, self._approval_token_hash):
            raise PermissionError("Validation refusée : preuve de l'autorité propriétaire invalide.")

    def decide_approval(
        self, request_id: str, *, approval_token: str, approve: bool,
        grant_mode: str = "once", duration_seconds: int = 3600,
        decision_reason: str | None = None,
    ) -> dict[str, Any]:
        """Apply an explicit owner decision; agents cannot approve their own requests."""
        self._verify_owner_token(approval_token)
        if self._store is None:
            raise RuntimeError("Human approval requires a persistent SecurityStore.")
        result = self._store.decide_approval(
            request_id, approve=approve, decided_by="local-owner",
            decision_reason=decision_reason, grant_mode=grant_mode,
            duration_seconds=duration_seconds,
        )
        self._audit(
            "configured", "permission.approval_decision",
            subject_id=result["subject_id"], subject_type=result["subject_type"],
            resource=result["resource"], scope=result["scope"],
            outcome=result["status"], actor_id="local-owner",
        )
        return result


class SecurityControlledExecutor:
    """Apply durable authorization immediately before capability execution."""

    def __init__(self, executor, controller: SecurityController) -> None:
        self.executor = executor
        self.controller = controller

    def execute(
        self, subject_id: str, agent_id: str, capability_id: str, payload=None, *,
        subject_type: str = "principal", scope: str = "global",
        consume_authorization: bool = True,
    ):
        """Authorize the subject, queue human approval on denial, then delegate."""
        capability = self.executor.capability_registry.get(capability_id)
        resource = capability.permission_resource or f"capability:{capability_id}"
        try:
            if capability.requires_permission:
                self.controller.authorize(
                    subject_id, capability.permission_action, resource,
                    subject_type=subject_type, scope=scope,
                    consume=consume_authorization,
                )
        except PermissionError as exc:
            if self.controller.persistent:
                request = self.controller.request_approval(
                    subject_id, capability.permission_action, resource,
                    subject_type=subject_type, scope=scope,
                    requested_by=subject_id,
                    reason=f"Execution demandée par l'agent {agent_id}.",
                )
                raise ApprovalRequiredError(request["request_id"]) from exc
            raise
        return self.executor.execute(agent_id, capability_id, payload)

    def can_execute(
        self, subject_id: str, agent_id: str, capability_id: str, *,
        subject_type: str = "principal", scope: str = "global",
    ) -> bool:
        """Return whether security and capability assignment both permit execution."""
        capability = self.executor.capability_registry.get(capability_id)
        resource = capability.permission_resource or f"capability:{capability_id}"
        authorized = (
            not capability.requires_permission
            or self.controller.is_allowed(
                subject_id, capability.permission_action, resource,
                subject_type=subject_type, scope=scope,
            )
        )
        return authorized and self.executor.can_execute(agent_id, capability_id)


__all__ = [
    "ApprovalRequiredError",
    "SecurityController",
    "SecurityControlledExecutor",
    "SecurityRule",
]
