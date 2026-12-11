"""Tests for model selector settings value objects."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.model_selector_settings import (
    ContextWindowOverride,
    ModelSelectorSettings,
)


def test_model_selector_settings_contains_only_context_overrides() -> None:
    settings = ModelSelectorSettings()

    assert settings.context_window_overrides == []


def test_context_window_override_accepts_positive_tokens() -> None:
    override = ContextWindowOverride(model_id="openai/gpt-4", context_window_tokens=8000)

    assert override.context_window_tokens == 8000


def test_context_window_override_rejects_zero_tokens() -> None:
    with pytest.raises(ValidationError):
        ContextWindowOverride(model_id="openai/gpt-4", context_window_tokens=0)


def test_context_window_override_rejects_negative_tokens() -> None:
    with pytest.raises(ValidationError):
        ContextWindowOverride(model_id="openai/gpt-4", context_window_tokens=-1)


def test_model_selector_settings_rejects_duplicate_override_model_ids() -> None:
    with pytest.raises(ValidationError, match="duplicate context_window_overrides model_id"):
        ModelSelectorSettings(
            context_window_overrides=[
                ContextWindowOverride(model_id="openai/gpt-4", context_window_tokens=8000),
                ContextWindowOverride(model_id="openai/gpt-4", context_window_tokens=4000),
            ]
        )


def test_model_selector_settings_context_window_override_map_keys_by_model_id() -> None:
    settings = ModelSelectorSettings(
        context_window_overrides=[
            ContextWindowOverride(model_id="openai/gpt-4", context_window_tokens=8000),
            ContextWindowOverride(model_id="local/gemma", context_window_tokens=32000),
        ]
    )

    assert settings.context_window_override_map() == {"openai/gpt-4": 8000, "local/gemma": 32000}
