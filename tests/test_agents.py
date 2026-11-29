import pytest
from langgraph.checkpoint.memory import MemorySaver

from backend.agents.deps import AgentDeps
from backend.agents.graph import build_graph
from backend.agents.nodes.critic import UNVERIFIED_NOTE, after_critic, critic_node
from backend.agents.nodes.grader import after_grader, bump_retry_node, grader_node
from backend.agents.nodes.retriever import retriever_node
from backend.agents.nodes.rewriter import rewriter_node
from backend.agents.nodes.router import router_node
from backend.agents.nodes.web import web_search_node
from backend.agents.nodes.writer import writer_node
from backend.retrieval.models import RetrievedChunk
from backend.retrieval.reranker import NoopReranker
from tests.fakes import ScriptedLLM

ROUTER, MULTI, DECOMP, RETRY = "You route", "Rewrite the question", "Decompose", "NEW and"
GRADER, WRITER, CRITIC = "You grade retrieval", "answer questions using ONLY", "strict fact-checker"


def chunk(i: int, text: str = "Revenue grew 12% in 2025.") -> RetrievedChunk:
    return RetrievedChunk(text, "d1", "report.pdf", i, page_start=3, page_end=3, section="Results")


class FakeRetriever:
    def __init__(self, by_query: dict[str, list[RetrievedChunk]] | None = None, default=None):
        self.by_query = by_query or {}
        self.default = default or []
        self.queries: list[str] = []

    def search(self, query: str, limit: int = 20) -> list[RetrievedChunk]:
        self.queries.append(query)
        return self.by_query.get(query, self.default)[:limit]


class FakeWeb:
    def __init__(self, hits=None):
        self.hits = hits or []
        self.calls = 0

    def search(self, query: str, n: int = 5):
        self.calls += 1
        return self.hits


def make_deps(llm, retriever=None, web=None, **kw) -> AgentDeps:
    return AgentDeps(
        llm=llm,
        retriever=retriever or FakeRetriever(default=[chunk(0)]),
        reranker=NoopReranker(),
        web=web or FakeWeb(),
        **kw,
    )


# ---------- node unit tests ----------
@pytest.mark.parametrize(
    "reply,expected",
    [("simple_qa", "simple_qa"), ("Research.", "research"), ("sql", "sql"),
     ("out_of_scope", "out_of_scope"), ("garbage", "simple_qa")],
)
def test_router(reply, expected) -> None:
    deps = make_deps(ScriptedLLM({ROUTER: reply}))
    assert router_node({"question": "q"}, deps) == {"route": expected}


def test_rewriter_multi_includes_original_first_and_dedupes() -> None:
    deps = make_deps(ScriptedLLM({MULTI: '["q", "alt one", "alt two"]'}))
    out = rewriter_node({"question": "q", "route": "simple_qa"}, deps)
    assert out["queries"] == ["q", "alt one", "alt two"]


def test_rewriter_uses_decomposition_for_research() -> None:
    llm = ScriptedLLM({DECOMP: '["sub a", "sub b"]'})
    out = rewriter_node({"question": "q", "route": "research"}, make_deps(llm))
    assert out["queries"] == ["q", "sub a", "sub b"]


def test_rewriter_retry_prompt_and_bad_json_fallback() -> None:
    llm = ScriptedLLM({RETRY: "not json"})
    out = rewriter_node({"question": "q", "retries": 1, "queries": ["q"]}, make_deps(llm))
    assert out["queries"] == ["q"]
    assert "Failed queries" in llm.calls[0][1]


def test_retriever_merges_dedupes_and_reranks() -> None:
    r = FakeRetriever({"a": [chunk(0), chunk(1)], "b": [chunk(1), chunk(2)]})
    deps = make_deps(ScriptedLLM({}), r, top_k=3)
    out = retriever_node({"question": "q", "queries": ["a", "b"]}, deps)
    assert [d["chunk_index"] for d in out["docs"]] == [0, 1, 2]


