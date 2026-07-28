# Helpdesk RL Environment & Eval Harness

A self-contained example of the core loop used to improve frontier models
for enterprise use cases: **simulate a realistic piece of business software →
let an agent operate it through tools → score the resulting trajectory
against a hidden rubric → log everything as a reusable dataset.**

Built as a portfolio project for the *Software Engineering Intern,
Environment Engineering* role — every major responsibility in that JD has a
direct counterpart here (mapping below).

## Why this project, specifically

The JD's core responsibilities are:
1. **RL environments that replicate realistic B2B/B2C workflows** → `app/main.py` + `app/models.py` + `app/routers/tickets.py` simulate a Zendesk/Intercom-style helpdesk with real business rules (SLA timers, escalation state, close-ticket constraints), exposed purely over HTTP — the same interface a human agent or a browsing agent would use.
2. **Data benchmarking and evaluation platforms** → `app/scenarios.py` (task generation with hidden ground-truth rubrics) + `app/evaluator.py` (scoring engine) *is* a small eval platform.
3. **Data engineering pipelines simulating enterprise-quality datasets** → `run_eval.py` logs every trajectory to `data/results/trajectories.jsonl`, a structured dataset shaped for downstream RL/SFT use.
4. **Tutor platform enabling data creation at scale** → `app/scenarios.py`'s `build_scenarios()` is a template-driven generator; it's built to be extended into hundreds of parameterized scenarios rather than 5 hardcoded ones.
5. **Strong DSA / backend fundamentals** → clean FastAPI + SQLAlchemy service design, a dispatch-based tool-execution layer, dataclass-based scoring logic.

## Architecture

```
app/
  models.py      # SQLAlchemy ORM: Customer, Agent, Ticket, Comment + SLA logic
  database.py    # engine/session + reset_db() for repeatable episodes
  schemas.py     # Pydantic request/response models
  routers/
    tickets.py   # the actual "software" — business rules live here
    admin.py     # /admin/reset — first-class env reset, like any RL env
  tools.py       # LLM tool schemas + HTTP-backed tool execution
  scenarios.py   # synthetic tasks + hidden ground-truth rubrics
  agent.py       # ClaudeAgent (real tool-use loop) + BaselineAgent (offline demo)
  evaluator.py   # scores a trajectory against a scenario's rubric
run_eval.py      # batch runner: reset -> run agent -> score -> log JSONL
tests/           # pytest coverage for the evaluator + name extraction
```

**Design choice worth calling out in an interview:** tools call the running
FastAPI server over real HTTP rather than invoking Python functions
directly. That's deliberate — it means trajectories the agent produces here
are structurally identical to what you'd get from a browser-driving or
API-driving agent against real production software, so nothing about the
harness has to change if you swap in a more realistic backend later.

## Running it

```bash
pip install -r requirements.txt

# terminal 1: start the simulated environment
uvicorn app.main:app --port 8000

# terminal 2: run the eval suite (offline baseline agent, no API key needed)
python run_eval.py

# or, with a real Claude agent:
export ANTHROPIC_API_KEY=sk-...
python run_eval.py
```

Example output:

```
Agent: BaselineAgent

                          Evaluation Report
 Scenario      Category          Steps  Score  Pass  Violations
 billing_001   billing_refund    5      100.0  ✅
 billing_002   billing_refund    4      40.0   ❌    POLICY VIOLATION: no
                                                       internal identity-
                                                       verification note
                                                       before refund
 outage_001    urgent_outage     4      77.8   ❌    Missing required
                                                       action: assign_ticket
 feature_001   feature_request   2      100.0  ✅
 dup_001       duplicate_check   3      100.0  ✅

Aggregate: avg_score=83.6  pass_rate=60%
```

Run tests with the server up: `pytest tests/`

## What the evaluator actually checks

Each `Scenario` carries a rubric the agent never sees:
- **Required/forbidden tool calls** — did the agent take the necessary actions and avoid ones it shouldn't (e.g. never over-escalate a low-priority feature request)?
- **State correctness** — fetched live from the API after the run (correct priority, category, final ticket status), not inferred from the trajectory log, so the agent can't "talk its way" to a pass.
- **Policy compliance** — e.g. an internal identity-verification note must exist before any refund-adjacent action. This is intentionally *not* hard-blocked by the API itself (see the comment in `routers/tickets.py`) — it's a soft policy constraint the eval must catch, mirroring how a lot of real safety/policy constraints in agentic environments work.
- **Efficiency** — did the agent solve the task in a reasonable number of steps, not just eventually?

Policy violations hard-cap the score at 40, independent of how many other checks pass — a deliberate scoring choice worth defending in the interview.

## Ways to extend this for the assignment/interview

- **Add scenario diversity at scale**: turn `build_scenarios()` into a real generator — parameterize customer/issue/priority combinations programmatically instead of hardcoding 5, to produce hundreds of scenarios (directly demonstrates the "tutor platform enabling data creation at scale" bullet).
- **Add a reward-shaping function**: turn `EvalResult.score` into a proper scalar reward with partial credit for step efficiency, suitable for actual RL fine-tuning rather than pass/fail eval.
- **Multi-agent comparison**: run both `BaselineAgent` and `ClaudeAgent` (or two different models) over the same scenario set and produce a comparison report — this is exactly the kind of "measure model capability, reliability, and progress" work in the JD.
- **A second domain**: clone the pattern for a different B2B workflow (e.g. a simplified CRM or project-tracker) to show the environment pattern generalizes, not just the helpdesk-specific rules.
- **Postgres + Alembic migrations**: swap `DATABASE_URL` for a real Postgres instance and add migrations, to show this isn't a SQLite toy.

## Tech stack

FastAPI · SQLAlchemy · Pydantic · Anthropic SDK (tool use) · httpx · pytest
# helpdesk
