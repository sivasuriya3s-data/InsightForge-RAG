import json

import httpx
import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session

from backend.agents.graph import build_graph
from backend.agents.nodes.approval import after_approval, needs_approval
from backend.app.api.agent import get_graph
from backend.app.deps import get_mcp_client
from backend.app.main import app
from backend.tools.mcp_client import MCPServerConfig, MCPToolClient
from tests.fakes import ScriptedLLM
from tests.test_agents import CRITIC, DECOMP, GRADER, ROUTER, WRITER, make_deps

LONG = " ".join(["word"] * 300) + " [1]"


def research_llm(writer="short [1]"):
    return ScriptedLLM({
        ROUTER: "research", DECOMP: '["sub"]', GRADER: '{"relevant": true}',
        WRITER: writer, CRITIC: '{"supported": true}',
    })


def cfg(t: str):
    return {"configurable": {"thread_id": t}}


def test_needs_approval_rules() -> None:
    deps = make_deps(ScriptedLLM({}))
    assert needs_approval({"route": "research", "answer": LONG}, deps)
    assert not needs_approval({"route": "research", "answer": "short"}, deps)
    assert not needs_approval({"route": "simple_qa", "answer": LONG}, deps)
    assert needs_approval({"route": "simple_qa", "answer": "x", "require_approval": True}, deps)
    assert after_approval({"approved": True}, deps) == "done"
    assert after_approval({"approved": False, "approval_rounds": 1}, deps) == "writer"
    assert after_approval({"approved": False, "approval_rounds": 3}, deps) == "done"


def test_short_answer_skips_approval() -> None:
    g = build_graph(make_deps(research_llm()), MemorySaver())
    out = g.invoke({"question": "q"}, cfg("a"))
    assert "__interrupt__" not in out and out["approved"] is True


def test_long_report_pauses_then_resumes_on_approval() -> None:
    g = build_graph(make_deps(research_llm(LONG)), MemorySaver())
    out = g.invoke({"question": "q"}, cfg("b"))
    assert out["__interrupt__"][0].value["type"] == "approval_required"
    assert g.get_state(cfg("b")).next == ("approval",)
    done = g.invoke(Command(resume={"approved": True}), cfg("b"))
    assert done["approved"] is True and g.get_state(cfg("b")).next == ()


def test_rejection_sends_feedback_to_writer_and_pauses_again() -> None:
    llm = research_llm(LONG)
    g = build_graph(make_deps(llm), MemorySaver())
    g.invoke({"question": "q"}, cfg("c"))
    out = g.invoke(Command(resume={"approved": False, "feedback": "add risks"}), cfg("c"))
    assert "__interrupt__" in out  # revised report awaits approval again
    revision_prompts = [s for s, _ in llm.calls if WRITER in s and "add risks" in s]
    assert len(revision_prompts) == 1


def test_rejections_are_bounded() -> None:
    g = build_graph(make_deps(research_llm(LONG), max_approval_rounds=1), MemorySaver())
    out = g.invoke({"question": "q"}, cfg("d"))
    for _ in range(2):
        out = g.invoke(Command(resume={"approved": False, "feedback": "no"}), cfg("d"))
    assert "__interrupt__" not in out and g.get_state(cfg("d")).next == ()


# ---------------- MCP ----------------
def _server() -> FastMCP:
    mcp = FastMCP("test")

    @mcp.tool()
    def add(a: int, b: int) -> str:
        """Add two numbers."""
        return str(a + b)

    @mcp.tool()
    def boom() -> str:
        """Always fails."""
        raise ValueError("kaboom")

    return mcp


def _client() -> MCPToolClient:
    server = _server()

    def factory(_name: str):
        return create_connected_server_and_client_session(server._mcp_server)

    return MCPToolClient({"calc": MCPServerConfig(command="unused")}, session_factory=factory)


async def test_mcp_list_and_call_tools() -> None:
    client = _client()
    tools = {t["name"]: t for t in await client.list_tools()}
    assert {"add", "boom"} <= tools.keys()
    assert tools["add"]["server"] == "calc" and "Add" in tools["add"]["description"]
    assert await client.call_tool("calc", "add", {"a": 2, "b": 3}) == "5"
    with pytest.raises(RuntimeError, match="kaboom"):
        await client.call_tool("calc", "boom", {})
    with pytest.raises(KeyError):
        await client.call_tool("nope", "add", {})


