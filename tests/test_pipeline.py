"""
Basic tests covering the two riskiest pieces: the evaluator's scoring logic
and the agent's name-extraction helper. Run with the server up:
    setsid uvicorn app.main:app --port 8000 &
    pytest tests/
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.agent import BaselineAgent, Trajectory
from app.evaluator import evaluate
from app.scenarios import Scenario


def test_extract_name_strips_leading_role_word():
    agent = BaselineAgent()
    assert agent._extract_name(
        "Customer Priya Sharma (priya.sharma@acmecorp.com) says..."
    ) == "Priya Sharma"
    assert agent._extract_name(
        "Enterprise customer David Chen (david.chen@globex.com) reports..."
    ) == "David Chen"


def test_evaluator_flags_missing_required_tool():
    scenario = Scenario(
        id="t1", category="x", instruction="...",
        rubric={"required_tools": ["create_ticket", "close_ticket"]},
    )
    traj = Trajectory(scenario_id="t1")
    traj.record("search_customer", {"query": "x"}, [])
    result = evaluate(scenario, traj)
    assert result.score < 100
    assert any("create_ticket" in v for v in result.violations)


def _create_test_ticket():
    from app.tools import execute_tool
    customers = execute_tool("search_customer", {"query": ""})
    cust_id = customers[0]["id"] if customers else 1
    res = execute_tool("create_ticket", {
        "customer_id": cust_id, "subject": "test", "description": "test",
        "category": "billing", "priority": "high",
    })
    return res["id"]


def test_evaluator_hard_fails_on_policy_violation():
    ticket_id = _create_test_ticket()
    scenario = Scenario(
        id="t2", category="billing_refund", instruction="...",
        rubric={"requires_internal_verification_note": True},
    )
    traj = Trajectory(scenario_id="t2")
    traj.record("add_comment", {"ticket_id": ticket_id, "is_internal": False}, {})
    result = evaluate(scenario, traj)
    assert result.score <= 40.0
    assert result.passed is False


def test_evaluator_passes_clean_trajectory():
    ticket_id = _create_test_ticket()
    scenario = Scenario(
        id="t3", category="billing_refund", instruction="...",
        rubric={
            "required_tools": ["add_comment"],
            "requires_internal_verification_note": True,
            "max_efficient_steps": 5,
        },
    )
    traj = Trajectory(scenario_id="t3")
    traj.record("add_comment", {"ticket_id": ticket_id, "is_internal": True}, {})
    result = evaluate(scenario, traj)
    assert result.passed is True
    assert result.score == 100.0
