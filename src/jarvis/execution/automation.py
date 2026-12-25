"""Real, controlled automation scheduler for JARVIS Enterprise.

The scheduler is provider-independent: it schedules already-defined workflows
and delegates execution to WorkflowExecutor, so capability permissions and risk
controls remain authoritative.
"""
from __future__ import annotations
import json, sqlite3, threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from pathlib import Path
from jarvis.observability import AuditEvent, AuditEventType, AuditRecorder
from .workflow import ExecutionResult, WorkflowDefinition, ExecutionStep, WorkflowExecutor

class TriggerType(str, Enum):
    ONCE = "once"
    INTERVAL = "interval"

class JobStatus(str, Enum):
    ACTIVE = "active"
    PAUSED = "paused"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"

@dataclass(frozen=True, slots=True)
class AutomationJob:
    id: str
    workflow: WorkflowDefinition
    subject_id: str
    agent_id: str
    trigger: TriggerType
    next_run_at: datetime
    interval_seconds: int | None = None
    max_attempts: int = 1
    retry_delay_seconds: int = 0
    metadata: dict[str, object] = field(default_factory=dict)
    def __post_init__(self):
        if not self.id.strip(): raise ValueError("job id must be non-empty")
        if self.next_run_at.tzinfo is None: raise ValueError("next_run_at must be timezone-aware")
        if self.trigger is TriggerType.INTERVAL and (self.interval_seconds is None or self.interval_seconds < 1):
            raise ValueError("interval jobs require interval_seconds >= 1")
        if self.max_attempts < 1: raise ValueError("max_attempts must be at least 1")
        if self.retry_delay_seconds < 0: raise ValueError("retry_delay_seconds must be non-negative")

@dataclass(frozen=True, slots=True)
class AutomationResult:
    job_id: str
    status: JobStatus
    execution: ExecutionResult | None
    attempts: int
    next_run_at: datetime | None

