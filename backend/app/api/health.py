from fastapi import APIRouter

from backend.app.config import get_settings
from backend.app.connectivity import run_checks
from backend.app.schemas.health import HealthResponse

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(status="ok", version=settings.app_version)


@router.get("/health/deps")
async def health_deps() -> dict:
    """Probe every backing service. `status` is ok only when all are reachable."""
    checks = await run_checks(get_settings())
    return {
        "status": "ok" if all(c.ok for c in checks) else "degraded",
        "checks": [c.to_dict() for c in checks],
    }
