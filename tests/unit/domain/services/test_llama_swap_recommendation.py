"""Independent fixture coverage for app-owned llama-swap recommendations."""

import pytest

from filomesa.domain.services.llama_swap_recommendation import build_llama_swap_recommendation
from filomesa.domain.value_objects.llama_swap_config import (
    LlamaSwapConfigReadback,
    LlamaSwapConfigValueState,
    LlamaSwapHealthCheckTimeout,
    LlamaSwapReadbackStatus,
    LlamaSwapReadbackUnavailableReason,
    LlamaSwapSendLoadingState,
)


def _readback(timeout: int | None, loading_state: bool | None = False) -> LlamaSwapConfigReadback:
    if timeout is None or loading_state is None:
        return LlamaSwapConfigReadback(
            status=LlamaSwapReadbackStatus.UNAVAILABLE,
            reason=LlamaSwapReadbackUnavailableReason.UPSTREAM_UNAVAILABLE,
            health_check_timeout=LlamaSwapHealthCheckTimeout(state=LlamaSwapConfigValueState.UNAVAILABLE),
            global_send_loading_state=LlamaSwapSendLoadingState(state=LlamaSwapConfigValueState.UNAVAILABLE),
        )
    return LlamaSwapConfigReadback(
        status=LlamaSwapReadbackStatus.AVAILABLE,
        health_check_timeout=LlamaSwapHealthCheckTimeout(
            state=LlamaSwapConfigValueState.EXPLICIT,
            seconds=timeout,
        ),
        global_send_loading_state=LlamaSwapSendLoadingState(
            state=LlamaSwapConfigValueState.EXPLICIT,
            value=loading_state,
        ),
    )


@pytest.mark.parametrize(
    ("stream_timeout", "upstream_timeout", "expected_status", "expected_action"),
    [
        (120, 120, "aligned", "none"),
        (180, 500, "aligned", "none"),
        (60, 120, "too_short", "increase_stream_model_load_timeout"),
        (60, None, "too_short", "increase_stream_model_load_timeout"),
        (None, 120, "unavailable", "inspect_provider_configuration"),
    ],
)
def test_timeout_recommendation_matches_independent_literal_fixture(
    stream_timeout: int | None,
    upstream_timeout: int | None,
    expected_status: str,
    expected_action: str,
) -> None:
    recommendation = build_llama_swap_recommendation(stream_timeout, _readback(upstream_timeout)).timeout

    assert recommendation.status.value == expected_status
    assert recommendation.next_action.value == expected_action
    assert recommendation.recommended_stream_model_load_timeout_seconds == 120
    assert recommendation.upstream_health_timeout_seconds == upstream_timeout


@pytest.mark.parametrize(
    ("loading_state", "expected_status", "expected_action"),
    [
        (True, "enabled", "none"),
        (False, "disabled", "enable_global_send_loading_state"),
        (None, "unavailable", "inspect_upstream_snapshot"),
    ],
)
def test_loading_state_recommendation_matches_independent_literal_fixture(
    loading_state: bool | None,
    expected_status: str,
    expected_action: str,
) -> None:
    recommendation = build_llama_swap_recommendation(120, _readback(500, loading_state)).loading_state

    assert recommendation.observed_global_send_loading_state is loading_state
    assert recommendation.recommended_global_send_loading_state is True
    assert recommendation.status.value == expected_status
    assert recommendation.next_action.value == expected_action


def test_generic_timeout_does_not_change_recommendation() -> None:
    first = build_llama_swap_recommendation(120, _readback(120))
    second = build_llama_swap_recommendation(120, _readback(120))

    assert first == second
