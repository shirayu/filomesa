"""Tests for user-owned chat model view settings."""

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.chat_model_view import (
    ChatModelGroupingMode,
    ChatModelViewSettings,
    ModelLabelFilterMode,
    ModelSelectorFilterSortState,
)


def test_chat_model_view_defaults_are_independent_of_system_config() -> None:
    settings = ChatModelViewSettings()

    assert settings.pin_favorite_models_first is False
    assert settings.grouping_mode == ChatModelGroupingMode.NONE
    assert settings.filter_sort_state.version == 7
    assert settings.filter_sort_state.max_bytes == 64 * 1024**3


def test_filter_state_requires_a_label_id_only_for_specific_mode() -> None:
    label_id = "ml_fast01"
    assert (
        ModelSelectorFilterSortState(label_filter_mode=ModelLabelFilterMode.SPECIFIC, label_id=label_id).label_id
        == label_id
    )

    with pytest.raises(ValidationError, match="label_id is required"):
        ModelSelectorFilterSortState(label_filter_mode=ModelLabelFilterMode.SPECIFIC)
    with pytest.raises(ValidationError, match="label_id must be null"):
        ModelSelectorFilterSortState(label_filter_mode=ModelLabelFilterMode.ALL, label_id=label_id)


def test_filter_state_rejects_invalid_size_ranges() -> None:
    with pytest.raises(ValidationError, match="min_bytes must not exceed"):
        ModelSelectorFilterSortState(min_bytes=10, max_bytes=1)
    with pytest.raises(ValidationError):
        ModelSelectorFilterSortState(max_bytes=64 * 1024**3 + 1)
