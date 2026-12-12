from fastapi import APIRouter, Request

from app.core.config import APP_VERSION
from app.database.session import check_database
from app.schemas.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health(request: Request) -> HealthResponse:
    """Liveness check. Reports database status without failing the request,
    so the frontend can show *which* part is down."""
    return HealthResponse(
        version=APP_VERSION,
        environment=request.app.state.settings.app_env,
        database=await check_database(request.app.state.engine),
    )
