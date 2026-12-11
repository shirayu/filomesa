"""Tests for model setting value objects."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.model_setting import (
    ModelLabelDefinition,
    ModelLabelDefinitionUpdate,
    ModelLabelGroupDefinition,
    ModelLabelGroupDefinitionUpdate,
    ModelLabelMerge,
    ModelSetting,
    ModelSettingUpdate,
    _is_hex_color,
)


@pytest.mark.parametrize("color", ["blue", "#12"])
def test_model_label_group_rejects_invalid_hex_color(color: str) -> None:
    with pytest.raises(ValidationError):
        ModelLabelGroupDefinition(group_id="mlg_group01", name="Group", color=color)


@pytest.mark.parametrize("color", ["blue", "#12"])
def test_model_label_group_update_rejects_invalid_hex_color(color: str) -> None:
    with pytest.raises(ValidationError):
        ModelLabelGroupDefinitionUpdate(color=color)


def test_model_label_group_update_rejects_explicit_null_name() -> None:
    update = ModelLabelGroupDefinitionUpdate.model_construct(name=None, _fields_set={"name"})

    with pytest.raises(AppException) as exc_info:
        update.to_domain("mlg_group01", None)

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_model_label_definition_update_rejects_explicit_null_name() -> None:
    update = ModelLabelDefinitionUpdate.model_construct(name=None, _fields_set={"name"})

    with pytest.raises(AppException) as exc_info:
        update.to_domain("ml_label01", None)

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_model_setting_update_applies_partial_fields() -> None:
    existing = ModelSetting(alias="old", notes="old notes", label_ids=["ml_quality1"], favorite=False)
    update = ModelSettingUpdate(favorite=True)

    result = update.to_domain(existing)

    assert result.alias == "old"
    assert result.notes == "old notes"
    assert result.label_ids == ["ml_quality1"]
    assert result.favorite is True


def test_model_setting_update_without_fields_returns_current_instance() -> None:
    existing = ModelSetting(alias="old")

    assert ModelSettingUpdate().to_domain(existing) is existing


def test_model_setting_update_rejects_duplicate_label_ids() -> None:
    with pytest.raises(ValidationError):
        ModelSettingUpdate(label_ids=["ml_quality1", "ml_quality1"])


def test_model_label_group_update_without_fields_returns_current_instance() -> None:
    existing = ModelLabelGroupDefinition(group_id="mlg_group01", name="Group")

    assert ModelLabelGroupDefinitionUpdate().to_domain("mlg_group01", existing) is existing


def test_model_label_definition_update_applies_partial_fields() -> None:
    existing = ModelLabelDefinition(label_id="ml_label01", name="Label")
    update = ModelLabelDefinitionUpdate(description="Useful label")

    result = update.to_domain("ml_label01", existing)

    assert result.name == "Label"
    assert result.description == "Useful label"
    assert result.updated_at >= existing.updated_at


def test_model_label_definition_update_without_fields_returns_current_instance() -> None:
    existing = ModelLabelDefinition(label_id="ml_label01", name="Label")

    assert ModelLabelDefinitionUpdate().to_domain("ml_label01", existing) is existing


def test_is_hex_color_rejects_missing_prefix() -> None:
    assert _is_hex_color("abc123") is False


def test_model_label_merge_rejects_duplicate_source_labels() -> None:
    with pytest.raises(ValidationError):
        ModelLabelMerge(source_label_ids=["ml_source1", "ml_source1"], target_label_id="ml_target1")


def test_model_label_merge_rejects_target_label_in_source_labels() -> None:
    with pytest.raises(ValidationError):
        ModelLabelMerge(source_label_ids=["ml_source1", "ml_target1"], target_label_id="ml_target1")
