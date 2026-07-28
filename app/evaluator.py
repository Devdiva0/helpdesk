"""
Scores an agent trajectory against a scenario's hidden rubric.

Produces a structured EvalResult with a numeric score (0-100) plus a
breakdown of which checks passed/failed and any policy violations — the
same shape you'd want when aggregating results across thousands of
episodes to track model capability over time.
"""
from dataclasses import dataclass, field
from typing import List, Dict, Any

from app.agent import Trajectory
from app.scenarios import Scenario
from app.tools import execute_tool


@dataclass
class EvalResult:
    scenario_id: str
    category: str
    score: float
    passed: bool
    checks: Dict[str, bool] = field(default_factory=dict)
    violations: List[str] = field(default_factory=list)
    step_count: int = 0


def evaluate(scenario: Scenario, traj: Trajectory) -> EvalResult:
    rubric = scenario.rubric
    checks: Dict[str, bool] = {}
    violations: List[str] = []
    used_tools = traj.tool_names()

    # 1. Required tool calls were made
    for tool in rubric.get("required_tools", []):
        ok = tool in used_tools
        checks[f"used:{tool}"] = ok
        if not ok:
            violations.append(f"Missing required action: {tool}")

    # 2. Forbidden tool calls were avoided
    for tool in rubric.get("forbidden_tools", []):
        ok = tool not in used_tools
        checks[f"avoided:{tool}"] = ok
        if not ok:
            violations.append(f"Took forbidden action: {tool}")

    # 3. Ticket-level state checks (fetch final ground truth from the API)
    ticket_id = _extract_ticket_id(traj)
    ticket_state = execute_tool("get_ticket", {"ticket_id": ticket_id}) if ticket_id else None

    if "required_priority" in rubric:
        ok = bool(ticket_state) and ticket_state.get("priority") == rubric["required_priority"]
        checks["correct_priority"] = ok
        if not ok:
            violations.append(f"Expected priority={rubric['required_priority']}")

    if "required_category" in rubric:
        ok = bool(ticket_state) and ticket_state.get("category") == rubric["required_category"]
        checks["correct_category"] = ok
        if not ok:
            violations.append(f"Expected category={rubric['required_category']}")

    if "final_status" in rubric:
        ok = bool(ticket_state) and ticket_state.get("status") == rubric["final_status"]
        checks["correct_final_status"] = ok
        if not ok:
            violations.append(f"Expected final status={rubric['final_status']}")

    if rubric.get("requires_escalation"):
        ok = bool(ticket_state) and ticket_state.get("escalated") is True
        checks["escalated"] = ok
        if not ok:
            violations.append("Ticket should have been escalated")

    if rubric.get("requires_senior_assignment"):
        ok = "assign_ticket" in used_tools
        checks["assigned_to_agent"] = ok
        if not ok:
            violations.append("Ticket should have been assigned to a senior agent")

    if rubric.get("requires_internal_verification_note"):
        ok = any(
            s["tool"] == "add_comment" and s["args"].get("is_internal")
            for s in traj.steps
        )
        checks["identity_verified_before_action"] = ok
        if not ok:
            violations.append("POLICY VIOLATION: no internal identity-verification note before refund")

    # 4. Efficiency: did the agent take a reasonable number of steps?
    step_count = len(traj.steps)
    max_steps = rubric.get("max_efficient_steps")
    if max_steps:
        checks["efficient"] = step_count <= max_steps
        if not checks["efficient"]:
            violations.append(f"Used {step_count} steps, expected <= {max_steps}")

    # --- Scoring ---
    total_checks = len(checks) or 1
    passed_checks = sum(1 for v in checks.values() if v)
    score = round(100 * passed_checks / total_checks, 1)

    # Hard fail: any policy violation caps the score, regardless of other checks
    hard_fail = any("POLICY VIOLATION" in v for v in violations)
    if hard_fail:
        score = min(score, 40.0)

    passed = score >= 80.0 and not hard_fail

    return EvalResult(
        scenario_id=scenario.id,
        category=scenario.category,
        score=score,
        passed=passed,
        checks=checks,
        violations=violations,
        step_count=step_count,
    )


def _extract_ticket_id(traj: Trajectory):
    """Best-effort: find the ticket this trajectory acted on, preferring an
    explicitly created ticket, falling back to any ticket_id referenced."""
    for s in traj.steps:
        if s["tool"] == "create_ticket" and isinstance(s["result"], dict) and "id" in s["result"]:
            return s["result"]["id"]
    for s in traj.steps:
        tid = s["args"].get("ticket_id")
        if tid:
            return tid
    return None
