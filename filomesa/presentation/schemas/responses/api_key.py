"""API Key response schemas."""

from pydantic import BaseModel, Field

from filomesa.domain.auth.models import ApiKeyInfo
from filomesa.domain.value_objects.identifiers import ApiKeyId
from filomesa.infrastructure.database.models import UserRole


class ApiKeyCreateResponse(BaseModel):
    """API key creation response schema."""

    api_key: str = Field(description="The API key (only shown once)")
    info: ApiKeyInfo


class ApiKeyListResponse(BaseModel):
    """API key list response schema."""

    api_keys: list[ApiKeyInfo]


class ApiKeyDeactivateResponse(BaseModel):
    """API key deactivation response schema."""

    message: str
    deactivated_key_id: ApiKeyId


class ApiKeyScopesResponse(BaseModel):
    """API key scopes response schema."""

    scopes: list[UserRole] = Field(description="Available API key scopes")
