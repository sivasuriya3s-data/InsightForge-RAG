"""Prometheus metrics. Importing this module has no side effects beyond registering collectors."""

import time
from collections.abc import Callable
from typing import Any

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

_LATENCY_BUCKETS = (0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, 120)

HTTP_REQUESTS = Counter(
    "insightforge_http_requests_total", "HTTP requests", ["method", "route", "status"]
)
HTTP_SECONDS = Histogram(
    "insightforge_http_request_seconds", "HTTP request duration", ["method", "route"],
    buckets=_LATENCY_BUCKETS,
)
NODE_SECONDS = Histogram(
    "insightforge_agent_node_seconds", "Agent graph node duration", ["node"],
    buckets=_LATENCY_BUCKETS,
)
LLM_CALLS = Counter("insightforge_llm_calls_total", "LLM calls", ["status"])
LLM_SECONDS = Histogram(
    "insightforge_llm_call_seconds", "LLM call duration", buckets=_LATENCY_BUCKETS
)
CACHE_LOOKUPS = Counter("insightforge_cache_lookups_total", "Semantic cache lookups", ["result"])
GUARD_EVENTS = Counter(
    "insightforge_guardrail_events_total", "Guardrail events", ["kind"]
)  # kinds: query_injection_blocked, chunk_injection_dropped, chunk_pii_masked
INGEST_CHUNKS = Counter("insightforge_ingested_chunks_total", "Chunks indexed")


def render() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST


def timed_node(name: str, fn: Callable[[Any], Any]) -> Callable[[Any], Any]:
    """Wrap a graph node so its duration is recorded (also when it raises or interrupts)."""

    def wrapper(state: Any) -> Any:
        start = time.perf_counter()
        try:
            return fn(state)
        finally:
            NODE_SECONDS.labels(name).observe(time.perf_counter() - start)

    wrapper.__name__ = name
    return wrapper


class MetricsMiddleware:
    """Pure ASGI middleware (BaseHTTPMiddleware would buffer SSE streams)."""

    def __init__(self, app: Any):
        self.app = app

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        start = time.perf_counter()
        status = 500

        async def send_wrapper(message: dict) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            route = getattr(scope.get("route"), "path", None) or "unmatched"
            if route != "/metrics":
                method = scope["method"]
                HTTP_REQUESTS.labels(method, route, str(status)).inc()
                HTTP_SECONDS.labels(method, route).observe(time.perf_counter() - start)
