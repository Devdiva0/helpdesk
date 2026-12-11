"""
Tests covering the evaluator's scoring logic, agent helpers, API business rules,
and end-to-end BaselineAgent evaluation using FastAPI TestClient.

Runs completely standalone (no external server required):
    pytest tests/
"""
import os
import sys
from urllib.parse import urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import app.database as database
import app.seed as seed_mod
import app.tools as tools_mod
from app import load_env
from app.agent import BaselineAgent, Trajectory
from app.evaluator import evaluate
from app.main import app
from app.scenarios import Scenario


@pytest.fixture(autouse=True)
def isolated_app_client(tmp_path, monkeypatch):
    """Route tool HTTP calls to FastAPI TestClient backed by a fresh temp SQLite DB."""
    db_path = tmp_path / "test_helpdesk.db"
    test_engine = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
    )
    test_session_local = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    monkeypatch.setattr(database, "engine", test_engine)
    monkeypatch.setattr(database, "SessionLocal", test_session_local)
    monkeypatch.setattr(seed_mod, "SessionLocal", test_session_local)
    monkeypatch.setattr("app.main.engine", test_engine)
    monkeypatch.setattr("app.main.SessionLocal", test_session_local)

    with TestClient(app) as client:
        def _relative_path(url: str) -> str:
            parsed = urlparse(url)
            return parsed.path + (f"?{parsed.query}" if parsed.query else "")

        monkeypatch.setattr(
            tools_mod.httpx,
            "get",
            lambda url, params=None, timeout=10: client.get(_relative_path(url), params=params),
        )
        monkeypatch.setattr(
            tools_mod.httpx,
            "post",
            lambda url, json=None, timeout=10: client.post(_relative_path(url), json=json),
        )
        monkeypatch.setattr(
            tools_mod.httpx,
            "patch",
            lambda url, json=None, timeout=10: client.patch(_relative_path(url), json=json),
        )
        yield client

    test_engine.dispose()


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
    customers = tools_mod.execute_tool("search_customer", {"query": ""})
    cust_id = customers[0]["id"] if customers else 1
    res = tools_mod.execute_tool("create_ticket", {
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


def test_startup_seeds_customers_and_agents_and_serves_ui(isolated_app_client):
    assert isolated_app_client.get("/health").json() == {"status": "ok"}
    root = isolated_app_client.get("/")
    assert root.status_code == 200
    assert "Helpdesk RL" in root.text

    customers = isolated_app_client.get("/customers").json()
    agents = isolated_app_client.get("/agents").json()
    assert len(customers) == 5
    assert len(agents) == 3
    assert {"id", "name", "email", "plan_tier"}.issubset(customers[0].keys())
    assert {"id", "name", "role"}.issubset(agents[0].keys())


def test_close_ticket_requires_customer_response(isolated_app_client):
    ticket_id = _create_test_ticket()
    close_res = tools_mod.execute_tool("close_ticket", {
        "ticket_id": ticket_id,
        "resolution_summary": "Done",
    })
    assert close_res["error"] == 400

    tools_mod.execute_tool("add_comment", {
        "ticket_id": ticket_id,
        "author": "Agent",
        "body": "We resolved your issue.",
        "is_internal": False,
    })
    closed = tools_mod.execute_tool("close_ticket", {
        "ticket_id": ticket_id,
        "resolution_summary": "Done",
    })
    assert closed["status"] == "closed"


def test_admin_eval_runs_baseline_suite(isolated_app_client):
    res = isolated_app_client.post("/admin/eval", json={"agent_type": "baseline"})
    assert res.status_code == 200
    data = res.json()
    assert data["agent"] == "BaselineAgent"
    assert len(data["results"]) == 5
    assert data["avg_score"] == 83.6
    assert data["pass_rate"] == 60.0


def test_admin_eval_claude_without_key_returns_400(isolated_app_client, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    res = isolated_app_client.post("/admin/eval", json={"agent_type": "claude"})
    assert res.status_code == 400
    assert "ANTHROPIC_API_KEY" in res.json()["detail"]


def test_load_env_reads_values_without_overriding(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# comment\n"
        "TEST_CUSTOM_KEY=abc123\n"
        "TEST_EXISTING_KEY='from_file'\n"
        "EMPTY_KEY=\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("TEST_CUSTOM_KEY", raising=False)
    monkeypatch.delenv("EMPTY_KEY", raising=False)
    monkeypatch.setenv("TEST_EXISTING_KEY", "already_set")

    load_env(env_file)

    assert os.environ.get("TEST_CUSTOM_KEY") == "abc123"
    assert os.environ.get("TEST_EXISTING_KEY") == "already_set"
    assert not os.environ.get("EMPTY_KEY")


def test_tools_set_client_routes_in_process(isolated_app_client):
    tools_mod.set_client(isolated_app_client)
    try:
        customers = tools_mod.execute_tool("search_customer", {"query": "Priya"})
        assert len(customers) == 1
        assert customers[0]["email"] == "priya.sharma@acmecorp.com"
    finally:
        tools_mod.set_client(None)
