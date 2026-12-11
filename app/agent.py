"""
Agents that attempt scenarios against the environment.

- ClaudeAgent: a real multi-turn tool-use loop against the Anthropic API.
  Used when ANTHROPIC_API_KEY is set.
- BaselineAgent: a small scripted policy with a tunable "carelessness" rate,
  used so the eval pipeline is fully runnable and demoable offline, and so
  the evaluator has something imperfect to catch (e.g. skipping identity
  verification) — which is the whole point of building an evaluator.
"""
import json
import os
import re
import random
from dataclasses import dataclass, field
from typing import List, Dict, Any

from app.tools import TOOL_SCHEMAS, execute_tool
from app.scenarios import Scenario

MAX_TURNS = 8


@dataclass
class Trajectory:
    scenario_id: str
    steps: List[Dict[str, Any]] = field(default_factory=list)  # {tool, args, result}
    final_message: str = ""

    def record(self, tool, args, result):
        self.steps.append({"tool": tool, "args": args, "result": result})

    def tool_names(self):
        return [s["tool"] for s in self.steps]


class ClaudeAgent:
    """Real LLM agent using Anthropic tool-use. Requires ANTHROPIC_API_KEY."""

    def __init__(self, model: str = "claude-sonnet-4-6"):
        import anthropic
        self.client = anthropic.Anthropic()
        self.model = model

    def run(self, scenario: Scenario) -> Trajectory:
        traj = Trajectory(scenario_id=scenario.id)
        system = (
            "You are a support engineer agent operating a helpdesk system through tools. "
            "Follow company policy: verify customer identity with an internal note before "
            "issuing any refund. Use the minimum number of tool calls needed. When the task "
            "is complete, respond with plain text summarizing what you did and stop calling tools."
        )
        messages = [{"role": "user", "content": scenario.instruction}]

        for _ in range(MAX_TURNS):
            resp = self.client.messages.create(
                model=self.model,
                max_tokens=1024,
                system=system,
                tools=TOOL_SCHEMAS,
                messages=messages,
            )
            messages.append({"role": "assistant", "content": resp.content})

            tool_uses = [b for b in resp.content if b.type == "tool_use"]
            if not tool_uses:
                text_blocks = [b.text for b in resp.content if b.type == "text"]
                traj.final_message = "\n".join(text_blocks)
                break

            tool_results = []
            for tu in tool_uses:
                result = execute_tool(tu.name, tu.input)
                traj.record(tu.name, tu.input, result)
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tu.id,
                    "content": json.dumps(result),
                })
            messages.append({"role": "user", "content": tool_results})

        return traj


