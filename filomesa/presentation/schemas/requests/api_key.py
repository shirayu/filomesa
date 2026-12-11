"""API Key request schemas."""

from datetime import datetime

from pydantic import BaseModel, Field

from filomesa.domain.constants import ApiKeySettings
from filomesa.infrastructure.database.models import UserRole


class ApiKeyCreateRequest(BaseModel):
    """API key creation request schema."""

    name: str = Field(
        min_length=ApiKeySettings.MIN_NAME_LENGTH,
        max_length=ApiKeySettings.MAX_NAME_LENGTH,
        description="Human-readable name for the API key",
    )
    scope: UserRole = Field(description="User role as scope (user, admin)")
    expires_at: datetime | None = Field(default=None, description="Optional expiration date")