# ---------------- SSE API ----------------
def parse_sse(text: str) -> list[tuple[str, dict]]:
    events = []
    for block in text.replace("\r\n", "\n").strip().split("\n\n"):
        name, data = "message", ""
        for line in block.split("\n"):
            if line.startswith("event:"):
                name = line[6:].strip()
            elif line.startswith("data:"):
                data += line[5:].strip()
        if data:
            events.append((name, json.loads(data)))
    return events


async def post(path: str, body: dict) -> list[tuple[str, dict]]:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        resp = await c.post(path, json=body)
    assert resp.status_code == 200, resp.text
    return parse_sse(resp.text)


@pytest.fixture
def graph_override():
    def set_graph(llm):
        g = build_graph(make_deps(llm), MemorySaver())
        app.dependency_overrides[get_graph] = lambda: g

    yield set_graph
    app.dependency_overrides.clear()


async def test_query_streams_nodes_then_answer(graph_override) -> None:
    graph_override(research_llm("Revenue grew [1]."))
    events = await post("/query", {"question": "q", "thread_id": "T1"})
    names = [e for e, _ in events]
    assert names[0] == "thread" and names[-1] == "answer"
    nodes = [d["node"] for e, d in events if e == "node"]
    assert nodes[0] == "router" and "writer" in nodes and "critic" in nodes
    answer = events[-1][1]
    assert answer["answer"] == "Revenue grew [1]." and answer["citations"][0]["n"] == 1


async def test_query_interrupt_and_resume(graph_override) -> None:
    graph_override(research_llm(LONG))
    first = await post("/query", {"question": "q", "thread_id": "T2"})
    assert first[-1][0] == "interrupt" and first[-1][1]["type"] == "approval_required"
    assert "answer" not in [e for e, _ in first]
    second = await post("/query/T2/resume", {"approved": True})
    assert second[-1][0] == "answer"


async def test_resume_without_pending_interrupt_is_409(graph_override) -> None:
    graph_override(research_llm("short [1]"))
    await post("/query", {"question": "q", "thread_id": "T3"})
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        resp = await c.post("/query/T3/resume", json={"approved": True})
    assert resp.status_code == 409


async def test_query_without_graph_is_503() -> None:
    app.state.graph = None
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        resp = await c.post("/query", json={"question": "q"})
    assert resp.status_code == 503


async def test_mcp_tools_endpoint() -> None:
    app.dependency_overrides[get_mcp_client] = _client
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://t"
        ) as c:
            resp = await c.get("/mcp/tools")
    finally:
        app.dependency_overrides.clear()
    assert resp.status_code == 200 and {t["name"] for t in resp.json()} >= {"add"}


# ---------------- admission control ----------------
def test_run_limiter_slots() -> None:
    from backend.app.limits import RunLimiter

    lim = RunLimiter(1)
    assert lim.try_acquire() and not lim.try_acquire()
    lim.release()
    assert lim.try_acquire() and lim.free == 0
    with pytest.raises(ValueError):
        RunLimiter(0)


async def test_second_question_is_refused_while_one_is_running(graph_override) -> None:
    from backend.app.deps import get_limiter
    from backend.app.limits import RunLimiter

    graph_override(research_llm("short [1]"))
    limiter = RunLimiter(1)
    app.dependency_overrides[get_limiter] = lambda: limiter
    assert limiter.try_acquire()  # simulate a run already in progress
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        busy = await c.post("/query", json={"question": "second question"})
    assert busy.status_code == 429 and "still being answered" in busy.json()["detail"]
    limiter.release()
    events = await post("/query", {"question": "second question", "thread_id": "L1"})
    assert events[-1][0] == "answer"
    assert limiter.free == 1  # the slot is released when the stream ends


def test_friendly_error_for_timeouts() -> None:
    from backend.app.api.agent import friendly_error

    class ReadTimeout(Exception):
        pass

    msg = friendly_error(ReadTimeout("timed out"))
    assert "took too long" in msg
    assert "took too long" in friendly_error(TimeoutError())
