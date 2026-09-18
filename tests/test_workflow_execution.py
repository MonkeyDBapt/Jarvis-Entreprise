import unittest

from jarvis.execution import ExecutionPolicy, ExecutionStep, WorkflowDefinition, WorkflowExecutor

class _Capability:
    def __init__(self, risk_level="low"): self.risk_level = risk_level
class _Registry:
    def __init__(self, capabilities): self.capabilities = capabilities
    def get(self, capability_id): return self.capabilities[capability_id]
class _Orchestrator:
    def __init__(self):
        self.capability_registry = _Registry({"first": _Capability(), "second": _Capability(), "danger": _Capability("high")})
        self.calls = []
    def execute_capability(self, *, subject_id, agent_id, capability_id, payload):
        self.calls.append((subject_id, agent_id, capability_id, payload))
        if capability_id == "first": return 42
        if capability_id == "second": return payload
        return "danger"

class WorkflowExecutorTests(unittest.TestCase):
    def test_sequential_execution_and_output_reference(self):
        o = _Orchestrator(); e = WorkflowExecutor(o)
        w = WorkflowDefinition("math-chain", (ExecutionStep("first", "first"), ExecutionStep("second", "second", payload="$" + "{first}")))
        r = e.execute(w, subject_id="jarvis-assistant", agent_id="jarvis-assistant")
        self.assertTrue(r.success); self.assertEqual(r.outputs, {"first": 42, "second": 42}); self.assertEqual(o.calls[1][3], 42)

    def test_denied_risk_stops_workflow_by_default(self):
        o = _Orchestrator(); e = WorkflowExecutor(o)
        r = e.execute(WorkflowDefinition("blocked", (ExecutionStep("danger", "danger"),)), subject_id="jarvis-assistant", agent_id="jarvis-assistant")
        self.assertFalse(r.success); self.assertEqual(r.failed_step_id, "danger"); self.assertIn("risk=high", r.error or ""); self.assertEqual(o.calls, [])

    def test_explicit_permission_boundary_remains_authoritative(self):
        class D(_Orchestrator):
            def execute_capability(self, **kwargs): raise PermissionError("explicit permission denied")
        o = D(); e = WorkflowExecutor(o)
        r = e.execute(WorkflowDefinition("permission", (ExecutionStep("first", "first"),)), subject_id="jarvis-assistant", agent_id="jarvis-assistant")
        self.assertFalse(r.success); self.assertEqual(r.failed_step_id, "first"); self.assertEqual(r.error, "explicit permission denied")

    def test_policy_can_require_approval(self):
        p = ExecutionPolicy(allow_risk_levels=frozenset({"low", "medium"}), require_human_approval_for=frozenset({"medium"}))
        self.assertFalse(p.permits("medium", human_approved=False)); self.assertTrue(p.permits("medium", human_approved=True))

if __name__ == "__main__": unittest.main()
