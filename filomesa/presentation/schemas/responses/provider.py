"""Provider management response schemas."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field, RootModel

from filomesa.domain.constants import SystemConfigDefaults
from filomesa.domain.value_objects.identifiers import DurationSeconds, ProviderId, ProviderModelId
from filomesa.domain.value_objects.llama_swap_config import LlamaSwapConfigReadback
from filomesa.domain.value_objects.llama_swap_version import LlamaSwapCompatibility
from filomesa.domain.value_objects.provider_draft_model_test import (
    ProviderDraftModelTestErrorCode,
    ProviderDraftModelTestStatus,
    ProviderDraftModelTestWarningCode,
)
from filomesa.domain.value_objects.provider_performance import ProviderPerformanceStats
from filomesa.domain.value_objects.provider_recommendation import LlamaSwapRecommendation
from filomesa.domain.value_objects.provider_type import ProviderType


class ProviderResponse(BaseModel):
    """Response schema for provider configuration."""

    id: ProviderId
    name: str
    provider_type: ProviderType
    base_url: str
    timeout_seconds: DurationSeconds = Field(default=SystemConfigDefaults.LLM_PROVIDER_TIMEOUT)
    model_management_url: str | None = None
    stream_first_token_timeout_seconds: DurationSeconds = Field(
        default=SystemConfigDefaults.LLM_PROVIDER_STREAM_FIRST_TOKEN_TIMEOUT
    )
    stream_inter_chunk_timeout_seconds: DurationSeconds = Field(
        default=SystemConfigDefaults.LLM_PROVIDER_STREAM_INTER_CHUNK_TIMEOUT
    )
    stream_model_load_timeout_seconds: DurationSeconds = Field(
        default=SystemConfigDefaults.LLM_PROVIDER_STREAM_MODEL_LOAD_TIMEOUT
    )
    is_active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ListProvidersResponse(BaseModel):
    """Response schema for listing providers."""

    providers: list[ProviderResponse]


class DeleteProviderResponse(BaseModel):
    """Response schema for deleting a provider."""

    success: bool


class ProviderRuntimeStatusResponse(BaseModel):
    """Response schema for a provider's runtime performance telemetry.

    `supported=false` means the provider has no performance capability.
    `supported=true, performance=null` means the capability exists but the
    current sample could not be fetched. Both are normal 200 OK outcomes.
    """

    provider_id: ProviderId
    supported: bool
    checked_at: datetime
    performance: ProviderPerformanceStats | None


class LlamaSwapConfigReadbackResponse(LlamaSwapConfigReadback):
    """Response schema for the narrow llama-swap configuration snapshot."""

    recommendation: LlamaSwapRecommendation


class ProviderDraftModel(BaseModel):
    """Minimal safe representation of one provider-local draft-test model."""

    id: ProviderModelId


class ProviderDraftModelTestSuccessStatus(StrEnum):
    """Single-value response tag for successful draft model probes."""

    SUCCESS = ProviderDraftModelTestStatus.SUCCESS.value


class ProviderDraftModelTestErrorStatus(StrEnum):
    """Single-value response tag for failed draft model probes."""

    ERROR = ProviderDraftModelTestStatus.ERROR.value


class ProviderDraftModelTestSuccessResponse(BaseModel):
    """Successful model-list probe response."""

    models: list[ProviderDraftModel]
    warnings: list[ProviderDraftModelTestWarningCode]
    model_test_status: ProviderDraftModelTestSuccessStatus
    model_test_error_code: None
    llama_swap_compatibility: LlamaSwapCompatibility | None


class ProviderDraftModelTestErrorResponse(BaseModel):
    """Failed model-list probe response with no partial catalog."""

    models: tuple[()]
    warnings: tuple[()]
    model_test_status: ProviderDraftModelTestErrorStatus
    model_test_error_code: ProviderDraftModelTestErrorCode
    llama_swap_compatibility: LlamaSwapCompatibility | None


class ProviderDraftModelTestResponse(
    RootModel[ProviderDraftModelTestSuccessResponse | ProviderDraftModelTestErrorResponse]
):
    """Discriminated response contract for one unsaved provider draft test."""
