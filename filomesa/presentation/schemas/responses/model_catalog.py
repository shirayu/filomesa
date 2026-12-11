"""Model catalog and lifecycle response schemas."""

from typing import Annotated

from openai.types import Model as OpenAIModel
from pydantic import BaseModel, BeforeValidator, Field

from filomesa.domain.value_objects.chat_params import RecommendedChatParams
from filomesa.domain.value_objects.identifiers import (
    ByteSize,
    DurationMilliseconds,
    ModelAnnotationKey,
    ModelMatchKey,
    ProviderId,
    TokenCount,
    WireModelId,
)
from filomesa.domain.value_objects.model_availability import ModelAvailability
from filomesa.domain.value_objects.model_metadata import (
    ContextWindowSource,
    InputLimitSource,
    ModelCapabilities,
)
from filomesa.domain.value_objects.provider_type import ProviderType


class ModelResponse(OpenAIModel):
    """Extended model response with optional name field.

    Inherits from OpenAI Model and adds optional name field
    to support various providers (OpenAI standard, llama-swap, etc.).
    """

    id: WireModelId
    name: str | None = None
    provider: str | None = None
    provider_id: ProviderId | None = None
    provider_name: str | None = None
    provider_type: ProviderType | None = None
    model_family: str | None = None
    estimated_vram_bytes: ByteSize | None = None
    file_size_bytes: ByteSize | None = None
    canonical_model_key: ModelAnnotationKey
    model_match_key: ModelMatchKey
    supports_model_management: bool = False
    capabilities: ModelCapabilities = Field(default_factory=ModelCapabilities)
    context_window_tokens: TokenCount | None = None
    context_window_source: ContextWindowSource | None = None
    input_limit_tokens: TokenCount | None = None
    input_limit_source: InputLimitSource | None = None
    recommended_chat_params: RecommendedChatParams | None = None


MODEL_LOADING_MESSAGE_MAX_LENGTH = 500
"""Longest startup message published; longer upstream text is truncated, never rejected."""


def _truncate_loading_message(value: object) -> object:
    if isinstance(value, str):
        return value[:MODEL_LOADING_MESSAGE_MAX_LENGTH]
    return value


class RunningModelLoadingEntry(BaseModel):
    """One model that is starting, with optional upstream telemetry (null when absent)."""

    model_id: WireModelId
    progress_fraction: Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)] | None = None
    message: (
        Annotated[str, BeforeValidator(_truncate_loading_message), Field(max_length=MODEL_LOADING_MESSAGE_MAX_LENGTH)]
        | None
    ) = None
    loading_elapsed_ms: DurationMilliseconds | None = Field(
        default=None,
        ge=0,
        description=(
            "Milliseconds since this stream first observed the model starting, as of this frame. "
            "A backend observation, not the upstream load duration; absent in frames from older backends."
        ),
    )


class RunningModelsStreamEvent(BaseModel):
    """One SSE event payload for the running-models stream.

    ``running_models`` lists ready models only; ``loading_models`` is always the
    full array of starting models. ``paused_models`` lists local models whose
    upstream is observed paused (a temporary upstream state, not an app setting);
    it is empty when the upstream is not paused or the state is unknown.
    """

    running_models: list[WireModelId]
    loading_models: list[RunningModelLoadingEntry]
    paused_models: list[WireModelId]
    catalog_refresh_required: bool


class ListModelsResponse(BaseModel):
    """Response schema for listing available models.

    `availability` is always set. It is not a substitute for `partial_errors`,
    which keeps the per-provider diagnostic detail.
    """

    models: list[ModelResponse]
    partial_errors: list[str] | None = None
    availability: ModelAvailability


class LoadModelResponse(BaseModel):
    """Response schema for loading a model."""

    success: bool
    model_id: WireModelId


class UnloadModelResponse(BaseModel):
    """Response schema for unloading a model.

    ``blocked_by_active_lease`` reflects the acquire-before-unload outcome in
    runtime-contract.json: the provider is never called while an active lease
    exists for the model, and this flag distinguishes that reject-without-call
    outcome from a real provider unload.
    """

    success: bool
    model_id: WireModelId
    blocked_by_active_lease: bool
