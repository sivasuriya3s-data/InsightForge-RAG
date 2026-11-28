"""Human-in-the-loop gate: long reports pause with interrupt() until a human approves."""

from langgraph.types import interrupt

from backend.agents.deps import AgentDeps
from backend.agents.state import AgentState


def needs_approval(state: AgentState, deps: AgentDeps) -> bool:
    if state.get("require_approval"):
        return True
    long_report = len(state.get("answer", "").split()) >= deps.long_report_words
    return state.get("route") == "research" and long_report


def approval_node(state: AgentState, deps: AgentDeps) -> dict:
    # NOTE: LangGraph re-executes this node from the top on resume, so keep it side-effect free.
    if not needs_approval(state, deps):
        return {"approved": True}
    decision = interrupt(
        {
            "type": "approval_required",
            "answer": state.get("answer", ""),
            "citations": state.get("citations", []),
        }
    )
    if isinstance(decision, dict) and decision.get("approved"):
        return {"approved": True}
    feedback = decision.get("feedback", "") if isinstance(decision, dict) else ""
    return {
        "approved": False,
        "supported": False,  # makes the writer treat `critique` as revision instructions
        "critique": f"- Reviewer feedback: {feedback or 'please revise the report'}",
        "approval_rounds": state.get("approval_rounds", 0) + 1,
        "writer_loops": 0,  # fresh writer/critic budget for the revision
    }


def after_approval(state: AgentState, deps: AgentDeps) -> str:
    if state.get("approved", True):
        return "done"
    return "writer" if state.get("approval_rounds", 0) <= deps.max_approval_rounds else "done"
