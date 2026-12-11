"""
Batch evaluation runner.

For each scenario:
  1. Reset the environment to a clean, deterministic state (fresh episode).
  2. Apply any scenario-specific setup (e.g. pre-existing tickets).
  3. Run the agent against the live environment via HTTP tool calls.
  4. Score the resulting trajectory against the scenario's hidden rubric.
  5. Log the full trajectory to a JSONL dataset (useful for RL / SFT later)
     and print a human-readable summary table.

Usage:
    python run_eval.py                 # baseline scripted agent (offline)
    ANTHROPIC_API_KEY=sk-... python run_eval.py   # real Claude agent
"""
import json
import os
import sys
import dataclasses
import httpx
from rich.console import Console
from rich.table import Table

from app.scenarios import build_scenarios
from app.agent import get_agent
from app.evaluator import evaluate
from app.tools import execute_tool, BASE_URL

console = Console()
RESULTS_PATH = "data/results/trajectories.jsonl"


def apply_setup(setup_name):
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


def main():
    try:
        health = httpx.get(f"{BASE_URL}/health", timeout=5)
        health.raise_for_status()
    except httpx.HTTPError as exc:
        console.print(
            f"[red]Cannot reach Helpdesk server at {BASE_URL}: {exc}[/red]\n"
            "Start the server first: [bold]uvicorn app.main:app --port 8000[/bold]"
        )
        sys.exit(1)

    scenarios = build_scenarios()
    agent = get_agent()
    console.print(f"[bold]Agent:[/bold] {type(agent).__name__}\n")

    os.makedirs(os.path.dirname(RESULTS_PATH), exist_ok=True)
    results = []

    with open(RESULTS_PATH, "w") as f:
        for scenario in scenarios:
            reset_resp = httpx.post(f"{BASE_URL}/admin/reset", timeout=10)
            reset_resp.raise_for_status()
            if scenario.rubric.get("setup"):
                apply_setup(scenario.rubric["setup"])

            traj = agent.run(scenario)
            result = evaluate(scenario, traj)
            results.append(result)

            record = {
                "scenario_id": scenario.id,
                "category": scenario.category,
                "instruction": scenario.instruction,
                "trajectory": traj.steps,
                "final_message": traj.final_message,
                "eval": dataclasses.asdict(result),
            }
            f.write(json.dumps(record) + "\n")

    _print_report(results)


def _print_report(results):
    table = Table(title="Evaluation Report")
    table.add_column("Scenario")
    table.add_column("Category")
    table.add_column("Steps")
    table.add_column("Score")
    table.add_column("Pass")
    table.add_column("Violations")

    for r in results:
        table.add_row(
            r.scenario_id,
            r.category,
            str(r.step_count),
            f"{r.score:.1f}",
            "✅" if r.passed else "❌",
            "; ".join(r.violations) if r.violations else "-",
        )

    console.print(table)

    avg_score = sum(r.score for r in results) / len(results)
    pass_rate = sum(1 for r in results if r.passed) / len(results) * 100
    console.print(f"\n[bold]Aggregate:[/bold] avg_score={avg_score:.1f}  pass_rate={pass_rate:.0f}%")
    console.print(f"[bold]Trajectories written to:[/bold] {RESULTS_PATH}")


if __name__ == "__main__":
    main()
