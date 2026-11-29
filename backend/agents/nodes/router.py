from backend.agents import prompts
from backend.agents.deps import AgentDeps
from backend.agents.state import ROUTES, AgentState


def router_node(state: AgentState, deps: AgentDeps) -> dict:
    reply = deps.llm.invoke(
        prompts.ROUTER, state["question"], max_tokens=prompts.MAX_TOKENS["router"]
    ).strip().lower()
    route = next((r for r in ROUTES if r in reply), "simple_qa")
    return {"route": route}