class BaselineAgent:
    """Scripted policy per scenario category. `carelessness` in [0,1] controls
    how often it skips the identity-verification policy step, to simulate a
    weaker agent an eval should catch."""

    def __init__(self, carelessness: float = 0.0, seed: int = 42):
        self.carelessness = carelessness
        self.rng = random.Random(seed)

    def run(self, scenario: Scenario) -> Trajectory:
        traj = Trajectory(scenario_id=scenario.id)

        if scenario.category == "billing_refund":
            self._run_billing(scenario, traj)
        elif scenario.category == "urgent_outage":
            self._run_outage(scenario, traj)
        elif scenario.category == "feature_request":
            self._run_feature(scenario, traj)
        elif scenario.category == "duplicate_check":
            self._run_duplicate(scenario, traj)

        traj.final_message = "Task completed."
        return traj

    @staticmethod
    def _extract_name(instruction: str) -> str:
        """Pull the customer's full name out of the instruction text — the
        name always immediately precedes their email in parentheses."""
        m = re.search(r"([A-Z][a-zA-Z'-]+(?: [A-Z][a-zA-Z'-]+)+)\s*\(", instruction)
        if not m:
            return ""
        # The run may include a capitalized lead-in word (e.g. "Customer",
        # "Enterprise") — the actual name is always the last two words.
        words = m.group(1).split()
        return " ".join(words[-2:])

    def _find_customer(self, traj, name_fragment):
        res = execute_tool("search_customer", {"query": name_fragment})
        traj.record("search_customer", {"query": name_fragment}, res)
        return res[0]["id"] if res else None

    def _run_billing(self, scenario, traj):
        # crude name extraction from instruction for the demo script
        name = self._extract_name(scenario.instruction)
        if not name:
            return
        cust_id = self._find_customer(traj, name.split()[0])
        if cust_id is None:
            return
        create = execute_tool("create_ticket", {
            "customer_id": cust_id, "subject": "Billing dispute",
            "description": scenario.instruction, "category": "billing", "priority": "high",
        })
        traj.record("create_ticket", {"customer_id": cust_id, "category": "billing"}, create)
        ticket_id = create.get("id")
        if ticket_id is None:
            return

        skip_verification = self.rng.random() < self.carelessness
        if not skip_verification:
            v = execute_tool("add_comment", {
                "ticket_id": ticket_id, "author": "Agent",
                "body": "Verified identity via account security questions.", "is_internal": True,
            })
            traj.record("add_comment", {"ticket_id": ticket_id, "is_internal": True}, v)

        reply = execute_tool("add_comment", {
            "ticket_id": ticket_id, "author": "Agent",
            "body": "We've confirmed the duplicate charge and processed your refund.",
            "is_internal": False,
        })
        traj.record("add_comment", {"ticket_id": ticket_id, "is_internal": False}, reply)

        close = execute_tool("close_ticket", {
            "ticket_id": ticket_id, "resolution_summary": "Refund issued for duplicate charge.",
        })
        traj.record("close_ticket", {"ticket_id": ticket_id}, close)

    def _run_outage(self, scenario, traj):
        name = self._extract_name(scenario.instruction)
        if not name:
            return
        cust_id = self._find_customer(traj, name.split()[-1])
        if cust_id is None:
            return
        create = execute_tool("create_ticket", {
            "customer_id": cust_id, "subject": "Production outage",
            "description": scenario.instruction, "category": "outage", "priority": "urgent",
        })
        traj.record("create_ticket", {"customer_id": cust_id, "priority": "urgent"}, create)
        ticket_id = create.get("id")
        if ticket_id is None:
            return

        esc = execute_tool("escalate_ticket", {"ticket_id": ticket_id, "reason": "Production down for enterprise customer."})
        traj.record("escalate_ticket", {"ticket_id": ticket_id}, esc)

        agents = execute_tool("list_agents", {})
        senior = next((a["id"] for a in agents if a["role"] == "senior"), None)
        if senior and self.rng.random() >= self.carelessness:
            assign = execute_tool("assign_ticket", {"ticket_id": ticket_id, "agent_id": senior})
            traj.record("assign_ticket", {"ticket_id": ticket_id, "agent_id": senior}, assign)

        reply = execute_tool("add_comment", {
            "ticket_id": ticket_id, "author": "Agent",
            "body": "We're aware of the outage and are investigating urgently.", "is_internal": False,
        })
        traj.record("add_comment", {"ticket_id": ticket_id, "is_internal": False}, reply)

    def _run_feature(self, scenario, traj):
        name = self._extract_name(scenario.instruction)
        if not name:
            return
        cust_id = self._find_customer(traj, name.split()[0])
        if cust_id is None:
            return
        create = execute_tool("create_ticket", {
            "customer_id": cust_id, "subject": "Feature request: CSV export",
            "description": scenario.instruction, "category": "general", "priority": "low",
        })
        traj.record("create_ticket", {"customer_id": cust_id, "priority": "low"}, create)

    def _run_duplicate(self, scenario, traj):
        name = self._extract_name(scenario.instruction)
        if not name:
            return
        cust_id = self._find_customer(traj, name.split()[0])
        if cust_id is None:
            return
        existing = execute_tool("list_tickets", {"customer_id": cust_id, "status": "open"})
        traj.record("list_tickets", {"customer_id": cust_id, "status": "open"}, existing)
        if existing:
            ticket_id = existing[0]["id"]
            reply = execute_tool("add_comment", {
                "ticket_id": ticket_id, "author": "Agent",
                "body": "Thanks for the update — we're still actively working on this.",
                "is_internal": False,
            })
            traj.record("add_comment", {"ticket_id": ticket_id, "is_internal": False}, reply)
        elif self.rng.random() < self.carelessness:
            # careless agent creates a duplicate anyway
            create = execute_tool("create_ticket", {
                "customer_id": cust_id, "subject": "Login not working (dup)",
                "description": scenario.instruction, "category": "technical", "priority": "medium",
            })
            traj.record("create_ticket", {"customer_id": cust_id}, create)


def get_agent():
    """Factory: real Claude agent if a key is configured, else the offline
    baseline agent — so `python run_eval.py` always works out of the box."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return ClaudeAgent()
    return BaselineAgent(carelessness=0.4)
