"""Provider management request schemas."""

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from filomesa.domain.constants import SystemConfigDefaults
from filomesa.domain.value_objects.identifiers import DurationSeconds, ProviderId
from filomesa.domain.value_objects.provider_constraints import (
    PROVIDER_NAME_MAX_LENGTH,
    PROVIDER_NAME_MIN_LENGTH,
    PROVIDER_TIMEOUT_SECONDS_MAX,
    PROVIDER_TIMEOUT_SECONDS_MIN,
)
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.domain.value_objects.provider_url import ProviderUrlViolation, find_provider_url_violation


def _provider_url_violation(value: str | None) -> ProviderUrlViolation | None:
    return find_provider_url_violation(value) if value is not None else None


class CreateProviderRequest(BaseModel):
    """Request schema for creating a provider configuration."""

    model_config = ConfigDict(extra="forbid")

    id: ProviderId = Field(description="Provider identifier")
    name: str = Field(
        min_length=PROVIDER_NAME_MIN_LENGTH,
        max_length=PROVIDER_NAME_MAX_LENGTH,
        description="Display name for the provider",
    )
    provider_type: ProviderType = Field(description="Provider implementation type")
    base_url: str = Field(description="Base URL for provider API")
    api_key: SecretStr | None = Field(default=None, description="Provider API key")
    timeout_seconds: DurationSeconds = Field(
        default=SystemConfigDefaults.LLM_PROVIDER_TIMEOUT,
        gt=PROVIDER_TIMEOUT_SECONDS_MIN - 1,
        le=PROVIDER_TIMEOUT_SECONDS_MAX,
        json_schema_extra={"minimum": PROVIDER_TIMEOUT_SECONDS_MIN},
        description="Request timeout_seconds in seconds",
    )
    model_management_url: str | None = Field(default=None, description="Optional model management endpoint")
    stream_first_token_timeout_seconds: DurationSeconds = Field(
        default=SystemConfigDefaults.LLM_PROVIDER_STREAM_FIRST_TOKEN_TIMEOUT,
        description="Timeout seconds until first streaming token",
    )
    stream_inter_chunk_timeout_seconds: DurationSeconds = Field(
        default=SystemConfigDefaults.LLM_PROVIDER_STREAM_INTER_CHUNK_TIMEOUT,
        description="Timeout seconds between streaming chunks",
    )
    stream_model_load_timeout_seconds: DurationSeconds = Field(
        default=SystemConfigDefaults.LLM_PROVIDER_STREAM_MODEL_LOAD_TIMEOUT,
        description="Timeout seconds while the requested model is loading",
    )
    is_active: bool = Field(default=True, description="Provider active status")

    @field_validator("base_url", "model_management_url")
    @classmethod
    def validate_urls(cls, value: str | None) -> str | None:
        """Apply the shared provider URL rule."""
        violation = _provider_url_violation(value)
        if violation is not None:
            raise ValueError(violation.value)
        return value


class UpdateProviderRequest(BaseModel):
    """Request schema for updating a provider configuration."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(
        default=None,
        min_length=PROVIDER_NAME_MIN_LENGTH,
        max_length=PROVIDER_NAME_MAX_LENGTH,
        description="Display name for the provider",
    )
    provider_type: ProviderType | None = Field(default=None, description="Provider implementation type")
    base_url: str | None = Field(default=None, description="Base URL for provider API")
    api_key: SecretStr | None = Field(default=None, description="Provider API key")
    timeout_seconds: DurationSeconds | None = Field(
        default=None,
        gt=PROVIDER_TIMEOUT_SECONDS_MIN - 1,
        le=PROVIDER_TIMEOUT_SECONDS_MAX,
        json_schema_extra={"minimum": PROVIDER_TIMEOUT_SECONDS_MIN},
        description="Request timeout_seconds in seconds",
    )
    model_management_url: str | None = Field(default=None, description="Optional model management endpoint")
    stream_first_token_timeout_seconds: DurationSeconds | None = Field(
        default=None, description="Timeout seconds until first streaming token"
    )
    stream_inter_chunk_timeout_seconds: DurationSeconds | None = Field(
        default=None, description="Timeout seconds between streaming chunks"
    )
    stream_model_load_timeout_seconds: DurationSeconds | None = Field(
        default=None, description="Timeout seconds while the requested model is loading"
    )
    is_active: bool | None = Field(default=None, description="Provider active status")

    @field_validator("base_url", "model_management_url")
    @classmethod
    def validate_urls(cls, value: str | None) -> str | None:
        """Apply the shared provider URL rule."""
        violation = _provider_url_violation(value)
        if violation is not None:
            raise ValueError(violation.value)
        return value


class ProviderDraftModelTestRequest(BaseModel):
    """Request schema for testing an unsaved provider draft."""

    model_config = ConfigDict(extra="forbid")

    provider_type: ProviderType = Field(description="Provider implementation type")
    base_url: str = Field(description="Base URL for provider API")
    api_key: SecretStr | None = Field(default=None, description="Temporary provider API key")
    timeout_seconds: DurationSeconds = Field(
        default=SystemConfigDefaults.LLM_PROVIDER_TIMEOUT,
        description="Request and draft-test deadline in seconds",
    )
    model_management_url: str | None = Field(default=None, description="Optional model management endpoint")
    stream_model_load_timeout_seconds: DurationSeconds = Field(
        default=SystemConfigDefaults.LLM_PROVIDER_STREAM_MODEL_LOAD_TIMEOUT,
        description="Timeout seconds while the requested model is loading",
    )
    provider_id: ProviderId | None = Field(default=None, description="Existing provider identifier for edit tests")

    @field_validator("base_url", "model_management_url")
    @classmethod
    def validate_urls(cls, value: str | None) -> str | None:
        """Apply the shared provider URL rule."""
        violation = _provider_url_violation(value)
        if violation is not None:
            raise ValueError(violation.value)
        return value
