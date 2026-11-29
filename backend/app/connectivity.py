"""Dependency connectivity probes behind GET /health/deps."""

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass

import httpx
import psycopg
from fastapi.concurrency import run_in_threadpool

from backend.app.config import Settings

TIMEOUT = 4.0


@dataclass
class CheckResult:
    name: str
    ok: bool
    latency_ms: int
    detail: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


Probe = Callable[[Settings], Awaitable[str]]


async def _http_get(url: str) -> httpx.Response:
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        resp = await client.get(url)
    return resp


async def check_postgres(s: Settings) -> str:
    def run() -> str:
        with psycopg.connect(s.postgres_dsn, connect_timeout=int(TIMEOUT)) as conn:
            conn.execute("SELECT 1")
        return "query ok"

    return await run_in_threadpool(run)


async def check_qdrant(s: Settings) -> str:
    resp = await _http_get(f"{s.qdrant_url.rstrip('/')}/collections")
    resp.raise_for_status()
    names = [c["name"] for c in resp.json().get("result", {}).get("collections", [])]
    detail = f"{len(names)} collection(s)"
    if s.qdrant_collection in names:
        detail += f", '{s.qdrant_collection}' present"
    return detail


async def check_valkey(s: Settings) -> str:
    def run() -> str:
        import valkey

        valkey.Valkey.from_url(s.valkey_url, socket_timeout=TIMEOUT).ping()
        return "PONG"

    return await run_in_threadpool(run)


async def check_ollama(s: Settings) -> str:
    resp = await _http_get(f"{s.ollama_base_url.rstrip('/')}/api/tags")
    resp.raise_for_status()
    models = [m.get("name", "") for m in resp.json().get("models", [])]
    want = s.ollama_model
    present = want in models or (":" not in want and f"{want}:latest" in models)
    if not present:
        raise RuntimeError(f"model '{want}' is not pulled (run: ollama pull {want})")
    return f"model '{want}' ready"


async def check_searxng(s: Settings) -> str:
    resp = await _http_get(f"{s.searxng_url.rstrip('/')}/")
    if resp.status_code >= 500:
        raise RuntimeError(f"HTTP {resp.status_code}")
    return "reachable"


async def check_langfuse(s: Settings) -> str:
    resp = await _http_get(f"{s.langfuse_host.rstrip('/')}/api/public/health")
    resp.raise_for_status()
    return "healthy"


PROBES: dict[str, Probe] = {
    "postgres": check_postgres,
    "qdrant": check_qdrant,
    "valkey": check_valkey,
    "ollama": check_ollama,
    "searxng": check_searxng,
    "langfuse": check_langfuse,
}


async def run_checks(
    settings: Settings, probes: dict[str, Probe] | None = None
) -> list[CheckResult]:
    async def one(name: str, probe: Probe) -> CheckResult:
        start = time.perf_counter()
        try:
            detail = await asyncio.wait_for(probe(settings), timeout=TIMEOUT + 1)
            ok = True
        except Exception as exc:  # noqa: BLE001 - any failure means "not connected"
            detail, ok = (str(exc) or type(exc).__name__), False
        return CheckResult(name, ok, int((time.perf_counter() - start) * 1000), detail)

    return list(await asyncio.gather(*(one(n, p) for n, p in (probes or PROBES).items())))
