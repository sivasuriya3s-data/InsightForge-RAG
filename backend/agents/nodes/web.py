from backend.agents.deps import AgentDeps
from backend.agents.state import AgentState


def web_search_node(state: AgentState, deps: AgentDeps) -> dict:
    hits = deps.web.search(state["question"], n=deps.top_k)
    return {"docs": [*state.get("docs", []), *(h.to_dict() for h in hits)], "web_used": True}
