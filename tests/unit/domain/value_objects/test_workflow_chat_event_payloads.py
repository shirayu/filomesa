"""Tests for workflow chat trigger payload contracts."""

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.workflow_chat_event_payloads import BeforeStreamStartEventPayload


def test_selected_model_is_allowed_for_regular_request() -> None:
    payload: dict[str, object] = {
        "chat": {
            "selected_model": "provider/title-model",
            "conversation_model": "provider/conversation-model",
            "chat_params": {},
        },
        "request": {},
    }

    parsed = BeforeStreamStartEventPayload.model_validate(payload)
    assert parsed.chat.selected_model == "provider/title-model"
    assert parsed.chat.conversation_model == "provider/conversation-model"


def test_null_selected_model_is_limited_to_auto_title_generation() -> None:
    payload: dict[str, object] = {
        "chat": {
            "selected_model": None,
            "conversation_model": "provider/conversation-model",
            "chat_params": {},
            "chat_prompt_config": None,
        },
        "request": {"source": {"kind": "conversation_title_generate", "mode": "auto"}},
    }

    assert BeforeStreamStartEventPayload.model_validate(payload).chat.selected_model is None


@pytest.mark.parametrize("conversation_model", [None, "missing"])
def test_conversation_model_is_required_for_every_request_source(conversation_model: object) -> None:
    chat: dict[str, object] = {"selected_model": "provider/title-model", "chat_params": {}}
    if conversation_model != "missing":
        chat["conversation_model"] = conversation_model

    payload: dict[str, object] = {"chat": chat, "request": {}}
    with pytest.raises(ValidationError):
        BeforeStreamStartEventPayload.model_validate(payload)


@pytest.mark.parametrize(
    "source",
    [
        {"kind": "conversation_title_generate", "mode": "manual"},
        {"kind": "chat_input", "mode": "auto"},
        {},
        "invalid source",
    ],
)
def test_null_selected_model_is_rejected_for_other_request_sources(source: object) -> None:
    payload: dict[str, object] = {
        "chat": {
            "selected_model": None,
            "conversation_model": "provider/conversation-model",
            "chat_params": {},
            "chat_prompt_config": None,
        },
        "request": {"source": source},
    }

    with pytest.raises(ValidationError, match="selected_model may be null only"):
        BeforeStreamStartEventPayload.model_validate(payload)
