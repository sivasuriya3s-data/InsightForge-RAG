import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from langgraph.checkpoint.memory import MemorySaver

from backend.agents.checkpoint import postgres_checkpointer
from backend.agents.graph import build_graph
from backend.app.api import agent, health, ingest, metrics, query
from backend.app.config import get_settings
from backend.app.deps import make_agent_deps
from backend.app.warmup import warmup_models
from backend.observability.metrics import MetricsMiddleware


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    deps = make_agent_deps()
    if settings.warmup_models:  # keep a reference so the task isn't garbage-collected
        app.state.warmup_task = asyncio.create_task(run_in_threadpool(warmup_models))
    if settings.checkpointer == "memory":
        app.state.graph = build_graph(deps, MemorySaver())
        yield
    else:
        async with postgres_checkpointer(settings.postgres_dsn) as saver:
            app.state.graph = build_graph(deps, saver)
            yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan)
    origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    app.add_middleware(MetricsMiddleware)
    app.include_router(health.router)
    app.include_router(metrics.router)
    app.include_router(ingest.router)
    app.include_router(query.router)
    app.include_router(agent.router)
    return app


app = create_app()
