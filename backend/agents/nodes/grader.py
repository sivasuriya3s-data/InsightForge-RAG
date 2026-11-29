from backend.agents import prompts
from backend.agents.context import format_context
from backend.agents.deps import AgentDeps
from backend.agents.state import AgentState
from backend.agents.utils import parse_json
from backend.retrieval.models import RetrievedChunk


def grader_node(state: AgentState, deps: AgentDeps) -> dict:
    docs = [RetrievedChunk.from_dict(d) for d in state.get("docs", [])]
    if not docs:
        return {"relevant": False}
    user = f"Question: {state['question']}\n\nPassages:\n{format_context(docs)}"
    parsed = parse_json(
        deps.llm.invoke(prompts.GRADER, user, max_tokens=prompts.MAX_TOKENS["grader"])
    )
    return {"relevant": bool(parsed.get("relevant")) if isinstance(parsed, dict) else False}


def after_grader(state: AgentState, deps: AgentDeps) -> str:
    """Conditional edge: writer | bump_retry (corrective loop) | web_search (fallback)."""
    if state.get("relevant"):
        return "writer"
    if state.get("retries", 0) < deps.max_retrieval_retries:
        return "bump_retry"
    return "writer" if state.get("web_used") else "web_search"


def bump_retry_node(state: AgentState, deps: AgentDeps) -> dict:
    return {"retries": state.get("retries", 0) + 1}
