"""Provider configuration domain entity."""

from datetime import datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, model_validator

from filomesa.domain.constants import SystemConfigDefaults
from filomesa.domain.value_objects.identifiers import DurationSeconds, ProviderId
from filomesa.domain.value_objects.model_identifier import (
    INTERNAL_DEFAULT_PROVIDER_ID,
    RESERVED_DEFAULT_PROVIDER_ID,
)

# Reserved IDs that users cannot use. The literal values are owned by
# model_identifier; this set is the single reserved-ID contract consumed by
# validation here and by the generated frontend contracts.
RESERVED_PROVIDER_IDS = frozenset({INTERNAL_DEFAULT_PROVIDER_ID, RESERVED_DEFAULT_PROVIDER_ID})


class ProviderConfig(BaseModel):
    """LLM provider configuration entity."""

    model_config = ConfigDict(extra="forbid")

    id: ProviderId
    name: str
    provider_type: str
    base_url: str
    timeout_seconds: DurationSeconds = SystemConfigDefaults.LLM_PROVIDER_TIMEOUT
    model_management_url: str | None = None
    stream_first_token_timeout_seconds: DurationSeconds = SystemConfigDefaults.LLM_PROVIDER_STREAM_FIRST_TOKEN_TIMEOUT
    stream_inter_chunk_timeout_seconds: DurationSeconds = SystemConfigDefaults.LLM_PROVIDER_STREAM_INTER_CHUNK_TIMEOUT
    stream_model_load_timeout_seconds: DurationSeconds = SystemConfigDefaults.LLM_PROVIDER_STREAM_MODEL_LOAD_TIMEOUT
    is_active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @model_validator(mode="after")
    def validate_stream_inter_chunk_timeout_seconds(self) -> ProviderConfig:
        if self.stream_inter_chunk_timeout_seconds > self.timeout_seconds:
            raise ValueError(
                f"stream_inter_chunk_timeout_seconds ({self.stream_inter_chunk_timeout_seconds}s) "
                f"must not exceed timeout_seconds ({self.timeout_seconds}s)"
            )
        return self

    def activate(self) -> Self:
        """Activate this provider configuration."""
        self.is_active = True
        return self

    def deactivate(self) -> Self:
        """Deactivate this provider configuration."""
        self.is_active = False
        return self

    @model_validator(mode="after")
    def validate_id_not_reserved(self) -> ProviderConfig:
        """Ensure provider ID is not a reserved word."""
        if self.id in RESERVED_PROVIDER_IDS:
            raise ValueError(f"Provider ID '{self.id}' is reserved")
        return self


__all__ = ["ProviderConfig", "RESERVED_PROVIDER_IDS"]
