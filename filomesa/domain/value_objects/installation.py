"""Durable installation lifecycle values."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class InstallationStatus(StrEnum):
    """Closed lifecycle vocabulary for one installation."""

    PENDING = "PENDING"
    COMPLETED = "COMPLETED"


class InstallationState(BaseModel):
    """Persisted installation state without infrastructure details."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: InstallationStatus
    completed_at: datetime | None = None
    created_at: datetime


__all__ = ["InstallationState", "InstallationStatus"]
