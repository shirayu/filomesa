"""Policy for building app-owned llama-swap recommendations."""

from filomesa.domain.constants import SystemConfigDefaults
from filomesa.domain.value_objects.identifiers import DurationSeconds
from filomesa.domain.value_objects.llama_swap_config import (
    LlamaSwapConfigReadback,
    LlamaSwapReadbackStatus,
)
from filomesa.domain.value_objects.provider_recommendation import (
    LlamaSwapLoadingStateRecommendation,
    LlamaSwapLoadingStateRecommendationStatus,
    LlamaSwapRecommendation,
    LlamaSwapRecommendationNextAction,
    LlamaSwapTimeoutRecommendation,
    LlamaSwapTimeoutRecommendationStatus,
)


def build_llama_swap_recommendation(
    stream_model_load_timeout_seconds: DurationSeconds | None,
    readback: LlamaSwapConfigReadback,
) -> LlamaSwapRecommendation:
    """Build independent app-policy recommendations from saved and observed values."""
    recommended_timeout = SystemConfigDefaults.LLM_PROVIDER_STREAM_MODEL_LOAD_TIMEOUT
    upstream_timeout = (
        readback.health_check_timeout.seconds if readback.status is LlamaSwapReadbackStatus.AVAILABLE else None
    )
    if stream_model_load_timeout_seconds is None:
        timeout_recommendation = LlamaSwapTimeoutRecommendation(
            saved_stream_model_load_timeout_seconds=None,
            recommended_stream_model_load_timeout_seconds=recommended_timeout,
            upstream_health_timeout_seconds=upstream_timeout,
            status=LlamaSwapTimeoutRecommendationStatus.UNAVAILABLE,
            next_action=LlamaSwapRecommendationNextAction.INSPECT_PROVIDER_CONFIGURATION,
        )
    elif stream_model_load_timeout_seconds < recommended_timeout:
        timeout_recommendation = LlamaSwapTimeoutRecommendation(
            saved_stream_model_load_timeout_seconds=stream_model_load_timeout_seconds,
            recommended_stream_model_load_timeout_seconds=recommended_timeout,
            upstream_health_timeout_seconds=upstream_timeout,
            status=LlamaSwapTimeoutRecommendationStatus.TOO_SHORT,
            next_action=LlamaSwapRecommendationNextAction.INCREASE_STREAM_MODEL_LOAD_TIMEOUT,
        )
    else:
        timeout_recommendation = LlamaSwapTimeoutRecommendation(
            saved_stream_model_load_timeout_seconds=stream_model_load_timeout_seconds,
            recommended_stream_model_load_timeout_seconds=recommended_timeout,
            upstream_health_timeout_seconds=upstream_timeout,
            status=LlamaSwapTimeoutRecommendationStatus.ALIGNED,
            next_action=LlamaSwapRecommendationNextAction.NONE,
        )

    observed_loading_state = (
        readback.global_send_loading_state.value if readback.status is LlamaSwapReadbackStatus.AVAILABLE else None
    )
    if observed_loading_state is True:
        loading_state_recommendation = LlamaSwapLoadingStateRecommendation(
            observed_global_send_loading_state=True,
            recommended_global_send_loading_state=True,
            status=LlamaSwapLoadingStateRecommendationStatus.ENABLED,
            next_action=LlamaSwapRecommendationNextAction.NONE,
        )
    elif observed_loading_state is False:
        loading_state_recommendation = LlamaSwapLoadingStateRecommendation(
            observed_global_send_loading_state=False,
            recommended_global_send_loading_state=True,
            status=LlamaSwapLoadingStateRecommendationStatus.DISABLED,
            next_action=LlamaSwapRecommendationNextAction.ENABLE_GLOBAL_SEND_LOADING_STATE,
        )
    else:
        loading_state_recommendation = LlamaSwapLoadingStateRecommendation(
            observed_global_send_loading_state=None,
            recommended_global_send_loading_state=True,
            status=LlamaSwapLoadingStateRecommendationStatus.UNAVAILABLE,
            next_action=LlamaSwapRecommendationNextAction.INSPECT_UPSTREAM_SNAPSHOT,
        )

    return LlamaSwapRecommendation(timeout=timeout_recommendation, loading_state=loading_state_recommendation)


__all__ = ["build_llama_swap_recommendation"]
