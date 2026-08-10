"""
Environment control-plane endpoints — resetting state between episodes is
a first-class operation in any RL environment, so it gets its own router
rather than being a side effect of something else.
"""
import os
import dataclasses
from typing import Optional
from fastapi import APIRouter, Body
from app.seed import seed_environment
from app.scenarios import build_scenarios
from app.agent import get_agent, BaselineAgent, ClaudeAgent
from app.evaluator import evaluate
from app.tools import execute_tool

router = APIRouter()


@router.post("/admin/reset")
def reset_environment():
    seed_environment()
    return {"status": "reset"}


def _apply_setup(setup_name):
    if setup_name == "existing_open_ticket_for_fatima":
        customers = execute_tool("search_customer", {"query": "Fatima"})
        if customers:
            execute_tool("create_ticket", {
                "customer_id": customers[0]["id"],
                "subject": "Login not working",
                "description": "I can't log into my account, getting an auth error.",
                "category": "technical",
                "priority": "medium",
            })


@router.post("/admin/eval")
def run_evaluation(payload: Optional[dict] = Body(None)):
    agent_type = payload.get("agent_type") if payload else None
    target_scenario_id = payload.get("scenario_id") if payload else None

    if agent_type == "claude" and os.environ.get("ANTHROPIC_API_KEY"):
        agent = ClaudeAgent()
    elif agent_type == "baseline":
        agent = BaselineAgent(carelessness=0.4)
    else:
        agent = get_agent()

    agent_name = type(agent).__name__
    all_scenarios = build_scenarios()

    if target_scenario_id:
        scenarios = [s for s in all_scenarios if s.id == target_scenario_id]
        if not scenarios:
            scenarios = all_scenarios
    else:
        scenarios = all_scenarios

    results = []
    for scenario in scenarios:
        seed_environment()
        if scenario.rubric.get("setup"):
            _apply_setup(scenario.rubric["setup"])

        traj = agent.run(scenario)
        result = evaluate(scenario, traj)

        results.append({
            "scenario_id": scenario.id,
            "category": scenario.category,
            "instruction": scenario.instruction,
            "step_count": result.step_count,
            "score": round(result.score, 1),
            "passed": result.passed,
            "violations": result.violations,
            "trajectory": traj.steps,
            "final_message": traj.final_message
        })

    avg_score = round(sum(r["score"] for r in results) / len(results), 1) if results else 0
    pass_rate = round(sum(1 for r in results if r["passed"]) / len(results) * 100, 1) if results else 0

    return {
        "agent": agent_name,
        "avg_score": avg_score,
        "pass_rate": pass_rate,
        "results": results
    }
