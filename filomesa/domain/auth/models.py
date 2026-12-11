"""Authentication domain models."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from filomesa.domain.value_objects.identifiers import ApiKeyId, UserId
from filomesa.domain.value_objects.user_role import UserRole


class AuthBaseModel(BaseModel):
    """Base model for authentication domain models."""

    model_config = ConfigDict(frozen=True)


class UserInfo(AuthBaseModel):
    """User information domain model."""

    id: UserId | None = Field(default=None, description="User unique identifier")
    username: str
    email: EmailStr | None = Field(default=None, description="User email address")
    role: UserRole
    is_active: bool


class ApiKeyInfo(AuthBaseModel):
    """API key information domain model."""

    id: ApiKeyId
    name: str
    scope: UserRole
    is_active: bool
    last_used_at: datetime | None
    expires_at: datetime | None
    created_at: datetime
    created_by: UserId
    created_by_username: str | None = None


class CreateApiKeyRequest(AuthBaseModel):
    """Request model for creating API key."""

    name: str
    scope: UserRole
    expires_at: datetime | None = None


class CreateApiKeyResponse(AuthBaseModel):
    """Response model for creating API key."""

    api_key: str  # The actual key (only shown once)
    info: ApiKeyInfo


class ApiKeyValidationResult(AuthBaseModel):
    """Result of API key validation."""

    user_id: UserId
    scope: UserRole
    is_valid: bool
