"""Requests the owner asks JARVIS to send by itself, once or regularly."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from jarvis.observability import AuditRecorder

from .automation import AutomationJob, AutomationScheduler, AutomationStore, JobStatus, TriggerType
from .workflow import ExecutionResult, ExecutionStep, WorkflowDefinition

REPEATS = {"hourly": timedelta(hours=1), "daily": timedelta(days=1), "weekly": timedelta(weeks=1)}
MAX_SCHEDULED_REQUESTS = 10
MAX_CONSECUTIVE_FAILURES = 3
MAX_MESSAGE_CHARACTERS = 4_000
POLL_SECONDS = 15.0
STOP_WAIT_SECONDS = 5.0

# Send one message: (task id, message, agent id) -> error, or None when it was answered.
SendRequest = Callable[[str, str, str | None], str | None]


class ScheduledRequests(AutomationScheduler):
    """Bounded scheduler running one request at a time through the usual pipeline."""

    def __init__(
        self, path: str | Path, send: SendRequest, cancel: Callable[[str], object],
        audit: AuditRecorder | None = None,
    ) -> None:
        super().__init__(self, AutomationStore(path), audit)
        self._send = send
        self._cancel = cancel
        self._thread: threading.Thread | None = None
        self._write_lock = threading.Lock()

    def start(self) -> None:
        self._recover_interrupted()
        self._thread = threading.Thread(target=self._loop, name="jarvis-scheduled-requests", daemon=True)
        self._thread.start()

    def close(self) -> None:
        self.stop()
        for job, status, _ in self.store.list():
            if status is JobStatus.RUNNING:
                self._cancel(job.id)
        if self._thread is not None:
            self._thread.join(STOP_WAIT_SECONDS)
            if self._thread.is_alive():
                return  # The process is ending: the next start sorts out the interrupted run.
        self.store.close()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.run_pending()
            except Exception:  # One bad cycle must not silently end every scheduled task.
                logging.getLogger(__name__).exception("Scheduled requests cycle failed")
            self._stop.wait(POLL_SECONDS)

    def _recover_interrupted(self) -> None:
        """A run cut by a shutdown is not replayed: its tools may already have acted."""
        now = datetime.now(timezone.utc)
        for job, status, _ in self.store.list():
            if status is not JobStatus.RUNNING:
                continue
            self.store.set_metadata(job.id, job.metadata | {"last_error": "Interrompue par l'arrêt de JARVIS."})
            if job.trigger is TriggerType.INTERVAL:
                self.store.reschedule(job.id, self.next_run(job, now), interrupted=True)
            else:
                self.store.pause(job.id)

    # -- Owner actions ---------------------------------------------------------------

    def create(self, message: str, first_run_at: datetime, repeat: str | None, agent_id: str | None) -> dict[str, object]:
        message = message.strip()
        if not message or len(message) > MAX_MESSAGE_CHARACTERS:
            raise ValueError(f"Le message doit contenir entre 1 et {MAX_MESSAGE_CHARACTERS} caractères.")
        if repeat is not None and repeat not in REPEATS:
            raise ValueError("Répétition inconnue.")
        if first_run_at.tzinfo is None:
            raise ValueError("La date doit préciser son fuseau horaire.")
        if first_run_at <= datetime.now(timezone.utc):
            raise ValueError("Choisissez une date à venir.")
        job_id = f"tache-{uuid4().hex[:12]}"
        job = AutomationJob(
            id=job_id,
            workflow=WorkflowDefinition(job_id, (ExecutionStep("request", "response", {"message": message}),)),
            subject_id="local-user",
            agent_id=agent_id or "",
            trigger=TriggerType.INTERVAL if repeat else TriggerType.ONCE,
            next_run_at=first_run_at,
            interval_seconds=int(REPEATS[repeat].total_seconds()) if repeat else None,
            max_attempts=MAX_CONSECUTIVE_FAILURES if repeat else 1,
            metadata={"repeat": repeat, "first_run_at": first_run_at.astimezone(timezone.utc).isoformat()},
        )
        with self._write_lock:
            if len(self.store.list()) >= MAX_SCHEDULED_REQUESTS:
                raise ValueError(f"Limite de {MAX_SCHEDULED_REQUESTS} tâches atteinte. Supprimez-en une d'abord.")
            self.schedule(job)
        return self.describe(job_id)

    def pause(self, job_id: str) -> None:
        """Suspend a task, and stop it when it is running."""
        self._find(job_id)
        super().pause(job_id)
        self._cancel(job_id)

    def resume(self, job_id: str) -> None:
        job, status, _ = self._find(job_id)
        if status is JobStatus.RUNNING:
            raise ValueError("Cette tâche est en cours.")
        now = datetime.now(timezone.utc)
        if job.trigger is TriggerType.INTERVAL:
            next_run = self.next_run(job, now)
        else:
            next_run = datetime.fromisoformat(str(job.metadata["first_run_at"]))
            if next_run <= now:
                raise ValueError("La date de cette tâche est passée. Créez-en une nouvelle.")
        self.store.reschedule(job_id, next_run)

    def remove(self, job_id: str) -> None:
        self._find(job_id)
        self.store.delete(job_id)
        self._cancel(job_id)

    def describe(self, job_id: str) -> dict[str, object]:
        return self._describe(*self._find(job_id))

    def describe_all(self) -> list[dict[str, object]]:
        return [self._describe(*item) for item in self.store.list()]

    def _find(self, job_id: str) -> tuple[AutomationJob, JobStatus, int]:
        for item in self.store.list():
            if item[0].id == job_id:
                return item
        raise KeyError(job_id)

    @staticmethod
    def _describe(job: AutomationJob, status: JobStatus, failures: int) -> dict[str, object]:
        # A recurring task that failed still waits for its next run until the limit.
        waiting = status is JobStatus.ACTIVE or (status is JobStatus.FAILED and failures < job.max_attempts)
        return {
            "id": job.id,
            "message": job.workflow.steps[0].payload["message"],
            "agent_id": job.agent_id or None,
            "repeat": job.metadata.get("repeat"),
            "status": "active" if waiting else status.value,
            "next_run_at": job.next_run_at.isoformat() if waiting else None,
            "last_run_at": job.metadata.get("last_run_at"),
            "last_error": job.metadata.get("last_error"),
            "session_id": job.id,
        }

    # -- Scheduler hooks -------------------------------------------------------------

    def next_run(self, job: AutomationJob, current: datetime) -> datetime:
        """Keep the chosen time of day, also across clock changes, and skip missed runs."""
        current = max(current, datetime.now(timezone.utc))
        first = datetime.fromisoformat(str(job.metadata["first_run_at"]))
        step = timedelta(seconds=job.interval_seconds or 0)
        if first > current:
            return first
        if step < timedelta(days=1):
            return first + step * ((current - first) // step + 1)
        local_first = first.astimezone().replace(tzinfo=None)
        count = max((current - first) // step - 1, 0)
        while (candidate := (local_first + step * count).astimezone(timezone.utc)) <= current:
            count += 1
        return candidate

    def retry_at(self, job: AutomationJob, current: datetime) -> datetime:
        return self.next_run(job, current)

    def execute(self, workflow: WorkflowDefinition, *, subject_id: str, agent_id: str) -> ExecutionResult:
        """Run the single step of a task; called by the scheduler."""
        started = datetime.now(timezone.utc).isoformat()
        try:
            error = self._send(workflow.id, workflow.steps[0].payload["message"], agent_id or None)
        except Exception as exc:
            error = str(exc) or type(exc).__name__
        try:
            job, _, _ = self._find(workflow.id)
        except KeyError:
            pass  # Deleted while it was running.
        else:
            self.store.set_metadata(
                workflow.id,
                job.metadata | {"last_run_at": started, "last_error": error[:500] if error else None},
            )
        return ExecutionResult(workflow.id, success=error is None, error=error)


__all__ = ["MAX_SCHEDULED_REQUESTS", "REPEATS", "ScheduledRequests"]
