"""Health check API response schema."""

from enum import StrEnum

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Health check response."""

    status: str


class ReadyStatus(StrEnum):
    """Closed readiness response vocabulary."""

    READY = "ready"


class ReadyResponse(BaseModel):
    """Fixed response body for the normal application's readiness probe."""

    status: ReadyStatus = ReadyStatus.READY
