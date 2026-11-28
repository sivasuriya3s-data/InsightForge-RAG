from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from langgraph.checkpoint.memory import MemorySaver

from backend.agents.checkpoint import postgres_checkpointer
from backend.agents.graph import build_graph
from backend.app.api import agent, health, ingest, query
from backend.app.config import get_settings
from backend.app.deps import make_agent_deps


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    deps = make_agent_deps()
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
    app.include_router(health.router)
    app.include_router(ingest.router)
    app.include_router(query.router)
    app.include_router(agent.router)
    return app


app = create_app()