class AutomationStore:
    """SQLite state store so schedules survive process restarts."""
    def __init__(self, path: str | Path = ":memory:"):
        self._lock = threading.Lock()
        self._connection = sqlite3.connect(str(path), check_same_thread=False)
        self._connection.execute("""CREATE TABLE IF NOT EXISTS automation_jobs (
            id TEXT PRIMARY KEY, workflow_json TEXT NOT NULL, subject_id TEXT NOT NULL,
            agent_id TEXT NOT NULL, trigger TEXT NOT NULL, next_run_at TEXT,
            interval_seconds INTEGER, max_attempts INTEGER NOT NULL, retry_delay_seconds INTEGER NOT NULL,
            status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, metadata_json TEXT NOT NULL)""")
        self._connection.commit()
    def put(self, job: AutomationJob, status=JobStatus.ACTIVE):
        data={"id":job.workflow.id,"steps":[{"id":s.id,"capability_id":s.capability_id,"payload":s.payload,"human_approved":s.human_approved} for s in job.workflow.steps]}
        with self._lock:
            self._connection.execute("""INSERT OR REPLACE INTO automation_jobs
            (id,workflow_json,subject_id,agent_id,trigger,next_run_at,interval_seconds,max_attempts,retry_delay_seconds,status,attempts,metadata_json)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",(job.id,json.dumps(data,ensure_ascii=False,default=str),job.subject_id,job.agent_id,job.trigger.value,job.next_run_at.astimezone(timezone.utc).isoformat(),job.interval_seconds,job.max_attempts,job.retry_delay_seconds,status.value,0,json.dumps(job.metadata,ensure_ascii=False,default=str)))
            self._connection.commit()
    def get_due(self, now):
        text=now.astimezone(timezone.utc).isoformat()
        with self._lock:
            rows=self._connection.execute("""SELECT id,workflow_json,subject_id,agent_id,trigger,next_run_at,interval_seconds,max_attempts,retry_delay_seconds,status,attempts,metadata_json
            FROM automation_jobs WHERE next_run_at <= ? AND status IN (?,?,?) ORDER BY next_run_at,id""",(text,JobStatus.ACTIVE.value,JobStatus.FAILED.value,JobStatus.SUCCEEDED.value)).fetchall()
        return [(self._row_to_job(r),JobStatus(r[9]),int(r[10])) for r in rows]
    def list(self):
        """Return every job with its status and failed attempts, next run first."""
        with self._lock:
            rows=self._connection.execute("""SELECT id,workflow_json,subject_id,agent_id,trigger,next_run_at,interval_seconds,max_attempts,retry_delay_seconds,status,attempts,metadata_json
            FROM automation_jobs ORDER BY next_run_at IS NULL,next_run_at,id""").fetchall()
        return [(self._row_to_job(r),JobStatus(r[9]),int(r[10])) for r in rows]
    def reschedule(self, job_id, next_run_at, *, interrupted=False):
        """Wait for a next run with a clean failure count; a running job needs ``interrupted``."""
        condition="status=?" if interrupted else "status<>?"
        with self._lock:
            self._connection.execute(f"UPDATE automation_jobs SET status=?,next_run_at=?,attempts=0 WHERE id=? AND {condition}",(JobStatus.ACTIVE.value,next_run_at.astimezone(timezone.utc).isoformat(),job_id,JobStatus.RUNNING.value))
            self._connection.commit()
    def set_metadata(self, job_id, metadata):
        with self._lock:
            self._connection.execute("UPDATE automation_jobs SET metadata_json=? WHERE id=?",(json.dumps(metadata,ensure_ascii=False,default=str),job_id)); self._connection.commit()
    def delete(self, job_id):
        with self._lock:
            changed=self._connection.execute("DELETE FROM automation_jobs WHERE id=?",(job_id,)).rowcount; self._connection.commit()
        return bool(changed)
    def claim(self, job_id, now):
        with self._lock:
            row=self._connection.execute("SELECT status,attempts FROM automation_jobs WHERE id=?",(job_id,)).fetchone()
            if row is None or row[0] not in {JobStatus.ACTIVE.value,JobStatus.FAILED.value,JobStatus.SUCCEEDED.value}: return None
            attempts=int(row[1])+1
            changed=self._connection.execute("UPDATE automation_jobs SET status=?,attempts=? WHERE id=? AND next_run_at<=? AND status IN (?,?,?)",(JobStatus.RUNNING.value,attempts,job_id,now.astimezone(timezone.utc).isoformat(),JobStatus.ACTIVE.value,JobStatus.FAILED.value,JobStatus.SUCCEEDED.value)).rowcount
            self._connection.commit()
            return attempts if changed else None
    def finish(self, result: AutomationResult):
        with self._lock:
            self._connection.execute("UPDATE automation_jobs SET status=?,next_run_at=?,attempts=? WHERE id=? AND status='running'",(result.status.value,result.next_run_at.astimezone(timezone.utc).isoformat() if result.next_run_at else None,0 if result.execution is not None and result.execution.success else result.attempts,result.job_id))
            self._connection.commit()
    def pause(self, job_id):
        with self._lock:
            self._connection.execute("UPDATE automation_jobs SET status=? WHERE id=?",(JobStatus.PAUSED.value,job_id)); self._connection.commit()
    def close(self):
        with self._lock: self._connection.close()
    @staticmethod
    def _row_to_job(row):
        data=json.loads(row[1])
        steps=tuple(ExecutionStep(id=s["id"],capability_id=s["capability_id"],payload=s.get("payload"),human_approved=bool(s.get("human_approved",False))) for s in data["steps"])
        return AutomationJob(row[0],WorkflowDefinition(data["id"],steps),row[2],row[3],TriggerType(row[4]),datetime.fromisoformat(row[5]) if row[5] else datetime.max.replace(tzinfo=timezone.utc),row[6],int(row[7]),int(row[8]),json.loads(row[11]))

class AutomationScheduler:
    """Schedule and execute controlled workflows."""
    def __init__(self, executor, store=None, audit=None):
        self.executor=executor; self.store=store or AutomationStore(); self.audit=audit or AuditRecorder(); self._stop=threading.Event()
    def schedule(self, job):
        if job.trigger is TriggerType.ONCE and job.next_run_at <= datetime.now(timezone.utc): raise ValueError("one-shot job must be scheduled in the future")
        self.store.put(job); self._audit(AuditEventType.CONFIGURED,"automation.schedule",job,outcome="accepted")
    def pause(self, job_id):
        self.store.pause(job_id); self._audit(AuditEventType.CONFIGURED,"automation.pause",job_id=job_id,outcome="paused")
    def run_pending(self, *, now=None):
        current=(now or datetime.now(timezone.utc)).astimezone(timezone.utc); results=[]
        for job,_,_ in self.store.get_due(current):
            attempt=self.store.claim(job.id,current)
            if attempt is None: continue
            self._audit(AuditEventType.STARTED,"automation.execute",job,outcome="running",metadata={"attempt":attempt})
            execution=self.executor.execute(job.workflow,subject_id=job.subject_id,agent_id=job.agent_id)
            if execution.success:
                next_run=self.next_run(job,current) if job.trigger is TriggerType.INTERVAL else None
                status=JobStatus.ACTIVE if job.trigger is TriggerType.INTERVAL else JobStatus.SUCCEEDED
            elif attempt < job.max_attempts:
                next_run=self.retry_at(job,current); status=JobStatus.FAILED
            else:
                next_run=None; status=JobStatus.FAILED
            result=AutomationResult(job.id,status,execution,attempt,next_run); self.store.finish(result)
            self._audit(AuditEventType.COMPLETED if execution.success else AuditEventType.FAILED,"automation.execute",job,outcome=status.value,reason=execution.error,metadata={"attempt":attempt}); results.append(result)
        return results
    def next_run(self, job, current):
        return current+timedelta(seconds=job.interval_seconds or 1)
    def retry_at(self, job, current):
        return current+timedelta(seconds=job.retry_delay_seconds)
    def run_forever(self, *, poll_interval=1.0, stop_event=None):
        if poll_interval <= 0: raise ValueError("poll_interval must be positive")
        event=stop_event or self._stop
        while not event.is_set():
            self.run_pending(); event.wait(poll_interval)
    def stop(self): self._stop.set()
    def _audit(self,event_type,action,job=None,*,outcome=None,reason=None,metadata=None,job_id=None):
        actual=job.id if isinstance(job,AutomationJob) else job_id or job
        self.audit.record(AuditEvent.new(event_type,action,"automation",actor_id=job.subject_id if isinstance(job,AutomationJob) else None,agent_id=job.agent_id if isinstance(job,AutomationJob) else None,task_id=job.workflow.id if isinstance(job,AutomationJob) else None,correlation_id=actual,outcome=outcome,reason=reason,metadata=metadata))
__all__=["AutomationJob","AutomationResult","AutomationScheduler","AutomationStore","JobStatus","TriggerType"]
