"""Durable SQLite storage for permissions and human approval requests."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4


SUBJECT_TYPES = frozenset({"principal", "agent", "team", "tool", "service", "user"})
APPROVAL_STATES = frozenset({"pending", "approved", "denied", "expired"})


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _validate_text(value: str, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value.strip()


def _normalize_expiry(value: str | None) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError("expires_at must be an ISO-8601 string or None")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("expires_at must be a valid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError("expires_at must include a timezone")
    return parsed.astimezone(timezone.utc).isoformat(timespec="microseconds")


class SecurityStore:
    """SQLite-backed, exact-match permission and approval repository.

    Every mutation is transactional. Each operation opens its own connection,
    allowing independent request-scoped orchestrators to share this store safely.
    """

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._initialize()

    def _restrict_file_permissions(self) -> None:
        """Restrict the database and SQLite sidecars to the current POSIX user."""
        if os.name != "posix":
            return
        for candidate in (
            self.path,
            Path(f"{self.path}-wal"),
            Path(f"{self.path}-shm"),
        ):
            try:
                os.chmod(candidate, 0o600)
            except FileNotFoundError:
                continue

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 30000")
        self._restrict_file_permissions()
        return connection

    @contextmanager
    def _connection(self):
        connection = self._connect()
        try:
            yield connection
        finally:
            try:
                self._restrict_file_permissions()
            finally:
                connection.close()

    def _initialize(self) -> None:
        with self._lock, self._connection() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS security_grants (
                    grant_id TEXT PRIMARY KEY,
                    subject_type TEXT NOT NULL,
                    subject_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    resource TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    created_by TEXT NOT NULL,
                    expires_at TEXT,
                    revoked_at TEXT,
                    remaining_uses INTEGER,
                    approval_request_id TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_security_grants_lookup
                    ON security_grants(subject_type, subject_id, action, resource, scope, revoked_at);
                CREATE TABLE IF NOT EXISTS approval_requests (
                    request_id TEXT PRIMARY KEY,
                    subject_type TEXT NOT NULL,
                    subject_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    resource TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    requested_by TEXT NOT NULL,
                    reason TEXT,
                    kind TEXT NOT NULL DEFAULT 'permission',
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    decided_at TEXT,
                    decided_by TEXT,
                    decision_reason TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_approval_requests_status
                    ON approval_requests(status, created_at);
                CREATE TABLE IF NOT EXISTS approved_action_approvals (
                    approval_id TEXT PRIMARY KEY,
                    request_id TEXT NOT NULL UNIQUE,
                    subject_type TEXT NOT NULL,
                    subject_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    resource TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    remaining_uses INTEGER NOT NULL DEFAULT 1
                );
                CREATE INDEX IF NOT EXISTS idx_action_approvals_lookup
                    ON approved_action_approvals(subject_type, subject_id, action, resource, scope, expires_at);
                """
            )
            columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(approval_requests)").fetchall()
            }
            if "kind" not in columns:
                connection.execute(
                    "ALTER TABLE approval_requests ADD COLUMN kind TEXT NOT NULL DEFAULT 'permission'"
                )
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version > 2:
                raise RuntimeError(f"Unsupported security database schema version: {version}")
            connection.execute("PRAGMA user_version = 2")
        self._restrict_file_permissions()

    @staticmethod
    def _validate_subject(subject_type: str, subject_id: str) -> tuple[str, str]:
        subject_type = _validate_text(subject_type, "subject_type")
        if subject_type not in SUBJECT_TYPES:
            raise ValueError(f"subject_type must be one of: {', '.join(sorted(SUBJECT_TYPES))}")
        return subject_type, _validate_text(subject_id, "subject_id")

    @staticmethod
    def _grant(row: sqlite3.Row) -> dict[str, Any]:
        return dict(row)

    @staticmethod
    def _approval(row: sqlite3.Row) -> dict[str, Any]:
        return dict(row)

    def grant(
        self, *, subject_type: str = "principal", subject_id: str, action: str,
        resource: str, scope: str = "global", created_by: str = "owner",
        expires_at: str | None = None, remaining_uses: int | None = None,
        approval_request_id: str | None = None,
    ) -> dict[str, Any]:
        subject_type, subject_id = self._validate_subject(subject_type, subject_id)
        action = _validate_text(action, "action")
        resource = _validate_text(resource, "resource")
        scope = _validate_text(scope, "scope")
        created_by = _validate_text(created_by, "created_by")
        expires_at = _normalize_expiry(expires_at)
        if remaining_uses is not None and (
            isinstance(remaining_uses, bool) or not isinstance(remaining_uses, int) or remaining_uses < 1
        ):
            raise ValueError("remaining_uses must be a positive integer or None")
        grant_id = uuid4().hex
        with self._lock, self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """INSERT INTO security_grants
                (grant_id, subject_type, subject_id, action, resource, scope,
                 created_at, created_by, expires_at, remaining_uses, approval_request_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (grant_id, subject_type, subject_id, action, resource, scope,
                 _now(), created_by, expires_at, remaining_uses, approval_request_id),
            )
            row = connection.execute(
                "SELECT * FROM security_grants WHERE grant_id = ?", (grant_id,)
            ).fetchone()
            connection.commit()
            return self._grant(row)

    def list_grants(
        self, *, include_revoked: bool = False, subject_id: str | None = None
    ) -> tuple[dict[str, Any], ...]:
        query = "SELECT * FROM security_grants"
        clauses: list[str] = []
        values: list[Any] = []
        if not include_revoked:
            clauses.append("revoked_at IS NULL")
            clauses.append("(expires_at IS NULL OR expires_at > ?)")
            clauses.append("(remaining_uses IS NULL OR remaining_uses > 0)")
            values.append(_now())
        if subject_id is not None:
            clauses.append("subject_id = ?")
            values.append(_validate_text(subject_id, "subject_id"))
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY created_at, grant_id"
        with self._connection() as connection:
            return tuple(self._grant(row) for row in connection.execute(query, values).fetchall())

    def is_allowed(
        self, *, subject_type: str = "principal", subject_id: str, action: str,
        resource: str, scope: str = "global",
    ) -> bool:
        subject_type, subject_id = self._validate_subject(subject_type, subject_id)
        now = _now()
        with self._connection() as connection:
            row = connection.execute(
                """SELECT 1 FROM security_grants
                WHERE subject_type = ? AND subject_id = ? AND action = ?
                  AND resource = ? AND scope = ? AND revoked_at IS NULL
                  AND (expires_at IS NULL OR expires_at > ?)
                  AND (remaining_uses IS NULL OR remaining_uses > 0)
                LIMIT 1""",
                (subject_type, subject_id, _validate_text(action, "action"),
                 _validate_text(resource, "resource"), _validate_text(scope, "scope"), now),
            ).fetchone()
            return row is not None

    def consume_authorization(
        self, *, subject_type: str = "principal", subject_id: str, action: str,
        resource: str, scope: str = "global",
    ) -> dict[str, Any] | None:
        subject_type, subject_id = self._validate_subject(subject_type, subject_id)
        now = _now()
        with self._lock, self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """SELECT * FROM security_grants
                WHERE subject_type = ? AND subject_id = ? AND action = ?
                  AND resource = ? AND scope = ? AND revoked_at IS NULL
                  AND (expires_at IS NULL OR expires_at > ?)
                  AND (remaining_uses IS NULL OR remaining_uses > 0)
                ORDER BY created_at DESC LIMIT 1""",
                (subject_type, subject_id, _validate_text(action, "action"),
                 _validate_text(resource, "resource"), _validate_text(scope, "scope"), now),
            ).fetchone()
            if row is None:
                connection.commit()
                return None
            if row["remaining_uses"] is not None:
                connection.execute(
                    "UPDATE security_grants SET remaining_uses = remaining_uses - 1 WHERE grant_id = ? AND remaining_uses > 0",
                    (row["grant_id"],),
                )
                row = connection.execute(
                    "SELECT * FROM security_grants WHERE grant_id = ?", (row["grant_id"],)
                ).fetchone()
            connection.commit()
            return self._grant(row)

    def revoke(
        self, *, subject_type: str = "principal", subject_id: str, action: str,
        resource: str, scope: str = "global",
    ) -> int:
        subject_type, subject_id = self._validate_subject(subject_type, subject_id)
        with self._lock, self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.execute(
                """UPDATE security_grants SET revoked_at = ?
                WHERE subject_type = ? AND subject_id = ? AND action = ?
                  AND resource = ? AND scope = ? AND revoked_at IS NULL""",
                (_now(), subject_type, subject_id, _validate_text(action, "action"),
                 _validate_text(resource, "resource"), _validate_text(scope, "scope")),
            )
            connection.commit()
            return cursor.rowcount

    def request_approval(
        self, *, subject_type: str = "principal", subject_id: str, action: str,
        resource: str, scope: str = "global", requested_by: str,
        reason: str | None = None, expires_in_seconds: int = 86400,
        kind: str = "permission",
    ) -> dict[str, Any]:
        subject_type, subject_id = self._validate_subject(subject_type, subject_id)
        action = _validate_text(action, "action")
        resource = _validate_text(resource, "resource")
        scope = _validate_text(scope, "scope")
        requested_by = _validate_text(requested_by, "requested_by")
        if kind not in {"permission", "action"}:
            raise ValueError("kind must be permission or action")
        if not isinstance(expires_in_seconds, int) or not 1 <= expires_in_seconds <= 604800:
            raise ValueError("expires_in_seconds must be between 1 and 604800")
        now = datetime.now(timezone.utc)
        expires = (now + timedelta(seconds=expires_in_seconds)).isoformat(timespec="microseconds")
        with self._lock, self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """UPDATE approval_requests SET status = 'expired', decided_at = ?
                WHERE status = 'pending' AND expires_at <= ?""",
                (_now(), _now()),
            )
            existing = connection.execute(
                """SELECT * FROM approval_requests
                WHERE status = 'pending' AND subject_type = ? AND subject_id = ?
                  AND action = ? AND resource = ? AND scope = ? AND kind = ?
                ORDER BY created_at DESC LIMIT 1""",
                (subject_type, subject_id, action, resource, scope, kind),
            ).fetchone()
            if existing is not None:
                connection.commit()
                return self._approval(existing)
            request_id = uuid4().hex
            connection.execute(
                """INSERT INTO approval_requests
                (request_id, subject_type, subject_id, action, resource, scope,
                 requested_by, reason, kind, status, created_at, expires_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)""",
                (request_id, subject_type, subject_id, action, resource, scope,
                 requested_by, reason, kind, _now(), expires),
            )
            row = connection.execute(
                "SELECT * FROM approval_requests WHERE request_id = ?", (request_id,)
            ).fetchone()
            connection.commit()
            return self._approval(row)

    def list_approval_requests(
        self, *, status: str | None = None
    ) -> tuple[dict[str, Any], ...]:
        with self._lock, self._connection() as connection:
            connection.execute(
                """UPDATE approval_requests SET status = 'expired', decided_at = ?
                WHERE status = 'pending' AND expires_at <= ?""",
                (_now(), _now()),
            )
            if status is not None:
                if status not in APPROVAL_STATES:
                    raise ValueError(f"status must be one of: {', '.join(sorted(APPROVAL_STATES))}")
                rows = connection.execute(
                    "SELECT * FROM approval_requests WHERE status = ? ORDER BY created_at",
                    (status,),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM approval_requests ORDER BY created_at"
                ).fetchall()
            return tuple(self._approval(row) for row in rows)

    def decide_approval(
        self, request_id: str, *, approve: bool, decided_by: str,
        decision_reason: str | None = None, grant_mode: str = "once",
        duration_seconds: int = 3600,
    ) -> dict[str, Any]:
        request_id = _validate_text(request_id, "request_id")
        decided_by = _validate_text(decided_by, "decided_by")
        if grant_mode not in {"once", "temporary", "permanent"}:
            raise ValueError("grant_mode must be once, temporary or permanent")
        if grant_mode == "temporary" and (
            not isinstance(duration_seconds, int) or not 1 <= duration_seconds <= 31536000
        ):
            raise ValueError("temporary duration_seconds must be between 1 and 31536000")
        now_dt = datetime.now(timezone.utc)
        with self._lock, self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM approval_requests WHERE request_id = ?", (request_id,)
            ).fetchone()
            if row is None:
                connection.rollback()
                raise KeyError(request_id)
            if row["status"] != "pending" or row["expires_at"] <= _now():
                if row["status"] == "pending":
                    connection.execute(
                        "UPDATE approval_requests SET status = 'expired', decided_at = ? WHERE request_id = ?",
                        (_now(), request_id),
                    )
                    connection.commit()
                else:
                    connection.rollback()
                raise ValueError("approval request is no longer pending")
            status = "approved" if approve else "denied"
            connection.execute(
                """UPDATE approval_requests SET status = ?, decided_at = ?,
                   decided_by = ?, decision_reason = ? WHERE request_id = ? AND status = 'pending'""",
                (status, _now(), decided_by, decision_reason, request_id),
            )
            if approve:
                if row["kind"] == "action":
                    if grant_mode != "once":
                        connection.rollback()
                        raise ValueError("action approvals can only be approved once")
                    connection.execute(
                        """INSERT INTO approved_action_approvals
                        (approval_id, request_id, subject_type, subject_id, action,
                         resource, scope, created_at, expires_at, remaining_uses)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1)""",
                        (uuid4().hex, request_id, row["subject_type"], row["subject_id"],
                         row["action"], row["resource"], row["scope"], _now(),
                         (now_dt + timedelta(minutes=15)).isoformat(timespec="microseconds")),
                    )
                else:
                    expires_at = None
                    remaining_uses = None
                    if grant_mode == "once":
                        expires_at = (now_dt + timedelta(minutes=15)).isoformat(timespec="microseconds")
                        remaining_uses = 1
                    elif grant_mode == "temporary":
                        expires_at = (now_dt + timedelta(seconds=duration_seconds)).isoformat(timespec="microseconds")
                    connection.execute(
                        """INSERT INTO security_grants
                        (grant_id, subject_type, subject_id, action, resource, scope,
                         created_at, created_by, expires_at, remaining_uses, approval_request_id)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (uuid4().hex, row["subject_type"], row["subject_id"], row["action"],
                         row["resource"], row["scope"], _now(), decided_by,
                         expires_at, remaining_uses, request_id),
                    )
            updated = connection.execute(
                "SELECT * FROM approval_requests WHERE request_id = ?", (request_id,)
            ).fetchone()
            connection.commit()
            return self._approval(updated)

    def consume_action_approval(
        self, *, subject_type: str = "principal", subject_id: str, action: str,
        resource: str, scope: str = "global",
    ) -> bool:
        """Atomically consume one explicit approval for this exact supervised action."""
        subject_type, subject_id = self._validate_subject(subject_type, subject_id)
        with self._lock, self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            now = _now()
            row = connection.execute(
                """SELECT approval_id FROM approved_action_approvals
                WHERE subject_type = ? AND subject_id = ? AND action = ?
                  AND resource = ? AND scope = ? AND expires_at > ?
                  AND remaining_uses > 0
                ORDER BY created_at DESC LIMIT 1""",
                (subject_type, subject_id, _validate_text(action, "action"),
                 _validate_text(resource, "resource"), _validate_text(scope, "scope"), now),
            ).fetchone()
            if row is None:
                connection.commit()
                return False
            connection.execute(
                "UPDATE approved_action_approvals SET remaining_uses = 0 WHERE approval_id = ?",
                (row["approval_id"],),
            )
            connection.commit()
            return True


__all__ = ["APPROVAL_STATES", "SUBJECT_TYPES", "SecurityStore"]
