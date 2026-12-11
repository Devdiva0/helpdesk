"""
Streamlit Community Cloud entrypoint for Helpdesk RL Environment & Eval Studio.

Runs the FastAPI backend in-process via TestClient so the app works directly
on Streamlit Cloud (or locally with `streamlit run streamlit_app.py`) without
needing a separate uvicorn process.
"""
import os
import streamlit as st
from fastapi.testclient import TestClient

from app.main import app
from app.tools import set_client


st.set_page_config(
    page_title="Helpdesk RL Environment & Eval Studio",
    page_icon="🎧",
    layout="wide",
)


def _load_streamlit_secrets() -> None:
    """Populate ANTHROPIC_API_KEY from st.secrets when deployed on Streamlit Cloud."""
    try:
        if "ANTHROPIC_API_KEY" in st.secrets and st.secrets["ANTHROPIC_API_KEY"]:
            os.environ.setdefault("ANTHROPIC_API_KEY", str(st.secrets["ANTHROPIC_API_KEY"]))
    except Exception:
        pass


@st.cache_resource
def _get_api_client() -> TestClient:
    client = TestClient(app)
    client.__enter__()
    set_client(client)
    return client


def _init_app() -> TestClient:
    _load_streamlit_secrets()
    client = _get_api_client()
    set_client(client)
    return client


def _render_sidebar(client: TestClient) -> str:
    st.sidebar.title("🎧 Helpdesk RL")
    st.sidebar.caption("v0.1.0 Live Environment")

    agent_label = st.sidebar.selectbox(
        "Eval Agent Mode",
        options=["Baseline Agent (Offline Script)", "Claude Sonnet (API Key)"],
        index=0,
    )
    agent_type = "claude" if agent_label.startswith("Claude") else "baseline"

    has_key = bool(os.environ.get("ANTHROPIC_API_KEY"))
    if agent_type == "claude" and not has_key:
        st.sidebar.warning("ANTHROPIC_API_KEY is not set in .env or Streamlit Secrets.")

    if st.sidebar.button("Reset Environment State", width="stretch"):
        res = client.post("/admin/reset")
        if res.is_success:
            st.sidebar.success("Environment reset to clean seed state.")
        else:
            st.sidebar.error("Failed to reset environment.")

    return agent_type


def _render_eval_studio(client: TestClient, agent_type: str) -> None:
    st.subheader("Agent Evaluation Studio")
    st.caption(
        "Simulate enterprise support workflows, execute tool loops, "
        "and score trajectories against ground-truth rubrics."
    )

    if st.button("▶ Run Full Eval Benchmark", type="primary"):
        with st.spinner(f"Evaluating scenarios using {agent_type.upper()} mode..."):
            res = client.post("/admin/eval", json={"agent_type": agent_type})
        if res.is_success:
            st.session_state["eval_results"] = res.json()
            st.success("Benchmark completed!")
        else:
            detail = res.json().get("detail", "Evaluation failed.")
            st.error(detail)

    data = st.session_state.get("eval_results")
    if not data:
        st.info('Click **"▶ Run Full Eval Benchmark"** to execute agent tool loops live.')
        return

    col1, col2, col3 = st.columns(3)
    col1.metric("Evaluated Agent", data["agent"])
    col2.metric("Aggregate Score", f'{data["avg_score"]} / 100')
    col3.metric("Pass Rate", f'{data["pass_rate"]}%')

    rows = [
        {
            "Scenario ID": r["scenario_id"],
            "Category": r["category"],
            "Steps": r["step_count"],
            "Score": r["score"],
            "Status": "✅ Pass" if r["passed"] else "❌ Fail",
            "Violations": "; ".join(r["violations"]) if r["violations"] else "None",
        }
        for r in data["results"]
    ]
    st.dataframe(rows, width="stretch", hide_index=True)

    st.markdown("### Trajectory Inspector")
    scenario_ids = [r["scenario_id"] for r in data["results"]]
    selected_id = st.selectbox("Select scenario trajectory", options=scenario_ids)
    selected = next(r for r in data["results"] if r["scenario_id"] == selected_id)

    st.markdown(f"**Instruction:** {selected['instruction']}")
    for idx, step in enumerate(selected["trajectory"], start=1):
        with st.expander(f"Step {idx}: `{step['tool']}()`", expanded=(idx == 1)):
            st.markdown("**Arguments:**")
            st.json(step["args"])
            if step.get("result") is not None:
                st.markdown("**Result:**")
                st.json(step["result"])

    st.info(f"**Final Agent Message:** {selected.get('final_message') or 'Task completed.'}")


