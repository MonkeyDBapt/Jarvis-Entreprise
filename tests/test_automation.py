import unittest
from datetime import datetime,timedelta,timezone
from jarvis.execution import ExecutionPolicy,ExecutionStep,WorkflowDefinition,WorkflowExecutor
from jarvis.execution.automation import AutomationJob,AutomationScheduler,AutomationStore,JobStatus,TriggerType
from jarvis.observability import AuditRecorder
class C:
    def __init__(self,risk_level="low"): self.risk_level=risk_level
class R:
    def __init__(self): self.capabilities={"ping":C()}
    def get(self,k): return self.capabilities[k]
class O:
    def __init__(self): self.capability_registry=R(); self.calls=0
    def execute_capability(self,**kwargs): self.calls+=1; return {"ok":True,"payload":kwargs["payload"]}
class AutomationTests(unittest.TestCase):
    def make(self):
        o=O(); return o,AutomationScheduler(WorkflowExecutor(o,policy=ExecutionPolicy()),store=AutomationStore(),audit=AuditRecorder())
    def job(self,trigger=TriggerType.ONCE,**kw):
        return AutomationJob("job-1",WorkflowDefinition("workflow-1",(ExecutionStep("step-1","ping"),)),"jarvis-assistant","jarvis-assistant",trigger,datetime.now(timezone.utc)+timedelta(seconds=1),60 if trigger is TriggerType.INTERVAL else None,**kw)
    def test_one_shot(self):
        o,s=self.make(); a=s.audit; j=self.job(); s.schedule(j); r=s.run_pending(now=j.next_run_at+timedelta(seconds=1))[0]; self.assertEqual(r.status,JobStatus.SUCCEEDED); self.assertEqual(o.calls,1); self.assertTrue(a.events())
    def test_interval(self):
        o,s=self.make(); j=self.job(TriggerType.INTERVAL); s.schedule(j); r=s.run_pending(now=j.next_run_at+timedelta(seconds=1))[0]; self.assertEqual(r.status,JobStatus.ACTIVE); self.assertEqual(r.next_run_at,j.next_run_at+timedelta(seconds=1)+timedelta(seconds=60))
    def test_retry_bounded(self):
        o,s=self.make(); calls={"n":0}
        def flaky(*a,**k):
            calls["n"]+=1; return __import__("jarvis.execution.workflow",fromlist=["ExecutionResult"]).ExecutionResult("workflow-1",False,error="temporary")
        s.executor.execute=flaky; j=self.job(max_attempts=2,retry_delay_seconds=0); s.schedule(j)
        r=s.run_pending(now=j.next_run_at+timedelta(seconds=1))[0]; r2=s.run_pending(now=r.next_run_at+timedelta(seconds=1))[0]; self.assertEqual(calls["n"],2); self.assertEqual(r2.status,JobStatus.FAILED)
    def test_pause(self):
        o,s,_=self.make(); j=self.job(); s.schedule(j); s.pause(j.id); self.assertEqual(s.run_pending(now=j.next_run_at+timedelta(seconds=1)),[]); self.assertEqual(o.calls,0)
if __name__=="__main__": unittest.main()
