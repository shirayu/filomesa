"""Tests for user-owned pinned composer generation parameter display order."""

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.chat_parameter_view import ChatParameterViewSettings
from filomesa.domain.value_objects.chat_params import ChatParameterKey


def test_chat_parameter_view_defaults_to_empty_pinned_list() -> None:
    settings = ChatParameterViewSettings()

    assert settings.pinned_parameters == []


def test_chat_parameter_view_preserves_order() -> None:
    settings = ChatParameterViewSettings(
        pinned_parameters=[ChatParameterKey.SEED, ChatParameterKey.TEMPERATURE, ChatParameterKey.TOP_P]
    )

    assert settings.pinned_parameters == [
        ChatParameterKey.SEED,
        ChatParameterKey.TEMPERATURE,
        ChatParameterKey.TOP_P,
    ]


def test_chat_parameter_view_rejects_duplicates() -> None:
    with pytest.raises(ValidationError, match="must not contain duplicates"):
        ChatParameterViewSettings(pinned_parameters=[ChatParameterKey.SEED, ChatParameterKey.SEED])


def test_chat_parameter_view_rejects_unknown_values() -> None:
    with pytest.raises(ValidationError):
        ChatParameterViewSettings.model_validate({"pinned_parameters": ["not_a_parameter"]})


def test_chat_parameter_view_rejects_over_vocabulary_length() -> None:
    with pytest.raises(ValidationError):
        ChatParameterViewSettings(pinned_parameters=list(ChatParameterKey) + [ChatParameterKey.SEED])
