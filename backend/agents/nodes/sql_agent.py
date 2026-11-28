from backend.agents.deps import AgentDeps
from backend.agents.state import AgentState


def sql_agent_node(state: AgentState, deps: AgentDeps) -> dict:
    """Run the read-only SQL analyst. On failure, docs stay empty so the graph falls back."""
    outcome = deps.sql.analyze(state["question"])
    if not outcome.ok:
        return {"docs": []}
    return {"docs": [deps.sql.as_chunk(outcome).to_dict()]}


def after_sql(state: AgentState) -> str:
    return "writer" if state.get("docs") else "rewriter"
