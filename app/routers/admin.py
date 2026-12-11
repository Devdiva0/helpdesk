"""
Environment control-plane endpoints — resetting state between episodes is
a first-class operation in any RL environment, so it gets its own router
rather than being a side effect of something else.
"""
import contextlib
import os
from typing import Optional
from fastapi import APIRouter, Body, HTTPException, Request
from app.seed import seed_environment
from app.scenarios import build_scenarios
from app.agent import get_agent, BaselineAgent, ClaudeAgent
from app.evaluator import evaluate
from app.tools import execute_tool, override_base_url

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
def run_evaluation(request: Request, payload: Optional[dict] = Body(None)):
    agent_type = payload.get("agent_type") if payload else None
    target_scenario_id = payload.get("scenario_id") if payload else None

    if agent_type == "claude":
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise HTTPException(
                status_code=400,
                detail="ANTHROPIC_API_KEY is not set. Add it to .env or export it in your environment.",
            )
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

    use_request_port = (
        not os.environ.get("BASE_URL")
        and not os.environ.get("PORT")
        and request.url.port is not None
    )
    url_ctx = (
        override_base_url(f"http://127.0.0.1:{request.url.port}")
        if use_request_port
        else contextlib.nullcontext()
    )

    results = []
    with url_ctx:
        for scenario in scenarios:
            seed_environment()
            if scenario.rubric.get("setup"):
                _apply_setup(scenario.rubric["setup"])

            try:
                traj = agent.run(scenario)
            except Exception as exc:
                raise HTTPException(status_code=502, detail=f"Agent execution failed: {exc}") from exc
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
