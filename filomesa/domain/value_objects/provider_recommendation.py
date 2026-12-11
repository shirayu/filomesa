"""Closed recommendation contract for saved provider configuration guidance."""

from enum import StrEnum

from pydantic import BaseModel

from filomesa.domain.value_objects.identifiers import DurationSeconds


class LlamaSwapTimeoutRecommendationStatus(StrEnum):
    """Result of comparing the saved timeout with the app baseline."""

    ALIGNED = "aligned"
    TOO_SHORT = "too_short"
    UNAVAILABLE = "unavailable"


class LlamaSwapRecommendationNextAction(StrEnum):
    """Safe operator action suggested by a recommendation assessment."""

    NONE = "none"
    INCREASE_STREAM_MODEL_LOAD_TIMEOUT = "increase_stream_model_load_timeout"
    ENABLE_GLOBAL_SEND_LOADING_STATE = "enable_global_send_loading_state"
    INSPECT_PROVIDER_CONFIGURATION = "inspect_provider_configuration"
    INSPECT_UPSTREAM_SNAPSHOT = "inspect_upstream_snapshot"


class LlamaSwapTimeoutRecommendation(BaseModel):
    """Secret-free timeout recommendation derived from saved and readback values."""

    saved_stream_model_load_timeout_seconds: DurationSeconds | None
    recommended_stream_model_load_timeout_seconds: DurationSeconds
    upstream_health_timeout_seconds: DurationSeconds | None
    status: LlamaSwapTimeoutRecommendationStatus
    next_action: LlamaSwapRecommendationNextAction


class LlamaSwapLoadingStateRecommendationStatus(StrEnum):
    """Result of comparing the upstream loading state with the app recommendation."""

    ENABLED = "enabled"
    DISABLED = "disabled"
    UNAVAILABLE = "unavailable"


class LlamaSwapLoadingStateRecommendation(BaseModel):
    """Secret-free global loading-state recommendation."""

    observed_global_send_loading_state: bool | None
    recommended_global_send_loading_state: bool
    status: LlamaSwapLoadingStateRecommendationStatus
    next_action: LlamaSwapRecommendationNextAction


class LlamaSwapRecommendation(BaseModel):
    """App-owned recommendations for the llama-swap diagnostic view."""

    timeout: LlamaSwapTimeoutRecommendation
    loading_state: LlamaSwapLoadingStateRecommendation


__all__ = [
    "LlamaSwapLoadingStateRecommendation",
    "LlamaSwapLoadingStateRecommendationStatus",
    "LlamaSwapRecommendationNextAction",
    "LlamaSwapRecommendation",
    "LlamaSwapTimeoutRecommendation",
    "LlamaSwapTimeoutRecommendationStatus",
]
