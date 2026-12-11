"""Tests for applying database-owned chat streaming settings at runtime."""

import pytest
from starlette.datastructures import State

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.system_config import ChatStreamingSettings
from filomesa.infrastructure.server.chat_streaming_runtime import apply_chat_streaming_runtime_settings
from tests.settings_factory import make_test_settings


def test_apply_chat_streaming_runtime_settings_replaces_only_the_runtime_region() -> None:
    state = State()
    state.settings = make_test_settings()
    previous_settings = state.settings

    result = apply_chat_streaming_runtime_settings(
        state,
        ChatStreamingSettings(abort_persist_timeout_seconds=17),
    )

    assert result.chat_streaming.abort_persist_timeout_seconds == 17
    assert state.settings is result
    assert previous_settings.chat_streaming.abort_persist_timeout_seconds == 5


def test_apply_chat_streaming_runtime_settings_keeps_invalid_state_unchanged() -> None:
    state = State()
    invalid_settings = object()
    state.settings = invalid_settings

    with pytest.raises(AppException):
        apply_chat_streaming_runtime_settings(state, ChatStreamingSettings(abort_persist_timeout_seconds=17))

    assert state.settings is invalid_settings