def test_grader_yes_no_and_empty_short_circuit() -> None:
    docs = [chunk(0).to_dict()]
    yes = make_deps(ScriptedLLM({GRADER: '{"relevant": true}'}))
    no = make_deps(ScriptedLLM({GRADER: "nope"}))
    assert grader_node({"question": "q", "docs": docs}, yes) == {"relevant": True}
    assert grader_node({"question": "q", "docs": docs}, no) == {"relevant": False}
    empty = make_deps(ScriptedLLM({}))
    assert grader_node({"question": "q", "docs": []}, empty) == {"relevant": False}
    assert empty.llm.calls == []


def test_after_grader_corrective_loop_then_web_then_writer() -> None:
    deps = make_deps(ScriptedLLM({}))
    assert after_grader({"relevant": True}, deps) == "writer"
    assert after_grader({"relevant": False, "retries": 0}, deps) == "bump_retry"
    assert after_grader({"relevant": False, "retries": 1}, deps) == "bump_retry"
    assert after_grader({"relevant": False, "retries": 2}, deps) == "web_search"
    assert after_grader({"relevant": False, "retries": 2, "web_used": True}, deps) == "writer"
    assert bump_retry_node({"retries": 1}, deps) == {"retries": 2}


def test_web_node_appends_docs() -> None:
    web = FakeWeb([RetrievedChunk("t", "web:u", "http://u", 0, kind="web")])
    out = web_search_node({"question": "q", "docs": [chunk(0).to_dict()]}, make_deps(None, web=web))
    assert len(out["docs"]) == 2 and out["web_used"] is True


def test_writer_extracts_only_valid_citations() -> None:
    llm = ScriptedLLM({WRITER: "Revenue grew [1]. Bogus [9]."})
    out = writer_node({"question": "q", "docs": [chunk(0).to_dict()]}, make_deps(llm))
    assert [c["n"] for c in out["citations"]] == [1]
    assert out["citations"][0]["page_start"] == 3
    assert out["writer_loops"] == 1


def test_writer_without_sources_does_not_call_llm() -> None:
    deps = make_deps(ScriptedLLM({}))
    out = writer_node({"question": "q", "docs": []}, deps)
    assert "couldn't find" in out["answer"] and deps.llm.calls == []


def test_writer_includes_critique_on_revision() -> None:
    llm = ScriptedLLM({WRITER: "fixed [1]"})
    state = {"question": "q", "docs": [chunk(0).to_dict()], "supported": False,
             "critique": "- invented number"}
    writer_node(state, make_deps(llm))
    assert "invented number" in llm.calls[0][0]


def test_critic_supported_and_unsupported() -> None:
    state = {"docs": [chunk(0).to_dict()], "answer": "a [1]", "writer_loops": 1}
    ok = critic_node(state, make_deps(ScriptedLLM({CRITIC: '{"supported": true}'})))
    assert ok["supported"] is True
    bad_llm = ScriptedLLM({CRITIC: '{"supported": false, "unsupported_claims": ["x"]}'})
    bad = critic_node(state, make_deps(bad_llm))
    assert bad["supported"] is False and "- x" in bad["critique"]
    assert critic_node(state, make_deps(ScriptedLLM({CRITIC: "???"})))["supported"] is True


def test_critic_appends_note_when_loops_exhausted() -> None:
    deps = make_deps(ScriptedLLM({CRITIC: '{"supported": false, "unsupported_claims": ["x"]}'}))
    state = {"docs": [chunk(0).to_dict()], "answer": "a", "writer_loops": 3}
    assert critic_node(state, deps)["answer"].endswith(UNVERIFIED_NOTE)
    assert after_critic({"supported": False, "writer_loops": 1}, deps) == "writer"
    assert after_critic({"supported": False, "writer_loops": 3}, deps) == "done"
    assert after_critic({"supported": True, "writer_loops": 1}, deps) == "done"


