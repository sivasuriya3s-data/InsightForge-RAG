from backend.agents import prompts
from backend.agents.deps import AgentDeps
from backend.agents.state import AgentState


def refuse_node(state: AgentState, deps: AgentDeps) -> dict:
    return {"answer": prompts.OUT_OF_SCOPE_REPLY, "citations": []}
