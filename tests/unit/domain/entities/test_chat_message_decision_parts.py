"""Decision parts are role-bound across the entity, save request, and temporary-export contracts."""

from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.content_part import DecisionInputPart, DecisionOutputPart
from filomesa.domain.value_objects.content_part_operations import parse_content_part
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.presentation.schemas.requests.chat import SaveChatMessageRequest
from filomesa.presentation.schemas.requests.export import ExportTemporaryChatMessage

_INPUT: dict[str, Any] = {
    "type": "decision_input",
    "model": "llama/decider",
    "state": '{"k":"v"}',
    "questions": {"q": {"type": "noul", "instructions": "Is it?"}},
}
_OUTPUT: dict[str, Any] = {
    "type": "decision_output",
    "model": "llama/decider",
    "answers": {"q": {"type": "noul", "noul": 0.5}},
    "usage": {"input_tokens": 3, "output_tokens": 0},
}


def test_entity_accepts_each_part_in_its_role_only() -> None:
    ChatMessage(role=MessageRole.USER, parts=[parse_content_part(_INPUT)])
    ChatMessage(role=MessageRole.ASSISTANT, parts=[parse_content_part(_OUTPUT)])
    with pytest.raises(AppException):
        ChatMessage(role=MessageRole.ASSISTANT, parts=[parse_content_part(_INPUT)])
    with pytest.raises(AppException):
        ChatMessage(role=MessageRole.USER, parts=[parse_content_part(_OUTPUT)])


@pytest.mark.parametrize(
    ("role", "raw", "accepted"),
    [
        (MessageRole.USER, _INPUT, True),
        (MessageRole.ASSISTANT, _INPUT, False),
        (MessageRole.ASSISTANT, _OUTPUT, True),
        (MessageRole.USER, _OUTPUT, False),
    ],
)
def test_save_request_and_temporary_export_gate_roles(role: MessageRole, raw: dict[str, Any], accepted: bool) -> None:
    save_payload = {"role": role.value, "parts": [raw]}
    export_payload = {
        "id": "00000000-0000-4000-8000-000000000001",
        "created_at": datetime(2026, 1, 1, tzinfo=UTC),
        "role": role.value,
        "parts": [raw],
    }
    if accepted:
        saved = SaveChatMessageRequest.model_validate(save_payload)
        assert isinstance(saved.parts[0], DecisionInputPart | DecisionOutputPart)
        ExportTemporaryChatMessage.model_validate(export_payload)
    else:
        with pytest.raises(ValidationError):
            SaveChatMessageRequest.model_validate(save_payload)
        with pytest.raises(ValidationError):
            ExportTemporaryChatMessage.model_validate(export_payload)


def test_part_round_trips_through_json_unchanged() -> None:
    part = parse_content_part(_OUTPUT)

    assert parse_content_part(part.model_dump(mode="json")) == part
