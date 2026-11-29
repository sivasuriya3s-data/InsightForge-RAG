from backend.agents import prompts
from backend.agents.deps import AgentDeps
from backend.agents.state import AgentState
from backend.agents.utils import parse_json


def rewriter_node(state: AgentState, deps: AgentDeps) -> dict:
    q = state["question"]
    if state.get("retries", 0) > 0:
        system = prompts.REWRITER_RETRY
        user = f"Question: {q}\nFailed queries: {state.get('queries', [])}"
    elif state.get("route") == "research":
        system, user = prompts.REWRITER_DECOMPOSE, q
    else:
        system, user = prompts.REWRITER_MULTI, q
    parsed = parse_json(deps.llm.invoke(system, user, max_tokens=prompts.MAX_TOKENS["rewriter"]))
    extra = []
    if isinstance(parsed, list):
        extra = [s.strip() for s in parsed if isinstance(s, str) and s.strip()]
    return {"queries": list(dict.fromkeys([q, *extra]))}  # original first, de-duplicated
