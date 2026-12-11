"""Tests for the user-owned title generation settings contract."""

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.chat_title_generation import ChatTitleGenerationSettings


def test_context_limit_defaults_for_omitted_legacy_field() -> None:
    settings = ChatTitleGenerationSettings.model_validate({})

    assert settings.title_generation_context_max_chars == 3000


@pytest.mark.parametrize("value", [1000, 12000])
def test_context_limit_accepts_inclusive_boundaries(value: int) -> None:
    settings = ChatTitleGenerationSettings(title_generation_context_max_chars=value)

    assert settings.title_generation_context_max_chars == value


@pytest.mark.parametrize("value", [999, 12001])
def test_context_limit_rejects_values_outside_inclusive_boundaries(value: int) -> None:
    with pytest.raises(ValidationError):
        ChatTitleGenerationSettings(title_generation_context_max_chars=value)
