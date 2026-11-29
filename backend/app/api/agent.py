"""Agentic query endpoints: SSE stream of graph progress, and resume for human approval."""

import json
import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from langgraph.types import Command
from sse_starlette.sse import EventSourceResponse

from backend.app.cache import SemanticCache
from backend.app.config import get_settings
from backend.app.deps import get_cache, get_guardrails, get_limiter, get_mcp_client
from backend.app.limits import RunLimiter
from backend.app.schemas.query import QueryRequest, ResumeRequest
from backend.guardrails.service import Guardrails, PromptInjectionDetected
from backend.tools.mcp_client import MCPToolClient

log = logging.getLogger(__name__)
router = APIRouter()


def get_graph(request: Request):
    graph = getattr(request.app.state, "graph", None)
    if graph is None:
        raise HTTPException(503, "Agent graph is not initialised")
    return graph


def friendly_error(exc: BaseException) -> str:
    """Turn the failures users actually hit into a message that says what to do next."""
    model = get_settings().ollama_model
    name = type(exc).__name__
    cause = exc.__cause__ or exc.__context__
    if name == "ResponseError" and getattr(exc, "status_code", None) == 404:
        return (
            f"The language model '{model}' isn't available yet. "
            f"Pull it with: docker compose exec ollama ollama pull {model}"
        )
    if "Timeout" in name or isinstance(exc, TimeoutError):
        return (
            "The language model took too long to respond. The machine may be out of memory or "
            "busy; try again, or use a smaller model."
        )
    if isinstance(exc, ConnectionError) or "Connect" in name or (
        cause is not None and "Connect" in type(cause).__name__
    ):
        return (
            "Can't reach the language model service. "
            "Check that Ollama is running (see the status pill)."
        )
    return f"The agent run failed ({name}). The server log has the details."


BUSY = (
    "Another question is still being answered. Wait for it to finish, then ask again. "
    "(The local model handles one question at a time.)"
)


async def _released(events: AsyncIterator[dict[str, str]], limiter: RunLimiter):
    """Free the run slot when the stream ends for any reason, including client disconnect."""
    try:
        async for event in events:
            yield event
    finally:
        limiter.release()


def _event(name: str, data: dict[str, Any]) -> dict[str, str]:
    return {"event": name, "data": json.dumps(data, default=str)}


async def stream_graph(
    graph,
    graph_input: Any,
    thread_id: str,
    on_answer: Callable[[dict], Awaitable[None]] | None = None,
) -> AsyncIterator[dict[str, str]]:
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
            payload = {
                "answer": v.get("answer", ""),
                "citations": v.get("citations", []),
                "route": v.get("route"),
            }
            if on_answer:
                await on_answer(payload)
            yield _event("answer", {"thread_id": thread_id, **payload})
    except Exception as exc:  # noqa: BLE001 - surfaced to the client as an event
        log.exception("agent run failed")
        yield _event("error", {"message": friendly_error(exc)})


@router.post("/query")
async def query(
    req: QueryRequest,
    graph=Depends(get_graph),
    guard: Guardrails = Depends(get_guardrails),
    cache: SemanticCache = Depends(get_cache),
    limiter: RunLimiter = Depends(get_limiter),
) -> EventSourceResponse:
    try:
        guarded = await run_in_threadpool(guard.check_query, req.question)
    except PromptInjectionDetected as exc:
        raise HTTPException(400, str(exc)) from exc
    question = guarded.text  # PII-masked; this is also all the cache and the LLM ever see
    thread_id = req.thread_id or str(uuid.uuid4())

    if not req.require_approval:
        hit = await run_in_threadpool(cache.get, question)
        if hit:

            async def cached() -> AsyncIterator[dict[str, str]]:
                yield _event("thread", {"thread_id": thread_id})
                yield _event("cache_hit", {"similarity": hit.get("cache_similarity")})
                yield _event("answer", {"thread_id": thread_id, **hit})

            return EventSourceResponse(cached())

    async def remember(payload: dict) -> None:
        if payload["answer"] and payload["citations"] and not req.require_approval:
            await run_in_threadpool(cache.put, question, payload)  # only grounded answers

    if not limiter.try_acquire():
        raise HTTPException(429, BUSY)
    graph_input = {"question": question, "require_approval": req.require_approval}
    stream = stream_graph(graph, graph_input, thread_id, remember)
    return EventSourceResponse(_released(stream, limiter))


@router.post("/query/{thread_id}/resume")
async def resume(
    thread_id: str,
    req: ResumeRequest,
    graph=Depends(get_graph),
    limiter: RunLimiter = Depends(get_limiter),
) -> EventSourceResponse:
    config = {"configurable": {"thread_id": thread_id}}
    state = await graph.aget_state(config)
    if not state.next:
        raise HTTPException(409, "Thread has no pending approval")
    if not limiter.try_acquire():
        raise HTTPException(429, BUSY)
    cmd = Command(resume={"approved": req.approved, "feedback": req.feedback})
    return EventSourceResponse(_released(stream_graph(graph, cmd, thread_id), limiter))


@router.get("/mcp/tools")
async def mcp_tools(client: MCPToolClient = Depends(get_mcp_client)) -> list[dict[str, Any]]:
    return await client.list_tools()
