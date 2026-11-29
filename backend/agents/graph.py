"""LangGraph assembly: router, rewriter, retriever, grader (retry/web), SQL, writer, critic,
human approval."""

from functools import partial

from langgraph.graph import END, START, StateGraph

from backend.agents.deps import AgentDeps
from backend.agents.nodes.approval import after_approval, approval_node
from backend.agents.nodes.critic import after_critic, critic_node
from backend.agents.nodes.grader import after_grader, bump_retry_node, grader_node
from backend.agents.nodes.refuse import refuse_node
from backend.agents.nodes.retriever import retriever_node
from backend.agents.nodes.rewriter import rewriter_node
from backend.agents.nodes.router import router_node
from backend.agents.nodes.sql_agent import after_sql, sql_agent_node
from backend.agents.nodes.web import web_search_node
from backend.agents.nodes.writer import writer_node
from backend.agents.state import AgentState
from backend.observability.metrics import timed_node


def _make_route(deps: AgentDeps):
    def _route(state: AgentState) -> str:
        route = state.get("route")
        if route == "out_of_scope":
            return "refuse"
        if route == "sql" and deps.sql is not None:
            return "sql_agent"
        return "rewriter"

    return _route


def build_graph(deps: AgentDeps, checkpointer=None):
    g = StateGraph(AgentState)

    def node(name, fn):
        g.add_node(name, timed_node(name, partial(fn, deps=deps)))

    node("router", router_node)
    node("rewriter", rewriter_node)
    node("retriever", retriever_node)
    node("grader", grader_node)
    node("bump_retry", bump_retry_node)
    node("web_search", web_search_node)
    node("writer", writer_node)
    node("critic", critic_node)
    node("refuse", refuse_node)
    node("sql_agent", sql_agent_node)
    node("approval", approval_node)

    g.add_edge(START, "router")
    g.add_conditional_edges(
        "router",
        _make_route(deps),
        {"rewriter": "rewriter", "refuse": "refuse", "sql_agent": "sql_agent"},
    )
    g.add_conditional_edges("sql_agent", after_sql, {"writer": "writer", "rewriter": "rewriter"})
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
        "critic", partial(after_critic, deps=deps), {"writer": "writer", "done": "approval"}
    )
    g.add_conditional_edges(
        "approval", partial(after_approval, deps=deps), {"writer": "writer", "done": END}
    )
    g.add_edge("refuse", END)
    return g.compile(checkpointer=checkpointer)
