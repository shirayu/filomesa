"""Workflow runtime payload semantic identifier contract tests."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.identifiers import MessageId, SessionId
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.workflow_chat_event_payloads import (
    SessionOpenedChatPayload,
    SessionOpenedOpenReason,
    UserMessageSubmittedChatPayload,
    UserMessageSubmittedMessagePayload,
    UserMessageSubmittedSourceKind,
    UserMessageSubmittedSourcePayload,
    WorkflowUiActionChatPayload,
)


def _user_message_chat_payload(value: str) -> UserMessageSubmittedChatPayload:
    return UserMessageSubmittedChatPayload.model_validate(
        {
            "session_id": value,
            "is_temp_session": False,
            "selected_model": "openai/gpt-4o",
            "chat_params": {},
            "source": {"kind": UserMessageSubmittedSourceKind.CHAT_INPUT},
        }
    )


def _session_opened_chat_payload(value: str) -> SessionOpenedChatPayload:
    return SessionOpenedChatPayload.model_validate(
        {
            "session_id": value,
            "is_temp_session": False,
            "open_reason": SessionOpenedOpenReason.PAGE_LOAD,
        }
    )


def _workflow_ui_action_chat_session_payload(value: str) -> WorkflowUiActionChatPayload:
    return WorkflowUiActionChatPayload.model_validate(
        {
            "session_id": value,
            "message_id": str(uuid.uuid4()),
            "selected_model": "openai/gpt-4o",
        }
    )


def _workflow_ui_action_chat_message_payload(value: str) -> WorkflowUiActionChatPayload:
    return WorkflowUiActionChatPayload.model_validate(
        {
            "session_id": str(uuid.uuid4()),
            "message_id": value,
            "selected_model": "openai/gpt-4o",
        }
    )


@pytest.mark.parametrize(
    ("model", "field_name", "expected_type"),
    [
        (UserMessageSubmittedChatPayload, "session_id", SessionId | None),
        (SessionOpenedChatPayload, "session_id", SessionId | None),
        (WorkflowUiActionChatPayload, "session_id", SessionId | None),
        (WorkflowUiActionChatPayload, "message_id", MessageId | None),
    ],
)
def test_workflow_runtime_chat_id_fields_are_semantic_types(
    model: type[Any],
    field_name: str,
    expected_type: object,
) -> None:
    """Chat payload fields must carry SessionId and MessageId at the model boundary."""
    assert model.model_fields[field_name].annotation == expected_type


@pytest.mark.parametrize(
    ("factory", "field_name"),
    [
        (_user_message_chat_payload, "session_id"),
        (_session_opened_chat_payload, "session_id"),
        (_workflow_ui_action_chat_session_payload, "session_id"),
        (_workflow_ui_action_chat_message_payload, "message_id"),
    ],
)
def test_workflow_runtime_chat_id_fields_reject_invalid_uuid_strings(
    factory: Callable[[str], Any],
    field_name: str,
) -> None:
    """Invalid wire strings must fail at the Pydantic semantic-ID boundary."""
    with pytest.raises(ValidationError) as exc_info:
        factory("not-a-uuid")

    assert exc_info.value.errors()[0]["loc"] == (field_name,)


@pytest.mark.parametrize(
    ("factory", "field_name", "expected_value"),
    [
        (_user_message_chat_payload, "session_id", uuid.uuid4()),
        (_session_opened_chat_payload, "session_id", uuid.uuid4()),
        (_workflow_ui_action_chat_session_payload, "session_id", uuid.uuid4()),
        (_workflow_ui_action_chat_message_payload, "message_id", uuid.uuid4()),
    ],
)
def test_workflow_runtime_chat_id_fields_parse_valid_uuid_strings(
    factory: Callable[[str], Any],
    field_name: str,
    expected_value: uuid.UUID,
) -> None:
    """Valid wire strings must become semantic UUID values inside runtime payloads."""
    payload = factory(str(expected_value))

    assert getattr(payload, field_name) == expected_value


def test_workflow_runtime_message_payload_keeps_message_ids_semantic() -> None:
    """Already-semantic message payload fields stay covered by MessageId."""
    message_id = uuid.uuid4()
    parent_id = uuid.uuid4()
    source = UserMessageSubmittedSourcePayload.model_validate(
        {
            "kind": UserMessageSubmittedSourceKind.MESSAGE_RESEND,
            "message_id": str(message_id),
        }
    )
    payload = UserMessageSubmittedMessagePayload.model_validate(
        {
            "id": str(message_id),
            "role": MessageRole.USER,
            "text_content": "hello",
            "parts": [],
            "parent_chat_message_id": str(parent_id),
        }
    )

    assert source.message_id == message_id
    assert payload.id == message_id
    assert payload.parent_chat_message_id == parent_id

    with pytest.raises(ValidationError):
        UserMessageSubmittedSourcePayload.model_validate(
            {
                "kind": UserMessageSubmittedSourceKind.MESSAGE_RESEND,
                "message_id": "not-a-uuid",
            }
        )
    with pytest.raises(ValidationError):
        UserMessageSubmittedMessagePayload.model_validate(
            {
                "id": "not-a-uuid",
                "role": MessageRole.USER,
                "text_content": "hello",
                "parts": [],
            }
        )
