"""Tests for durable stream-open request target binding."""

import uuid
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.durable_action_contract import ContinueActionTarget
from filomesa.domain.value_objects.durable_action_target import edited_content_digest
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionKind
from filomesa.presentation.schemas.requests.chat import SaveChatMessageRequest
from filomesa.presentation.schemas.requests.durable_chat import (
    ContinueAssistantMessageRequest,
    SendChatMessageRequest,
    _target_matches_message,
)


def _request_payload() -> dict[str, object]:
    user_message_id = uuid.uuid4()
    parent_message_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    return {
        "action_kind": "send",
        "target": {
            "action_kind": "send",
            "user_message_id": user_message_id,
            "parent_message_id": parent_message_id,
            "assistant_message_id": assistant_message_id,
        },
        "message": {
            "id": user_message_id,
            "role": "user",
            "parts": [{"type": "text", "text": "hello"}],
            "parent_chat_message_id": parent_message_id,
            "created_at": datetime.now(UTC),
        },
        "model": "openai/gpt-4",
        "chat_prompt_config": None,
        "assistant_message_id": assistant_message_id,
        "expected_revision": 1,
    }


def test_accepts_exact_send_target_binding() -> None:
    request = SendChatMessageRequest.model_validate(_request_payload())

    assert request.target.action_kind.value == "send"


def test_send_request_rejects_malformed_response_schema_before_usecase() -> None:
    payload = _request_payload()
    payload["params"] = {
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "response", "schema": {"type": "json_schema"}},
        }
    }

    with pytest.raises(ValidationError, match="JSON Schema type values"):
        SendChatMessageRequest.model_validate(payload)


@pytest.mark.parametrize(
    ("action_kind", "message_id_field"),
    [("edit-submit", "edited_user_message_id"), ("resend", "resent_user_message_id")],
)
def test_accepts_exact_edit_and_resend_target_bindings(action_kind: str, message_id_field: str) -> None:
    payload = _request_payload()
    message = payload["message"]
    assert isinstance(message, dict)
    payload["action_kind"] = action_kind
    payload["target"] = {
        "action_kind": action_kind,
        "source_user_message_id": uuid.uuid4(),
        message_id_field: message["id"],
        "parent_message_id": message["parent_chat_message_id"],
        "assistant_message_id": payload["assistant_message_id"],
    }

    request = SendChatMessageRequest.model_validate(payload)

    assert request.action_kind.value == action_kind


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("action_kind", "resend", "action_kind must match"),
        ("assistant_message_id", uuid.uuid4(), "assistant_message_id must match"),
    ],
)
def test_rejects_request_level_target_mismatch(field: str, value: object, message: str) -> None:
    payload = _request_payload()
    payload[field] = value

    with pytest.raises(ValidationError, match=message):
        SendChatMessageRequest.model_validate(payload)


@pytest.mark.parametrize("field", ["user_message_id", "parent_message_id"])
def test_rejects_send_message_identity_mismatch(field: str) -> None:
    payload = _request_payload()
    target = payload["target"]
    assert isinstance(target, dict)
    target[field] = uuid.uuid4()

    with pytest.raises(ValidationError, match="must match request message"):
        SendChatMessageRequest.model_validate(payload)


def test_rejects_regenerate_parent_identity_mismatch() -> None:
    payload = _request_payload()
    payload["action_kind"] = "regenerate"
    payload["target"] = {
        "action_kind": "regenerate",
        "source_assistant_message_id": uuid.uuid4(),
        "parent_user_message_id": uuid.uuid4(),
        "assistant_message_id": payload["assistant_message_id"],
    }

    with pytest.raises(ValidationError, match="target message identity must match"):
        SendChatMessageRequest.model_validate(payload)


@pytest.mark.parametrize("payload", [None, [], "not-an-object"])
def test_send_request_rejects_non_object_input_as_validation_error(payload: object) -> None:
    with pytest.raises(ValidationError):
        SendChatMessageRequest.model_validate(payload)


def test_send_request_rejects_removed_provider_field() -> None:
    payload = _request_payload()
    payload["provider"] = "openai"

    with pytest.raises(ValidationError, match="provider field is not supported"):
        SendChatMessageRequest.model_validate(payload)


def test_send_request_rejects_continuation_action_kind() -> None:
    payload = _request_payload()
    payload["action_kind"] = "continue"
    payload["target"] = {
        "action_kind": "continue",
        "source_assistant_message_id": uuid.uuid4(),
        "parent_message_id": None,
        "assistant_message_id": payload["assistant_message_id"],
        "delete_source": False,
        "edited_content_digest": edited_content_digest(None),
    }

    with pytest.raises(ValidationError, match="dedicated continuation endpoint"):
        SendChatMessageRequest.model_validate(payload)


def test_target_match_helper_rejects_continue_target_for_stream_open_message() -> None:
    payload = _request_payload()
    message = SaveChatMessageRequest.model_validate(payload["message"])
    target = ContinueActionTarget(
        action_kind=DurableActionKind.CONTINUE,
        source_assistant_message_id=uuid.uuid4(),
        parent_message_id=None,
        assistant_message_id=uuid.uuid4(),
        delete_source=False,
        edited_content_digest=edited_content_digest(None),
    )

    assert _target_matches_message(target, message) is False


def _continuation_payload() -> dict[str, object]:
    source_message_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    edited_content = "continue from this prefix"
    return {
        "target": {
            "action_kind": "continue",
            "source_assistant_message_id": source_message_id,
            "parent_message_id": None,
            "assistant_message_id": assistant_message_id,
            "delete_source": True,
            "edited_content_digest": edited_content_digest(edited_content),
        },
        "assistant_message_id": assistant_message_id,
        "expected_revision": 1,
        "edited_content": edited_content,
        "delete_source_after_continue": True,
        "model": "openai/gpt-4",
        "chat_prompt_config": None,
    }


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("assistant_message_id", uuid.uuid4(), "assistant_message_id must match"),
        ("delete_source_after_continue", False, "delete_source must match"),
        ("edited_content", "different prefix", "edited_content_digest must match"),
    ],
)
def test_continuation_rejects_target_binding_mismatch(field: str, value: object, message: str) -> None:
    payload = _continuation_payload()
    payload[field] = value

    with pytest.raises(ValidationError, match=message):
        ContinueAssistantMessageRequest.model_validate(payload)


def test_continuation_rejects_removed_provider_field() -> None:
    payload = _continuation_payload()
    payload["provider"] = "openai"

    with pytest.raises(ValidationError, match="provider field is not supported"):
        ContinueAssistantMessageRequest.model_validate(payload)


@pytest.mark.parametrize("payload", [None, [], "not-an-object"])
def test_continuation_request_rejects_non_object_input_as_validation_error(payload: object) -> None:
    with pytest.raises(ValidationError):
        ContinueAssistantMessageRequest.model_validate(payload)
