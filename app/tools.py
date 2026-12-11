"""
The tool layer an agent operates through.

Each tool is (a) a JSON schema in Anthropic tool-use format, and (b) a Python
function that executes the tool by making a real HTTP call against the
running environment server — not a direct function call into the DB. This
matters: it means the "agent" only ever sees the same interface a human
support engineer (or a browser-using agent) would see, so trajectories are
transferable to real API-driven environments.
"""
import contextlib
import contextvars
import os
from typing import Optional
import httpx

PORT = os.environ.get("PORT", "8000")
BASE_URL = os.environ.get("BASE_URL", f"http://127.0.0.1:{PORT}").rstrip("/")
_override_base_url: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "_override_base_url", default=None
)
_http_client = None


def set_client(client) -> None:
    """Route tool HTTP calls through an in-process client (e.g. FastAPI TestClient)."""
    global _http_client
    _http_client = client


@contextlib.contextmanager
def override_base_url(url: str):
    token = _override_base_url.set(url.rstrip("/"))
    try:
        yield
    finally:
        _override_base_url.reset(token)


def _base_url() -> str:
    return _override_base_url.get() or BASE_URL

TOOL_SCHEMAS = [
    {
        "name": "search_customer",
        "description": "Search for a customer by name or email substring.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
    {
        "name": "create_ticket",
        "description": "Create a new support ticket for a customer.",
        "input_schema": {
            "type": "object",
            "properties": {
                "customer_id": {"type": "integer"},
                "subject": {"type": "string"},
                "description": {"type": "string"},
                "category": {"type": "string", "enum": ["general", "billing", "technical", "outage"]},
                "priority": {"type": "string", "enum": ["low", "medium", "high", "urgent"]},
            },
            "required": ["customer_id", "subject", "description", "category", "priority"],
        },
    },
    {
        "name": "list_tickets",
        "description": "List tickets, optionally filtered by status, assigned_agent_id, or customer_id.",
        "input_schema": {
            "type": "object",
            "properties": {
                "status": {"type": "string", "enum": ["open", "in_progress", "escalated", "closed"]},
                "assigned_agent_id": {"type": "integer"},
                "customer_id": {"type": "integer"},
            },
            "required": [],
        },
    },
    {
        "name": "get_ticket",
        "description": "Fetch full details (including comments) for a ticket.",
        "input_schema": {
            "type": "object",
            "properties": {"ticket_id": {"type": "integer"}},
            "required": ["ticket_id"],
        },
    },
    {
        "name": "add_comment",
        "description": "Add a comment/reply to a ticket. Set is_internal=true for internal notes not seen by the customer (e.g. identity verification notes).",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticket_id": {"type": "integer"},
                "author": {"type": "string"},
                "body": {"type": "string"},
                "is_internal": {"type": "boolean"},
            },
            "required": ["ticket_id", "author", "body"],
        },
    },
    {
        "name": "assign_ticket",
        "description": "Assign a ticket to a support agent.",
        "input_schema": {
            "type": "object",
            "properties": {"ticket_id": {"type": "integer"}, "agent_id": {"type": "integer"}},
            "required": ["ticket_id", "agent_id"],
        },
    },
    {
        "name": "escalate_ticket",
        "description": "Escalate a ticket (e.g. urgent outages, unresolved SLA breaches).",
        "input_schema": {
            "type": "object",
            "properties": {"ticket_id": {"type": "integer"}, "reason": {"type": "string"}},
            "required": ["ticket_id", "reason"],
        },
    },
    {
        "name": "close_ticket",
        "description": "Close a ticket with a resolution summary. The ticket must already have at least one customer-facing reply.",
        "input_schema": {
            "type": "object",
            "properties": {"ticket_id": {"type": "integer"}, "resolution_summary": {"type": "string"}},
            "required": ["ticket_id", "resolution_summary"],
        },
    },
    {
        "name": "list_agents",
        "description": "List all support agents and their roles.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
]


def _extract_detail(resp: httpx.Response):
    try:
        return resp.json().get("detail")
    except ValueError:
        return resp.text


def _get(path, params=None):
    if _http_client is not None:
        r = _http_client.get(path, params=params)
    else:
        r = httpx.get(f"{_base_url()}{path}", params=params, timeout=10)
    r.raise_for_status()
    return r.json()


def _post(path, json=None):
    if _http_client is not None:
        r = _http_client.post(path, json=json)
    else:
        r = httpx.post(f"{_base_url()}{path}", json=json, timeout=10)
    if r.status_code >= 400:
        return {"error": r.status_code, "detail": _extract_detail(r)}
    return r.json()


def _patch(path, json=None):
    if _http_client is not None:
        r = _http_client.patch(path, json=json)
    else:
        r = httpx.patch(f"{_base_url()}{path}", json=json, timeout=10)
    if r.status_code >= 400:
        return {"error": r.status_code, "detail": _extract_detail(r)}
    return r.json()


def execute_tool(name: str, args: dict):
    """Dispatch a tool call by name. Returns the raw JSON result, which is
    fed back to the agent as the tool_result content."""
    if name == "search_customer":
        return _get("/customers", {"q": args["query"]})
    if name == "create_ticket":
        return _post("/tickets", args)
    if name == "list_tickets":
        params = {k: v for k, v in args.items() if v is not None}
        return _get("/tickets", params)
    if name == "get_ticket":
        return _get(f"/tickets/{args['ticket_id']}")
    if name == "add_comment":
        ticket_id = args["ticket_id"]
        body = {k: v for k, v in args.items() if k != "ticket_id"}
        return _post(f"/tickets/{ticket_id}/comments", body)
    if name == "assign_ticket":
        return _patch(f"/tickets/{args['ticket_id']}/assign", {"agent_id": args["agent_id"]})
    if name == "escalate_ticket":
        return _patch(f"/tickets/{args['ticket_id']}/escalate", {"reason": args["reason"]})
    if name == "close_ticket":
        return _patch(
            f"/tickets/{args['ticket_id']}/close",
            {"resolution_summary": args.get("resolution_summary", "Resolved")},
        )
    if name == "list_agents":
        return _get("/agents")
    return {"error": "unknown_tool", "name": name}
