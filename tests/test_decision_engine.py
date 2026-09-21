from jarvis.agents import AgentTask
from jarvis.orchestrator.decision import DecisionEngine, DecisionMode


def test_decision_defaults_to_direct_for_simple_request():
    decision = DecisionEngine().decide("Bonjour JARVIS")
    assert decision.mode is DecisionMode.DIRECT


def test_decision_selects_plan_for_explicit_multi_step_request():
    decision = DecisionEngine().decide("Analyse ceci puis vérifie le résultat")
    assert decision.mode is DecisionMode.PLAN


def test_decision_respects_explicit_override():
    engine = DecisionEngine()
    assert engine.decide("Bonjour", explicit=True).mode is DecisionMode.PLAN
    assert engine.decide("Analyse et vérifie", explicit=False).mode is DecisionMode.DIRECT


def test_structured_task_selects_plan():
    task = AgentTask(task_id="t1", required_capabilities=("read",))
    assert DecisionEngine().decide("Traite cette demande", task=task).mode is DecisionMode.PLAN
