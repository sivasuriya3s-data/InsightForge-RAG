"""LangGraph assembly: router, rewriter, retriever, grader (retry/web), writer, critic."""

from functools import partial

from langgraph.graph import END, START, StateGraph

from backend.agents.deps import AgentDeps
from backend.agents.nodes.critic import after_critic, critic_node
from backend.agents.nodes.grader import after_grader, bump_retry_node, grader_node
from backend.agents.nodes.refuse import refuse_node
from backend.agents.nodes.retriever import retriever_node
from backend.agents.nodes.rewriter import rewriter_node
from backend.agents.nodes.router import router_node
from backend.agents.nodes.web import web_search_node
from backend.agents.nodes.writer import writer_node
from backend.agents.state import AgentState


def _route(state: AgentState) -> str:
    return "refuse" if state.get("route") == "out_of_scope" else "rewriter"


def build_graph(deps: AgentDeps, checkpointer=None):
    g = StateGraph(AgentState)
    g.add_node("router", partial(router_node, deps=deps))
    g.add_node("rewriter", partial(rewriter_node, deps=deps))
    g.add_node("retriever", partial(retriever_node, deps=deps))
    g.add_node("grader", partial(grader_node, deps=deps))
    g.add_node("bump_retry", partial(bump_retry_node, deps=deps))
    g.add_node("web_search", partial(web_search_node, deps=deps))
    g.add_node("writer", partial(writer_node, deps=deps))
    g.add_node("critic", partial(critic_node, deps=deps))
    g.add_node("refuse", partial(refuse_node, deps=deps))

    g.add_edge(START, "router")
    g.add_conditional_edges("router", _route, {"rewriter": "rewriter", "refuse": "refuse"})
    g.add_edge("rewriter", "retriever")
    g.add_edge("retriever", "grader")
    g.add_conditional_edges(
        "grader",
        partial(after_grader, deps=deps),
        {"writer": "writer", "bump_retry": "bump_retry", "web_search": "web_search"},
    )
    g.add_edge("bump_retry", "rewriter")
    g.add_edge("web_search", "writer")
    g.add_edge("writer", "critic")
    g.add_conditional_edges(
        "critic", partial(after_critic, deps=deps), {"writer": "writer", "done": END}
    )
    g.add_edge("refuse", END)
    return g.compile(checkpointer=checkpointer)
