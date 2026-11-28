from fastapi import FastAPI

from backend.app.api import health, ingest
from backend.app.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version=settings.app_version)
    app.include_router(health.router)
    app.include_router(ingest.router)
    return app


app = create_app()