def _render_helpdesk_board(client: TestClient) -> None:
    st.subheader("Helpdesk Support Board")
    customers = client.get("/customers").json()

    with st.expander("➕ Create New Ticket"):
        with st.form("create_ticket_form"):
            cust_options = {f"{c['name']} ({c['email']})": c["id"] for c in customers}
            selected_cust = st.selectbox("Customer", options=list(cust_options.keys()))
            subject = st.text_input("Subject", placeholder="Short summary of issue")
            description = st.text_area("Description", placeholder="Full details of customer request")
            c1, c2 = st.columns(2)
            category = c1.selectbox("Category", ["billing", "technical", "outage", "general"])
            priority = c2.selectbox("Priority", ["low", "medium", "high", "urgent"], index=1)
            submitted = st.form_submit_button("Create Ticket")
            if submitted:
                if not subject.strip() or not description.strip():
                    st.error("Subject and description are required.")
                else:
                    res = client.post(
                        "/tickets",
                        json={
                            "customer_id": cust_options[selected_cust],
                            "subject": subject.strip(),
                            "description": description.strip(),
                            "category": category,
                            "priority": priority,
                        },
                    )
                    if res.is_success:
                        st.success("Ticket created!")
                        st.rerun()
                    else:
                        st.error(res.json().get("detail", "Failed to create ticket."))

    f1, f2 = st.columns([1, 2])
    status_filter = f1.selectbox("Status Filter", ["all", "open", "in_progress", "escalated", "closed"])
    query = f2.text_input("Search tickets", placeholder="Filter by subject, description, or category...").strip().lower()

    tickets = client.get("/tickets").json()
    if status_filter != "all":
        tickets = [t for t in tickets if t["status"] == status_filter]
    if query:
        tickets = [
            t
            for t in tickets
            if query in t["subject"].lower()
            or query in t["description"].lower()
            or query in t["category"].lower()
        ]

    if not tickets:
        st.info("No matching tickets found.")
        return

    for t in tickets:
        label = f"#{t['id']} • {t['subject']} [{t['status'].upper()} | {t['priority'].upper()}]"
        with st.expander(label):
            st.markdown(f"**Category:** `{t['category']}`  |  **Customer ID:** `{t['customer_id']}`  |  **Escalated:** `{t['escalated']}`")
            st.write(t["description"])
            comments = t.get("comments", [])
            st.markdown(f"**Comments ({len(comments)}):**")
            if not comments:
                st.caption("No comments posted yet.")
            for c in comments:
                tag = "Internal Note" if c["is_internal"] else "Customer Reply"
                st.markdown(f"- **{c['author']}** *({tag})*: {c['body']}")


def _render_directory(client: TestClient) -> None:
    st.subheader("Customers & Support Agents")
    customers = client.get("/customers").json()
    agents = client.get("/agents").json()

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("#### Customer Directory")
        st.dataframe(
            [
                {"ID": c["id"], "Name": c["name"], "Email": c["email"], "Plan Tier": c["plan_tier"]}
                for c in customers
            ],
            width="stretch",
            hide_index=True,
        )
    with col2:
        st.markdown("#### Support Agents")
        st.dataframe(
            [{"ID": a["id"], "Name": a["name"], "Role": a["role"]} for a in agents],
            width="stretch",
            hide_index=True,
        )


def main() -> None:
    client = _init_app()
    agent_type = _render_sidebar(client)

    tab_eval, tab_tickets, tab_directory = st.tabs(
        ["RL Eval Studio", "Helpdesk Board", "Customers & Agents"]
    )
    with tab_eval:
        _render_eval_studio(client, agent_type)
    with tab_tickets:
        _render_helpdesk_board(client)
    with tab_directory:
        _render_directory(client)


if __name__ == "__main__":
    main()
