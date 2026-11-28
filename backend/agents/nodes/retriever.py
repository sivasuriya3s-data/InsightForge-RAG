from backend.agents.deps import AgentDeps
from backend.agents.state import AgentState
from backend.retrieval.models import RetrievedChunk


def retriever_node(state: AgentState, deps: AgentDeps) -> dict:
    merged: dict[tuple[str, int], RetrievedChunk] = {}
    for q in state.get("queries") or [state["question"]]:
        for c in deps.retriever.search(q, limit=deps.retrieve_k):
            merged.setdefault(c.key, c)
    top = deps.reranker.rerank(state["question"], list(merged.values()), deps.top_k)
    return {"docs": [c.to_dict() for c in top]}
