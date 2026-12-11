"""Status API response schemas."""

from datetime import datetime

from pydantic import BaseModel, Field


class DatabaseStatus(BaseModel):
    """Database status information."""

    connected: bool = Field(description="Whether a runtime-role-bound read-only query succeeded.")
    health: str


class StorageStatus(BaseModel):
    """Storage backend status information."""

    connected: bool = Field(
        description="Whether a bucket HEAD request succeeded. It does not imply that writes or deletes are possible."
    )
    health: str


class StatusResponse(BaseModel):
    """System status response."""

    status: str
    database: DatabaseStatus
    storage: StorageStatus
    timestamp: datetime