# ---------- graph integration tests (mocked LLM) ----------
def run(graph, question: str, **extra):
    cfg = {"configurable": {"thread_id": "t"}}
    return graph.invoke({"question": question, **extra}, cfg)


def test_graph_happy_path() -> None:
    llm = ScriptedLLM({
        ROUTER: "simple_qa", MULTI: '["alt"]', GRADER: '{"relevant": true}',
        WRITER: "Revenue grew 12% [1].", CRITIC: '{"supported": true}',
    })
    out = run(build_graph(make_deps(llm), MemorySaver()), "How much did revenue grow?")
    assert out["answer"] == "Revenue grew 12% [1]."
    assert out["citations"][0]["filename"] == "report.pdf"
    assert out.get("retries", 0) == 0 and not out.get("web_used")


def test_graph_out_of_scope_refuses_without_retrieval() -> None:
    retriever = FakeRetriever(default=[chunk(0)])
    llm = ScriptedLLM({ROUTER: "out_of_scope"})
    out = run(build_graph(make_deps(llm, retriever), MemorySaver()), "tell me a joke")
    assert "only help with questions" in out["answer"]
    assert retriever.queries == []


def test_graph_corrective_retries_max_two_then_web_fallback() -> None:
    web = FakeWeb([RetrievedChunk("Web fact", "web:u", "http://u", 0, kind="web")])
    llm = ScriptedLLM({
        ROUTER: "simple_qa", MULTI: '["alt"]', RETRY: '["other"]', GRADER: '{"relevant": false}',
        WRITER: "From the web [2].", CRITIC: '{"supported": true}',
    })
    out = run(build_graph(make_deps(llm, web=web), MemorySaver()), "obscure?")
    assert out["retries"] == 2  # exactly 2 corrective loops
    assert web.calls == 1 and out["web_used"] is True
    assert out["citations"][0]["filename"] == "http://u"
    assert sum(1 for s, _ in llm.calls if GRADER in s) == 3  # initial + 2 retries


def test_graph_critic_loops_back_to_writer_max_two() -> None:
    llm = ScriptedLLM({
        ROUTER: "simple_qa", MULTI: "[]", GRADER: '{"relevant": true}', WRITER: "claim [1]",
        CRITIC: '{"supported": false, "unsupported_claims": ["claim"]}',
    })
    out = run(build_graph(make_deps(llm), MemorySaver()), "q")
    writes = sum(1 for s, _ in llm.calls if WRITER in s)
    assert writes == 3  # first draft + 2 revisions
    assert out["answer"].endswith(UNVERIFIED_NOTE)


def test_graph_critic_recovers_after_one_revision() -> None:
    verdicts = iter(['{"supported": false, "unsupported_claims": ["x"]}', '{"supported": true}'])
    llm = ScriptedLLM({
        ROUTER: "research", DECOMP: '["sub"]', GRADER: '{"relevant": true}', WRITER: "ok [1]",
        CRITIC: lambda s, u: next(verdicts),
    })
    out = run(build_graph(make_deps(llm), MemorySaver()), "q")
    assert out["writer_loops"] == 2 and not out["answer"].endswith(UNVERIFIED_NOTE)


def test_every_agent_step_caps_its_output() -> None:
    """A thinking-style model must not be able to ramble: each LLM call carries a hard cap."""
    llm = ScriptedLLM({ROUTER: "simple_qa", MULTI: "[]", GRADER: '{"relevant": true}',
                       WRITER: "ok [1]", CRITIC: '{"supported": true}'})
    build_graph(make_deps(llm), MemorySaver()).invoke(
        {"question": "q"}, {"configurable": {"thread_id": "caps"}}
    )
    assert llm.caps and all(c is not None and c <= 700 for c in llm.caps), llm.caps
    assert llm.caps[0] <= 16  # the router only ever needs one label
