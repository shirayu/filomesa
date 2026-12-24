"""Tests for reasoning effort domain contracts."""

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.chat_params import ChatParams, apply_reasoning_capability_gate
from filomesa.domain.value_objects.model_metadata import CapabilitySupport, ModelCapabilities
from filomesa.domain.value_objects.reasoning_effort import DEFAULT_SELECTABLE_REASONING_EFFORTS, ReasoningEffort
from filomesa.domain.value_objects.user_setting import UserSetting


def test_reasoning_effort_exposes_provider_vocabulary() -> None:
    assert [item.value for item in ReasoningEffort] == ["none", "minimal", "low", "medium", "high", "xhigh", "max"]


def test_default_selectable_efforts_omit_model_specific_levels() -> None:
    assert [item.value for item in DEFAULT_SELECTABLE_REASONING_EFFORTS] == ["none", "low", "medium", "high", "max"]


@pytest.mark.parametrize("value", ["minimal", "xhigh"])
def test_user_setting_accepts_model_specific_reasoning_effort(value: str) -> None:
    setting = UserSetting.model_validate(
        {"user_id": "00000000-0000-0000-0000-000000000001", "chat": {"reasoning_effort_default": value}}
    )

    assert setting.chat.reasoning_effort_default == value


@pytest.mark.parametrize("value", ["off", "default"])
def test_user_setting_rejects_unknown_reasoning_effort(value: str) -> None:
    with pytest.raises(ValidationError):
        UserSetting.model_validate(
            {"user_id": "00000000-0000-0000-0000-000000000001", "chat": {"reasoning_effort_default": value}}
        )


@pytest.mark.parametrize("value", list(ReasoningEffort))
def test_chat_params_accepts_provider_reasoning_effort(value: ReasoningEffort) -> None:
    assert ChatParams(reasoning_effort=value).reasoning_effort == value.value


@pytest.mark.parametrize("support", [CapabilitySupport.UNSUPPORTED, CapabilitySupport.UNKNOWN])
def test_reasoning_capability_gate_removes_effort_without_explicit_support(support: CapabilitySupport) -> None:
    params = ChatParams(reasoning_effort=ReasoningEffort.HIGH)

    gated = apply_reasoning_capability_gate(params, ModelCapabilities(reasoning=support))

    assert gated.reasoning_effort is None
    assert params.reasoning_effort == ReasoningEffort.HIGH


def test_reasoning_capability_gate_preserves_effort_with_explicit_support() -> None:
    params = ChatParams(reasoning_effort=ReasoningEffort.HIGH)

    gated = apply_reasoning_capability_gate(params, ModelCapabilities(reasoning=CapabilitySupport.SUPPORTED))

    assert gated is params
    assert gated.reasoning_effort == ReasoningEffort.HIGH
