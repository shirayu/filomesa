"""Health check endpoint for infrastructure monitoring."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from filomesa.presentation.constants import APIRoute, APITag
from filomesa.presentation.schemas.responses.health import HealthResponse, ReadyResponse

router = APIRouter(tags=[APITag.HEALTH])


@router.get(APIRoute.HEALTH, response_model=HealthResponse)
async def get_health() -> HealthResponse:
    """Unauthenticated liveness probe. Returns 200 as long as the process is running."""
    return HealthResponse(status="ok")


@router.get(APIRoute.READY, response_model=ReadyResponse)
async def get_ready(request: Request) -> JSONResponse:
    """Expose normal-server admission separately from process liveness."""
    is_ready = getattr(request.app.state, "runtime_ready", False) is True
    return JSONResponse(
        status_code=200 if is_ready else 503,
        content=ReadyResponse().model_dump(mode="json"),
        headers={"Cache-Control": "no-store"},
    )
