from backend.agents import prompts
from backend.agents.context import format_context
from backend.agents.deps import AgentDeps
from backend.agents.state import AgentState
from backend.agents.utils import parse_json
from backend.retrieval.models import RetrievedChunk

UNVERIFIED_NOTE = "\n\n_Note: some claims could not be verified against the sources._"


def critic_node(state: AgentState, deps: AgentDeps) -> dict:
    docs = [RetrievedChunk.from_dict(d) for d in state.get("docs", [])]
    if not docs:
        return {"supported": True, "critique": ""}
    user = f"Sources:\n{format_context(docs)}\n\nAnswer:\n{state['answer']}"
    parsed = parse_json(
        deps.llm.invoke(prompts.CRITIC, user, max_tokens=prompts.MAX_TOKENS["critic"])
    )
    if not isinstance(parsed, dict):
        return {"supported": True, "critique": ""}  # unparseable critic must not block the answer
    supported = bool(parsed.get("supported", True))
    claims = parsed.get("unsupported_claims") or []
    critique = "" if supported else "\n".join(f"- {c}" for c in claims)
    update: dict = {"supported": supported, "critique": critique}
    if not supported and state.get("writer_loops", 0) > deps.max_writer_loops:
        update["answer"] = state["answer"] + UNVERIFIED_NOTE  # loops exhausted: be transparent
    return update


def after_critic(state: AgentState, deps: AgentDeps) -> str:
    """Conditional edge: back to writer while unsupported (bounded), else continue."""
    if not state.get("supported", True) and state.get("writer_loops", 0) <= deps.max_writer_loops:
        return "writer"
    return "done"
