"""Liveness-only route for the setup server."""

from fastapi import APIRouter

from filomesa.presentation.schemas.responses.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def get_setup_health() -> HealthResponse:
    """Return 200 while the setup process is alive."""
    return HealthResponse(status="ok")


__all__ = ["router"]
