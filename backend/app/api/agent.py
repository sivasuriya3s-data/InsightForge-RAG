"""Agentic query endpoints: SSE stream of graph progress, and resume for human approval."""

import json
import logging
import uuid
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from langgraph.types import Command
from sse_starlette.sse import EventSourceResponse

from backend.app.deps import get_mcp_client
from backend.app.schemas.query import QueryRequest, ResumeRequest
from backend.tools.mcp_client import MCPToolClient

log = logging.getLogger(__name__)
router = APIRouter()


def get_graph(request: Request):
    graph = getattr(request.app.state, "graph", None)
    if graph is None:
        raise HTTPException(503, "Agent graph is not initialised")
    return graph


def _event(name: str, data: dict[str, Any]) -> dict[str, str]:
    return {"event": name, "data": json.dumps(data, default=str)}


async def stream_graph(graph, graph_input: Any, thread_id: str) -> AsyncIterator[dict[str, str]]:
    """Yield SSE events: thread, node (progress), interrupt (approval needed), answer, error."""
    config = {"configurable": {"thread_id": thread_id}}
    yield _event("thread", {"thread_id": thread_id})
    try:
        async for chunk in graph.astream(graph_input, config, stream_mode="updates"):
            for node, update in chunk.items():
                if node == "__interrupt__":
                    value = update[0].value if update else {}
                    yield _event("interrupt", {"thread_id": thread_id, **value})
                else:
                    yield _event("node", {"node": node})
        state = await graph.aget_state(config)
        if not state.next:  # finished (not paused on an interrupt)
            v = state.values
            yield _event(
                "answer",
                {
                    "thread_id": thread_id,
                    "answer": v.get("answer", ""),
                    "citations": v.get("citations", []),
                    "route": v.get("route"),
                },
            )
    except Exception:  # noqa: BLE001 - surfaced to the client as an event
        log.exception("agent run failed")
        yield _event("error", {"message": "The agent run failed. See server logs."})


@router.post("/query")
async def query(req: QueryRequest, graph=Depends(get_graph)) -> EventSourceResponse:
    thread_id = req.thread_id or str(uuid.uuid4())
    graph_input = {"question": req.question, "require_approval": req.require_approval}
    return EventSourceResponse(stream_graph(graph, graph_input, thread_id))


@router.post("/query/{thread_id}/resume")
async def resume(
    thread_id: str, req: ResumeRequest, graph=Depends(get_graph)
) -> EventSourceResponse:
    config = {"configurable": {"thread_id": thread_id}}
    state = await graph.aget_state(config)
    if not state.next:
        raise HTTPException(409, "Thread has no pending approval")
    cmd = Command(resume={"approved": req.approved, "feedback": req.feedback})
    return EventSourceResponse(stream_graph(graph, cmd, thread_id))


@router.get("/mcp/tools")
async def mcp_tools(client: MCPToolClient = Depends(get_mcp_client)) -> list[dict[str, Any]]:
    return await client.list_tools()
