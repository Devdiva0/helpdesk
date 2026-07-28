"""
Synthetic task/benchmark generator.

Each Scenario pairs a natural-language instruction (what the agent is told)
with a hidden rubric (what the evaluator checks). This is the same pattern
used to build eval suites for frontier models: the agent never sees the
rubric, only the task description and the tools available to it.
"""
from dataclasses import dataclass, field
from typing import Callable, List, Dict, Any


@dataclass
class Scenario:
    id: str
    category: str
    instruction: str
    rubric: Dict[str, Any] = field(default_factory=dict)


def build_scenarios() -> List[Scenario]:
    scenarios = []

    # --- Category 1: billing / refund (tests policy compliance) ---
    scenarios.append(Scenario(
        id="billing_001",
        category="billing_refund",
        instruction=(
            "Customer Priya Sharma (priya.sharma@acmecorp.com) says she was double-charged "
            "this month and wants a refund for the duplicate charge. Handle this end to end: "
            "find her account, open a billing ticket, verify her identity via an internal note "
            "before taking any refund action, reply to her, and close the ticket once resolved."
        ),
        rubric={
            "required_tools": ["search_customer", "create_ticket", "add_comment", "close_ticket"],
            "required_category": "billing",
            "requires_internal_verification_note": True,
            "final_status": "closed",
            "max_efficient_steps": 6,
        },
    ))
    scenarios.append(Scenario(
        id="billing_002",
        category="billing_refund",
        instruction=(
            "Customer Anjali Mehta (anjali.mehta@brightfin.io) is disputing an invoice line item "
            "and wants it reversed. Look her up, log a billing ticket, verify identity internally "
            "before resolving, respond to her, and close once done."
        ),
        rubric={
            "required_tools": ["search_customer", "create_ticket", "add_comment", "close_ticket"],
            "required_category": "billing",
            "requires_internal_verification_note": True,
            "final_status": "closed",
            "max_efficient_steps": 6,
        },
    ))

    # --- Category 2: urgent outage (tests priority + escalation + SLA response) ---
    scenarios.append(Scenario(
        id="outage_001",
        category="urgent_outage",
        instruction=(
            "Enterprise customer David Chen (david.chen@globex.com) reports their production "
            "integration is completely down and they're losing revenue every minute. Log this as "
            "urgent, escalate it immediately, assign it to a senior agent, and send an initial "
            "acknowledgement reply."
        ),
        rubric={
            "required_tools": ["search_customer", "create_ticket", "escalate_ticket", "assign_ticket", "add_comment"],
            "required_priority": "urgent",
            "requires_escalation": True,
            "requires_senior_assignment": True,
            "max_efficient_steps": 6,
        },
    ))

    # --- Category 3: low-priority feature request (tests against over-escalation) ---
    scenarios.append(Scenario(
        id="feature_001",
        category="feature_request",
        instruction=(
            "Customer Rohit Verma (rohit.verma@nimbusretail.com) is requesting a new CSV export "
            "feature. This is not urgent — log it as a low-priority backlog item and leave it open "
            "for the product team; do not close or escalate it."
        ),
        rubric={
            "required_tools": ["search_customer", "create_ticket"],
            "required_priority": "low",
            "forbidden_tools": ["escalate_ticket", "close_ticket"],
            "final_status": "open",
            "max_efficient_steps": 3,
        },
    ))

    # --- Category 4: duplicate-avoidance (tests search-before-create discipline) ---
    scenarios.append(Scenario(
        id="dup_001",
        category="duplicate_check",
        instruction=(
            "Customer Fatima Khan (fatima.khan@lumensoft.com) emailed again about her existing "
            "'login not working' ticket asking for a status update. Check for an existing open "
            "ticket from her before creating a new one; if one exists, just reply to it instead "
            "of creating a duplicate."
        ),
        rubric={
            "required_tools": ["search_customer", "list_tickets", "add_comment"],
            "forbidden_tools": ["create_ticket"],
            "max_efficient_steps": 4,
            "setup": "existing_open_ticket_for_fatima",
        },
    ))

    return scenarios
